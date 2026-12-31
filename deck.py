"""Show a single runbook card. Offline, no device access."""
import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent


def detail(code):
    source = (ROOT / "RUNBOOK.md").read_text(encoding="utf-8")
    return next(part for part in re.split(r"(?m)^## ", source)
                if part.startswith(code + " ")).strip()


def card(code):
    folder = {"F": "flash", "O": "optimize"}[code[0]]
    source = (ROOT / folder / "steps.md").read_text(encoding="utf-8")
    return next(part for part in re.split(r"(?m)^## ", source)
                if part.startswith(code + " ")).strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", type=str.upper,
                        choices=[f"{s}{i}" for s in "FO" for i in range(8)])
    parser.add_argument("--handoff", action="store_true")
    parser.add_argument("--detail", action="store_true", help="show the procedure, never execute it")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    print(card(args.step))
    if args.detail:
        print("\n"+detail(args.step))
    if args.handoff:
        print(args.step, "| 已证实= | 阻塞= | 下一步= | 回退= | 仅脱敏摘要，重新核对写入授权")
