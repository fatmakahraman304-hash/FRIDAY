"""ÖZELLİK KATALOĞU: every feature of the A–Z list is reachable (tool + action registered, code present) and
appears in the system audit; the offline attempts succeed."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import feature_catalog as fc
from core import system_audit as sa


class Catalog(unittest.TestCase):
    def test_nothing_is_disconnected(self):
        broken = []
        for title, fn in fc.items():
            status, detail, _fix = fn()
            if status == fc.FAIL:
                broken.append(f"{title}: {detail}")
        self.assertEqual(broken, [])

    def test_every_section_of_the_list_is_there(self):
        letters = [letter for letter, _s, _f in fc.CATALOG]
        self.assertEqual(letters[:26], [chr(c) for c in range(ord("A"), ord("Z") + 1)])
        self.assertIn("AA", letters)
        self.assertIn("AB", letters)
        self.assertGreaterEqual(fc.count(), 140)

    def test_catalog_is_a_group_of_the_audit_with_areas(self):
        items = sa.plan(components=False, devices=False, jobs=False)
        cat = [t for g, t, _f in items if g == sa.G_CAT]
        self.assertEqual(len(cat), fc.count())
        self.assertIn(sa.G_CAT, sa.GROUPS)
        for t in cat:
            self.assertIn(sa.area_of({"group": sa.G_CAT, "title": t}), sa.AREAS)

    def test_a_missing_tool_or_action_is_reported_as_broken(self):
        status, detail, _ = fc.check_feature(["tool:there_is_no_such_tool"])
        self.assertEqual(status, fc.FAIL)
        self.assertIn("KOPUK", detail)
        status, detail, _ = fc.check_feature(["tool:normal_map/fly_to_the_moon"])
        self.assertEqual(status, fc.FAIL)

    def test_missing_package_gives_the_install_line(self):
        status, _detail, fix = fc.check_feature(["pkg:surely_not_installed_pkg=surely-not"])
        self.assertEqual(status, fc.WARN)
        self.assertIn("cmd› py -m pip install surely-not", fix)

    def test_document_matches_the_catalog(self):
        from pathlib import Path
        doc = (Path(fc.ROOT) / "docs" / "FRIDAY_OZELLIKLER.md").read_text(encoding="utf-8")
        self.assertEqual(doc.strip(), fc.markdown().strip())


if __name__ == "__main__":
    unittest.main()
