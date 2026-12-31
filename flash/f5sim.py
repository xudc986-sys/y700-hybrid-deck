"""Pure-file F5 rehearsal on a small synthetic disk. Never touches a real device.

It models the GPT write order (backup first, then main), readback and stop
conditions. Paths must be regular files inside a new work folder; symlinks,
reparse points and device paths are rejected.
"""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import struct
import sys
import uuid
import zlib

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flash import gpt
from workshop import candidate, need

BLOCK = 4096
END = 4095  # synthetic disk: 4096 blocks = 16 MiB, independent of any real LUN
BASE_ROWS = (("super", 10, 299), ("userdata", 300, 3800), ("demo", 3801, 4000))
PLAN_ROWS = (("super", 10, 299), ("userdata", 300, 1499),
             ("armada_esp", 1500, 1559), ("armada_root", 1560, 3799))


def _table(rows):
    table = bytearray(32 * 128)
    for i, (name, a, b) in enumerate(rows, 1):
        struct.pack_into("<16s16sQQQ72s", table, 128 * (i - 1), uuid.uuid4().bytes,
                         uuid.uuid4().bytes, a, b, 0, name.encode("utf-16le"))
    return bytes(table)


def _pair(table, disk_id):
    def header(own, other, pos):
        h = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
                      own, other, 6, END - 5, disk_id, pos, len(table) // 128, 128,
                      zlib.crc32(table)))
        struct.pack_into("<I", h, 16, zlib.crc32(h))
        return bytes(h).ljust(BLOCK, b"\0")
    data = table.ljust(4 * BLOCK, b"\0")
    return bytes(BLOCK) + header(1, END, 2) + data, data + header(END, 1, END - 4)


def _safe(path):
    raw = str(path)
    need(not raw.startswith(("\\\\.\\", "//./", "/dev/")), "device paths are not allowed")
    path = Path(path)
    need(not path.is_symlink(), "symlinks are not allowed")
    st = os.lstat(path)
    need(stat.S_ISREG(st.st_mode), "regular file required")
    need(not (getattr(st, "st_file_attributes", 0) & 0x400), "reparse point")
    return path


def _read_at(path, offset, count):
    with _safe(path).open("rb") as handle:
        handle.seek(offset)
        data = handle.read(count)
    need(len(data) == count, "short read")
    return data


def _write_at(path, offset, data):
    with _safe(path).open("r+b") as handle:
        handle.seek(offset)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def table_after(before_table):
    """Apply the planned layout change to one synthetic table."""
    table = bytearray(before_table)
    need(len(table) == 32 * 128, "table length")
    # userdata entry (index 2) only changes its end block.
    struct.pack_into("<Q", table, 1 * 128 + 40, PLAN_ROWS[1][2])
    for index, (name, a, b) in ((4, PLAN_ROWS[2]), (5, PLAN_ROWS[3])):
        need(not any(table[(index - 1) * 128:index * 128]), "target slot not empty")
        struct.pack_into("<16s16sQQQ72s", table, (index - 1) * 128,
                         uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le,
                         uuid.uuid4().bytes, a, b, 0, name.encode("utf-16le"))
    return bytes(table)


def check_transition(before_table, after_table):
    need(len(before_table) == len(after_table) == 32 * 128, "table length")
    need(before_table[:128] == after_table[:128], "protected entry changed")  # super
    k = 1 * 128  # userdata: only its end block may change
    need(before_table[k:k + 40] == after_table[k:k + 40]
         and before_table[k + 48:k + 128] == after_table[k + 48:k + 128], "userdata role changed")
    need(before_table[2 * 128:3 * 128] == after_table[2 * 128:3 * 128], "protected entry changed")
    names = [after_table[i * 128 + 56:(i + 1) * 128].decode("utf-16le").split("\0")[0]
             for i in range(3, 5)]
    need(names == ["armada_esp", "armada_root"], "new partition roles")
    need(not any(after_table[5 * 128:]), "extra entries added")


def prepare(workdir):
    workdir = Path(workdir)
    need(not workdir.exists() and not workdir.is_symlink(), "new work folder required")
    workdir.mkdir(mode=0o700)
    disk_id = uuid.uuid4().bytes
    before_table = _table(BASE_ROWS)
    after_table = table_after(before_table)
    check_transition(before_table, after_table)
    disk = workdir / "disk_lun0.bin"
    body = bytearray((END + 1) * BLOCK)
    main, backup = _pair(before_table, disk_id)
    body[:len(main)] = main
    body[(END - 4) * BLOCK:(END + 1) * BLOCK] = backup
    # Sentinel inside the protected demo partition; must never change.
    sentinel_bytes = (hashlib.sha256(disk_id + b"sentinel").digest() * 512)[:4 * BLOCK]
    body[3900 * BLOCK:3904 * BLOCK] = sentinel_bytes
    disk.write_bytes(bytes(body))
    _safe(disk)
    (workdir / "before_main.bin").write_bytes(main)
    (workdir / "before_backup.bin").write_bytes(backup)
    plan_main = candidate(main, after_table, False)
    plan_backup = candidate(backup, after_table, True)
    (workdir / "plan_main.bin").write_bytes(plan_main)
    (workdir / "plan_backup.bin").write_bytes(plan_backup)
    info = "%s\n%s\n%s\n" % (disk_id.hex(), hashlib.sha256(after_table).hexdigest(),
                             hashlib.sha256(sentinel_bytes).hexdigest())
    (workdir / "plan.sha256").write_text(info, encoding="ascii")
    return workdir


