"""ARC MAVİ: the arc-reactor core and the hex + data-stream backdrop."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from gui.reactor import ArcReactor
from gui.theme import C

STATES = ("IDLE", "LISTENING", "SPEAKING", "THINKING", "PROCESSING", "SLEEPING", "TEXT_READY")


def _paint(core, size=360, r=130, amp=.4):
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(QColor(C.BG))
    p = QPainter(img)
    try:
        core.paint(p, size / 2, size / 2, r, QColor(C.PRI), QColor(C.ACC), QColor(C.WHITE), amp, True,
                   amber=QColor(C.ACC))
    finally:
        p.end()
    return img


class ReactorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_load_is_normalised_and_eased(self):
        c = ArcReactor()
        c.set_load(150, "x")
        self.assertEqual((c._cpu_t, c._ram_t), (1.0, 0.0))
        c.set_load(40, 0.25)
        self.assertAlmostEqual(c._cpu_t, .40)
        self.assertAlmostEqual(c._ram_t, .25)
        for _ in range(100):
            c.step(.05, False, False, False, state="IDLE")
        self.assertAlmostEqual(c.cpu, .40, places=2)
        self.assertAlmostEqual(c.ram, .25, places=2)

    def test_load_arcs_are_drawn_where_the_load_says(self):
        c = ArcReactor()
        c.born = 1.0
        c.labels = False
        c.cpu, c.ram = .25, 0.0
        img = _paint(c)
        cx = cy = 180
        rad = 130 * .855
        # 25 % clockwise from 12 o'clock: lit at 1:30, dark at 7:30
        lit = img.pixelColor(round(cx + rad * .7071), round(cy - rad * .7071))
        dark = img.pixelColor(round(cx - rad * .7071), round(cy + rad * .7071))
        self.assertGreater(lit.lightness(), dark.lightness() + 40)

    def test_every_state_paints_and_never_raises(self):
        for st in STATES:
            for muted in (False, True):
                c = ArcReactor()
                for _ in range(40):
                    c.step(.05, st == "SPEAKING", st in ("THINKING", "PROCESSING"), muted, state=st, amp=.7)
                img = _paint(c)
                self.assertNotEqual(img.pixelColor(180, 180), QColor(C.BG), (st, muted))

    def test_ripples_never_go_negative(self):
        c = ArcReactor()
        for _ in range(400):
            c.step(.1, True, False, False, state="LISTENING", amp=1.0)
            _paint(c, size=120, r=40)

    def test_forms_on_start_and_drains_on_close(self):
        c = ArcReactor()
        self.assertEqual(c.grown(), 0.0)
        for _ in range(40):
            c.step(.1, False, False, False)
        self.assertEqual(c.grown(), 1.0)
        c.collapse()
        for _ in range(20):
            c.step(.1, False, False, False)
        self.assertEqual(c.grown(), 0.0)


class BackdropTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_hud_draws_reactor_hexes_and_streams(self):
        from gui.hud import HudCanvas
        w = HudCanvas("")
        w.hud_style = "core"
        w.resize(1280, 800)
        w.state = "LISTENING"
        w._reactor.born = 1.0
        w._reactor.set_load(30, 60)
        img = w.grab().toImage()
        self.assertEqual(img.width() > 0, True)
        # the backdrop is not flat: hex lines near the core lift some pixels above the ground
        bg = QColor(C.BG)
        varied = sum(1 for x in range(0, 300, 3) if img.pixelColor(x + 150, 120) != bg)
        self.assertGreater(varied, 20)
        lines = w._stream_lines()
        self.assertTrue(any(l.startswith("İŞL") for l in lines))
        self.assertTrue(any(l.startswith("BEL") for l in lines))
        self.assertIsNotNone(w._streams)        # the data columns were painted


if __name__ == "__main__":
    unittest.main()
