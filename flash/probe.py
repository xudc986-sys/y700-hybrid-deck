"""Read only selected Android properties. Never print adb output or identifiers."""
import json
import re
import subprocess
import sys

BUILD = "TB321FU_CN_OPEN_USER_Q00002.0_W_ZUI_17.5.10.184_ST_260208"
NOISE = re.compile(r"^\* daemon (not running|started successfully|started successfully as root).*$")
TCP_SERIAL = re.compile(r"^(?:[0-9a-fA-F:.]+|\[[0-9a-fA-F:]+\]):\d+$")


class ProbeError(ValueError):
    """Short reason code; never contains raw adb output or a serial."""


def adb(*args):
    p = subprocess.run(["adb", *args], capture_output=True, timeout=12)
    if p.returncode:
        raise ProbeError("adb failed")
    return p.stdout.decode("utf-8", errors="replace").strip()


def _device(run):
    """Parse `adb devices -l`; allow only daemon notices before the header."""
    text = run("devices", "-l")
    lines = text.splitlines()
    heads = [i for i, line in enumerate(lines) if line.strip() == "List of devices attached"]
    if len(heads) != 1:
        raise ProbeError("no single device list header")
    for line in lines[:heads[0]]:
        if line.strip() and not NOISE.match(line.strip()):
            raise ProbeError("unexpected adb output before header")
    rows = [line.strip() for line in lines[heads[0] + 1:] if line.strip()]
    if len(rows) != 1:
        raise ProbeError("need exactly one device")
    parts = rows[0].split()
    if len(parts) < 2:
        raise ProbeError("malformed device line")
    serial, state = parts[0], parts[1]
    if state != "device":
        raise ProbeError("device state " + state)
    fields = {}
    for token in parts[2:]:
        if ":" in token:
            key, value = token.split(":", 1)
            fields[key] = value
    transport = fields.get("transport_id", "")
    if not transport.isdigit():
        raise ProbeError("missing transport id")
    if serial.startswith("emulator-") or fields.get("product", "").startswith("sdk_"):
        link = "emulator"
    elif "usb" in fields:
        link = "usb"
    elif TCP_SERIAL.match(serial):
        link = "tcp"
    else:
        link = "unknown"
    return transport, link


def probe(run=adb):
    transport, link = _device(run)

    def shell(*args):
        return run("-t", transport, "shell", *args)

    def prop(key):
        return shell("getprop", key)

    report = {"usb": link == "usb", "link": link,
              "needs_verification": link == "unknown",
              "model_match": False, "cn184": False, "booted": False,
              "slot": "unknown", "android_b": False, "lock": "unknown",
              "ota0_idle": False, "ota1_idle": False, "stable": False,
              "panel": "manual", "capacity": "manual"}
    if prop("ro.product.model") != "TB321FU":
        return report
    report["model_match"] = True
    slot = prop("ro.boot.slot_suffix")
    report["slot"] = {"_a": "a", "_b": "b"}.get(slot, "unknown")
    report["android_b"] = slot == "_b"
    lock = (prop("ro.boot.flash.locked"), prop("ro.boot.verifiedbootstate"))
    report["lock"] = {("1", "green"): "locked", ("0", "orange"): "unlocked"}.get(lock, "unknown")
    report["cn184"] = prop("ro.build.version.incremental") == BUILD
    report["booted"] = prop("sys.boot_completed") == "1"
    for i in range(2):
        raw = shell("lpdump", "--slot=" + str(i))
        states = re.findall(r"(?m)^\s*Update state:\s*(\S+)\s*$", raw)
        report["ota%d_idle" % i] = (raw.startswith("Slot %d:" % i)
                                    and "virtual_ab_device" in raw and states == ["none"])
    report["stable"] = prop("ro.boot.slot_suffix") == slot
    if _device(run)[0] != transport:
        raise ProbeError("transport changed")
    return report


def ok(report):
    keys = "model_match cn184 booted android_b ota0_idle ota1_idle stable usb"
    return (all(report.get(k) is True for k in keys.split())
            and report.get("link") == "usb"
            and report.get("lock") in ("locked", "unlocked"))


if __name__ == "__main__":
    try:
        result = probe()
    except (ProbeError, ValueError, OSError, subprocess.SubprocessError):
        print("STOP F0: check adb, one authorized USB device and lpdump access.")
        sys.exit(2)
    print(json.dumps(result))
    print("F0: verify panel, capacity and B health manually." if ok(result) else "STOP F0")
    sys.exit(0 if ok(result) else 2)
