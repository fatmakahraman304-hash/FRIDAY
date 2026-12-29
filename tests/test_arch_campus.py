"""Several blocks on one parcel, and the perspectives drawn from the model: words, layout, sheets, files."""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_dxf3d, arch_exchange as ax, arch_model as am, arch_perspective as ap, arch_shapes, arch_site, office_sheets as sheet, verify
from core import arch_interior as ai
from plugins import _arch_campus as campus, _arch_templates as ready, _blender_brain as brain, architect, autocad_live
from plugins._arch_layout import Building


def block(words="5 katlı 2+1 asansörlü balkonlu apartman"):
    return ready.fallback_plan(words)


def site(n=3, **want):
    return campus.arrange(block(), {"n": n, **want})


class Words(unittest.TestCase):
    def test_how_many_blocks(self):
        for said, n in (("3 bloklu site, 5 katlı", 3), ("A, B ve C blok 6 katlı apartman", 3), ("birden fazla apartman çiz", 3), ("iki apartman yap", 2), ("80x120 arsaya 4 blok apartman", 4),
                        ("5 villalık site", 5), ("üç bloklu apartman sitesi", 3), ("blok tarzı apartmanlar", 3)):
            self.assertEqual((campus.wanted(said) or {}).get("n"), n, said)

    def test_one_house_stays_one_house(self):
        for said in ("3 katlı bir ev", "4 katlı apartman", "2 katlı 4 odalı villa", "web sitesi yap", "3 odalı ev, 2 banyo", "10 katlı apartman, katta 2 daire", "tek blok apartman"):
            self.assertIsNone(campus.wanted(said), said)

    def test_each_block_its_storeys(self):
        self.assertEqual(campus.wanted("A blok 5 kat, B blok 8 kat iki bloklu site")["floors"], {"A": 5, "B": 8})
        self.assertEqual(campus.wanted("A B C blok 6 katlı apartman")["floors"], {})
        self.assertIn("6 katlı", campus.one_of_them("A B C blok 6 katlı apartman"))

    def test_changes(self):
        p = site(3)
        names = lambda q: [b["name"] for b in q["campus"]["blocks"]]                 # noqa: E731
        self.assertEqual(names(campus.change(p, "bir blok daha ekle")[1]), ["A", "B", "C", "D"])
        self.assertEqual(names(campus.change(p, "B bloğunu kaldır")[1]), ["A", "C"])
        tall = campus.change(p, "B blok 8 katlı olsun")[1]
        self.assertEqual([b["plan"]["floors"] for b in campus.placed(tall)], [5, 8, 5])
        a0, a1 = campus.placed(p)[0]["at"], campus.placed(campus.change(p, "A bloğu 2 metre sola kaydır")[1])[0]["at"]
        self.assertAlmostEqual(a0[0] - a1[0], 2.0)
        self.assertEqual(campus.change(p, "bloklar arası 18 m olsun")[1]["campus"]["gap"], 18)
        self.assertEqual(campus.change(p, "C bloğun balkonlarını kaldır")[:2], ("block", "C"))
        self.assertIsNone(campus.change(p, "çatıyı teras yap"))
        self.assertTrue(campus.is_campus(campus.change(block(), "yanına bir blok daha ekle")[1]))
        self.assertIsNone(campus.change(block(), "salonu 1 m büyüt"))

    def test_an_edit_keeps_the_site(self):
        p = site(3)
        turned = brain.edit_plan(p, "çatıyı kırma yap")
        self.assertEqual(turned["roof"]["type"], "hip")
        self.assertEqual(len(turned["campus"]["blocks"]), 3)
        self.assertEqual(verify.edit_problems("bir blok daha ekle", p, brain.edit_plan(p, "bir blok daha ekle")), [])


