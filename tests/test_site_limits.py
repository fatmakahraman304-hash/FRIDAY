"""Numbers the parcel fixes are corrected by arithmetic, not by asking the model three times.

The audit on 21.12.2026: 'Ödev metninden proje' failed with "Bina yüksekliği 9.75 m — sınır 9.50 m": the model
could not fix a 25 cm overshoot in three tries. fit_site_limits lowers the storeys (≥ 2.75 m), makes a pitched
roof flat only when that is not enough, and cuts floors above max_floors."""
import json
import unittest
from unittest.mock import patch

from plugins import _blender_brain as brain
from plugins import architect
from plugins._arch_layout import Building


def plan(floors, fh, max_height, max_floors=None, roof=None):
    p = json.loads(json.dumps(architect.SAMPLE))
    p.update(floors=floors, floor_height=fh)
    if roof:
        p["roof"] = roof
    p["site"] = {"boundary": [[-30, -30], [30, -30], [30, 30], [-30, 30]], "max_height": max_height}
    if max_floors:
        p["site"]["max_floors"] = max_floors
    return p


class SiteLimits(unittest.TestCase):
    def test_a_small_overshoot_lowers_the_storeys_and_keeps_the_roof(self):
        p, notes = brain.fit_site_limits(plan(2, 3.3, 9.5))
        self.assertLessEqual(Building(p).ridge_height(), 9.5 + 1e-6)
        self.assertNotEqual(p["roof"]["type"], "flat")
        self.assertTrue(any("kat yüksekliği" in n for n in notes))

    def test_a_big_overshoot_makes_the_roof_flat(self):
        p, notes = brain.fit_site_limits(plan(3, 3.2, 9.5))
        self.assertEqual(p["roof"]["type"], "flat")
        self.assertGreaterEqual(p["floor_height"], 2.75)
        self.assertEqual(brain.check_plan(p), [])

    def test_too_many_floors_are_cut_to_the_limit(self):
        p, _ = brain.fit_site_limits(plan(4, 3.0, 20, max_floors=3))
        self.assertEqual(p["floors"], 3)
        self.assertEqual(brain.check_plan(p), [])

    def test_a_plan_within_the_limits_is_left_alone(self):
        p0 = plan(2, 3.0, 15)
        before = json.dumps(p0, sort_keys=True)
        p, notes = brain.fit_site_limits(p0)
        self.assertEqual(notes, [])
        self.assertEqual(json.dumps(p, sort_keys=True), before)

    def test_the_planner_no_longer_fails_on_a_height_overshoot(self):
        from core import gemini
        over = plan(3, 3.2, 9.5)
        with patch.object(gemini, "as_json", return_value=over):
            got = brain.make_plan("üç katlı konut, arsa yükseklik sınırı 9.50 m")
        self.assertLessEqual(Building(got).ridge_height(), 9.5 + 1e-6)
        self.assertTrue(any("Arsa sınırı" in n for n in got.get("notes", [])))


if __name__ == "__main__":
    unittest.main()
