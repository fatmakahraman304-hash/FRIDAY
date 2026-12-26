"""The three cores: what moves on them means something, and each is a picture of its own."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from core import look
from gui.reactor import FRAME, SCALE, ArcReactor, motion_targets

STATES = ("IDLE", "LISTENING", "SPEAKING", "THINKING", "PROCESSING", "SLEEPING", "TEXT_READY")


def picture(core, size=300, muted=False):
    img = QImage(size, size, QImage.Format.Format_RGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    core.paint(p, size / 2, size / 2, size / 2 / FRAME, muted=muted)
    p.end()
    return np.array(img.constBits().asarray(img.sizeInBytes()), dtype=np.int16).reshape(size, size, 4)[..., :3]


def grown(kind="kor", **pose):
    core = ArcReactor(kind)
    core.born = 1.0
    for k, v in pose.items():
        setattr(core, k, v)
    return core


class Cores(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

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

    def test_load_is_normalised_and_eased(self):
        c = ArcReactor()
        c.set_load(150, "x")
        self.assertEqual((c._cpu_t, c._ram_t), (1.0, 0.0))
        c.set_load(40, 0.25)
        for _ in range(100):
            c.step(.05, False, False, False, state="IDLE")
        self.assertAlmostEqual(c.cpu, .40, places=2)
        self.assertAlmostEqual(c.ram, .25, places=2)

    def test_a_frozen_window_coming_back_does_not_jump(self):
        c = ArcReactor()
        before = c.flow
        c.step(60.0, False, True, False, state="THINKING")
        self.assertLessEqual(c.flow - before, .15)

    def test_muted_and_asleep_ignore_the_voice(self):
        for muted, state in ((True, "LISTENING"), (False, "SLEEPING"), (False, "TEXT_READY")):
            a, b = ArcReactor(), ArcReactor()
            a.step(.1, False, False, muted, state=state, amp=0.0)
            b.step(.1, False, False, muted, state=state, amp=1.0)
            self.assertEqual((a.flow, a._energy, a._amp), (b.flow, b._energy, b._amp))

    def test_every_core_in_every_state(self):
        for kind in look.NAMES:
            for st in STATES:
                c = grown(kind)
                for _ in range(3):
                    c.step(.05, st == "SPEAKING", st in ("THINKING", "PROCESSING"), False, state=st, amp=.7)
                self.assertGreater(picture(c)[140:160, 140:160].mean(), 90, (kind, st))

    def test_each_core_has_its_own_light(self):
        r, g, b = {}, {}, {}
        for kind in look.NAMES:
            b[kind], g[kind], r[kind] = picture(grown(kind)).mean((0, 1))
        self.assertGreater(r["kor"], b["kor"])
        self.assertGreater(b["buz"], r["buz"] * 2)
        self.assertGreater(b["mor"], g["mor"])
        self.assertGreater(r["mor"], g["mor"])

    def test_the_outer_arcs_show_the_load_and_the_ring_the_voice(self):
        size = 300
        y, x = np.mgrid[0:size, 0:size]
        far = np.hypot(x - size / 2, y - size / 2) / (size * SCALE)
        rest = picture(grown())
        for pose, near, to in ((dict(cpu=.9), 1.70, 1.80), (dict(ram=.9), 1.79, 1.88), (dict(_amp=.9), 1.52, 1.60)):
            ring = (far > near) & (far < to)
            self.assertGreater(picture(grown(**pose))[ring].mean(), rest[ring].mean() * 1.1, pose)

    def test_muted_is_dimmer(self):
        self.assertLess(picture(grown(), muted=True).mean(), picture(grown()).mean() * .6)

    def test_forms_on_start_and_drains_on_close(self):
        c = ArcReactor()
        self.assertEqual(c.grown(), 0.0)
        self.assertEqual(picture(c).max(), 0)
        for _ in range(40):
            c.step(.1, False, False, False)
        self.assertEqual(c.grown(), 1.0)
        c.collapse()
        for _ in range(20):
            c.step(.1, False, False, False)
        self.assertEqual(c.grown(), 0.0)

    def test_a_slow_computer_gets_a_smaller_picture(self):
        c = ArcReactor()
        first = c.most
        for _ in range(60):
            c._pace(.05)
        self.assertLess(c.most, first)
        self.assertGreaterEqual(c.most, 300)


class Centre(unittest.TestCase):
    """The middle of the window: the opening, what she says, and the core beside a page."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def hud(self):
        from gui.hud import HudCanvas
        w = HudCanvas("")
        w.hud_style = "core"
        w.resize(1200, 700)
        w._tmr.stop()
        self.addCleanup(w.close)
        return w

    def test_the_opening_runs_ends_and_calls_back_once(self):
        from unittest.mock import patch

        from gui import hud as module
        w, calls = self.hud(), []
        w.opened = lambda: calls.append(1)
        w.show()
        with patch.object(module.time, "time", return_value=1000.0):
            w.start_opening()
            w._step()
        self.assertTrue(w.opening())
        self.assertFalse(w.grab().isNull())
        with patch.object(module.time, "time", return_value=1000.0 + module.OPENING + 1):
            w._step()
        self.assertFalse(w.opening())
        w.end_opening()
        self.assertEqual(calls, [1])
        self.assertIsNone(w._reactor.progress)
        self.assertEqual(w._reactor.born, 1.0)

    def test_a_click_ends_the_opening(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        w = self.hud()
        w.show()
        w.start_opening()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        self.assertFalse(w.opening())

    def test_what_she_says_is_written_only_while_she_says_it(self):
        w = self.hud()
        w.show()
        w._reactor.born = 1.0
        w.caption, w.speaking = "Üst kata güneş kırıcı koydum.", True
        for _ in range(30):
            w._step()
            w._step_t -= .05
        shown = w._caption_a
        w.show_caption = False
        for _ in range(200):
            w._step()
            w._step_t -= .05
        self.assertGreater(shown, w._caption_a)

    def test_the_core_beside_a_page_is_the_same_core(self):
        from gui.hud import SideCore
        w = self.hud()
        side = SideCore(w)
        side._tmr.stop()
        self.addCleanup(side.close)
        self.assertIs(side._reactor, w._reactor)
        self.assertIs(side._avatar, w._avatar)
        w.speaking, w.state = True, "SPEAKING"
        side.resize(300, 500)
        side.show()
        side._step()
        self.assertEqual((side.speaking, side.state), (True, "SPEAKING"))


if __name__ == "__main__":
    unittest.main()
