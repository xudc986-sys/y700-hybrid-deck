"""Local memory/PSI sampling and before/after comparison. Read-only, no root.

Missing metrics stay None and are reported as untested. No thresholds trigger
kills, cache drops or kernel changes.
"""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

MEM = re.compile(r"(?m)^(\w+):\s+(\d+)\s+kB")


def parse_sample(meminfo, psi=None):
    values = {k: int(v) for k, v in MEM.findall(meminfo)}
    total = values.get("MemTotal")
    avail = values.get("MemAvailable")
    used = None
    if total and avail is not None:
        used = round(100.0 - 100.0 * avail / total, 1)
    pressure = None
    if psi:
        match = re.search(r"some avg10=([0-9.]+)", psi)
        if match:
            pressure = float(match.group(1))
    return {"available_mib": None if avail is None else avail // 1024,
            "used_pct": used, "psi_some_avg10": pressure}


def read_local():
    meminfo = Path("/proc/meminfo").read_text()
    psi_path = Path("/proc/pressure/memory")
    psi = psi_path.read_text() if psi_path.exists() else None
    return parse_sample(meminfo, psi)


def summarize(series):
    def median(key):
        data = [s.get(key) for s in series if isinstance(s, dict) and s.get(key) is not None]
        return round(statistics.median(data), 2) if data else None

    return {"n": len(series), "available_mib": median("available_mib"),
            "used_pct": median("used_pct"), "psi_some_avg10": median("psi_some_avg10")}


def compare(before, after):
    a, b = summarize(before), summarize(after)
    result = {"before": a, "after": b, "delta": {}}
    for key in ("available_mib", "used_pct", "psi_some_avg10"):
        if a[key] is None or b[key] is None:
            result["delta"][key] = "untested"
        else:
            result["delta"][key] = round(b[key] - a[key], 2)
    return result


def load_jsonl(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    sub.add_parser("sample")
    cmp = sub.add_parser("compare")
    cmp.add_argument("before")
    cmp.add_argument("after")
    args = parser.parse_args(argv)
    try:
        if args.op == "sample":
            print(json.dumps(read_local()))
        else:
            print(json.dumps(compare(load_jsonl(args.before), load_jsonl(args.after))))
    except (OSError, ValueError, KeyError):
        print("STOP O6: sample or series unavailable; mark untested")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
