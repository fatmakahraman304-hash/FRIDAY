"""Everyday changes to a building by arithmetic (plugins/_arch_simple.py): exact, and possible when no free brain answers (31.12.2026)."""
import unittest
from unittest import mock

from core import verify
from plugins import _arch_simple as simple
from plugins import _arch_templates as ready
from plugins import _blender_brain as brain

VILLA = "3+1 iki katlı modern villa çiz, 12x10 metre, arkada havuz"


def rect(plan, name, level="0"):
    rooms = plan["rooms"] if level == "0" else plan["floor_rooms"][level]
    return next(r["rect"] for r in rooms if r["name"] == name)


class Pool(unittest.TestCase):
    def test_where_the_words_want_it(self):
        for said, want in {"arkada havuz olsun": "back", "havuzlu villa": None, "ön bahçede havuz": "front", "havuz sağ tarafta": "right", "evin solunda havuz": "left", "on metrelik havuz": None,
                           "arkada garaj, önde havuz": "front", "havuzu arkaya al": "back", "arka cephede balkon, havuz yok": None, "sağlam bir havuz": None}.items():
            with self.subTest(said):
                self.assertEqual(simple.pool_side(said), want)

    def test_the_plan_made_from_words_puts_it_there(self):
        """"Arkada havuz" was drawn in front of the house."""
        for word, side in (("arkada", "back"), ("önde", "front"), ("sağda", "right"), ("solda", "left")):
            with self.subTest(word):
                plan = ready.fallback_plan(f"3+1 iki katlı modern villa çiz, 12x10 metre, {word} havuz")
                self.assertEqual(simple.where_pool(plan), side)
                self.assertEqual(brain.check_plan(plan), [])
                self.assertFalse([p for p in verify.request_problems(f"{word} havuz", plan) if "havuz" in p])

    def test_a_models_plan_is_held_against_the_words(self):
        plan = ready.fallback_plan(VILLA)
        self.assertIn("havuz ön tarafta istendi, planda arka tarafta", verify.request_problems("önde havuzlu villa çiz", plan))

    def test_moved_added_removed(self):
        plan = ready.fallback_plan(VILLA)
        moved = simple.wish("havuzu sağa al", plan)
        self.assertEqual(simple.where_pool(moved), "right")
        size = lambda p: sorted((abs(p["pool"]["rect"][2] - p["pool"]["rect"][0]), abs(p["pool"]["rect"][3] - p["pool"]["rect"][1])))      # noqa: E731
        self.assertEqual([round(v, 2) for v in size(moved)], [round(v, 2) for v in size(plan)])
        without = simple.wish("havuzu kaldır", plan)
        self.assertNotIn("pool", without)
        self.assertEqual({k: v for k, v in plan.items() if k != "pool"}, without)
        self.assertEqual(simple.where_pool(simple.wish("öne havuz ekle", without)), "front")
        with self.assertRaisesRegex(ValueError, "zaten arka"):
            simple.wish("havuzu arkaya al", plan)
        with self.assertRaisesRegex(ValueError, "balkon yok"):
            simple.wish("balkonu kaldır", plan)


