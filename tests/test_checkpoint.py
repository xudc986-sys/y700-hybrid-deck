from pathlib import Path
import hashlib
import os
import tempfile
import unittest
from types import SimpleNamespace

import checkpoint
from flash import probe
import test_state

PARTS = {"boot_a": 8192, "boot_b": 8192, "init_boot_a": 4096,
         "init_boot_b": 4096, "persist": 16384}
ROOT = Path(__file__).resolve().parents[1]


def part_data(name, size):
    seed = hashlib.sha256(name.encode()).digest()
    return (seed * (size // len(seed) + 1))[:size]


class FakeTransport:
    def __init__(self, gpt, parts=None, fail_at=None, bad_hash=None,
                 length_override=None, data_short=None):
        self.gpt = gpt
        self.parts = dict(PARTS if parts is None else parts)
        self.fail_at = fail_at
        self.bad_hash = bad_hash
        self.length_override = length_override or {}
        self.data_short = data_short
        self.tid = None
        self.ready_calls = 0
        self.data = {k: part_data(k, v) for k, v in self.parts.items()}
        self.super_hash = hashlib.sha256(b"super-sentinel").hexdigest()
        self.probe_runner = test_state.ProbeTransport().runner()

    def ready(self):
        self.ready_calls += 1
        self.tid = None
        report = probe.probe(self.run)
        if not (probe.ok(report) and report["lock"] == "unlocked"):
            raise ValueError("expected unlocked CN184 B")
        if self.root("id -u").strip() != b"0" or int(self.root("cat " + checkpoint.LUN)) != 2:
            raise ValueError("root/LUN")

    def run(self, *args):
        if args[0] == "-t":
            self.tid = args[1]
        return self.probe_runner(*args)

    def call(self, argv, **kw):
        cmd = argv[-1].strip("'")
        if argv[0] != "adb" or argv[1] != "-t" or argv[2] != self.tid:
            raise ValueError("transport pinned")
        if cmd == "id -u":
            stdout = b"0\n"
        elif cmd.startswith("blockdev --getss /dev/block/sd"):
            stdout = b"4096\n"
        elif cmd.startswith("blockdev --getsize64 /dev/block/sd"):
            letter = cmd[-1]
            from synthetic import LUN_END
            stdout = str((LUN_END["abcdef".index(letter)] + 1) * 4096).encode() + b"\n"
        elif cmd.startswith("dd if=/dev/block/sd"):
            letter = cmd.split("/dev/block/sd")[1][0]
            lun = "abcdef".index(letter)
            if "skip=" in cmd and "skip=0 " not in cmd:
                stdout = self.gpt["gpt_backup%d.bin" % lun]
            elif "skip=0 " in cmd:
                stdout = self.gpt["gpt_main%d.bin" % lun]
            else:
                raise ValueError("unexpected dd")
        else:
            raise ValueError("unexpected root command")
        return SimpleNamespace(returncode=0, stderr=b"", stdout=stdout)

    def root(self, cmd, timeout=30):
        if cmd == "id -u":
            return b"0"
        if cmd == "cat " + checkpoint.LUN:
            return b"2"
        if cmd.startswith("blockdev --getsize64 /dev/block/by-name/super"):
            return str(checkpoint.SUPER_BYTES).encode()
        if cmd.startswith("blockdev --getsize64 /dev/block/by-name/"):
            name = cmd.rsplit("/", 1)[1]
            return str(self.length_override.get(name, self.parts[name])).encode()
        if cmd.startswith("dd if=/dev/block/by-name/"):
            name = cmd.split("/dev/block/by-name/")[1].split()[0]
            if self.fail_at == name:
                raise OSError("disconnected")
            data = self.data[name]
            if self.data_short == name:
                return data[:-1]
            return data
        if cmd.startswith("sha256sum /dev/block/by-name/"):
            name = cmd.rsplit("/", 1)[1]
            if self.bad_hash == name:
                return b"0" * 64 + b"  " + name.encode()
            data = b"super-sentinel" if name == "super" else self.data[name]
            return hashlib.sha256(data).hexdigest().encode() + b"  " + name.encode()
        raise ValueError("unexpected root command")

    def checksum(self, dev):
        return self.root("sha256sum " + dev).split()[0].decode()


def make_gpt():
    from synthetic import snapshot_bytes
    return snapshot_bytes()


class CheckpointTests(unittest.TestCase):
    def test_save_verify_protected_success(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "backup"
            tr = FakeTransport(make_gpt())
            checkpoint.save(folder, tr=tr, parts=PARTS)
            names = sorted(p.name for p in folder.iterdir())
            self.assertIn("SHA256SUMS", names)
            self.assertIn("super.sha256", names)
            self.assertNotIn("INCOMPLETE", names)
            self.assertEqual(len([n for n in names if n.endswith(".img")]), len(PARTS))
            self.assertEqual(len([n for n in names if n.startswith("gpt_")]), 12)
            manifest = (folder / "SHA256SUMS").read_text().splitlines()
            self.assertEqual(len(manifest), len(PARTS) + 12)
            checkpoint.verify(folder, parts=PARTS)
            checkpoint.protected(folder, tr=tr, parts=PARTS)

    def test_save_refuses_existing_or_repo_folder(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "backup"
            folder.mkdir()
            with self.assertRaises(ValueError):
                checkpoint.save(folder, tr=FakeTransport(make_gpt()), parts=PARTS)
            inside = ROOT / "private-should-not-exist"
            with self.assertRaises(ValueError):
                checkpoint.save(inside, tr=FakeTransport(make_gpt()), parts=PARTS)
            self.assertFalse(inside.exists())

    def test_interrupted_save_is_not_a_backup(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "backup"
            tr = FakeTransport(make_gpt(), fail_at="init_boot_b")
            with self.assertRaises(OSError):
                checkpoint.save(folder, tr=tr, parts=PARTS)
            self.assertTrue((folder / "INCOMPLETE").is_file())
            self.assertFalse((folder / "SHA256SUMS").exists())
            with self.assertRaises((ValueError, FileNotFoundError)):
                checkpoint.verify(folder, parts=PARTS)

    def test_wrong_length_hash_and_short_read(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            tr = FakeTransport(make_gpt(), length_override={"persist": 16383})
            with self.assertRaises(ValueError):
                checkpoint.save(base / "a", tr=tr, parts=PARTS)
            tr = FakeTransport(make_gpt(), bad_hash="init_boot_b")
            with self.assertRaises(ValueError):
                checkpoint.save(base / "b", tr=tr, parts=PARTS)
            tr = FakeTransport(make_gpt(), data_short="boot_b")
            with self.assertRaises(ValueError):
                checkpoint.save(base / "c", tr=tr, parts=PARTS)
            for name in ("a", "b", "c"):
                self.assertFalse((base / name / "SHA256SUMS").exists())

    def test_verify_rejects_tamper_manifest_and_extra(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            good = base / "good"
            checkpoint.save(good, tr=FakeTransport(make_gpt()), parts=PARTS)
            manifest = (good / "SHA256SUMS").read_text()
            lines = manifest.splitlines()

            wrong_digest = base / "wrong_digest"
            checkpoint.save(wrong_digest, tr=FakeTransport(make_gpt()), parts=PARTS)
            data = bytearray((wrong_digest / "boot_b.img").read_bytes())
            data[0] ^= 1
            (wrong_digest / "boot_b.img").write_bytes(bytes(data))
            with self.assertRaises(ValueError):
                checkpoint.verify(wrong_digest, parts=PARTS)

            duplicated = base / "duplicated"
            checkpoint.save(duplicated, tr=FakeTransport(make_gpt()), parts=PARTS)
            dup = lines[:-1] + [lines[0]]
            (duplicated / "SHA256SUMS").write_text("\n".join(dup) + "\n")
            with self.assertRaises(ValueError):
                checkpoint.verify(duplicated, parts=PARTS)

            traversal = base / "traversal"
            checkpoint.save(traversal, tr=FakeTransport(make_gpt()), parts=PARTS)
            bad = lines[:-1] + ["%s  ../outside.img" % ("a" * 64)]
            (traversal / "SHA256SUMS").write_text("\n".join(bad) + "\n")
            with self.assertRaises(ValueError):
                checkpoint.verify(traversal, parts=PARTS)

            extra = base / "extra"
            checkpoint.save(extra, tr=FakeTransport(make_gpt()), parts=PARTS)
            (extra / "notes.txt").write_text("x")
            with self.assertRaises(ValueError):
                checkpoint.verify(extra, parts=PARTS)

            partial = base / "partial"
            checkpoint.save(partial, tr=FakeTransport(make_gpt()), parts=PARTS)
            (partial / "persist.img").unlink()
            with self.assertRaises(ValueError):
                checkpoint.verify(partial, parts=PARTS)

            no_super = base / "no_super"
            checkpoint.save(no_super, tr=FakeTransport(make_gpt()), parts=PARTS)
            (no_super / "super.sha256").unlink()
            with self.assertRaises(ValueError):
                checkpoint.verify(no_super, parts=PARTS)

            if hasattr(os, "symlink"):
                linked = base / "linked"
                checkpoint.save(linked, tr=FakeTransport(make_gpt()), parts=PARTS)
                target = base / "elsewhere.img"
                target.write_bytes(b"x")
                (linked / "boot_a.img").unlink()
                try:
                    os.symlink(target, linked / "boot_a.img")
                except (OSError, NotImplementedError):
                    pass
                else:
                    with self.assertRaises(ValueError):
                        checkpoint.verify(linked, parts=PARTS)

    def test_protected_detects_change(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "backup"
            tr = FakeTransport(make_gpt())
            checkpoint.save(folder, tr=tr, parts=PARTS)
            tr.data["boot_b"] = b"X" * PARTS["boot_b"]
            with self.assertRaises(ValueError):
                checkpoint.protected(folder, tr=tr, parts=PARTS)
            tr = FakeTransport(make_gpt())
            checkpoint.save(Path(t) / "s2", tr=tr, parts=PARTS)
            tr.super_hash = "f" * 64
            tr.root = lambda cmd, timeout=30: (b"f" * 64 + b"  x") if "sha256sum /dev/block/by-name/super" in cmd else FakeTransport.root(tr, cmd, timeout)
            with self.assertRaises(ValueError):
                checkpoint.protected(Path(t) / "s2", tr=tr, parts=PARTS)

    def test_transport_pins_one_usb_and_rejects_unsafe_root(self):
        calls = []

        def fake_adb(*args):
            calls.append(args)
            return "ok"

        tr = checkpoint.Transport(adb=fake_adb)
        self.assertEqual(tr.run("-t", "7", "shell", "true"), "ok")
        with self.assertRaises(ValueError):
            tr.run("-t", "8", "shell", "true")
        with self.assertRaises(ValueError):
            tr.call(["fastboot", "devices"])
        with self.assertRaises(ValueError):
            tr.root("rm -rf /")
        with self.assertRaises(ValueError):
            tr.root("cat /etc/passwd; reboot")
