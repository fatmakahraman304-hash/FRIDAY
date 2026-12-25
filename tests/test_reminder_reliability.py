"""Reminder registration must preserve separate tasks and valid OS commands."""
import ctypes
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from xml.etree import ElementTree

from actions import reminder


class ReminderReliability(unittest.TestCase):
    def test_same_time_reminders_get_distinct_system_jobs(self):
        due = datetime.now() + timedelta(days=1)
        base = {"date": due.strftime("%Y-%m-%d"), "time": due.strftime("%H:%M")}
        names = []
        with patch.object(reminder, "_get_os", return_value="windows"), \
             patch.object(reminder, "_mirror_to_cloud", return_value=""), \
             patch.object(reminder, "_share_with_devices", return_value=""), \
             patch.object(reminder, "_add_spoken_routine", return_value=""), \
             patch.object(reminder, "_write_notify_script", side_effect=lambda name, *a: Path(name)), \
             patch.object(reminder, "_schedule_windows", side_effect=lambda dt, name, *a: names.append(name) or name):
            reminder.reminder({**base, "message": "İlk"})
            reminder.reminder({**base, "message": "İkinci"})
        self.assertEqual(len(names), 2)
        self.assertNotEqual(names[0], names[1])

    def test_said_after_midnight_the_morning_is_named(self):
        """At one in the morning "yarın sabah 9" may be the morning that comes in eight hours: it is set, and the answer says which one."""
        class Night(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2027, 1, 14, 1, 0)

        def said(hour: int, day: int) -> str:
            with patch.object(reminder, "datetime", Night), patch.object(reminder, "_when", return_value=datetime(2027, 1, day, hour, 0)), patch.object(reminder, "_get_os", return_value="windows"), \
                    patch.object(reminder, "_mirror_to_cloud", return_value=""), patch.object(reminder, "_share_with_devices", return_value=""), patch.object(reminder, "_add_spoken_routine", return_value=""), \
                    patch.object(reminder, "_write_notify_script", side_effect=lambda name, *a: Path(name)), patch.object(reminder, "_schedule_windows", side_effect=lambda dt, name, *a: name):
                return reminder.reminder({"date": "x", "time": "x", "message": "İlaç"})
        self.assertIn("ertesi sabah (15.01)", said(9, 15))
        self.assertNotIn("Gece yarısını geçtik", said(9, 14) + said(20, 15) + said(9, 16))

    def test_windows_xml_escapes_special_characters_in_script_path(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reminder, "_scripts_dir", return_value=Path(directory)):
            def create(args, **kwargs):
                xml_path = Path(args[args.index("/XML") + 1])
                root = ElementTree.fromstring(xml_path.read_text(encoding="utf-16"))
                ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
                self.assertIn("Me & You", root.find(".//t:Arguments", ns).text)
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            with patch.object(reminder.subprocess, "run", side_effect=create):
                job = reminder._schedule_windows(datetime(2030, 1, 1), "job", Path(directory) / "Me & You.py", "x")
        self.assertEqual(job, "job")

    def test_linux_at_quotes_paths_with_spaces(self):
        calls = []
        def which(name):
            return "/bin/at" if name == "at" else None
        def run(args, **kwargs):
            calls.append(kwargs["input"])
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        with patch.object(reminder.shutil, "which", side_effect=which), \
             patch.object(reminder.sys, "executable", "/some dir/python"), \
             patch.object(reminder.subprocess, "run", side_effect=run):
            # This models a Linux path even when the test suite runs on Windows.
            reminder._schedule_linux(datetime(2030, 1, 1), "job", PurePosixPath("/some dir/task.py"))
        self.assertEqual(calls, ["'/some dir/python' '/some dir/task.py'\n"])

    def ring(self, os_name, shown=1):
        """Write the program that rings and run it alone, as the system would. (what it said, did it end well, is it still there)"""
        said, text = [], "Ali'nin \"çayı\" 🍵 \\ {hazır}"
        with tempfile.TemporaryDirectory() as folder, patch.object(reminder, "_scripts_dir", return_value=Path(folder)):
            path = reminder._write_notify_script("job", text, os_name, datetime(2030, 1, 2, 9, 5))
            self.assertTrue(path.read_text(encoding="utf-8").isascii())
            windll = SimpleNamespace(user32=SimpleNamespace(MessageBoxW=lambda _o, body, title, _k: said.append((body, title)) or shown))
            with patch.object(ctypes, "windll", windll, create=True), patch.object(sys, "argv", ["job"]), \
                    patch.dict(sys.modules, {"winsound": SimpleNamespace(Beep=lambda *a: None)}), \
                    patch.object(subprocess, "run", lambda args, **k: said.append(tuple(args)) or SimpleNamespace(returncode=1 - shown)), \
                    self.assertRaises(SystemExit) as end:
                runpy.run_path(str(path))
            return said, text, end.exception.code, path.exists()

    def test_the_program_that_rings_works_alone(self):
        for os_name in ("windows", "mac", "linux"):
            with self.subTest(os_name):
                said, text, code, left = self.ring(os_name)
                self.assertEqual((len(said), code, left), (1, 0, False))
                self.assertIn(text, said[0])
                self.assertIn("FRIDAY hatırlatıyor — 02.01 09:05", said[0])

    def test_one_that_could_not_be_shown_is_not_thrown_away(self):
        for os_name in ("windows", "linux"):
            self.assertEqual(self.ring(os_name, shown=0)[2:], (1, True))

    def test_waiting_reminders_of_the_broken_version_are_put_right(self):
        old = "message = {}\ntry:\n    import plyer\nexcept Exception as e:\n    _swallowed(e)\n"
        with tempfile.TemporaryDirectory() as folder, patch.object(reminder, "_scripts_dir", return_value=Path(folder)), \
                patch.object(reminder, "_get_os", return_value="windows"):
            ahead, gone = Path(folder) / "FRIDAYReminder_20300102_090500_ab12cd34.py", Path(folder) / "FRIDAYReminder_20200102_090500_ab12cd34.py"
            for path in (ahead, gone):
                path.write_text(old.format(json.dumps("çayı kapat")), encoding="utf-8")
            self.assertEqual(reminder.repair_waiting(datetime(2026, 12, 23)), 1)
            self.assertIn(ascii("çayı kapat"), ahead.read_text(encoding="utf-8"))
            self.assertNotIn("_swallowed", ahead.read_text(encoding="utf-8"))
            self.assertIn("_swallowed", gone.read_text(encoding="utf-8"))
            self.assertEqual(reminder.repair_waiting(datetime(2026, 12, 23)), 0)

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_windows_takes_the_task_and_opens_the_window(self):
        name = f"FRIDAYTest_{uuid4().hex[:8]}"
        with tempfile.TemporaryDirectory() as folder, patch.object(reminder, "_scripts_dir", return_value=Path(folder)):
            path = reminder._write_notify_script(name, "çay", "windows", datetime.now())
            try:
                self.assertEqual(reminder._schedule_windows(datetime.now() + timedelta(days=1), name, path, "çay"), name)
                self.assertEqual(subprocess.run(["schtasks", "/Query", "/TN", name], capture_output=True).returncode, 0)
            finally:
                subprocess.run(["schtasks", "/Delete", "/TN", name, "/F"], capture_output=True)
            ran = subprocess.run([sys.executable, str(path), "--deneme"], capture_output=True, text=True, errors="replace", timeout=60)
            self.assertEqual((ran.returncode, path.exists()), (0, False), ran.stderr)


if __name__ == "__main__":
    unittest.main()