class Layout(unittest.TestCase):
    def test_nothing_runs_into_anything(self):
        for n in (2, 3, 4, 5, 7, 12, 14):
            for words in ("4 katlı 3+1 apartman", "10 katlı 2+1 asansörlü bodrumlu apartman", "2 katlı modern villa"):
                p = campus.arrange(block(words), {"n": n})
                self.assertEqual([x for x in campus.problems(p) if "otopark yeri" not in x], [], (n, words))
                s = p["campus"]["site"]
                boxes = [campus.outline(b) for b in campus.placed(p)]
                for t in s["trees"]:
                    self.assertFalse(any(campus._hit(*t[:2], q, 1.2) for q in boxes + s["roads"] + [b[:4] for b in s["bays"]]), (n, words, t))
                for bay in s["bays"]:
                    self.assertFalse(any(min(bay[2], r[2]) - max(bay[0], r[0]) > 0.02 and min(bay[3], r[3]) - max(bay[1], r[1]) > 0.02 for r in s["paths"] + s["roads"]), (n, words, bay))

    def test_doors_open_on_the_site_road(self):
        for b in campus.placed(site(6)):
            door = campus.spot(b, 0, -20)
            self.assertLess(abs(door[1]), abs(b["at"][1]) + 0.1)

    def test_a_small_parcel_is_said(self):
        self.assertTrue(any("sığmıyor" in n for n in campus.problems(site(4, parcel=[40, 40]))))

    def test_figures(self):
        p = site(3)
        f = campus.figures(p)
        self.assertEqual((f["blocks"], f["homes"]), (3, 30))
        self.assertAlmostEqual(f["gross"], 3 * campus.figures(campus.arrange(block(), {"n": 2}))["gross"] / 2, 3)


class Views(unittest.TestCase):
    def test_hidden_lines(self):
        """A box behind a wall gives no line; before it, it does."""
        wall = ("DUVAR", "w", [(-5, 0), (5, 0), (5, 0.2), (-5, 0.2)], 0.0, 4.0, "")
        cam = lambda: ap.Camera((0, -12, 1.6), (0, 0, 1.6), 60)                       # noqa: E731
        for y, seen in ((3.0, False), (-3.0, True)):
            box_ = ("AHSAP", "b", [(-1, y), (1, y), (1, y + 1), (-1, y + 1)], 0.0, 1.0, "")
            kinds = {k for k, _a, _b in ap.Picture(ap.polygons([wall, box_], []), cam(), 600).lines()}
            self.assertEqual("AHSAP" in kinds, seen, y)

    def test_no_seam_on_one_wall(self):
        """A wall cut in pieces about a window is one wall: only its outline is drawn."""
        parts = [("DUVAR", "w", [(x, 0), (x + 2, 0), (x + 2, 0.2), (x, 0.2)], 0.0, 3.0, "") for x in (0, 2, 4)]
        rows = ap.Picture(ap.polygons(parts, []), ap.Camera((3, -10, 1.5), (3, 0, 1.5), 60), 600).lines()
        upright = [r for r in rows if abs(r[1][0] - r[2][0]) < 1 and abs(r[1][1] - r[2][1]) > 50]
        self.assertEqual(len(upright), 2)

    def test_upright_walls_stay_upright(self):
        cam = ap.Camera((8, -14, 1.65), (0, 0, 5), 50, upright=True)
        (x0, _y0, z0), (x1, _y1, z1) = ([float(v) for v in cam.see((2, 1, h))] for h in (0, 9))
        self.assertAlmostEqual(x0 / z0, x1 / z1, 6)

    def test_every_view_draws(self):
        for p in (block("2 katlı modern villa, bodrumlu, havuzlu"), block("tek katlı 3+1 ev, beşik çatı"), site(3)):
            for d in ap.drawings(p, dots=500):
                self.assertGreater(sum(i[0] == "line" for i in d.items), 20, d.title)

    def test_words(self):
        v = block("2 katlı modern villa, bodrumlu")
        for said, title in (("salonun iç perspektifi", "İÇ PERSPEKTİF SALON"), ("arka soldan kuşbakışı", "KUŞBAKIŞI ARKA SOLDAN"), ("izometrik çiz", "İZOMETRİK GÖRÜNÜŞ"),
                            ("zemin katın 3b planı", "ZEMİN KAT 3B PLANI"), ("kesit perspektifi", "KESİT PERSPEKTİFİ")):
            self.assertEqual(ap.from_words(v, said), [title], said)
        self.assertGreater(len(ap.from_words(v, "perspektif çiz")), 6)


