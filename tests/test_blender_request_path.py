"""The real voice path for a building: "Blender'da havuzlu modern villa yap" → plan → engine → scene.

On the user's laptop the model returned no usable plan; FRIDAY then dropped the architecture engine and had
the model write a free-form script — a couple of boxes, spheres and a scaled cube called 'Havuz'. Now:
  • no plan from the model → FRIDAY's own checked plan from the request's words (plugins/_arch_templates.py);
  • a building never falls back to a free-form script, and the visual judge never swaps it for one;
  • a script that forgot `import bpy` is not thrown away for it."""
import shutil
import unittest
from unittest.mock import patch

from plugins import _blender_brain as brain
from plugins._arch_templates import fallback_plan, floors_in


class Words(unittest.TestCase):
    def test_floors_pool_garden_roof_and_apartment_come_from_the_request(self):
        self.assertEqual(floors_in("üç katlı villa"), 3)
        self.assertEqual(floors_in("2 katlı ev"), 2)
        p = fallback_plan("Blender'da havuzlu iki katlı modern villa yap")
        self.assertEqual(p["floors"], 2)
        self.assertIn("pool", p)
        self.assertNotIn("landscape", p)                       # no garden unless asked
        self.assertIn("landscape", fallback_plan("bahçeli ev"))
        self.assertNotIn("pool", fallback_plan("iki katlı ev"))
        self.assertEqual(fallback_plan("kırma çatılı ev")["roof"]["type"], "hip")
        self.assertEqual(fallback_plan("6 katlı apartman")["floors"], 6)

    def test_every_fallback_plan_passes_the_checker(self):
        for req in ("villa", "tek katlı ev", "iki katlı havuzlu bahçeli villa", "üç katlı modern ev", "dört katlı villa",
                    "beşik çatılı ev", "klasik tuğla ev", "5 katlı apartman", "balkonlu 4 katlı apartman"):
            self.assertEqual(brain.check_plan(fallback_plan(req)), [], req)


class Scripts(unittest.TestCase):
    def test_forgotten_import_is_added_not_rejected(self):
        code = brain.clean_code("```python\nb = box('Masa', (1, 1, 1))\n```")
        self.assertTrue(code.startswith("import bpy"))
        self.assertEqual(brain.check_code(code), "")

    def test_a_script_that_touches_nothing_is_still_refused(self):
        self.assertNotEqual(brain.check_code("print('merhaba')\n"), "")


@unittest.skipUnless(shutil.which("blender"), "Blender binary required")
class RealPath(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from plugins import blender_studio as studio
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = studio
        self.p = [patch.object(brain, "LESSONS", Path(self.tmp.name) / "lessons.json"),
                  patch.object(studio, "ROOT", Path(self.tmp.name) / "Blender")]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.tmp.cleanup()

    def test_model_gives_no_plan_and_the_villa_still_comes_from_the_engine(self):
        from core import gemini
        from pathlib import Path
        # the model is down / answers nonsense: no plan, no look, no script
        with patch.object(gemini, "as_json", return_value=None), patch.object(gemini, "text", return_value=""), \
                patch.object(gemini, "call", return_value=None):
            out = self.studio.process("new", "Blender'da havuzlu iki katlı modern villa yap", None, "",
                                      binary=self.studio.executable(), result="save", player=None)
        self.assertNotIn("yapamadım", out.lower())
        latest = (self.studio.ROOT / "latest.txt").read_text(encoding="utf8")
        blend = self.studio.ROOT / latest / "scene.blend"
        self.assertTrue(blend.is_file(), out)
        work = Path(self.tmp.name) / "v"
        work.mkdir()
        rep = self.studio.invoke(self.studio.executable(), blend, work, "inspect")
        names = rep.get("names") or [n for n, _t in rep["objects"]]
        for part in ("Dış duvar", "Saçak", "Cephe çerçevesi", "Havuz suyu", "Dış teras"):
            self.assertTrue(any(n.startswith(part) for n in names), f"{part}: {names[:30]}")
        for junk in ("Ust_Kat", "Ağaç_1", "Cam_Cephe"):
            self.assertNotIn(junk, names)
        keep = __import__("os").environ.get("BLENDER_RENDER_DIR")
        if keep:                                                # the picture, for the Windows run's results
            shots = Path(self.tmp.name) / "shots"
            shots.mkdir()
            rep = self.studio.invoke(self.studio.executable(), blend, shots, "views", w=960, h=540, samples=24)
            Path(keep).mkdir(parents=True, exist_ok=True)
            for i, (_n, path) in enumerate(rep.get("views", [])[:2]):
                shutil.copy(path, Path(keep) / f"sesle-villa-{i + 1}.png")


if __name__ == "__main__":
    unittest.main()
