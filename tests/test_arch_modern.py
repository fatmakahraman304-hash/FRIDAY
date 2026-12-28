"""Modern houses from words, the parts every output shares, options, 1/20 details, the presentation sheet — by what is really drawn."""
from __future__ import annotations

import math
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_details, arch_drawings as ad, arch_exchange as ax, arch_office as ao, arch_present, arch_seen, verify
from plugins import _arch_modern as modern, _arch_parts as pt, _arch_templates as ready, _blender_brain as brain, architect
from plugins._arch_layout import Building, area2, inside, union

BRIEFS = ("L şeklinde tek katlı modern ev, garajlı, 3 yatak odalı", "avlulu tek katlı akdeniz tarzı ev havuzlu 4+1", "iki katlı 4+1 modern villa konsollu garajlı havuzlu",
          "L şeklinde iki katlı japandi villa pergola ve güneş paneli", "iskandinav 2 katlı 3+1 ev şömineli", "U şeklinde 2 katlı villa", "150 metrekare L şeklinde ev", "endüstriyel tek katlı 2+1 ev",
          "brütalist villa 2 katlı ışıklık", "dağ evi 2 katlı şömine", "L şeklinde 200 m2 5+1 ev bahçe duvarı araç sundurması")


def lines_in(d, layer):
    return [i for i in d.items if i[1] == layer]


class Houses(unittest.TestCase):
    def test_every_brief_gives_a_sound_plan(self):
        for text in BRIEFS:
            with self.subTest(text):
                plan = ready.fallback_plan(text)
                b = Building(plan)
                self.assertEqual(brain.check_plan(plan), [])
                self.assertEqual(b.door_notes, [])
                self.assertEqual(modern.unmet(text, plan), [])
                for f in b.levels:                                   # the rooms fill the floor: nothing left over, nothing twice
                    rooms = sum(abs((r["rect"][2] - r["rect"][0]) * (r["rect"][3] - r["rect"][1])) for r in f.rooms)
                    self.assertLess(abs(rooms - abs(area2(f.poly)) / 2) / rooms, 0.16)

    def test_the_form_that_was_asked_for(self):
        self.assertEqual(len(ready.fallback_plan("L şeklinde ev")["footprint"]), 6)
        self.assertEqual(len(ready.fallback_plan("avlulu tek katlı ev")["footprint"]), 8)
        plan = ready.fallback_plan("konsollu iki katlı villa")
        b = Building(plan)
        self.assertAlmostEqual(b.polys[0][0][1] - b.polys[1][0][1], 1.5)
        self.assertTrue(any("1.50 m konsol" in n for n in b.notes))
        self.assertAlmostEqual(abs(area2(b.slab_poly(1))) / 2, abs(area2(union([b.polys[0], b.polys[1]]))) / 2)      # its slab goes out with it

    def test_the_size_that_was_asked_for(self):
        plan = ready.fallback_plan("180 metrekare L şeklinde tek katlı ev")
        self.assertAlmostEqual(abs(area2(plan["footprint"])) / 2, 180, delta=13)

    def test_what_cannot_be_done_is_said(self):
        text = "L şeklinde tek katlı ev, asansör olsun, çatı katı da olsun"
        plan = ready.fallback_plan(text)
        said = ready.said_of(plan)
        self.assertIn("asansör için ikinci kat gerekir", said)
        self.assertIn("çatı katı çizilmedi", said)
        self.assertIn("asansör istendi ama planda yok", verify.request_problems(text, plan))

    def test_a_plain_request_is_not_dressed_up(self):
        for text in ("6x8 küçük ev", "4 katlı apartman her katta 2 daire", "3 katlı ofis binası 20x14"):
            plan = ready.fallback_plan(text)
            for key in ("pergola", "chimney", "solar", "garden_wall", "form"):
                self.assertNotIn(key, plan)

    def test_garage_and_wet_rooms(self):
        b = Building(ready.fallback_plan(BRIEFS[0]))
        doors = [o for w in b.levels[0].walls for o in w.openings if o.kind == "garage"]
        self.assertEqual(len(doors), 1)
        for w in b.levels[0].walls:
            for o in w.openings:
                if o.kind == "window":
                    s = -ad._out_sign(w)
                    room = next((r["name"] for r in b.levels[0].rooms if r["rect"][0] <= w.point(o.u, s * .5)[0] <= r["rect"][2] and r["rect"][1] <= w.point(o.u, s * .5)[1] <= r["rect"][3]), "")
                    if re.search("WC|anyo|Garaj", room):
                        self.assertGreaterEqual(o.bottom, 1.4, room)       # no glass wall in a bathroom


