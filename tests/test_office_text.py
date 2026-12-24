"""One unseen character in a name or in a PDF's text does not cost the user the whole Word or Excel file."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from openpyxl import load_workbook

from core import doc_compare, expenses, meeting, office_text, site_diary, sources, survey, table
from core.office_text import printable

BAD = "Zemin\x0c etüdü\x00\x07 \ud83d🏠"
GOOD = "Zemin etüdü 🏠"


class Unseen(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def word(self, path):
        doc = Document(str(path))
        return "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])

    def test_word_files(self):
        diff = {"changed": [{"place": BAD, "old": BAD + " 1", "new": BAD + " 2", "figures": ([], [])}], "added": [(BAD, BAD)], "removed": [], "moved": [], "same": 1, "old": Path("a.docx"), "new": Path("b.docx")}
        talk = {"start": time.time(), "name": BAD, "lines": [["10:00", BAD]], "result": {"title": BAD, "summary": BAD, "decisions": [{"text": BAD, "quote": BAD}], "tasks": [], "questions": [BAD], "open": [BAD]}}
        rows = [{"when": "2026-12-23T10:00", "kind": "sorun", "project": BAD, "text": BAD}]
        with patch.object(doc_compare, "report", lambda *_a, **_k: BAD):
            self.assertIn(GOOD, self.word(doc_compare.write_docx(diff, self.tmp)))
        self.assertIn(GOOD, self.word(meeting.write_docx(talk, self.tmp)))
        self.assertIn(GOOD, self.word(site_diary.write_report(rows, self.tmp, "x")))
        self.assertIn(GOOD, self.word(sources.write_docx("x", [{"kind": "book", "title": BAD, "authors": [], "year": 2020}], self.tmp)))

    def test_excel_files(self):
        item = {"day": "2026-12-23", "what": BAD, "category": BAD, "project": BAD, "kurus": 100, "currency": "TRY", "id": "1"}
        self.assertEqual(load_workbook(expenses.write_xlsx([item], self.tmp, "x"))["Giderler"]["B2"].value, GOOD)
        room = {"room": BAD, "project": "p", "width": 1, "length": 1, "height": 1, "openings": 0, "note": BAD, "area": 1, "walls": 1, "around": 1}
        self.assertEqual(load_workbook(survey.write_xlsx([room], self.tmp))["Metraj"]["A2"].value, GOOD)
        self.assertEqual(load_workbook(table.write(self.tmp / "t.xlsx", ["a"], [[BAD]])).active["A2"].value, GOOD)

    def test_a_pdf_with_a_page_break_becomes_a_word_file(self):
        from actions import file_processor
        pdf = self.tmp / "rapor.pdf"
        from pypdf import PdfWriter
        w = PdfWriter()
        w.add_blank_page(100, 100)
        w.write(str(pdf))

        class Page:
            def extract_text(self, *_a, **_k):
                return BAD

        class Doc:
            pages = [Page()]

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                pass
        import pdfplumber
        with patch.object(pdfplumber, "open", lambda *_a, **_k: Doc()):
            said = file_processor._process_pdf(pdf, "to_word", {}, lambda *_a: None) if hasattr(file_processor, "_process_pdf") else None
        self.assertIsNotNone(said)
        self.assertIn(GOOD, self.word(next(self.tmp.glob("*.docx"))))

    def test_a_word_page_is_a4_and_its_words_are_turkish(self):
        from docx import Document
        from docx.oxml.ns import qn
        from docx.shared import Cm
        for english, want in ((False, "tr-TR"), (True, "en-US")):
            doc = office_text.word(english)
            table = doc.add_table(rows=2, cols=2)
            office_text.columns(table, (2, 14))
            doc.save(str(self.tmp / "a.docx"))
            back = Document(str(self.tmp / "a.docx"))
            page = back.sections[0]
            self.assertAlmostEqual(page.page_width, Cm(21), delta=2000)
            self.assertAlmostEqual(page.page_height, Cm(29.7), delta=2000)
            self.assertEqual(back.styles.element.find(f".//{qn('w:rPrDefault')}//{qn('w:lang')}").get(qn("w:val")), want)
            self.assertGreater(back.tables[0].rows[1].cells[1].width, 5 * back.tables[0].rows[1].cells[0].width)
            self.assertIsNotNone(back.tables[0].rows[0]._tr.find(f".//{qn('w:tblHeader')}"))

    def test_a_list_prints_whole_and_words_never_become_formulas(self):
        path = table.write(self.tmp / "t.xlsx", ["Ad", "Not", "Tutar"], [["=HYPERLINK(\"http://x\",\"tıkla\")", "uzun " * 30, 12.5], ["+90 555", "-", 3]])
        sheet = load_workbook(path).active
        self.assertEqual([sheet["A2"].data_type, sheet["A3"].data_type, sheet["C2"].value], ["s", "s", 12.5])
        self.assertTrue(sheet["A1"].font.bold and sheet.freeze_panes == "A2" and sheet.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual((sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight, str(sheet.page_setup.paperSize), sheet.print_title_rows), (1, 0, "9", "$1:$1"))
        self.assertGreater(sheet.column_dimensions["B"].width, 40)

    def test_lines_that_go_on_are_one_paragraph_again(self):
        text = ("Mimari Rapor\n1. Giriş\nBu yapı, deniz kenarında yer alan iki katlı bir konuttur ve bütün odaları birbirine bağ-\nlayan geniş bir hol çevresinde kurulmuştur. Güney cephesi denize bakar; yaşama mekânları bu\n"
                "yöne açılır.\nİkinci paragraf kısa.\n2. Ölçüler\n\uf0b7 Salon 30 m²\n\uf0b7 Mutfak 28 m²\n\nSon söz.")
        self.assertEqual(office_text.paragraphs(text), [
            "Mimari Rapor", "1. Giriş", "Bu yapı, deniz kenarında yer alan iki katlı bir konuttur ve bütün odaları birbirine bağlayan geniş bir hol çevresinde kurulmuştur. "
            "Güney cephesi denize bakar; yaşama mekânları bu yöne açılır.", "İkinci paragraf kısa.", "2. Ölçüler", "• Salon 30 m²", "• Mutfak 28 m²", "Son söz."])
        self.assertEqual(office_text.paragraphs(""), [])
        self.assertEqual("".join(office_text.paragraphs(text)).replace(" ", "").count("Salon"), 1)

    def test_everything_else_is_kept(self):
        for v in ("ğüşiöçİı", "a\tb\nc\r", 5, None, ("x", ["y", {"z": 1.5}]), "👩‍👩‍👧"):
            self.assertEqual(printable(v), v)


if __name__ == "__main__":
    unittest.main()
