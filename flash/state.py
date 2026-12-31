"""Offline state classification shared by F0, F2, F3 and F6.

Facts are plain booleans, short enums or None. None means "not checked" and is
never treated as healthy. Contradictory facts are reported separately from
missing facts. This module never runs commands or reads devices.
"""

STATES = (
    "stock_locked_b",   # original locked Android on slot B, OTA idle
    "unlocked_b",       # unlocked Android on slot B, root not confirmed
    "rooted_b",         # unlocked rooted Android on slot B, no dual-boot GPT
    "installed_b",      # dual-boot installed, slot B current and active
    "selected_a",       # slot A armed, not rebooted: current still B, UFS boot LUN 1
    "booted_a",         # Armada A running from armada_root with ESP overrides
    "returned_b",       # Android B running again after a completed round trip
    "contradictory",    # facts conflict; stop and recheck
    "unknown",          # missing or unverified facts; stop
)

LOCKS = ("locked", "unlocked", "unknown")
STAGES = ("android", "fastboot", "linux")
# States in which it is safe to start a write or slot operation.
WRITE_STATES = frozenset(("rooted_b",))


def _slot(value):
    return value if value in ("a", "b") else None


def _bool(value):
    return value if isinstance(value, bool) else None


def android_facts(report, rooted=None, dual_boot=None, active_slot=None,
                  ufs_boot_lun=None, returned=None):
    """Normalize a flash/probe.py style report without device access."""
    if not isinstance(report, dict):
        return {"stage": "android"}
    slot = _slot(report.get("slot"))
    if slot is None and isinstance(report.get("android_b"), bool):
        slot = "b" if report["android_b"] else "a"
    return {
        "stage": "android",
        "product_ok": _bool(report.get("model_match")),
        "cn184": _bool(report.get("cn184")),
        "booted": _bool(report.get("booted")),
        "slot": slot,
        "lock": report.get("lock") if report.get("lock") in LOCKS else "unknown",
        "ota_idle": (True if report.get("ota0_idle") is True and report.get("ota1_idle") is True
                     else False if report.get("ota0_idle") is False or report.get("ota1_idle") is False
                     else None),
        "stable": _bool(report.get("stable")),
        "rooted": _bool(rooted),
        "dual_boot": _bool(dual_boot),
        "active_slot": _slot(active_slot),
        "ufs_boot_lun": ufs_boot_lun if ufs_boot_lun in (1, 2) else None,
        "returned": _bool(returned),
    }


def fastboot_facts(fields):
    """Normalize hardware bootloader variables read by checkpoint.loader()."""
    if not isinstance(fields, dict):
        return {"stage": "fastboot"}

    def yes(name):
        return {"yes": True, "no": False}.get(fields.get(name))

    def bootable(name):
        value = yes(name)
        return None if value is None else not value

    unlocked = {"yes": "unlocked", "no": "locked"}.get(fields.get("unlocked"), "unknown")
    return {
        "stage": "fastboot",
        "product_ok": (fields.get("product") == "kirby") if fields.get("product") else None,
        "hardware_fastboot": (fields.get("is-userspace") == "no") if fields.get("is-userspace") else None,
        "slot": _slot(fields.get("current-slot")),
        "active_slot": _slot(fields.get("active-slot")),
        "lock": unlocked,
        "b_bootable": bootable("slot-unbootable:b"),
        "b_successful": yes("slot-successful:b"),
        "a_bootable": bootable("slot-unbootable:a"),
        "a_successful": yes("slot-successful:a"),
        "ufs_boot_lun": fields.get("ufs_boot_lun") if fields.get("ufs_boot_lun") in (1, 2) else None,
        "returned": _bool(fields.get("returned")),
    }


def linux_facts(armada_root_ok=None, grub_override_ok=None, growpart_masked=None):
    """Normalize read-only checks made while Armada A is running."""
    return {
        "stage": "linux",
        "slot": "a",
        "lock": "unlocked",
        "armada_root_ok": _bool(armada_root_ok),
        "grub_override_ok": _bool(grub_override_ok),
        "growpart_masked": _bool(growpart_masked),
        "dual_boot": True,
    }


