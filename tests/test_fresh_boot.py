"""The computer was switched on a minute ago. time.monotonic() counts from the start of the computer, so "never yet"
must not be written as 0: 'at most every ten minutes' then means 'not in the first ten minutes'."""
import ast
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class FreshBoot(unittest.TestCase):
    def test_chrome_pairing_is_asked_at_once(self):
        from core import chrome_bridge as cb
        b = cb.Bridge.__new__(cb.Bridge)
        with mock.patch.object(cb.time, "monotonic", return_value=40.0), mock.patch("core.confirm.request", return_value="") as ask:
            b._ask_to_pair()
            end = time.time() + 5
            while not ask.called and time.time() < end:
                time.sleep(0.02)
            self.assertTrue(ask.called)
            b._ask_to_pair()
            time.sleep(0.1)
        self.assertEqual(ask.call_count, 1, "asked twice within ten minutes")

    def test_system_alert_and_proactive_talk_do_not_wait_for_uptime(self):
        from actions import proactive, system_monitor as sm
        with mock.patch.object(sm.time, "monotonic", return_value=40.0):
            m = sm.SystemMonitor()
            self.assertTrue(m._can_alert("cpu"))
            m._record("cpu")
            self.assertFalse(m._can_alert("cpu"))
        e = proactive.ProactiveEngine(min_silence_secs=10)
        with mock.patch.object(proactive.time, "monotonic", return_value=40.0):
            self.assertTrue(e.should_trigger(20.0))

    def test_nothing_was_asked_before_the_user_spoke(self):
        from tests._main_import import load_main
        self.assertGreater(40.0 - load_main().FridayLive._last_user_at, 90)


class ProgramOutput(unittest.TestCase):
    """On Windows a program's text is read with the computer's code page: one unknown byte ended the reading and the
    whole answer was lost."""

    def test_every_reader_survives_unknown_bytes(self):
        bad = []
        files = [p for d in ("core", "plugins", "actions", "gui", "dashboard", "memory", "providers") for p in (ROOT / d).rglob("*.py")]
        for p in [*files, ROOT / "main.py", ROOT / "ui.py", ROOT / "setup.py"]:
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in ("run", "Popen", "check_output"):
                    kw = {k.arg: k.value for k in n.keywords}
                    if any(isinstance(kw.get(k), ast.Constant) and kw[k].value is True for k in ("text", "universal_newlines")) and "errors" not in kw:
                        bad.append(f"{p.relative_to(ROOT)}:{n.lineno}")
        self.assertEqual(bad, [])

    def test_turkish_output_of_a_script_is_read_right(self):
        from actions import code_helper as ch, dev_agent as da
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.py"
            f.write_text("print('ölçü şantiye İğdır ✓')\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"PYTHONIOENCODING": "cp1254:replace"}):     # what a Turkish Windows does
                self.assertIn("ölçü şantiye İğdır ✓", ch._run_file(f, [], 30))
                self.assertEqual(da._child_env()["PYTHONIOENCODING"], "utf-8")


if __name__ == "__main__":
    sys.exit(unittest.main())
