"""The site (parcel, setbacks, TAKS/KAKS, road, north) and projects read from a sketch or an assignment."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_drawings as ad
from plugins import architect
from plugins._arch_layout import Building, inset_edges

SITE = {"name": "Ada 112 Parsel 7", "boundary": [[-13, -14], [12, -14], [14, 11], [-13, 10]],
        "setbacks": {"front": 5, "side": 3, "back": 3}, "taks": 0.3, "kaks": 0.6, "max_height": 9.5, "north": 15}


class Site(unittest.TestCase):
    def test_setbacks_per_edge_and_limits(self):
        poly = [(-10, -10), (10, -10), (10, 10), (-10, 10)]
        self.assertEqual([tuple(round(v, 6) for v in p) for p in inset_edges(poly, [5, 3, 3, 3])],
                         [(-7, -5), (7, -5), (7, 7), (-7, 7)])
        b = Building(dict(copy.deepcopy(architect.SAMPLE), site=SITE))
        self.assertEqual(b.site["road"], [0])                          # the front (-y) edge is the road
        self.assertAlmostEqual(b.site["setbacks"][0], 5)
        report = dict((text.split(" ")[0], ok) for ok, text in b.site_report())
        self.assertTrue(all(report.values()), b.site_report())
        tight = dict(SITE, boundary=[[-10, -9], [10, -9], [10, 8], [-10, 8]])
        notes = architect.check(dict(copy.deepcopy(architect.SAMPLE), site=tight))
        self.assertTrue(any("TAKS" in n for n in notes))
        self.assertTrue(any("çekme" in n for n in notes))
        from plugins._blender_brain import check_plan
        self.assertTrue(any(n.startswith("Arsa:") for n in check_plan(dict(copy.deepcopy(architect.SAMPLE), site=tight))))

    def test_site_plan_leads_the_set_and_files_validate(self):
        plan = dict(copy.deepcopy(architect.SAMPLE), site=SITE)
        ds = ad.drawing_set(plan)
        self.assertEqual(ds[0].title, "VAZİYET PLANI")
        texts = [d[1] for kind, _l, d in ds[0].items if kind == "text"]
        self.assertTrue(any("TAKS" in t for t in texts) and any("YOL" == t for t in texts))
        with tempfile.TemporaryDirectory() as tmp:
            files = architect.draw(plan, Path(tmp))
            self.assertTrue(all(ok for ok, _t in files["quality"]), files["quality"])
        self.assertEqual(ad.drawing_set(copy.deepcopy(architect.SAMPLE))[0].title, "ZEMİN KAT PLANI")


class Material(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.root = mock.patch.object(architect, "ROOT", self.dir / "Mimari")
        self.root.start()

    def tearDown(self):
        self.root.stop()
        self.tmp.cleanup()

    def sketch(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (800, 600), "white")
        g = ImageDraw.Draw(img)
        g.rectangle((100, 100, 700, 500), outline="black", width=6)
        g.line((400, 100, 400, 500), fill="black", width=4)
        g.text((220, 290), "SALON 6.00", fill="black")
        path = self.dir / "kroki.jpg"
        img.save(path)
        return path

    def test_every_kind_of_material_reaches_the_model(self):
        parts, label = architect.material_parts(self.sketch())
        self.assertEqual(label, "kroki.jpg")
        self.assertEqual(parts[0].inline_data.mime_type, "image/jpeg")
        pdf = self.dir / "odev.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        self.assertEqual(architect.material_parts(pdf)[0][0].inline_data.mime_type, "application/pdf")
        import zipfile
        with zipfile.ZipFile(self.dir / "odev.docx", "w") as z:          # a minimal Word file, no library needed
            z.writestr("word/document.xml",
                       '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Konut projesi: 3+1, iki kat.</w:t></w:r></w:p>'
                       '<w:p><w:r><w:t xml:space="preserve">Parsel 20 x 30 m, ön bahçe 5 m, TAKS 0.30.</w:t></w:r></w:p>'
                       '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Salon</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>30 m²'
                       '</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
        parts, _ = architect.material_parts(self.dir / "odev.docx")
        self.assertIn("TAKS 0.30", parts[0])
        self.assertIn("Salon", parts[0])
        self.assertIn("30 m²", parts[0])
        self.assertIn("iki kat.\nParsel", parts[0])
        with self.assertRaises(ValueError):
            architect.material_parts(self.dir / "yok.png")

    def test_a_brief_in_any_format_and_a_sketch_held_sideways(self):
        import io
        import zipfile

        from PIL import Image

        from core import trials
        with zipfile.ZipFile(Path(trials.__file__).with_name("samples.zip")) as z:
            z.extractall(self.dir)
        for name, word in (("sartname.doc", "Salon | 5,20 | 6,40"), ("sartname.rtf", "Salon | 5,20 | 6,40"), ("kesif.xls", "Beton C30"), ("sunum.ppt", "Eğim yüzde on sekiz")):
            self.assertIn(word, architect.material_parts(self.dir / name)[0][0], name)
        turned = Image.open(self.sketch()).rotate(90, expand=True)
        exif = Image.Exif()
        exif[0x0112] = 6
        turned.save(self.dir / "yan.jpg", exif=exif)
        part = architect.material_parts(self.dir / "yan.jpg")[0][0].inline_data.data
        self.assertEqual(Image.open(io.BytesIO(part)).size, (800, 600))

    def test_project_from_a_sketch_keeps_the_sketch_and_says_what_it_assumed(self):
        reply = {"plan": dict(copy.deepcopy(architect.SAMPLE), name="Krokiden Ev", site=SITE),
                 "read": "İki katlı, salon ve mutfaklı bir ev krokisi.", "assumptions": ["Kat yüksekliği 3.00 m alındı."],
                 "questions": []}
        with mock.patch("core.gemini.as_json", return_value=reply) as ask:
            out = architect.run({"action": "sketch", "path": str(self.sketch())})
            self.assertIn("[STARTED]", out)
            for _ in range(400):
                if not architect._busy.locked():
                    break
                import time
                time.sleep(0.05)
        self.assertIn("kroki", str(ask.call_args[0][0][0]))                   # the reading instructions went along
        folder = architect.project_dir()
        self.assertTrue((folder / "01_Referanslar" / "kroki.jpg").is_file())
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["read_from"]["assumptions"], ["Kat yüksekliği 3.00 m alındı."])
        self.assertTrue(any("vaziyet" in p.name for p in (folder / "07_Sunum").iterdir()))

    def test_no_file_no_guess(self):
        out = architect.run({"action": "brief"}, player=mock.Mock(current_file=lambda: None))
        self.assertIn("DOSYA SÜRÜKLE", out)


class AnAssignmentTheModelGetsWrong(unittest.TestCase):
    """25.12.2026: the model drew the rooms on twice the scale of the house and three times did not mend it; nothing was drawn."""
    BRIEF = ("MİMARİ PROJE ÖDEVİ\nArsa 24 m x 26 m, yol ön cepheden. Çekme: ön 5 m, yan ve arka 3 m. TAKS 0,30, KAKS 0,60.\n"
             "İki katlı müstakil konut: zemin katta salon, mutfak, WC ve hol; birinci katta 3 yatak odası ve banyo. Kırma çatı.")

    def plan(self, salon=(-8.75, 0, 0, 8.75)):
        return {"name": "Konut", "width": 9, "depth": 10, "floors": 2, "floor_height": 3.0, "roof": {"type": "hip"}, "stairs": {"rect": [1, -4, 2.2, -1]},
                "rooms": [{"name": "Salon", "rect": list(salon)}, {"name": "Mutfak", "rect": [0, 0, 8.75, 8.75]},
                          {"name": "Hol", "rect": [0, -8.75, 8.75, -0.88]}, {"name": "WC", "rect": [-8.75, -8.75, 0, 0]}]}

    def read(self, plan, parts=None):
        from core import gemini
        with mock.patch.object(gemini, "as_json", lambda ask, **_k: copy.deepcopy(plan) if "Previous plan" in str(ask) else {"plan": copy.deepcopy(plan), "read": "ödev"}), \
                mock.patch("builtins.print"):
            return architect.plan_from_material(parts or [self.BRIEF], "Ödevdeki binayı çiz.")

    def test_rooms_on_too_big_a_scale_come_inside_the_walls(self):
        from plugins import _blender_brain as brain
        got = self.read(self.plan())
        self.assertFalse(got.get("fallback"))
        self.assertEqual((got["width"], got["depth"]), (9, 10))
        self.assertEqual(brain.check_plan(got), [])
        rects = {r["name"]: r["rect"] for r in got["rooms"]}
        self.assertEqual(rects["Salon"], [-4.25, 0.0, 0.0, 4.75])                  # still the left back corner
        self.assertAlmostEqual(got["stairs"]["rect"][2] - got["stairs"]["rect"][0], 1.2)      # a stair is not made narrower
        self.assertIn("oranladım", " ".join(got["notes"]))

    def test_a_plan_that_is_right_is_not_touched(self):
        from plugins import _blender_brain as brain
        good = self.read(self.plan())
        self.assertIsNone(brain.into_walls(good))
        self.assertIsNone(brain.into_walls(dict(self.plan(), footprint=[[0, 0], [9, 0], [9, 10], [0, 10]])))
        self.assertIsNone(brain.into_walls("yok"))

    def test_a_plan_that_cannot_be_mended_gives_way_to_fridays_own(self):
        from plugins import _blender_brain as brain
        got = self.read(self.plan(salon=(-8, 0, 3, 8)))                          # it lies over the kitchen
        self.assertTrue(got["fallback"])
        self.assertEqual((got["floors"], brain.check_plan(got)), (2, []))
        names = " ".join(r["name"] for v in [got["rooms"], *got["floor_rooms"].values()] for r in v)
        self.assertEqual(names.count("Yatak odası"), 3)
        self.assertLess(got["width"] * got["depth"], 0.30 * 24 * 26)            # the parcel's 24 x 26 is not the house's size
        self.assertEqual(got["site"]["setbacks"]["front"], 5.0)

    def test_a_sketch_is_never_answered_with_another_building(self):
        with self.assertRaisesRegex(ValueError, "doğru kuramadım"):
            self.read(self.plan(salon=(-8, 0, 3, 8)), [self.BRIEF, object()])


if __name__ == "__main__":
    unittest.main()
