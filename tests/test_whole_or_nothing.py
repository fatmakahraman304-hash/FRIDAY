"""A file is replaced whole or not at all: the user's own files, projects, the memory (2026-12-23)."""
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from core import statefile

NO_SPACE = OSError(28, "No space left on device")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()

    def left_over(self):
        return [p.name for p in self.dir.rglob("*.tmp")]


class PutText(Case):
    def test_a_full_disk_leaves_the_old_text(self):
        f = self.dir / "tez.txt"
        f.write_text("aylarca yazılan metin", encoding="utf-8")
        with mock.patch.object(statefile.os, "fsync", side_effect=NO_SPACE), self.assertRaises(OSError):
            statefile.put_text(f, "yeni")
        self.assertEqual(f.read_text(encoding="utf-8"), "aylarca yazılan metin")
        self.assertEqual(self.left_over(), [])

    def test_it_writes_what_it_was_given(self):
        f = self.dir / "a.txt"
        for text in ("", "Şğüıöç\niki\n", "x" * 200_000):
            statefile.put_text(f, text, newline="")
            self.assertEqual(f.read_bytes(), text.encode("utf-8"))
        statefile.put_text(f, "bir\niki")                       # as Path.write_text does on this system
        self.assertEqual(f.read_bytes(), f"bir{os.linesep}iki".encode())

    @unittest.skipIf(os.name == "nt", "izin bitleri")
    def test_permissions_and_links_stay(self):
        real, link = self.dir / "calistir.sh", self.dir / "kisayol.sh"
        real.write_text("eski")
        real.chmod(0o750)
        link.symlink_to(real)
        statefile.put_text(link, "yeni")
        self.assertTrue(link.is_symlink())
        self.assertEqual((real.read_text(), real.stat().st_mode & 0o777), ("yeni", 0o750))
        with mock.patch.object(statefile.os, "access", return_value=False), self.assertRaises(PermissionError):
            statefile.put_text(real, "salt okunur")
        self.assertEqual(real.read_text(), "yeni")
        fresh = self.dir / "yeni.txt"
        statefile.put_text(fresh, "x")
        plain = self.dir / "duz.txt"
        plain.write_text("x")
        self.assertEqual(fresh.stat().st_mode, plain.stat().st_mode)

    def test_a_folder_that_takes_no_new_file(self):
        f = self.dir / "a.txt"
        f.write_text("eski")
        with mock.patch.object(statefile.tempfile, "mkstemp", side_effect=PermissionError(13, "olmaz")):
            statefile.put_text(f, "yeni")
            self.assertEqual(f.read_text(), "yeni")
            with self.assertRaises(PermissionError):
                statefile.put_text(self.dir / "yok.txt", "x")


class TheUsersFile(Case):
    def setUp(self):
        super().setUp()
        from actions import file_controller as fc
        self.fc = fc
        p = mock.patch.object(fc, "_is_safe_path", lambda _p: True)
        p.start()
        self.addCleanup(p.stop)
        self.f = self.dir / "tez.txt"
        self.f.write_text("aylarca yazılan metin", encoding="utf-8")

    def test_a_full_disk_costs_nothing(self):
        for call in (self.fc.create_file, self.fc.write_file):
            with self.subTest(call.__name__), mock.patch.object(statefile.os, "fsync", side_effect=NO_SPACE):
                self.assertIn("Could not", call(str(self.f), "", "yeni"))
                self.assertEqual(self.f.read_text(encoding="utf-8"), "aylarca yazılan metin")

    def test_half_an_addition_is_taken_back(self):
        real = open

        def broken(path, mode="r", *a, **k):
            h = real(path, mode, *a, **k)
            if "a" not in mode:
                return h
            wrap = mock.MagicMock()
            wrap.__enter__.return_value.write.side_effect = lambda t: (h.write(t[:3]), h.close(), (_ for _ in ()).throw(NO_SPACE))
            wrap.__exit__.return_value = False
            return wrap
        with mock.patch.object(self.fc, "open", broken, create=True):
            self.assertIn("Could not", self.fc.write_file(str(self.f), "", " ve son bölüm", append=True))
        self.assertEqual(self.f.read_text(encoding="utf-8"), "aylarca yazılan metin")

    def test_writing_and_adding_still_work(self):
        self.fc.write_file(str(self.f), "", "bir")
        self.fc.write_file(str(self.f), "", " iki", append=True)
        self.assertEqual(self.f.read_text(encoding="utf-8"), "bir iki")


