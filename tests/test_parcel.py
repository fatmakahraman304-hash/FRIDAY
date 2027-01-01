"""The parcel is what the assignment writes: every figure read, none invented, and a model's misreading put right."""
import copy
import json
import unittest
from unittest import mock

from core import parcel
from plugins import architect


def sb(front, side, back):
    return {"front": front, "side": side, "back": back}


SAID = {
    "Arsa 24 m x 26 m. Çekme: ön 5 m, yan ve arka 3 m. TAKS 0,30, KAKS 0,60.": {"width": 24, "depth": 26, "setbacks": sb(5, 3, 3), "taks": .3, "kaks": .6},
    "Parsel 20 x 30 m. Ön çekme 5 m, yan çekme 3 m, TAKS 0.30, KAKS 0.60. İki katlı konut.": {"width": 20, "depth": 30, "setbacks": {"front": 5, "side": 3}, "taks": .3, "kaks": .6},
    "20'ye 30 arsaya villa": {"width": 20, "depth": 30}, "yirmi metreye otuz metre bir arsam var": {"width": 20, "depth": 30}, "arsa yirmiye otuz": {"width": 20, "depth": 30},
    "Arsanın eni 18 m, boyu 25 m": {"width": 18, "depth": 25}, "Parsel cephesi 22 m, derinliği 35 m": {"width": 22, "depth": 35}, "Arsa 1250 cm x 2000 cm": {"width": 12.5, "depth": 20},
    "600 m² arsa üzerine": {"area": 600}, "1.250 m2 parsel": {"area": 1250}, "2 dönüm arazi": {"area": 2000}, "kenarı 25 m olan kare arsa": {"width": 25, "depth": 25},
    "Salon 5x6 m, mutfak 3x4 m olsun": {}, "Salon 5x6 m olacak. Arsa 20x30 m.": {"width": 20, "depth": 30}, "Zemin kat 10x12 m, parsel 20x30 m": {"width": 20, "depth": 30}, "Bina 10x12 m olsun, arsaya sığsın": {},
    "Taban Alanı Kat Sayısı (TAKS): 0,40 Kat Alanı Kat Sayısı (KAKS): 1,20": {"taks": .4, "kaks": 1.2}, "TAKS: %30, emsal 1.5": {"taks": .3, "kaks": 1.5}, "TAKS 30 KAKS 60": {"taks": .3, "kaks": .6},
    "E=1.50 Yençok=12.50": {"kaks": 1.5, "max_height": 12.5}, "E: 0,60 Hmax=6.50": {"kaks": .6, "max_height": 6.5}, "Yençok: 3 kat": {"max_floors": 3}, "Bina yüksekliği en fazla 12.50 m": {"max_height": 12.5},
    "ön bahçe mesafesi en az 5 m, yan bahçe mesafeleri 3'er metre, arka bahçe 4 m": {"setbacks": sb(5, 3, 4)}, "Çekme mesafeleri önden 5, yanlardan 3, arkadan 4 metre": {"setbacks": sb(5, 3, 4)},
    "yoldan 5 m, komşu parsellerden 3 m çekilecek": {"setbacks": {"front": 5, "side": 3}}, "çekme mesafeleri 5/3/4": {"setbacks": sb(5, 3, 4)}, "her yönden 3 m çekme": {"setbacks": sb(3, 3, 3)},
    "önden beş yandan üç metre çekilsin": {"setbacks": {"front": 5, "side": 3}}, "on cekme 5 m yan cekme 3 m arka cekme 3 m": {"setbacks": sb(5, 3, 3)}, "2 katı geçmeyecek": {"max_floors": 2},
    "ayrık nizam 3 kat": {"max_floors": 3}, "imar izni Z+2": {"max_floors": 3}, "zemin+1 bir ev istiyorum": {}, "iki katlı bir ev": {}, "A-3/0,30/0,90": {"max_floors": 3, "taks": .3, "kaks": .9},
    "Ada 112 Parsel 7, 20x25 m arsa": {"name": "Ada 112 Parsel 7", "width": 20, "depth": 25}, "Arsa 20x30 m, yol güneyde": {"width": 20, "depth": 30, "road_side": "guney"}, "yola cephesi batı": {"road_side": "bati"},
    "Arsanın ön cephesi 20 m, derinliği 30 m; ön çekme 5 m": {"width": 20, "depth": 30, "setbacks": {"front": 5}}, "Tavan yüksekliği 3 m, salon 40 m²": {}, "arka bahçede havuz olsun 4x8 m": {}, "": {},
    "15 metreye 22 metre parsel, taks yüzde kırk": {"width": 15, "depth": 22, "taks": .4},
}


