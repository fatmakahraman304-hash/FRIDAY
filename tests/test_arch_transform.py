"""Turning, mirroring and facing a building is exact: in 25 buildings every wall, door, window,
room, tread and roof height of the turned plan is the original one moved — compared through the same Building all
drawings and the Blender model are made from."""
import math
import unittest
from unittest import mock

from plugins import _arch_transform as tr
from plugins import _blender_brain as brain
from core import arch_interior as ai
from plugins._arch_layout import Building, PlanMap
from tests.arch_scenarios import scenarios

MOVES = [tr.Move("turn", 90), tr.Move("turn", 180), tr.Move("turn", 270), tr.Move("mirror_x"), tr.Move("mirror_y")]


def seg(a, b):
    return tuple(sorted(((round(a[0], 2) + 0.0, round(a[1], 2) + 0.0), (round(b[0], 2) + 0.0, round(b[1], 2) + 0.0))))


def parts(b, f=lambda x, y: (x, y)):
    """Everything with a place, mapped by f."""
    out = {"duvar": [], "açıklık": [], "oda": [], "basamak": [], "mobilya": [], "tesisat": []}
    for lv in b.levels:
        for w in lv.walls:
            out["duvar"].append((lv.level, w.t, seg(f(*w.a), f(*w.b))))
            for o in w.openings:
                p = f(*w.point(o.u))
                out["açıklık"].append((lv.level, o.kind, round(o.width, 3), round(o.bottom, 3), round(o.height, 3),
                                       round(p[0], 2) + 0.0, round(p[1], 2) + 0.0))
        box = lambda r: tuple(v + 0.0 for p in (map(min, *q) if k == 0 else map(max, *q)  # noqa: E731
                                                for q in [[f(r[0], r[1]), f(r[2], r[3])]] for k in (0, 1)) for v in p)
        for r in lv.rooms:
            out["oda"].append((lv.level, r["name"], *box(r["rect"])))
        pieces = ai.furniture(b, lv.level)
        for p in pieces:
            out["mobilya"].append((lv.level, p.kind, p.room, *box(p.rect)))
        sv = ai.services(b, lv.level, pieces)
        for kind in ("lights", "switches", "outlets"):
            for it in sv[kind]:
                at = it["at"]
                out["tesisat"].append((lv.level, kind, str(it.get("kind")), str(it.get("circuit")), *(box(at) if len(at) == 4 else f(*at))))
    st = b.stair()
    if st:
        for start, d, l0, l1, z, n, g in st["flights"]:
            for i in range(n):
                run = start + d * g * (i + 0.5)
                lane = (l0 + l1) / 2
                p = f(lane, run) if st["along_y"] else f(run, lane)
                out["basamak"].append((round(z + (i + 1) * st["riser"], 3), round(p[0], 2) + 0.0, round(p[1], 2) + 0.0))
    return {k: sorted(v, key=repr) for k, v in out.items()}


