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
