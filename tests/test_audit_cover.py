"""The audit measures what it reached: what exists, what the trials used, and what is left is named."""
import sys
import unittest
from unittest import mock

from core import audit_cover as ac


class Choices(unittest.TestCase):
    def test_choices_come_from_the_declaration(self):
        def tool(prop):
            import json
            return json.dumps({"parameters": {"properties": prop}})
        self.assertEqual(ac.choices(tool({"action": {"enum": ["on", "off"]}})), ["on", "off"])
        self.assertEqual(ac.choices(tool({"action": {"description": "on (now | later) | off | status — what it is; set: x"}})), ["on", "off", "status"])
        self.assertEqual(ac.choices(tool({"action": {"description": "what to do"}})), [])
        self.assertEqual(ac.choices(tool({"city": {"description": "a | b"}})), [])
        self.assertEqual(ac.choices("not json"), [])


class Measure(unittest.TestCase):
    def setUp(self):
        for name, value in (("tools", lambda: {"lamp": ["on", "off"], "say": [], "manage_monitor": ["add"]}),
                            ("functions", lambda: {"core/a.py": frozenset({"x", "y"}), "core/b.py": frozenset({"z"})})):
            p = mock.patch.object(ac, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_what_nobody_tried_is_named(self):
        row = {"calls": [["lamp", "on"], ["say", ""]], "code": {"core/a.py": ["x", "X.<locals>.q"]}}
        got = ac.measure(row)
        self.assertEqual((got["tools"], got["tools_all"], got["missing"]), (3, 4, ["lamp off"]))
        self.assertEqual((got["idle"], got["functions"], got["functions_all"]), (["core/b.py"], 1, 3))
        ok, text = ac.verdict(row)
        self.assertFalse(ok)
        self.assertIn("lamp off", text)
        self.assertIn("core/b.py", text)

    def test_all_tried_is_a_pass_and_no_run_is_not(self):
        row = {"calls": [["lamp", "on"], ["lamp", "off"], ["say", ""]], "code": {"core/a.py": ["x"], "core/b.py": ["z"]}}
        self.assertTrue(ac.verdict(row)[0])
        self.assertIsNone(ac.verdict({})[0])
        self.assertTrue(ac.verdict({**row, "code": {}})[0])          # an older Python: only the tools are measured
        self.assertNotIn("kod dosyası", ac.verdict({**row, "code": {}})[1])


class SideBySide(unittest.TestCase):
    def test_several_runs_are_one_result(self):
        from core import trials
        a = {"x": {"ok": True}, "*": {"ok": True, "detail": "son satır"}, trials.COVER: {"ok": True, "calls": [["lamp", "on"]], "code": {"core/a.py": ["x"]}}}
        b = {"y": {"ok": False}, "*": {"ok": False, "detail": "çöktü"}, trials.COVER: {"ok": True, "calls": [["lamp", "on"], ["lamp", "off"]], "code": {"core/a.py": ["y"]}}}
        got = trials._joined([a, b])
        self.assertEqual((got["*"]["ok"], got["*"]["detail"]), (False, "çöktü"))          # a run that died is not hidden by the others
        self.assertEqual(len(got[trials.COVER]["calls"]), 2)
        self.assertEqual(got[trials.COVER]["code"], {"core/a.py": ["x", "y"]})
        self.assertIn("y", got)

    def test_every_trial_is_run_exactly_once(self):
        from core import trials
        dealt = []
        with mock.patch.object(trials, "run", lambda names=(): dealt.extend(names) or {"*": {"ok": True}}):
            trials.run_side_by_side(3)
        self.assertEqual(sorted(dealt), sorted([*trials.load(), *trials._apart()]))


class Theirs(unittest.TestCase):
    """What the user taught her, and the projects made on their computer, are not holes in FRIDAY's own trials."""

    def test_a_learned_tool_is_not_counted(self):
        from core import feature_catalog as fc
        with mock.patch.object(fc, "declarations", lambda: {"lamp": "{}", "satranc_oyna": "{}"}), mock.patch.object(fc, "learned", lambda: {"satranc_oyna"}):
            self.assertEqual(set(ac.tools()), {"lamp"})

    def test_a_project_of_the_user_is_not_counted(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            for name in ("memory/bank.py", "memory/workspace/projects/ab12/oyun.py"):
                (Path(d) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(d) / name).write_text("def x():\n    pass\n", encoding="utf-8")
            with mock.patch.object(ac, "ROOT", Path(d)):
                self.assertEqual(set(ac.functions.__wrapped__()), {"memory/bank.py"})

    def test_which_tools_are_learned(self):
        from core import feature_catalog as fc, plugin_loader as pl
        rows = [{"name": "satranc_oyna", "external": True}, {"name": "chess", "external": False}]
        with mock.patch.object(pl.PluginRegistry, "list_for_ui", lambda _s: rows), mock.patch.object(fc, "_LEARNED", set()):
            fc.declarations.__wrapped__()
            self.assertEqual(fc._LEARNED, {"satranc_oyna"})


class Honest(unittest.TestCase):
    def test_every_exception_is_a_real_file_with_a_reason(self):
        for name, why in ac.NOT_HERE.items():
            self.assertTrue((ac.ROOT / name).is_file(), name)
            self.assertGreater(len(why), 15)

    @unittest.skipUnless(hasattr(sys, "monitoring"), "needs Python 3.12")
    def test_a_function_is_seen_the_first_time_it_starts(self):
        from core import intent
        ran = {}
        self.assertTrue(ac.watch_code(ac.ROOT, ran))
        try:
            intent.kind("ışığı aç")
        finally:
            sys.monitoring.set_events(sys.monitoring.PROFILER_ID, 0)
            sys.monitoring.free_tool_id(sys.monitoring.PROFILER_ID)
        self.assertIn("kind", ran.get("core/intent.py", ()))


if __name__ == "__main__":
    unittest.main()
