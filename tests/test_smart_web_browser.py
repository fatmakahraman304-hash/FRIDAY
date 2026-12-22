"""The phone's web skills (web/smart.js) in a real browser with fake services."""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = next((c for c in ("/usr/bin/google-chrome", shutil.which("google-chrome") or "", shutil.which("chromium") or "")
               if c and os.path.exists(c)), "")


@unittest.skipUnless(CHROME, "Chrome yok")
class SmartWeb(unittest.TestCase):
    def test_image_search_research_page_photo_and_self_improvement(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright yok")
        r = subprocess.run([sys.executable, str(ROOT / "tools/verify_smart_web.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=170)
        self.assertIn("PASS", r.stdout, r.stdout[-1500:] + r.stderr[-1500:])
