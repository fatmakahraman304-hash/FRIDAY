"""A window left open for days: opening and closing the same panel again and again leaves nothing behind."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import QApplication

from gui import ui_tour
from gui.window import MainWindow

APP = QApplication.instance() or QApplication([])


class LongUse(unittest.TestCase):
    def test_closed_panels_do_not_pile_up(self):
        with mock.patch("core.wake_word.is_ready", return_value=False), mock.patch.object(MainWindow, "_check_config", lambda self: True):
            window = MainWindow("")
            self.addCleanup(window.deleteLater)
            window._ready = True
            window.resize(1366, 728)
            window.show()
            ui_tour.pump(0.3)
            for opener in (window._open_audio_devices, window._open_providers, window._open_customize, window._open_plugin_manager, window._open_plugin_settings):
                counts = []
                for _ in range(8):
                    opener()
                    ui_tour.pump(0.02)
                    window.close_all()
                    ui_tour.pump(0.02)
                    APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)      # the program's own loop does this by itself
                    counts.append(len(window.centralWidget().findChildren(QObject)))
                self.assertLessEqual(counts[-1], counts[3], (opener.__name__, counts))
            window.close()


if __name__ == "__main__":
    unittest.main()