def _plan_checks(workdir):
    lines = (workdir / "plan.sha256").read_text().splitlines()
    disk_id = bytes.fromhex(lines[0])
    sentinel_hash = lines[2]
    before_main = (workdir / "before_main.bin").read_bytes()
    before_backup = (workdir / "before_backup.bin").read_bytes()
    plan_main = (workdir / "plan_main.bin").read_bytes()
    plan_backup = (workdir / "plan_backup.bin").read_bytes()
    before = gpt.parse(before_main, False), gpt.parse(before_backup, True)
    plan = gpt.parse(plan_main, False), gpt.parse(plan_backup, True)
    need(before[0] == before[1] and plan[0] == plan[1], "pair mismatch")
    need(before[0][0] == plan[0][0] == END and before[0][1] == plan[0][1] == disk_id,
         "disk identity changed")
    check_transition(before[0][2], plan[0][2])
    need(hashlib.sha256(_read_at(workdir / "disk_lun0.bin", 3900 * BLOCK, 4 * BLOCK)).hexdigest()
         == sentinel_hash, "protected region changed")
    return before, plan, (before_main, before_backup, plan_main, plan_backup)


def apply(workdir, interrupt=False):
    workdir = Path(workdir)
    disk = workdir / "disk_lun0.bin"
    (before, plan, files) = _plan_checks(workdir)
    before_main, before_backup, plan_main, plan_backup = files
    current_main = _read_at(disk, 0, 6 * BLOCK)
    current_backup = _read_at(disk, (END - 4) * BLOCK, 5 * BLOCK)
    resuming = current_main == before_main and current_backup == plan_backup
    need(resuming or (current_main == before_main and current_backup == before_backup),
         "live disk differs from baseline")
    # Write the backup table first, then the main table; never the reverse.
    if current_backup != plan_backup:
        _write_at(disk, (END - 4) * BLOCK, plan_backup)
    if interrupt:
        return "interrupted after backup write"
    _write_at(disk, 0, plan_main)
    need(_read_at(disk, (END - 4) * BLOCK, 5 * BLOCK) == plan_backup, "backup readback mismatch")
    need(_read_at(disk, 0, 6 * BLOCK) == plan_main, "main readback mismatch")
    after = gpt.parse(_read_at(disk, 0, 6 * BLOCK), False), gpt.parse(_read_at(disk, (END - 4) * BLOCK, 5 * BLOCK), True)
    need(after[0] == after[1] == plan[0], "written GPT pair mismatch")
    return "committed"


def verify(workdir):
    workdir = Path(workdir)
    disk = workdir / "disk_lun0.bin"
    before, plan, files = _plan_checks(workdir)
    try:
        current = (gpt.parse(_read_at(disk, 0, 6 * BLOCK), False),
                   gpt.parse(_read_at(disk, (END - 4) * BLOCK, 5 * BLOCK), True))
    except (ValueError, struct.error):
        need(False, "written GPT pair invalid")
    need(current[0] == current[1], "written GPT pair inconsistent")
    need(current[0] in (before[0], plan[0]), "written GPT matches neither baseline nor plan")
    return "committed" if current[0] == plan[0] else "unchanged"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="op", required=True)
    sub.add_parser("prepare").add_argument("workdir", type=Path)
    for key in ("apply", "verify"):
        p = sub.add_parser(key)
        p.add_argument("workdir", type=Path)
        if key == "apply":
            p.add_argument("--interrupt", action="store_true")
    args = cli.parse_args()
    try:
        if args.op == "prepare":
            prepare(args.workdir)
            print("F5 sim prepared: synthetic 16 MiB disk, random IDs. Offline only.")
        elif args.op == "apply":
            result = apply(args.workdir, args.interrupt)
            print("F5 sim apply:", result)
            if result != "committed":
                sys.exit(2)
        else:
            result = verify(args.workdir)
            print("F5 sim verify:", result)
            if result != "committed":
                sys.exit(2)
    except (OSError, ValueError, struct.error) as ex:
        print("STOP F5 sim:", str(ex) if type(ex) is ValueError and len(str(ex)) < 140
              else "invalid or tampered input")
        sys.exit(2)


if __name__ == "__main__":
    main()
