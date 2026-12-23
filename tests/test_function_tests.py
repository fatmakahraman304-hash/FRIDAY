"""HER İŞ DENENİYOR: every job really tried once, and put back afterwards."""
import os
import re
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import audit_mode
from core import function_tests as ft
from core import system_audit as sa

_saved = {}


def setUpModule():
    _saved.update({k: v for k, v in sys.modules.items() if k.startswith(("plugins", "actions"))})


def tearDownModule():
    # Tool discovery re-imports every tool; other test files hold the modules they imported.
    for k in [k for k in sys.modules if k.startswith(("plugins", "actions"))]:
        if k in _saved:
            sys.modules[k] = _saved[k]
        else:
            del sys.modules[k]
    ft._registries.clear()


class Catalogue(unittest.TestCase):
    def test_every_tool_named_in_a_test_exists(self):
        acts, plug = ft.registries()
        from core import function_tests_real
        src = open(ft.__file__, encoding="utf-8").read() + open(function_tests_real.__file__, encoding="utf-8").read()
        named = set(re.findall(r'call\("([a-z_]+)"', src)) | set(re.findall(r'simple\("([a-z_]+)"', src)) \
            | set(re.findall(r'_ui_panel\("([a-z_]+)"', src))
        self.assertGreater(len(named), 25)
        missing = [n for n in named if not (acts.has(n) or plug.has(n))]
        self.assertEqual(missing, [])

    def test_every_tool_is_tried_or_says_why_not(self):
        acts, plug = ft.registries()
        tools = {d["name"] for d in acts.get_tool_declarations() + plug.get_tool_declarations()}
        from core import function_tests_real
        src = open(ft.__file__, encoding="utf-8").read() + open(function_tests_real.__file__, encoding="utf-8").read()
        named = set(re.findall(r'(?:call|simple|_ui_panel)\("([a-z_]+)"', src))
        uncovered = sorted(tools - named - ft.DIRECT_TOOLS - ft.NOT_TRIED_TOOLS)
        self.assertEqual(uncovered, [], "A new tool needs a test in core/function_tests.py "
                                        "(or a place in NOT_TRIED_TOOLS with the reason in NOT_TRIED).")

    def test_titles_unique_and_areas_known(self):
        rows = ft.tests()
        titles = [t for t, _a, _f in rows]
        self.assertEqual(len(titles), len(set(titles)))
        for _t, area, _f in rows:
            self.assertIn(area, sa.AREAS)

    def test_audit_runs_the_jobs_first_and_scores_them_by_area(self):
        groups = [g for g, _t, _f in sa.plan(components=False, devices=False)]
        self.assertEqual(groups[0], sa.G_GET)                      # what to download comes first, then the jobs
        self.assertEqual(next(g for g in groups if g != sa.G_GET), sa.G_DO)
        self.assertNotIn(sa.G_DO, [g for g, _t, _f in sa.plan(components=False, devices=False, jobs=False)])
        row = {"group": sa.G_DO, "title": "Web araması", "status": sa.FAIL}
        self.assertEqual(sa.area_of(row), "Günlük araçlar")
        self.assertEqual(sa.area_scores([row])["Günlük araçlar"]["score"], 0)


class Judge(unittest.TestCase):
    def test_outcomes(self):
        self.assertEqual(ft.judge("status=failed action=x reason=y", "İş")[0], ft.FAIL)
        self.assertEqual(ft.judge("status=unverified action=x", "İş")[0], ft.WARN)
        self.assertEqual(ft.judge("", "İş")[0], ft.FAIL)
        self.assertEqual(ft.judge("sonuç 42", "İş", need="42")[0], ft.OK)
        self.assertEqual(ft.judge("sonuç 41", "İş", need="42")[0], ft.FAIL)


class PutBack(unittest.TestCase):
    def test_todo_item_is_removed_again(self):
        items = []

        def fake(tool, args):
            if args["action"] == "add":
                items.append(args["item"])
                return "eklendi"
            if args["action"] == "done":
                items.remove(args["item"])
                return "çıktı"
            return "\n".join(items) or "boş"
        with mock.patch.object(ft, "call", side_effect=fake):
            self.assertEqual(ft.t_todo()[0], ft.OK)
        self.assertEqual(items, [])

    def test_todo_that_stays_is_a_failure(self):
        with mock.patch.object(ft, "call", side_effect=lambda t, a: ft.TODO_MARK):
            self.assertEqual(ft.t_todo()[0], ft.FAIL)

    def test_open_close_never_touches_an_app_already_open(self):
        from core import appidentity
        with mock.patch.object(ft, "WINDOWS", True), \
                mock.patch.object(appidentity, "running", return_value=[object()]), \
                mock.patch.object(ft, "call") as call:
            self.assertEqual(ft.t_open_close()[0], ft.SKIP)
        call.assert_not_called()

    def test_open_close_opens_then_closes(self):
        from core import appidentity
        state = {"open": False}
        calls = []

        def fake_call(tool, args):
            calls.append((tool, args))
            state["open"] = tool == "open_app"
            return "status=started"
        with mock.patch.object(ft, "WINDOWS", True), \
                mock.patch.object(appidentity, "running", side_effect=lambda _a: [1] if state["open"] else []), \
                mock.patch.object(ft, "call", side_effect=fake_call), mock.patch.object(ft.time, "sleep"):
            status, detail, _ = ft.t_open_close()
        self.assertEqual(status, ft.OK, detail)
        self.assertEqual([c[0] for c in calls], ["open_app", "computer_control"])
        self.assertEqual(calls[1][1]["action"], "close_app")

    def test_browser_never_closes_a_tab_it_cannot_bring_forward(self):
        from core import front, appidentity
        win = mock.Mock(titles=[ft.PAGE_TITLE + " - Google Chrome"])
        seen = iter([None, win, win])
        with mock.patch.object(ft, "WINDOWS", True), mock.patch.object(ft, "_offline", return_value=False), \
                mock.patch.object(ft, "_page_window", side_effect=lambda: next(seen, win)), \
                mock.patch.object(appidentity, "focus", return_value=True), \
                mock.patch.object(front, "_window_title", return_value="Belgelerim - Word"), \
                mock.patch.object(ft, "call", return_value="status=done") as call, \
                mock.patch.object(ft.time, "sleep"):
            status, _detail, _ = ft.t_browser()
        self.assertEqual(status, ft.WARN)
        self.assertNotIn("close_tab", str(call.call_args_list))

    def test_file_jobs_use_a_throwaway_folder_and_leave_nothing(self):
        from pathlib import Path
        before = {p.name for p in Path.home().glob(".friday-denetim-*")}
        status, detail, _ = ft.t_files()
        self.assertEqual(status, ft.OK, detail)
        self.assertEqual({p.name for p in Path.home().glob(".friday-denetim-*")}, before)

    def test_local_jobs_pass_here(self):
        for fn in (ft.t_studio_math, ft.t_holo, ft.t_chess, ft.t_file_processor, ft.t_code_run):
            with audit_mode.running():                      # as the audit does: it answers for its own throw-away program
                status, detail, _ = fn()
            self.assertEqual(status, ft.OK, f"{fn.__name__}: {detail}")


if __name__ == "__main__":
    unittest.main()