def evaluate(facts):
    """Return (state, reason). reason is a short code, never raw output."""
    if not isinstance(facts, dict):
        return "unknown", "missing_facts"
    stage = facts.get("stage")
    if stage not in STAGES:
        return "unknown", "missing_stage"

    if stage == "android":
        if facts.get("product_ok") is False:
            return "contradictory", "wrong_model"
        if facts.get("product_ok") is not True:
            return "unknown", "model_unverified"
        if facts.get("cn184") is False:
            return "contradictory", "wrong_build"
        if facts.get("cn184") is not True:
            return "unknown", "build_unverified"
        if facts.get("booted") is not True:
            return "unknown", "boot_not_completed"
        if facts.get("stable") is False:
            return "unknown", "slot_unstable"
        if facts.get("stable") is not True:
            return "unknown", "slot_unverified"
        if facts.get("ota_idle") is None:
            return "unknown", "ota_unverified"
        if facts.get("ota_idle") is False:
            return "unknown", "ota_active"
        lock = facts.get("lock")
        if lock not in ("locked", "unlocked"):
            return "unknown", "lock_unverified"
        slot = facts.get("slot")
        if slot not in ("a", "b"):
            return "unknown", "slot_unverified"
        if slot == "a":
            # Validated case is Android on B. Android on A is not this route.
            return "contradictory", "android_on_a"
        rooted, dual = facts.get("rooted"), facts.get("dual_boot")
        if lock == "locked":
            if rooted is True or dual is True:
                return "contradictory", "locked_with_root_or_install"
            return "stock_locked_b", "ok"
        # unlocked Android on B
        if dual is True:
            active = facts.get("active_slot")
            lun = facts.get("ufs_boot_lun")
            if facts.get("b_bootable") is False or facts.get("b_successful") is False:
                return "contradictory", "b_not_healthy"
            if active == "a":
                if lun is None:
                    return "unknown", "lun_unverified"
                if lun != 1:
                    return "contradictory", "selected_a_needs_lun1"
                return "selected_a", "ok"
            if active == "b":
                if lun is None:
                    return "unknown", "lun_unverified"
                if lun != 2:
                    return "contradictory", "installed_b_needs_lun2"
                return ("returned_b" if facts.get("returned") is True else "installed_b"), "ok"
            if active is None:
                return "unknown", "active_slot_unverified"
            return "contradictory", "unknown_active_slot"
        if rooted is True:
            return "rooted_b", "ok"
        return "unlocked_b", "ok"

    if stage == "fastboot":
        if facts.get("product_ok") is False:
            return "contradictory", "wrong_product"
        if facts.get("product_ok") is not True:
            return "unknown", "product_unverified"
        if facts.get("hardware_fastboot") is False:
            return "unknown", "fastbootd_not_hardware"
        if facts.get("hardware_fastboot") is not True:
            return "unknown", "loader_mode_unverified"
        lock = facts.get("lock")
        if lock not in ("locked", "unlocked"):
            return "unknown", "lock_unverified"
        slot = facts.get("slot")
        if slot not in ("a", "b"):
            return "unknown", "slot_unverified"
        if lock == "locked":
            if facts.get("a_bootable") is True and facts.get("a_successful") is True:
                return "contradictory", "locked_a_successful"
            if facts.get("b_bootable") is False or facts.get("b_successful") is False:
                return "unknown", "b_not_healthy"
            return "stock_locked_b", "ok"
        # unlocked hardware bootloader
        if facts.get("b_bootable") is False:
            return "contradictory", "b_not_bootable"
        if facts.get("b_successful") is False:
            # After a slot switch the bootloader may clear B's success flag until
            # Android boots and marks it again. Not healthy enough for a write.
            return "unknown", "b_success_pending"
        if facts.get("b_bootable") is None or facts.get("b_successful") is None:
            return "unknown", "b_unverified"
        lun = facts.get("ufs_boot_lun")
        active = facts.get("active_slot")
        if active is None:
            active = slot
        if active == "a":
            if lun is None:
                return "unknown", "lun_unverified"
            if lun != 1:
                return "contradictory", "selected_a_needs_lun1"
            return "selected_a", "ok"
        if active == "b":
            if slot == "a":
                return "contradictory", "slot_a_active_b"
            if lun is None:
                return "unknown", "lun_unverified"
            if lun != 2:
                return "contradictory", "b_needs_lun2"
            if facts.get("a_bootable") is None:
                return "unknown", "a_unverified"
            return ("returned_b" if facts.get("returned") is True else "installed_b"), "ok"
        return "contradictory", "unknown_active_slot"

    # linux / Armada A
    root_ok = facts.get("armada_root_ok")
    if root_ok is False:
        return "contradictory", "not_armada_root"
    if root_ok is not True:
        return "unknown", "root_unverified"
    grub = facts.get("grub_override_ok")
    if grub is False:
        return "contradictory", "esp_override_missing"
    if grub is not True:
        return "unknown", "esp_override_unverified"
    if facts.get("growpart_masked") is False:
        return "contradictory", "growpart_not_masked"
    if facts.get("growpart_masked") is None:
        return "unknown", "growpart_unverified"
    return "booted_a", "ok"


def classify(facts):
    return evaluate(facts)[0]


def allows_write(facts):
    """True only for a fully verified unlocked rooted Android B before install."""
    state, _ = evaluate(facts)
    return state in WRITE_STATES
