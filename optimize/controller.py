"""Read-only gamepad mapping check for the Y700 Moonlight case.

Parses /proc/bus/input/devices text only. Prints recommended one-shot Flatpak
environment arguments only when the exact physical Xbox and Steam virtual
device pair is present. Never changes devices or Steam Input.
"""
import argparse
import re
import sys

XBOX = ("045e", "02e0")
STEAM_VIRTUAL = ("28de", "11ff")
ARGS = (
    "SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=1",
    "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1",
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x045e/0x02e0",
    "SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT=0x28de/0x11ff",
)


def parse(text):
    devices = []
    current = {}

    def flush():
        if current.get("vendor") and current.get("product"):
            devices.append(dict(current))
        current.clear()

    for line in text.splitlines():
        if not line.strip():
            flush()
            continue
        match = re.match(r"^I:\s+(\S.*)$", line)
        if match:
            flush()
            detail = match.group(1).strip()
            current["name"] = detail
            for key in ("Vendor", "Product"):
                m = re.search(r"(?:^|\s)%s=([0-9A-Fa-f]+)(?:\s|$)" % key, detail)
                if m:
                    current[key.lower()] = m.group(1).lower()
        elif line.startswith("N:"):
            current["name"] = line.split("=", 1)[-1].strip(' "')
        else:
            for key in ("Vendor", "Product", "Handlers"):
                m = re.match(r"^%s=\s*(\S+)" % key, line.strip())
                if m:
                    current[key.lower()] = m.group(1).lower()
    flush()
    return [d for d in devices if d.get("vendor") and d.get("product")]


def decide(text):
    devices = parse(text)
    physical = [d for d in devices if (d["vendor"], d["product"]) == XBOX]
    virtual = [d for d in devices if (d["vendor"], d["product"]) == STEAM_VIRTUAL]
    if len(physical) == 1 and len(virtual) == 1:
        return "match", list(ARGS), "single-use Flatpak args only; revert by removing them"
    if not physical:
        return "no_physical", [], "expected Xbox 045e:02e0 not found; do not apply these args"
    if not virtual:
        return "no_virtual", [], "Steam virtual gamepad 28de:11ff not found; enable Steam Input first"
    return "ambiguous", [], "multiple matching devices; resolve before changing launch options"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default="/proc/bus/input/devices")
    args = parser.parse_args(argv)
    try:
        text = open(args.path, encoding="utf-8", errors="replace").read()
    except OSError:
        print("STOP O3: cannot read input device list on this system.")
        return 2
    verdict, extra, note = decide(text)
    print("O3 controller match:", verdict, "-", note)
    for item in extra:
        print("--env=" + item)
    return 0 if verdict == "match" else 2


if __name__ == "__main__":
    sys.exit(main())
