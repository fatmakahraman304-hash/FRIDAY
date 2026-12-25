"""The user's own office standard: how every project FRIDAY draws comes out (core/office_style, arch_office, office_sheets)."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import arch_office as ao, office_sheets as sheet, office_style as st
from plugins import _arch_templates as ready, architect
from plugins._arch_layout import Building


def sample(**over):
    return {**copy.deepcopy(architect.SAMPLE), **over}


def texts(d):
    return [v[1] for k, _l, v in d.items if k == "text"]


L_HOUSE = {"name": "L ev", "floors": 2, "floor_height": 2.94, "door_rule": 2, "footprint": [[-6, -5], [6, -5], [6, 1], [0, 1], [0, 6], [-6, 6]],
           "floor_footprints": {"1": [[-6, -5], [2, -5], [2, 1], [0, 1], [0, 6], [-6, 6]]},
           "rooms": [{"name": "Salon", "rect": [-5.75, -4.75, 0, .8]}, {"name": "Mutfak", "rect": [0, -4.75, 5.75, .8]}, {"name": "Hol", "rect": [-5.75, .8, -.25, 5.75]}],
           "floor_rooms": {"1": [{"name": "Oda", "rect": [-5.75, -4.75, 1.75, .8]}, {"name": "Hol", "rect": [-5.75, .8, -.25, 5.75]}]},
           "stairs": {"rect": [-5.7, 1.5, -3.2, 5.7]}, "roof": {"type": "flat"}}


class Standard(unittest.TestCase):
    def test_figures_are_written_the_office_way(self):
        self.assertEqual([st.level(z) for z in (0, -0.05, 2.94, 5.565, -0.0001)], ["+0.00", "-0.05", "+2.94", "+5.565", "+0.00"])
        self.assertEqual([st.cm(v) for v in (0.25, 3.5, 2.525)], ["25", "350", "252.5"])
        self.assertEqual(st.area(25.764), "a:25.76m2")
        self.assertEqual(ao.stair_formula(Building(sample(floor_height=2.94))), "M1 (17X17.29/30)")

    def test_nothing_private_of_the_example_project_is_kept(self):
        import inspect
        for module in (st, ao, sheet):
            self.assertNotRegex(inspect.getsource(module), r"(?i)zorba|burçin|\b811\b|iskele|ötüken")

    def test_sheets_are_in_order_and_numbered_without_a_gap(self):
        plan = sample(pool={"rect": [-4, -13, 4, -9], "depth": 1.4},
                      site={"boundary": [[-13, -18], [13, -18], [13, 12], [-13, 14]], "road": "front", "setbacks": {"front": 3, "side": 3, "back": 3}})
        pages = sheet.sheets(plan, ao.drawing_set(plan))
        self.assertEqual([p.number for p in pages], ["MO1"] + [f"M:{k}" for k in range(2, len(pages) + 1)])
        self.assertEqual([p.name for p in pages[:9]], ["VAZİYET PLANI + TABLOLAR", "ZEMİN KAT PLANI", "1. KAT PLANI", "ÇATI PLANI", "A-A + B-B KESİTLERİ",
                                                      "ÖN + ARKA GÖRÜNÜŞ", "SAĞ + SOL YAN GÖRÜNÜŞ", "-1.20 KOTU HAVUZ PLANI", "+0.20 KOTU HAVUZ PLANI + KESİTLER"])
        self.assertEqual(pages[0].scale, 200)
        for p in pages:                                            # everything stands inside its frame
            x0, y0, x1, y1 = p.drawing.bounds()
            frame = p.drawing.items[0][2][0]
            self.assertGreaterEqual(min(x0, y0), -0.01, p.name)
            self.assertLessEqual(x1, frame[2][0] + 0.01, p.name)
            self.assertLessEqual(y1, frame[2][1] + 0.01, p.name)

    def test_every_kind_of_building_keeps_the_offices_checks(self):
        plans = [sample(), sample(roof={"type": "flat"}), L_HOUSE, ready.fallback_plan("4 katlı 3+1 apartman"), ready.fallback_plan("8x12 metre küçük ev 2 yatak odası")]
        for plan in plans:
            for module in (None, 0.05):
                p = dict(copy.deepcopy(plan), module=module)
                ds = ao.drawing_set(p)
                self.assertEqual(ao.problems(p, ds), [], p["name"])
                self.assertTrue({layer for d in ds for _k, layer, _v in d.items} <= set(st.LAYERS), p["name"])

    def test_no_column_stands_in_an_opening_or_on_the_stair(self):
        for plan in (sample(), L_HOUSE, ready.fallback_plan("4 katlı 3+1 apartman")):
            b = Building(plan)
            grid = ao.Grid(b)
            self.assertTrue(grid.columns)
            for level, f in enumerate(b.levels):
                for box in grid.on(level):
                    for w in f.walls:
                        for o in w.openings:
                            self.assertFalse(ao.meets(box, ao.box_of(w, o.u - o.width / 2, o.u + o.width / 2), 0.001))
        self.assertEqual(ao.Grid(Building(sample(columns=False))).columns, [])

    def test_axes_number_the_long_side_and_the_back_view_runs_the_other_way(self):
        ds = {d.title: d for d in ao.drawing_set(sample())}

        def order(d):
            got = [(v[0][0], v[1]) for k, layer, v in d.items if k == "text" and layer == "0002"]
            return [s for _x, s in sorted(got)]
        self.assertEqual(order(ds["ÖN GÖRÜNÜŞ"]), order(ds["ARKA GÖRÜNÜŞ"])[::-1])
        self.assertEqual(order(ds["ÖN GÖRÜNÜŞ"])[0], "1")
        self.assertEqual(set(order(ds["SAĞ GÖRÜNÜŞ"])), {"A", "B", "C"})
        self.assertFalse([1 for k, _l, _v in ds["ÖN GÖRÜNÜŞ"].items if k == "dim"])       # an elevation has levels, no chains

    def test_a_plan_has_no_sofa_and_no_bed(self):
        plan = next(d for d in ao.drawing_set(sample()) if d.title == "ZEMİN KAT PLANI")
        self.assertNotIn("TEFRİŞ", {layer for _k, layer, _v in plan.items})
        self.assertTrue({"GK1", "K1", "P2"} <= set(texts(plan)))
        self.assertIn("ZEMİN KAT PLANI ÖLÇEK : 1/100", texts(plan))

    def test_windows_stand_on_whole_steps_and_nothing_the_user_placed_moves(self):
        a, b = Building(sample()), Building(sample(module=0.05))
        for f, g in zip(a.levels, b.levels):
            for w, v in zip(f.walls, g.walls):
                for o, q in zip(w.openings, v.openings):
                    self.assertAlmostEqual(o.u, q.u, delta=0.051)
                    if q.kind == "window":
                        edge = (q.u - q.width / 2) / 0.05
                        self.assertAlmostEqual(edge, round(edge), places=2)
                    else:
                        self.assertEqual((o.u, o.width), (q.u, q.width))

    def test_a_broken_chain_is_found(self):
        plan = sample()
        ds = ao.drawing_set(plan)
        d = next(d for d in ds if d.title == "ZEMİN KAT PLANI")
        d.items.pop(next(k for k, i in enumerate(d.items) if i[0] == "dim" and i[2][4] == "DIS ÖLCU") + 1)
        self.assertTrue(any("ölçü zinciri" in p for p in ao.problems(plan, ds)))

    def test_the_autocad_file_is_whole_with_real_dimensions(self):
        plan = sample()
        with tempfile.TemporaryDirectory() as tmp:
            path = sheet.write_dxf(sheet.sheets(plan, ao.drawing_set(plan)), Path(tmp) / "s.dxf")
            text = path.read_bytes().decode("cp1254")
            self.assertIn("AC1015", text)
            handles = [text_[1] for text_ in zip(text.split("\n")[::2], text.split("\n")[1::2]) if text_[0] in ("5", "105")]
            self.assertEqual(len(handles) - 1, len(set(handles[1:])))                      # the first is $HANDSEED
            self.assertGreater(int(handles[0], 16), max(int(h, 16) for h in handles[1:]))
            for name in ("DIS ÖLCU", "ICOLCU", "COLUMN4", "KESİT"):
                self.assertIn(f"\n{name}\n", text)
            try:
                import ezdxf
            except ImportError:
                return
            doc = ezdxf.readfile(path)
            self.assertEqual(len(doc.audit().errors), 0)
            sizes = {round(e.get_measurement()) for e in doc.modelspace().query("DIMENSION")}
            self.assertTrue({1400, 1000, 25} <= sizes)                                     # centimetres

    def test_title_block_uses_what_the_user_entered(self):
        mine = {"office_architect": "Ayşe Örnek", "office_architect_no": "123", "office_engineer": "", "office_engineer_no": "", "office_drawn_by": ""}
        with mock.patch.object(st, "firm", return_value=mine):
            page = sheet.sheets(sample(), ao.drawing_set(sample()))[1]
        self.assertTrue({"Ayşe Örnek", "123", "FRIDAY", "M:2", "MAHAL LİSTESİ"} <= set(texts(page.drawing)))


class InFriday(unittest.TestCase):
    def test_a_design_brief_carries_the_standard_and_the_request_comes_first(self):
        said = architect.brief_with_rules("iki katlı ev, iç duvarlar 15")
        self.assertTrue(said.startswith("iki katlı ev, iç duvarlar 15"))
        self.assertIn('"inner_wall": 0.10', said)
        self.assertIn("always win", said)

    def test_its_own_plan_follows_the_office_only_where_the_words_are_silent(self):
        p = architect._own_plan("12x9 metre iki katlı 3+1 ev", ValueError("yok"))
        self.assertEqual((p["floor_height"], p["inner_wall"], p["slab"], p["roof"]["type"]), (2.94, 0.10, 0.15, "flat"))
        self.assertNotEqual(architect._own_plan("12x9 metre iki katlı 3+1 ev, kırma çatı", ValueError("yok"))["roof"]["type"], "flat")

    def test_asked_for_its_rules_it_tells_the_standard(self):
        out = architect.run({"action": "rules"})
        self.assertIn("Kolon".lower(), out.lower())
        self.assertIn("ÖLÇEK : 1/100", out)


if __name__ == "__main__":
    unittest.main()
