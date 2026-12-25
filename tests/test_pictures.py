"""Pictures come out as they went in: upright, in their own colours, whole; what cannot be done is said."""
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageCms, ImageDraw

from actions import file_processor as fp
from core import pdf_tools, pictures


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def do(self, name, action, **more):
        return fp._process_image(self.tmp / name, action, more)

    def made(self, part):
        return Image.open(next(p for p in self.tmp.iterdir() if part in p.name))

    def photo(self, name="foto.jpg", turned=6, size=(400, 300), **more):
        """Red at the top left as it is seen; the pixels lie on their side as a phone writes them."""
        im = Image.new("RGB", size, (30, 90, 160))
        ImageDraw.Draw(im).rectangle((0, 0, size[0] // 4, size[1] // 4), fill=(220, 20, 20))
        exif = Image.Exif()
        exif[0x0112] = turned
        exif.get_ifd(0x8769)[0x9003] = "2026:12:05 14:30:10"
        exif[0x010F], exif[0x0110] = "Samsung", "SM-S921B"
        gps = exif.get_ifd(0x8825)
        gps[1], gps[2], gps[3], gps[4] = "N", (41.0, 0.0, 30.6), "E", (29.0, 1.0, 12.0)
        im.rotate({6: 90, 1: 0}[turned], expand=True).save(self.tmp / name, exif=exif, quality=95, **more)


class Kinds(Base):
    def test_a_sideways_photo_stands_up_everywhere(self):
        self.photo()
        for action, more, part in (("resize", {"width": 200}, "resized"), ("convert", {"format": "png"}, "converted.png"), ("convert", {"format": "webp"}, "converted.webp"), ("compress", {"quality": 60}, "compressed")):
            self.do("foto.jpg", action, **more)
            im = self.made(part).convert("RGB")
            self.assertGreater(im.width, im.height, part)
            r, g, _b = im.getpixel((im.width // 12, im.height // 12))
            self.assertTrue(r > 180 and g < 70, part)

    def test_what_a_photo_says_of_itself(self):
        self.photo()
        said = self.do("foto.jpg", "info")
        for word in ("400x300px", "taken 05.12.2026 14:30", "camera Samsung SM-S921B", "taken at 41.0085, 29.02"):
            self.assertIn(word, said)
        Image.new("RGB", (5, 5)).save(self.tmp / "a.png")
        self.assertNotIn("taken", self.do("a.png", "info"))

    def test_every_mode_can_be_saved_in_every_kind(self):
        for mode in ("1", "L", "LA", "P", "PA", "RGB", "RGBA", "RGBa", "CMYK", "YCbCr", "LAB", "HSV", "I", "F", "I;16"):
            im = Image.new(mode, (40, 30), 1 if mode in ("1", "I", "F", "I;16") else None)
            for ext in (".png", ".jpg", ".webp", ".bmp", ".tif", ".gif", ".pdf"):
                with self.subTest(mode=mode, ext=ext):
                    self.assertGreater(pictures.save(im, self.tmp / f"x{ext}").stat().st_size, 30)

    def test_the_colours_of_a_phone_stay(self):
        """The same red written on a wider scale: saved with its note, or turned into the colours of a screen — never the bare numbers."""
        # The same scale under another name: only what becomes of the note counts here.
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes().replace("sRGB".encode("utf-16-be"), "Wide".encode("utf-16-be"))
        im = Image.new("RGB", (60, 40), (200, 60, 40))
        im.save(self.tmp / "p3.png", icc_profile=icc)
        self.do("p3.png", "resize", width=30)
        self.assertTrue(self.made("resized").info.get("icc_profile"))
        flat = pictures.flat(pictures.load(self.tmp / "p3.png"))
        self.assertIsNone(flat.info.get("icc_profile"))
        self.assertTrue(all(abs(a - b) < 6 for a, b in zip(flat.getpixel((5, 5)), (200, 60, 40))))

    def test_a_twelve_bit_scan_is_neither_black_nor_stretched(self):
        im = Image.new("I;16", (20, 20), 2048)
        im.putpixel((0, 0), 4095)
        self.assertAlmostEqual(pictures.flat(im).getpixel((9, 9))[0], 127, delta=2)

    def test_transparent_is_white(self):
        self.assertEqual(pictures.flat(Image.new("RGBA", (4, 4), (0, 0, 0, 0))).getpixel((1, 1)), (255, 255, 255))

    def test_a_scan_keeps_its_scale(self):
        Image.new("L", (300, 200), 200).save(self.tmp / "t.tif", dpi=(300, 300))
        self.do("t.tif", "convert", format="jpg")
        self.assertEqual(round(self.made("converted").info["dpi"][0]), 300)
        self.assertIn("300 dpi", self.do("t.tif", "info"))

    def test_an_svg_is_drawn(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        (self.tmp / "l.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="10"><rect width="10" height="10" fill="#f00"/></svg>', encoding="utf-8")
        im = pictures.load(self.tmp / "l.svg")
        self.assertEqual((im.size, im.getpixel((300, 300))[:3], im.getpixel((2000, 300))[3]), ((2400, 1200), (255, 0, 0), 0))


class Said(Base):
    def test_no_gain_no_file(self):
        Image.new("RGB", (40, 40), "red").save(self.tmp / "k.png")
        self.assertIn("Not compressed", self.do("k.png", "compress", quality=95))
        self.assertEqual(len(list(self.tmp.iterdir())), 1)

    def test_half_a_picture_and_other_files(self):
        self.photo("tam.jpg", size=(1600, 1200))
        data = (self.tmp / "tam.jpg").read_bytes()
        (self.tmp / "yarim.jpg").write_bytes(data[:len(data) // 2])
        (self.tmp / "x.heic").write_bytes(b"\0\0\0\x18ftypheic\0\0\0\0mif1heic" + b"\0" * 40)
        (self.tmp / "x.png").write_bytes(b"merhaba")
        for name, word in (("yarim.jpg", "sonuna kadar okunamadı"), ("x.heic", "HEIC"), ("x.png", "resim olarak açılamadı")):
            before = len(list(self.tmp.iterdir()))
            for action in ("convert", "resize", "compress"):
                said = self.do(name, action, width=20)
                self.assertIn("failed", said)
                self.assertIn(word, said)
            self.assertEqual(len(list(self.tmp.iterdir())), before)
            with self.assertRaisesRegex(pdf_tools.PdfError, word):
                pdf_tools.merge([self.tmp / name], "a")
        self.assertIn("failed", self.do("yarim.jpg", "convert", format="docx"))

    def test_too_large_is_told(self):
        head = io.BytesIO()
        Image.new("1", (1, 1)).save(head, "BMP")
        data = bytearray(head.getvalue())
        data[18:26] = (40_000).to_bytes(4, "little") + (40_000).to_bytes(4, "little")
        (self.tmp / "dev.bmp").write_bytes(data)
        self.assertIn("megapiksel", self.do("dev.bmp", "convert", format="png"))

    def test_the_kinds_people_have(self):
        for name in ("a.tif", "a.jfif", "a.avif", "a.heic", "a.svg", "a.JPG"):
            self.assertEqual(fp._detect_type(Path(name)), "image", name)
        Image.new("RGB", (30, 20), "red").save(self.tmp / "a.gif")
        self.assertEqual(pdf_tools.merge([self.tmp / "a.gif"], "a")[1], 1)


if __name__ == "__main__":
    unittest.main()
