"""Inner doors, windows and lettering of a plan, as an architect would put them.

Every inner wall used to get one door in its middle: on the steps of the stair, on the corner where another wall
meets, from a bedroom into the kitchen; a window stood across the end of a wall; the room names were printed over
the stair. These tests hold the rules on the sample, on composed plans of many sizes and on turned buildings."""
import copy
import math
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_drawings as ad
from core import arch_exchange as ax
from core import verify
from plugins import _arch_templates as ready
from plugins import _arch_transform as tr
from plugins import _blender_brain as brain
from plugins import architect
from plugins._arch_layout import Building, doors_of

REQUESTS = ("villa", "tek katlı 3+1 ev", "6x8 metre küçük ev", "6x8 iki katlı ev", "12x9 metre dubleks ev 3 yatak odası", "üç katlı modern villa",
            "5 katlı apartman", "4 katlı 3+1 apartman balkonlu", "3 katlı ofis binası", "tek katlı kafe", "iki katlı restoran")


def plans():
    yield "örnek", copy.deepcopy(architect.SAMPLE)
    for q in REQUESTS:
        yield q, ready.fallback_plan(q)
    for use in ("ev", "ofis", "dükkan"):
        for floors in (1, 2, 3):
            for beds in (1, 3, 5):
                for w, d in ((7, 8), (9, 9), (11, 8), (13, 10), (18, 12)):
                    yield f"{use} {floors} kat {beds} oda {w}x{d}", ready.compose(w, d, floors, beds, use)


def inner_doors(b, level):
    return [(w, o) for w in b.levels[level].walls if not w.side for o in w.openings]


def zone(w, o, side, depth):
    pts = [w.point(o.u + s * o.width / 2, side * off) for s in (-1, 1) for off in (w.t / 2, w.t / 2 + depth)]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def hit(a, b, by=0.02):
    return a[0] < b[2] - by and b[0] < a[2] - by and a[1] < b[3] - by and b[1] < a[3] - by