class Shapes(unittest.TestCase):
    def test_a_chair_s_back_is_away_from_the_table(self):
        for words in ("5 katlı 2+1 apartman", "2 katlı modern villa", "4 katlı 3+1 apartman", "tek katlı 3+1 ev"):
            b = Building(block(words))
            for level in range(b.floors):
                pieces = ai.furniture(b, level)
                for p in pieces:
                    at = ai.looks_at(p, pieces)
                    if p.kind != "chair" or at is None:
                        continue
                    back = max(arch_shapes.shapes(p), key=lambda s: s[2] + s[3])[1]
                    seat = p.rect
                    mid = lambda q: (sum(v[0] for v in q) / 4, sum(v[1] for v in q) / 4)          # noqa: E731
                    far, own = mid(back), ((seat[0] + seat[2]) / 2, (seat[1] + seat[3]) / 2)
                    table = ((at.rect[0] + at.rect[2]) / 2, (at.rect[1] + at.rect[3]) / 2)
                    near = (min(max(own[0], at.rect[0]), at.rect[2]), min(max(own[1], at.rect[1]), at.rect[3]))
                    to = near if math.dist(near, own) > 0.05 else table
                    self.assertGreater(math.dist(far, to), math.dist(own, to), (words, level, p.name, p.room))

    def test_nobody_dines_before_the_screen(self):
        """No table or chair between a sofa and its television, and the television not in front of a window when a quiet wall is there."""
        rooms = bright = 0
        for words in ("5 katlı 2+1 asansörlü balkonlu apartman", "4 katlı 3+1 apartman", "3 katlı 1+1 apartman", "tek katlı 3+1 ev", "iki katlı 4+1 modern villa 16x11", "iki katlı 3+1 ev"):
            b = Building(block(words))
            for level in range(b.floors):
                pieces = ai.furniture(b, level)
                for sofa in [p for p in pieces if p.kind == "sofa"]:
                    room = [p for p in pieces if p.room == sofa.room]
                    tv = next((p for p in room if p.kind == "tv"), None)
                    if tv is None:
                        continue
                    a, c = sofa.rect, tv.rect
                    over = min(a[2], c[2]) - max(a[0], c[0]) > min(a[3], c[3]) - max(a[1], c[1])
                    look = (max(a[0], c[0]), min(a[3], c[3]), min(a[2], c[2]), max(a[1], c[1])) if over else (min(a[2], c[2]), max(a[1], c[1]), max(a[0], c[0]), min(a[3], c[3]))
                    self.assertFalse([p.name for p in room if p.kind in ("table", "chair") and min(p.rect[2], look[2]) - max(p.rect[0], look[0]) > 0.05 and
                                      min(p.rect[3], look[3]) - max(p.rect[1], look[1]) > 0.05], (words, level, sofa.room))
                    rooms += 1
                    k = 0 if over else 1
                    bright += any(o.kind in ("window", "balcony") and min(w.point(o.u)[k] + o.width / 2, c[k + 2]) - max(w.point(o.u)[k] - o.width / 2, c[k]) > 0.05 and
                                  min(abs(w.point(o.u)[1 - k] - c[1 - k]), abs(w.point(o.u)[1 - k] - c[3 - k])) < 0.4 for w in b.levels[level].walls if w.side for o in w.openings)
        self.assertGreater(rooms, 20)
        self.assertLessEqual(bright, 2)

    def test_a_piece_stays_in_its_place(self):
        b = Building(block())
        for p in ai.furniture(b, 0):
            for _k, q, z, h in arch_shapes.shapes(p):
                self.assertTrue(all(p.rect[0] - 1e-6 <= x <= p.rect[2] + 1e-6 and p.rect[1] - 1e-6 <= y <= p.rect[3] + 1e-6 for x, y in q) and z >= 0 and h > 0, p.name)


