import os
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class HudFrameRate(unittest.TestCase):
    def test_full_rate_only_while_active(self):
        from gui import hud
        cls = next(c for c in vars(hud).values() if isinstance(c, type) and hasattr(c, "_frame_interval"))
        o = cls.__new__(cls)
        o.speaking, o._visemes, o._live_amp, o.state = False, None, 0.0, "SPEAKING"
        o._opening, o._reactor = None, mock.Mock(cost=0.005)
        front = mock.patch.object(cls, "_in_front", return_value=True)
        front.start()
        self.addCleanup(front.stop)
        with mock.patch.object(cls, "_on_battery", return_value=False):
            self.assertEqual(o._frame_interval(), 16)
            o.state = "TEXT_READY"
            self.assertEqual(o._frame_interval(), 16)          # just stopped: still smooth for a moment
            o._busy_at = time.time() - 10
            self.assertEqual(o._frame_interval(), 33)
            o._busy_at = time.time() - 300
            self.assertEqual(o._frame_interval(), 66)
        o.state = "LISTENING"
        with mock.patch.object(cls, "_on_battery", return_value=True):
            self.assertEqual(o._frame_interval(), 33)          # never 60 Hz on battery

        # the user works in Chrome: half the pictures, unless she speaks; and a computer that draws slowly gets room to breathe
        with mock.patch.object(cls, "_on_battery", return_value=False), mock.patch.object(cls, "_in_front", return_value=False):
            self.assertEqual(o._frame_interval(), 66)
            o.speaking = True
            self.assertEqual(o._frame_interval(), 16)
            o.speaking = False
        with mock.patch.object(cls, "_on_battery", return_value=True):
            o._reactor.cost = 0.025
            self.assertEqual(o._frame_interval(), 50)

    def test_a_listening_friday_on_battery_is_painted_thirty_times_a_second(self):
        """She showed ten pictures a second there: the timer had slowed down, and two of three of its steps were left out on top of it."""
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.hud import HudCanvas
        w = HudCanvas()
        w.end_opening()
        w._reactor.born, w._reactor.dying = 1.0, False                      # the opening has played, whether or not this process already showed one
        w._tmr.stop()
        w.state, w.speaking = "LISTENING", False
        painted, ordered = [], []
        with mock.patch.object(HudCanvas, "_on_screen", return_value=True), mock.patch.object(HudCanvas, "_in_front", return_value=True), \
                mock.patch.object(HudCanvas, "update", lambda _s: painted.append(1)):
            for apart in (False, True):                                     # drawn here, or ordered from gui/drawn_apart.py when it is up
                w._sheet.ask = lambda *_a, _apart=apart, **_k: _apart and not ordered.append(1)
                for battery, steps in ((True, 30), (False, 60)):            # the steps the timer makes in one second
                    with mock.patch.object(HudCanvas, "_on_battery", return_value=battery):
                        w._step()
                        painted.clear()
                        ordered.clear()
                        for _ in range(steps):
                            w._step()
                        self.assertEqual(len(ordered if apart else painted), 30, f"pilde: {battery}, ayrı çizilen: {apart}")
        app.processEvents()

    def test_a_long_answer_is_written_out_quickly(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.widgets import LogWidget
        log = LogWidget()
        text = "Yeraltı dizisinin üçüncü bölümü açıldı patron. " * 40
        log.append_log("FRIDAY: " + text)
        app.processEvents()
        log._tmr.stop()
        steps = 0
        while log._pos < len(log._text):
            log._step()
            steps += 1
        self.assertLess(steps, 200)                                            # a few seconds; it was a step a letter
        self.assertIn(text.strip(), log.toPlainText())