class Topics(Case):
    """Watching a topic shares the memory file with everything FRIDAY knows."""

    def setUp(self):
        super().setUp()
        from memory import continuity, memory_manager as mm
        from actions import background_monitor as bm
        self.mm, self.bm = mm, bm
        for p in (mock.patch.multiple(mm, MEMORY_PATH=self.dir / "long_term.json", BACKUP_PATH=self.dir / "long_term.json.bak",
                                      ARCHIVE_PATH=self.dir / "a.json"),
                  mock.patch.object(continuity, "data_dir", lambda: self.dir), mock.patch.object(mm, "_log", lambda *_a: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_a_fact_saved_at_the_same_moment_is_kept(self):
        real, once = self.mm.load_memory, []

        def slow():
            got = real()
            if not once:                                       # somebody else saves between our reading and our writing
                once.append(1)
                t = threading.Thread(target=lambda: self.mm.remember("kapi_kodu", "4471", "notes"), daemon=True)
                t.start()
                t.join(0.3)
                once.append(t)
            return got
        with mock.patch.object(self.mm, "load_memory", slow):
            self.bm._change(lambda now: now.update(beton={"topic": "beton"}))
        once[1].join(10)
        self.assertIn("kapi_kodu", real()["notes"])
        self.assertIn("beton", real()["monitors"])

    def test_the_news_does_not_undo_what_changed_meanwhile(self):
        self.bm.add_monitor("ahşap cephe")
        self.bm.add_monitor("beton")

        def news(topic, max_results=5):
            if topic == "beton":
                self.bm.remove_monitor("ahşap cephe")
                self.bm.add_monitor("cam")
            return [{"title": f"{topic} haberi"}]
        with mock.patch("actions.web_search._ddg_news", news):
            self.assertEqual(len(self.bm.check_all()), 2)
        self.assertEqual(sorted(self.bm.list_monitors()), ["beton", "cam"])
        self.assertTrue(self.bm._load()["beton"]["last_hash"])

    def test_add_list_remove(self):
        self.mm.remember("city", "Izmir", "identity")
        self.bm.add_monitor("Beton fiyatları")
        self.assertIn("Already", self.bm.add_monitor("beton fiyatları"))
        self.assertIn("Stopped", self.bm.remove_monitor("beton"))
        self.assertEqual(self.bm.list_monitors(), [])
        self.assertEqual(self.mm.load_memory()["identity"]["city"]["value"], "Izmir")

    def test_the_forms_get_the_name_from_where_the_memory_is(self):
        from actions import computer_control as cc
        self.mm.remember("name", "Deniz", "identity")
        self.assertEqual(cc._user_profile().get("name"), "Deniz")


class CutOffLine(Case):
    def test_one_torn_line_costs_only_itself(self):
        from core import habits
        log = self.dir / "h.jsonl"
        log.write_text(json.dumps({"t": 1, "tool": "x", "sig": "x"}) + '\n{"t": 2, "to\n[1]\n' + json.dumps({"t": 3, "tool": "y", "sig": "y"}) + "\n", encoding="utf-8")
        with mock.patch.object(habits, "LOG", log):
            self.assertEqual([r["t"] for r in habits._events(4)], [1, 3])


class OlderSite(Case):
    def test_going_back_keeps_both_when_it_fails(self):
        from core import web_studio as ws
        ws.save_version(self.dir, "bir")
        ws.save_version(self.dir, "iki")
        with mock.patch.object(statefile.os, "fsync", side_effect=NO_SPACE), self.assertRaises(OSError):
            ws.undo(self.dir)
        self.assertEqual((len(ws.versions(self.dir)), (self.dir / "index.html").read_text()), (2, "iki"))
        self.assertTrue(ws.undo(self.dir))
        self.assertEqual((self.dir / "index.html").read_text(), "bir")


if __name__ == "__main__":
    unittest.main()
