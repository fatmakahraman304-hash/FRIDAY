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
