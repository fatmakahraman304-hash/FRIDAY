"""core/arch_schedule.py: the lists count what the plan draws, and the Excel's formulas come to the same sums."""
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from core import arch_drawings as ad
from core import arch_schedule as sc
from plugins._arch_layout import Building
from plugins.architect import SAMPLE


class Schedule(unittest.TestCase):
    def setUp(self):
        self.s = sc.read(SAMPLE)
        self.b = Building(dict(SAMPLE))

    def test_every_opening_of_the_drawing_once(self):
        drawn = [o for f in self.b.levels for w in f.walls for o in w.openings]
        self.assertEqual(sum(o["count"] for o in self.s["openings"]), sum(o.leaf != "none" for o in drawn))
        self.assertEqual([o["code"] for o in self.s["openings"]], ["K1", "K2", "K3", "K4", "P1"])
        self.assertEqual((self.s["openings"][0]["name"], self.s["openings"][-1]["where"]), ("Giriş kapısı", "Zemin kat: 11, 1. kat: 12"))

    def test_rooms_as_the_area_table_has_them(self):
        rows, _t, gross, _b = ad.area_rows(self.b)
        self.assertEqual([(r["floor"], r["name"], round(r["area"], 6)) for r in self.s["rooms"]], [(a, n, round(x, 6)) for a, n, x in rows])
        self.assertAlmostEqual(self.s["gross"], gross)
        salon = self.s["rooms"][0]
        # by hand: 5,79 × 5,19 inside; three windows 1,4 × 1,5 and one door 0,9 × 2,1
        self.assertAlmostEqual(salon["perimeter"], 2 * (5.79 + 5.19), places=6)
        self.assertAlmostEqual(salon["openings"], 3 * 2.1 + 1.89, places=6)
        self.assertAlmostEqual(salon["walls"], 21.96 * 2.8 - 8.19, places=6)
        self.assertAlmostEqual(salon["skirting"], 21.06, places=6)

    def test_an_opening_takes_from_both_rooms_it_joins(self):
        inner = sum(o.width * o.height for f in self.b.levels for w in f.walls if not w.side for o in w.openings)
        outer = sum(o.width * o.height for f in self.b.levels for w in f.walls if w.side for o in w.openings)
        self.assertAlmostEqual(sum(r["openings"] for r in self.s["rooms"]), 2 * inner + outer, places=6)

    def test_excel(self):
        with tempfile.TemporaryDirectory() as t:
            book = load_workbook(sc.write_xlsx(self.s, Path(t), 3))
            self.assertEqual(book.sheetnames, ["Mahal listesi", "Kapı ve pencere", "Metraj"])
            a, k, m = (book[n] for n in book.sheetnames)
            n = len(self.s["rooms"])
            self.assertEqual(a.cell(n + 2, 3).value, f"=SUM(C2:C{n + 1})")
            self.assertEqual(k["H2"].value, "=C2*D2*G2/10000")
            self.assertEqual((m["A5"].value, m["C5"].value), ("İç sıva ve boya: duvar", f"='Mahal listesi'!G{n + 2}"))
            self.assertEqual(m["A8"].value, "Islak hacim zemini (seramik)")           # C9 = floors less C8
            self.assertEqual(m["C9"].value, f"='Mahal listesi'!C{n + 2}-C8")


if __name__ == "__main__":
    unittest.main()
