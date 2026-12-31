"""CN184 offline workshop. No device commands. Never accepts block devices as outputs."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import sys
import uuid
import zipfile
import zlib

from flash import gpt
from flash import state

G = 2**30
B = 4096
LUN_END = (123365375, 2047, 2047, 8191, 1572863, 8191)
NAMES = "proinfo lenovolock lenovocust lenovoraw ssd persist misc keystore frp super vbmeta_system_a vbmeta_system_b metadata rawdump pstoredump userdata".split()
TYPES = ["c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "0fc63daf-8483-4772-8e79-3d69d8477de4"]
STOCK = {
    "TB321FU_ZUX_1.5.10.184_Tool.7z": "cdcf92c1844797286376b0653103dfbd596320b1306ade6e853db9c27b4cec08",
    "init_boot.img": "b41b336a0aa9644c2037cf758132a54d2e5845368ce7954d9430c3d512918bbe",
}
RAW = {"armada_root.raw": 16*G, "armada_esp.img": G//4, "boot_a.img": 96*2**20}
SNAP = {f"gpt_{s}{i}.bin": (6 if s == "main" else 5)*B
        for i in range(6) for s in ("main", "backup")}


def need(value, message):
    if not value:
        raise ValueError(message)


def local(path, length=None):
    need(path.is_file() and not path.is_symlink(), "missing regular file")
    if length is not None:
        need(path.stat().st_size == length, "length mismatch")
    return path


def digest(path):
    h = hashlib.sha256()
    with local(path).open("rb") as f:
        for buf in iter(lambda: f.read(4*2**20), b""):
            h.update(buf)
    return h.hexdigest()


def same_files(left, right, require_independent=False):
    def files(root):
        need(root.is_dir() and not root.is_symlink(), "invalid backup directory")
        result = {}
        stack = [root]
        while stack:
            for item in stack.pop().iterdir():
                need(not item.is_symlink() and not (getattr(item.stat(), "st_file_attributes", 0) & 1024),
                     "link in backup")
                if item.is_dir():
                    stack.append(item)
                else:
                    result[item.relative_to(root)] = local(item)
        return result
    a, b = left.resolve(), right.resolve()
    need(a != b and a not in b.parents and b not in a.parents, "choose independent folders")
    if require_independent:
        need(os.stat(a).st_dev != os.stat(b).st_dev,
             "copies share one medium; use two independent devices")
    src, dst = files(a), files(b)
    need(src and src.keys() == dst.keys(), "missing or extra files")
    for key in src:
        need(not src[key].samefile(dst[key]) and digest(src[key]) == digest(dst[key]), "copy mismatch")
    print("Matching files:", len(src), "bytes:", sum(p.stat().st_size for p in src.values()))
    print("Verify independent media and app-level restore separately.")


def apks(folder):
    """Check a folder of pulled APK files: valid archives, base present, splits kept."""
    folder = Path(folder)
    need(folder.is_dir() and not folder.is_symlink(), "apk folder required")
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".apk")
    need(all(not p.is_symlink() and p.is_file() for p in files), "regular apk files only")
    need(files, "no apk files")
    for p in files:
        need(p.stat().st_size > 0 and zipfile.is_zipfile(p), "invalid apk archive")
        with zipfile.ZipFile(p) as z:
            need("AndroidManifest.xml" in z.namelist()
                 and z.getinfo("AndroidManifest.xml").file_size > 0, "apk manifest missing")
    bases = [p for p in files if not p.name.lower().startswith("split_")]
    splits = [p for p in files if p.name.lower().startswith("split_")]
    need(len(bases) == 1, "need exactly one base apk with its splits")
    need(bases[0].name.lower() == "base.apk", "base apk must be named base.apk")
    print("APK set: 1 base,", len(splits), "splits. Install the whole set with adb install-multiple.")
    return len(files)


def init_boot_pair(stock, patched, stock_digest=STOCK["init_boot.img"]):
    """Check roles of the original and Magisk-patched init_boot images."""
    stock = local(stock, 8 * 2**20)
    patched = local(patched, 8 * 2**20)
    need(not stock.samefile(patched), "stock and patched must be separate files")
    need(digest(stock) == stock_digest, "stock init_boot hash mismatch")
    need(stock.read_bytes()[:8] == b"ANDROID!", "stock is not an Android boot image")
    need(patched.read_bytes()[:8] == b"ANDROID!", "patched is not an Android boot image")
    need(digest(patched) != stock_digest, "patched file equals stock; Magisk did not patch")
    print("init_boot roles ok: stock matches pinned hash; patched differs and is 8 MiB.")
    return True


def decode(table):
    result = {}
    for at in range(0, len(table), 128):
        entry = table[at:at+128]
        if any(entry[:16]):
            name = entry[56:].decode("utf-16le").split("\0")[0]
            result[name] = (at//128+1, *struct.unpack_from("<QQ", entry, 32))
    return result


def snapshot(folder):
    for name, length in SNAP.items():
        local(folder/name, length)
    disks = [gpt.pair(folder, "", i) for i in range(6)]
    need(tuple(x[0] for x in disks) == LUN_END, "LUN sizes differ")
    boot = decode(disks[4][2])
    for name, pos in {"boot_a": (11,112006,136581), "boot_b": (41,454454,479029),
                      "init_boot_b": (56,674870,676917)}.items():
        need(boot.get(name) == pos, "boot mapping differs")
    need(disks[4][2][40*128+54] & 0xc4 == 0x44 and not disks[4][2][10*128+54] & 4,
         "expected successful B and inactive A")
    return disks


def layout(table, gib):
    parts = decode(table)
    need(len(table) == 32*128 and list(parts) == NAMES and not any(table[16*128:]),
         "not the original stock layout")
    need(parts["super"] == (10,90504,3498375) and parts["userdata"] == (16,3613096,123365370),
         "stock geometry differs")
    need(gib in (20, 300), "unsupported case")
    _, start, last = parts["userdata"]
    boundary = start + gib*(G//B)
    esp = ((boundary+255)//256)*256
    root = esp + G//4//B
    need(last-root+1 >= 16*G//B, "root too small")
    return {"userdata": (16,start,boundary-1), "armada_esp": (17,esp,root-1),
            "armada_root": (18,root,last)}


def check_transition(old, new, gib):
    expected = layout(old[0][2], gib)
    need(old[1:] == new[1:] and old[0][:2] == new[0][:2], "unexpected LUN or identity change")
    a, b = old[0][2], new[0][2]
    k = 15*128+40
    need(len(a) == len(b) and a[:k] == b[:k] and a[k+8:16*128] == b[k+8:16*128]
         and not any(b[18*128:]), "protected entries changed")
    need(decode(b) == {**decode(a), **expected}, "layout mismatch")
    for i, kind in enumerate(TYPES, 16):
        row = b[i*128:(i+1)*128]
        need(row[:16] == uuid.UUID(kind).bytes_le and not any(row[48:56]), "type or flags mismatch")


def candidate(data, target, backup):
    # Only LUN0, fixed stock profile. Preserve protective MBR, disk ID and unused padding.
    raw = bytearray(data)
    head, offset = (4*B,0) if backup else (B,2*B)
    raw[offset:offset+len(target)] = target
    struct.pack_into("<I", raw, head+88, zlib.crc32(target))
    struct.pack_into("<I", raw, head+16, 0)
    struct.pack_into("<I", raw, head+16, zlib.crc32(raw[head:head+92]))
    return bytes(raw)


def plan(src, gib, dest=None):
    old = snapshot(src)
    entries = layout(old[0][2], gib)
    for name, (n, begin, end) in entries.items():
        print(name, "index", n, "bytes", (end-begin+1)*B)
    if dest is None:
        if gib != 300:
            print("20 GiB is comparison only; no export candidate; do not write it.")
        return
    need(gib == 300, "20 GiB is comparison only; no in-place migration")
    dest = dest.resolve()
    repo = Path(__file__).resolve().parent
    need(dest != repo and repo not in dest.parents and src.resolve() not in dest.parents,
         "use new private folder outside repo and snapshot")
    target = bytearray(old[0][2])
    struct.pack_into("<Q",target,15*128+40,entries["userdata"][2])
    for name, kind in zip(("armada_esp","armada_root"), TYPES):
        n, begin, end = entries[name]
        struct.pack_into("<16s16sQQQ72s",target,(n-1)*128,uuid.UUID(kind).bytes_le,
                         uuid.uuid4().bytes_le,begin,end,0,name.encode("utf-16le"))
    results = {}
    pairs = []
    for suffix, backup in (("main",False),("backup",True)):
        name = "gpt_"+suffix+"0.bin"
        original = (src/name).read_bytes()
        need(gpt.parse(original, backup) == old[0], "source changed")
        results[name] = candidate(original, target, backup)
        pairs.append(gpt.parse(results[name], backup))
    need(pairs[0] == pairs[1], "candidate pair mismatch")
    check_transition(old, [pairs[0]]+old[1:], gib)
    dest.mkdir(mode=0o700)
    for name in SNAP:
        with (dest/name).open("xb") as out:
            out.write(results[name] if name in results else (src/name).read_bytes())
    check_transition(old, snapshot(dest), gib)
    print("F4 offline candidate only. Existing Android data would be lost. STOP before device writes.")


def images(folder, readback=None):
    for name, size in RAW.items():
        path = local(folder/name, size)
        with path.open("rb") as f:
            if name == "boot_a.img":
                need(digest(path) == "45f923bc3980a8ba6e12ce606c30b4b08c2de48047626648a3d1861c95d2a58f",
                     "unexpected UEFI loader")
            elif name == "armada_esp.img":
                sector = f.read(512)
                need(sector[71:82] == b"Y700BOOT   " and sector[82:90] == b"FAT32   "
                     and sector[-2:] == b"\x55\xaa", "ESP signature mismatch")
            else:
                for offset in (65536,67108864):
                    f.seek(offset+64)
                    need(f.read(8) == b"_BHRfS_M", "expected expanded Btrfs root")
        if readback:
            check = local(readback/name, size)
            need(not path.samefile(check) and digest(path) == digest(check), "readback mismatch")
    if not readback:
        print("Shape only. Still verify trusted inputs, GRUB, filesystem and service overrides.")


def mock_table(lun):
    """Synthetic UB-style table with random GUIDs for offline rehearsal only."""
    table = bytearray(128 * (96 if lun == 4 else 32))

    def row(i, name, a, b, flags=0):
        struct.pack_into("<16s16sQQQ72s", table, 128 * (i - 1), uuid.uuid4().bytes,
                         uuid.uuid4().bytes, a, b, flags << 48, name.encode("utf-16le"))

    if lun == 0:
        for i, name in enumerate(NAMES, 1):
            start = 10 * i if i < 10 else 3500000 + i
            row(i, name, *{10: (90504, 3498375), 16: (3613096, 123365370)}.get(i, (start, start)))
    elif lun == 4:
        for i in range(1, 30):
            name = {11: "boot", 26: "init_boot"}.get(i, "pair" + str(i))
            for suffix, n in (("_a", i), ("_b", i + 30)):
                a, b = {11: (112006, 136581), 41: (454454, 479029),
                        56: (674870, 676917)}.get(n, (n + 10, n + 10))
                row(n, name + suffix, a, b, 0x77 if n == 41 else 0x7f if n > 30 else 0xfb)
    else:
        row(1, "demo", 6, 99)
    return bytes(table)


def mock_pair(lun, disk_id=None, table=None):
    disk_id = disk_id or uuid.uuid4().bytes
    table = table or mock_table(lun)
    end = LUN_END[lun]
    result = {}
    for kind, secondary in (("main", False), ("backup", True)):
        head = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
            end if secondary else 1, 1 if secondary else end, 6, end - 5, disk_id,
            end - 4 if secondary else 2, len(table) // 128, 128, zlib.crc32(table)))
        struct.pack_into("<I", head, 16, zlib.crc32(head))
        h, data = bytes(head).ljust(4096, b"\0"), table.ljust(16384, b"\0")
        result["gpt_%s%d.bin" % (kind, lun)] = data + h if secondary else bytes(4096) + h + data
    return result


def mock_bytes():
    result = {}
    for lun in range(6):
        result.update(mock_pair(lun))
    return result


def mock_snapshot(folder):
    folder = Path(folder)
    need(not folder.exists() and not folder.is_symlink(), "new folder required")
    folder.mkdir(mode=0o700)
    for name, data in mock_bytes().items():
        (folder / name).write_bytes(data)
    return folder


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="op", required=True)
    for key in ("copies","stock","plan","compare","images","mock","apks","initboot"):
        p = sub.add_parser(key)
        p.add_argument("folder", type=Path)
        if key in ("plan","compare"):
            p.add_argument("--android", type=int, choices=(20,300), default=300)
        if key in ("copies","compare"):
            p.add_argument("other", type=Path)
        if key == "copies":
            p.add_argument("--allow-same-media", action="store_true",
                           help="rehearsal only; real backups need two independent devices")
        if key == "plan":
            p.add_argument("--export", type=Path)
        if key == "images":
            p.add_argument("--readback", type=Path)
        if key == "initboot":
            p.add_argument("other", type=Path)
    a = cli.parse_args()
    if a.op == "copies":
        same_files(a.folder,a.other,require_independent=not a.allow_same_media)
    elif a.op == "stock":
        for key, want in STOCK.items():
            need(digest(a.folder/key) == want, "stock reference mismatch")
    elif a.op == "plan":
        plan(a.folder,a.android,a.export)
    elif a.op == "compare":
        check_transition(snapshot(a.folder),snapshot(a.other),a.android)
    elif a.op == "mock":
        mock_snapshot(a.folder)
    elif a.op == "apks":
        apks(a.folder)
    elif a.op == "initboot":
        init_boot_pair(a.folder, a.other)
    else:
        images(a.folder,a.readback)
    print("OK:", a.op, "(offline checks only)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as ex:
        print("STOP:", str(ex) if type(ex) is ValueError and str(ex) else "invalid or unavailable input")
        sys.exit(2)