class Parts(unittest.TestCase):
    def plan(self, **more):
        return dict(ready.fallback_plan("modern villa"), window_rule=2, **more)

    def test_the_sheets_show_what_3d_shows(self):
        b = Building(self.plan())
        d = ao.elevation(b, "front")
        fascia = [p for p in pt.parts(b) if p.kind == "sacak"]
        self.assertTrue(fascia)
        for z in {round(p.z1 - b.ts, 3) for p in fascia}:              # each slab edge's top is a line of the elevation
            self.assertTrue(any(abs(q[1] - z) < 1e-3 for i in lines_in(d, "03") for q in (i[2][0] if i[0] == "poly" else i[2][:2])), z)
        self.assertGreater(len(lines_in(d, "TARAMA")), 20)              # the timber boards
        self.assertTrue(any(i[0] == "text" and i[2][1] == "ahşap kaplama" for i in ao.elevation(b, "back").items))
        plain = ao.elevation(Building({**self.plan(), "modern": {}}), "front")
        self.assertEqual(len(lines_in(plain, "TARAMA")), 0)

    def test_every_model_file_has_them(self):
        plan = self.plan(pergola={"rect": [10, -5, 14, 0]}, solar={"count": 6}, chimney={"at": [-5, 2]}, terrace_rail="glass")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ifc = ax.write_ifc(plan, tmp / "a.ifc").read_text(encoding="utf-8")
            self.assertTrue(ax.verify(tmp / "a.ifc")[0])
            self.assertEqual(ifc.count("IFCFACETEDBREP"), 6)            # the tilted panels
            self.assertGreater(ifc.count("=IFCBUILDINGELEMENTPROXY("), 50)
            obj = ax.write_obj(plan, tmp / "a.obj").read_text(encoding="utf-8")
            self.assertIn("usemtl Gunes paneli", obj)
            self.assertIn("usemtl Ahsap kaplama", obj)
            rb = ax.write_sketchup_rb(plan, tmp / "a.rb").read_text(encoding="utf-8")
            self.assertIn("Pergola", rb)
            self.assertTrue(ax.verify(ad.write_dxf_3d(plan, tmp / "a.dxf"))[0])

    def test_a_part_in_front_hides_what_is_behind(self):
        items = [("line", "duvar", ((0, 0), (4, 0), 1)), ("poly", "duvar", ([(1, -1), (3, -1), (3, 1), (1, 1)], True, False, 1))]
        left = arch_seen.hide(items, (1.5, -0.5, 2.5, 0.5))
        self.assertEqual(sorted(i[2][:2] for i in left if i[0] == "line"), [((0, 0), (1.5, 0)), ((2.5, 0), (4, 0))])
        self.assertIn(items[1], left)

    def test_panels_stand_on_the_roof_clear_of_each_other(self):
        for roof in ({"type": "flat"}, {"type": "gable", "pitch": 30}, {"type": "hip", "pitch": 30}, {"type": "shed"}):
            with self.subTest(roof):
                b = Building({"width": 14, "depth": 10, "floors": 1, "rooms": [], "roof": roof, "solar": {"count": 8}, "chimney": {"at": [0, -2]}})
                got = [p for p in pt.parts(b) if p.kind == "solar"]
                self.assertEqual(len(got), 8)
                boxes = [(p.poly[0], p.poly[2]) for p in got]
                for i, (a, c) in enumerate(boxes):
                    self.assertTrue(all(inside(b.eave if roof["type"] != "flat" else b.polys[-1], q) for q in got[i].poly))
                    for (e, f) in boxes[i + 1:]:
                        self.assertFalse(a[0] < f[0] - 1e-6 and e[0] < c[0] - 1e-6 and a[1] < f[1] - 1e-6 and e[1] < c[1] - 1e-6)
        want = pt.problems(Building({"width": 6, "depth": 6, "floors": 1, "roof": {"type": "flat"}, "solar": {"count": 60}}))
        self.assertTrue(any("sığmıyor" in n for n in want))

    def test_wrong_places_are_refused(self):
        self.assertTrue(any("binanın içine" in n for n in brain.check_plan(self.plan(pergola={"rect": [-3, -3, 2, 2]}))))
        self.assertTrue(any("çatının dışında" in n for n in brain.check_plan(self.plan(chimney={"at": [30, 0]}))))
        self.assertTrue(any("sığmadı" in n for n in brain.check_plan(self.plan(openings=[{"room": "WC", "side": "back", "width": 6}]))))

    def test_an_opening_stands_where_it_was_asked_for(self):
        plan = self.plan(module=0.05, openings=[{"side": "back", "at": 6.0, "width": 3.3, "height": 2.2, "sill": 0.4}, {"side": "left", "at": -2.0, "width": 4.0, "kind": "none"}])
        b = Building(plan)
        back = next(w for w in b.levels[0].walls if w.side == "back")
        self.assertTrue(any(o.given and abs(o.width - 3.3) < 1e-9 and abs(o.bottom - 0.4) < 1e-9 and abs(back.point(o.u)[0] - 6.0) < 1e-6 for o in back.openings))
        left = next(w for w in b.levels[0].walls if w.side == "left")
        self.assertFalse(any(-4.0 < left.point(o.u)[1] < 0.0 for o in left.openings))

    def test_turned_with_the_house(self):
        from plugins._arch_layout import move_plan
        plan = self.plan(pergola={"rect": [10, -5, 14, 0]}, solar={"count": 6, "faces": "front"}, chimney={"at": [-5, 2]}, roof={"type": "shed", "low": "front"},
                         openings=[{"side": "left", "at": -2.0, "width": 3.0, "sill": 0, "height": 2.4, "kind": "door"}])
        back = plan
        for _ in range(4):
            back = move_plan(back, "turn", 1)
            self.assertEqual(brain.check_plan(back), [])
        self.assertEqual(back["roof"]["low"], "front")
        for key in ("pergola", "chimney", "openings", "solar"):
            self.assertEqual(back[key], plan[key], key)

    def test_single_slope(self):
        b = Building({"width": 10, "depth": 8, "floors": 1, "rooms": [], "roof": {"type": "shed", "pitch": 10, "overhang": 0.5, "low": "back"}})
        self.assertAlmostEqual(b.roof_z(0, 4.5) - b.top, 0.0, places=6)
        self.assertAlmostEqual(b.ridge_height() - b.top, 9 * math.tan(math.radians(10)), places=6)
        self.assertTrue(any(i[0] == "text" and "TEK EĞİMLİ" in i[2][1] for i in ao.roof_plan(b).items))


