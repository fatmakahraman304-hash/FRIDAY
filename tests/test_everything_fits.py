"""Words that fit where they are drawn, on a laptop's 1366 × 768 too: no button cut in its middle, no name under another node."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from gui import control_center, providers_panel

APP = QApplication.instance() or QApplication([])


def cut(root) -> list[str]:
    """Buttons narrower or flatter than their words, and texts taller than their place."""
    out = []
    for b in root.findChildren(QAbstractButton):
        if b.isVisibleTo(root) and b.text() and isinstance(b, QPushButton) and type(b).__name__ != "IconButton":
            if b.sizeHint().width() > b.width() + 2 or b.height() < b.fontMetrics().height() + 2:
                out.append(f"{b.text()}: {b.width()}×{b.height()}, {b.sizeHint().width()} ister")
    for t in root.findChildren(QLabel):
        if t.isVisibleTo(root) and t.wordWrap() and t.text() and t.heightForWidth(t.width()) > t.height() + 4:
            out.append(f"{t.text()[:50]}: {t.height()} < {t.heightForWidth(t.width())}")
    return out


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

    def test_the_connections_page_the_board_and_the_desk(self):
        from gui.chess_panel import ChessPanel
        from gui.holo_desk import HoloDesk
        from gui.location_map import LocationPanel
        for make, size in ((control_center.ControlCenter, (1340, 560)), (ChessPanel, (1340, 560)), (HoloDesk, (1340, 560)), (lambda: LocationPanel(auto_start=False), (330, 190))):
            w = self.shown(make(), *size)
            self.assertEqual(cut(w), [], type(w).__name__)

    def test_a_choice_shows_its_whole_explanation(self):
        words = "Tek bir bağlantıyla sesin, asistanın sesi, konuşma metni ve araçlar birlikte çalışır. " * 3
        page = QWidget()
        rows = QVBoxLayout(page)
        card = providers_panel._Card("BAŞLIK", words)
        rows.addWidget(card)
        rows.addWidget(QLabel("altı"), 1)
        self.shown(page, 300, 400)
        body = card.findChildren(QLabel)[1]
        self.assertGreaterEqual(body.height() + 2, body.heightForWidth(body.width()))
        pressed = mock.Mock()
        card.clicked.connect(pressed)
        card.click()
        pressed.assert_called_once()

    def test_the_studio_opens_in_fridays_colours(self):
        from gui.thinking_studio_panel import ThinkingStudioDialog
        from gui.theme import C
        w = ThinkingStudioDialog(None, mock.Mock())
        self.addCleanup(w.deleteLater)
        self.assertIn(C.DARK, w.styleSheet())
        w.toggle_theme()
        self.assertIn("#f2f5f8", w.styleSheet())


if __name__ == "__main__":
    unittest.main()
