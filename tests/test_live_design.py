"""Designing while he looks on: the plan drawn line by line, the building put together in Blender."""
import importlib.util
import os
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from core import arch_office as ao, live_plan
from plugins import architect, blender_studio as studio

ROOT = Path(__file__).resolve().parent.parent


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheet = ao.drawing_set(dict(architect.SAMPLE))[0]
        cls.plan = live_plan.steps(cls.sheet)

    def test_everything_on_the_sheet_and_nothing_else_in_order(self):
        words = [w for w, _r in self.plan["steps"]]
        self.assertEqual(words, [w for w in live_plan.ORDER if w in words])
        self.assertLess(words.index("Duvarlar"), words.index("Kapı ve pencereler"))
        self.assertEqual(words[-1], "Ölçüler")
        mine = Counter(s[0] for _w, r in self.plan["steps"] for s in r)
        self.assertEqual(mine, Counter(k for k, _l, _d in ao.flat_items(self.sheet)))

    def test_the_window_draws_it_all_and_tells_when_it_stands(self):
        from PyQt6.QtWidgets import QApplication

        from gui.live_plan import LivePlan
        app = QApplication.instance() or QApplication([])
        w, told = LivePlan(3.0), []
        w.on_done = lambda: told.append(1)
        w.play([self.plan, self.plan])
        w.timer.stop()
        half = 0
        for i in range(400):
            w._tick()
            half = w.sheet.done if i == 40 else half
            if told:
                break
        self.assertTrue(0 < half < len(w.sheet.flat))
        self.assertEqual((w.at, w.sheet.done, told), (1, len(w.sheet.flat), [1]))
        w.again()
        self.assertEqual((w.at, w.sheet.done), (0, 0))
        w.finish()
        self.assertEqual((w.sheet.done, told), (len(w.sheet.flat), [1]))
        w.close()
        app.processEvents()

    def test_a_new_sheet_is_drawn_live_an_old_one_is_shown(self):
        seen = []
        player = SimpleNamespace(show_image=lambda *a: seen.append(("resim", *a)), show_drawing=lambda plans, picture, title: seen.append(("çizim", len(plans), picture)))
        files = {"pngs": [(self.sheet.title, Path("a.png"))], "drawings": [self.sheet]}
        architect._show(player, files)
        architect._show(player, {"pngs": files["pngs"]})
        self.assertEqual([s[0] for s in seen], ["çizim", "resim"])
        self.assertEqual(seen[0][1:], (1, "a.png"))


class Building(unittest.TestCase):
    def test_the_order_of_building(self):
        with mock.patch.dict("sys.modules", {"bpy": mock.MagicMock()}):
            spec = importlib.util.spec_from_file_location("addon_for_test", ROOT / "plugins" / "_blender_live_addon.py")
            addon = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(addon)
        parts = [("Sandalye 0-8", .2), ("Villa çatısı parapet", 6.9), ("Pencere front 0-2", .2), ("Dış duvar right 1", 3.5), ("İç duvar 0-4", .2), ("Dış duvar left 0", .2), ("Döşeme 1", 3.2),
                 ("Ağaç 3", 0), ("İç kapı 0-1-1", .2), ("Arazi", -.1), ("Döşeme 0", 0), ("Merdiven 0", .2)]
        got = [n for n, _z in sorted(parts, key=lambda p: addon.order_of(*p)[0])]
        self.assertEqual(got, ["Arazi", "Döşeme 0", "Dış duvar left 0", "İç duvar 0-4", "Merdiven 0", "Sandalye 0-8", "Döşeme 1", "Dış duvar right 1", "Villa çatısı parapet",
                               "Pencere front 0-2", "İç kapı 0-1-1", "Ağaç 3"])      # the furniture while its storey is open above
        self.assertEqual(addon.order_of("Armatür 0-1", 2.6)[1], "Tavan ve aydınlatma (zemin kat)")
        self.assertEqual(addon.order_of("Dış duvar right 1", 3.5)[1], "Dış duvarlar (1. kat)")
        self.assertEqual(addon.handle({"token": "x"}), {"ok": False, "error": "token"})

    def test_it_is_only_shown_where_somebody_looks_on(self):
        from plugins import _blender_live as live
        player = SimpleNamespace(write_log=lambda _t: None)
        with mock.patch.object(live, "window", return_value=True) as window, mock.patch.object(live, "show", return_value=True) as show:
            self.assertFalse(studio._watch("blender", "a.blend", None))
            self.assertFalse(window.called)
            self.assertTrue(studio._watch("blender", "a.blend", player))
            show.assert_called_once()
        said = []
        with mock.patch.object(live, "call", return_value={"ok": False, "error": "KAYDEDILMEMIS"}):
            self.assertFalse(live.show("a.blend", SimpleNamespace(write_log=said.append)))
        self.assertIn("kaydetmediğin", said[0])                       # his own unsaved work is left alone


if __name__ == "__main__":
    unittest.main()