class Words(unittest.TestCase):
    def test_one_part_by_words_needs_no_model(self):
        plan = dict(architect.SAMPLE)
        with mock.patch("core.gemini.as_json", side_effect=AssertionError("asked a model")):
            for text, key in (("10 güneş paneli koy", "solar"), ("salonun önüne pergola ekle", "pergola"), ("şömine bacası ekle", "chimney"), ("bahçe duvarı yap", "garden_wall"),
                              ("teras korkuluğu cam olsun", "terrace_rail"), ("araç sundurması ekle", "carport"), ("üst katı ahşap kapla", "modern")):
                with self.subTest(text):
                    new = brain.edit_plan(plan, text)
                    self.assertTrue(new.get(key))
                    self.assertEqual({k: v for k, v in new.items() if k not in (key, "notes", "user_rules")}, {k: v for k, v in plan.items() if k != key})
                    self.assertEqual(verify.edit_problems(text, plan, new), [])
            gone = brain.edit_plan(brain.edit_plan(plan, "pergola ekle"), "pergolayı kaldır")
            self.assertNotIn("pergola", gone)

    def test_more_than_one_thing_goes_to_the_model(self):
        for text in ("salonu 1 m büyüt ve pergola ekle", "pergolayı 1 m uzat", "mutfağın penceresini büyüt", "balkonu kaldır"):
            self.assertIsNone(modern.part_wish(text, dict(architect.SAMPLE)), text)


