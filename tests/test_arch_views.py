"""Pictures of a building: the room asked for, seen from where its furniture shows; the view changed by words, with no model."""
import copy
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_interior as ai
from core import verify
from plugins import _arch_templates as templates
from plugins import _arch_transform as tr
from plugins import _blender_brain as brain
from plugins import blender_studio as studio
from plugins._arch_layout import Building

VILLA = templates.fallback_plan("havuzlu bahçeli modern villa")
MAIN = {"bedroom": "bed", "living": "sofa", "kitchen": "counter", "bath": "basin", "wc": "wc", "study": "desk"}


class WhereToStand(unittest.TestCase):
    def test_every_room_is_seen_with_its_main_piece(self):
        for words in ("havuzlu bahçeli modern villa", "8x6 metre tek katlı ev", "3 katlı apartman 14x9 her katta 2 daire", "10x9 metre iki katlı tuğla ev"):
            b = Building(templates.fallback_plan(words))
            for f in b.levels:
                for room in b.rooms_of(f.level):
                    (x, y), (dx, dy) = ai.best_view(b, f.level, room)
                    x0, y0, x1, y1 = ai._norm(room["rect"])
                    where = (words, f.level, room["name"])
                    self.assertTrue(x0 < x < x1 and y0 < y < y1, where)
                    mine = [p for p in ai.furniture(b, f.level) if p.room == room["name"]]
                    for p in mine:
                        self.assertFalse(p.height >= 1.2 and p.rect[0] < x < p.rect[2] and p.rect[1] < y < p.rect[3], (where, p.name))
                    main = next((p for p in mine if p.kind == MAIN.get(ai.room_type(room["name"]))), None)
                    if main:
                        to = ((main.rect[0] + main.rect[2]) / 2 - x, (main.rect[1] + main.rect[3]) / 2 - y)
                        off = abs(math.degrees(math.atan2(dx * to[1] - dy * to[0], dx * to[0] + dy * to[1])))
                        self.assertLess(off, 48, (where, main.name))

    def test_a_room_is_found_on_its_own_floor(self):
        b = Building(VILLA)
        self.assertEqual(ai.named_room(b, "EBEVEYN YATAK ODASI")[0], 1)
        self.assertEqual(ai.named_room(b, "Banyo", 1)[1]["name"], "Banyo")
        self.assertEqual(ai.named_room(b, None)[1]["name"], "Salon")
        house = Building(templates.fallback_plan("10x9 metre iki katlı tuğla ev"))
        self.assertNotIn(ai.room_type(ai.named_room(house, None)[1]["name"]), ("hall", "stairs"))

    def test_a_living_room_with_a_kitchen_has_both(self):
        b = Building(templates.fallback_plan("8x6 metre tek katlı ev"))
        room = next(r for r in b.rooms_of(0) if ai.open_plan(r["name"]))
        kinds = {p.kind for p in ai.furniture(b, 0) if p.room == room["name"]}
        self.assertLessEqual({"counter", "sofa", "tv", "fridge"}, kinds)
        run = next(p for p in ai.furniture(b, 0) if p.kind == "counter")
        self.assertLessEqual(max(run.rect[2] - run.rect[0], run.rect[3] - run.rect[1]), 3.61)

    def test_every_kitchen_has_a_fridge(self):
        for size in ("8x6", "9x7", "10x8", "12x10"):
            b = Building(templates.fallback_plan(f"{size} metre iki katlı ev"))
            for f in b.levels:
                for r in b.rooms_of(f.level):
                    if ai.room_type(r["name"]) == "kitchen":
                        self.assertIn("fridge", {p.kind for p in ai.furniture(b, f.level) if p.room == r["name"]}, (size, r["name"]))


