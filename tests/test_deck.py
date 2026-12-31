from pathlib import Path
import struct
import tempfile
import unittest
import zlib
from types import SimpleNamespace

from deck import card
from flash import probe, gpt, capture


def android(*args):
    if args[0] == "devices":
        return "List of devices attached\nPRIVATE device usb:1 transport_id:5"
    if args[:3] != ("-t", "5", "shell"):
        raise AssertionError
    if args[3] == "lpdump":
        return "Slot " + args[4][-1] + ":\nvirtual_ab_device\nUpdate state: none"
    return {"ro.product.model": "TB321FU", "ro.boot.slot_suffix": "_b",
            "ro.boot.flash.locked": "0", "ro.boot.verifiedbootstate": "orange",
            "sys.boot_completed": "1", "ro.build.version.incremental": probe.BUILD}[args[4]]


def fixture(backup=False, t=1):
    table = struct.pack("<16s16sQQQ72s", bytes([t]), b"x", 6, 80, 0, b"d")
    head = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
                     999 if backup else 1, 1 if backup else 999, 6, 994, b"disk",
                     995 if backup else 2, 1, 128, zlib.crc32(table)))
    struct.pack_into("<I", head, 16, zlib.crc32(head))
    h = bytes(head).ljust(4096, b"\0")
    data = table.ljust(16384, b"\0")
    return data+h if backup else bytes(4096)+h+data


class Tests(unittest.TestCase):
    def test_cards(self):
        for route in "FO":
            for i in range(8):
                code = route+str(i)
                view = card(code)
                self.assertTrue(view.startswith(code+" "))
                self.assertIn("转交", view)
                self.assertLess(len(view), 450)

    def test_probe(self):
        result = probe.probe(android)
        self.assertTrue(probe.ok(result))
        self.assertNotIn("PRIVATE", str(result))
        for bad in ("_a", "merge", "wrong", "orange-mismatch"):
            def changed(*a):
                value = android(*a)
                return {"_a": value.replace("_b", bad), "merge": value.replace("none", bad),
                        "wrong": value.replace(probe.BUILD, bad),
                        "orange-mismatch": value.replace("orange", bad)}[bad]
            self.assertFalse(probe.ok(probe.probe(changed)))

    def test_multiple(self):
        with self.assertRaises(ValueError):
            probe.probe(lambda *a: android(*a)+"\nSECOND unauthorized")

    def test_mismatch(self):
        self.assertFalse(probe.ok(probe.probe(lambda *a: android(*a).replace("TB321FU","other"))))

    def test_crc(self):
        raw = bytearray(fixture())
        for pos in (4096, 4112, 8192):
            broken = raw.copy()
            broken[pos] ^= 1
            with self.assertRaises(ValueError):
                gpt.parse(broken)

    def test_type(self):
        a = gpt.parse(fixture())
        b = gpt.parse(fixture(True), backup=True)
        self.assertEqual(a, b)
        self.assertEqual(gpt.diff(a, gpt.parse(fixture(t=2)))["types"], 1)

    def test_capture(self):
        def fake(argv, **kw):
            cmd = argv[-1].strip("'")
            if cmd.startswith("dd if=/dev/block/sd"):
                self.assertNotIn("of=", cmd)
                data = fixture("skip=995 " in cmd)
            elif cmd.startswith("blockdev"):
                data = b"4096" if "--getss" in cmd else b"4096000"
            else:
                self.assertEqual(cmd, "id -u")
                data = b"0"
            return SimpleNamespace(stdout=data, stderr=b"", returncode=0)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"test"
            self.assertEqual(capture.capture(folder, android, fake), 0)
            with self.assertRaises(FileExistsError):
                capture.capture(folder, android, fake)
            (folder/"gpt_main4.bin").write_bytes(fixture(t=2))
            self.assertEqual(gpt.check(folder), 2)

    def test_offline_only(self):
        with self.assertRaises(ValueError):
            capture.capture(Path(__file__).parent/"private", android)
