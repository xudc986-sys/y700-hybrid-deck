from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

import checkpoint
import review
import slot
import workshop as w
from flash import f5sim, gpt
from synthetic import LUN_END, write_pair, write_snapshot


def variant(base_plan, dest, table, uid):
    dest.mkdir()
    for p in base_plan.iterdir():
        (dest / p.name).write_bytes(p.read_bytes())
    write_pair(dest, 4, table, uid)


def flag_table(base_table, phase):
    tab = bytearray(base_table)
    p = w.decode(base_table)
    pairs = [(name, name[:-1] + "b") for name in p if name.endswith("_a")]
    for x, y in pairs:
        j, k = ((p[name][0] - 1) * 128 for name in (x, y))
        if phase != "returned":
            tab[j:j + 16], tab[k:k + 16] = base_table[k:k + 16], base_table[j:j + 16]
            tab[j + 54] = 0x77 if x == "boot_a" and phase == "booted" else 0x3f
            tab[k + 54] = 0x73 if y == "boot_b" else 0x7b
        else:
            tab[j + 54] = 0x73 if x == "boot_a" else 0x3b
            tab[k + 54] = 0x77 if y == "boot_b" else 0x7f
    return bytes(tab)


class SlotPhases(unittest.TestCase):
    def test_selected_booted_returned_and_mismatch(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t) / "base"
            write_snapshot(base)
            plan = Path(t) / "plan"
            w.plan(base, 300, plan)
            before = w.snapshot(plan)
            uid = before[4][1]
            for phase in ("selected", "booted", "returned"):
                dest = Path(t) / phase
                variant(plan, dest, flag_table(before[4][2], phase), uid)
                slot.check(before, [gpt.pair(dest, "", i) for i in range(6)], phase)
            wrong = flag_table(before[4][2], "booted")
            tab = bytearray(wrong)
            tab[54] = 0x77  # boot_a flag changed after boot
            dest = Path(t) / "wrong"
            variant(plan, dest, bytes(tab), uid)
            with self.assertRaises(ValueError) as caught:
                slot.check(before, [gpt.pair(dest, "", i) for i in range(6)], "booted")
            self.assertIn("flags=", str(caught.exception))
            self.assertIn("types=", str(caught.exception))

    def test_unexpected_layout_count_stops(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t) / "base"
            write_snapshot(base)
            plan = Path(t) / "plan"
            w.plan(base, 300, plan)
            before = w.snapshot(plan)
            tab = bytearray(before[4][2])
            tab[26 * 128 + 56:26 * 128 + 128] = "zzz".encode("utf-16le").ljust(72, b"\0")
            tab[26 * 128:26 * 128 + 16] = b"\0" * 16  # drop one _a entry
            dest = Path(t) / "short"
            variant(plan, dest, bytes(tab), before[4][1])
            with self.assertRaises(ValueError):
                slot.check(before, [gpt.pair(dest, "", i) for i in range(6)], "selected")

    def test_gpt_baseline_detects_crc_correct_type_change(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t) / "base"
            write_snapshot(base)
            changed = Path(t) / "changed"
            changed.mkdir()
            for p in base.iterdir():
                (changed / p.name).write_bytes(p.read_bytes())
            pair = gpt.pair(base, "", 4)
            tab = bytearray(pair[2])
            tab[54] ^= 0x01
            write_pair(changed, 4, bytes(tab), pair[1])
            self.assertEqual(gpt.check(changed, baseline=base), 2)


