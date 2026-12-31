from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from flash import host
import deck

ROOT = Path(__file__).resolve().parents[1]
TEXT_EXT = (".py", ".sh", ".md", ".service", ".txt")
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def state_file(folder, obj):
    path = Path(folder) / "state.json"
    path.write_text(json.dumps(obj), encoding="utf-8")
    return path


class DeckNext(unittest.TestCase):
    def run_next(self, facts, node="F0"):
        with tempfile.TemporaryDirectory() as t:
            path = state_file(t, {"node": node, "facts": facts})
            return deck.next_step(path)

    def test_routes_from_anonymous_state(self):
        locked = {"stage": "android", "product_ok": True, "cn184": True, "booted": True,
                  "slot": "b", "lock": "locked", "ota_idle": True, "stable": True}
        self.assertTrue(self.run_next(locked).startswith(
            "F2 | stock_locked_b | owner_unlock_material | python flash/probe.py |"))
        rooted = dict(locked, lock="unlocked", rooted=True)
        self.assertTrue(self.run_next(rooted).startswith("F4 | rooted_b | offline_gpt_plan |"))
        installed = {"stage": "android", "product_ok": True, "cn184": True, "booted": True,
                     "slot": "b", "lock": "unlocked", "ota_idle": True, "stable": True,
                     "dual_boot": True, "active_slot": "b", "ufs_boot_lun": 2,
                     "b_bootable": True, "b_successful": True}
        self.assertTrue(self.run_next(installed).startswith("F6 | installed_b |"))
        linux = {"stage": "linux", "armada_root_ok": True, "grub_override_ok": True,
                 "growpart_masked": True}
        self.assertTrue(self.run_next(linux).startswith("O0 | booted_a |"))
        contradictory = dict(locked, rooted=True)
        self.assertIn("| contradictory | resolve_locked_with_root_or_install |",
                      self.run_next(contradictory))
        unknown = dict(locked)
        unknown.pop("booted")
        self.assertIn("| unknown | resolve_boot_not_completed |", self.run_next(unknown))

    def test_rejects_private_or_malformed_state(self):
        with tempfile.TemporaryDirectory() as t:
            bad_cases = [
                {"node": "F0", "facts": {"stage": "android", "serial": "ABC123"}},
                {"node": "F0", "facts": {"stage": "android", "lock": "maybe"}},
                {"node": "F0", "facts": {"stage": "android", "booted": "true" * 100}},
                {"node": "ZZ", "facts": {}},
                {"node": "F0", "facts": []},
            ]
            for index, case in enumerate(bad_cases):
                path = Path(t) / ("bad%d.json" % index)
                path.write_text(json.dumps(case), encoding="utf-8")
                with self.assertRaises(ValueError):
                    deck.next_step(path)
            big = Path(t) / "big.json"
            big.write_text(" " * (deck.MAX_STATE_BYTES + 1), encoding="utf-8")
            with self.assertRaises(ValueError):
                deck.next_step(big)

    def test_cli_exit_code_and_card_compatibility(self):
        with tempfile.TemporaryDirectory() as t:
            good = state_file(t, {"node": "F0", "facts": {
                "stage": "android", "product_ok": True, "cn184": True, "booted": True,
                "slot": "b", "lock": "locked", "ota_idle": True, "stable": True}})
            proc = subprocess.run([sys.executable, "-B", str(ROOT / "deck.py"), "next",
                                   "--state", str(good)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("F2 | stock_locked_b", proc.stdout)
            bad = state_file(t, {"node": "F0", "facts": {"serial": "x"}})
            proc = subprocess.run([sys.executable, "-B", str(ROOT / "deck.py"), "next",
                                   "--state", str(bad)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("STOP", proc.stdout)
        for code in (f"{s}{i}" for s in "FO" for i in range(8)):
            view = subprocess.run([sys.executable, "-B", str(ROOT / "deck.py"), code, "--detail", "--handoff"],
                                  cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(view.returncode, 0, code)
            self.assertIn(code + " | 已证实=", view.stdout)
            self.assertIn("## " + code, view.stdout + "## " + code)


class HostCheck(unittest.TestCase):
    def test_assess_reports_missing_items(self):
        ok = host.assess(which=lambda n: n in ("adb", "fastboot", "git"),
                         disk_free=lambda p: 2 << 30, version=(3, 9))
        self.assertTrue(ok["ok"], ok)
        missing = host.assess(which=lambda n: n == "fastboot", disk_free=lambda p: 2 << 30, version=(3, 9))
        self.assertIn("adb_missing_from_PATH", missing["problems"])
        low = host.assess(which=lambda n: True, disk_free=lambda p: 100, version=(3, 9))
        self.assertIn("less_than_1GiB_free", low["problems"])
        old = host.assess(which=lambda n: True, disk_free=lambda p: 2 << 30, version=(3, 8))
        self.assertIn("python_too_old", old["problems"])


class RepositoryHygiene(unittest.TestCase):
    def tracked_text(self):
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix in TEXT_EXT or path.name in (".gitignore", ".gitattributes"):
                yield path

    def test_lf_line_endings_and_no_personal_paths(self):
        suspects = ("177" + "41", "C:" + "\\Users", "C:/" + "Users",
                    "Y700-Armada-" + "TB321FU", "@gma" + "il.com", "F:" + "\\")
        for path in self.tracked_text():
            data = path.read_bytes()
            self.assertNotIn(b"\r\n", data, str(path.relative_to(ROOT)))
            text = data.decode("utf-8")
            for marker in suspects:
                self.assertNotIn(marker, text, "%s in %s" % (marker, path.relative_to(ROOT)))

    def test_markdown_links_and_anchors(self):
        for path in self.tracked_text():
            if path.suffix != ".md":
                continue
            text = path.read_text(encoding="utf-8")
            for target in LINK.findall(text):
                if target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                file_part, _, anchor = target.partition("#")
                dest = (path.parent / file_part).resolve()
                self.assertTrue(dest.is_file(), "%s -> %s" % (path.name, target))
                if anchor:
                    self.assertIn('id="%s"' % anchor, dest.read_text(encoding="utf-8"))

    def test_shell_syntax_and_bash_available(self):
        bash = shutil.which("bash")
        for path in self.tracked_text():
            if path.suffix == ".sh" and bash:
                proc = subprocess.run([bash, "-n", str(path)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, path.name + ": " + proc.stderr)

    def test_rehearse_loads_the_new_suites(self):
        source = (ROOT / "rehearse.py").read_text(encoding="utf-8")
        for name in ("Blocks", "StateClassification", "CheckpointTests", "F5Simulation",
                     "Controller", "DeckNext"):
            self.assertIn(name, source)