class Files(unittest.TestCase):
    def test_the_whole_site_in_every_program(self):
        p = campus.arrange(block(), {"n": 3, "floors": {"B": 7}})
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            text = arch_dxf3d.write(p, d / "m.dxf").read_text(encoding="cp1254")
            self.assertEqual(text.count("\n0\nINSERT\n"), 3)
            self.assertEqual(text.count("\n0\nBLOCK\n"), 2)                              # A and C are one block
            self.assertIn("SITE_KUSBAKISI", text)
            ifc = ax.write_ifc(p, d / "m.ifc")
            self.assertTrue(ax.verify(ifc)[0])
            self.assertEqual(ifc.read_text(encoding="utf-8").count("=IFCBUILDING("), 3)
            self.assertIn("g B_Blok_Dis_duvar", ax.write_obj(p, d / "m.obj").read_text(encoding="utf-8"))
            rb = ax.write_sketchup_rb(p, d / "m.rb").read_text(encoding="utf-8")
            self.assertEqual((rb.count("m.definitions.add"), rb.count("add_instance"), rb.count("m.pages.add")), (2, 3, 3))

    def test_sheets(self):
        p = campus.arrange(block(), {"n": 3, "floors": {"B": 7}})
        ds = arch_site.full_set(p)
        self.assertEqual(arch_site.problems(p, ds), [])
        pages = sheet.sheets(p, ds)
        self.assertEqual(pages[0].name, "VAZİYET PLANI + TABLOLAR")
        self.assertTrue(any(q.name.startswith("B BLOK ZEMİN KAT PLANI") for q in pages))
        self.assertIn("B BLOK · ZEMİN KAT PLANI", architect.sheets_for("B blok zemin kat planı", [d.title for d in ds]))
        bays = [i for i in ds[0].items if i[0] == "text" and i[2][1].isdigit()]
        self.assertEqual(len(bays), len(p["campus"]["site"]["bays"]))

    def test_said_to_the_architect(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(architect, "ROOT", Path(d)), mock.patch.object(brain, "make_plan", side_effect=ValueError("model yok")):
            folder, plan, files = architect.new_project("3 bloklu site yap, 4 katlı 2+1 daireler")
            self.assertEqual((len(plan["campus"]["blocks"]), plan["floors"]), (3, 4))
            self.assertEqual([t for ok, t in files["quality"] if not ok], [])
            self.assertIn("uyuşuyor", files["self_check"])
            folder, plan, files = architect.edit_project(folder, "bir blok daha ekle")
            self.assertEqual(len(json.loads((folder / "plan.json").read_text(encoding="utf-8"))["campus"]["blocks"]), 4)
            self.assertIn("4 bloklu site", architect._summary(folder, plan, files))
            said = architect.draw_views(plan, folder, "kuşbakışı")
            self.assertIn("SİTE KUŞBAKIŞI", said)

    def test_autocad_solids(self):
        parts = autocad_live.solids(copy.deepcopy(architect.SAMPLE))
        self.assertTrue({"DUVAR", "DOSEME", "CAM", "MERDIVEN", "MOBILYA"} <= {layer for _k, layer, _d in parts})
        self.assertTrue(all(len(d) == 4 for k, _l, d in parts if k == "face"))

    def test_the_facade_in_its_own_colour(self):
        self.assertEqual(am.colours({"style": {"facade_color": [0.2, 0.3, 0.4]}})["DUVAR"], (0.2, 0.3, 0.4))


if __name__ == "__main__":
    unittest.main()
