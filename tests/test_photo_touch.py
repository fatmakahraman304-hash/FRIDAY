"""core/photo_touch.py: what each slider does to known pixels, frames without corners, sheets that fill; the original untouched."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from core import photo_touch as pt
from plugins import photo_touch as tool


def mean(im):
    return np.asarray(im.convert("RGB")).reshape(-1, 3).mean(axis=0)


class Touch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.box = Path(tmp.name)
        p = mock.patch("plugins.file_to_device.roots", lambda: [self.box])
        p.start()
        self.addCleanup(p.stop)

    def picture(self, name="render.png", size=(800, 600), colour=(90, 90, 90)):
        path = self.box / name
        Image.new("RGB", size, colour).save(path)
        return path

    def test_sliders_go_the_way_they_say(self):
        grey = Image.new("RGB", (50, 50), (90, 90, 90))
        base = mean(grey)
        self.assertGreater(mean(pt.light(grey, exposure=30))[0], base[0] + 20)
        self.assertLess(mean(pt.light(grey, exposure=-30))[0], base[0] - 15)
        warm = mean(pt.light(grey, warmth=50))
        self.assertGreater(warm[0], base[0] + 2)
        self.assertLess(warm[2], base[2] - 2)
        dark, bright = Image.new("RGB", (9, 9), (35, 35, 35)), Image.new("RGB", (9, 9), (215, 215, 215))
        self.assertGreater(mean(pt.light(dark, shadows=80))[0], 38)
        self.assertLess(mean(pt.light(bright, highlights=-80))[0], 211)
        self.assertLess(mean(pt.light(dark, contrast=50))[0], 30)
        colour = Image.new("RGB", (9, 9), (150, 90, 60))
        self.assertLess(np.ptp(mean(pt.light(colour, saturation=-100))), 1)
        same = pt.light(colour)
        self.assertEqual(np.asarray(same).tolist(), np.asarray(colour).tolist())

    def test_auto_opens_a_dull_picture_and_keeps_its_colour(self):
        ramp = np.linspace(60, 140, 256).astype(np.uint8)
        im = Image.fromarray(np.stack([np.tile(ramp, (60, 1))] * 3, axis=2))
        out = np.asarray(pt.auto(im)).astype(int)
        self.assertLess(out.min(), 12)
        self.assertGreater(out.max(), 180)
        self.assertEqual(np.abs(out[..., 0] - out[..., 2]).max(), 0)

    def test_a_straightened_picture_has_no_black_corner(self):
        for size in ((900, 500), (500, 900), (700, 700)):
            for degrees in (-7, .5, 3, 18):
                out = np.asarray(pt.straighten(Image.new("RGB", size, (200, 180, 160)), degrees))
                self.assertGreater(out.min(), 150, (size, degrees))
                self.assertGreater(out.shape[0] * out.shape[1], .3 * size[0] * size[1])

    def test_ratio_words_and_the_side_that_stays(self):
        for said, want in {"16:9": 16 / 9, "4x3": 4 / 3, "kare": 1, "A3": 1.4142, "a3 dik": .7071, "zıp": None}.items():
            got = pt.ratio(said)
            self.assertTrue(got is None if want is None else abs(got - want) < 1e-3, said)
        im = Image.new("RGB", (400, 100), "white")
        im.paste("red", (300, 0, 400, 100))
        self.assertEqual(pt.crop(im, 1, "sağ").getpixel((50, 50)), (255, 0, 0))
        self.assertEqual(pt.crop(im, 1).size, (100, 100))

    def test_through_the_tool(self):
        src = self.picture()
        before = src.read_bytes()
        said = tool.run({"action": "touch", "file": "render.png", "exposure": 20, "ratio": "kare", "text": "Güney cephesi"})
        self.assertIn("ışık +20", said)
        out = Image.open(self.box / "render rötuş.png")
        self.assertEqual(out.size, (600, 600))
        self.assertLess(np.asarray(out)[-10, 300].mean(), 70)                       # the band under the words
        self.assertEqual(src.read_bytes(), before)
        self.assertIn("neyini değiştireyim", tool.run({"action": "touch", "file": "render.png"}))
        self.assertIn("bulamadım", tool.run({"action": "touch", "file": "yok.png", "exposure": 5}))

    def test_a_sheet_at_true_size_with_every_picture_whole(self):
        for i, (size, c) in enumerate((((800, 600), "red"), ((600, 800), "lime"), ((900, 500), "blue"), ((500, 500), "yellow"))):
            self.picture(f"r{i}.png", size, c)
        said = tool.run({"action": "sheet", "files": ["r0.png", "r1.png", "r2.png", "r3.png"], "size": "a3", "title": "Villa", "names": ["Ön", "", "Bahçe"]})
        self.assertIn("4 resim A3 paftada", said)
        import pypdfium2
        book = pypdfium2.PdfDocument(str(self.box / "Villa.pdf"))
        w, h = book[0].get_size()
        self.assertAlmostEqual(w / 72 * 25.4, 420, delta=.6)
        self.assertAlmostEqual(h / 72 * 25.4, 297, delta=.6)
        a = np.asarray(book[0].render(scale=1).to_pil().convert("RGB")).astype(int)
        book.close()
        for rgb, shape in (((255, 0, 0), 800 / 600), ((0, 255, 0), 600 / 800), ((0, 0, 255), 900 / 500), ((255, 255, 0), 1)):
            hit = np.where(np.abs(a - rgb).max(axis=2) < 40)
            self.assertGreater(len(hit[0]), 3000, rgb)
            self.assertAlmostEqual((np.ptp(hit[1]) + 1) / (np.ptp(hit[0]) + 1), shape, delta=.03 * shape)
        self.assertGreater((a.min(axis=2) < 200).mean(), .5)                        # the sheet is filled, not dotted


if __name__ == "__main__":
    unittest.main()
