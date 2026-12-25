"""The architect's sums: right against known values, honest about what is missing, and the same on the phone."""
import json
import shutil
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from plugins import site_tools as st

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


class Sums(unittest.TestCase):
    def test_stairs(self):
        r = st.stairs(3.0)
        self.assertEqual((r["risers"], round(r["riser"], 2), r["landing"]), (18, 16.67, False))
        self.assertTrue(r["easy"])
        self.assertEqual(st.stairs(3.5)["risers"], 20)                       # exactly 17.5 is allowed, not one more
        self.assertIn("sahanlık", st.run({"action": "stairs", "height": 3.6}))

    def test_zoning_and_quantities(self):
        self.assertEqual(st.zoning(600, 0.3, 0.75), {"ground": 180.0, "total": 450.0, "floors": 2.5})
        self.assertIn("kalan 90 m²", st.run({"action": "zoning", "plot": 600, "taks": 0.3, "kaks": 0.75}))
        self.assertEqual(st.pieces(100, 19, 13.5, 1, 0), 3449)               # 0,2 × 0,145 m per brick
        self.assertIn("15,75 m³", st.run({"action": "takeoff", "material": "beton", "area": 100, "thickness_cm": 15}))
        self.assertIn("4,2 m", st.run({"action": "scale", "scale": 50, "drawing_cm": 8.4}))
        self.assertIn("%8", st.run({"action": "slope", "rise": 0.6, "run": 7.5}))

    def test_what_is_missing_is_asked_not_guessed(self):
        for p, word in (({"action": "stairs"}, "Kat yüksekliği"), ({"action": "zoning", "plot": 500}, "TAKS"), ({"action": "takeoff", "area": 5}, "Ne sayayım"),
                        ({"action": "sun", "city": "Atlantis"}, "enlem"), ({"action": "stairs", "height": float("nan")}, "arasında"), ({}, "Hangi hesap")):
            self.assertIn(word, st.run(p))

    def test_sun_against_known_days(self):
        # Nicosia, 21 June 2026, UTC+3: noon height 90 − 35.185 + 23.44; sunrise 05:32, sunset 20:03 in the almanac
        zone = timezone(timedelta(hours=3))
        d = st.sun_day(35.185, 33.382, datetime(2026, 6, 21, tzinfo=zone))
        self.assertAlmostEqual(d["top"][0], 78.25, delta=0.15)
        self.assertLess(abs((d["rise"] - datetime(2026, 6, 21, 5, 32, tzinfo=zone)).total_seconds()), 420)
        self.assertLess(abs((d["set"] - datetime(2026, 6, 21, 20, 3, tzinfo=zone)).total_seconds()), 420)
        self.assertEqual(len(d["walls"]["arka"]["spans"]), 2)               # the north wall: morning and evening, not noon
        alt, az = st.sun_at(41.008, 28.978, datetime(2026, 12, 22, 10, 4, tzinfo=timezone.utc))
        self.assertAlmostEqual(alt, 25.6, delta=0.2)
        self.assertAlmostEqual(az, 180, delta=1.5)

    def test_sunrise_to_the_minute(self):
        """Istanbul, four days of 2027 as NREL's algorithm (pvlib) gives them."""
        zone = timezone(timedelta(hours=3))
        for day, rise, down in (((3, 21), "07:07", "19:16"), ((6, 21), "05:32", "20:39"), ((9, 23), "06:52", "19:00")):
            d = st.sun_day(41.0, 29.0, datetime(2027, *day, tzinfo=zone))
            for got, want in ((d["rise"], rise), (d["set"], down)):
                h, m = map(int, want.split(":"))
                self.assertLessEqual(abs(got.hour * 60 + got.minute - 60 * h - m), 1, (day, got))

    @unittest.skipUnless(NODE, "node not installed")
    def test_the_phone_gets_the_same_answers(self):
        js = ("const s=require(process.argv[1]);const o=[];"
              "for(const [la,lo,t] of [[35.185,33.382,1782000000000],[41,29,1766390000000],[-33.9,151.2,1774000000000],[60,25,1790000000000]])o.push(s.sunAt(la,lo,t));"
              "const a=s.stairs(3.2),d=s.sunDay(35.185,33.382,1781989200000,135);"
              "console.log(JSON.stringify({sun:o,stairs:[a.risers,a.riser,a.tread,a.run],walls:d.walls.map(w=>[w.az,w.minutes,w.spans.length]),"
              "edge:[d.rise,d.set],level:[s.level(0,0),s.level(3,4),s.level(-90,2),s.level(0,88),s.level(85,90)]}))")
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web" / "site.js")], capture_output=True, text=True, encoding="utf-8", timeout=30)
        got = json.loads(r.stdout or "{}")
        self.assertTrue(got, r.stderr)
        for (la, lo, t), (alt, az) in zip([(35.185, 33.382, 1782e9), (41, 29, 1766390e6), (-33.9, 151.2, 1774e9), (60, 25, 1790e9)], got["sun"], strict=True):
            a, z = st.sun_at(la, lo, datetime.fromtimestamp(t / 1000, timezone.utc))
            self.assertAlmostEqual(a, alt, places=6)
            self.assertAlmostEqual(z, az, places=6)
        s = st.stairs(3.2)
        self.assertEqual([round(x, 6) for x in got["stairs"]], [round(s[k], 6) for k in ("risers", "riser", "tread", "run")])
        d = st.sun_day(35.185, 33.382, datetime.fromtimestamp(1781989200, timezone.utc), 135)
        self.assertEqual(got["walls"], [[w["az"], w["minutes"], len(w["spans"])] for w in d["walls"].values()])
        self.assertEqual(got["edge"], [d[k].timestamp() * 1000 for k in ("rise", "set")])
        flat, tilted, wall, side, rolled = got["level"]
        self.assertAlmostEqual(flat["angle"], 0, places=5)
        self.assertAlmostEqual(tilted["angle"], 5.0, delta=0.01)
        self.assertEqual((wall["flat"], round(wall["angle"], 3)), (False, 0.0))
        self.assertAlmostEqual(side["angle"], 0, delta=0.001)
        self.assertAlmostEqual(rolled["angle"], 5, delta=0.01)             # held upright, turned five degrees in the hand


if __name__ == "__main__":
    unittest.main()