class Rules(unittest.TestCase):
    def test_every_room_is_reached_and_no_door_stands_badly(self):
        for name, plan in plans():
            with self.subTest(name):
                self.assertEqual(brain.check_plan(plan), [])
                b = Building(plan)
                self.assertEqual(b.door_notes, [])
                for f in b.levels:
                    doors = inner_doors(b, f.level)
                    joined = {}
                    for w, o in doors:
                        a, c = o.rooms
                        joined.setdefault(a, set()).add(c)
                        joined.setdefault(c, set()).add(a)
                        # not on the corner where another wall meets, not on another door
                        for other in f.walls:
                            for end in (other.a, other.b):
                                if other is not w and not other.side and math.dist(w.point(w.u_of(end)), end) < 0.1 and 0.05 < w.u_of(end) < w.length - 0.05:
                                    self.assertGreaterEqual(abs(w.u_of(end) - o.u), o.width / 2 + 0.05, (f.level, o))
                        for q in w.openings:
                            self.assertTrue(q is o or abs(q.u - o.u) >= (q.width + o.width) / 2)
                        if b.stairs and o.leaf == "swing":
                            self.assertFalse(hit(zone(w, o, o.side, o.width), tuple(map(float, b.stairs))), (f.level, o))
                    seen, todo = set(), [f.rooms[0]["name"]] if len(f.rooms) > 1 else []
                    while todo:
                        r = todo.pop()
                        if r not in seen:
                            seen.add(r)
                            todo += joined.get(r, ())
                    if len(f.rooms) > 1 and not any("Daire" in r["name"] for r in f.rooms):
                        self.assertEqual(seen, {r["name"] for r in f.rooms})

    def test_two_flats_never_open_into_each_other_and_each_has_one_front_door(self):
        b = Building(ready.apartment(4, 2))
        pairs = [set(o.rooms) for _w, o in inner_doors(b, 1)]
        self.assertFalse([p for p in pairs if any("Daire A" in n for n in p) and any("Daire B" in n for n in p)])
        for flat in ("Daire A", "Daire B"):
            self.assertEqual(sum("Merdiven holü" in p and any(flat in n for n in p) for p in pairs), 1)

    def test_no_window_stands_across_the_end_of_an_inner_wall(self):
        for name, plan in plans():
            b = Building(plan)
            for f in b.levels:
                ends = [p for w in f.walls if not w.side for p in (w.a, w.b)]
                for w in (w for w in f.walls if w.side):
                    for o in (o for o in w.openings if o.kind == "window"):
                        self.assertGreaterEqual(o.width, 0.6, name)
                        for p in ends:
                            if math.dist(w.point(w.u_of(p)), p) <= w.t / 2 + 0.2:
                                self.assertGreaterEqual(abs(w.u_of(p) - o.u) + 1e-6, o.width / 2 + b.ti / 2, (name, f.level, w.side))

    def test_a_project_drawn_before_keeps_its_doors(self):
        old = copy.deepcopy(architect.SAMPLE)
        old.pop("door_rule")
        b = Building(old)
        for f in b.levels:
            for w in (w for w in f.walls if not w.side and w.length > 1.4):
                self.assertEqual([(o.u, o.width) for o in w.openings], [(w.length / 2, 0.9)])
        with mock.patch("core.gemini.as_json", return_value=dict(old, roof={"type": "flat"})):
            self.assertNotIn("door_rule", brain.edit_plan(old, "çatıyı düz yap"))
        self.assertEqual(brain.edit_plan(old, "WC kapısını 90 cm yap")["door_rule"], 2)

    def test_a_turned_building_keeps_every_door_and_window(self):
        plan = ready.fallback_plan("12x9 metre dubleks ev 3 yatak odası")
        moves = ([tr.Move("turn", 90.0)], [tr.Move("turn", 180.0)], [tr.Move("mirror_x")], [tr.Move("mirror_y"), tr.Move("turn", 90.0)])

        def marks(b, back=lambda x, y: (x, y)):
            out = []
            for f in b.levels:
                for w in f.walls:
                    for o in w.openings:
                        low, high = w.point(o.u - o.width / 2), w.point(o.u + o.width / 2)
                        hinge = back(*(high if o.flip else low)) if o.kind == "door" else back(*w.point(o.u))
                        tip = back(*w.point(o.u, o.side * 0.5)) if o.kind == "door" else (0, 0)
                        out.append((f.level, o.kind, o.leaf, round(o.width, 2), *(round(v, 2) + 0.0 for v in (*hinge, *tip))))
            return sorted(out)
        first = Building(plan)
        for move in moves:
            p = plan
            for m in move:
                p = tr.apply(p, m)
            b = Building(p)
            self.assertEqual(marks(b), marks(first, b.back), [m.kind for m in move])


