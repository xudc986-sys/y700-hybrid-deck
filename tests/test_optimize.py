import importlib.util
from pathlib import Path
import tempfile
import unittest

import play
from optimize import controller, perf, storelog, triage

ROOT = Path(__file__).resolve().parents[1]


def load_timeout_module():
    path = ROOT / "optimize" / "y700-steam-store-timeout.py"
    spec = importlib.util.spec_from_file_location("y700_timeout_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Controller(unittest.TestCase):
    TEXT = """I: Bus=0018 Vendor=045e Product=02e0 Version=0408
N: Name="Xbox Wireless Controller"
H: Handlers=event3 js0
Vendor=045e
Product=02e0

I: Bus=0003 Vendor=28de Product=11ff Version=0111
N: Name="Microsoft X-Box 360 pad 0"
H: Handlers=event9 js1
Vendor=28de
Product=11ff
"""

    def test_exact_pair_gives_single_use_args(self):
        verdict, args, note = controller.decide(self.TEXT)
        self.assertEqual(verdict, "match")
        self.assertEqual(len(args), 4)
        self.assertTrue(any("IGNORE_DEVICES_EXCEPT=0x28de/0x11ff" in a for a in args))
        self.assertIn("revert", note)

    def test_missing_or_ambiguous_devices_stop(self):
        self.assertEqual(controller.decide(self.TEXT.replace("Product=11ff", "Product=9999"))[0], "no_virtual")
        self.assertEqual(controller.decide(self.TEXT.replace("Product=02e0", "Product=9999"))[0], "no_physical")
        doubled = self.TEXT + "\n" + self.TEXT
        self.assertEqual(controller.decide(doubled)[0], "ambiguous")

    def test_real_proc_format_reads_vendor_from_i_line(self):
        real = "\n".join([
            "I: Bus=0003 Vendor=045e Product=02e0 Version=0110",
            'N: Name="Xbox Wireless Controller"',
            "H: Handlers=event5 js0",
            "",
            "I: Bus=0003 Vendor=28de Product=11ff Version=0000",
            'N: Name="Microsoft X-Box 360 pad 0"',
            "H: Handlers=event9 js1",
            "",
        ])
        verdict, args, note = controller.decide(real)
        self.assertEqual(verdict, "match")
        self.assertEqual(len(args), 4)
        self.assertIn("revert", note)


class StoreLog(unittest.TestCase):
    def test_blocked_store_request(self):
        text = "\n".join([
            "12:00:00 Logged On user session",
            "12:00:01 LoadDynamicUserData start",
            "12:00:02 fetch DynamicUserStore request",
            "12:01:22 Remaining services: DynamicUserStore",
        ])
        result = storelog.classify(text)
        self.assertEqual(result["code"], "store_blocked")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["seconds"], 82)

    def test_completed_and_missing_login(self):
        text = "\n".join([
            "12:00:00 Login Success",
            "12:00:01 LoadDynamicUserData",
            "12:00:02 DynamicUserStore fetch",
            "12:00:09 Remaining services: none",
        ])
        self.assertEqual(storelog.classify(text)["code"], "store_completed")
        self.assertEqual(storelog.classify(text)["seconds"], 9)
        self.assertEqual(storelog.classify("nothing useful")["code"], "no_login")
        started = "12:00:00 Login Success\n12:00:03 DynamicUserStore fetch\n"
        self.assertEqual(storelog.classify(started)["code"], "store_started_no_summary")


