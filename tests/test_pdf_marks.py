"""core/pdf_marks.py: what is put on a page is read back from the page as the eye sees it, on turned and shifted pages too."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image
from pypdf import PdfReader, PdfWriter

from core import pdf_marks as pm
from core.pdf_tools import PdfError
from plugins import pdf_tools


def text(path, i=0):
    import pypdfium2
    book = pypdfium2.PdfDocument(str(path))
    try:
        return book[i].get_textpage().get_text_range()
    finally:
        book.close()


def seen(path, i=0):
    import pypdfium2
    book = pypdfium2.PdfDocument(str(path))
    try:
        return np.asarray(book[i].render(scale=1).to_pil().convert("RGB")).astype(int)
    finally:
        book.close()


class Marks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.box = Path(tmp.name)
        w = PdfWriter()
        for size in ((595, 842), (842, 595), (595, 842)):
            w.add_blank_page(*size)
        w.pages[2].rotate(90)
        self.src = self.box / "ödev.pdf"
        w.write(str(self.src))
        self.before = self.src.read_bytes()

    def tearDown(self):
        self.assertEqual(self.src.read_bytes(), self.before)
        self.assertEqual(list(self.box.rglob("*.part")), [])

    def test_numbers_skip_the_cover_and_stand_at_the_foot_of_a_turned_page(self):
        out, n = pm.number(self.src, skip=1)
        self.assertEqual((n, text(out, 0).strip(), text(out, 1).strip(), text(out, 2).strip()), (2, "", "1 / 2", "2 / 2"))
        page = seen(out, 2)
        self.assertEqual(page.shape[:2], (595, 842))                       # lying, as it was seen before
        rows, cols = np.where(page.min(axis=2) < 150)
        self.assertGreater(rows.min(), 540)
        self.assertLess(abs(cols.mean() - 421), 12)

    def test_turkish_letters_across_the_page(self):
        out, n = pm.watermark(self.src, "ÖĞRENCİ ÇALIŞMASI ığşİ", "1")
        self.assertEqual((n, " ".join(text(out, 0).split())), (1, "ÖĞRENCİ ÇALIŞMASI ığşİ"))
        page = seen(out, 0)
        ink = np.where(page.min(axis=2) < 250)
        self.assertGreater(ink[0].max() - ink[0].min(), 350)
        self.assertGreater(page.min(), 120)                                # light: what is under it stays readable
        self.assertEqual(text(out, 1).strip(), "")

    def test_a_stamp_photographed_on_paper_leaves_its_paper_behind(self):
        im = Image.new("RGB", (400, 200), (236, 234, 228))
        im.paste((20, 40, 160), (100, 60, 300, 140))
        im.save(self.box / "kaşe.jpg", quality=95)
        with mock.patch("plugins.file_to_device.roots", lambda: [self.box]):
            said = pdf_tools.run({"action": "stamp", "file": "ödev.pdf", "picture": "kaşe.jpg", "place": "alt sağ", "pages": "1", "width_cm": 5})
        self.assertIn("elektronik imza değildir", said)
        page = seen(self.box / "ödev imzalı.pdf", 0)
        blue = np.where((page[..., 2] > 120) & (page[..., 0] < 80))
        self.assertAlmostEqual(blue[1].max() - blue[1].min(), 142, delta=4)
        self.assertLess(abs(blue[1].max() - 559), 4)
        self.assertGreater(blue[0].min(), 700)
        self.assertTrue((page[~((page[..., 2] - page[..., 0]) > 20)] > 240).all())            # no grey box around it

    def test_password_on_and_off(self):
        out = pm.lock(self.src, "çınar42")
        self.assertTrue(PdfReader(str(out)).is_encrypted)
        with self.assertRaises(PdfError):
            pm.unlock(out, "yanlış")
        self.assertEqual(len(PdfReader(str(pm.unlock(out, "çınar42"))).pages), 3)
        with self.assertRaises(PdfError):
            pm.lock(self.src, "12")
        self.assertIn("parolalı değil", self.fails(pm.unlock, self.src, "x"))

    def fails(self, f, *a):
        with self.assertRaises(PdfError) as e:
            f(*a)
        return str(e.exception)

    def test_apart(self):
        folder, n = pm.split(self.src, 2)
        self.assertEqual((n, [p.name for p in sorted(folder.iterdir())]), (2, ["ödev 001-002.pdf", "ödev 003-003.pdf"]))
        folder, n = pm.to_pictures(self.src, "3", dpi=72)
        self.assertEqual((n, Image.open(next(folder.iterdir())).size), (1, (842, 595)))
        self.assertIn("bölünmez", self.fails(pm.split, self.src, 3))

    def test_what_was_on_the_page_stays_and_pages_that_share_do_not_get_each_others_marks(self):
        one, _ = pm.number(self.src)
        two, _ = pm.watermark(one, "TASLAK", "2")
        self.assertIn("1 / 3", text(two, 0))
        self.assertNotIn("TASLAK", text(two, 0))
        self.assertIn("TASLAK", text(two, 1))
        self.assertIn("2 / 3", text(two, 1))


class Recent(unittest.TestCase):
    def test_by_day_kind_and_newest_first(self):
        from actions import file_controller as fc
        with tempfile.TemporaryDirectory() as t:
            now = time.time()
            for name, age in (("yeni.pdf", 60), ("eski.pdf", 5 * 86400), ("çizim.dwg", 30), ("yarım.crdownload", 5), ("~$x.docx", 5)):
                p = Path(t) / name
                p.write_bytes(b"x")
                os.utime(p, (now - age,) * 2)
            with mock.patch.object(fc, "_resolve_path", lambda _p: Path(t)), mock.patch.object(fc, "_is_safe_path", lambda _p: True), mock.patch.object(fc.os, "name", "posix"):
                every = fc.recent_files()
                self.assertLess(every.index("çizim.dwg"), every.index("yeni.pdf"))
                self.assertIn("3 file(s)", every)
                self.assertIn("2 file(s)", fc.recent_files("bu hafta", extension=".pdf"))
                self.assertIn("eski.pdf", fc.recent_files("5 gün önce"))
                self.assertNotIn("yeni.pdf", fc.recent_files("5 gün önce"))
                self.assertIn("which day", fc.recent_files("zurnanın günü"))


if __name__ == "__main__":
    unittest.main()