class Words(unittest.TestCase):
    def door(self, text, plan=architect.SAMPLE):
        new = brain.edit_plan(copy.deepcopy(plan), text)
        return doors_of(plan), doors_of(new), new

    def test_the_door_said_is_the_door_drawn_and_no_model_is_asked(self):
        hol, wc = frozenset(("Hol", "WC")), frozenset(("Banyo", "Koridor"))
        with mock.patch("core.gemini.as_json", side_effect=AssertionError("a model was asked")):
            for text, key, want in (("WC kapısını 90 cm yap", (0, hol), ("swing", 0.9)), ("WC kapısını genişlet", (0, hol), ("swing", 1.0)),
                                    ("banyo kapısı sürgülü olsun", (1, wc), ("slide", 0.9)),
                                    ("salon ile antre arası açık geçiş olsun", (0, frozenset(("Salon", "Antre"))), ("none", 1.4)),
                                    ("yatak odası 1 ile yatak odası 2 arasına kapı ekle", (1, frozenset(("Yatak Odası 1", "Yatak Odası 2"))), ("swing", 0.9)),
                                    ("çalışma odası ile salon arasına çift kanatlı kapı koy", (0, frozenset(("Çalışma Odası", "Salon"))), ("double", 1.6))):
                before, after, new = self.door(text)
                self.assertEqual(after[key], want, text)
                self.assertEqual({k: v for k, v in before.items() if k != key}, {k: v for k, v in after.items() if k != key}, text)       # nothing else moved
                self.assertEqual(verify.edit_problems(text, architect.SAMPLE, new), [], text)
                self.assertEqual(new["rooms"], architect.SAMPLE["rooms"])
            before, after, new = self.door("WC kapısını kaldır")
            self.assertNotIn((0, hol), after)
            self.assertTrue(any("WC: kapısız kaldı" in n for n in architect.check(new)), architect.check(new))
            _b, again, _n = self.door("hol ile WC arasına kapı koy", new)
            self.assertIn((0, hol), again)

    def test_a_door_that_cannot_stand_is_refused_with_the_reason(self):
        with mock.patch("core.gemini.as_json", side_effect=AssertionError("a model was asked")):
            for text, why in (("salon ile WC arasına kapı koy", "ortak duvarları yok"), ("hol ile mutfak arasındaki kapıyı kaldır", "zaten kapı yok"),
                              ("yatak odası 3 kapısını 6 metre yap", "0.70 ile 4 m"), ("mutfak kapısı salona doğru açılsın", "Antre ile arasında")):
                with self.assertRaisesRegex(ValueError, why):
                    brain.edit_plan(copy.deepcopy(architect.SAMPLE), text)

    def test_other_wishes_are_left_to_the_model(self):
        for text in ("giriş kapısını genişlet", "mutfak kapısını kaldır, salonu büyüt", "mutfağı büyüt", "balkon kapısını sürgülü yap", "kapıları ahşap yap",
                     "salonu büyüt ve WC kapısını genişlet"):
            self.assertIsNone(tr.door_wish(text, architect.SAMPLE), text)

    def test_a_sliding_leaf_has_wall_to_slide_to(self):
        for text, level in (("WC kapısı sürgülü olsun", 0), ("yatak odası 3 kapısı sürgülü olsun", 1), ("mutfak kapısı sürgülü olsun", 0)):
            _b, _a, new = self.door(text)
            b = Building(new)
            w, o = next((w, o) for w, o in inner_doors(b, level) if o.leaf == "slide")
            to = o.u + (-1 if o.flip else 1) * o.width
            shared = [w.u_of(p) for q in b.levels[level].walls if q is not w for p in (q.a, q.b) if math.dist(w.point(w.u_of(p)), p) < 0.2] + [0, w.length]
            self.assertFalse([u for u in shared if abs(u - to) < o.width / 2 - 0.05], (text, to, shared))

    def test_the_side_said_is_the_side_drawn(self):
        def place(text):
            _b, _a, new = self.door(text)
            return next(w.point(o.u)[0] for w, o in inner_doors(Building(new), 1) if set(o.rooms) == {"Yatak Odası 1", "Koridor"})
        self.assertLess(place("yatak odası 1 kapısını sola al"), place("yatak odası 1 kapısını sağa al"))


