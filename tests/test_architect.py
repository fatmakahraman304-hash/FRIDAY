"""Mimari stüdyo: one building plan → plans, sections, elevations, roof plan, areas; DXF, 3D DXF, PDF."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_drawings as ad
from plugins import architect


def sample(**over):
    p = copy.deepcopy(architect.SAMPLE)
    p.update(over)
    return p


class Drawings(unittest.TestCase):
    def test_full_set(self):
        titles = [d.title for d in ad.drawing_set(sample())]
        self.assertEqual(titles, ["ZEMİN KAT PLANI", "1. KAT PLANI",
                                  "ZEMİN KAT MOBİLYA YERLEŞİM PLANI", "ZEMİN KAT TAVAN PLANI",
                                  "ZEMİN KAT ELEKTRİK VE AYDINLATMA PLANI", "1. KAT MOBİLYA YERLEŞİM PLANI",
                                  "1. KAT TAVAN PLANI", "1. KAT ELEKTRİK VE AYDINLATMA PLANI",
                                  "A-A KESİTİ", "B-B KESİTİ", "ÖN GÖRÜNÜŞ",
                                  "ARKA GÖRÜNÜŞ", "SOL GÖRÜNÜŞ", "SAĞ GÖRÜNÜŞ", "ÇATI PLANI", "ALAN TABLOSU"])

    def test_repeated_floors_are_drawn_once(self):
        p = sample(floors=5)
        p.pop("floor_rooms")
        titles = [d.title for d in ad.drawing_set(p)]
        self.assertIn("NORMAL KAT PLANI", titles)
        self.assertEqual(sum(t.endswith("KAT PLANI") for t in titles), 3)              # ground, normal, top
        self.assertIn("NORMAL KAT ELEKTRİK VE AYDINLATMA PLANI", titles)                # interiors follow the same floors
        self.assertEqual(sum("TAVAN PLANI" in t for t in titles), 3)

    def test_openings_follow_the_3d_engine_rules(self):
        b = ad.Building(sample())
        front0 = next(w for w in b.levels[0].walls if w.side == "front")
        kinds = [o.kind for o in front0.openings]
        self.assertEqual(kinds[0], "entrance")                # entrance first, then windows that fit
        self.assertNotIn("balcony", kinds)
        front1 = next(w for w in b.levels[1].walls if w.side == "front")
        self.assertIn("balcony", [o.kind for o in front1.openings])
        for w in front0.walls if False else b.levels[0].walls:
            spans = sorted((o.u - o.width / 2, o.u + o.width / 2) for o in w.openings)
            for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
                self.assertGreater(b0, a1)                      # never two holes on top of each other
        inner = [w for w in b.levels[0].walls if not w.side]
        self.assertTrue(inner and all(o.kind == "door" for w in inner for o in w.openings))

    def test_flat_single_storey_and_gable_deep_house(self):
        flat = sample(floors=1, roof={"type": "flat"})
        flat.pop("stairs"); flat.pop("balconies"); flat.pop("floor_rooms")
        ds = ad.drawing_set(flat)
        self.assertEqual(sum("KAT PLANI" in d.title for d in ds), 1)
        deep = sample(width=8, depth=14, roof={"type": "gable", "pitch": 35, "overhang": 0.4})
        b = ad.Building(deep)
        self.assertAlmostEqual(b.roof_z(0, 0), b.ridge_height(), places=6)
        self.assertGreater(b.roof_z(0, 0), b.roof_z(3, 0))
        self.assertIsNone(b.roof_z(10, 0))

    def test_section_cuts_walls_slabs_and_stairs(self):
        b = ad.Building(sample())
        a = ad.section(b, "A")
        layers = {layer for _k, layer, _d in a.items}
        self.assertTrue({"DUVAR", "DOSEME", "MERDIVEN", "CATI"} <= layers)

    def test_areas(self):
        b = ad.Building(sample())
        rows, totals, gross, bal = ad.area_rows(b)
        self.assertAlmostEqual(gross, 280.0)
        self.assertAlmostEqual(bal, 3.4 * 1.4, places=2)
        salon = next(a for _l, r, a in rows if r == "Salon")
        self.assertLess(salon, 8.25 * 5.25)                   # half inner walls come off

    def test_dxf_files_are_valid_and_turkish(self):
        with tempfile.TemporaryDirectory() as d:
            p2, p3 = ad.write_dxf(ad.drawing_set(sample()), Path(d) / "s.dxf"), ad.write_dxf_3d(sample(), Path(d) / "m.dxf")
            text = p2.read_bytes().decode("cp1254")
            self.assertTrue(text.rstrip().endswith("EOF"))
            self.assertIn("AC1009", text)
            for layer in ("DUVAR", "PENCERE", "KAPI", "OLCU", "KESIT"):
                self.assertIn(f"\n{layer}\n", text)
            self.assertIn("ZEMİN KAT PLANI", text)
            self.assertGreater(p3.read_text(encoding="cp1254").count("3DFACE"), 100)
            try:
                import ezdxf
            except ImportError:
                return
            for path in (p2, p3):
                self.assertEqual(len(ezdxf.readfile(path).audit().errors), 0)

    def test_pdf_and_png(self):
        with tempfile.TemporaryDirectory() as d:
            ds = ad.drawing_set(sample())
            pdf = ad.write_pdf(ds[:2], Path(d) / "s.pdf", {"project": "Deneme"})
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
            png = ad.write_png(ds[0], Path(d) / "p.png")
            self.assertGreater(png.stat().st_size, 5000)


class Studio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(architect, "ROOT", Path(self.tmp.name) / "Mimari")
        self.patch.start()
        from core import arch_perspective                    # one picture a project here: each view has its own test (test_arch_campus)
        real = arch_perspective.drawings
        few = mock.patch.object(arch_perspective, "drawings", lambda plan, which=None, dots=600: real(plan, which or ["ÖN PERSPEKTİF"], 600))
        few.start()
        self.addCleanup(few.stop)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_sample_then_show_areas_check(self):
        shown = []
        player = mock.Mock(show_image=lambda path, title: shown.append((path, title)),
                           show_drawing=lambda _plans, path, title: shown.append((path, title)))       # drawn live, the picture stands at its end
        out = architect.run({"action": "sample"}, player=player)
        self.assertIn("A-A KESİTİ", out)
        self.assertTrue(shown and Path(shown[0][0]).is_file())
        folder = architect.project_dir()
        self.assertTrue((folder / "plan.json").is_file())
        for sub, ending in (("02_Konsept", "_v01_alan-tablosu.txt"), ("03_AutoCAD", "_v01_cizim-seti.dxf"),
                            ("03_AutoCAD", "_v01_model-3b.dxf"), ("04_Revit", "_v01_model.ifc"),
                            ("05_SketchUp", "_v01_kur.rb"), ("06_Render", "_v01_model.obj"),
                            ("06_Render", "_v01_model.mtl"), ("07_Sunum", "_v01_pafta-seti.pdf"),
                            ("02_Konsept", "_v01_kalite-kontrol.txt")):
            found = [p for p in (folder / sub).iterdir() if p.name.endswith(ending)]
            self.assertTrue(found, f"{sub}/*{ending}")
            self.assertRegex(found[0].name, r"^ornek-villa_\d{8}_v01_")
        self.assertTrue((folder / "01_Referanslar").is_dir() and (folder / "08_Final").is_dir())
        self.assertIn("Kalite kontrol: bütün dosyalar", out)
        self.assertIn("Toplam brüt", architect.run({"action": "areas"}))
        self.assertIn("Teknik kontrol", architect.run({"action": "check"}))
        narrow = dict(architect.SAMPLE, stairs={"rect": [-1.0, 0.0, -0.2, 4.6]})
        self.assertTrue(any("kol genişliği" in line for line in architect.check(narrow)))
        architect.run({"action": "show", "which": "kesit"}, player=player)
        self.assertIn("KESİTİ", shown[-1][1])

    def test_edit_changes_only_what_was_said_and_keeps_history(self):
        architect.run({"action": "sample"})
        folder = architect.project_dir()

        def edit(plan, instruction):
            new = copy.deepcopy(plan)
            new.pop("balconies")
            return new
        with mock.patch("plugins._blender_brain.edit_plan", side_effect=edit):
            out, new, files = architect.edit_project(folder, "balkonu kaldır")
        self.assertEqual(out, folder)                                     # same project, a new version
        self.assertEqual(files["version"], 2)
        self.assertEqual(architect.versions(folder), [1, 2])
        v1 = [p for p in (folder / "03_AutoCAD").iterdir() if "_v01_" in p.name]
        v2 = [p for p in (folder / "03_AutoCAD").iterdir() if "_v02_" in p.name]
        self.assertEqual(len(v1), 2)                                     # version 1 kept untouched
        self.assertEqual(len(v2), 2)
        self.assertIn("balconies", json.loads(next((folder / "02_Konsept").glob("*_v01_plan.json")).read_text(encoding="utf-8")))
        self.assertIn("v1, v2", architect.run({"action": "versions"}))
        final = architect.run({"action": "final"})
        self.assertIn("08_Final", final)
        self.assertTrue(any("_v02_" in p.name for p in (folder / "08_Final").iterdir()))
        self.assertNotIn("balconies", new)
        self.assertEqual(new["history"], ["balkonu kaldır"])
        self.assertEqual(json.loads((out / "plan.json").read_text(encoding="utf-8"))["rooms"], architect.SAMPLE["rooms"])

    def test_errors_are_one_line_without_the_plan(self):
        err = ValueError('Traceback (most recent call last):\n  File "x", line 3\nNameError: name \'true\' is not defined\n\n'
                         'Failing line 3: plan = {"name": "Villa", "rooms": [1, 2, 3]}')
        self.assertEqual(architect._short_error(err), "NameError: name 'true' is not defined")

    def test_check_flags_a_small_bedroom(self):
        p = sample()
        p["floor_rooms"]["1"][0]["rect"] = [-6.75, -4.75, -4.5, -1.5]
        notes = architect.check(p)
        self.assertTrue(any("Yatak Odası 1" in n and "küçük" in n for n in notes))

    def test_rules_are_taught_and_used_in_the_brief(self):
        store = {}
        with mock.patch("memory.config_manager.get_plugin_config", side_effect=lambda ns: store.get(ns, {})), \
                mock.patch("memory.config_manager.save_plugin_config",
                           side_effect=lambda ns, v: store.setdefault(ns, {}).update(v)):
            architect.run({"action": "teach", "request": "Yatak odaları en az 12 m² olsun"})
            self.assertIn("12 m²", architect.run({"action": "rules"}))
            self.assertIn("12 m²", architect.brief_with_rules("iki katlı ev"))

    def test_design_runs_in_the_background(self):
        with mock.patch.object(architect, "new_project",
                               side_effect=lambda req: architect.new_project.__wrapped__(req)
                               if hasattr(architect.new_project, "__wrapped__") else (None, None, None)) as np_:
            np_.side_effect = RuntimeError("model yok")
            out = architect.run({"action": "design", "request": "3+1 villa"})
        self.assertTrue(out.startswith("[STARTED]"))

    def test_no_autocad_means_no_dwg(self):
        with mock.patch.object(architect, "autocad_paths", return_value={}):
            self.assertIsNone(architect.to_dwg(Path(self.tmp.name) / "x.dxf"))


if __name__ == "__main__":
    unittest.main()
