"""Rooms measured on the phone: read strictly, the same sums on both sides, files that open."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core import survey as sv

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
MEMORY = {"notes": {"ölçü: Eski ev / Salon": {"value": "4.2 | 3.6 | 2.8 | 3.5 | şömine | var"}, "ölçü: Eski ev / Mutfak": "3 | 2.5 | 2.8 | 0 | ",
                    "ölçü: Dükkân / Depo": {"value": "10,005 | 6 | 3.2 | 900 | "}, "ölçü: Dükkân / WC": {"value": "1.235 | 1.6 | 2.4 | 100 | "},
                    "ölçü: bozuk": {"value": "1 | 2 | 3 | 0 | "}, "ölçü: A / B": {"value": "dört | 2 | 3 | 0 | "}, "yapılacak: x": {"value": "açık"}}}


class Survey(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(sv.number("4,20", .2, 100), 4.2)
        for bad in ("", None, "dört", "nan", "inf", -1, 0, 101, "4,2,1"):
            self.assertIsNone(sv.number(bad, .2, 100), bad)

    def test_quantities(self):
        rows = {r["room"]: r for r in sv.rooms(MEMORY)}
        self.assertEqual(set(rows), {"Salon", "Mutfak", "WC"})
        self.assertEqual((rows["Salon"]["area"], rows["Salon"]["around"], rows["Salon"]["walls"], rows["Salon"]["volume"]), (15.12, 15.6, 40.18, 42.34))
        self.assertEqual(rows["WC"]["walls"], 0)                         # more openings than wall is not a negative wall
        self.assertEqual(rows["Salon"]["note"], "şömine | var")

    def test_a_name_is_never_a_formula(self):
        from openpyxl import load_workbook
        rows = sv.rooms({"notes": {"ölçü: P / =1+1": {"value": "3 | 3 | 3 | 0 | =HYPERLINK(1)"}}})
        with tempfile.TemporaryDirectory() as d:
            a, b = sv.write_xlsx(rows, Path(d)), sv.write_xlsx(rows, Path(d))
            self.assertNotEqual(a, b)
            sheet = load_workbook(a).active
            self.assertEqual((sheet["A2"].data_type, sheet["J2"].data_type, sheet["E2"].data_type), ("s", "s", "f"))

    @unittest.skipUnless(NODE, "node not installed")
    def test_the_phone_says_the_same(self):
        js = ("const p=require(process.argv[1]),m=JSON.parse(process.argv[2]);console.log(JSON.stringify({rows:p.rooms(m),text:p.roomText(p.rooms(m)),"
              "key:p.roomKey(' Eski | ev ','Oda / 1'),empty:p.roomKey('','x'),value:p.roomValue(4.2,3,2.75,0,'a | b'),mat:p.materials(p.rooms(m)),nums:['4,20','','dört',101,'4,2,1'].map(x=>p.num(x,.2,100))}))")
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web" / "plan.js"), json.dumps(MEMORY)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got["rows"], sv.rooms(MEMORY))
        self.assertEqual(got["text"], sv.as_text(sv.rooms(MEMORY)))
        self.assertEqual((got["key"], got["empty"]), (sv.key_for(" Eski | ev ", "Oda / 1"), sv.key_for("", "x")))
        self.assertEqual({k: round(v, 2) for k, v in got["mat"].items()}, sv.materials(sv.rooms(MEMORY)))
        self.assertEqual(got["value"], sv.value_for(4.2, 3, 2.75, 0, "a | b"))
        self.assertEqual(got["nums"], [4.2, None, None, None, None])


if __name__ == "__main__":
    unittest.main()
