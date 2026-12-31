from pathlib import Path
import hashlib
import subprocess
import sys
import tempfile
import unittest

from flash import blocks

ROOT = Path(__file__).resolve().parents[1]


def fake_disk(folder, count=11):
    path = folder / "fake-disk.img"
    with path.open("wb") as out:
        for i in range(count):
            out.write(bytes([0x10 + i]) * blocks.BLOCK)
    return path


class Blocks(unittest.TestCase):
    def test_first_and_last_slices(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            disk = fake_disk(folder)
            first = folder / "main.bin"
            last = folder / "backup.bin"
            self.assertEqual(blocks.copy_exclusive(disk, first, 0, 6), 24576)
            self.assertEqual(blocks.copy_exclusive(disk, last, 6, 5), 20480)
            self.assertEqual(first.read_bytes(), b"".join(bytes([0x10 + i]) * blocks.BLOCK for i in range(6)))
            self.assertEqual(last.read_bytes(), b"".join(bytes([0x10 + i]) * blocks.BLOCK for i in range(6, 11)))
            self.assertEqual(first.stat().st_size, 6 * blocks.BLOCK)
            self.assertEqual(last.stat().st_size, 5 * blocks.BLOCK)

    def test_existing_destination_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            disk = fake_disk(folder)
            dest = folder / "gpt_main0.bin"
            dest.write_bytes(b"keep me")
            before = hashlib.sha256(dest.read_bytes()).hexdigest()
            with self.assertRaises(FileExistsError):
                blocks.copy_exclusive(disk, dest, 0, 6)
            self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(), before)
            proc = subprocess.run([sys.executable, "-B", str(ROOT / "flash" / "blocks.py"),
                                   str(disk), str(dest), "0", "6"],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(), before)

    def test_short_read_and_truncation(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            disk = fake_disk(folder, count=8)
            dest = folder / "out.bin"
            with self.assertRaises(blocks.SliceError):
                blocks.copy_exclusive(disk, dest, 6, 5)
            self.assertFalse(dest.exists())
            with self.assertRaises(blocks.SliceError):
                blocks.read_slice(disk, 0, 9)
            with self.assertRaises(blocks.SliceError):
                blocks.read_slice(disk, -1, 1)
            with self.assertRaises(blocks.SliceError):
                blocks.read_slice(disk, 0, 0)

    def test_cli_writes_expected_slices(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            disk = fake_disk(folder)
            main, backup = folder / "gpt_main0.bin", folder / "gpt_backup0.bin"
            for dest, offset, count, size in ((main, "0", "6", 24576), (backup, "6", "5", 20480)):
                proc = subprocess.run([sys.executable, "-B", str(ROOT / "flash" / "blocks.py"),
                                       str(disk), str(dest), offset, count],
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(dest.stat().st_size, size)

    def test_linux_snapshot_script_uses_shared_reader(self):
        text = (ROOT / "linux-snapshot.sh").read_text(encoding="utf-8")
        self.assertNotIn("oflag=excl", text)
        self.assertNotIn("oflag=", text)
        self.assertIn("flash/blocks.py", text)
        self.assertIn("gpt_main$i.bin\" 0 6", text)
        self.assertIn("gpt_backup$i.bin\" $((end-4)) 5", text)
        self.assertIn("return 2", text)
        # A missing or unreadable LUN attribute must stop, not only warn.
        self.assertNotIn("UFS LUN unverified. STOP before switching. Check independently.", text)
