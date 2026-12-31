"""Show a single runbook card, or the next stop point from an anonymous state file.

Cards are text only; the `next` helper never executes them or builds shell commands.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from flash import state  # noqa: E402

CODES = [f"{s}{i}" for s in "FO" for i in range(8)]
ALLOWED_KEYS = {
    "stage", "product_ok", "cn184", "booted", "slot", "lock", "ota_idle", "stable",
    "rooted", "dual_boot", "active_slot", "ufs_boot_lun", "returned", "b_bootable",
    "b_successful", "a_bootable", "a_successful", "hardware_fastboot",
    "armada_root_ok", "grub_override_ok", "growpart_masked",
}
ENUMS = {"stage": {"android", "fastboot", "linux"}, "slot": {"a", "b"},
         "active_slot": {"a", "b"}, "lock": {"locked", "unlocked", "unknown"}}
MAX_STATE_BYTES = 4096
ROUTES = {
    "stock_locked_b": ("F2", "owner_unlock_material", "python flash/probe.py",
                       "locked B: read flash/unlock.md; do not write until unlocked"),
    "unlocked_b": ("F3", "root_and_gpt_backup", "python flash/probe.py",
                   "unlocked B: patch init_boot on device and save GPT backup"),
    "rooted_b": ("F4", "offline_gpt_plan", "python workshop.py plan <private-snapshot> --export <new-dir>",
                 "rooted B: offline plan only, no device writes"),
    "installed_b": ("F6", "slot_a_authorization", "python flash/probe.py",
                    "installed: switching needs separate owner approval"),
    "selected_a": ("F6", "reboot_and_verify", "python slot.py <baseline> <current> selected",
                   "selected A not rebooted: verify GPT before reboot"),
    "booted_a": ("O0", "game_mode_baseline", "python3 play.py doctor",
                 "Armada A: record baseline before changing anything"),
    "returned_b": ("O7", "cold_boot_both_slots", "python checkpoint.py protected <private-backup>",
                   "returned B: repeat both-direction cold boot checks"),
}


def detail(code):
    source = (ROOT / "RUNBOOK.md").read_text(encoding="utf-8")
    return next(part for part in re.split(r"(?m)^## ", source)
                if part.startswith(code + " ")).strip()


def card(code):
    folder = {"F": "flash", "O": "optimize"}[code[0]]
    source = (ROOT / folder / "steps.md").read_text(encoding="utf-8")
    return next(part for part in re.split(r"(?m)^## ", source)
                if part.startswith(code + " ")).strip()


def load_state(path):
    """Load a bounded, anonymous state file. Rejects unknown keys and long strings."""
    path = Path(path)
    resolved = path.resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        raise ValueError("keep state outside repo")
    if path.stat().st_size > MAX_STATE_BYTES:
        raise ValueError("state file too large")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("facts"), dict):
        raise ValueError("state needs node and facts")
    node = data.get("node", "")
    if node not in CODES:
        raise ValueError("unknown node")
    facts = {}
    for key, value in data["facts"].items():
        if key not in ALLOWED_KEYS:
            raise ValueError("unsupported state key")
        if isinstance(value, bool) or value is None:
            facts[key] = value
        elif key == "ufs_boot_lun" and value in (1, 2) and not isinstance(value, bool):
            facts[key] = value
        elif isinstance(value, str) and len(value) <= 16 and value in ENUMS.get(key, set()):
            facts[key] = value
        else:
            raise ValueError("bad state value for " + key)
    return node, facts


def next_step(path):
    node, facts = load_state(path)
    result, reason = state.evaluate(facts)
    if result in ROUTES:
        target, missing, command, why = ROUTES[result]
        return "%s | %s | %s | %s | %s" % (target, result, missing, command, why)
    return "%s | %s | %s | %s | %s" % (node, result, "resolve_" + reason,
                                       "python flash/probe.py", "stop: state not verified for writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", type=str.upper, choices=CODES + ["NEXT"])
    parser.add_argument("--state", type=Path, help="anonymous JSON state outside the repo")
    parser.add_argument("--handoff", action="store_true")
    parser.add_argument("--detail", action="store_true", help="show the procedure, never execute it")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.step == "NEXT":
        if args.state is None:
            parser.error("next needs --state FILE")
        try:
            print(next_step(args.state))
        except (OSError, ValueError, json.JSONDecodeError):
            print("STOP: state file rejected; keep only enumerated, anonymous values.")
            sys.exit(2)
        sys.exit(0)
    print(card(args.step))
    if args.detail:
        print("\n"+detail(args.step))
    if args.handoff:
        print(args.step, "| 已证实= | 阻塞= | 下一步= | 回退= | 仅脱敏摘要，重新核对写入授权")
