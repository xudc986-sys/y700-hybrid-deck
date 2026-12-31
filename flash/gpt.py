"""Validate offline TB321FU GPT pairs. No raw labels, GUIDs or paths in output."""
import argparse
from pathlib import Path
import struct
import sys
import zlib

BLOCK = 4096


def require(condition):
    if not condition:
        raise ValueError


def parse(buf, backup=False):
    require(len(buf) == BLOCK * (5 if backup else 6))
    h = buf[-BLOCK:] if backup else buf[BLOCK:2*BLOCK]
    magic, rev, size, crc, reserved, own, other, first, last, uid, pos, n, e, tc = (
        struct.unpack_from("<8sIIIIQQQQ16sQIII", h))
    require((magic, rev, size, reserved, e) == (b"EFI PART", 65536, 92, 0, 128))
    require(1 <= n <= 128 and zlib.crc32(h[:16]+bytes(4)+h[20:92]) == crc)
    end = own if backup else other
    require((other if backup else own) == 1 and 300 < end < 150000000)
    require(first == 6 and last == end-5 and pos == (end-4 if backup else 2))
    start = 0 if backup else 2*BLOCK
    table = buf[start:start+n*e]
    require(zlib.crc32(table) == tc)
    parts = {}
    ids = set()
    for i in range(0, len(table), e):
        row = table[i:i+e]
        if not any(row[:16]):
            continue
        a, b = struct.unpack_from("<QQ", row, 32)
        name = row[56:].decode("utf-16le").split("\0")[0]
        require(first <= a <= b <= last and name and name not in parts)
        require(any(row[16:32]) and row[16:32] not in ids)
        require(all(b < s or a > t for s, t in parts.values()))
        parts[name] = (a, b)
        ids.add(row[16:32])
    require(parts)
    return end, uid, table


def pair(folder, prefix, lun):
    copies = []
    for kind, backup in (("main", False), ("backup", True)):
        with (folder / f"{prefix}gpt_{kind}{lun}.bin").open("rb") as handle:
            copies.append(parse(handle.read(6*BLOCK+1), backup))
    require(copies[0] == copies[1])
    return copies[0]


def diff(current, old):
    end, uid, table = current
    require((end, uid, len(table)) == (old[0], old[1], len(old[2])))
    fields = {"types": (0,16), "ids": (16,32), "ranges": (32,48),
              "flags": (48,56), "names": (56,128)}
    return {k: sum(table[i+a:i+b] != old[2][i+a:i+b] for i in range(0,len(table),128))
            for k,(a,b) in fields.items()}


def check(folder, prefix="", baseline=None):
    changed = False
    for lun in range(6):
        try:
            value = pair(folder, prefix, lun)
            if baseline is not None:
                delta = diff(value, pair(baseline, prefix, lun))
                if any(delta.values()):
                    changed = True
                    print("STOP: LUN", lun, delta)
        except (OSError, ValueError, struct.error):
            print("STOP: missing, invalid or incompatible GPT at LUN", lun)
            return 2
    if changed:
        return 2
    print("6 GPT pairs consistent.", "No baseline. Structure only." if baseline is None
          else "No entry changes. Verify slot and UFS boot LUN separately.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--prefix", default="", choices=["", "A-", "B-"])
    parser.add_argument("--baseline", type=Path)
    sys.exit(check(**vars(parser.parse_args())))
