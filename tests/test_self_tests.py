"""FRIDAY's own tests inside the system audit: run in a clean copy without the user's keys or memory,
read correctly, never started again from inside themselves; the photo tests really catch a lost picture."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import self_tests as st
from core import system_audit as sa

SAMPLE_FAIL = """..F.E
======================================================================
FAIL: test_image_is_sent (tests.test_image_reaches_every_model.EveryRung.test_image_is_sent)
----------------------------------------------------------------------
ERROR: test_open (tests.test_holo.Holo.test_open)
----------------------------------------------------------------------
Ran 2140 tests in 371.402s

FAILED (failures=1, errors=1, skipped=84)
"""
SAMPLE_OK = "....\n----------------------------------------------------------------------\nRan 2140 tests in 360.0s\n\nOK (skipped=84)\n"


class Reading(unittest.TestCase):
    def test_broken_tests_are_named(self):
        r = st.parse(SAMPLE_FAIL)
        self.assertEqual(r["ran"], 2140)
        self.assertFalse(r["ok"])
        self.assertEqual([k for k, _ in r["broken"]], ["başarısız", "hata"])
        self.assertIn("test_image_reaches_every_model.EveryRung.test_image_is_sent", r["broken"][0][1])

    def test_all_green(self):
        r = st.parse(SAMPLE_OK)
        self.assertTrue(r["ok"])
        self.assertEqual(r["skipped"], 84)

    def test_audit_row_lists_what_broke(self):
        res = dict(st.parse(SAMPLE_FAIL), total_seconds=380.0, how="git", timed_out=False, tail="")
        with patch.object(st, "run", return_value=res):
            status, detail, fix = st.audit_row()
        self.assertEqual(status, "fail")
        self.assertIn("2 tanesi kırık", detail)
        self.assertIn("Holo.test_open", detail)
        self.assertTrue(fix)


class Isolation(unittest.TestCase):
    def test_never_started_again_from_inside_the_tests(self):
        with patch.dict(os.environ, {st.GUARD: "1"}):
            self.assertEqual(st.audit_row()[0], "skip")

    def test_the_copy_holds_no_keys_or_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "friday"
            for rel, text in (("tests/test_x.py", "import unittest"), ("core/a.py", "x = 1"),
                              ("config/api_keys.json", '{"gemini_api_key": "GİZLİ"}'),
                              ("memory/long_term.json", "{}"), ("memory/x.db", "db"), ("memory/memory_manager.py", "")):
                (fake / rel).parent.mkdir(parents=True, exist_ok=True)
                (fake / rel).write_text(text, encoding="utf-8")
            dest = Path(tmp) / "kopya"
            with patch.object(st, "ROOT", fake):
                how = st._copy(dest)
            self.assertEqual(how, "kopya")
            self.assertTrue((dest / "core" / "a.py").is_file())
            self.assertTrue((dest / "memory" / "memory_manager.py").is_file())
            for gone in ("config/api_keys.json", "memory/long_term.json", "memory/x.db"):
                self.assertFalse((dest / gone).exists(), gone)

    def test_it_is_a_row_of_the_audit(self):
        titles = [t for t, _f in sa.CODE]
        self.assertTrue(any("kendi testleri" in t for t in titles))
        self.assertTrue(any("teknik satır" in t for t in titles))


class PhotoChecks(unittest.TestCase):
    """The audit's photo test passes when the picture reaches the model and fails when it is lost."""

    def _eye(self, contents, **kw):
        from core import function_tests as ft
        from core import gemini
        return gemini._Reply(ft.VISION_NUMBER if gemini.has_image(contents) else "Fotoğraf simsiyah görünüyor.")

    def test_seen(self):
        from core import function_tests as ft
        from actions import file_processor as fp
        with patch.object(ft, "_offline", return_value=False), patch.object(fp.gemini, "call", side_effect=self._eye):
            self.assertEqual(ft.t_vision()[0], "ok")

    def test_lost_picture_is_caught(self):
        from core import function_tests as ft
        from actions import file_processor as fp

        def blind(contents, **kw):
            return self._eye([c for c in contents if isinstance(c, str)])
        with patch.object(ft, "_offline", return_value=False), patch.object(fp.gemini, "call", side_effect=blind):
            status, detail, _fix = ft.t_vision()
        self.assertEqual(status, "fail")
        self.assertIn("göremedi", detail)


if __name__ == "__main__":
    unittest.main()


class ConsolePython(unittest.TestCase):
    """21.12.2026: 29 tests broke only on the laptop — they ran under FRIDAY's pythonw.exe."""

    def test_pythonw_is_swapped_for_its_console_twin(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "python.exe").write_bytes(b"")
            (Path(d) / "pythonw.exe").write_bytes(b"")
            self.assertEqual(Path(st.console_python(str(Path(d) / "pythonw.exe"))).name, "python.exe")
            self.assertEqual(Path(st.console_python(str(Path(d) / "python.exe"))).name, "python.exe")

    def test_without_a_twin_the_same_python_is_kept(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            only = Path(d) / "pythonw.exe"
            only.write_bytes(b"")
            self.assertEqual(st.console_python(str(only)), str(only))

    def test_the_run_has_a_valid_stdin(self):
        import inspect
        src = inspect.getsource(st._unittest)
        self.assertIn("stdin=subprocess.DEVNULL", src)
        self.assertIn("console_python()", src)
