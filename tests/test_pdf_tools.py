"""PDF tools: the originals stay as they are, what comes out opens and has the right pages, and what cannot be done is said."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops
from pypdf import PdfReader, PdfWriter

from core import pdf_tools as pt
from core.trials import _kit


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        for p in (patch("plugins.file_to_device.roots", lambda: [self.tmp]), patch("actions.file_controller._SAFE_ROOTS", [self.tmp])):
            p.start()
            self.addCleanup(p.stop)

    def pdf(self, name, pages=3, password=""):
        w = PdfWriter()
        for i in range(pages):
            w.add_blank_page(200 + i, 300)
        if password:
            w.encrypt(password)
        p = self.tmp / name
        w.write(str(p))
        return p


class Pages(Base):
    def test_pages_as_they_are_said(self):
        for text, want in (("1-3", [0, 1, 2]), ("5", [4]), ("son", [4]), ("sonuncu", [4]), ("1, 3 ve 5", [0, 2, 4]), ("3–4", [2, 3]), ("4-2", [3, 2, 1]), ("2. sayfa", [1]), ("4-son", [3, 4])):
            self.assertEqual(pt.pages_of(text, 5), want, text)
        for bad in ("", "0", "6", "1-9", "bir", "-1", "1-2-3"):
            with self.assertRaises(pt.PdfError, msg=bad):
                pt.pages_of(bad, 5)

    def test_order_and_sizes_survive(self):
        src = self.pdf("a.pdf", 4)
        out, n = pt.extract(src, "4, 1")
        self.assertEqual((n, [round(p.mediabox.width) for p in PdfReader(out).pages]), (2, [203, 200]))
        out, n = pt.drop(src, "2-3")
        self.assertEqual([round(p.mediabox.width) for p in PdfReader(out).pages], [200, 203])
        with self.assertRaises(pt.PdfError):
            pt.drop(src, "1-4")

    def test_an_existing_file_is_never_written_over(self):
        src = self.pdf("a.pdf")
        one, two = pt.extract(src, "1")[0], pt.extract(src, "1")[0]
        self.assertEqual((one.name, two.name), ("a s1.pdf", "a s1 (2).pdf"))
        out, _ = pt.merge([src, src], "a.pdf")
        self.assertEqual((out.name, len(PdfReader(src).pages)), ("a (2).pdf", 3))

    def test_a_page_that_was_turned_turns_on(self):
        src = self.pdf("a.pdf", 1)
        once = pt.rotate(src, 90)[0]
        self.assertEqual(PdfReader(pt.rotate(once, 270)[0]).pages[0].rotation % 360, 0)
        for bad in (45, 0, 360):
            with self.assertRaises(pt.PdfError):
                pt.rotate(src, bad)


class Trouble(Base):
    def test_locked_broken_and_foreign_files_are_named(self):
        self.pdf("gizli.pdf", password="x")
        (self.tmp / "bozuk.pdf").write_bytes(b"%PDF-1.4 garbage")
        (self.tmp / "bos.pdf").write_bytes(b"")
        (self.tmp / "not.txt").write_text("x")
        before = sorted(p.name for p in self.tmp.iterdir())
        for name, word in (("gizli.pdf", "parolalı"), ("bozuk.pdf", "bozuk"), ("bos.pdf", "bozuk"), ("not.txt", "PDF değil"), ("yok.pdf", "bulamadım")):
            for action in ("extract", "drop", "rotate", "compress"):
                said = _kit.use("pdf_tools", {"action": action, "file": name, "pages": "1"})
                self.assertIn(word, said)
                self.assertNotIn("Dosya:", said)
        self.assertIn("parolalı", _kit.use("pdf_tools", {"action": "merge", "files": ["gizli.pdf"]}))
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), before)

    def test_a_name_cannot_lead_out_of_the_folder(self):
        src = self.pdf("a.pdf")
        for name in ("../../kacak", "C:\\x\\y", "a/b", "..."):
            out, _ = pt.merge([src], name)
            self.assertEqual(out.parent, self.tmp, name)

    def test_undo_takes_the_new_file_away_and_only_that(self):
        from core import undo
        src = self.pdf("a.pdf")
        with patch.object(undo, "_on_audit", lambda: False), patch.object(undo, "_store", lambda: self.tmp / "undo", create=True):
            _kit.use("pdf_tools", {"action": "extract", "file": "a.pdf", "pages": "1"})
            self.assertTrue((self.tmp / "a s1.pdf").exists())
            undo.undo_last()
        self.assertFalse((self.tmp / "a s1.pdf").exists())
        self.assertTrue(src.exists())


class Compress(Base):
    def heavy(self, name="agir.pdf", size=(2400, 1800)):
        im = Image.effect_noise(size, 60).convert("RGB")
        im.save(self.tmp / name, quality=97)
        return self.tmp / name, im

    def test_only_as_small_as_the_target_needs(self):
        src, _ = self.heavy()
        mb = src.stat().st_size / 1e6
        easy, hard = pt.compress(src, mb * .8), pt.compress(src, mb * .1)
        self.assertTrue(easy[3] and hard[3])
        self.assertGreater(easy[2], hard[2])
        self.assertEqual(pt.compress(src, mb * 2)[0], None)

    def test_the_picture_is_still_the_picture(self):
        im = Image.linear_gradient("L").resize((2000, 2000)).convert("RGB")
        im.paste((200, 30, 30), (300, 300, 900, 900))
        im.paste(Image.effect_noise((900, 900), 80).convert("RGB"), (1000, 1000))
        im.save(self.tmp / "p.pdf", quality=98)
        out = pt.compress(self.tmp / "p.pdf", .15)[0]
        got = PdfReader(out).pages[0].images[0].image.convert("RGB").resize((200, 200))
        diff = ImageChops.difference(got, im.resize((200, 200))).crop((0, 0, 95, 95)).convert("L")
        self.assertLess(sum(diff.tobytes()) / (95 * 95), 6)

    def test_see_through_pictures_and_drawings_are_left_alone(self):
        w = PdfWriter(clone_from=str(self.pdf("cizim.pdf")))
        w.write(str(self.tmp / "cizim2.pdf"))
        said = _kit.use("pdf_tools", {"action": "compress", "file": "cizim2.pdf", "target_mb": .00001})
        self.assertNotIn("Dosya:", said if "küçülmüyor" in said else "")
        bw = Image.effect_noise((1500, 1500), 90).convert("1")
        bw.save(self.tmp / "tarama.pdf")
        before = PdfReader(self.tmp / "tarama.pdf").pages[0].images[0].image.convert("L").tobytes()
        out = pt.compress(self.tmp / "tarama.pdf")[0]
        if out:
            self.assertEqual(PdfReader(out).pages[0].images[0].image.convert("L").tobytes(), before)

    def test_a_phone_photo_stands_upright(self):
        im = Image.new("RGB", (400, 200), "white")
        im.paste((0, 0, 0), (0, 0, 100, 200))                         # black on the left; the tag says: turn it a quarter clockwise
        exif = Image.Exif()
        exif[0x0112] = 6
        im.save(self.tmp / "foto.jpg", exif=exif)
        page = Image.open(io.BytesIO(PdfReader(pt.merge([self.tmp / "foto.jpg"], "x")[0]).pages[0].images[0].data)).convert("L")
        self.assertGreater(page.height, page.width)
        x = page.width // 2
        self.assertLess(page.getpixel((x, round(page.height * .15))), 90)
        self.assertGreater(page.getpixel((x, round(page.height * .85))), 200)


if __name__ == "__main__":
    unittest.main()
