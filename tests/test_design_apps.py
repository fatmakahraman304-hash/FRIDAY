"""AutoCAD and Photoshop, live through COM — tried here with stand-in programs."""
import copy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from plugins import architect, autocad_live as al, photoshop as ps


class Obj(SimpleNamespace):
    def Delete(self):
        self.deleted = True


class ModelSpace:
    def __init__(self):
        self.items = []

    @property
    def Count(self):
        return len(self.items)

    def _add(self, kind, *args):
        o = Obj(kind=kind, args=args, Layer="0", Volume=0.0)
        self.items.append(o)
        return o

    def AddLine(self, a, b): return self._add("line", a, b)
    def AddLightWeightPolyline(self, pts): return self._add("pline", pts)
    def AddSolid(self, *p): return self._add("solid", *p)
    def AddArc(self, *a): return self._add("arc", *a)
    def AddCircle(self, *a): return self._add("circle", *a)
    def AddText(self, *a): return self._add("text", *a)
    def Add3DFace(self, *p): return self._add("3dface", *p)

    def AddBox(self, c, lx, ly, lz):
        o = self._add("box", c, lx, ly, lz)
        o.Volume = lx * ly * lz
        return o


class Doc:
    def __init__(self):
        self.ModelSpace = ModelSpace()
        self.sent = []
        self.Name = "Drawing1.dwg"
        self.Layers = Obj(Add=lambda name: Obj(color=7), Count=0)

    def SendCommand(self, s):
        self.sent.append(s)

    def GetVariable(self, name):
        return "0"


class App:
    def __init__(self):
        self.Visible = False
        self.docs = []
        self.Documents = Obj(Count=0, Add=self._new)

    def _new(self):
        d = Doc()
        self.docs.append(d)
        self.Documents.Count = len(self.docs)
        return d

    @property
    def ActiveDocument(self):
        return self.docs[-1]


def fake_com(app):
    return mock.patch("core.com_apps.with_app", lambda progid, fn, **kw: fn(app))


