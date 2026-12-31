"""Classify Steam startup log lines into startup wait causes.

Only aggregate timings and a short code are returned; raw lines are never
printed. Works offline on synthetic or pasted log excerpts.
"""
import argparse
import re
import sys

LOGIN = re.compile(r"Logged On|Login Success|logged in successfully|LoggedIn", re.I)
LOAD = re.compile(r"LoadDynamicUserData")
STORE = re.compile(r"DynamicUserStore")
REMAINING = re.compile(r"Remaining services", re.I)
TIME = re.compile(r"(?:^|[\s\[])(\d{1,2}):(\d\d):(\d\d)(?:[\s.\]])")


def _seconds(line):
    match = TIME.search(line)
    if not match:
        return None
    h, m, s = (int(x) for x in match.groups())
    return h * 3600 + m * 60 + s


def classify(text):
    events = []
    for number, line in enumerate(text.splitlines()):
        sec = _seconds(line)
        for kind, pattern in (("login", LOGIN), ("load", LOAD), ("store", STORE),
                              ("remaining", REMAINING)):
            if pattern.search(line):
                events.append((number, sec, kind, line))
    logins = [e for e in events if e[2] == "login"]
    if not logins:
        return {"code": "no_login", "blocked": False, "seconds": None}
    login_line, login_sec, _, _ = logins[0]
    later = [e for e in events if e[0] > login_line]
    if not later:
        return {"code": "no_service_data", "blocked": False, "seconds": None}

    def duration(event):
        return None if login_sec is None or event[1] is None else max(0, event[1] - login_sec)

    pending = [e for e in later if e[2] == "remaining" and STORE.search(e[3])]
    store = [e for e in later if e[2] == "store"]
    remaining = [e for e in later if e[2] == "remaining"]
    if pending:
        return {"code": "store_blocked", "blocked": True, "seconds": duration(pending[0])}
    if store and remaining:
        last = remaining[-1]
        return {"code": "store_completed", "blocked": False, "seconds": duration(last)}
    if store and not remaining:
        return {"code": "store_started_no_summary", "blocked": False, "seconds": duration(store[0])}
    return {"code": "no_store_request", "blocked": False, "seconds": duration(later[-1])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", default="-")
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if args.log == "-" else open(args.log, encoding="utf-8", errors="replace").read()
    except OSError:
        print("STOP O2: log not readable")
        return 2
    result = classify(text)
    print("O2 store log:", result["code"], "blocked" if result["blocked"] else "not-blocked",
          "seconds", "unknown" if result["seconds"] is None else result["seconds"])
    return 0 if result["code"] in ("store_blocked", "store_completed", "no_store_request") else 2


if __name__ == "__main__":
    sys.exit(main())
