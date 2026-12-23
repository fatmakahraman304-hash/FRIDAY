"""Folder backups and tidying: what is kept can be had back, nothing of the user's is written over or thrown away by itself."""
import os
import random
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import file_tidy as ft, folder_backup as fb, hold
from core.trials import _kit


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name).resolve()
        self.work = self.tmp / "ev" / "Villa"
        self.work.mkdir(parents=True)
        for p in (patch.object(fb, "home", lambda: self.tmp / "yedek"), patch.object(fb, "_path", lambda: self.tmp / "b.json"), patch("actions.file_controller._SAFE_ROOTS", [self.tmp]),
                  patch("plugins.my_documents._folder", lambda t: Path(t) if os.path.isabs(t) else self.tmp / "ev" / t)):
            p.start()
            self.addCleanup(p.stop)

    def put(self, name, body="x", root=None):
        p = (root or self.work) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body if isinstance(body, bytes) else body.encode())
        return p


class Backup(Base):
    def test_everything_comes_back_byte_for_byte(self):
        rng, want = random.Random(4), {}
        for name in ("a.txt", "çizim/ğüşİ plan.dxf", "boş.dat", "derin/" * 6 + "x.jpg", "🏠.png", ".git/config"):
            want[name] = rng.randbytes(rng.choice([0, 10, 90_000]))
            self.put(name, want[name])
        got = fb.make(self.work)
        target, n = fb.restore(self.work, got["path"])
        self.assertEqual({p.relative_to(target).as_posix(): p.read_bytes() for p in target.rglob("*") if p.is_file()}, want)
        self.assertEqual(n, len(want))

    def test_a_deleted_folder_is_found_by_its_name(self):
        import shutil
        self.put("plan.dxf", "iyi")
        _kit.use("folder_backup", {"action": "now", "folder": "Villa"})
        shutil.rmtree(self.work)
        self.assertIn("artık yok", _kit.use("folder_backup", {"action": "now", "folder": "villa"}))
        self.assertIn("1 dosya çıktı", _kit.use("folder_backup", {"action": "restore", "folder": "villa"}))
        self.assertEqual(next((self.tmp / "ev").glob("Villa (yedek*/plan.dxf")).read_text(), "iyi")

    def test_a_file_that_cannot_be_read_is_named_and_the_next_backup_tries_again(self):
        self.put("iyi.txt")
        bad = self.put("kilitli.dwg")
        real = open

        def locked(f, *a, **k):
            if str(f) == str(bad):
                raise PermissionError(13, "kilitli")
            return real(f, *a, **k)
        with patch.object(fb, "open", locked, create=True):
            got = fb.make(self.work)
        self.assertEqual((got["files"], got["missed"]), (1, ["kilitli.dwg"]))
        self.assertFalse(fb.make(self.work)["same"])

    def test_stopping_and_a_full_disk_leave_nothing_behind(self):
        import threading
        self.put("a.txt")
        stop = threading.Event()
        stop.set()
        with self.assertRaises(fb.BackupError):
            fb.make(self.work, stop=stop)
        with patch("shutil.disk_usage", return_value=type("U", (), {"free": 10})()):
            with self.assertRaisesRegex(fb.BackupError, "yer az"):
                fb.make(self.work)
        self.assertEqual([p for p in (self.tmp / "yedek").rglob("*") if p.suffix in (".zip", ".part")], [])

    def test_only_daily_ones_are_cleared_away(self):
        self.put("a.txt")
        mine = fb.make(self.work)["path"]
        place = mine.parent
        for i in range(14):
            (place / f"2020-01-{i + 1:02d} 000000{fb.AUTO}.zip").write_bytes(b"PK")
        self.put("a.txt", "yeni")
        fb.make(self.work, auto=True)
        self.assertEqual(len(list(place.glob(f"*{fb.AUTO}.zip"))), fb.KEEP_AUTO)
        self.assertTrue(mine.exists())

    def test_the_day_asked_for(self):
        items = [Path(f"{d} 100000.zip") for d in ("2026-12-22", "2026-12-20", "2026-12-20", "2026-12-01")]
        for day, want in (("", 0), ("2026-12-21", 1), ("2026-12-20", 1), ("2026-12-10", 3), ("2026-11-01", None)):
            self.assertEqual(fb.choose(items, day), None if want is None else items[want], day)

    def test_an_absent_disk_is_told_once(self):
        self.put("a.txt")
        usb = self.tmp / "usb"
        usb.mkdir()
        fb.watch(self.work, usb)
        usb.rmdir()
        now = time.time()
        self.assertIn("disk takılı mı", fb.round_(now)[0])
        self.assertEqual((fb.round_(now + 90_000), usb.exists()), ([], False))
        usb.mkdir()
        self.assertEqual(fb.round_(now + 190_000), [])
        self.assertEqual(len(fb.backups(self.work, usb)), 1)
        with patch.object(hold, "on", lambda: True), patch.object(fb, "due", lambda: [1]):
            self.assertFalse(fb.start(lambda _t: None))

    def test_a_backup_someone_changed_cannot_write_elsewhere(self):
        z = self.tmp / "2026-12-20 100000.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("../../kacti.txt", "x")
        try:
            fb.restore(self.work, z)
        except fb.BackupError:
            pass
        self.assertFalse((self.tmp / "kacti.txt").exists() or (self.tmp.parent / "kacti.txt").exists())

    def test_two_folders_of_one_name(self):
        other = self.tmp / "iş" / "Villa"
        self.put("a.txt", "ev")
        self.put("a.txt", "iş", other)
        fb.make(self.work), fb.make(other)
        self.assertEqual((len(fb.backups(self.work)), len(fb.known("villa"))), (1, 2))