class SaidView(unittest.TestCase):
    def test_words_choose_the_picture_without_a_model(self):
        with mock.patch("core.gemini.as_json", side_effect=AssertionError("a model was asked")):
            for words, want, said in (("salonu içeriden göster", {"view": "interior", "room": "Salon"}, "Salon içinden"),
                                      ("mutfağın içini akşam ışığında göster", {"view": "interior", "room": "Mutfak", "time": "dusk"}, "Mutfak içinden, akşam ışığında"),
                                      ("kuş bakışı göster", {"view": "aerial"}, "kuş bakışı"), ("sağ önden, gün batımında göster", {"yaw": 30.0, "time": "golden"}, "sağ önden, gün batımında"),
                                      ("arkadan bak", {"yaw": 180.0}, "arkadan")):
                new = brain.edit_plan(copy.deepcopy(VILLA), words)
                self.assertEqual({k: new["render"].get(k) for k in want}, want, words)
                self.assertEqual({k: v for k, v in new.items() if k != "render"}, {k: v for k, v in VILLA.items() if k != "render"}, words)
                self.assertIn(f"görünüş: {said}", verify.changes(VILLA, new))
                self.assertEqual(studio._picture_only(VILLA, new), said)

    def test_the_next_view_does_not_keep_the_last_room(self):
        inside = tr.view_wish("salonu göster", VILLA)
        self.assertNotIn("room", tr.view_wish("kuş bakışı göster", inside)["render"])
        self.assertEqual(tr.view_wish("önden göster", inside)["render"], {"view": "eye", "yaw": 0.0})
        self.assertEqual(tr.view_wish("akşam göster", inside)["render"], {"view": "interior", "room": "Salon", "time": "dusk"})

    def test_a_change_is_not_taken_for_a_view(self):
        for words in ("salonu büyüt", "salonu göster ve büyüt", "ön cepheyi ahşap yap", "mutfağa pencere ekle", "arkadan giriş yap", "binayı sola çevir", "planı göster",
                      "ışığı aç", "salon ile mutfağı birleştir", "bir kat daha yap", "bodrumu göster"):
            self.assertIsNone(tr.view_wish(words, VILLA), words)
        self.assertEqual(studio._picture_only(VILLA, dict(VILLA, floors=3)), "")

    def test_the_asked_view_is_what_is_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "ilk"
            source.mkdir()
            (source / "scene.blend").write_bytes(b"x")
            (source / "plan.json").write_text(json.dumps(VILLA), encoding="utf-8")

            def build(_binary, folder, _request, plan=None, player=None):
                (folder / "scene.blend").write_bytes(b"x")
                (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            asked = []

            def invoke(_binary, _source, folder, mode, **_kw):
                asked.append(mode)
                (folder / "render.png").write_bytes(b"png")
                return {}
            def script(_binary, _source, folder, code):
                self.assertIn("picture=True", code)                                          # the camera asked for goes into the same scene
                (folder / "scene.blend").write_bytes(b"x")
                return {}
            player = mock.Mock()
            with mock.patch.object(studio, "ROOT", root), mock.patch.object(studio, "run_script", script), mock.patch.object(studio, "building_project", build), mock.patch.object(studio, "invoke", invoke), \
                    mock.patch.object(studio, "refine", side_effect=AssertionError("the building was judged, not shown")):
                said = studio.process("edit", "salonu içeriden göster", str(source / "scene.blend"), binary="blender", player=player)
            self.assertEqual([mode for mode in asked if mode in ("render", "views")], ["render"])
            self.assertTrue(said.startswith("Salon içinden görünüş hazır"), said)
            self.assertTrue(player.show_image.call_args[0][0].endswith("render.png"))


LOOK = """
import bpy, json, sys
from mathutils import Vector
out = {"names": [], "inner": {}, "stairs": {}, "shared": []}
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    out["names"].append(o.name)
    m = o.matrix_world
    if o.name.startswith("Dış duvar"):
        mats = [s.name for s in o.data.materials]
        out["inner"][o.name] = [mats, sorted({p.material_index for p in o.data.polygons})]
    if o.name.startswith("Merdiven"):
        sides = [tuple(round(c, 3) for c in p.center) for p in o.data.polygons]
        out["stairs"][o.name] = [len(sides), len(set(sides)), sum(p.area < 1e-6 for p in o.data.polygons)]
c = bpy.context.scene.camera
out["cam"] = list(c.location)
open(sys.argv[-1], "w", encoding="utf-8").write(json.dumps(out))
"""


@unittest.skipUnless(shutil.which("blender"), "Blender binary required")
class InRealBlender(unittest.TestCase):
    def test_a_brick_house_is_plastered_inside_and_has_floors(self):
        plan = templates.fallback_plan("10x9 metre iki katlı tuğla ev")
        plan["style"] = dict(plan.get("style") or {}, facade="brick")
        plan["render"] = {"view": "interior", "room": "Mutfak"}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            studio.building_project(studio.executable(), folder, "ev", plan)
            script, out = folder / "look.py", folder / "look.json"
            script.write_text(LOOK, encoding="utf-8")
            subprocess.run([shutil.which("blender"), "-b", str(folder / "scene.blend"), "--python", str(script), "--", str(out)], check=True, capture_output=True, timeout=300)
            seen = json.loads(out.read_text(encoding="utf-8"))
        for name, (mats, used) in seen["inner"].items():
            self.assertEqual((mats[0].split(".")[0], mats[1].split(".")[0], used), ("Cephe tuğla", "İç duvar", [0, 1]), name)
        for name, (faces, places, flat) in seen["stairs"].items():
            self.assertEqual((faces - places, flat), (0, 0), name)                          # no face lies in another: those came out black
        for part in ("Süpürgelik 0", "Süpürgelik 1", "Tavan sıvası 0", "Zemin kaplaması Mutfak 0"):
            self.assertIn(part, seen["names"])
        room = next(r for r in plan["rooms"] if r["name"] == "Mutfak")["rect"]
        self.assertTrue(room[0] < seen["cam"][0] < room[2] and room[1] < seen["cam"][1] < room[3], (seen["cam"], room))


if __name__ == "__main__":
    unittest.main()