class AutoCAD(unittest.TestCase):
    def setUp(self):
        self.p = [mock.patch.object(al, "_pt", lambda *xyz: tuple(xyz)), mock.patch.object(al, "_arr", tuple)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_drawing_set_becomes_native_objects_on_layers(self):
        app = App()
        with fake_com(app):
            out = al.plan2d(copy.deepcopy(architect.SAMPLE))
        doc = app.docs[-1]
        self.assertGreater(doc.ModelSpace.Count, 800)
        layers = {o.Layer for o in doc.ModelSpace.items}
        self.assertTrue({"duvar", "0.20", "022", "MERDİVEN", "KESİT", "LEJANT"} <= layers)
        self.assertIn("_ZOOM _E ", doc.sent)
        self.assertIn("nesne çizildi", out)

    def test_model3d_walls_have_their_openings(self):
        from core import arch_drawings as ad
        from plugins._arch_layout import area2
        parts = al.solids(copy.deepcopy(architect.SAMPLE))
        b = ad.Building(architect.SAMPLE)
        walls = [d for k, layer, d in parts if k == "prism" and layer == "DUVAR"]
        wall_volume = sum(area2(poly) / 2 * h for poly, _z, h in walls)
        full = sum(w.length * w.t * b.wall_h for f in b.levels for w in f.walls)
        holes = sum(o.width * o.height * w.t for f in b.levels for w in f.walls for o in w.openings)
        self.assertAlmostEqual(wall_volume, full - holes, places=3)
        self.assertTrue(all(area2(poly) > 0 for k, _l, (poly, _z, _h) in
                            [(k, l, d) for k, l, d in parts if k == "prism"]))
        app = App()
        with fake_com(app):
            out = al.model3d(copy.deepcopy(architect.SAMPLE))
        self.assertIn("_-VIEW _SEISO ", app.docs[-1].sent)
        self.assertIn("3B model kuruldu", out)

    def test_model3d_of_an_angled_building_uses_outlines(self):
        plan = dict(copy.deepcopy(architect.SAMPLE))
        plan["footprint"] = [[-6, -4], [6, -4], [8, 0], [6, 4], [-6, 4]]       # a pointed end: angled walls
        parts = al.solids(plan)
        angled = [poly for k, layer, (poly, _z, _h) in [(k, l, d) for k, l, d in parts if k == "prism"]
                  if layer == "DUVAR" and al._axis_box(poly) is None]
        self.assertTrue(angled)
        made = []

        class MS(ModelSpace):
            def AddRegion(self, arr):
                return [self._add("region", arr)]

            def AddExtrudedSolid(self, region, h, taper):
                made.append(h)
                return self._add("solid3d", region, h)
        ms = MS()
        with mock.patch.object(al, "_arr", lambda v: list(v)), mock.patch.object(al, "_pt", lambda *p: p), \
                mock.patch.dict("sys.modules", {"pythoncom": SimpleNamespace(VT_ARRAY=0, VT_DISPATCH=0),
                                                 "win32com": SimpleNamespace(client=SimpleNamespace(VARIANT=lambda *a: a[1])),
                                                 "win32com.client": SimpleNamespace(VARIANT=lambda *a: a[1])}):
            for poly in angled:
                al._add_prism(ms, poly, 0.0, 2.0)
        self.assertEqual(len(made), len(angled))

    def test_commands_run_between_undo_marks_and_dangerous_ones_never(self):
        app = App()
        app._new()
        with fake_com(app), mock.patch.object(al, "plan_command",
                                              return_value={"lines": ["_LINE 0,0 10,0 ", '(command "_CIRCLE" "0,0" "2")'],
                                                            "explain": "Çizgi ve daire"}):
            out = al.command("10 m çizgi ve daire çiz")
        sent = app.docs[-1].sent
        self.assertEqual(sent[0], "_UNDO _BEGIN ")
        self.assertEqual(sent[-1], "_UNDO _END ")
        self.assertTrue(sent[2].endswith("\n"))                         # AutoLISP ends with Enter
        self.assertIn("Nesne sayısı", out)
        with fake_com(app), mock.patch.object(al, "plan_command",
                                              return_value={"lines": ['(startapp "cmd")'], "explain": ""}):
            self.assertIn("güvenli değil", al.command("bir şey yap"))

    def test_without_windows_it_says_so(self):
        with mock.patch("core.com_apps.WINDOWS", False):
            self.assertIn("Windows", al.run({"action": "status"}))
            self.assertIn("Windows", ps.run({"action": "status"}))


class Photoshop(unittest.TestCase):
    def test_script_edits_retry_from_the_error_and_learn(self):
        replies = iter(["ERR:undefined is not an object (satır 2)", "OK:kontrast artırıldı"])
        scripts = iter([{"script": "bad();"}, {"script": "app.activeDocument.activeLayer.autoContrast(); return 'ok';"}])
        with mock.patch.object(ps, "_js", side_effect=lambda code, timeout=240: next(replies)), \
                mock.patch("core.gemini.as_json", side_effect=lambda *a, **k: next(scripts)), \
                mock.patch.object(ps, "_learn") as learn:
            self.assertEqual(ps.script_edit("kontrastı artır", {"w": 10}), "OK:kontrast artırıldı")
        learn.assert_called_once()

    def test_content_changes_go_to_the_image_model_as_a_new_layer(self):
        with mock.patch.object(ps, "doc_info", return_value={"name": "ev.jpg", "w": 100, "h": 80, "layers": ["Arka Plan"]}), \
                mock.patch("core.gemini.as_json", return_value={"mode": "generative", "prompt": "remove the car"}), \
                mock.patch.object(ps, "generative_edit", return_value="OK:yeni katman: FRIDAY: arabayı sil") as gen, \
                mock.patch.object(ps, "preview", return_value=None):
            out = ps.edit("arabayı sil")
        gen.assert_called_once_with("arabayı sil", "remove the car")
        self.assertIn("yeni katman", out)

    def test_script_failure_falls_back_to_the_image_model(self):
        with mock.patch.object(ps, "doc_info", return_value={"w": 1}), \
                mock.patch("core.gemini.as_json", return_value={"mode": "script"}), \
                mock.patch.object(ps, "script_edit", return_value="ERR:yapılamadı"), \
                mock.patch.object(ps, "generative_edit", return_value="OK:yeni katman"), \
                mock.patch.object(ps, "preview", return_value=None):
            self.assertIn("resim modeliyle", ps.edit("gökyüzünü değiştir"))

    def test_no_document_no_claim(self):
        with mock.patch.object(ps, "doc_info", return_value={}):
            self.assertIn("açık bir belge yok", ps.edit("kırp"))

    def test_shortcuts(self):
        self.assertIn("Ctrl + J", ps.shortcuts())
        self.assertIn("Serbest dönüştür", ps.shortcuts("dönüştür"))
        self.assertIn("bulamadım", ps.shortcuts("uçan araba"))

    def test_open_sends_the_last_picture(self):
        with mock.patch.object(ps, "_default_photo", return_value=""):
            self.assertIn("Hangi fotoğraf", ps.run({"action": "open"}))


if __name__ == "__main__":
    unittest.main()