class Reading(unittest.TestCase):
    def test_as_people_write_it(self):
        for said, want in SAID.items():
            with self.subTest(said):
                self.assertEqual(parcel.read(said), want)

    def test_odd_input(self):
        for text in (None, 5, "x" * 200_000, "arsa " * 20_000, "20x30 " * 20_000, "ön " * 20_000, "arsa 0x0 m", "TAKS , KAKS :"):
            self.assertIsInstance(parcel.read(text), dict)


class Applied(unittest.TestCase):
    def test_a_misread_figure_is_put_right_and_said(self):
        plan = {"site": {"boundary": [[-10, -15], [10, -15], [10, 15], [-10, 15]], "taks": .4, "setbacks": {"front": 5, "side": 3, "back": 3}, "road": "front"}}
        notes = parcel.apply(plan, "Parsel 24 x 30 m, TAKS 0,30, ön çekme 7 m, yol güneyde")
        self.assertEqual(plan["site"]["boundary"], [[-12, -15], [12, -15], [12, 15], [-12, 15]])
        self.assertEqual((plan["site"]["taks"], plan["site"]["setbacks"], plan["site"]["north"]), (.3, {"front": 7, "side": 3, "back": 3}, 0))
        self.assertIn("TAKS 0,3 (okunan 0.4 düzeltildi)", notes)
        self.assertEqual(parcel.apply(plan, "Parsel 24 x 30 m, TAKS 0,30"), [])

    def test_a_parcel_drawn_another_way_round_or_crooked_is_left(self):
        for boundary in ([[0, 0], [30, 0], [30, 24], [0, 24]], [[0, 0], [24, 0], [24, 20], [12, 30], [0, 25]]):
            plan = {"site": {"boundary": copy.deepcopy(boundary)}}
            parcel.apply(plan, "Parsel 24 x 30 m")
            self.assertEqual(plan["site"]["boundary"], boundary)

    def test_the_figure_before_its_word(self):
        self.assertEqual(parcel.read("18 metre cepheli, 30 metre derinliğinde arsa"), {"width": 18.0, "depth": 30.0})
        self.assertEqual(parcel.read("8 m genişliğinde 12 m uzunluğunda bir ev"), {})

    def test_no_sides_are_invented(self):
        plan = {}
        self.assertIn("eni ve boyu yazmıyor", parcel.apply(plan, "600 m² arsa, TAKS 0,30")[-1])
        self.assertNotIn("boundary", plan["site"])
        self.assertIsNone(architect.site_from_text("600 m² arsa"))

    def test_the_words_win_over_the_model(self):
        """The model reads TAKS 0,40 and a 10 m parcel out of a text that says otherwise."""
        plan = dict(copy.deepcopy(architect.SAMPLE), site={"boundary": [[-5, -5], [5, -5], [5, 5], [-5, 5]], "taks": .9})
        reply = {"plan": plan, "read": "10 x 10 m arsada, TAKS 0,90 olan ev", "assumptions": []}
        with mock.patch("core.gemini.as_json", return_value=reply):
            got = architect.plan_from_material(["MATERIAL (odev.txt):\nArsa 40 m x 50 m, TAKS 0,35, çekme ön 5 yan 3 arka 3 m."], "TAKS 0,30 olsun")
        site = got["site"]
        self.assertEqual((site["taks"], site["setbacks"]), (.3, sb(5, 3, 3)))
        self.assertEqual(max(p[0] for p in site["boundary"]) - min(p[0] for p in site["boundary"]), 40)
        self.assertIn("yazıldığı gibi", json.dumps(got["notes"], ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
