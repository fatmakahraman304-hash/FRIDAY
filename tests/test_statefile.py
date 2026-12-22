"""State files: power cut, full disk, read-only folder, two writers, a damaged file (nihai Aşama 10)."""
import errno
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import statefile as sf

ROOT = Path(__file__).resolve().parent.parent


class Files(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.p = self.d / "durum.json"
        sf._told.clear()

    def test_there_and_back(self):
        self.assertEqual(sf.read(self.p, {}), {})
        self.assertTrue(sf.write(self.p, {"ş": [1]}))
        self.assertEqual(sf.read(self.p, {}), {"ş": [1]})
        self.assertEqual([x.name for x in self.d.iterdir()], ["durum.json"])

    def test_a_damaged_file_comes_back_from_the_last_good_copy(self):
        sf.write(self.p, {"n": 1})
        sf.write(self.p, {"n": 2})
        for damage in (b"", b'{"n": 2', b"\x00" * 50, b"[1, 2]", b"\xff\xfe\x00"):
            sf.write(self.p, {"n": 2})
            self.p.write_bytes(damage)
            self.assertIn(sf.read(self.p, {}), ({"n": 1}, {"n": 2}), damage)
            self.assertIn("n", json.loads(self.p.read_text(encoding="utf-8")))
        self.assertTrue((self.d / "durum.json.bozuk").exists())

    def test_no_good_copy_starts_again_and_keeps_the_damaged_one(self):
        self.p.write_text("{bozuk", encoding="utf-8")
        self.assertEqual(sf.read(self.p, []), [])
        self.assertEqual((self.d / "durum.json.bozuk").read_text(encoding="utf-8"), "{bozuk")

    def test_a_deleted_file_stays_deleted(self):
        sf.write(self.p, {"n": 1})
        sf.write(self.p, {"n": 2})
        self.p.unlink()
        self.assertEqual(sf.read(self.p, {}), {})

    def test_full_disk_keeps_the_old_file(self):
        sf.write(self.p, {"n": 1})
        for where in ("fsync", "replace"):
            with mock.patch.object(sf.os, where, side_effect=OSError(errno.ENOSPC, "No space left on device")):
                self.assertFalse(sf.write(self.p, {"n": 2}))
            self.assertEqual(sf.read(self.p, {}), {"n": 1})
            self.assertEqual([x for x in self.d.iterdir() if x.suffix == ".tmp" and x.name.startswith(".")], [])

    def test_a_locked_file_is_not_called_damaged(self):
        sf.write(self.p, {"n": 1})
        with mock.patch.object(sf.Path, "read_text", side_effect=PermissionError("kullanımda")):
            self.assertEqual(sf.read(self.p, {}), {})
        self.assertEqual(sf.read(self.p, {}), {"n": 1})

    def test_windows_scanner_holding_the_file(self):
        real, tries = os.replace, []

        def busy(a, b):
            tries.append(1)
            if len(tries) < 3:
                raise PermissionError(13, "kullanımda")
            real(a, b)
        with mock.patch.object(sf.os, "replace", busy):
            self.assertTrue(sf.write(self.p, {"n": 1}))
        self.assertEqual(sf.read(self.p, {}), {"n": 1})

    def test_killed_while_writing(self):
        """A process ended at a random moment, twenty times: the file is always whole."""
        code = ("import sys; sys.path.insert(0, sys.argv[1])\nfrom core import statefile\nn = 0\n"
                "while True:\n    n += 1\n    statefile.write(sys.argv[2], {'n': n, 'dolgu': 'x' * 200000})\n")
        for i in range(20):
            # the interpreter itself: in a venv on Windows sys.executable is a launcher, and killing it leaves the writer for a moment
            proc = subprocess.Popen([getattr(sys, "_base_executable", None) or sys.executable, "-c", code, str(ROOT), str(self.p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            end = time.monotonic() + 10
            while not self.p.exists() and time.monotonic() < end:
                time.sleep(0.01)
            time.sleep(0.01 + 0.007 * i)
            proc.kill()
            proc.wait()
            self.assertEqual(len(json.loads(self.p.read_text(encoding="utf-8"))["dolgu"]), 200000)

    def test_two_writers_and_a_reader(self):
        seen = []

        def write(k):
            for n in range(40):
                sf.write(self.p, {"k": k, "n": n, "pad": "y" * 5000})

        def read():
            while any(t.is_alive() for t in ts[:2]):
                got = sf.read(self.p, {})
                if got:
                    seen.append(len(got["pad"]))
        ts = [threading.Thread(target=write, args=(k,)) for k in range(2)] + [threading.Thread(target=read)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(set(seen), {5000})


class InUse(unittest.TestCase):
    def test_damaged_routines_are_not_wiped_by_the_next_save(self):
        from core.routines.engine import RoutineEngine
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "rutin.json"
            host = mock.Mock()
            e = RoutineEngine(p, host, log=lambda *_: None, autostart=False)
            for name in ("Günaydın", "Kira"):
                e.add(name=name, kind="say", text=name, trigger={"type": "command"})
            p.write_text(p.read_text(encoding="utf-8")[:40], encoding="utf-8")          # the laptop's battery died here
            e = RoutineEngine(p, host, log=lambda *_: None, autostart=False)
            e.add(name="Yeni", kind="say", text="x", trigger={"type": "command"})
            names = {r["name"] for r in RoutineEngine(p, host, log=lambda *_: None, autostart=False).list()}
            self.assertLessEqual({"Günaydın", "Yeni"}, names)

    def test_a_timer_that_could_not_be_saved_is_not_promised(self):
        from plugins import smart_home as sh
        with mock.patch.object(sh, "_cfg", return_value={"url": "u", "token": "t"}), mock.patch.object(sh, "_load_timers", return_value=[]), \
                mock.patch.object(sh, "_save_timers", return_value=False):
            self.assertIn("kurulmadı", sh.run({"action": "off", "target": "salon", "after_minutes": 5}))


if __name__ == "__main__":
    unittest.main()
