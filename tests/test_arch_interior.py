"""Furniture, ceiling and electrical/lighting plans: rules an architect checks first."""
import copy
import json
import unittest

from core import arch_drawings as ad, arch_exchange as ax, arch_interior as ai
from plugins import architect
from plugins._arch_layout import Building

L_PLAN = {"name": "L", "floors": 1, "footprint": [[-8, -5], [8, -5], [8, 1], [0, 1], [0, 6], [-8, 6]],
          "rooms": [{"name": "Salon", "rect": [-7.75, -4.75, 0, 1]}, {"name": "Mutfak", "rect": [0, -4.75, 7.75, 0.75]},
                    {"name": "Ebeveyn Yatak Odası", "rect": [-7.75, 1, -1.6, 5.75]},
                    {"name": "Banyo", "rect": [-1.6, 1, -0.25, 5.75]}],
          "entrance": {"side": "front", "x": 4, "width": 1.4}, "roof": {"type": "flat"}}


def overlap(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.02 and min(a[3], b[3]) - max(a[1], b[1]) > 0.02


class Furniture(unittest.TestCase):
    def test_room_types(self):
        for name, kind in (("Salon", "living"), ("Yatak Odası 2", "bedroom"), ("Ebeveyn Banyo", "bath"), ("WC", "wc"),
                           ("Mutfak", "kitchen"), ("Antre", "hall"), ("Çalışma Odası", "study"), ("Merdiven", "stairs"),
                           ("Toplantı Salonu", "meeting"), ("Depo", "laundry")):
            self.assertEqual(ai.room_type(name), kind, name)

    def check_layout(self, plan):
        b = Building(plan)
        for level in range(b.floors):
            pieces = ai.furniture(b, level)
            self.assertTrue(pieces)
            for room in b.rooms_of(level):
                fit = ai.RoomFit(b, level, room)
                mine = [p for p in pieces if p.room == room["name"]]
                for i, p in enumerate(mine):
                    self.assertTrue(ai._within(p.rect, fit.box, 0.05), (room["name"], p.name))
                    for z in fit.blocked:                                  # never in a door swing or the stairs
                        self.assertFalse(overlap(p.rect, z), (room["name"], p.name, "kapı/merdiven"))
                    for q in mine[i + 1:]:
                        self.assertFalse(overlap(p.rect, q.rect), (room["name"], p.name, q.name))
                    if p.height > 1.5 and p.side:                          # tall pieces never cover a window
                        a, e = (p.rect[0], p.rect[2]) if p.side in ("S", "N") else (p.rect[1], p.rect[3])
                        self.assertTrue(fit.window_free(p.side, a, e), (room["name"], p.name, "pencere"))
        return b

    def test_sample_and_l_house_layouts_are_clean(self):
        b = self.check_layout(copy.deepcopy(architect.SAMPLE))
        kinds = {p.kind for lv in range(b.floors) for p in ai.furniture(b, lv)}
        for k in ("bed", "wardrobe", "sofa", "tv", "counter", "wc", "basin", "table"):
            self.assertIn(k, kinds)
        b = self.check_layout(L_PLAN)
        names = {p.kind for p in ai.furniture(b, 0) if p.room == "Banyo"}
        self.assertTrue({"wc", "basin"} <= names and ({"bath"} & names or {"shower"} & names))

    def test_architect_places_or_removes_furniture(self):
        plan = dict(copy.deepcopy(architect.SAMPLE), furniture={"Salon": [{"item": "sofa", "rect": [-6, -4, -3.6, -3.1]}]})
        salon = [p for p in ai.furniture(Building(plan), 0) if p.room == "Salon"]
        self.assertEqual([(p.kind, p.rect) for p in salon], [("sofa", (-6.0, -4.0, -3.6, -3.1))])
        self.assertEqual(ai.furniture(Building(dict(plan, furniture=False)), 0), [])


class GivenFurniture(unittest.TestCase):
    """The user's report of 14.12.2026 19:58: 'add furniture' made the model place pieces itself, without a
    wall side — services() then failed with KeyError ''."""

    def test_pieces_without_a_side_find_their_wall_and_turkish_names_work(self):
        plan = copy.deepcopy(architect.SAMPLE)
        plan["furniture"] = {
            "Mutfak": [{"item": "Tezgah", "rect": [1.56, -4.69, 6.69, -4.09]},          # against the south wall
                       {"item": "yemek masası", "rect": [3.0, -2.0, 4.2, -1.2]}],        # free-standing
            "Salon": [{"name": "Köşe koltuk", "rect": [-6.6, -0.3, -4.2, 0.44], "side": "arka"}]}
        b = Building(plan)
        pieces = {p.name: p for p in ai.furniture(b, 0)}
        self.assertEqual(pieces["Tezgah"].kind, "counter")
        self.assertEqual(pieces["Tezgah"].side, "S")
        self.assertEqual(pieces["Yemek masası"].side, "")
        self.assertEqual(pieces["Köşe koltuk"].kind, "sofa")
        self.assertEqual(pieces["Köşe koltuk"].side, "N")
        sv = ai.services(b, 0)                                              # the call that failed
        self.assertTrue(any(l["room"] == "Mutfak" for l in sv["lights"]))
        for d in ad.drawing_set(plan):
            pass                                                              # every plan draws them
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(ax.verify(ax.write_ifc(plan, Path(tmp) / "m.ifc"))[0])


class Services(unittest.TestCase):
    def test_switches_lights_sockets_and_panels(self):
        b = Building(copy.deepcopy(architect.SAMPLE))
        for level in range(b.floors):
            sv = ai.services(b, level)
            for room in b.rooms_of(level):
                fit = ai.RoomFit(b, level, room)
                lights = [l for l in sv["lights"] if l["room"] == room["name"]]
                self.assertTrue(lights, room["name"])
                if any(d["kind"] in ("door", "entrance") for d in fit.doors):
                    sw = [s for s in sv["switches"] if s["room"] == room["name"]]
                    self.assertTrue(sw, room["name"])
                    x0, y0, x1, y1 = fit.box
                    for s in sw:
                        self.assertTrue(x0 - 0.35 <= s["at"][0] <= x1 + 0.35 and y0 - 0.35 <= s["at"][1] <= y1 + 0.35)
            self.assertIsNotNone(sv["panel"])
            self.assertNotIn(ai.room_type(sv["panel"]["room"]), ai.WET)
            for name, what in sv["circuits"]:
                if name.startswith("L"):
                    self.assertLessEqual(int(what.split("—")[1].split()[0]), 10)
        sv = ai.services(b, 0)
        kitchen = {o["kind"] for o in sv["outlets"] if o["room"] == "Mutfak"}
        self.assertTrue({"tezgah", "ocak", "bulasik"} <= kitchen)
        self.assertTrue(any(l["kind"] == "ceiling_ip" for l in sv["lights"] if l["room"] == "WC"))

    def test_drawing_set_and_models_carry_the_interiors(self):
        titles = [d.title for d in ad.drawing_set(copy.deepcopy(architect.SAMPLE))]
        for t in ("ZEMİN KAT MOBİLYA YERLEŞİM PLANI", "1. KAT TAVAN PLANI", "1. KAT ELEKTRİK VE AYDINLATMA PLANI"):
            self.assertIn(t, titles)
        bare = [d.title for d in ad.drawing_set(dict(copy.deepcopy(architect.SAMPLE), services=False))]
        self.assertFalse([t for t in bare if "TAVAN" in t or "ELEKTRİK" in t or "MOBİLYA" in t])
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            text = ax.write_ifc(copy.deepcopy(architect.SAMPLE), Path(tmp) / "m.ifc").read_text(encoding="utf-8")
            for entity in ("IFCFURNITURE(", "IFCSANITARYTERMINAL(", "IFCLIGHTFIXTURE(", "IFCOUTLET(",
                           "IFCSWITCHINGDEVICE(", "IFCELECTRICDISTRIBUTIONBOARD("):
                self.assertIn("=" + entity, text)
            self.assertTrue(ax.verify(Path(tmp) / "m.ifc")[0])


if __name__ == "__main__":
    unittest.main()