class Hand(unittest.TestCase):
    """The tool as it is used, without a model and without Blender."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(architect, "ROOT", Path(self.tmp.name)), mock.patch("core.gemini.as_json", return_value=None)):
            p.start()
            self.addCleanup(p.stop)

    def test_options_then_pick(self):
        self.assertIn("Önce seçenek", architect.pick_option("ikinciyi seç"))
        text = architect.make_options("4+1 modern villa 220 m2 havuzlu garajlı")
        self.assertIn("3 seçenek hazır", text)
        self.assertEqual(architect.projects(), [])                      # nothing is a project before one is chosen
        self.assertIn("Hangisi olsun", architect.pick_option("beşinciyi al"))
        said = architect.pick_option("ikinciyi seç")
        self.assertIn("2. seçenek proje oldu", said)
        self.assertEqual(len(architect.projects()), 1)

    def test_options_differ(self):
        got = modern.options("3+1 modern ev 180 m2 havuzlu", 3)
        self.assertEqual(len({o["plan"]["form"] for o in got}), 3)

    def test_details_board_and_cost(self):
        plan = dict(ready.fallback_plan(BRIEFS[2]), module=0.05)
        folder, plan, _files = architect.new_project("", plan)
        self.assertIn("SİSTEM KESİTİ", architect.draw_details(plan, folder))
        self.assertNotIn("SİSTEM", architect.draw_details(plan, folder, "banyo detayı").split("\n")[0])
        self.assertIn("sunum paftası hazır", architect.draw_board(plan, folder))
        for path in [*folder.glob("03_AutoCAD/*detaylar*.dxf"), *folder.glob("07_Sunum/*sunum*"), *folder.glob("07_Sunum/*detay*")]:
            self.assertTrue(ax.verify(path)[0], path)
        self.assertIn("fiyatı kendim uydurmam", architect.cost(plan, "maliyeti ne"))
        gross = arch_present.figures(plan)["gross"]
        self.assertIn(f"{gross * 32000:,.0f}".replace(",", "."), architect.cost(plan, "metrekaresi 32 bin liradan"))
        self.assertIn(f"{gross * 27500:,.0f}".replace(",", "."), architect.cost(plan, "birim fiyat 27.500 TL"))

    def test_details_measure_right(self):
        plan = ready.fallback_plan(BRIEFS[2])
        b = Building(plan)
        d = next(x for x in arch_details.details(plan) if x.title.startswith("MERDİVEN"))
        s = b.stair()
        self.assertTrue(any(i[0] == "text" and i[2][1] == f"{s['steps']} rıht x {s['riser'] * 100:.2f} cm = {b.fh * 100:.0f} cm" for i in d.items))

    def test_the_view_that_was_asked_for(self):
        plan = ready.fallback_plan(BRIEFS[0])
        self.assertEqual([v[0] for v in architect.views_for(plan, "salonun renderını al")], ["salon"])
        self.assertEqual([v[1] for v in architect.views_for(plan, "akşam renderı")], ["Akşam"])
        self.assertGreaterEqual(len(architect.views_for(plan)), 6)


if __name__ == "__main__":
    unittest.main()
