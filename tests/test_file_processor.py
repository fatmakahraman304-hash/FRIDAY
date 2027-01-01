"""The user's real files: nothing of theirs is written over, left out without a word, or run unasked."""
import contextlib
import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from actions import dev_agent
from actions import file_processor as fp
from core import audit_mode, outcome


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.asked = Path(tmp.name), []
        model = SimpleNamespace(generate_content=lambda c: self.asked.append(c) or SimpleNamespace(text="cevap"))
        patch = mock.patch.object(fp, "_gemini_client", lambda *a, **k: model)
        patch.start()
        self.addCleanup(patch.stop)

    def do(self, path, action="", **more):
        with contextlib.redirect_stdout(io.StringIO()):
            return outcome.unwrap(fp.file_processor({"file_path": str(path), "action": action, **more}))

    def test_a_text_for_a_path_and_a_path_in_quotes(self):
        note = self.dir / "not.txt"
        note.write_text("merhaba", encoding="utf-8")
        self.assertNotIn("not found", fp.file_processor({"file_path": f'"{note}"', "action": "info"}).lower())
        for said in ("9" * 300, "x" * 5000, "ilk satır\nikinci satır"):
            with self.subTest(said[:12]):
                self.assertRegex(fp.file_processor({"file_path": said}), "not found|holds a text")

    def test_an_older_turkish_text_keeps_its_letters(self):
        p = self.dir / "eski.txt"
        for enc in ("cp1254", "utf-8", "utf-8-sig", "utf-16"):
            p.write_bytes("Şantiye ığdır çığlığı".encode(enc))
            self.do(p, "summarize")
            self.assertTrue(self.asked[-1].endswith("Şantiye ığdır çığlığı"), enc)

    def test_tables_and_groups_are_part_of_a_document(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph("önce")
        doc.add_table(1, 2).rows[0].cells[1].text = "C35"
        doc.add_paragraph("sonra")
        doc.save(self.dir / "s.docx")
        self.do(self.dir / "s.docx", "summarize")
        self.assertRegex(self.asked[-1], r"(?s)önce.*C35.*sonra")
        from pptx import Presentation
        from pptx.util import Inches
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_table(1, 1, 0, 0, Inches(2), Inches(1)).table.cell(0, 0).text = "tabloda"
        slide.shapes.add_group_shape().shapes.add_textbox(0, 0, Inches(1), Inches(1)).text_frame.text = "grupta"
        slide.notes_slide.notes_text_frame.text = "notta"
        deck.save(self.dir / "s.pptx")
        self.do(self.dir / "s.pptx", "summarize")
        for word in ("tabloda", "grupta", "notta"):
            self.assertIn(word, self.asked[-1])

    def test_what_cannot_be_read_is_not_summarised(self):
        for name, data in (("a.doc", b"\xd0\xcf\x11\xe0"), ("a.docx", b"bozuk"), ("a.pptx", b"bozuk"), ("a.pdf", b"bozuk"), ("a.ppt", b"x")):
            (self.dir / name).write_bytes(data)
            self.assertIn("failed:", self.do(self.dir / name, "summarize"), name)
        from pypdf import PdfWriter
        book = PdfWriter()
        book.add_blank_page(100, 100)
        book.encrypt("sır")
        book.write(self.dir / "p.pdf")
        self.assertIn("parolalı", self.do(self.dir / "p.pdf", "summarize"))
        (self.dir / "a.ods").write_bytes(b"PK\x03\x04xx")
        self.assertIn("bozuk", self.do(self.dir / "a.ods", "analyze"))
        self.assertEqual(self.asked, [])

    def test_a_long_document_is_kept_whole_and_a_part_is_called_a_part(self):
        p = self.dir / "uzun.pdf"
        p.write_bytes(b"%PDF-1.4\n%%EOF")
        text = "satır\n" * 60_000 + "SON"
        with mock.patch.object(fp, "_pdf_text", return_value=text):
            self.do(p, "extract_text")
            self.assertTrue((self.dir / "uzun_text.txt").read_text("utf-8").endswith("SON"))
            self.assertRegex(self.do(p, "summarize"), r"Only the first \d\d% of this long document was read")
        (self.dir / "k.txt").write_text("kısa", "utf-8")
        self.assertEqual(self.do(self.dir / "k.txt", "summarize").strip(), "cevap")

    def test_the_users_wish_reaches_the_model(self):
        (self.dir / "a.txt").write_text("metin", "utf-8")
        for action in ("", "custom", "translate", "summarize"):
            self.do(self.dir / "a.txt", action, instruction="İngilizceye çevir")
            self.assertIn("İngilizceye çevir", self.asked[-1], action)
        with mock.patch.object(fp, "_pdf_text", return_value="metin"):
            (self.dir / "a.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
            self.assertEqual(self.do(self.dir / "a.pdf", "translate", instruction="çevir").strip(), "cevap")

    def test_an_earlier_result_is_never_written_over(self):
        from PIL import Image
        p = self.dir / "cephe.png"
        Image.effect_noise((200, 100), 80).convert("RGB").save(p)       # large enough that a JPEG of it is smaller
        (self.dir / "v.json").write_text("{}")
        for path, action, more in ((p, "resize", {"width": 20}), (p, "convert", {"format": "jpg"}), (p, "compress", {}),
                                   (self.dir / "v.json", "format", {})):
            before = set(self.dir.iterdir())
            self.do(path, action, **more)
            made = (set(self.dir.iterdir()) - before).pop()
            made.write_bytes(b"BENIM")
            self.do(path, action, **more)
            self.assertEqual(made.read_bytes(), b"BENIM", action)

    def test_pictures_come_out_as_they_are_seen(self):
        from PIL import Image
        Image.new("RGBA", (10, 10), (255, 0, 0, 0)).save(self.dir / "logo.png")
        for fmt in ("jpg", "jpeg", "bmp", "pdf", "webp"):
            self.assertIn("Saved", self.do(self.dir / "logo.png", "convert", format=fmt), fmt)
        self.assertEqual(Image.open(self.dir / "logo_converted.jpg").getpixel((5, 5)), (255, 255, 255))
        photo = Image.new("RGB", (400, 200))
        turned = photo.getexif()
        turned[274] = 6                                        # a phone held upright
        photo.save(self.dir / "tel.jpg", exif=turned)
        self.do(self.dir / "tel.jpg", "resize", scale=0.5)
        self.assertEqual(Image.open(self.dir / "tel_resized_100x200.jpg").size, (100, 200))

    def test_xml_and_a_json_with_a_mark_in_front(self):
        (self.dir / "a.json").write_bytes(b'\xef\xbb\xbf{"a": 1}')
        self.assertIn("Valid JSON", self.do(self.dir / "a.json", "validate"))
        (self.dir / "a.xml").write_text("<a><b>ş</b></a>", "utf-8")
        self.assertIn("Valid XML", self.do(self.dir / "a.xml", "validate"))
        self.do(self.dir / "a.xml", "format")
        self.assertIn("  <b>ş</b>", (self.dir / "a_formatted.xml").read_text("utf-8"))
        (self.dir / "b.xml").write_text("<a>")
        self.assertIn("Invalid XML", self.do(self.dir / "b.xml", "validate"))

    def test_an_archive_stays_in_a_folder_of_its_own(self):
        with zipfile.ZipFile(self.dir / "plan v1.2.zip", "w") as z:
            z.writestr("plan.txt", "yeni")
        mine = self.dir / "plan v1.2"
        mine.mkdir()
        (mine / "plan.txt").write_text("benim")
        self.do(self.dir / "plan v1.2.zip", "extract")
        self.assertEqual((mine / "plan.txt").read_text(), "benim")
        self.assertEqual(sorted(p.read_text() for p in self.dir.glob("plan*/plan.txt")), ["benim", "yeni"])
        inner = self.dir / "in"
        inner.mkdir()
        with tarfile.open(inner / "a.tar.gz", "w:gz") as t:
            info = tarfile.TarInfo("../kacti.txt")
            info.size = 1
            t.addfile(info, io.BytesIO(b"x"))
        self.assertIn("failed", self.do(inner / "a.tar.gz", "extract"))
        self.assertEqual([p.name for p in inner.iterdir()], ["a.tar.gz"])
        with mock.patch.object(fp.shutil, "disk_usage", return_value=SimpleNamespace(free=2)):
            self.assertIn("not enough room", self.do(self.dir / "plan v1.2.zip", "extract"))

    def test_a_program_runs_only_after_a_yes_for_these_very_bytes(self):
        p, asked = self.dir / "a.py", []
        p.write_text("print(6 * 7)")
        with mock.patch("core.confirm.request", lambda key, title, detail, run, risk=None: asked.append((key, detail, run)) or "[CONFIRMATION_PENDING] x"):
            self.assertEqual(self.do(p, "run"), "[CONFIRMATION_PENDING] x")
            self.assertIn("PENDING", dev_agent.dev_agent({"mode": "run", "file": str(p)}))
        self.assertEqual([k for k, _d, _r in asked], ["code-run"] * 2)
        self.assertIn("print(6 * 7)", asked[0][1])
        self.assertIn("42", asked[0][2]())
        p.write_text("print('başka')", "utf-8")
        self.assertIn("NOT EXECUTED", asked[1][2]())

    def test_the_audit_runs_only_its_own_program(self):
        own, others = tempfile.gettempdir() + "/friday-x/deneme.py", "C:/Users/ben/iş.py"
        self.assertTrue(audit_mode.decide("code-run", "çalışsın mı?", f"Dosya: {own}\n1 satır")[0])
        self.assertFalse(audit_mode.decide("code-run", "çalışsın mı?", f"Dosya: {others}\n1 satır. Başı:\n# denetim friday-")[0])


if __name__ == "__main__":
    unittest.main()
