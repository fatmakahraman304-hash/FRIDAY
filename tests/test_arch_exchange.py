"""The building handed to Revit/ArchiCAD (IFC), SketchUp (Ruby) and Lumion/D5 (OBJ), and the environment scan."""
import copy
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_env, arch_exchange as ax
from plugins import architect

L_PLAN = {"name": "L Ev", "floors": 2, "floor_height": 3.0,
          "footprint": [[-8, -5], [8, -5], [8, 1], [0, 1], [0, 6], [-8, 6]],
          "floor_footprints": {"1": [[-8, -5], [0, -5], [0, 6], [-8, 6]]},
          "rooms": [{"name": "Salon", "rect": [-7.75, -4.75, -0.25, 1]}],
          "stairs": {"rect": [-1.5, 1.2, -0.3, 5.6]}, "roof": {"type": "hip"}}


class Exchange(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ifc_is_a_complete_bim_model(self):
        plan = copy.deepcopy(architect.SAMPLE)
        path = ax.write_ifc(plan, self.dir / "m.ifc", "Fatma")
        ok, what = ax.verify(path)
        self.assertTrue(ok, what)
        text = path.read_text(encoding="utf-8")
        self.assertIn("FILE_SCHEMA(('IFC4'))", text)
        self.assertEqual(text.count("=IFCBUILDINGSTOREY("), 3)                 # ground, first, roof level
        openings = sum(o.leaf != "none" for f in ax.Building(plan).levels for w in f.walls for o in w.openings)
        self.assertEqual(text.count("=IFCWINDOW(") + text.count("=IFCDOOR("), openings)
        self.assertEqual(text.count("=IFCRELFILLSELEMENT("), openings)
        self.assertIn("=IFCSTAIR(", text)
        self.assertIn("=IFCROOF(", text)
        self.assertIn("\\X2\\00D6\\X0\\rnek Villa", text)                       # Örnek, encoded for every importer
        guids = re.findall(r"\('([0-9A-Za-z_$]{22})'", text)
        self.assertEqual(len(guids), len(set(guids)))
        self.assertTrue(all(len(g) == 22 for g in guids))

    def test_shaped_building_terrace_and_curve(self):
        path = ax.write_ifc(L_PLAN, self.dir / "l.ifc")
        self.assertTrue(ax.verify(path)[0])
        self.assertIn("=IFCRAILING(", path.read_text(encoding="utf-8"))           # terrace parapet

    def test_obj_and_sketchup_script(self):
        obj = ax.write_obj(L_PLAN, self.dir / "m.obj")
        self.assertTrue(ax.verify(obj)[0])
        text = obj.read_text(encoding="utf-8")
        mtl = obj.with_suffix(".mtl").read_text(encoding="utf-8")
        for name in ("Dis duvar", "Cam", "Cati", "Doseme"):
            self.assertIn(f"newmtl {name}", mtl)
            self.assertIn(f"usemtl {name}", text)
        ys = [float(line.split()[2]) for line in text.splitlines() if line.startswith("v ")]
        self.assertAlmostEqual(min(ys), 0.0, places=3)                          # Y is up, the ground at 0
        rb = ax.write_sketchup_rb(L_PLAN, self.dir / "kur.rb", skp_out=self.dir / "l.skp")
        ok, what = ax.verify(rb)
        self.assertTrue(ok, what)
        code = rb.read_text(encoding="utf-8")
        self.assertEqual(code.count("start_operation"), 1)
        self.assertIn("m.abort_operation", code)
        self.assertIn("l.skp", code)

    def test_verify_finds_broken_files(self):
        bad = self.dir / "x.ifc"
        bad.write_text("ISO-10303-21;\nDATA;\n#1=IFCWALL(#9);\n", encoding="utf-8")
        self.assertFalse(ax.verify(bad)[0])
        cut = self.dir / "x.dxf"
        cut.write_text("0\nSECTION\n2\nENTITIES\n0\nLINE\n", encoding="utf-8")
        self.assertFalse(ax.verify(cut)[0])
        self.assertFalse(ax.verify(self.dir / "none.pdf")[0])


class Environment(unittest.TestCase):
    def test_scan_and_report_say_what_is_there_and_how(self):
        registry = [{"name": "Autodesk Revit 2025", "version": "25.2", "location": ""},
                    {"name": "SketchUp 2024", "version": "24.0", "location": ""},
                    {"name": "Lumion 2024", "version": "", "location": ""}]
        found = arch_env.scan(registry=registry, processes={"sketchup.exe"}, exe_finder=lambda spec: None,
                              com_check=lambda progid: False, port_check=lambda port: False)
        self.assertTrue(found["revit"]["installed"])
        self.assertTrue(found["sketchup"]["running"])
        self.assertFalse(found["archicad"]["installed"])
        text = arch_env.report(found)
        for heading in ("1. Bilgisayar", "2. Kontrol edebildiğim", "3. Doğrudan kontrol edemediğim", "4. Gerekli API",
                        "5. Otomatik çizim", "6. Üretebildiğim dosya", "7. Tam otomatik"):
            self.assertIn(heading, text)
        self.assertIn("SketchUp (kurulu · 24.0 · şu an açık)", text)
        self.assertIn("Graphisoft ArchiCAD: kurulu değil", text)
        self.assertIn("Lumion: render ve sahne düzeni için ekran kontrolü izni", text)
        self.assertIn("onayınla", text)

    def test_open_without_the_program_never_claims_it_opened(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(architect, "ROOT", Path(tmp) / "Mimari"):
            architect.run({"action": "sample"})
            with mock.patch.object(arch_env, "find_exe", return_value=None):
                out = architect.run({"action": "open", "app": "revit"})
            self.assertIn("bulunamadı", out)
            self.assertIn(".ifc", out)
            self.assertIn("bağlantım yok", architect.run({"action": "open", "app": "rhino"}))


if __name__ == "__main__":
    unittest.main()
