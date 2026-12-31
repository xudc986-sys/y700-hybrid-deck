"""Synthetic GPT snapshots with random identifiers. Never derived from a real device."""
from pathlib import Path
import struct
import uuid
import zlib

import workshop as w

LUN_END = w.LUN_END
NAMES = w.NAMES


def table_bytes(lun):
    return w.mock_table(lun)


def write_pair(folder, lun, table, uid=None):
    folder = Path(folder)
    end = LUN_END[lun]
    uid = uid or uuid.uuid4().bytes
    for side, secondary in (("main", False), ("backup", True)):
        head = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
            end if secondary else 1, 1 if secondary else end, 6, end - 5, uid,
            end - 4 if secondary else 2, len(table) // 128, 128, zlib.crc32(table)))
        struct.pack_into("<I", head, 16, zlib.crc32(head))
        h, data = bytes(head).ljust(4096, b"\0"), table.ljust(16384, b"\0")
        (folder / ("gpt_%s%d.bin" % (side, lun))).write_bytes(
            data + h if secondary else bytes(4096) + h + data)


def gpt_bytes(lun, secondary=False, disk_id=None, table=None):
    table = table or w.mock_table(lun)
    pair = w.mock_pair(lun, disk_id, table)
    return pair["gpt_%s%d.bin" % ("backup" if secondary else "main", lun)]


def snapshot_bytes():
    return w.mock_bytes()


def write_snapshot(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in snapshot_bytes().items():
        (folder / name).write_bytes(data)
    return folder
