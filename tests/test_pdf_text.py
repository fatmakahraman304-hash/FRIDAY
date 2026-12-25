"""A PDF is read the way a person reads it; its tables come out as tables, numbers as numbers, and nothing is said to be read that was not."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader

from actions import file_processor as fp
from core import library, pdf_text
from core import pdf_tools as pt
from core.trials._kit import grid, paper

COST = [["Kalem", "Birim", "Miktar", "Tutar"], ["Beton C30", "m³", "42,5", "148.750 TL"], ["Nervürlü demir", "ton", "3,8", "102.600 TL"], ["Tuğla duvar", "m²", "186", "55.800 TL"]]


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def paper(self, *pages, name="a.pdf", extra=None):
        return paper(self.tmp / name, list(pages), extra)


class Words(Base):
    def test_two_columns_are_read_one_after_the_other(self):
        left, right = ["Ön bahçe mesafesi", "beş metreden az", "olamaz kuralı"], ["Yan bahçe için", "bu ölçü üç", "metre olur"]
        text = pdf_text.pages(self.paper([(60, 100 + 14 * n, 11, t) for n, t in enumerate(left)] + [(320, 100 + 14 * n, 11, t) for n, t in enumerate(right)]))[0]
        self.assertEqual(text.split(), " ".join(left + right).split())

    def test_every_reader_of_the_program_gives_the_same_words(self):
        p = self.paper([(60, 100, 11, "Gecikme cezası binde üç")], [(60, 100, 11, "İkinci sayfa")])
        self.assertEqual(fp._pdf_text(p), "Gecikme cezası binde üç\nİkinci sayfa")
        with patch("core.pdf_ocr.read", lambda *_a: {}):
            self.assertEqual([t for _where, t in library.read(p)], ["Gecikme cezası binde üç", "İkinci sayfa"])
        self.assertEqual((pdf_text.count(p), pdf_text.pages(p, 1)), (2, ["Gecikme cezası binde üç"]))

    def test_a_form_is_read_with_what_was_filled_in(self):
        box = "<< /Type /Annot /Subtype /Widget /FT /Tx /T (alan{0}) /V ({1}) /Ff {3} /Rect [{2}] /DA (/F1 10 Tf 0 g) >>"
        tick = "<< /Type /Annot /Subtype /Widget /FT /Btn /T (kutu{0}) /V /{1} /AS /{1} /Rect [{2}] /AP << /N << /Yes << >> /Off << >> >> >> >>"
        note = "<< /Type /Annot /Subtype /Highlight /Contents <{0}> /Rect [56 678 200 694] /QuadPoints [56 694 200 694 56 678 200 678] >>".format("FEFF" + "Bu ölçü yanlış".encode("utf-16-be").hex())
        p = self.paper([(60, 100, 11, "Ada / parsel :"), (60, 120, 11, "Şifre"), (80, 140, 11, "Bodrum var"), (80, 160, 11, "Asansör var")], extra={1: [
            box.format(1, "142 / 7", "150 738 300 752", 0), box.format(2, "gizli", "150 718 300 732", 1 << 13), box.format(3, "", "150 600 300 614", 0),
            tick.format(1, "Yes", "60 698 72 710"), tick.format(2, "Off", "60 678 72 690"), note]})
        text = pdf_text.pages(p)[0]
        self.assertIn("Ada / parsel: 142 / 7", text)
        self.assertIn("[x] Bodrum var", text)
        self.assertNotIn("[x] Asansör", text)
        self.assertNotIn("gizli", text)
        self.assertIn("→ Bu ölçü yanlış", text)

    def test_a_locked_or_broken_file_says_so(self):
        from pypdf import PdfWriter
        w = PdfWriter()
        w.add_blank_page(200, 300)
        w.encrypt("1234")
        w.write(str(self.tmp / "kilitli.pdf"))
        with self.assertRaises(pdf_text.Locked):
            pdf_text.pages(self.tmp / "kilitli.pdf")
        (self.tmp / "bozuk.pdf").write_bytes(b"%PDF-1.4 bozuk")
        for call in (pdf_text.pages, pdf_text.count, pdf_text.tables):
            with self.assertRaises(Exception):
                call(self.tmp / "bozuk.pdf")

    def test_many_readers_at_once(self):
        files = [self.paper([(60, 100, 11, f"dosya {n}")], name=f"{n}.pdf") for n in range(6)]
        got: dict = {}
        threads = [threading.Thread(target=lambda n=n: got.__setitem__(n, [pdf_text.pages(files[n])[0] for _ in range(20)])) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(got, {n: [f"dosya {n}"] * 20 for n in range(6)})


class Tables(Base):
    def test_with_and_without_lines(self):
        for lines in (True, False):
            with self.subTest(lines=lines):
                found, looked = pdf_text.tables(self.paper([(72, 100, 14, "Keşif özeti"), *grid(COST, lines=lines), (72, 400, 11, "Fiyatlara KDV dahil değildir.")]))
                self.assertEqual(([t.rows for t in found], looked), ([COST], 1))

    def test_it_goes_on_over_the_page(self):
        more = [["Kalem", "Birim", "Miktar", "Tutar"], ["Seramik", "m²", "145", "87.000 TL"]]
        p = self.paper([*grid(COST, top=700)], [*grid(more, top=60), (72, 500, 11, "Son")])
        found, _ = pdf_text.tables(p)
        self.assertEqual([(t.page, t.rows) for t in found], [(1, COST + more[1:])])
        self.assertEqual(len(pdf_text.tables(p, joined=False)[0]), 2)

    def test_prose_and_a_title_block_are_no_tables(self):
        prose = [(60, 100 + 14 * n, 11, "Bu paragraf bir tablo değildir ve öyle okunmamalıdır.") for n in range(6)]
        block = grid([["", "", ""], ["", "", ""], ["PROJE", "", ""], ["", "", ""]], top=600, wide=(200, 100, 100))
        self.assertEqual(pdf_text.tables(self.paper(prose + block))[0], [])

    def test_text_and_tables_in_their_order(self):
        parts = pdf_text.with_tables(self.paper([(72, 100, 14, "Keşif özeti"), *grid(COST), (72, 400, 11, "KDV dahil değildir.")], [(72, 100, 11, "İkinci sayfa")]))
        self.assertEqual([p.strip() if isinstance(p, str) else p.rows for p in parts], ["Keşif özeti", COST, "KDV dahil değildir.", "İkinci sayfa"])


class Numbers(unittest.TestCase):
    def one(self, *cells):
        return [v for v, _f in pdf_text.numbers([list(cells)])[0]]

    def test_the_table_tells_how_its_numbers_are_written(self):
        self.assertEqual(self.one("1.250", "42,5"), [1250, 42.5])
        self.assertEqual(self.one("1,250", "3,000,000.25"), [1250, 3000000.25])
        self.assertEqual(self.one("1.250"), ["1.250"])                  # a thousand or one and a quarter: nobody can tell
        self.assertEqual(self.one("12", "3.5"), [12, 3.5])
        self.assertEqual(self.one("(1.250,00)", "-3,5"), [-1250, -3.5])

    def test_what_is_not_a_number_stays(self):
        for text in ("0532 111 22 33", "05321112233", "007", "12.03.2026", "3/4", "C30", "%", "", "1.2.3", "TR12", "=1+1", "12345678901234567890"):
            self.assertEqual(self.one(text, "1,5")[0], text)

    def test_money(self):
        self.assertEqual(pdf_text.numbers([["148.750 TL", "$1,5"]])[0][0], (148750, '#,##0.00" TL"'))


class Files(Base):
    def test_to_excel(self):
        from openpyxl import load_workbook
        p = self.paper([*grid(COST)], [*grid([["Kod", "Ad", "Not"], ["=2+2", "Ali", "85"], ["7", "Ayşe", "90"]], wide=(100, 100, 100)), (72, 600, 11, "Bitti")], name="keşif.pdf")
        said = fp._process_pdf(p, "to_excel", {})
        self.assertIn("2 table(s), 7 rows", said)
        book = load_workbook(self.tmp / "keşif_tablolar.xlsx")
        self.assertEqual([ws.title for ws in book], ["Tablo 1 (s1)", "Tablo 2 (s2)"])
        self.assertEqual([c.value for c in book.worksheets[0][2]], ["Beton C30", "m³", 42.5, 148750])
        self.assertEqual((book.worksheets[1]["A2"].value, book.worksheets[1]["A2"].data_type), ("=2+2", "s"))

    def test_no_table_no_file(self):
        said = fp._process_pdf(self.paper([(60, 100, 11, "Düz yazı")]), "to_excel", {})
        self.assertIn("No table found", said)
        self.assertEqual(list(self.tmp.glob("*.xlsx")), [])

    def test_only_the_first_pages_were_looked_at(self):
        with patch.object(pdf_text, "MOST_TABLE_PAGES", 1):
            said = fp._process_pdf(self.paper([*grid(COST)], [(60, 100, 11, "x")]), "to_excel", {})
        self.assertIn("Yalnız ilk 1 sayfaya bakıldı (2 sayfa var)", said)

    def test_word_keeps_the_table(self):
        from docx import Document
        fp._process_pdf(self.paper([(72, 100, 14, "Keşif özeti"), *grid(COST), (72, 400, 11, "KDV dahil değildir.")]), "to_word", {})
        doc = Document(next(self.tmp.glob("*.docx")))
        self.assertEqual([[c.text for c in r.cells] for r in doc.tables[0].rows], COST)
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("KDV dahil", text)
        self.assertNotIn("Beton C30", text)                             # once, in the table


class Broken(Base):
    def test_a_file_broken_inside_is_mended_or_told_plainly(self):
        p = self.paper([(60, 100, 11, "bir")], [(60, 100, 11, "iki")])
        real, tries = pt._open, []

        def once(path):
            tries.append(getattr(pt._mend, "on", False))
            if len(tries) == 1:
                raise AttributeError("'NullObject' object has no attribute 'get'")
            return real(path)
        with patch.object(pt, "_open", once):
            self.assertEqual(pt.extract(p, "2")[1], 1)
        self.assertEqual(tries, [False, True])

        def never(_path):
            raise AttributeError("'NullObject' object has no attribute 'get'")
        with patch.object(pt, "_open", never), self.assertRaises(pt.PdfError) as told:
            pt.rotate(p, 90)
        self.assertIn("PDF olarak kaydet", str(told.exception))
        self.assertFalse(getattr(pt._mend, "on", False))

    def test_a_plain_answer_is_not_tried_twice(self):
        p, calls = self.paper([(60, 100, 11, "bir")]), []
        real = pt.pages_of
        with patch.object(pt, "pages_of", lambda *a: (calls.append(1), real(*a))[1]), self.assertRaises(pt.PdfError):
            pt.extract(p, "9")
        self.assertEqual(len(calls), 1)

    def test_written_anew(self):
        p = self.paper([(60, 100, 11, "bir")])
        before = p.read_bytes()
        self.assertEqual(PdfReader(pdf_text.anew(p)).pages[0].extract_text().strip(), "bir")
        self.assertEqual(p.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
