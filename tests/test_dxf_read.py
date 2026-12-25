"""Somebody else's DXF read by hand: shapes where they stand, areas in metres, words in Turkish letters, nothing claimed that is not there."""
import json
import math
import random
import struct
import tempfile
import unittest
from pathlib import Path

from core import dxf_read
from core.dxf_read import DxfError


def g(*pairs) -> str:
    return "".join(f"{c}\n{v}\n" for c, v in pairs)


def poly(layer, points, closed=1):
    return g((0, "LWPOLYLINE"), (8, layer), (90, len(points)), (70, closed), *(p for x, y in points for p in ((10, x), (20, y))))


def text(layer, x, y, words, h=0.3, *more):
    return g((0, "TEXT"), (8, layer), (10, x), (20, y), (40, h), (1, words), *more)


def file(entities, header="", blocks="", tables=""):
    return (g((0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1015")) + header + g((0, "ENDSEC"))
            + g((0, "SECTION"), (2, "TABLES")) + tables + g((0, "ENDSEC")) + g((0, "SECTION"), (2, "BLOCKS")) + blocks + g((0, "ENDSEC"))
            + g((0, "SECTION"), (2, "ENTITIES")) + entities + g((0, "ENDSEC"), (0, "EOF")))


CM = g((9, "$INSUNITS"), (70, 5))
SITE = (poly("PARSEL", [(100000, 50000), (102400, 50000), (102400, 52600), (100000, 53000)]) + poly("YAPI", [(100500, 50600), (101700, 50600), (101700, 51600), (100500, 51600)])
        + text("YAZI", 100100, 50100, "Ada 112 Parsel 7", 40) + text("YAZI", 100600, 50700, "SALON", 30) + text("YAZI", 100600, 50650, "120.00 m²", 20))


class Base(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = Path(box.name)

    def read(self, body, encoding="cp1254", name="a.dxf"):
        path = self.box / name
        path.write_bytes(body if isinstance(body, bytes) else body.encode(encoding))
        return dxf_read.load(path)


class Reading(Base):
    def test_a_parcel_in_centimetres(self):
        d = self.read(file(SITE, CM))
        rows = dxf_read.regions(d)
        self.assertEqual([(r[0], round(r[1], 2), r[2]) for r in rows], [("PARSEL", 672.0, "Ada 112 Parsel 7"), ("YAPI", 120.0, "SALON")])
        land = dxf_read.parcel(d)
        self.assertEqual(land, [[-12.0, -15.0], [12.0, -15.0], [12.0, 11.0], [-12.0, 15.0]])
        said = dxf_read.report(d)
        self.assertIn("Parsel: 672,00 m², 4 köşe, kenarları 24,00, 26,00, 24,33, 30,00 m", said)
        self.assertIn("(birim cm)", said)

    def test_two_lines_that_could_both_be_the_parcel_are_not_chosen_between(self):
        two = poly("PARSEL", [(0, 0), (20, 0), (20, 30), (0, 30)]) + poly("PARSEL", [(20, 0), (40, 0), (40, 30), (20, 30)])
        self.assertEqual(dxf_read.parcel(self.read(file(two, g((9, "$INSUNITS"), (70, 6))))), [])

    def test_the_unit_is_guessed_only_when_the_file_is_silent(self):
        for width, unit in ((12000, "mm"), (1200, "cm"), (12, "m")):
            d = self.read(file(poly("DUVAR", [(0, 0), (width, 0), (width, width), (0, width)])))
            self.assertEqual(dxf_read.guess(d)[1:], (unit, False), width)
            self.assertIn("tahmin", dxf_read.report(d))

    def test_a_round_side(self):
        half = g((0, "LWPOLYLINE"), (8, "0"), (90, 2), (70, 1), (10, 0), (20, 0), (42, 1), (10, 2), (20, 0), (42, 1))
        d = self.read(file(half, g((9, "$INSUNITS"), (70, 6))))
        self.assertAlmostEqual(dxf_read.regions(d)[0][1], math.pi, delta=0.02)

    def test_blocks_stand_turned_scaled_and_mirrored(self):
        block = g((0, "BLOCK"), (8, "0"), (2, "KAPI"), (70, 0), (10, 1), (20, 0), (3, "KAPI"), (1, "")) + g((0, "LINE"), (8, "0"), (10, 1), (20, 0), (11, 2), (21, 0)) + g((0, "ENDBLK"), (8, "0"))
        place = g((0, "INSERT"), (8, "KAPILAR"), (2, "KAPI"), (10, 10), (20, 20), (41, 2), (42, 2), (50, 90)) + g((0, "INSERT"), (8, "KAPILAR"), (2, "KAPI"), (10, 0), (20, 0), (41, -1), (42, 1))
        d = self.read(file(place, blocks=block))
        got = [[tuple(round(c, 6) + 0.0 for c in p) for p in s.points] for s in d.shapes]
        self.assertEqual(got, [[(10, 20), (10, 22)], [(0, 0), (-1, 0)]])
        self.assertEqual(d.blocks, {"KAPI": 2})
        self.assertEqual({s.layer for s in d.shapes}, {"KAPILAR"})     # what a block draws on 0 belongs to the layer it is placed on

    def test_a_block_inside_itself_ends(self):
        loop = g((0, "BLOCK"), (8, "0"), (2, "A"), (70, 0), (10, 0), (20, 0)) + g((0, "INSERT"), (8, "0"), (2, "A"), (10, 1), (20, 1)) * 3 + g((0, "ENDBLK"), (8, "0"))
        d = self.read(file(g((0, "INSERT"), (8, "0"), (2, "A"), (10, 0), (20, 0)), blocks=loop))
        self.assertEqual(d.shapes, [])

    def test_turkish_letters_however_they_are_written(self):
        want = "ÇALIŞMA ODASI ığüş"
        self.assertEqual(self.read(file(text("Y", 0, 0, want), g((9, "$DWGCODEPAGE"), (3, "ANSI_1254")))).shapes[0].text, want)
        modern = file(text("Y", 0, 0, want)).replace("AC1015", "AC1027")
        self.assertEqual(self.read(modern, "utf-8").shapes[0].text, want)
        coded = "".join(c if ord(c) < 128 else f"\\U+{ord(c):04X}" for c in want)
        self.assertEqual(self.read(file(text("Y", 0, 0, coded))).shapes[0].text, want)

    def test_words_without_their_codes(self):
        d = self.read(file(text("Y", 0, 0, "%%uKAT PLANI%%u %%p0.00") + g((0, "MTEXT"), (8, "Y"), (10, 0), (20, 5), (40, 1), (3, "{\\fArial|b1;Salon}\\P"), (1, "\\H2.5;30\\~m\\S2^ ;"))))
        self.assertEqual(d.shapes[0].text, "KAT PLANI ±0.00")
        self.assertTrue(d.shapes[1].text.startswith("Salon\n30 m"), d.shapes[1].text)

    def test_a_dimension_says_its_length_and_not_its_style(self):
        d = self.read(file(g((0, "DIMENSION"), (8, "OLCU"), (3, "ISO-25"), (70, 0), (10, 0), (20, 5), (11, 6), (21, 5), (13, 0), (23, 0), (14, 12.5), (24, 0), (42, 12.5)), g((9, "$INSUNITS"), (70, 6))))
        said = dxf_read.report(d)
        self.assertIn("Ölçüler: 12,50 m", said)
        self.assertNotIn("ISO", said)

    def test_a_binary_file_says_the_same(self):
        body = file(SITE, CM)
        rows = body.split("\n")[:-1]
        out = b"AutoCAD Binary DXF\r\n\x1a\x00"
        for code, value in zip(rows[::2], rows[1::2]):
            c = int(code)
            out += struct.pack("<h", c)
            out += struct.pack("<d", float(value)) if 10 <= c < 60 else struct.pack("<h", int(value)) if 60 <= c < 80 else struct.pack("<i", int(value)) if 90 <= c < 100 else value.encode("cp1254") + b"\0"
        self.assertEqual(dxf_read.report(self.read(out)), dxf_read.report(self.read(body)))

    def test_a_layer_that_is_off_is_named_so_and_not_drawn(self):
        off = g((0, "TABLE"), (2, "LAYER"), (70, 1), (0, "LAYER"), (2, "GIZLI"), (70, 0), (62, -7), (6, "CONTINUOUS"), (0, "ENDTAB"))
        d = self.read(file(poly("GIZLI", [(0, 0), (9, 0), (9, 9)]) + poly("ACIK", [(0, 0), (5, 0), (5, 5)]), tables=off))
        self.assertIn("GIZLI (kapalı)", dxf_read.report(d))
        self.assertEqual(dxf_read.box(d), (0, 0, 5, 5))

    def test_her_own_drawing_comes_back(self):
        from core import arch_drawings
        d = arch_drawings.Drawing("Plan")
        d.line((0, 0), (10, 0))
        d.text((1, 1), "anahtar → armatür ≤ 3 m, Çalışma", 0.2)
        path = arch_drawings.write_dxf([d], self.box / "own.dxf")
        self.assertNotIn(b"?", path.read_bytes())
        got = dxf_read.load(path)
        self.assertTrue(any("anahtar → armatür ≤ 3 m, Çalışma" in s.text for s in got.shapes), [s.text for s in got.shapes])


class Refusing(Base):
    def test_what_is_not_a_drawing(self):
        for body, word in ((b"AC1032" + bytes(200), "ODA File Converter"), (b"", "DXF çizimi değil"), (b"Merhaba patron\nbu bir mektup\n", "DXF çizimi değil"), (bytes(range(256)) * 9, "DXF çizimi değil"), (b"AutoCAD Binary DXF\r\n\x1a\x00\x01", "")):
            with self.assertRaises(DxfError) as said:
                self.read(body)
            self.assertIn(word, str(said.exception))

    def test_a_file_that_broke_off_says_so(self):
        body = file(SITE, CM)
        self.assertIn("sonu yok", dxf_read.report(self.read(body[:-30])))
        self.assertNotIn("sonu yok", dxf_read.report(self.read(body)))

    def test_damage_ends_in_a_sentence(self):
        body = bytearray(file(SITE, CM).encode("cp1254"))
        luck = random.Random(5)
        for _ in range(400):
            hurt = bytearray(body)
            for _ in range(luck.randint(1, 8)):
                hurt[luck.randrange(len(hurt))] = luck.randrange(256)
            if luck.random() < 0.3:
                hurt = hurt[:luck.randrange(len(hurt))]
            try:
                dxf_read.report(self.read(bytes(hurt)), long=True)
            except DxfError:
                continue


class Using(Base):
    def test_the_picture(self):
        image = dxf_read.picture(self.read(file(SITE, CM)))
        self.assertEqual(max(image.size), 2400)
        self.assertGreater(sum(image.convert("L").histogram()[:128]), 2000)
        with self.assertRaises(DxfError):
            dxf_read.picture(self.read(file("")))

    def test_a_drawing_is_found_by_what_is_written_in_it(self):
        from core import library
        path = self.box / "vaziyet.dxf"
        path.write_bytes(file(SITE, CM).encode("cp1254"))
        got = dict(library.read(path))
        self.assertIn("Ada 112 Parsel 7", got["çizimdeki yazılar"])
        self.assertIn("672,00 m²", got["çizimin özeti"])

    def test_the_file_tool(self):
        from actions import file_processor
        path = self.box / "vaziyet.dxf"
        path.write_bytes(file(SITE, CM).encode("cp1254"))
        self.assertIn("Parsel: 672,00 m²", file_processor.file_processor({"file_path": str(path), "action": "info"}))
        said = file_processor.file_processor({"file_path": str(path), "action": "convert", "format": "png"})
        self.assertIn("Saved", said)
        self.assertEqual(len(list(self.box.glob("*.png"))), 1)
        dwg = self.box / "plan.dwg"
        dwg.write_bytes(b"AC1032" + bytes(300))
        self.assertIn("ODA File Converter", file_processor.file_processor({"file_path": str(dwg), "action": "info"}))

    def test_the_architect_measures_the_parcel_instead_of_guessing_it(self):
        from core import parcel
        from plugins import architect
        path = self.box / "vaziyet.dxf"
        path.write_bytes(file(SITE, CM).encode("cp1254"))
        parts, label = architect.material_parts(path)
        self.assertEqual((label, len(parts)), ("vaziyet.dxf", 2))
        self.assertEqual(parts[1].inline_data.mime_type, "image/png")
        plan = {"site": {"boundary": [[-10, -10], [10, -10], [10, 10], [-10, 10]], "north": 30, "edge_setbacks": [5, 3, 3, 3]}}
        notes = parcel.apply(plan, parts[0] + "\nArsa çizimde, yol batıda; ön çekme 5 m, yan 3 m")
        self.assertEqual(plan["site"]["boundary"], [[-12.0, -15.0], [12.0, -15.0], [12.0, 11.0], [-12.0, 15.0]])
        self.assertEqual((plan["site"]["north"], plan["site"]["road"]), (0.0, "left"))
        self.assertNotIn("edge_setbacks", plan["site"])
        self.assertTrue(any("672" in n for n in notes), notes)
        again = json.loads(json.dumps(plan))
        parcel.apply(again, parts[0])
        self.assertEqual(again["site"]["boundary"], plan["site"]["boundary"])


if __name__ == "__main__":
    unittest.main()