class Tidy(Base):
    def test_copies_are_equal_in_every_byte(self):
        big = os.urandom(200_000)
        self.put("a.bin", big), self.put("b.bin", big), self.put("c.bin", big[:-1] + bytes([big[-1] ^ 1])), self.put("k1", b"x" * 10), self.put("k2", b"x" * 10)
        groups, looked = ft.duplicates(self.work)
        self.assertEqual([[p.name for p in g] for g in groups], [["a.bin", "b.bin"]])
        self.assertEqual(looked, 3)

    def test_the_one_that_stays(self):
        a, b, c = self.put("plan (1).jpg", b"A" * 2000), self.put("plan.jpg", b"A" * 2000), self.put("alt/plan.jpg", b"A" * 2000)
        os.utime(a, (1, 1)), os.utime(c, (5, 5)), os.utime(b, (9, 9))
        self.assertEqual(ft.duplicates(self.work)[0][0][0], c)

    def test_changed_between_the_question_and_the_answer(self):
        self.put("a.txt", b"A" * 2000), self.put("b.txt", b"A" * 2000)
        groups, _ = ft.duplicates(self.work)
        groups[0][1].write_bytes(b"B" * 2000)
        gone, left = ft.bin_copies(groups, os.unlink)
        self.assertEqual((gone, len(left)), ([], 1))
        groups[0][0].unlink()
        self.assertEqual(ft.bin_copies(groups, os.unlink)[0], [])           # the last one is never sent

    def test_two_names_of_one_file_are_no_copy(self):
        p = self.put("a.bin", b"A" * 2000)
        try:
            os.link(p, self.work / "b.bin")
        except OSError:
            self.skipTest("bağ kurulamıyor")
        self.assertEqual(ft.duplicates(self.work)[0], [])

    def names(self):
        return {p.name: p.read_text() for p in self.work.iterdir()}

    def test_numbers_move_up_and_come_back(self):
        from core import undo
        for n in ("Villa 02.jpg", "Villa 03.jpg", "Villa 10.jpg", "not.txt"):
            self.put(n, n)
        before = self.names()
        with patch.object(undo, "_on_audit", lambda: False), patch.object(undo, "_store", lambda: self.tmp / "u"):
            _kit.use("file_tidy", {"action": "rename", "folder": "Villa", "pattern": "Villa {n}", "kind": "resim"})
            self.assertEqual(self.names(), {"Villa 01.jpg": "Villa 02.jpg", "Villa 02.jpg": "Villa 03.jpg", "Villa 03.jpg": "Villa 10.jpg", "not.txt": "not.txt"})
            undo.undo_last()
        self.assertEqual(self.names(), before)

    def test_no_two_files_get_one_name(self):
        for n in ("a.jpg", "b.jpg", "A x.png", "sabit.jpg"):
            self.put(n, n)
        pairs = ft.new_names(self.work, find="a", replace="b")
        ft.rename(pairs)
        self.assertEqual(sorted(self.names().values()), ["A x.png", "a.jpg", "b.jpg", "sabit.jpg"])
        for pattern in ("../kaç {n}", "a/b:{n}", "{n}" + "x" * 500, "%s {0} {n}"):
            for _a, b in ft.new_names(self.work, pattern):
                self.assertEqual(b.parent, self.work)
        for pattern, find in (("", ""), ("CON{ad}", None)):
            if find is not None:
                with self.assertRaises(ft.TidyError):
                    ft.new_names(self.work, pattern, find)

    def test_one_that_will_not_go_keeps_all_as_they_were(self):
        for n in ("1.jpg", "2.jpg", "3.jpg"):
            self.put(n, n)
        before, real, n = self.names(), os.rename, []

        def stuck(a, b):
            n.append(1)
            if len(n) == 3:
                raise PermissionError(13, "açık")
            real(a, b)
        with patch.object(ft.os, "rename", stuck), self.assertRaisesRegex(ft.TidyError, "hiçbirini değiştirmedim"):
            ft.rename(ft.new_names(self.work, "Ev {n}"))
        self.assertEqual(self.names(), before)


if __name__ == "__main__":
    unittest.main()
