"""The recorder of crashes below Python must not be one itself."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]

# Threads that come and go, and one in which Windows reports an error that is handled at once, as COM does by the hundred.
BUSY = """
import ctypes, sys, threading, time
from pathlib import Path
from core import logbook
logbook._watch_hard_crashes(Path(sys.argv[1]))
end = time.monotonic() + 15
def deep(n):
    return deep(n - 1) if n else sum(range(5))
def born():
    while time.monotonic() < end:
        t = threading.Thread(target=deep, args=(20,)); t.start(); t.join()
def harmless():
    while time.monotonic() < end:
        try: ctypes.windll.kernel32.RaiseException(0x80040155, 0, 0, None)
        except OSError: pass
ts = [threading.Thread(target=f) for f in (born, born, harmless)]
[t.start() for t in ts]; [t.join() for t in ts]
print("bitti")
"""
DIES = """
import faulthandler, sys
from pathlib import Path
from core import logbook
logbook._watch_hard_crashes(Path(sys.argv[1]))
def the_place(): faulthandler._sigsegv()
the_place()
"""


class CrashRecord(unittest.TestCase):
    def run_it(self, code: str):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if k != "PYTHONFAULTHANDLER"}
            r = subprocess.run([sys.executable, "-c", code, d], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            return r, (Path(d) / "cokme.log").read_text(encoding="utf-8", errors="replace")

    def test_a_real_crash_still_leaves_its_place(self):
        r, log = self.run_it(DIES)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("the_place", log)

    def test_only_the_thread_it_happened_in_is_read(self):
        from core import logbook
        with tempfile.TemporaryDirectory() as d, mock.patch("faulthandler.enable") as on, mock.patch.object(logbook, "_crash_file", None):
            logbook._watch_hard_crashes(Path(d))
            self.assertIs(on.call_args.kwargs["all_threads"], False)
            logbook._crash_file.close()

    @unittest.skipUnless(os.name == "nt", "Windows reports handled errors, other systems do not")
    def test_handled_windows_errors_do_not_bring_friday_down(self):
        r, log = self.run_it(BUSY)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("bitti", r.stdout)
        self.assertIn("0x80040155", log)
        self.assertNotIn("access violation", log)
        self.assertNotIn("freed thread state", log)


class ComHome(unittest.TestCase):
    def test_nobody_opens_or_closes_com_next_to_it(self):
        """Closing COM for a thread while its objects are held is what core/com_home.py is there to end."""
        for f in [*(ROOT / "core").rglob("*.py"), *(ROOT / "actions").rglob("*.py"), *(ROOT / "plugins").rglob("*.py")]:
            if f.name in ("com_home.py", "com_apps.py"):
                continue
            text = f.read_text(encoding="utf-8")
            for word in ("CoInitialize", "CoUninitialize"):
                self.assertNotIn(word, text, f"{f.name}: core/com_home.ready() is the way")

    def test_a_program_is_let_go_before_com_is_closed(self):
        import types
        import weakref
        from core import com_apps
        seen, held = [], []

        class App:
            pass

        def dispatch(*_a):
            app = App()
            held.append(weakref.ref(app))
            return app

        def fails(app):
            mine = app                                         # noqa: F841 - the error's own frame holds it
            raise ValueError("olmadı")
        com = types.SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: seen.append(held[-1]() is None))
        with mock.patch.dict(sys.modules, {"pythoncom": com}), mock.patch.object(com_apps, "WINDOWS", True), mock.patch.object(com_apps, "_dispatch", dispatch):
            self.assertEqual(com_apps.with_app("X", lambda app: 7), 7)
            with self.assertRaises(ValueError):
                com_apps.with_app("X", fails)
            import time
            for _ in range(100):
                if len(seen) == 2:
                    break
                time.sleep(0.02)
        self.assertEqual(seen, [True, True])

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_reading_goes_on_after_the_first_reader_has_ended(self):
        import ctypes
        import threading
        import time
        from core import screenview
        hwnd, rows, wrong = ctypes.windll.user32.GetDesktopWindow(), [], []

        def look():
            try:
                rows.append(screenview._scan_at_once(hwnd, 1.0, time.monotonic() + 5))
            except Exception as exc:
                wrong.append(repr(exc))
        for _ in range(5):
            t = threading.Thread(target=look)
            t.start()
            t.join(20)
        look()
        self.assertEqual(wrong, [])
        self.assertEqual(len(rows), 6)


if __name__ == "__main__":
    unittest.main()
