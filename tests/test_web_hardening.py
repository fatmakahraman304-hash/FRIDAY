"""The web page cannot be made to run someone else's script (nihai 2.5): hostile device names, ids, reminders,
to-dos and projects in a real Chrome, under the page's Content-Security-Policy; microphone and camera work."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "web/index.html").read_text(encoding="utf-8")
CHROME = shutil.which("google-chrome") or shutil.which("chromium")


class Policy(unittest.TestCase):
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', PAGE).group(1)
    rules = {r.split()[0]: r.split()[1:] for r in csp.split("; ")}

    def test_only_our_own_script_files(self):
        self.assertEqual(self.rules["script-src"], ["'self'"])
        self.assertEqual(self.rules["default-src"], ["'none'"])
        self.assertNotIn("*", self.rules["connect-src"])
        self.assertNotIn("https:", self.rules["connect-src"])

    def test_page_has_no_inline_script(self):
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", PAGE), [])
        self.assertEqual(re.findall(r"\son[a-z]+=\"", PAGE), [])

    def test_every_service_the_code_talks_to_is_allowed(self):
        allowed = set(self.rules["connect-src"])
        for f in ("app.js", "smart.js", "relay.js"):
            src = (ROOT / "web" / f).read_text(encoding="utf-8")
            for origin in re.findall(r"(?:fetch|EventSource)\([`'\"](https://[a-z0-9.-]+)", src):
                with self.subTest(f"{f}: {origin}"):
                    self.assertIn(origin, allowed)


class LinksFromOutside(unittest.TestCase):
    def test_a_projector_link_asks_first(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        i = app.index("location.hash.startsWith('#lan=')")
        block = app[i:i + 1100]
        self.assertLess(block.index("confirm("), block.index("S.lanRemote = link"))


class RealBrowser(unittest.TestCase):
    @unittest.skipUnless(CHROME, "Chrome yok")
    def test_hostile_names_do_nothing_and_mic_and_camera_work(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright yok")
        r = subprocess.run([sys.executable, str(ROOT / "tools/verify_web_hardening.py")], capture_output=True, text=True, errors="replace",
                           encoding="utf-8", timeout=240)
        line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT ")), "")
        self.assertTrue(line, r.stderr[-1500:])
        out = json.loads(line[7:])
        for kind in ("phone", "tablet", "tv", "projector", "watch"):
            with self.subTest(kind):
                self.assertTrue(out["seen"][kind], "the hostile names were not even shown: the test proves nothing")
                self.assertEqual(out["hits"][kind], 0)
                self.assertEqual(out["handlers"][kind], 0)          # escaped, not only stopped by the policy
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["blocked"], [], "the policy stopped something the page itself needs")
        self.assertGreater(out["worklet"], 0)
        self.assertEqual(out["camera"], 1)
        self.assertTrue(out["inline_blocked"])
        self.assertTrue(out["steal_blocked"])


if __name__ == "__main__":
    unittest.main()
