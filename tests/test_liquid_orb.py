"""The liquid orb: motion follows the real state and voice, never wall-clock jumps; each state reads differently."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from gui.orb import LiquidOrb, motion_targets
from gui.theme import C


class Motion(unittest.TestCase):
    def test_states_have_distinct_energy(self):
        idle = motion_targets(False, False, False, "IDLE", 0)
        sleep = motion_targets(False, False, False, "SLEEPING", 0)
        listen = motion_targets(False, False, False, "LISTENING", .5)
        speak = motion_targets(True, False, False, "SPEAKING", .5)
        think = motion_targets(False, True, False, "THINKING", 0)
        self.assertLess(sleep[0], idle[0])
        self.assertLess(idle[0], listen[0])
        self.assertLess(listen[0], speak[0])
        self.assertLess(speak[0], think[0])
        self.assertLess(sleep[1], idle[1])

    def test_eases_and_clamps_elapsed_time(self):
        o = LiquidOrb()
        o.step(.016, False, True, False, state="THINKING")
        self.assertGreater(o._rate, .26)
        self.assertLess(o._rate, 1.40)
        before = o.flow
        o.step(60.0, False, True, False, state="THINKING")          # a frozen window coming back
        self.assertLessEqual(o.flow - before, .15)

    def test_muted_and_asleep_ignore_the_voice(self):
        for muted, state in ((True, "LISTENING"), (False, "SLEEPING"), (False, "TEXT_READY")):
            a, b = LiquidOrb(), LiquidOrb()
            a.step(.1, False, False, muted, state=state, amp=0.0)
            b.step(.1, False, False, muted, state=state, amp=1.0)
            self.assertEqual((a.flow, a._energy, a._amp), (b.flow, b._energy, b._amp))

    def test_listening_makes_ripples_and_thinking_sparks(self):
        o = LiquidOrb()
        for _ in range(40):
            o.step(.05, False, False, False, state="LISTENING", amp=.3)
        self.assertTrue(o._ripples)
        t = LiquidOrb()
        for _ in range(40):
            t.step(.05, False, True, False, state="THINKING")
        self.assertGreater(t._think, .8)

    def test_voice_swells_the_outline(self):
        quiet, loud = LiquidOrb(), LiquidOrb()
        for _ in range(30):
            quiet.step(.05, True, False, False, state="SPEAKING", amp=0.0)
            loud.step(.05, True, False, False, state="SPEAKING", amp=1.0)
        r_q = max(quiet.radius_at(a / 10, 100) for a in range(63))
        r_l = max(loud.radius_at(a / 10, 100) for a in range(63))
        self.assertGreater(r_l, r_q)


class BootAndFarewell(unittest.TestCase):
    def test_forms_on_start_and_drains_on_close(self):
        o = LiquidOrb()
        self.assertEqual(o.grown(), 0.0)
        for _ in range(40):
            o.step(.05, False, False, False, state="IDLE")
        self.assertEqual(o.born, 1.0)
        self.assertAlmostEqual(o.grown(), 1.0)
        o.collapse()
        for _ in range(15):
            o.step(.05, False, False, False, state="IDLE")
        self.assertEqual(o.born, 0.0)
        self.assertEqual(o.grown(), 0.0)

    def test_window_closes_at_once_offscreen(self):
        src = (__import__("pathlib").Path(__file__).resolve().parents[1] / "gui/window.py").read_text(encoding="utf-8")
        self.assertIn('platformName() in ("offscreen", "minimal")', src)       # tests and headless runs never wait
        self.assertIn("self.hud._reactor.collapse()", src)


class Paint(unittest.TestCase):
    def test_every_state_paints(self):
        QApplication.instance() or QApplication([])
        for state, sp, th, mu in (("IDLE", 0, 0, 0), ("LISTENING", 0, 0, 0), ("SPEAKING", 1, 0, 0),
                                  ("THINKING", 0, 1, 0), ("IDLE", 0, 0, 1)):
            o = LiquidOrb()
            for _ in range(10):
                o.step(.05, bool(sp), bool(th), bool(mu), state=state, amp=.5)
            img = QImage(240, 240, QImage.Format.Format_ARGB32)
            img.fill(QColor(C.BG))
            p = QPainter(img)
            o.paint(p, 120, 120, 70, QColor(C.PRI), QColor(C.ACC), QColor(C.WHITE), .5, bool(sp), muted=bool(mu))
            p.end()
            self.assertNotEqual(img.pixelColor(120, 120), QColor(C.BG), state)


if __name__ == "__main__":
    unittest.main()
