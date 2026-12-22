"""The phone's one-voice rule in a real browser (fake GitHub and ntfy): when the laptop
is spoken to the phone goes quiet at once, and when the laptop leaves the phone speaks."""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _chrome():
    for c in ("/usr/bin/google-chrome", shutil.which("google-chrome") or "", shutil.which("chromium") or ""):
        if c and os.path.exists(c):
            return c
    return ""


@unittest.skipUnless(_chrome(), "Chrome yok")
class OneVoiceInBrowser(unittest.TestCase):
    def test_presence_moves_the_voice(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright yok")
        r = subprocess.run([sys.executable, str(ROOT / "tools/verify_one_voice.py")], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=150)
        self.assertIn("PASS", r.stdout, r.stdout[-1500:] + r.stderr[-1500:])
