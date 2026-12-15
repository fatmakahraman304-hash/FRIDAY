"""Fixes from the user's audit of 15.12.2026 08:48."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import composio, downloads, logbook

ROOT = Path(__file__).resolve().parents[1]


class TwoCalendarAccountsAsAnError(unittest.TestCase):
    """Composio sent the failed tool back as an error, so the two-account retry never ran."""

    def tearDown(self):
        composio._ACCOUNTS.clear()

    def test_error_text_is_read_like_a_reply_and_the_account_is_looked_up(self):
        calls = []
        error = ('COMPOSIO_MULTI_EXECUTE_TOOL: {"successful": false, "data": {"results": [{"error": '
                 '"Multiple googlecalendar accounts connected. Specify connected_account_id."}]}}')

        def fake(fn):
            calls.append(dict(composio._ACCOUNTS))
            if len(calls) == 1:
                raise composio.ComposioError(error)
            return {"results": [{"response": {"successful": True, "data": {"items": []}}}]}
        with mock.patch.object(composio, "_c", side_effect=fake), \
                mock.patch.object(composio, "_account_ids", return_value=["ca_aaaaaa111", "ca_bbbbbb222"]):
            r = composio._c_execute("GOOGLECALENDAR_EVENTS_LIST", {})
        self.assertTrue(r["ok"])
        self.assertEqual(calls[1], {"googlecalendar": "ca_aaaaaa111"})

    def test_a_cut_short_error_still_reads(self):
        data = composio._error_reply('X: {"successful": false, "data": {"mes')
        self.assertIn("successful", composio._c_result(data)["error"])
        self.assertIsNone(composio._error_reply("no json here"))

    def test_an_error_without_a_reply_is_raised_as_before(self):
        with mock.patch.object(composio, "_c", side_effect=composio.ComposioError("timeout")):
            with self.assertRaises(composio.ComposioError):
                composio._c_execute("GMAIL_FETCH_EMAILS", {})


class PipCommandsShowTheirWork(unittest.TestCase):
    def test_pythonw_becomes_python(self):
        with tempfile.TemporaryDirectory() as d:
            w = os.path.join(d, "pythonw.exe")
            Path(os.path.join(d, "python.exe")).write_text("")
            self.assertEqual(downloads.console_python(w), os.path.join(d, "python.exe"))
            self.assertEqual(downloads.console_python("/usr/bin/python3"), "/usr/bin/python3")


class GoodNewsIsNotAnError(unittest.TestCase):
    def test_no_new_error_line_is_not_counted(self):
        good = "[DevAgent] Değiştirilen dosyalarda yeni bir hata bulunmadı."
        bad = "[DevAgent] Düzeltme başarısız: main.py"
        self.assertTrue(logbook._GOOD.search(good))
        self.assertFalse(logbook._GOOD.search(bad))


class SmallProjectsAreRunToCheck(unittest.TestCase):
    """A project with no tests stopped at stage 1 as 'unverified': now its program is run
    (after the user's on-screen yes, which these tests give; see tests/test_audit_security.py)."""

    def setUp(self):
        from unittest import mock
        from actions import dev_agent
        patcher = mock.patch.object(dev_agent, "_approve", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _folder(self, code):
        d = Path(tempfile.mkdtemp())
        (d / "main.py").write_text(code, encoding="utf-8")
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        return d

    def test_clean_run_verifies(self):
        from actions import dev_agent
        d = self._folder("print(42)\n")
        ok, note = dev_agent._smoke_run(d, {"main.py": ""}, {"python": sys.executable})
        self.assertTrue(ok)
        self.assertIn("42", note)

    def test_crash_fails(self):
        from actions import dev_agent
        d = self._folder("raise SystemExit('kırık')\n")
        ok, _note = dev_agent._smoke_run(d, {"main.py": ""}, {"python": sys.executable})
        self.assertFalse(ok)

    def test_waiting_for_input_is_not_a_failure(self):
        from actions import dev_agent
        d = self._folder("input('ad: ')\n")
        ok, _note = dev_agent._smoke_run(d, {"main.py": ""}, {"python": sys.executable})
        self.assertIsNone(ok)


class Patron(unittest.TestCase):
    def test_default_address_is_patron_never_efendim(self):
        text = (ROOT / "main.py").read_text(encoding="utf-8")
        start = text.index("_addr = (f\"ADDRESS:")
        block = text[start:text.index("identity_ctx = (", start)]
        self.assertIn('"patron"', block)
        self.assertNotIn("its everyday equivalent", block)

    def test_tool_replies_do_not_say_sir(self):
        import re
        for folder in ("actions", "plugins", "core"):
            for f in (ROOT / folder).glob("*.py"):
                self.assertIsNone(re.search(r",\s*sir[\"'.:!?\s—]", f.read_text(encoding="utf-8")), f.name)


if __name__ == "__main__":
    unittest.main()
