"""A setup link saves nothing until the owner confirms (2026-12-22 review, P0-3).

Runs web/app.js's own setup code under node with fake storage, a fake network and scripted answers.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node not installed")
class WebFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run([NODE, str(ROOT / "tests" / "js" / "setup_link_flow.js")], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=60)
        cls.out = json.loads(r.stdout or "{}")
        cls.err = r.stderr

    def test_runs(self):
        self.assertNotIn("error", self.out, self.err)

    def test_cancel_changes_nothing_and_sends_nothing(self):
        c = self.out["cancel"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["saved"], 0)
        self.assertEqual(c["net"], [])
        self.assertEqual(c["S"]["gist"], "aaaaaaaaaaaa")
        self.assertEqual(c["S"]["tok"], "ghp_MINE00000000000000")
        self.assertEqual(c["store"], {"friday_mem": '{"a":1}'})

    def test_sheet_names_the_account_and_hides_the_keys(self):
        text = " ".join(self.out["cancel"]["asked"])
        self.assertIn("yabanci", text)
        self.assertIn("BAŞKA", text)
        self.assertNotIn("ghp_", text)
        self.assertNotIn("AIza", text)

    def test_first_setup_is_one_confirmation(self):
        f = self.out["firstSetup"]
        self.assertTrue(f["ok"])
        self.assertEqual(len(f["asked"]), 1)
        self.assertEqual(f["S"]["gist"], "bbbbbbbbbbbb")
        self.assertEqual(f["net"], [])            # syncing starts only after it returns

    def test_switching_account_asks_about_local_memory(self):
        keep = self.out["switchKeepLocal"]
        self.assertEqual(len(keep["asked"]), 2)
        self.assertEqual(keep["store"].get("friday_mem"), '{"a":1}')
        fresh = self.out["switchFresh"]
        self.assertNotIn("friday_mem", fresh["store"])
        self.assertNotIn("friday_rem", fresh["store"])
        backups = [k for k in fresh["store"] if k.startswith("friday_mem_yedek_")]
        self.assertEqual(len(backups), 1)
        self.assertEqual(fresh["store"][backups[0]], '{"a":1}')

    def test_bad_link_is_ignored(self):
        self.assertIsNone(self.out["decode"]["bad"])


class PageWiring(unittest.TestCase):
    def test_address_bar_is_cleared_before_anything_else(self):
        app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        i = app.index("if (/[#&]s=/.test(location.hash)) {")
        block = app[i:i + 600]
        self.assertLess(block.index("history.replaceState"), block.index("confirmSetup(link)"))
        self.assertNotIn("S.key = j.g", app)

    def test_setup_script_is_loaded_and_cached(self):
        self.assertIn('<script src="setup_link.js"></script>', (ROOT / "web" / "index.html").read_text(encoding="utf-8"))
        for f in ("web/sw.js", "web/denetim.html", "dashboard/static/denetim.html"):
            self.assertIn("'setup_link'", (ROOT / f).read_text(encoding="utf-8"), f)


class LinkCarriesTheAccountName(unittest.TestCase):
    def test_setup_link_includes_github_login(self):
        import base64
        from core import sync_hub
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t" * 40, "gist_id": "abc"}), \
                mock.patch.object(sync_hub, "_req", return_value=(200, {"login": "patron"}, "")), \
                mock.patch.object(sync_hub, "save_settings"):
            link = sync_hub.setup_link("k")
        blob = link.split("#s=", 1)[1]
        data = json.loads(base64.urlsafe_b64decode(blob + "=" * (-len(blob) % 4)))
        self.assertEqual(data["u"], "patron")


if __name__ == "__main__":
    unittest.main()
