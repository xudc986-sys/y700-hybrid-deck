"""Local, read-only checks. No raw device output. No passwords or bootloader commands that write."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from flash import probe, capture
from workshop import need, snapshot, digest, G

PARTS = {"boot_a": 96*2**20, "boot_b": 96*2**20, "init_boot_a": 8*2**20,
         "init_boot_b": 8*2**20, "persist": 32*2**20, "misc": 2**20, "metadata": 64*2**20,
         "modemst1": 4*2**20, "modemst2": 4*2**20, "fsg": 4*2**20, "fsc": 131072}
LUN = "/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc/attributes/boot_lun_enabled"


def fastboot(read):
    fields = {k: read(k) for k in ("product", "is-userspace", "current-slot", "unlocked",
              "slot-unbootable:b", "slot-successful:b", "slot-unbootable:a")}
    need(fields["product"] == "kirby" and fields["is-userspace"] == "no", "not hardware bootloader")
    need(fields["current-slot"] in ("a","b") and fields["unlocked"] in ("yes","no"),
         "unknown slot or lock")
    need(fields["slot-unbootable:b"] == "no" and fields["slot-successful:b"] == "yes",
         "B not healthy")
    need(fields["slot-unbootable:a"] in ("yes","no"), "unknown A")
    return fields


def loader():
    def run(*args):
        p = subprocess.run(["fastboot",*args],timeout=10,capture_output=True)
        need(p.returncode == 0 and b"FAILED" not in p.stderr+p.stdout, "fastboot failure")
        return (p.stdout+b"\n"+p.stderr).decode(errors="replace")
    lines = run("devices").strip().splitlines()
    need(len(lines) == 1 and re.fullmatch(r"[A-Za-z0-9]+\s+fastboot",lines[0]), "one device required")
    serial = lines[0].split()[0]

    def read(name):
        value = run("-s",serial,"getvar",name)
        match = re.findall(r"(?m)^(?:\(bootloader\)\s*)?"+re.escape(name)+r":\s*(\S+)",value)
        need(len(match) == 1, "unknown variable")
        return match[0]
    print(fastboot(read))
    print("Read only. Check physical identity, target phase and slot separately.")


class Transport:
    def __init__(self):
        self.tid = None

    def run(self,*args):
        if args[0] == "-t":
            need(self.tid in (None,args[1]), "USB transport changed")
            self.tid = args[1]
        return probe.adb(*args)

    def root(self,cmd,timeout=30):
        need(self.tid is not None, "transport")
        p = subprocess.run(["adb","-t",self.tid,"exec-out","su","-c","'"+cmd+"'"],
                           capture_output=True, timeout=timeout)
        need(p.returncode == 0 and not p.stderr, "root read failed")
        return p.stdout

    def ready(self):
        r = probe.probe(self.run)
        need(probe.ok(r) and r["lock"] == "unlocked", "expected unlocked CN184 B")
        need(self.root("id -u").strip() == b"0" and int(self.root("cat "+LUN).strip(),0) == 2,
             "need root and boot LUN 2")

    def checksum(self,dev):
        response = self.root("sha256sum "+dev, 480).split()
        need(response and re.fullmatch(b"[0-9a-f]{64}",response[0]), "device hash failed")
        return response[0].decode()


def save(folder):
    os.umask(0o077)
    need(shutil.disk_usage(folder.resolve().parent).free > G, "need 1 GiB free")
    tr = Transport()
    tr.ready()
    need(capture.capture(folder,tr.run) == 0, "GPT")
    snapshot(folder)
    for name,size in PARTS.items():
        path = folder/(name+".img")
        dev = "/dev/block/by-name/"+name
        need(int(tr.root("blockdev --getsize64 "+dev)) == size, "partition length")
        data = tr.root("dd if="+dev+" bs=1M 2>/dev/null",120)
        need(len(data) == size and hashlib.sha256(data).hexdigest() == tr.checksum(dev),
             "partition changed or incomplete")
        with path.open("xb") as f:
            f.write(data)
        need(digest(path) == hashlib.sha256(data).hexdigest(),"backup readback")
        del data
    need(int(tr.root("blockdev --getsize64 /dev/block/by-name/super")) == 13958643712, "super size")
    h = tr.checksum("/dev/block/by-name/super")
    tr.ready()
    files = sorted(folder.iterdir())
    need(len(files) == 23, "unexpected contents")
    with (folder/"SHA256SUMS").open("x",encoding="ascii") as manifest:
        for file in files:
            manifest.write(digest(file)+"  "+file.name+"\n")
    with (folder/"super.sha256").open("x",encoding="ascii") as f:
        f.write(h+"\n")
    print("F3: 23 private files verified. super hash only. Keep offline; not a full recovery image.")


def verify(folder):
    snapshot(folder)
    manifest = (folder/"SHA256SUMS").read_text(encoding="ascii").splitlines()
    expected = set(k+".img" for k in PARTS) | {"gpt_%s%d.bin"%(s,i)
               for s in ("main","backup") for i in range(6)}
    need(len(manifest) == len(expected), "incomplete manifest")
    for line in manifest:
        h, name = line.split("  ")
        need(name in expected and digest(folder/name) == h, "backup mismatch")
        expected.remove(name)
    need(not expected and all((folder/(k+".img")).stat().st_size == n for k,n in PARTS.items()),
         "backup size mismatch")
    need(re.fullmatch("[0-9a-f]{64}",(folder/"super.sha256").read_text(encoding="ascii").strip()),
         "missing super hash")
    print("F3: offline backup checks passed. Restore test still required.")


def protected(folder):
    verify(folder)
    tr = Transport()
    tr.ready()
    for part in ("super","boot_b","init_boot_b","init_boot_a"):
        h = ((folder/"super.sha256").read_text(encoding="ascii").strip() if part=="super"
             else digest(folder/(part+".img")))
        need(h == tr.checksum("/dev/block/by-name/"+part), "protected Android partition changed")
    tr.ready()
    print("F5: Android super, boot_b and both init_boot unchanged.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="op",required=True)
    sub.add_parser("host")
    sub.add_parser("loader")
    for key in ("save","verify","protected"):
        sub.add_parser(key).add_argument("folder",type=Path)
    args = cli.parse_args()
    try:
        if args.op == "host":
            state = {k: bool(shutil.which(k)) for k in ("adb","fastboot","git")}
            print(state, "Python", sys.version.split()[0])
            need(sys.version_info >= (3,9) and state["adb"] and state["fastboot"], "host tools missing")
        elif args.op == "loader":
            loader()
        else:
            {"save":save,"verify":verify,"protected":protected}[args.op](args.folder)
    except (ValueError, OSError, subprocess.SubprocessError):
        # Never echo subprocess output, serials, paths or malformed input.
        print("STOP", args.op, "(check RUNBOOK.md; discard incomplete results)")
        sys.exit(2)
