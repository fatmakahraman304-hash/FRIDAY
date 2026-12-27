"""core/site_more.py against sums done by hand, and what the tool says when something is missing."""
import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

from core import site_more as sm
from plugins import site_tools as st

NODE = shutil.which("node")


def ask(**p):
    return st.run(p)


class More(unittest.TestCase):
    def test_ramp(self):
        self.assertEqual([(sm.ramp(h)["n"], round(sm.ramp(h)["run"], 3)) for h in (.15, .16, .5, .51, 1.0, 1.2)], [(12, 1.8), (14, 2.24), (14, 7.0), (16, 8.16), (16, 16.0), (20, 24.0)])
        r = sm.ramp(1.0)
        self.assertEqual((r["flights"], r["total"]), (2, 17.5))
        self.assertIn("1/14 (%7,1)", ask(action="ramp", rise=.45))
        self.assertIn("6,3 m rampa", ask(action="ramp", rise=45))                    # 45 can only be centimetres
        self.assertIn("sığmaz", ask(action="ramp", rise=.45, run=5))
        self.assertIn("Kot farkı", ask(action="ramp"))

    @unittest.skipUnless(NODE, "node not installed")
    def test_the_phone_gives_the_same_ramp(self):
        r = subprocess.run([NODE, "-e", "const s=require(process.argv[1]);console.log(JSON.stringify([.1,.15,.3,.5,.8,1,1.6].map(h=>s.ramp(h))))", str(Path(__file__).resolve().parents[1] / "web/site.js")],
                           capture_output=True, text=True, timeout=30)
        for h, got in zip((.1, .15, .3, .5, .8, 1, 1.6), json.loads(r.stdout), strict=True):
            for k, v in got.items():
                self.assertAlmostEqual(v, sm.ramp(h)[k], places=9)

    def test_parking(self):
        self.assertEqual(sm.parking([(4, 70), (3, 79)])[0], 3)                       # 7 small ones together: 7/3
        self.assertEqual(sm.parking([(5, 95), (2, 140), (1, 220)])[0], 3 + 2 + 2)
        self.assertEqual(sm.parking([(1, 80), (1, 120), (1, 180)])[0], 1 + 1 + 2)
        self.assertIn("En az 5 otopark", ask(action="parking", flats="6x95, 2 adet 140"))
        self.assertIn("Kaç daire", ask(action="parking", flats="çok"))

    def test_insulation(self):
        layers = [(2, 1.0), (19, .45), (5, .036)]
        by_hand = 1 / (.17 + .02 + .19 / .45 + .05 / .036)
        self.assertAlmostEqual(sm.u_value(layers), by_hand)
        more = sm.needed(layers, .036, .3)
        self.assertAlmostEqual(sm.u_value([*layers, (more, .036)]), .3)
        self.assertEqual(sm.needed(layers, .036, .9), 0)
        said = ask(action="insulation", layers="sıva 2, tuğla 19, eps 50 mm", target_u=.3)
        self.assertIn(f"U = {st.tr(by_hand)}", said)
        self.assertIn(f"{math.ceil(more)} cm daha eps", said)
        self.assertIn("bilmiyorum", ask(action="insulation", layers="sıva 2, vibranyum 5"))
        self.assertEqual(sm.conductivity("karbonlu EPS levha")[1], .032)

    def test_roof(self):
        r = sm.roof(8, 12, 33)
        self.assertAlmostEqual(r["height"], 1.32)
        self.assertAlmostEqual(r["area"], 96 * math.hypot(1, .33))
        h = sm.roof(8, 12, 50, .5, True)
        self.assertAlmostEqual(h["ridge"], 4)
        self.assertAlmostEqual(h["area"], 9 * 13 * math.hypot(1, .5))                # equal slopes: the same area as a gable
        self.assertIn("Kırma çatı", ask(action="roof", width=8, length=12, percent=40, hipped=True))

    def test_daylight_and_pool(self):
        self.assertIn("1/10): ışık sınırda", ask(action="daylight", area=20, glass=2))
        self.assertIn("arkası karanlık", ask(action="daylight", area=20, glass=3, depth=7, head=2.2))
        r = sm.pool(4, 8, 1.2, 1.8)
        self.assertAlmostEqual(r["m3"], 48)
        self.assertAlmostEqual(r["tiles"], 2 * 8 * 1.5 + 4 * 1.2 + 4 * 1.8 + 4 * math.hypot(8, .6))
        self.assertIn("48 m³", ask(action="pool", width=4, length=8, shallow=1.2, deep=1.8))


if __name__ == "__main__":
    unittest.main()
