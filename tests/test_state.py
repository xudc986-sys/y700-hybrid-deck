import unittest

from flash import probe, state


def android_report(**changes):
    report = {"usb": True, "link": "usb", "needs_verification": False,
              "model_match": True, "cn184": True, "booted": True, "slot": "b",
              "android_b": True, "lock": "locked", "ota0_idle": True,
              "ota1_idle": True, "stable": True}
    report.update(changes)
    return report


def fastboot_fields(**changes):
    fields = {"product": "kirby", "is-userspace": "no", "current-slot": "b",
              "unlocked": "no", "slot-unbootable:b": "no", "slot-successful:b": "yes",
              "slot-unbootable:a": "yes", "slot-successful:a": "no"}
    fields.update(changes)
    return fields


class StateClassification(unittest.TestCase):
    def test_android_states_are_separate(self):
        self.assertEqual(state.classify(state.android_facts(android_report())), "stock_locked_b")
        unlocked = android_report(lock="unlocked")
        self.assertEqual(state.classify(state.android_facts(unlocked)), "unlocked_b")
        self.assertEqual(state.classify(state.android_facts(unlocked, rooted=True)), "rooted_b")
        installed = state.android_facts(android_report(lock="unlocked"), rooted=True,
                                        dual_boot=True, active_slot="b", ufs_boot_lun=2)
        self.assertEqual(state.classify(installed), "installed_b")
        returned = dict(installed, returned=True)
        self.assertEqual(state.classify(returned), "returned_b")
        selected = state.android_facts(android_report(lock="unlocked"), rooted=True,
                                       dual_boot=True, active_slot="a", ufs_boot_lun=1)
        self.assertEqual(state.classify(selected), "selected_a")

    def test_unknown_and_contradictory_never_pass(self):
        self.assertEqual(state.classify(state.android_facts(android_report(ota0_idle=False))), "unknown")
        self.assertEqual(state.classify(state.android_facts(android_report(model_match=False))), "contradictory")
        self.assertEqual(state.classify(state.android_facts(android_report(slot="a", android_b=False))), "contradictory")
        self.assertEqual(state.classify(state.android_facts(android_report(), rooted=True)), "contradictory")
        self.assertEqual(state.classify(state.android_facts(android_report(lock="unknown"))), "unknown")
        self.assertEqual(state.classify({}), "unknown")
        bad_lun = state.android_facts(android_report(lock="unlocked"), dual_boot=True,
                                      active_slot="a", ufs_boot_lun=2)
        self.assertEqual(state.classify(bad_lun), "contradictory")
        no_lun = state.android_facts(android_report(lock="unlocked"), dual_boot=True,
                                     active_slot="a", ufs_boot_lun=None)
        self.assertEqual(state.classify(no_lun), "unknown")
        self.assertFalse(state.allows_write(bad_lun))
        self.assertTrue(state.allows_write(state.android_facts(android_report(lock="unlocked"), rooted=True)))

    def test_fastboot_hardware_and_transient_flags(self):
        locked = state.fastboot_facts(fastboot_fields())
        self.assertEqual(state.classify(locked), "stock_locked_b")
        unlocked = state.fastboot_facts(fastboot_fields(unlocked="yes"))
        self.assertEqual(state.evaluate(unlocked), ("unknown", "lun_unverified"))
        pending_clear = state.fastboot_facts(fastboot_fields(unlocked="yes", **{"slot-successful:b": "no"}))
        self.assertEqual(state.evaluate(pending_clear), ("unknown", "b_success_pending"))
        fastbootd = state.fastboot_facts(fastboot_fields(**{"is-userspace": "yes"}))
        self.assertEqual(state.evaluate(fastbootd), ("unknown", "fastbootd_not_hardware"))
        selected = state.fastboot_facts({
            "product": "kirby", "is-userspace": "no", "current-slot": "b",
            "active-slot": "a", "unlocked": "yes", "slot-unbootable:b": "no",
            "slot-successful:b": "yes", "slot-unbootable:a": "no",
            "ufs_boot_lun": 1})
        self.assertEqual(state.classify(selected), "selected_a")
        selected["ufs_boot_lun"] = 2
        self.assertEqual(state.classify(selected), "contradictory")
        installed = state.fastboot_facts({
            "product": "kirby", "is-userspace": "no", "current-slot": "b",
            "active-slot": "b", "unlocked": "yes", "slot-unbootable:b": "no",
            "slot-successful:b": "yes", "slot-unbootable:a": "no", "ufs_boot_lun": 2})
        self.assertEqual(state.classify(installed), "installed_b")
        installed["slot"] = "a"
        self.assertEqual(state.classify(installed), "contradictory")

    def test_linux_states(self):
        ok = state.linux_facts(True, True, True)
        self.assertEqual(state.classify(ok), "booted_a")
        self.assertEqual(state.classify(state.linux_facts(True, None, True)), "unknown")
        self.assertEqual(state.classify(state.linux_facts(False, True, True)), "contradictory")
        self.assertEqual(state.classify(state.linux_facts(True, True, False)), "contradictory")


