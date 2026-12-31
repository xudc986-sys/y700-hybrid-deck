"""Read only selected Android properties. Never print adb output or identifiers."""
import json
import re
import subprocess
import sys

BUILD = "TB321FU_CN_OPEN_USER_Q00002.0_W_ZUI_17.5.10.184_ST_260208"


def adb(*args):
    p = subprocess.run(["adb", *args], capture_output=True, timeout=12)
    if p.returncode:
        raise ValueError
    return p.stdout.decode("utf-8", errors="replace").strip()


def probe(run=adb):
    rows = run("devices", "-l").splitlines()
    if len(rows) != 2 or not rows[0].startswith("List of devices"):
        raise ValueError
    match = re.fullmatch(r"\S+\s+device\s+.*transport_id:(\d+)", rows[1].strip())
    if not match:
        raise ValueError

    def shell(*args):
        return run("-t", match[1], "shell", *args)

    def prop(key):
        return shell("getprop", key)

    if prop("ro.product.model") != "TB321FU":
        return {"model_match": False}
    slot = prop("ro.boot.slot_suffix")
    lock = (prop("ro.boot.flash.locked"), prop("ro.boot.verifiedbootstate"))
    state = {("1", "green"): "locked", ("0", "orange"): "unlocked"}.get(lock, "unknown")
    result = dict(model_match=True, cn184=prop("ro.build.version.incremental") == BUILD,
                  booted=prop("sys.boot_completed") == "1", android_b=slot == "_b",
                  lock=state, panel="manual", capacity="manual")
    for i in range(2):
        raw = shell("lpdump", f"--slot={i}")
        states = re.findall(r"(?m)^\s*Update state:\s*(\S+)\s*$", raw)
        result[f"ota{i}_idle"] = (raw.startswith(f"Slot {i}:")
                                  and "virtual_ab_device" in raw and states == ["none"])
    result["stable"] = prop("ro.boot.slot_suffix") == slot
    return result


def ok(report):
    keys = "model_match cn184 booted android_b ota0_idle ota1_idle stable"
    return all(report.get(k) is True for k in keys.split()) and report.get("lock") in ("locked", "unlocked")


if __name__ == "__main__":
    try:
        report = probe()
    except (ValueError, OSError, subprocess.SubprocessError):
        print("STOP F0: check adb, one authorized device and lpdump access.")
        sys.exit(2)
    print(json.dumps(report))
    print("F0: verify panel, capacity and B health manually." if ok(report) else "STOP F0")
    sys.exit(0 if ok(report) else 2)
