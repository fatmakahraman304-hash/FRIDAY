"""What the wider audit turned up on 24.12.2026, kept from coming back."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from core import outcome


class HumanReasons(unittest.TestCase):
    def test_a_failure_is_said_with_a_cause_a_person_can_act_on(self):
        for raw, want in (
            ("Kur alınamadı: <urlopen error [Errno -2] Name or service not known>", "internete ulaşılamadı"),
            ("Kur alınamadı: <urlopen error [Errno 11001] getaddrinfo failed>", "internete ulaşılamadı"),
            ("Could not move: [WinError 32] İşlem dosyaya erişemiyor: 'C:\\\\Users\\\\a\\\\plan.dwg'", "plan.dwg başka bir programda açık"),
            ("Could not write file: [Errno 13] Permission denied: 'C:\\\\x\\\\plan.dwg'", "plan.dwg için izin yok"),
            ("Could not write file: [Errno 28] No space left on device", "disk dolu"),
            ("Resize failed: [Errno 2] No such file or directory: '/home/a/resim.png'", "resim.png bulunamadı"),
            ('status=failed action=x reason="<urlopen error timed out>" -- This did NOT happen.', "zamanında cevap gelmedi"),
            (outcome.crashed("x", OSError("[WinError 10061] No connection could be made")), "bağlantıyı kabul etmedi"),
            ("Tool 'x' failed: [WinError 10061] No connection could be made", "bağlantıyı kabul etmedi"),
        ):
            said = outcome.result_text("x", raw)
            self.assertIn(want, said, raw)
            self.assertNotIn("Err", said)
        self.assertIn("This did NOT happen", outcome.plain_reason('status=failed action=x reason="<urlopen error timed out>" -- This did NOT happen.'))

    def test_what_was_read_out_keeps_every_character(self):
        for text in ("Günlük: 12:00 [Errno 2] No such file or directory: 'a'", "status=done action=read", "status=failed action=x reason=\"no such person\"", "x" * 5000):
            self.assertEqual(outcome.result_text("x", text), text)


class FindingFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        from actions import file_controller as fc
        self.fc = fc
        for name, value in (("_resolve_path", lambda p: self.root), ("_is_safe_path", lambda p: True)):
            p = mock.patch.object(fc, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_found_behind_more_than_500_folders_and_by_the_turkish_name(self):
        for i in range(620):
            (self.root / f"a{i:03}").mkdir()
        last = self.root / "z"
        last.mkdir()
        (last / "İÇ MEKÂN Işık.pdf").write_text("x")
        for said in ("iç mekan", "ic mekan ısık", "IŞIK"):
            self.assertIn("İÇ MEKÂN", self.fc.find_files(said, "pdf"), said)
        self.assertIn("No başka found", self.fc.find_files("başka"))

    def test_a_search_cut_short_says_so(self):
        (self.root / "a").mkdir()
        with mock.patch.object(self.fc, "SEARCH_S", -1.0):
            said = self.fc.find_files("plan")
        self.assertIn("not everything was looked at", said)

    def test_no_name_is_asked_for(self):
        for said in (self.fc.create_file("desktop"), self.fc.write_file("desktop", content="x")):
            self.assertIn("status=failed", said)
            self.assertIn("ask", said)


class Topics(unittest.TestCase):
    def test_turkish_and_foreign_topics_do_not_share_a_key(self):
        from actions import background_monitor as bm
        keys = [bm._slug(t) for t in ("ışık", "Αθήνα", "Москва", "ofis")]
        self.assertEqual(len(set(keys)), 4)
        self.assertNotIn("", keys)
        self.assertEqual(bm._find({"eski": {"topic": "Işık Tasarımı"}}, "ışık tasarımı"), "eski")


class Trending(unittest.TestCase):
    def test_the_front_page_is_not_a_trending_list(self):
        from actions import youtube_video as yt
        page = types.SimpleNamespace(url="https://www.youtube.com/", status_code=200, text='"title":{"runs":[{"text":"Rastgele video"}]')
        with mock.patch.object(yt, "_REQUESTS_OK", True), mock.patch.object(yt.requests, "get", return_value=page):
            said = yt._handle_trending({"region": "TR"}, None, None)
        self.assertNotIn("Rastgele", said)
        self.assertIn("status=failed", said)


class Tour(unittest.TestCase):
    def test_the_tour_keeps_looking_for_a_slow_window(self):
        src = (Path(__file__).resolve().parent.parent / "gui" / "ui_tour.py").read_text(encoding="utf-8")
        self.assertIn("timer.timeout.connect(watch)", src)
        self.assertNotIn("singleShot(700, watch)", src)


if __name__ == "__main__":
    unittest.main()