class Sheets(unittest.TestCase):
    def test_room_names_stand_on_free_floor(self):
        for name, plan in plans():
            if name.count(" ") > 4 and "7x8" not in name:
                continue
            b = Building(plan)
            for f in b.levels:
                d = ad.floor_plan(b, f.level)
                busy = [z for z, _w in ad._in_the_way(b, f.level)]
                boxes = []
                for r in f.rooms:
                    x0, y0, x1, y1 = r["rect"]
                    words = {w for w in ad.upper(r["name"]).split()}
                    mine = [t for kind, _l, t in d.items if kind == "text" and set(t[1].split()) <= words and x0 <= t[0][0] <= x1 and y0 <= t[0][1] <= y1]
                    self.assertTrue(mine, (name, r["name"]))
                    for (x, y), s, h, *_ in mine:
                        box = (x - len(s) * h * 0.33, y - h * 0.5, x + len(s) * h * 0.33, y + h * 0.5)
                        self.assertTrue(x0 <= box[0] and box[2] <= x1 and y0 <= box[1] and box[3] <= y1, (name, r["name"]))
                        self.assertFalse([z for z in busy if hit(box, z, 0.05)], (name, f.level, r["name"]))
                        boxes.append(box)

    def test_the_back_does_not_show_the_front_balcony_and_the_section_cuts_a_flight(self):
        b = Building(architect.SAMPLE)
        self.assertTrue(any(layer == "BALKON" for _k, layer, _d in ad.elevation(b, "front").items))
        self.assertFalse(any(layer == "BALKON" for _k, layer, _d in ad.elevation(b, "back").items))
        self.assertTrue(any(layer == "BALKON" for _k, layer, _d in ad.elevation(b, "left").items))
        cut = ad.section_lines(b)["A"][0][1]
        self.assertTrue(any(f[2] + 0.2 < cut < f[3] - 0.2 for f in b.stair()["flights"]))
        steps = [d for k, layer, d in ad.section(b, "A").items if k == "poly" and layer == "MERDIVEN" and d[2] and len(d[0]) > 8]
        self.assertEqual(len(steps), 1)                          # one flight cut (filled), the other seen beyond

    def test_the_side_section_shows_the_side_it_looks_at(self):
        plan = dict(copy.deepcopy(architect.SAMPLE), windows=dict(architect.SAMPLE["windows"], sides=["left"]))
        seen = [d for _k, layer, d in ad.section(Building(plan), "B").items if layer == "GORUNUS"]
        self.assertTrue(seen)
        plan["windows"]["sides"] = ["right"]
        self.assertFalse([d for _k, layer, d in ad.section(Building(plan), "B").items if layer == "GORUNUS"])

    def test_level_marks_do_not_stand_on_each_other(self):
        d = ad.section(Building(architect.SAMPLE), "A")
        marks = sorted(t[0][1] for kind, layer, t in d.items if kind == "text" and layer == "OLCU" and t[3] == "right")
        self.assertGreaterEqual(min(b - a for a, b in zip(marks, marks[1:])), 0.3)

    def test_the_set_counts_its_sheets_and_says_its_printed_scale(self):
        small = [ad.floor_plan(Building(ready.fallback_plan("6x8 metre küçük ev")), 0)] * 3
        texts = []
        real = ad.render
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ad, "render", side_effect=lambda d, *a, **k: (texts.append((k["title_block"]["scale"], [t[1] for kind, _l, t in d.items if kind == "text" and "ÖLÇEK" in t[1]])), real(d, *a, **k))[1]):
            out = ad.write_pdf(small, Path(tmp) / "p.pdf", {"project": "x"})
            self.assertEqual(ax.verify(out), (True, "p.pdf: 3 sayfa"))
        for scale, said in texts:
            self.assertTrue(all(re.search(rf"ÖLÇEK {scale}\b", s) for s in said), (scale, said))

    def test_ifc_doors_say_how_they_open_and_a_passage_has_none(self):
        plan = brain.edit_plan(copy.deepcopy(architect.SAMPLE), "banyo kapısı sürgülü olsun")
        with tempfile.TemporaryDirectory() as tmp:
            text = ax.write_ifc(plan, Path(tmp) / "m.ifc", "x").read_text(encoding="utf-8")
        doors = [o for f in Building(plan).levels for w in f.walls for o in w.openings if o.kind != "window"]
        self.assertEqual(text.count("=IFCDOOR("), sum(o.leaf != "none" for o in doors))
        self.assertEqual(text.count("=IFCOPENINGELEMENT("), len(doors) + sum(o.kind == "window" for f in Building(plan).levels for w in f.walls for o in w.openings) + 1)
        own = [line for line in text.splitlines() if ".USERDEFINED." in line and "=IFCFURNITURE(" in line]
        self.assertTrue(own and all(re.search(r"'[^']*',\$,'[^']+',#", line) for line in own), own[:1])        # IFC4: a user-defined type carries its name
        self.assertEqual(text.count(".SLIDING_TO_"), 1)
        self.assertIn(".DOUBLE_DOOR_SINGLE_SWING.", text)
        self.assertTrue(".SINGLE_SWING_LEFT." in text and ".SINGLE_SWING_RIGHT." in text)

    def test_no_ceiling_light_hangs_over_the_open_stair(self):
        from core import arch_interior as ai
        for name, plan in plans():
            b = Building(plan)
            if not b.stairs or b.floors < 2:
                continue
            for f in b.levels:
                for lamp in ai.services(b, f.level)["lights"]:
                    if lamp["kind"] in ("spot", "ceiling", "pendant"):
                        x, y = lamp["at"]
                        x0, y0, x1, y1 = b.stairs
                        self.assertFalse(x0 < x < x1 and y0 < y < y1, (name, f.level, lamp))


