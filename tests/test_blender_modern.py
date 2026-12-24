"""Modern architecture: full-height glazing in the shared layout, the planner's checks for pools, trees and
modern fields, and — with a real Blender — a modern villa (cantilevers, frame, cladding, louvers, pool,
loungers, trees, wood floors, a level eye-height camera and a grass ground with the pool opened in it)."""
import json
import shutil
import unittest
from pathlib import Path

from plugins import _blender_brain as brain
from plugins._arch_layout import Building
from tests.test_blender_arch import Buildings

VILLA = json.loads((Path(__file__).with_name("data_modern_villa.json")).read_text(encoding="utf8"))


class ModernPlan(unittest.TestCase):
    def test_full_glazing_reaches_the_floor_in_every_engine(self):
        b = Building(VILLA)
        wins = [o for f in b.levels for w in f.walls for o in w.openings if o.kind == "window"]
        self.assertTrue(wins)
        self.assertTrue(all(o.bottom == 0.0 and o.height >= b.wall_h - 0.35 for o in wins))
        plain = dict(VILLA, modern={})
        b2 = Building(plain)
        self.assertTrue(all(o.bottom > 0.5 for f in b2.levels for w in f.walls for o in w.openings if o.kind == "window"))

    def test_user_window_sizes_still_win(self):
        p = dict(VILLA, windows={"width": 1.8, "height": 2.0, "sill": 0.4, "spacing": 3.0})
        wins = [o for f in Building(p).levels for w in f.walls for o in w.openings if o.kind == "window"]
        self.assertTrue(all(abs(o.width - 1.8) < 1e-6 and abs(o.bottom - 0.4) < 1e-6 for o in wins))

    def test_villa_plan_is_clean(self):
        self.assertEqual(brain.check_plan(VILLA), [])

    def test_pool_tree_and_hedge_inside_the_building_are_refused(self):
        bad = dict(VILLA, pool={"rect": [-4, -3, 4, 3]}, landscape={"trees": [[0, 0]], "hedges": [[-2, -1, 2, 1]]})
        problems = " ".join(brain.check_plan(bad))
        self.assertIn("Havuz", problems)
        self.assertIn("Ağaç", problems)
        self.assertIn("Çit", problems)

    def test_bad_modern_values_are_named(self):
        bad = dict(VILLA, modern=dict(VILLA["modern"], overhang=9, louvers=[{"span": [0.8, 0.2]}]),
                   pool=dict(VILLA["pool"], depth=7, infinity="up"))
        problems = " ".join(brain.check_plan(bad))
        for word in ("overhang", "span", "derinliği", "infinity"):
            self.assertIn(word, problems)

    def test_planner_is_taught_the_modern_fields_and_the_user_rule(self):
        for key in ('"modern"', '"pool"', '"landscape"', '"render"', '"cladding"', '"louvers"', "reference photo"):
            self.assertIn(key, brain.PLAN_DOC)
        self.assertIn("THE USER DESIGNS", brain.PLAN_DOC)

    def test_engine_files_are_loaded_by_both_blender_paths(self):
        root = Path(__file__).resolve().parent.parent / "plugins"
        for f in ("_blender_scene.py", "_blender_live_addon.py"):
            self.assertIn('"_blender_modern.py"', (root / f).read_text(encoding="utf8"))
        self.assertIn("outdoor(plan=plan)", (root / "blender_studio.py").read_text(encoding="utf8"))


@unittest.skipUnless(shutil.which("blender"), "Blender binary required")
class ModernVilla(unittest.TestCase):
    setUp, tearDown, build = Buildings.setUp, Buildings.tearDown, Buildings.build

    def test_modern_villa_has_every_part_it_asked_for(self):
        report = self.build(VILLA, "modern-villa")
        self.assertEqual(report["issues"], [])
        names = [o[0] for o in report["objects"]]

        def has(prefix):
            return any(n.startswith(prefix) for n in names)
        for part in ("Saçak 1", "Saçak 2", "Cephe çerçevesi", "Ahşap jaluzi 1", "Havuz suyu", "Havuz kabuğu",
                     "Havuz harpuştası", "Taşma kanalı", "Dış teras", "Şezlong 4", "Ağaç 5 taç", "Çit 1",
                     "Saksı 1", "Giriş yolu", "Zemin kaplaması Salon 0", "Arazi"):
            self.assertTrue(has(part), part)
        # the sun stands before the front (-y), left of it, as the sky shows it: it stood behind the house and every front lay in shade
        import math

        from plugins import blender_studio as studio
        folder = Path(self.tmp.name) / "modern-villa"
        look = Path(self.tmp.name) / "bak"
        look.mkdir()
        sun = next(d for d in studio.invoke(studio.executable(), folder / "scene.blend", look, "inspect")["details"] if d["name"].startswith("Güneş"))
        tilt, turn = math.radians(sun["rotation_deg"][0]), math.radians(sun["rotation_deg"][2])
        travels = (-math.sin(turn) * math.sin(tilt), math.cos(turn) * math.sin(tilt), -math.cos(tilt))
        self.assertGreater(travels[1], 0.3)
        self.assertGreater(travels[0], 0.1)
        self.assertLess(travels[2], -0.3)
        leaves = next(o for o in report["objects"] if o[0] == "Ağaç 1 taç")
        self.assertTrue(leaves)

    def test_no_pool_no_trees_unless_asked(self):
        plain = {k: v for k, v in VILLA.items() if k not in ("pool", "landscape", "terrace")}
        report = self.build(plain, "modern-bare")
        names = [o[0] for o in report["objects"]]
        for part in ("Havuz", "Ağaç", "Şezlong", "Çit", "Dış teras"):
            self.assertFalse(any(n.startswith(part) for n in names), part)
        self.assertTrue(any(n.startswith("Saçak") for n in names))


if __name__ == "__main__":
    unittest.main()
