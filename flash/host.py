"""Read-only host readiness check. No device access, no downloads, no writes."""
import argparse
import json
from pathlib import Path
import shutil
import sys

REQUIRED = ("adb", "fastboot")
OPTIONAL = ("git",)
MIN_FREE = 1 << 30


def assess(which=shutil.which, disk_free=lambda p: shutil.disk_usage(p).free,
           version=None):
    version = tuple(sys.version_info[:2]) if version is None else tuple(version)
    tools = {name: bool(which(name)) for name in REQUIRED + OPTIONAL}
    problems = []
    if version < (3, 9):
        problems.append("python_too_old")
    for name in REQUIRED:
        if not tools[name]:
            problems.append(name + "_missing_from_PATH")
    free = disk_free(Path.cwd())
    if free <= MIN_FREE:
        problems.append("less_than_1GiB_free")
    return {"ok": not problems, "problems": problems, "python": "%d.%d" % version,
            "free_gib": free // (1 << 30), "tools": tools}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_known_args(argv)
    result = assess()
    print(json.dumps(result))
    if not result["ok"]:
        print("STOP F0: fix host readiness items:", ",".join(result["problems"]))
        return 2
    print("F0 host ready: add platform-tools to PATH in this process only if needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
