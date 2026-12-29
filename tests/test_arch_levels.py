"""Basement, lift and gallery: one answer on the sheets, in the areas and in every model — by what is really drawn."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core import arch_details, arch_drawings as ad, arch_exchange as ax, arch_interior as ai, arch_office as ao, arch_schedule, verify
from plugins import _arch_levels as levels, _arch_modern as modern, _arch_templates as ready, _blender_brain as brain, architect, autocad_live
from plugins._arch_layout import Building, area2, move_plan

ALL = "bodrumlu iki katlı modern villa asansörlü galeri boşluklu 4+1"
BRIEFS = (ALL, "tek katlı 3+1 ev bodrum katta sinema odası ve depo olsun", "3 katlı asansörlü villa 14x11 bodrumlu", "U avlulu tek katlı 4+1 bodrumlu garajlı", "7x9 iki katlı bodrumlu ev 2+1",
          "konsollu iki katlı villa galeri boşluğu olsun 3+1", "5 katlı apartman 2+1 asansörlü bodrumlu", "3 katlı ofis asansörlü 16x12 bodrumlu")


class Levels(unittest.TestCase):
    def test_every_brief_holds(self):
        for text in BRIEFS:
            with self.subTest(text):
                plan = ready.fallback_plan(text)
                b = Building(plan)
                self.assertEqual(brain.check_plan(plan), [])
                self.assertEqual(b.door_notes, [])
                self.assertEqual(modern.unmet(text, plan), [])
                self.assertEqual(verify.request_problems(text, plan), [])
                drawings = ao.drawing_set(plan)
                self.assertEqual(ao.problems(plan, drawings), [])
                self.assertEqual("BODRUM KAT PLANI" in [d.title for d in drawings], "bodrum" in text)

    def test_the_town_is_not_a_basement(self):
        for text, want in (("Bodrum'da tek katlı villa", False), ("bodrum evi tarzında ev", False), ("bodrumsuz ev", False), ("bodrumlu ev", True), ("bodrumda sinema odası olsun", True), ("bodrum kat ekle", True)):
            self.assertEqual(levels.wanted(text)["basement"], want, text)

    def test_lift_stands_over_itself(self):
        b = Building(ready.fallback_plan(ALL))
        boxes = [bb.rooms_like(f.level, "lift") for bb, f in b.all_levels()]
        self.assertEqual(len({tuple(q[0]) for q in boxes}), 1)
        for bb, f in b.all_levels():
            doors = [o for w in f.walls for o in w.openings if o.leaf == "lift"]
            self.assertEqual(len(doors), 1)
        moved = ready.fallback_plan(ALL)
        next(r for r in moved["floor_rooms"]["1"] if r["name"] == "Asansör")["rect"][0] -= 0.5
        self.assertTrue(any("aynı yerde değil" in p for p in brain.check_plan(moved)))

    def test_a_gallery_is_open_and_not_counted(self):
        b = Building(ready.fallback_plan(ALL))
        hole = next(h for h in b.slab_holes(1) if h[4] == "Galeri boşluğu")
        self.assertLess(abs(area2([p for q in b.slab_pieces(1) for p in q][:4])) / 2, abs(area2(b.polys[1])) / 2)
        for piece in b.slab_pieces(1):
            self.assertFalse(min(q[0] for q in piece) < (hole[0] + hole[2]) / 2 < max(q[0] for q in piece) and min(q[1] for q in piece) < (hole[1] + hole[3]) / 2 < max(q[1] for q in piece))
        rows, totals, gross, _bal = ad.area_rows(b)
        self.assertNotIn("Galeri boşluğu", [r[1] for r in rows])
        self.assertAlmostEqual(gross, sum(t[2] for t in totals))
        self.assertAlmostEqual(gross, arch_schedule.read(b.plan)["gross"])
        self.assertTrue(b.rails)
        self.assertEqual(ai.services(b, 1)["lights"], [x for x in ai.services(b, 1)["lights"] if x["room"] != "Galeri boşluğu"])

    def test_basement_under_a_one_floor_house(self):
        b = Building(ready.fallback_plan(BRIEFS[1]))
        self.assertAlmostEqual(b.cellar.levels[0].z, -2.6)
        self.assertEqual([h[4] for h in b.slab_holes(0)], ["Merdiven boşluğu"])
        self.assertAlmostEqual(b.stair()["steps"] * b.stair()["riser"], b.cellar.fh)
        self.assertTrue(b.wells())
        self.assertFalse(any(o.kind == "entrance" for w in b.cellar.levels[0].walls for o in w.openings))

    def test_the_stair_hole_is_guarded(self):
        b = Building(ready.fallback_plan("iki katlı 3+1 modern villa 14x10"))
        self.assertEqual(b.guards(0), [])
        self.assertTrue(b.guards(1))

    def test_turned_with_its_basement(self):
        first = Building(ready.fallback_plan(ALL))
        for kind, q in (("turn", 1), ("turn", 2), ("mirror_x", 0)):
            plan = move_plan(first.plan, kind, q)
            b = Building(plan)
            self.assertEqual(brain.check_plan(plan), [])
            self.assertEqual(len(b.wells()), len(first.wells()))
            self.assertEqual([len(f.rooms) for _b, f in b.all_levels()], [len(f.rooms) for _b, f in first.all_levels()])
            self.assertEqual(sorted(o.kind for w in b.cellar.levels[0].walls for o in w.openings), sorted(o.kind for w in first.cellar.levels[0].walls for o in w.openings))

    def test_every_model_goes_down(self):
        plan = ready.fallback_plan(ALL)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            text = ax.write_ifc(plan, tmp / "m.ifc").read_text(encoding="utf-8")
            self.assertIn("Bodrum kat", text)
            self.assertIn("IFCTRANSPORTELEMENT", text)
            self.assertEqual(text.count("IFCBUILDINGSTOREY("), 4)
            obj = ax.write_obj(plan, tmp / "m.obj").read_text(encoding="utf-8")
            self.assertLess(min(float(line.split()[2]) for line in obj.splitlines() if line.startswith("v ")), -2.7)
            self.assertTrue(ax.verify(ad.write_dxf_3d(plan, tmp / "m.dxf"))[0])
        self.assertLess(min(d[1] for kind, _l, d in autocad_live.solids(plan) if kind == "prism"), -2.7)

    def test_added_to_a_drawn_house(self):
        plan = ready.fallback_plan("iki katlı 4+1 modern villa 16x11 havuzlu")
        for word, title in (("asansör ekle", None), ("bodrum kat ekle", "BODRUM KAT PLANI"), ("galeri boşluğu ekle", None)):
            new = modern.part_wish(word, plan)
            self.assertIsNotNone(new, word)
            self.assertEqual(brain.check_plan(new), [], word)
            self.assertEqual(verify.edit_problems(word, plan, new), [], word)
            plan = new
        self.assertEqual(Building(plan).lift()["stops"], 3)
        self.assertNotIn("basement", modern.part_wish("bodrumu kaldır", plan))

    def test_details_and_checks(self):
        plan = ready.fallback_plan(ALL)
        self.assertIn("ASANSÖR KUYUSU DETAYI", [d.title for d in arch_details.details(plan)])
        self.assertFalse(any("Asansör" in n or "Galeri" in n for n in architect.check(plan)))
        self.assertTrue(any("Bodrum" in n for n in ao.assumptions(plan)))

    def test_a_plan_with_faults_is_sent_back(self):
        plan = ready.fallback_plan("iki katlı 3+1 modern villa 14x10")
        plan["basement"] = {"rooms": [{"name": "Hobi odası", "rect": [-6, -4, 2, 4]}, {"name": "Depo", "rect": [0, -4, 6, 4]}]}
        self.assertTrue(any("üst üste" in p for p in brain.check_plan(plan)))


class Furnished(unittest.TestCase):
    def test_a_large_room_is_filled_and_nothing_collides(self):
        plan = ready.fallback_plan("bodrumda sinema odası ve spor odası olan iki katlı modern villa 4+1 16x12")
        self.assertEqual(plan["furnish"], 2)
        b = Building(plan)
        kinds = {}
        for bb, f in b.all_levels():
            pieces = ai.furniture(bb, f.level)
            for p in pieces:
                kinds.setdefault(p.room, []).append(p.kind)
            for i, p in enumerate(pieces):
                for q in pieces[i + 1:]:
                    if "chair" not in (p.kind, q.kind) and p.room == q.room:
                        self.assertFalse(ai._hit(p.rect, q.rect, 0.01), (p.room, p.kind, q.kind))
        self.assertTrue({"tv", "sofa", "coffee", "table", "shelf"} <= set(kinds["Salon"]))
        self.assertIn("screen", kinds["Sinema odası"])
        self.assertIn("treadmill", kinds["Spor odası"])

    def test_an_older_project_keeps_its_furniture(self):
        plan = ready.fallback_plan("iki katlı 3+1 modern villa 14x10")
        plan.pop("furnish", None)
        self.assertNotIn("shelf", [p.kind for p in ai.furniture(Building(plan), 0) if p.room == "Salon"])


if __name__ == "__main__":
    unittest.main()