class Rooms(unittest.TestCase):
    def setUp(self):
        self.plan = ready.fallback_plan(VILLA)

    def test_exactly_as_much_as_was_said(self):
        for said, name, level in (("mutfağı 3 m² küçült", "Mutfak", "0"), ("yatak odası 1'i 50 cm sağa doğru büyüt", "Yatak odası 1", "1"), ("salonu 5 metrekare büyüt", "Salon", "0"),
                                  ("banyoyu bir buçuk metre küçült", "Banyo", "1"), ("salonu 1 metre büyüt", "Salon", "0"), ("antreyi 20 cm genişlet", "Antre", "0")):
            with self.subTest(said):
                new = simple.wish(said, self.plan)
                self.assertNotEqual(rect(new, name, level), rect(self.plan, name, level))
                self.assertEqual(verify.edit_problems(said, self.plan, new), [])
                self.assertEqual(brain.check_plan(new), [])
                changed = {k for k in new if new[k] != self.plan.get(k)}
                self.assertLessEqual(changed, {"rooms", "floor_rooms", "notes", "entrance"})

    def test_the_front_door_does_not_end_in_the_wall(self):
        plan = ready.fallback_plan("3+1 iki katlı ev 10x9")
        new = simple.wish("salonu 50 cm büyüt", plan)
        a, _y, b, _z = rect(new, "Antre")
        x, half = new["entrance"]["x"], new["entrance"]["width"] / 2
        self.assertTrue(a <= x - half and x + half <= b, (a, x, b))
        self.assertIn("Giriş kapısı", new["notes"][-1])
        self.assertEqual(verify.edit_problems("salonu 50 cm büyüt", plan, new), [])

    def test_no_gap_and_no_overlap(self):
        whole = lambda p: sum((r["rect"][2] - r["rect"][0]) * (r["rect"][3] - r["rect"][1]) for r in p["rooms"])                             # noqa: E731
        for said in ("salonu 1 metre büyüt", "holü 1 metre büyüt", "wc'yi 1 m küçült"):
            with self.subTest(said):
                self.assertAlmostEqual(whole(simple.wish(said, self.plan)), whole(self.plan), places=3)

    def test_what_cannot_be_is_said_and_what_is_more_is_left_to_a_model(self):
        with self.assertRaisesRegex(ValueError, "Salon büyütülemiyor"):
            simple.wish("salonu 6 metre büyüt", self.plan)
        for said in ("salonu büyüt", "salonu 1 metre büyüt ve pergola ekle", "mutfağa ada tezgah koy", "salon ile mutfağı 1 m büyüt", "ön balkonu kaldır çünkü çirkin", "merdiveni 1 m sağa al"):
            with self.subTest(said):
                self.assertIsNone(simple.wish(said, self.plan))

    def test_no_brain_is_asked(self):
        with mock.patch("core.gemini.as_json", side_effect=AssertionError("asked")):
            new = brain.edit_plan(self.plan, "havuzu kaldır")
            self.assertNotIn("pool", new)
            self.assertNotEqual(brain.edit_plan(self.plan, "wc'yi 1 m küçült")["rooms"], self.plan["rooms"])
        with mock.patch("core.gemini.as_json", return_value=None), self.assertRaisesRegex(ValueError, "hiçbir beyin cevap vermedi"):
            brain.edit_plan(self.plan, "mutfağa ada tezgah koy")


class Light(unittest.TestCase):
    def test_every_living_room_and_bedroom_has_a_window(self):
        """The third bedroom of "120 metrekare 3+1 ev" stood between two windows and had none (31.12.2026)."""
        from plugins import architect
        for said in ("120 metrekare 3+1 ev", "2+1 tek katlı ev", "4+1 iki katlı villa 14x11", "kırma çatılı 3+1 iki katlı ev 11x9", "tripleks villa bodrumlu asansörlü", "U planlı iki katlı ev 3+1", "6x7 metre küçük ev"):
            with self.subTest(said), mock.patch("core.gemini.as_json", return_value=None):
                plan = architect._one_plan(said)
                self.assertEqual(brain.check_plan(plan), [])
                dark = [n for n in architect.check(plan) if "%0'i" in n and "Bodrum" not in n]
                self.assertEqual(dark, [])

    def test_three_bedrooms_in_ten_by_nine(self):
        """It was said not to fit, and the bathroom was 16 m²."""
        for said, beds in (("3+1 iki katlı ev 10x9", 3), ("3+1 dubleks 10x9 metre garajlı", 3), ("4+1 iki katlı ev 10x9", 4), ("2+1 iki katlı ev 10x9", 2)):
            with self.subTest(said):
                plan = dict(ready.fallback_plan(said), window_rule=3)
                self.assertNotIn("short_of", {k: v for k, v in plan.items() if v})
                rooms = [r["name"] for rs in (plan["rooms"], plan["floor_rooms"]["1"]) for r in rs]
                self.assertEqual(sum(("Yatak" in n or "Misafir" in n) for n in rooms), beds)
                self.assertEqual(brain.check_plan(plan), [])
                from plugins import architect
                self.assertFalse([n for n in architect.check(plan) if "penceresi yok" in n])

    def test_a_project_drawn_before_keeps_its_windows(self):
        from core import arch_drawings as ad
        old = dict(ready.fallback_plan("120 metrekare 3+1 ev"), window_rule=2)
        count = lambda p: sum(o.kind == "window" for _b, f in ad.Building(p).all_levels() for w in f.walls for o in w.openings)                        # noqa: E731
        self.assertEqual(count(dict(old, window_rule=3)), count(old) + 1)
        self.assertEqual(count(old), count(dict(old)))

    def test_a_wall_that_was_to_stay_blank_stays_blank(self):
        plan = dict(ready.fallback_plan("120 metrekare 3+1 ev"), window_rule=3)
        plan["windows"]["sides"] = ["front"]
        from core import arch_drawings as ad
        for _b, f in ad.Building(plan).all_levels():
            self.assertFalse([o for w in f.walls if w.side in ("back", "left", "right") for o in w.openings if o.kind == "window"])


if __name__ == "__main__":
    unittest.main()