class WorkshopBoundaries(unittest.TestCase):
    def test_identity_extra_change_and_padding(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t) / "base"
            write_snapshot(base)
            plan = Path(t) / "plan"
            w.plan(base, 300, plan)
            old, new = w.snapshot(base), w.snapshot(plan)
            w.check_transition(old, new, 300)
            with self.assertRaises(ValueError):
                w.check_transition(old, new, 20)
            other = Path(t) / "other"
            other.mkdir()
            for p in plan.iterdir():
                (other / p.name).write_bytes(p.read_bytes())
            tab = bytearray(new[0][2])
            tab[1 * 128 + 32:1 * 128 + 48] = b"\x01" * 16  # super range changed
            uid = new[0][1]
            for side in ("main", "backup"):
                (other / ("gpt_%s0.bin" % side)).unlink()
            write_pair(other, 0, bytes(tab), uid)
            with self.assertRaises(ValueError):
                w.check_transition(old, w.snapshot(other), 300)
            changed_id = Path(t) / "changed_id"
            changed_id.mkdir()
            for p in plan.iterdir():
                (changed_id / p.name).write_bytes(p.read_bytes())
            for side in ("main", "backup"):
                (changed_id / ("gpt_%s0.bin" % side)).unlink()
            write_pair(changed_id, 0, new[0][2], b"\x09" * 16)
            with self.assertRaises(ValueError):
                w.check_transition(old, w.snapshot(changed_id), 300)
            # candidate() preserves MBR, disk id and padding; any other byte change stops review.
            prev = (plan / "gpt_main0.bin").read_bytes()
            candidate = w.candidate(prev, new[0][2], False)
            self.assertEqual(candidate, prev)
            mutated = Path(t) / "mutated"
            w.plan(base, 300, mutated)
            raw = bytearray((mutated / "gpt_main0.bin").read_bytes())
            raw[510] ^= 0xff  # protective MBR padding, outside the table and header
            (mutated / "gpt_main0.bin").write_bytes(bytes(raw))
            need_check = w.candidate(prev, new[0][2], False)
            self.assertNotEqual((mutated / "gpt_main0.bin").read_bytes(), need_check)

    def test_images_reject_wrong_shape(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            saved = dict(w.RAW)
            try:
                for name, size in saved.items():
                    (folder / name).write_bytes(b"\0" * 64)
                with self.assertRaises(ValueError):
                    w.images(folder)
                w.RAW["armada_esp.img"] = 4096
                w.RAW["armada_root.raw"] = 68 * 2**20
                w.RAW["boot_a.img"] = 64
                raw = bytearray(68 * 2**20)
                for offset in (65536, 67108864):
                    raw[offset + 64:offset + 72] = b"_BHRfS_M"
                (folder / "armada_root.raw").write_bytes(bytes(raw))
                (folder / "armada_esp.img").write_bytes(b"\0" * 4096)
                with self.assertRaises(ValueError):
                    w.images(folder)  # ESP signature mismatch
                esp = bytearray(4096)
                esp[71:82] = b"Y700BOOT   "
                esp[82:90] = b"FAT32   "
                esp[-2:] = b"\x55\xaa"
                (folder / "armada_esp.img").write_bytes(bytes(esp))
                (folder / "boot_a.img").write_bytes(b"\0" * 64)
                with self.assertRaises(ValueError):
                    w.images(folder)  # boot loader digest mismatch
            finally:
                w.RAW.clear()
                w.RAW.update(saved)

    def test_review_rejects_missing_backup(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises((ValueError, OSError)):
                review.review(Path(t) / "missing", Path(t) / "plan", Path(t) / "payload")


class CopiesApksInitBoot(unittest.TestCase):
    def test_independent_media_flag(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t) / "a", Path(t) / "b"
            for p in (a, b):
                p.mkdir()
                (p / "demo.bin").write_bytes(b"same")
            w.same_files(a, b)
            with self.assertRaises(ValueError):
                w.same_files(a, b, require_independent=True)
            (b / "demo.bin").write_bytes(b"diff")
            with self.assertRaises(ValueError):
                w.same_files(a, b)

    def _apk(self, path, manifest=True):
        with zipfile.ZipFile(path, "w") as z:
            if manifest:
                z.writestr("AndroidManifest.xml", b"manifest")

    def test_apk_split_completeness(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            self._apk(folder / "base.apk")
            self._apk(folder / "split_config.arm64_v8a.apk")
            self.assertEqual(w.apks(folder), 2)
            (folder / "base.apk").unlink()
            with self.assertRaises(ValueError):
                w.apks(folder)  # split without base
            (folder / "base.apk").write_bytes(b"not a zip")
            with self.assertRaises(ValueError):
                w.apks(folder)
            (folder / "base.apk").unlink()
            self._apk(folder / "base.apk", manifest=False)
            with self.assertRaises(ValueError):
                w.apks(folder)
            (folder / "split_config.arm64_v8a.apk").unlink()
            (folder / "base.apk").unlink()
            with self.assertRaises(ValueError):
                w.apks(folder)

    def test_init_boot_roles(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            stock, patched, clone = folder / "stock.img", folder / "patched.img", folder / "clone.img"
            base = b"ANDROID!" + b"\x01" * 64
            for p, fill in ((stock, b"a"), (patched, b"b"), (clone, b"a")):
                with p.open("wb") as f:
                    f.write(base)
                    f.write(fill * (8 * 2**20 - len(base)))
            digest = hashlib.sha256(stock.read_bytes()).hexdigest()
            self.assertTrue(w.init_boot_pair(stock, patched, digest))
            with self.assertRaises(ValueError):
                w.init_boot_pair(stock, clone, digest)  # same content as stock
            with self.assertRaises(ValueError):
                w.init_boot_pair(stock, stock, digest)
            with self.assertRaises(ValueError):
                w.init_boot_pair(stock, patched, "0" * 64)  # pin mismatch


class F5Simulation(unittest.TestCase):
    def test_cli_works_when_run_as_script(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as t:
            work = Path(t) / "sim"

            def cli(op):
                return subprocess.run([sys.executable, "-B", "flash/f5sim.py", op, str(work)],
                                      cwd=root, capture_output=True, text=True, encoding="utf-8")

            first = cli("prepare")
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertNotIn("Traceback", first.stderr)
            second = cli("apply")
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            third = cli("verify")
            self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
            self.assertIn("committed", third.stdout)

    def test_plan_20_is_read_only_and_refuses_export(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as t:
            snap = Path(t) / "snap"
            w.mock_snapshot(snap)
            read_only = subprocess.run(
                [sys.executable, "-B", "workshop.py", "plan", str(snap), "--android", "20"],
                cwd=root, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(read_only.returncode, 0, read_only.stdout + read_only.stderr)
            self.assertIn("comparison only", read_only.stdout)
            out = Path(t) / "export"
            refused = subprocess.run(
                [sys.executable, "-B", "workshop.py", "plan", str(snap), "--android", "20", "--export", str(out)],
                cwd=root, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(refused.returncode, 2)
            self.assertFalse(out.exists())

    def test_prepare_apply_verify(self):
        with tempfile.TemporaryDirectory() as t:
            work = Path(t) / "sim"
            f5sim.prepare(work)
            self.assertEqual(f5sim.verify(work), "unchanged")
            self.assertEqual(f5sim.apply(work), "committed")
            self.assertEqual(f5sim.verify(work), "committed")
            disk = (work / "disk_lun0.bin").read_bytes()
            self.assertEqual(disk[:6 * f5sim.BLOCK], (work / "plan_main.bin").read_bytes())
            self.assertEqual(disk[(f5sim.END - 4) * f5sim.BLOCK:(f5sim.END + 1) * f5sim.BLOCK],
                             (work / "plan_backup.bin").read_bytes())

    def test_interrupted_write_stops(self):
        with tempfile.TemporaryDirectory() as t:
            work = Path(t) / "sim"
            f5sim.prepare(work)
            self.assertEqual(f5sim.apply(work, interrupt=True), "interrupted after backup write")
            with self.assertRaises(ValueError):
                f5sim.verify(work)
            self.assertEqual(f5sim.apply(work), "committed")

    def test_tampered_candidate_identity_and_role_stop(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            work = base / "bad_table"
            f5sim.prepare(work)
            before_main = (work / "before_main.bin").read_bytes()
            before_backup = (work / "before_backup.bin").read_bytes()
            before = gpt.parse(before_main, False)
            after = gpt.parse((work / "plan_main.bin").read_bytes(), False)
            bad = bytearray(after[2])
            bad[0] ^= 0xff  # super type GUID, CRC still recomputed
            main = w.candidate(before_main, bytes(bad), False)
            backup = w.candidate(before_backup, bytes(bad), True)
            (work / "plan_main.bin").write_bytes(main)
            (work / "plan_backup.bin").write_bytes(backup)
            with self.assertRaises(ValueError):
                f5sim.apply(work)

            work2 = base / "bad_id"
            f5sim.prepare(work2)
            table = gpt.parse((work2 / "plan_main.bin").read_bytes(), False)[2]
            main, backup = f5sim._pair(table, b"\x07" * 16)
            (work2 / "plan_main.bin").write_bytes(main)
            (work2 / "plan_backup.bin").write_bytes(backup)
            with self.assertRaises(ValueError):
                f5sim.apply(work2)

            work3 = base / "wrong_role"
            f5sim.prepare(work3)
            disk = work3 / "disk_lun0.bin"
            data = bytearray(disk.read_bytes())
            backup = (work3 / "plan_backup.bin").read_bytes()
            data[:len(backup)] = backup  # backup written at main offset
            disk.write_bytes(bytes(data))
            with self.assertRaises(ValueError):
                f5sim.verify(work3)

            work4 = base / "sentinel"
            f5sim.prepare(work4)
            disk = work4 / "disk_lun0.bin"
            data = bytearray(disk.read_bytes())
            data[3900 * f5sim.BLOCK] ^= 0x01
            disk.write_bytes(bytes(data))
            with self.assertRaises(ValueError):
                f5sim.apply(work4)

    def test_rejects_device_paths_symlinks_and_existing_dir(self):
        for bad in ("/dev/sda", "\\\\.\\PhysicalDrive0", "//./PhysicalDrive0"):
            with self.assertRaises(ValueError):
                f5sim._safe(bad)
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            with self.assertRaises(ValueError):
                f5sim._safe(folder)
            work = folder / "sim"
            f5sim.prepare(work)
            with self.assertRaises(ValueError):
                f5sim.prepare(work)
            if hasattr(os, "symlink"):
                link = folder / "link.bin"
                try:
                    os.symlink(work / "disk_lun0.bin", link)
                except (OSError, NotImplementedError):
                    pass
                else:
                    with self.assertRaises(ValueError):
                        f5sim._safe(link)