class Exact(unittest.TestCase):
    maxDiff = 1500

    def close(self, a, b, what):
        """Equal lists of places, 1 cm apart at most (rounding)."""
        self.assertEqual(len(a), len(b), what)

        def flat(t):
            for v in t:
                if isinstance(v, tuple):
                    yield from flat(v)
                else:
                    yield v
        left = list(b)
        for item in a:
            fa = list(flat(item))
            hit = next((x for x in left if all((abs(p - q) <= 0.011 if isinstance(p, float) else p == q)
                                               for p, q in zip(fa, flat(x)))), None)
            self.assertIsNotNone(hit, f"{what}: {item} yok")
            left.remove(hit)

    def test_every_part_of_25_buildings_moves_exactly(self):
        plans = scenarios()
        self.assertEqual(len(plans), 25)
        for name, plan in plans.items():
            old = Building(plan)
            for move in MOVES:
                with self.subTest(name, move=move.say()):
                    new = Building(tr.apply(plan, move))
                    f = PlanMap(move.kind, tr._centre(plan), move.angle / 90).p
                    want, got = parts(old, f), parts(new)
                    for what in want:
                        self.close(want[what], got[what], what)
                    self.assertAlmostEqual(new.ridge_height(), old.ridge_height(), 6)
                    box = [f(old.x0, old.y0), f(old.x1, old.y1)]
                    self.assertAlmostEqual(new.x0, min(p[0] for p in box), 2)
                    for i in range(9):                          # the roof over the same spot is as high as before
                        for j in range(9):
                            x = old.x0 + (old.x1 - old.x0) * (i + 0.37) / 9
                            y = old.y0 + (old.y1 - old.y0) * (j + 0.41) / 9
                            a, b = old.roof_z(x, y), new.roof_z(*f(x, y))
                            self.assertEqual(a is None, b is None)
                            if a is not None:
                                self.assertAlmostEqual(a, b, 2)

    def test_there_and_back_is_the_same_plan(self):
        for name, plan in scenarios().items():
            four = plan
            for _ in range(4):
                four = tr.apply(four, tr.Move("turn", 90))
            twice = tr.apply(tr.apply(plan, tr.Move("mirror_x")), tr.Move("mirror_x"))
            for again in (four, twice):
                with self.subTest(name):
                    a, b = parts(Building(plan)), parts(Building(again))
                    for what in a:
                        self.close(a[what], b[what], what)

    def test_outdoors_moves_too(self):
        plan = scenarios()["havuz ve bahçe"]
        for move in MOVES:
            new, m = tr.apply(plan, move), PlanMap(move.kind, tr._centre(plan), move.angle / 90)
            with self.subTest(move.say()):
                self.assertEqual(new["pool"]["rect"], m.rect(plan["pool"]["rect"]))
                self.assertEqual(new["pool"]["infinity"], m.side("front"))
                self.assertEqual(new["landscape"]["trees"][0], [*m.p(-9, 2), 6])
                self.assertEqual(brain.check_plan(new), brain.check_plan(plan))

    def test_louvers_stay_on_the_same_end_when_mirrored(self):
        plan = scenarios()["modern villa"]
        self.assertEqual(tr.apply(plan, tr.Move("mirror_x"))["modern"]["louvers"][0]["span"], [0.02, 0.38])
        self.assertEqual(tr.apply(plan, tr.Move("turn", 90))["modern"]["louvers"][0], {**plan["modern"]["louvers"][0], "sides": ["right"]})

    def test_any_angle_turns_the_parcel_the_other_way(self):
        plan = scenarios()["arsalı"]
        new = tr.apply(plan, tr.Move("turn", 30))
        self.assertEqual({k: v for k, v in new.items() if k != "site"}, {k: v for k, v in plan.items() if k != "site"})
        old_b, new_b = Building(plan), Building(new)
        self.assertEqual(new["site"]["north"], 30)
        self.assertEqual(new_b.site["road"], old_b.site["road"])
        self.assertEqual(new_b.site["setbacks"], old_b.site["setbacks"])
        # distances from every building corner to every parcel corner, as if the building had turned +30°
        c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
        for x, y in old_b.polys[0]:
            for (bx, by), (nx, ny) in zip(old_b.site["boundary"], new_b.site["boundary"]):
                self.assertAlmostEqual(math.dist((x * c - y * s, x * s + y * c), (bx, by)), math.dist((x, y), (nx, ny)), 2)


    def test_doors_keep_their_hinges(self):
        """The leaf every plan draws: hinge and tip of each door in the moved place."""
        from core import arch_drawings as ad

        class Pen:
            def __init__(self):
                self.lines = []

            def line(self, a, b, *_):
                self.lines.append((*a, *b))

            def arc(self, *_a, **_k):
                pass

        def leaves(b, f=lambda x, y: (x, y)):
            pen = Pen()
            for lv in b.levels:
                for w in lv.walls:
                    for o in w.openings:
                        if o.kind != "window":
                            ad._door(pen, w, o, inward=-1 if w.side else 1)
            return [(*f(*ln[:2]), *f(*ln[2:])) for ln in pen.lines]
        for name, plan in scenarios().items():
            for move in MOVES:
                with self.subTest(name, move=move.say()):
                    f = PlanMap(move.kind, tr._centre(plan), move.angle / 90).p
                    # a wide double leaf is the same drawing either way round: compare without order
                    self.close(leaves(Building(plan), f), leaves(Building(tr.apply(plan, move))), "kapı kanadı")

    def test_a_square_stair_turns(self):
        plan = scenarios()["iki kat beşik"]
        plan["stairs"] = {"rect": [2.6, 0.5, 5.6, 3.5], "type": "u"}
        new = tr.apply(plan, tr.Move("turn", 90))
        self.assertNotEqual(Building(plan).stair()["along_y"], Building(new).stair()["along_y"])


