"""Local, read-only checks and private backups. No raw device output in errors.

Backups contain identifiers and key material. Save them outside the repository,
on independent media, and never share them.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

from flash import probe, capture, state
from workshop import need, snapshot, digest, G

ROOT = Path(__file__).resolve().parent
PARTS = {"boot_a": 96*2**20, "boot_b": 96*2**20, "init_boot_a": 8*2**20,
         "init_boot_b": 8*2**20, "persist": 32*2**20, "misc": 2**20, "metadata": 64*2**20,
         "modemst1": 4*2**20, "modemst2": 4*2**20, "fsg": 4*2**20, "fsc": 131072}
LUN = "/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc/attributes/boot_lun_enabled"
SUPER_BYTES = 13958643712
GPT_NAMES = tuple("gpt_%s%d.bin" % (side, i) for i in range(6) for side in ("main", "backup"))
DEV = r"/dev/block/[A-Za-z0-9_./-]+"
SAFE_CMD = re.compile(
    r"^(?:id -u"
    r"|cat /sys/[A-Za-z0-9_./-]+"
    r"|sha256sum " + DEV +
    r"|blockdev --getss " + DEV +
    r"|blockdev --getsize64 " + DEV +
    r"|dd if=" + DEV + r" bs=[0-9]+[MK]?(?: skip=[0-9]+)?(?: count=[0-9]+)? 2>/dev/null)$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def fastboot(read):
    fields = {k: read(k) for k in ("product", "is-userspace", "current-slot", "unlocked",
              "slot-unbootable:b", "slot-successful:b", "slot-unbootable:a")}
    need(fields["product"] == "kirby" and fields["is-userspace"] == "no", "not hardware bootloader")
    need(fields["current-slot"] in ("a", "b") and fields["unlocked"] in ("yes", "no"),
         "unknown slot or lock")
    need(fields["slot-unbootable:b"] == "no" and fields["slot-successful:b"] == "yes",
         "B not healthy")
    need(fields["slot-unbootable:a"] in ("yes", "no"), "unknown A")
    return fields


def loader():
    def run(*args):
        p = subprocess.run(["fastboot", *args], timeout=10, capture_output=True)
        need(p.returncode == 0 and b"FAILED" not in p.stderr+p.stdout, "fastboot failure")
        return (p.stdout+b"\n"+p.stderr).decode(errors="replace")
    lines = run("devices").strip().splitlines()
    need(len(lines) == 1 and re.fullmatch(r"[A-Za-z0-9]+\s+fastboot", lines[0]), "one device required")
    serial = lines[0].split()[0]

    def read(name):
        value = run("-s", serial, "getvar", name)
        match = re.findall(r"(?m)^(?:\(bootloader\)\s*)?"+re.escape(name)+r":\s*(\S+)", value)
        need(len(match) == 1, "unknown variable")
        return match[0]
    fields = fastboot(read)
    facts = state.fastboot_facts(fields)
    print(fields)
    print("State:", state.evaluate(facts))
    print("Read only. Check physical identity, target phase and slot separately.")


class Transport:
    """One pinned USB transport. Read-only root commands only."""

    def __init__(self, adb=probe.adb, runner=subprocess.run):
        self.tid = None
        self._adb = adb
        self._run = runner

    def _pin(self, tid):
        need(self.tid in (None, tid), "USB transport changed")
        self.tid = tid

    def run(self, *args):
        if args and args[0] == "-t":
            need(len(args) > 1, "transport")
            self._pin(args[1])
        return self._adb(*args)

    def call(self, argv, **kw):
        need(argv[:1] == ["adb"], "adb only")
        if len(argv) > 2 and argv[1] == "-t":
            self._pin(argv[2])
        return self._run(argv, **kw)

    def root(self, cmd, timeout=30):
        need(self.tid is not None, "transport")
        need(SAFE_CMD.fullmatch(cmd) is not None, "unsupported root command")
        p = self._run(["adb", "-t", self.tid, "exec-out", "su", "-c", "'"+cmd+"'"],
                      capture_output=True, timeout=timeout)
        need(p.returncode == 0 and not p.stderr, "root read failed")
        return p.stdout

    def ready(self):
        r = probe.probe(self.run)
        need(probe.ok(r) and r["lock"] == "unlocked", "expected unlocked CN184 B")
        need(self.root("id -u").strip() == b"0"
             and int(self.root("cat "+LUN).strip(), 0) == 2,
             "need root and boot LUN 2")

    def checksum(self, dev):
        response = self.root("sha256sum "+dev, 480).split()
        need(len(response) == 2 and re.fullmatch(b"[0-9a-f]{64}", response[0]),
             "device hash failed")
        return response[0].decode()


def regular(path):
    try:
        st = os.lstat(path)
    except OSError:
        raise ValueError("missing file") from None
    need(stat.S_ISREG(st.st_mode), "not a regular file")
    need(not (getattr(st, "st_file_attributes", 0) & 0x400), "reparse point")
    return path


def outside_repo(folder):
    resolved = folder.resolve()
    need(resolved != ROOT and ROOT not in resolved.parents, "keep private data outside repo")
    return resolved


def save(folder, tr=None, parts=None):
    parts = PARTS if parts is None else parts
    folder = Path(folder)
    os.umask(0o077)
    need(not folder.exists() and not folder.is_symlink(), "choose a new backup folder")
    parent = folder.parent.resolve()
    need(parent.is_dir(), "parent folder missing")
    outside_repo(folder)
    need(shutil.disk_usage(parent).free > G, "need at least 1 GiB free")
    tr = tr or Transport()
    complete = False
    try:
        tr.ready()
        need(capture.capture(folder, tr.run, tr.call) == 0, "GPT")
        snapshot(folder)
        for name, size in parts.items():
            path = folder/(name+".img")
            dev = "/dev/block/by-name/"+name
            need(int(tr.root("blockdev --getsize64 "+dev)) == size, "partition length")
            data = tr.root("dd if="+dev+" bs=1M 2>/dev/null", 120)
            need(len(data) == size and hashlib.sha256(data).hexdigest() == tr.checksum(dev),
                 "partition changed or incomplete")
            with path.open("xb") as f:
                f.write(data)
            need(digest(path) == hashlib.sha256(data).hexdigest(), "backup readback")
            del data
        need(int(tr.root("blockdev --getsize64 /dev/block/by-name/super")) == SUPER_BYTES,
             "super size")
        h = tr.checksum("/dev/block/by-name/super")
        need(HEX64.fullmatch(h) is not None, "super hash")
        tr.ready()
        files = sorted(folder.iterdir(), key=lambda p: p.name)
        need(len(files) == len(parts)+12, "unexpected contents")
        need({p.name for p in files} == {k+".img" for k in parts} | set(GPT_NAMES),
             "unexpected contents")
        with (folder/"super.sha256").open("x", encoding="ascii") as f:
            f.write(h+"\n")
        with (folder/"SHA256SUMS").open("x", encoding="ascii") as manifest:
            for file in files:
                manifest.write(digest(file)+"  "+file.name+"\n")
            manifest.flush()
            os.fsync(manifest.fileno())
        complete = True
        print("F3: %d private files verified. super hash only. Keep offline; not a full recovery image."
              % (len(files)+2))
    except BaseException:
        if not complete and folder.is_dir() and not (folder/"SHA256SUMS").exists():
            try:
                (folder/"INCOMPLETE").write_text("backup did not finish; discard\n", encoding="ascii")
            except OSError:
                pass
        raise


def verify(folder, parts=None):
    parts = PARTS if parts is None else parts
    folder = Path(folder)
    need(folder.is_dir() and not folder.is_symlink(), "invalid backup directory")
    outside_repo(folder)
    snapshot(folder)
    manifest = (folder/"SHA256SUMS").read_text(encoding="ascii").splitlines()
    expected = set(k+".img" for k in parts) | set(GPT_NAMES)
    need(len(manifest) == len(expected), "incomplete manifest")
    need({p.name for p in folder.iterdir()} == expected | {"SHA256SUMS", "super.sha256"},
         "unexpected or missing files")
    seen = set()
    for line in manifest:
        if line.count("  ") != 1:
            raise ValueError("invalid manifest line")
        h, name = line.split("  ")
        need(HEX64.fullmatch(h) is not None, "invalid manifest digest")
        need(name in expected and name not in seen, "manifest entry invalid or duplicated")
        seen.add(name)
        need(digest(regular(folder/name)) == h, "backup mismatch")
    need(seen == expected, "incomplete manifest")
    for k, n in parts.items():
        need(regular(folder/(k+".img")).stat().st_size == n, "backup size mismatch")
    super_hash = (folder/"super.sha256").read_text(encoding="ascii")
    need(re.fullmatch(r"[0-9a-f]{64}\n", super_hash) is not None, "missing super hash")
    print("F3: offline backup checks passed. Restore test still required.")


def protected(folder, tr=None, parts=None):
    parts = PARTS if parts is None else parts
    verify(folder, parts)
    for name in ("boot_b", "init_boot_b", "init_boot_a"):
        need(name in parts, "protected partition not in backup scope")
    tr = tr or Transport()
    tr.ready()
    for part in ("super", "boot_b", "init_boot_b", "init_boot_a"):
        h = ((folder/"super.sha256").read_text(encoding="ascii").strip() if part == "super"
             else digest(folder/(part+".img")))
        need(h == tr.checksum("/dev/block/by-name/"+part), "protected Android partition changed")
    tr.ready()
    print("F5: Android super, boot_b and both init_boot unchanged.")


def host():
    state_map = {k: bool(shutil.which(k)) for k in ("adb", "fastboot", "git")}
    free = shutil.disk_usage(Path.cwd()).free
    print(state_map, "Python", sys.version.split()[0], "free GiB", free//2**30)
    need(sys.version_info >= (3, 9) and state_map["adb"] and state_map["fastboot"],
         "host tools missing")
    need(free > G, "need at least 1 GiB free")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="op", required=True)
    sub.add_parser("host")
    sub.add_parser("loader")
    for key in ("save", "verify", "protected"):
        sub.add_parser(key).add_argument("folder", type=Path)
    args = cli.parse_args()
    try:
        if args.op == "host":
            host()
        elif args.op == "loader":
            loader()
        else:
            {"save": save, "verify": verify, "protected": protected}[args.op](args.folder)
    except (ValueError, OSError, subprocess.SubprocessError):
        # Never echo subprocess output, serials, paths or malformed input.
        print("STOP", args.op, "(check RUNBOOK.md; discard incomplete results)")
        sys.exit(2)