class TimeoutPolicy(unittest.TestCase):
    def test_policy_and_window(self):
        mod = load_timeout_module()
        url = "https://store.steampowered.com/dynamicstore/userdata/?x=1"
        self.assertTrue(mod.eligible(url))
        self.assertTrue(mod.eligible(url, {"method": "GET"}))
        self.assertFalse(mod.eligible(url, {"method": "POST"}))
        self.assertFalse(mod.eligible(url, {"signal": "AbortSignal.timeout(1)"}))
        self.assertFalse(mod.eligible("https://store.steampowered.com/other"))
        self.assertFalse(mod.eligible("http://store.steampowered.com/dynamicstore/userdata/"))
        window = mod.Window()
        self.assertEqual(window.fetch(url, None, 100), "bounded")
        self.assertEqual(window.state, "restored")
        self.assertEqual(window.fetch(url, None, 200), "pass")  # later requests pass through
        self.assertEqual(mod.Window().fetch(url, {"signal": object()}, 100), "pass")
        self.assertEqual(mod.Window().state, "armed")
        expiry = mod.Window(now_ms=0)
        self.assertEqual(expiry.fetch(url, None, 65001), "pass")
        self.assertEqual(expiry.state, "restored")
        self.assertEqual(mod.next_step("wait"), "retry")
        self.assertEqual(mod.next_step(None), "retry")
        for status in ("armed", "already-ready", "unsupported"):
            self.assertEqual(mod.next_step(status), "stop")
        self.assertIn("AbortSignal.timeout(5000)", mod.HOOK)
        self.assertIn("65000", mod.HOOK)


class PerfCompare(unittest.TestCase):
    MEM = "MemTotal:       16000000 kB\nMemAvailable:    8000000 kB\n"

    def test_sample_and_compare(self):
        sample = perf.parse_sample(self.MEM, "some avg10=1.25 avg60=0.50 avg300=0.10 total=1\n")
        self.assertEqual(sample["available_mib"], 7812)
        self.assertEqual(sample["used_pct"], 50.0)
        self.assertEqual(sample["psi_some_avg10"], 1.25)
        missing = perf.parse_sample(self.MEM, None)
        self.assertIsNone(missing["psi_some_avg10"])
        result = perf.compare([sample], [missing])
        self.assertEqual(result["delta"]["psi_some_avg10"], "untested")
        self.assertIsNone(summarize_key(perf.summarize([missing]), "psi_some_avg10"))
        worse = perf.parse_sample(self.MEM.replace("8000000", "4000000"), None)
        delta = perf.compare([sample], [worse])["delta"]
        self.assertEqual(delta["used_pct"], 25.0)
        self.assertEqual(delta["available_mib"], -3906)


def summarize_key(summary, key):
    return summary[key]


class Triage(unittest.TestCase):
    def test_routes_by_layer(self):
        self.assertEqual(triage.route({"fastboot_only": True})[0], "F6")
        self.assertEqual(triage.route({"boot_logo": False})[0], "F6")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": False}), ("O1", "pre_grub_boot_chain"))
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "panel_error": True})[0], "O1")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "logind_failed": True})[0], "O1")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "gamescope_assert": True})[0], "O1")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "kde_desktop": True,
                                       "steam_running": False})[0], "O2")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "steam_running": True,
                                       "steam_icon_stuck": True})[0], "O2")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "steam_running": True,
                                       "stream_input_missing": True})[0], "O3")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "steam_running": True,
                                       "android_app_issue": True})[0], "O4")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "steam_running": True,
                                       "touch_issue": True})[0], "O5")
        self.assertEqual(triage.route({"boot_logo": True, "grub_menu": True, "steam_running": True})[0], "O6")
        self.assertEqual(triage.route({})[0], "F0")


class PlayGuards(unittest.TestCase):
    def test_session_parser_and_package_guard(self):
        sample = "Session:\tRUNNING\nWayland display:\twayland-2\n"
        self.assertTrue(play.session(sample, "RUNNING", "wayland-2"))
        self.assertFalse(play.session(sample, "RUNNING", "wayland-1"))
        with self.assertRaises(ValueError) as caught:
            play.android("../bad package")
        self.assertEqual(str(caught.exception), "package")
        with self.assertRaises(ValueError):
            play.android("single")
        with tempfile.TemporaryDirectory() as t:
            import os
            from unittest import mock
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": t}):
                with self.assertRaises(ValueError) as caught:
                    play.android("com.example.app")
                self.assertIn(str(caught.exception), ("user session", "need game mode Wayland and D-Bus"))

    def test_non_linux_doctor_stops_cleanly(self):
        import os
        import subprocess
        import sys
        if os.name == "posix":
            self.skipTest("posix host may have a usable runtime")
        result = subprocess.run([sys.executable, "-B", "play.py", "doctor"], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 2)
        self.assertIn("STOP doctor", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