class Words(unittest.TestCase):
    PLAN = {"entrance": {"side": "front"}, "site": {"north": 0, "road": "left"},
            "rooms": [{"name": "Salon", "rect": [-5.75, -4, -1, 4.25]}], "width": 12, "depth": 9, "floors": 1}

    def move(self, text, plan=None):
        return tr.parse(text, plan or self.PLAN)

    def test_understood(self):
        for text, kind, angle in (
                ("planı 90 derece döndür", "turn", 90), ("evi doksan derece sağa döndür", "turn", 270),
                ("binayı 180 derece çevir", "turn", 180), ("planı saat yönünde 45 derece döndür", "turn", 315),
                ("villayı kırk beş derece döndür", "turn", 45), ("evi yüz seksen derece döndür", "turn", 180),
                ("planı aynala", "mirror_x", 0), ("aynala", "mirror_x", 0), ("PLANI AYNALA", "mirror_x", 0),
                ("planı dikey aynala", "mirror_y", 0), ("planın simetriğini al", "mirror_x", 0),
                ("girişi güneye çevir", "turn", 0), ("girişi doğuya çevir", "turn", 90), ("girişi yola çevir", "turn", 270),
                ("giriş kuzeye baksın", "turn", 180), ("salonu güneye çevir", "turn", 90), ("evi döndür", "turn", 90)):
            with self.subTest(text):
                m, rest = self.move(text)
                self.assertIsNotNone(m)
                self.assertEqual((m.kind, m.angle % 360, rest), (kind, angle, ""))

    def test_other_wishes_are_left_to_the_editor(self):
        for text in ("balkonu kaldır", "kapıyı sağa al", "havuzu sola al", "merdiveni döndür", "salonu büyüt", "pencereleri güneye al",
                     "bir kat ekle", "çatıyı düz yap", "koltuğu 90 derece döndür", "kamerayı döndür", "balkonu güneye çevir",
                     "mutfağı aynala"):
            with self.subTest(text):
                m, rest = self.move(text)
                self.assertIsNone(m)
                self.assertEqual(rest, text)

    def test_two_wishes_in_one_sentence(self):
        m, rest = self.move("planı aynala, balkonu kaldır")
        self.assertEqual(m.kind, "mirror_x")
        self.assertIn("balkonu kaldır", rest)
        self.assertNotIn("aynala", rest)

    def test_north_of_the_site_counts(self):
        m, _ = self.move("girişi güneye çevir", {**self.PLAN, "site": {"north": 180}})
        self.assertEqual(m.angle % 360, 180)


class Editing(unittest.TestCase):
    def test_turning_asks_no_model(self):
        plan = scenarios()["iki kat beşik"]
        with mock.patch("core.gemini.as_json", side_effect=AssertionError("a model was asked")):
            new = brain.edit_plan(plan, "planı 90 derece döndür")
        self.assertEqual((new["width"], new["depth"]), (9, 12))
        self.assertIn("90° saat yönünün tersine", new["notes"][-1])

    def test_a_turn_that_breaks_the_setbacks_changes_nothing(self):
        plan = scenarios()["arsalı"]
        plan.update(width=20, depth=8)
        plan["rooms"] = [{"name": "Salon", "rect": [-9.75, -3.75, 9.75, 3.75]}]
        plan["floors"] = 1
        plan.pop("stairs")
        plan["site"]["boundary"] = [[-14, -10], [14, -10], [14, 8], [-14, 8]]
        if brain.check_plan(plan):
            self.skipTest("scenario itself does not fit")
        with self.assertRaisesRegex(ValueError, "değiştirmedim"):
            brain.edit_plan(plan, "planı 90 derece döndür")

    def test_only_the_balcony_goes(self):
        """The model removes the balcony but also moves the pool, repaints and shrinks a room."""
        plan = scenarios()["balkonlu"]
        plan["pool"] = {"rect": [-4, -11, 3, -7.5], "depth": 1.4}
        import copy
        answer = copy.deepcopy(plan)
        answer.pop("balconies")
        answer["pool"]["rect"] = [-3, -11, 4, -7.5]
        answer["style"] = {"facade": "brick"}
        answer["rooms"][0]["rect"][2] -= 0.5
        answer["user_rules"] = ["Balkon olmasın"]
        with mock.patch("core.gemini.as_json", return_value=answer):
            new = brain.edit_plan(plan, "yalnız balkonu kaldır çünkü beğenmedim")
        self.assertEqual(tr.changed(plan, new), ["balconies", "user_rules"])

    def test_a_model_cannot_lose_how_it_was_turned(self):
        import copy
        plan = scenarios()["iki kat beşik"]
        plan["extras"] = [{"name": "Kulübe", "code": "pass"}]
        turned = tr.apply(plan, tr.Move("turn", 90))
        answer = copy.deepcopy(turned)
        answer.pop("turned")
        answer["extras"][0].pop("placed")
        answer["roof"] = {"type": "flat"}
        with mock.patch("core.gemini.as_json", return_value=answer):
            new = brain.edit_plan(turned, "çatıyı düz yap")
        self.assertEqual(tr.changed(turned, new), ["roof"])

    def test_a_wish_about_rooms_may_change_rooms(self):
        plan = scenarios()["iki kat beşik"]
        import copy
        answer = copy.deepcopy(plan)
        answer["rooms"][0]["rect"][2] += 0.5
        answer["rooms"][1]["rect"][0] += 0.5
        answer["roof"] = {"type": "flat"}
        with mock.patch("core.gemini.as_json", return_value=answer):
            new = brain.edit_plan(plan, "salonu biraz büyüt")
        self.assertEqual(tr.changed(plan, new), ["rooms"])

    def test_the_critic_does_not_rewrite_an_exact_edit(self):
        from pathlib import Path
        src = (Path(__file__).parent.parent / "plugins/blender_studio.py").read_text(encoding="utf-8")
        self.assertIn("rounds = 0 if exact else", src)


if __name__ == "__main__":
    unittest.main()
