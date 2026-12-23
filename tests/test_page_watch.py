"""Watching a page: numbers as they are written here, news told once, noise not told, a dead page told once."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import page_watch as pw


class Watch(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = patch.object(pw, "_path", lambda: Path(d.name) / "liste.json")
        p.start()
        self.addCleanup(p.stop)

    def test_numbers(self):
        for text, want in (("Saat 1.249,90 TL", 1249.9), ("12.500 TL", 12500), ("$19.99", 19.99), ("Model 3 — 2 499,00 ₺", 2499), ("X200 eski 3.500 TL yeni 2.900 TL", 2900), ("₺1.100 X5", 1100), ("yok", None), ("1.5 kg", 1.5)):
            self.assertEqual(pw.number(text), want, text)

    def test_price_only_when_it_crosses_the_limit(self):
        w = {"about": "kahve makinesi", "below": 3000}
        page = "Kahve Makinesi X200\n{} TL\nSepete ekle"
        said = [pw.compare(w, page.format(p)) for p in ("3.500", "3.200", "2.900", "2.850", "3.100", "2.999")]
        self.assertEqual([bool(s) for s in said], [False, False, True, False, False, True])

    def test_a_line_that_goes_away_and_comes_back(self):
        w = {"about": "kayıtlar açık"}
        self.assertEqual(pw.compare(w, "Duyuru: kayıtlar açık"), "")
        self.assertIn("artık sayfada yazmıyor", pw.compare(w, "Duyuru yok şu anda"))
        self.assertEqual(pw.compare(w, "Duyuru yok şu anda"), "")
        self.assertIn("göründü", pw.compare(w, "Kayıtlar yeniden açıktır"))

    def test_an_advert_that_comes_round_is_not_news(self):
        w, a, b = {}, "Ana sayfa haberleri burada\nBüyük indirim reklamı", "Ana sayfa haberleri burada\nTatil fırsatı reklamı"
        said = [pw.compare(w, x) for x in (a, b, a, b, a)]
        self.assertEqual([bool(s) for s in said], [False, True, False, False, False])

    def test_a_dead_page_is_told_once(self):
        with patch("core.tasks.web.fetch_document", return_value={"title": "T", "text": "Uzun bir satır burada", "url": "u"}):
            pw.add("https://example.com/a")
        with patch("core.tasks.web.fetch_document", side_effect=RuntimeError("the site answered 503")):
            told = [len(pw.check(force=True)) for _ in range(pw.FAILS + 3)]
        self.assertEqual(sum(told), 1)
        self.assertEqual(told[pw.FAILS - 1], 1)

    def test_a_clock_set_back_does_not_stop_it(self):
        with patch("core.tasks.web.fetch_document", return_value={"title": "T", "text": "Uzun bir satır burada", "url": "u"}):
            pw.add("https://example.com/a", hours=1)
        at = pw.load()[0]["checked"]
        self.assertFalse(pw.due(at + 100))
        self.assertTrue(pw.due(at + 3700))
        self.assertTrue(pw.due(at - 86400))


if __name__ == "__main__":
    unittest.main()
