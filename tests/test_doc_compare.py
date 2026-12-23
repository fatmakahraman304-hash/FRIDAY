"""Two versions of a text: figures, moved sentences, a PDF that only flows differently, and what cannot be compared."""
import tempfile
import unittest
from pathlib import Path

from core import doc_compare as dc

TEXT = ("Madde 1. Yapı yaklaşma sınırı yoldan en az 5 metredir. Komşu parselden 3 metre çekilir. Madde 2. Bina yüksekliği 9,50 metreyi geçemez. "
        "Çatı eğimi yüzde 33 olur. Madde 3. Otopark her daire için bir araçtır. Ağaçlar korunur ve kesilen her ağaç için iki yeni ağaç dikilir. "
        "Bahçe duvarı yüksekliği 1,50 metreyi aşamaz. İskân başvurusu yapı bitince yapılır.")


class Compare(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def txt(self, name, text):
        p = self.tmp / name
        p.write_text(text, encoding="utf-8")
        return p

    def pdf(self, name, text, width):
        """Pages with a running header and a page number, the text cut at `width` letters."""
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfgen import canvas
        except ImportError:
            self.skipTest("reportlab yok")
        import textwrap
        del pdfmetrics
        lines, p = textwrap.wrap(text, width), self.tmp / name
        c = canvas.Canvas(str(p))
        for n in range(0, len(lines), 3):
            c.drawString(50, 800, "BELEDIYE IMAR NOTLARI")
            for k, ln in enumerate(lines[n:n + 3]):
                c.drawString(50, 760 - 20 * k, ln)
            c.drawString(300, 30, f"Sayfa {n // 3 + 1}")
            c.showPage()
        c.save()
        return p

    def test_figures_come_first_and_are_paired(self):
        new = TEXT.replace("9,50", "12,50").replace("yüzde 33", "yüzde 45").replace("bir araçtır", "iki araçtır")
        d = dc.compare(self.txt("a.txt", TEXT), self.txt("b.txt", new))
        self.assertEqual([c["figures"] for c in d["changed"]], [(["9,50 metre"], ["12,50 metre"]), (["yüzde 33"], ["yüzde 45"]), ([], [])])
        self.assertEqual(dc.figures("Süre 120 gündür, bedel 1.250.000 TL, %3 ceza, 2026/14 sayılı", "Süre 90 gündür, bedel 1.350.000 TL, %3 ceza, 2026/15 sayılı"),
                         (["120 gün", "1.250.000 TL", "2026/14"], ["90 gün", "1.350.000 TL", "2026/15"]))
        self.assertEqual((d["added"], d["removed"], d["moved"]), ([], [], []))
        self.assertLess(dc.report(d).index("Rakam"), dc.report(d).index("Sözü"))

    def test_a_sentence_that_only_moved(self):
        s = "Ağaçlar korunur ve kesilen her ağaç için iki yeni ağaç dikilir. "
        d = dc.compare(self.txt("a.txt", TEXT), self.txt("b.txt", s + TEXT.replace(s, "")))
        self.assertEqual((len(d["moved"]), d["added"], d["removed"], d["changed"]), (1, [], [], []))

    def test_quotes_case_and_spaces_are_no_change(self):
        d = dc.compare(self.txt("a.txt", "Buna “ek proje” denir.  Ali'nin payı yarımdır."), self.txt("b.txt", "Buna \"ek proje\" denir.\n\nAli’nin   payı yarımdır."))
        self.assertEqual(dc.total(d), 0)
        self.assertIn("yazı farkı yok", dc.report(d))

    def test_pdf_header_page_number_and_line_ends_are_not_text(self):
        plain = TEXT.translate(str.maketrans("ıİşŞğĞçÇöÖüÜâ", "iIsSgGcCoOuUa"))
        self.assertEqual(dc.total(dc.compare(self.pdf("a.pdf", plain, 60), self.pdf("b.pdf", plain, 43))), 0)
        d = dc.compare(self.pdf("a.pdf", plain, 60), self.pdf("c.pdf", plain.replace("5 metredir", "10 metredir"), 43))
        self.assertEqual([(c["place"], c["figures"]) for c in d["changed"]], [("sayfa 1", (["5 metre"], ["10 metre"]))])

    def test_what_cannot_be_compared_says_why(self):
        a = self.txt("a.txt", TEXT)
        for bad, why in ((self.txt("bos.txt", " \n "), "yazı yok"), (self.txt("x.dwg", "x"), "okuyamıyorum")):
            with self.assertRaisesRegex(dc.CompareError, why):
                dc.compare(a, bad)

    def test_words(self):
        self.assertEqual(dc.words("Süre 120 gündür.", "Süre 90 gündür."), [("=", "Süre"), ("-", "120"), ("+", "90"), ("=", "gündür.")])

    def test_a_long_document_is_done_in_seconds(self):
        import time
        many = " ".join(f"Madde {n}. Bu {n} numaralı hüküm {n * 7 % 97} gün içinde uygulanır ve {n * 3 % 11} kişiye bildirilir." for n in range(2500))
        t = time.monotonic()
        d = dc.compare(self.txt("a.txt", many), self.txt("b.txt", many.replace("uygulanır", "yürütülür", 40)))
        self.assertEqual(len(d["changed"]), 40)
        self.assertLess(time.monotonic() - t, 20)


if __name__ == "__main__":
    unittest.main()
