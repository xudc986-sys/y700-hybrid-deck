import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
OPT = ROOT / "optimize"
DEPLOY = ("y700_gestures.py", "test_y700_gestures.py", "y700-performance.service",
          "bili_launch.py", "bili_pinyin.py", "bili_voice.py", "kiosk_env.py",
          "check_launch.py", "verify_live.py")


class DeployAssets(unittest.TestCase):
    def test_shipped_self_tests_pass(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        gestures = subprocess.run([sys.executable, "-B", "test_y700_gestures.py"], cwd=OPT,
                                  capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(gestures.returncode, 0, gestures.stdout + gestures.stderr)
        env["XDG_RUNTIME_DIR"] = str(OPT)
        launch = subprocess.run([sys.executable, "-B", "check_launch.py"], cwd=OPT,
                                capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(launch.returncode, 0, launch.stdout + launch.stderr)
        self.assertNotIn("Traceback", launch.stdout + launch.stderr)

    def test_deploy_assets_stay_public(self):
        markers = ("177" + "41", "C:" + "\\Users", "F:" + "\\", "Y700-Armada",
                   "@gma" + "il.com", "192.168.", "456152432")
        for name in DEPLOY:
            text = (OPT / name).read_text(encoding="utf-8")
            for marker in markers:
                self.assertNotIn(marker, text, name)
        for name in ("search-title.png", "empty.png"):
            self.assertTrue((OPT / name).is_file())
