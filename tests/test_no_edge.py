"""The user does not want Edge: every browser path is Chrome, with the sandbox on."""
import re
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class NoEdge(unittest.TestCase):
    def test_edge_names_resolve_to_chrome(self):
        from actions import browser_control as bc
        for name in ("edge", "Microsoft Edge", "msedge", "ms edge"):
            self.assertEqual(bc._ALIASES[name.lower()], "chrome")
        for os_name, specs in bc._BROWSER_SPECS.items():
            self.assertNotIn("edge", specs, os_name)

    def test_default_edge_falls_back_to_chrome(self):
        from actions import browser_control as bc
        import types
        fake = types.SimpleNamespace(HKEY_CURRENT_USER=0, OpenKey=lambda *a: None,
                                     QueryValueEx=lambda *a: ("MSEdgeHTM", 1), CloseKey=lambda *a: None)
        with mock.patch.object(bc, "_OS", "Windows"), mock.patch.dict("sys.modules", {"winreg": fake}):
            self.assertEqual(bc._detect_default_browser(), "chrome")

    def test_no_edge_launch_paths_in_code(self):
        bad = re.compile(r'msedge\.exe|channel"\s*:\s*"msedge"|Microsoft Edge\.app|"microsoft-edge')
        for rel in ("actions/browser_control.py", "core/remote_control.py", "core/appidentity.py",
                    "core/screenview.py", "actions/open_app.py"):
            self.assertIsNone(bad.search((ROOT / rel).read_text(encoding="utf-8")), rel)

    def test_sandbox_kept_on(self):
        src = (ROOT / "actions/browser_control.py").read_text(encoding="utf-8")
        self.assertIn('kwargs["chromium_sandbox"] = True', src)


if __name__ == "__main__":
    unittest.main()
