"""Words that fit where they are drawn, on a laptop's 1366 × 768 too: no button cut in its middle, no name under another node."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from gui import brains_view, control_center
from gui.ui_tour import cut_words

APP = QApplication.instance() or QApplication([])


class Fits(unittest.TestCase):
    def shown(self, w, *size):
        w.resize(*size)
        w.show()
        for _ in range(4):
            APP.processEvents()
        self.addCleanup(w.deleteLater)
        return w

    def test_no_node_stands_on_another(self):
        net = control_center.NetworkCanvas()
        self.addCleanup(net.deleteLater)
        for size in ((780, 430), (960, 415), (1100, 500), (1385, 640), (1900, 900)):
            net.resize(*size)
            net._layout()
            spots = list(net._pos.items())
            for i, (a, p) in enumerate(spots):
                self.assertTrue(36 <= p.x() <= size[0] - 36 and 20 <= p.y() <= size[1] - 85, (size, a))
                self.assertGreater(((p.x() - net._core.x()) ** 2 + (p.y() - net._core.y()) ** 2) ** .5, net._core_r + 12, (size, a))
                for b, q in spots[i + 1:]:
                    self.assertFalse(abs(p.x() - q.x()) < 76 and abs(p.y() - q.y()) < 62, (size, a, b))

    def test_the_connections_page_and_the_desk(self):
        from gui.holo_desk import HoloDesk
        from gui.location_map import LocationPanel
        for make, size in ((control_center.ControlCenter, (1340, 560)), (HoloDesk, (1340, 560)), (lambda: LocationPanel(auto_start=False), (330, 190))):
            w = self.shown(make(), *size)
            self.assertEqual(cut_words(w), [], type(w).__name__)

    def test_with_wider_letters_too(self):
        """Another computer's letters are wider (a Windows without Segoe UI, a bigger text size): the buttons grow with their words."""
        from gui import overlays, style

        def wide(make):
            def font(*a, **k):
                f = make(*a, **k)
                f.setStretch(130)
                return f
            return font
        with mock.patch.object(overlays, "hud_font", wide(style.hud_font)), mock.patch.object(control_center, "px_font", wide(style.px_font)):
            for make, size in ((control_center.ControlCenter, (1340, 560)), (overlays.SetupOverlay, (460, 440))):
                w = self.shown(make(), *size)
                self.assertEqual(cut_words(w), [], type(w).__name__)

    def test_the_tour_sees_a_cut_word(self):
        page = QWidget()
        button, text = QPushButton("‹  ANA EKRAN", page), QLabel("uzun bir açıklama " * 12, page)
        text.setWordWrap(True)
        text.setGeometry(0, 40, 200, 18)
        button.setGeometry(0, 0, 40, 30)
        self.shown(page, 300, 200)
        self.assertEqual(len(cut_words(page)), 2)
        button.setGeometry(0, 0, 200, 30)
        text.setGeometry(0, 40, 280, 160)
        self.assertEqual(cut_words(page), [])

    def test_the_line_of_brains(self):
        from gui.settings_page import Toggle
        view = brains_view.BrainsView(Toggle, mock.Mock())
        for node in view.nodes.values():
            node.unfold(True)
        self.shown(view, 760, 1400)
        self.assertEqual(cut_words(view), [])


if __name__ == "__main__":
    unittest.main()
