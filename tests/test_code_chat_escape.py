"""Esc inside FRIDAY's window: one press does one thing, and the running work is stopped before the screen closes."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class EscapeInsideFriday(unittest.TestCase):
    def test_one_press_one_step(self):
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"HOME": home, "USERPROFILE": home, "LOCALAPPDATA": home}):
            from gui import ui_tour
            from gui.window import MainWindow
            w = MainWindow("")
            try:
                w._close_setup()
                w._ready = True
                w.show()
                w.activateWindow()
                w._code_chat_command("open", {})
                view = w._code_chat

                def press():
                    ui_tour.pump(0.1)
                    ui_tour._type(w, "Escape")
                    ui_tour.pump(0.1)

                for _ in range(2):                                    # a new size, a card that opens: the dock is laid out again, and stays under
                    w._fit_side_columns()
                    ui_tour.pump(0.1)
                    middle = w._dock.geometry().center()
                    on_top = w.centralWidget().childAt(middle)
                    self.assertTrue(on_top is view or view.isAncestorOf(on_top), type(on_top).__name__)
                    w._set_card_open(w._left_panel, True)
                w._set_card_open(w._left_panel, False)

                view.show_settings()
                press()
                self.assertIsNone(view.page)
                self.assertFalse(view.isHidden())

                view.entry.setFocus()
                view.entry.setPlainText("")
                QTest.keyClicks(view.entry, "/")
                self.assertTrue(view.entry.menu_open)
                press()
                self.assertFalse(view.entry.menu_open)
                self.assertFalse(view.isHidden())

                real = view.session
                view.session = SimpleNamespace(busy=True)
                with patch.object(view, "stop") as stop:
                    press()
                view.session = real
                stop.assert_called_once()
                self.assertFalse(view.isHidden())

                press()
                self.assertTrue(view.isHidden())
                w._fit_side_columns()
                on_top = w.centralWidget().childAt(w._dock.geometry().center())
                self.assertTrue(on_top is w._dock or w._dock.isAncestorOf(on_top))
            finally:
                w.close()
                w.deleteLater()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
