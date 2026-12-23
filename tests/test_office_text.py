"""One unseen character in a name or in a PDF's text does not cost the user the whole Word or Excel file."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from openpyxl import load_workbook

from core import doc_compare, expenses, meeting, site_diary, sources, survey, table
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

    def test_everything_else_is_kept(self):
        for v in ("ğüşiöçİı", "a\tb\nc\r", 5, None, ("x", ["y", {"z": 1.5}]), "👩‍👩‍👧"):
            self.assertEqual(printable(v), v)


if __name__ == "__main__":
    unittest.main()