class ProbeTransport(unittest.TestCase):
    PROPS = {"ro.product.model": "TB321FU", "ro.boot.slot_suffix": "_b",
             "ro.boot.flash.locked": "0", "ro.boot.verifiedbootstate": "orange",
             "ro.build.version.incremental": probe.BUILD, "sys.boot_completed": "1"}

    def runner(self, device_line="PRIVATE device usb:1 transport_id:5", before="",
               reconnect=False, props=None):
        props = dict(self.PROPS, **(props or {}))
        calls = {"devices": 0}

        def run(*args):
            if args[0] == "devices":
                calls["devices"] += 1
                line = device_line
                if reconnect and calls["devices"] > 1:
                    line = device_line.replace("transport_id:5", "transport_id:6")
                return before + "List of devices attached\n" + line + "\n"
            if args[0] == "-t":
                if args[1] != "5":
                    raise ValueError("stale transport")
                if args[2] == "shell" and args[3] == "lpdump":
                    return "Slot " + args[4][-1] + ":\nvirtual_ab_device\nUpdate state: none"
                if args[2] == "shell" and args[3] == "getprop":
                    return props[args[4]]
            raise ValueError("unexpected")
        return run

    def test_usb_single_device_passes(self):
        report = probe.probe(self.runner())
        self.assertTrue(probe.ok(report), report)
        self.assertTrue(report["usb"])
        self.assertEqual(report["link"], "usb")
        self.assertNotIn("PRIVATE", repr(report))

    def test_tcp_emulator_unknown_links_do_not_pass(self):
        tcp = probe.probe(self.runner("192.0.2.50:5555 device product:TB321FU "
                                      "model:TB321FU device:TB321FU transport_id:5"))
        self.assertEqual((tcp["link"], tcp["usb"], tcp["needs_verification"]), ("tcp", False, False))
        self.assertFalse(probe.ok(tcp))
        emu = probe.probe(self.runner("emulator-5554 device product:sdk_gphone64_arm64 "
                                      "model:sdk_gphone64_arm64 device:emu64a transport_id:5"))
        self.assertEqual((emu["link"], emu["usb"]), ("emulator", False))
        self.assertFalse(probe.ok(emu))
        unknown = probe.probe(self.runner("ABC123 device product:TB321FU transport_id:5"))
        self.assertEqual((unknown["link"], unknown["usb"], unknown["needs_verification"]),
                         ("unknown", False, True))
        self.assertFalse(probe.ok(unknown))

    def test_rejects_multiple_offline_unauthorized_and_noise(self):
        with self.assertRaises(ValueError):
            probe.probe(self.runner("PRIVATE device usb:1 transport_id:5\nSECOND unauthorized"))
        with self.assertRaises(ValueError):
            probe.probe(self.runner("PRIVATE unauthorized usb:1 transport_id:5"))
        with self.assertRaises(ValueError):
            probe.probe(self.runner("PRIVATE offline usb:1 transport_id:5"))
        with self.assertRaises(ValueError):
            probe.probe(self.runner(before="some error\n"))
        report = probe.probe(self.runner(before="* daemon not running; starting now at tcp:5037\n"
                                                "* daemon started successfully\n"))
        self.assertTrue(probe.ok(report))

    def test_reconnect_midway_is_rejected(self):
        with self.assertRaises(probe.ProbeError):
            probe.probe(self.runner(reconnect=True))

    def test_probe_error_has_no_raw_output(self):
        try:
            probe.probe(self.runner("PRIVATE rogue-transport device usb:1 transport_id:5"))
        except probe.ProbeError as err:
            self.assertNotIn("PRIVATE", str(err))
        else:
            self.fail("expected ProbeError")
