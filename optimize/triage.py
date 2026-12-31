"""Route a black-screen or startup symptom to the right task card.

Facts are booleans gathered by read-only local checks. Unknown or missing
facts are never treated as healthy.
"""

CARDS = ("F6", "O1", "O2", "O3", "O4", "O5", "O6")


def route(facts):
    if not isinstance(facts, dict):
        return "F0", "missing_facts"
    if facts.get("fastboot_only") is True:
        return "F6", "both_slots_fastboot"
    if facts.get("boot_logo") is False:
        return "F6", "no_boot_logo_check_power_and_bootloader"
    if facts.get("boot_logo") is None:
        return "F0", "boot_stage_unverified"
    if facts.get("grub_menu") is False:
        return "O1", "pre_grub_boot_chain"
    if facts.get("grub_menu") is None:
        return "F0", "grub_stage_unverified"
    if facts.get("panel_error") is True or facts.get("logind_failed") is True:
        return "O1", "panel_or_logind_init"
    if facts.get("gamescope_assert") is True:
        return "O1", "gamescope_session_crash"
    kde = facts.get("kde_desktop")
    steam = facts.get("steam_running")
    if kde is True and steam is False:
        return "O2", "desktop_ok_steam_not_running"
    if steam is True:
        if facts.get("steam_icon_stuck") is True:
            return "O2", "steam_icon_stuck"
        if facts.get("stream_input_missing") is True:
            return "O3", "streaming_controller_missing"
        if facts.get("android_app_issue") is True:
            return "O4", "android_app_issue"
        if facts.get("touch_issue") is True:
            return "O5", "touch_issue"
        return "O6", "steam_running_no_listed_symptom"
    return "O1", "session_state_unverified"


def main(argv=None):
    import json
    import sys
    if len(argv or []) > 0:
        print("usage: python -m unittest tests/test_optimize.py (reads JSON from stdin)")
        return 2
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        print("STOP: give a JSON object of boolean facts")
        return 2
    card, reason = route(data)
    print(card, reason)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