class WithoutAModel(unittest.TestCase):
    def test_the_size_and_rooms_said_are_the_ones_composed(self):
        for text, w, d, floors, beds in (("6x8 metre küçük ev", 6, 8, 1, 1), ("12x9 metre dubleks ev 3 yatak odası", 12, 9, 2, 3), ("12'ye 10 metre 2+1 ev", 12, 10, 1, 2),
                                         ("15 metreye 11 metre iki katlı 4 yatak odalı ev", 15, 11, 2, 4)):
            p = ready.fallback_plan(text)
            rooms = [r["name"] for v in [p["rooms"]] + list((p.get("floor_rooms") or {}).values()) for r in v]
            self.assertEqual((p["width"], p["depth"], p["floors"]), (w, d, floors), text)
            self.assertEqual(sum("atak" in n or "Misafir" in n for n in rooms), beds, (text, rooms))
        self.assertIn("sığmadı", ready.said_of(ready.fallback_plan("6x8 iki katlı 5 yatak odalı ev")))

    def test_a_project_is_still_drawn_and_says_it_is_its_own(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(architect, "ROOT", Path(tmp)), mock.patch("core.gemini.as_json", return_value=None):
            folder, plan, files = architect.new_project("12x9 metre iki katlı 3+1 ev")
            self.assertEqual((plan["width"], plan["depth"], plan["floors"]), (12, 9, 2))
            self.assertIn("hiçbir model plan veremedi", architect._summary(folder, plan, files))
            with self.assertRaises(ValueError):
                architect.new_project("deniz kenarında ferah bir ev")            # nothing to compose it from: no invented house

    def test_a_new_plan_that_is_awkward_to_walk_is_looked_at_once_more(self):
        good = copy.deepcopy(architect.SAMPLE)
        bad = copy.deepcopy(good)
        bad["rooms"] = [{"name": "Salon", "rect": [-6.75, -4.75, 1.2, 0.5]}, {"name": "Mutfak", "rect": [1.2, -4.75, 6.75, 0.5]}, {"name": "Hol", "rect": [-6.75, 0.5, 4.0, 4.75]},
                        {"name": "Yatak Odası", "rect": [4.0, 0.5, 6.75, 4.75]}]
        bad["floor_rooms"]["1"] = [{"name": "Yatak Odası 1", "rect": [-6.75, -4.75, 0, 0.5]}, {"name": "Koridor", "rect": [-6.75, 0.5, 6.75, 4.75]}, {"name": "Banyo", "rect": [0, -4.75, 3, -2]},
                                   {"name": "Yatak Odası 2", "rect": [0, -2, 6.75, 0.5]}]
        self.assertTrue(brain.door_problems(bad))
        with mock.patch("core.gemini.as_json", side_effect=[bad, good]) as ask:
            self.assertEqual(brain.make_plan("iki katlı ev")["rooms"], good["rooms"])
            self.assertIn("içinden girilebiliyor", ask.call_args_list[1][0][0])
        with mock.patch("core.gemini.as_json", side_effect=[bad, None]):
            self.assertEqual(brain.make_plan("iki katlı ev")["rooms"], bad["rooms"])          # nothing better came: the first one stands


if __name__ == "__main__":
    unittest.main()
