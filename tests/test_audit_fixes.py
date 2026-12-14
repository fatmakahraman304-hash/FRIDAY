"""Fixes from the user's audit of 14.12.2026: apps the user opened can be closed, a calendar with two
accounts still works, reading tools that need an id are passed over."""
import subprocess
import sys
import unittest
from unittest import mock

from core import appidentity, composio


class UserApps(unittest.TestCase):
    def test_a_program_opened_for_the_user_is_not_the_assistant(self):
        mine = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        theirs = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            appidentity.mark_user_app(theirs.pid)
            chain = appidentity._chain_pids()
            self.assertIn(mine.pid, chain)                 # FRIDAY's own helper stays protected
            self.assertNotIn(theirs.pid, chain)            # the user's program is theirs to close
        finally:
            for p in (mine, theirs):
                p.kill()
                p.wait()


class Accounts(unittest.TestCase):
    def tearDown(self):
        composio._ACCOUNTS.clear()

    def test_two_calendar_accounts_use_one_and_keep_it(self):
        replies = [{"results": [{"error": "Multiple googlecalendar accounts connected: ca_first123, ca_second456. "
                                          "Specify which one to use."}]},
                   {"results": [{"response": {"successful": True, "data": {"items": []}}}]}]
        seen = []

        def fake(fn):
            seen.append(dict(composio._ACCOUNTS))
            return replies.pop(0)
        with mock.patch.object(composio, "_c", side_effect=fake):
            r = composio._c_execute("GOOGLECALENDAR_EVENTS_LIST", {})
        self.assertTrue(r["ok"])
        self.assertEqual(composio._ACCOUNTS["googlecalendar"], "ca_first123")
        self.assertEqual(seen[1], {"googlecalendar": "ca_first123"})

    def test_without_an_account_id_it_says_what_to_do(self):
        with mock.patch.object(composio, "_c", return_value={"results": [{"error": "Multiple accounts connected"}]}):
            r = composio._c_execute("GOOGLECALENDAR_EVENTS_LIST", {})
        self.assertFalse(r["ok"])
        self.assertIn("birden çok hesap", r["error"])

    def test_execute_args_name_the_account(self):
        from core import composio_connect as cc
        client = mock.Mock()
        client.schema.return_value = {"properties": {"tools": {"items": {"properties": {
            "tool_slug": {}, "arguments": {}, "connected_account_id": {}}}}}}
        with mock.patch.object(cc, "_with_session", side_effect=lambda cl, sc, a: a), \
                mock.patch.object(cc, "_fill_required", side_effect=lambda sc, a: a):
            args = cc.execute_args(client, "GOOGLECALENDAR_EVENTS_LIST", {}, "ca_first123")
        self.assertEqual(args["tools"][0]["connected_account_id"], "ca_first123")


class ReadingTools(unittest.TestCase):
    def test_list_and_search_before_get_one(self):
        from core.function_tests_real import _read_only_tools
        tools = [{"slug": "GOOGLESHEETS_GET_SPREADSHEET_INFO"}, {"slug": "GOOGLESHEETS_SEARCH_SPREADSHEETS"},
                 {"slug": "GOOGLESHEETS_CREATE_SHEET"}]
        self.assertEqual([t["slug"] for t in _read_only_tools(tools)],
                         ["GOOGLESHEETS_SEARCH_SPREADSHEETS", "GOOGLESHEETS_GET_SPREADSHEET_INFO"])


if __name__ == "__main__":
    unittest.main()


class WorkspaceRemoved(unittest.TestCase):
    """The FRIDAY workspace was removed (user, 14.12.2026): its old queued tasks are closed, never left waiting."""

    def test_old_workspace_task_is_cancelled_with_a_reason(self):
        import tempfile
        from pathlib import Path
        from core.tasks.engine import TaskEngine
        with tempfile.TemporaryDirectory() as d:
            eng = TaskEngine(Path(d) / "tasks", Path(d) / "reports", [], autostart=False,
                             notify=lambda *a: None, log=lambda *_: None)
            t = eng.start("Eski çalışma alanı işi", deliver="silent", origin="workspace",
                          extra={"workspace": {"name": "workspace", "reference": "x"}})
            eng._dispatch()
            got = eng.store.get(t["id"])
            self.assertEqual(got["status"], "cancelled")
            self.assertIn("çalışma alanı kaldırıldı", got.get("error", ""))

    def test_nothing_of_it_is_left(self):
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        self.assertFalse((root / "integrations").exists())
        for rel in ("gui/workspace_panel.py", "plugins/second_brain.py", "core/workspace_service.py", "web/workspace.js"):
            self.assertFalse((root / rel).exists(), rel)
