"""Bigger centre: compact workspace chrome, bars on one row, no stale web cache."""
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent


class Css(unittest.TestCase):
    def test_compact_rules_present(self):
        css = (ROOT / "integrations/workspace/dist/friday.css").read_text(encoding="utf-8")
        self.assertIn("Bigger centre", css)
        self.assertIn("#content.reference-code-content{display:flex", css)
        self.assertEqual(css.count("{"), css.count("}"))


class StaticCache(unittest.TestCase):
    def test_static_files_are_revalidated(self):
        src = (ROOT / "integrations/workspace/server.py").read_text(encoding="utf-8")
        self.assertIn("'Cache-Control', 'no-cache'", src)


class OneRow(unittest.TestCase):
    def test_full_page_puts_rail_beside_talk_bar(self):
        from PyQt6.QtWidgets import QApplication, QLabel
        app = QApplication.instance() or QApplication([])
        from gui.window import MainWindow
        w = MainWindow("")
        w._close_setup()
        w._overlay.hide()
        w.resize(1920, 1040)
        w.show()
        for _ in range(5):
            app.processEvents()
        w._fit_side_columns()
        stacked = w._rose_rail.geometry().bottom() < w._dock.geometry().top()
        self.assertTrue(stacked)                                  # home: rail above the talk bar
        page = QLabel("sayfa")
        w._hud_cam_stack.addWidget(page)
        w._hud_cam_stack.setCurrentWidget(page)
        w._fit_side_columns()
        self.assertLess(w._rose_rail.geometry().right(), w._dock.geometry().left())
        self.assertGreater(w._rose_rail.geometry().bottom(), w._dock.geometry().top())
        w.close()


if __name__ == "__main__":
    unittest.main()
