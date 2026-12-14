"""FRIDAY's own Chrome: started once on its own profile, then reused."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core import friday_chrome as fc


class FridayChromeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for name, value in (("PROFILE", root / "chrome"),
                            ("_PORT_FILE", root / "chrome" / "port.txt"),
                            ("_LOG", root / "log.txt")):
            p = patch.object(fc, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_reuses_a_running_chrome_without_launching(self):
        fc.PROFILE.mkdir(parents=True)
        fc._PORT_FILE.write_text("9444")
        with patch.object(fc, "_alive", return_value=True), \
             patch.object(fc.subprocess, "Popen") as popen:
            self.assertEqual(fc.ensure(), "http://127.0.0.1:9444")
        popen.assert_not_called()

    def test_starts_real_chrome_on_its_own_profile_with_a_local_port(self):
        alive = iter([False] + [True] * 10)
        with patch.object(fc, "chrome_exe", return_value="chrome.exe"), \
             patch.object(fc, "_free_port", return_value=9555), \
             patch.object(fc, "_alive", side_effect=lambda p: next(alive)), \
             patch.object(fc.subprocess, "Popen") as popen:
            self.assertEqual(fc.ensure(), "http://127.0.0.1:9555")
        args = popen.call_args[0][0]
        self.assertEqual(args[0], "chrome.exe")
        self.assertIn(f"--user-data-dir={fc.PROFILE}", args)
        self.assertIn("--remote-debugging-port=9555", args)
        self.assertIn("--remote-debugging-address=127.0.0.1", args)
        self.assertFalse(any("AutomationControlled" in a or "enable-automation" in a for a in args))
        self.assertIn("--window-position=-32000,-32000", args)    # starts out of sight
        self.assertTrue(fc._fresh)
        self.assertEqual(fc._PORT_FILE.read_text(), "9555")

    def test_no_chrome_is_a_sentence(self):
        with patch.object(fc, "chrome_exe", return_value=None), \
             patch.object(fc, "_alive", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "Chrome"):
                fc.ensure()


if __name__ == "__main__":
    unittest.main()
