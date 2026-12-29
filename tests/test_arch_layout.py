"""The shared building geometry: any outline, setbacks, roofs over L/U shapes, stairs — one answer for every engine."""
import math
import unittest

from plugins import _arch_layout as L

L_PLAN = {"name": "L", "floors": 2, "floor_height": 3.0,
          "footprint": [[-8, -5], [8, -5], [8, 1], [0, 1], [0, 6], [-8, 6]],
          "floor_footprints": {"1": [[-8, -5], [0, -5], [0, 6], [-8, 6]]},
          "stairs": {"rect": [-1.5, 1.2, -0.3, 5.6]}, "roof": {"type": "hip", "pitch": 30, "overhang": 0.5}}


def close(a, b, tol=1e-3):
    return math.dist(a, b) < tol


class Outlines(unittest.TestCase):
    def test_arcs_become_facets_and_any_order_is_counter_clockwise(self):
        poly = L.clean(L.expand_footprint([[4, -4], [-8, -4], [-8, 4], [4, 4],
                                           {"arc": {"center": [4, 0], "radius": 4, "from": 90, "to": -90}}][::-1]))
        self.assertGreater(L.area2(poly), 0)
        self.assertTrue(all(math.dist(poly[i], poly[(i + 1) % len(poly)]) <= 12.01 for i in range(len(poly))))
        self.assertGreater(len(poly), 8)

    def test_l_setback_makes_a_terrace_with_exact_parapets(self):
        b = L.Building(L_PLAN)
        self.assertEqual(len(b.polys), 2)
        edges = b.terrace_edges()
        self.assertEqual(len(edges), 3)                       # front, right and back of the terrace, not the wall
        self.assertTrue(any(close(p, (0, -5)) and close(q, (8, -5)) for _k, p, q in edges))
        self.assertTrue(any(close(p, (8, 1)) and close(q, (0, 1)) for _k, p, q in edges))

    def test_facade_walls_are_mitred_and_named_by_direction(self):
        b = L.Building(dict(L_PLAN, footprint=[[-6, -4], [6, -4], [8, 0], [6, 4], [-6, 4]], floor_footprints={}))
        walls = [w for w in b.levels[0].walls if w.side]
        self.assertEqual(len(walls), 5)
        self.assertEqual(sorted(w.side for w in walls).count("angled"), 2)
        for w in walls:
            outer_len = math.dist(w.quad[0], w.quad[1])
            self.assertGreater(outer_len, math.dist(w.quad[3], w.quad[2]) - 1e-6)   # outer face longer: mitred inward

    def test_overhanging_floor_is_noted(self):
        plan = dict(L_PLAN, floor_footprints={"1": [[-9, -5], [0, -5], [0, 6], [-9, 6]]})
        self.assertTrue(any("1.00 m konsol" in n for n in L.Building(plan).notes))                # a metre: a cantilever, said
        far = dict(L_PLAN, floor_footprints={"1": [[-12, -5], [0, -5], [0, 6], [-12, 6]]})
        self.assertTrue(any("taşıyor" in n for n in L.Building(far).notes))                       # four metres: too far


class Roofs(unittest.TestCase):
    def test_hip_l_roof_lines(self):
        b = L.Building(dict(L_PLAN, floor_footprints={}))
        lines = b.roof_lines()
        ridges = [(a, c) for a, c, k in lines if k == "ridge"]
        self.assertEqual(len(ridges), 2)
        self.assertTrue(all(abs(b.roof_z(*a) - b.roof_z(*c)) < 0.05 for a, c in ridges))   # ridges are level

    def test_gable_wing_dies_into_the_main_roof(self):
        b = L.Building(dict(L_PLAN, floor_footprints={}, roof={"type": "gable", "pitch": 35, "overhang": 0.5}))
        # on the far facade of the wide wing there is only its own slope — no gable of the narrow wing poking out
        tp = math.tan(math.radians(35))
        self.assertAlmostEqual(b.roof_z(-8.0, -2.0), b.top + 0.5 * tp, places=3)
        self.assertLess(max(b.roof_z(x / 10, -2.0) for x in range(-5, 80)), b.ridge_height() + 1e-6)

    def test_curved_top_floor_gets_a_flat_roof(self):
        plan = dict(L_PLAN, floor_footprints={}, footprint=[[-8, -4], [4, -4], {"arc": {"center": [4, 0], "radius": 4,
                                                                                         "from": -90, "to": 90}}, [-8, 4]])
        b = L.Building(plan)
        self.assertEqual(b.roof_type, "flat")
        self.assertTrue(b.notes)


class Stairs(unittest.TestCase):
    def test_flights_climb_exactly_one_storey(self):
        for rect, kind, flights in (([0, 0, 1.2, 6.0], "auto", 1), ([0, 0, 2.5, 4.0], "auto", 2), ([0, 0, 2.5, 6], "u", 2)):
            st = L.stair_flights(rect, 3.0, {"type": kind})
            self.assertEqual(len(st["flights"]), flights)
            self.assertAlmostEqual(sum(f[5] for f in st["flights"]) * st["riser"], 3.0)
            self.assertTrue(0.15 <= st["riser"] <= 0.19)
            for start, d, l0, l1, _z, count, going in st["flights"]:
                end = start + d * count * going
                self.assertTrue(min(rect[1], rect[0]) - 1e-6 <= min(start, end) and max(start, end) <= max(rect[2], rect[3]) + 1e-6)
            if flights == 2:
                self.assertAlmostEqual(st["landings"][0][4], st["flights"][1][4])     # the landing is where flight 2 starts


class EveryEngine(unittest.TestCase):
    def test_drawings_autocad_and_checks_follow_the_outline(self):
        import tempfile
        from pathlib import Path
        from core import arch_perspective
        from plugins import architect, autocad_live as al
        from plugins._blender_brain import check_plan
        plan = dict(L_PLAN, rooms=[{"name": "Salon", "rect": [-7.75, -4.75, -0.25, 1]}])
        with tempfile.TemporaryDirectory() as tmp:
            architect.draw(plan, Path(tmp))
            self.assertEqual(len(list(Path(tmp).glob("07_Sunum/*.png"))), 16 + len(arch_perspective.views(plan)))
        slabs = [d for k, layer, d in al.solids(plan) if layer == "DOSEME"]
        self.assertAlmostEqual(L.area2(slabs[0][0]) / 2, 16 * 6 + 8 * 5)
        self.assertEqual(check_plan(plan), [])
        bad = dict(plan, rooms=[{"name": "Dışarı", "rect": [2, 2, 6, 5]}])
        self.assertTrue(check_plan(bad))


if __name__ == "__main__":
    unittest.main()
