"""26.12.2026, the owner: "uyu" sent her into a meeting instead of to sleep, and no snap of the fingers woke her from there."""
import asyncio
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from core import quiet
from core.trials import voice
from tests._main_import import load_main

SNAPS = np.load(Path(voice.__file__).with_name("snaps.npy")).astype(float) / 20000


class Asleep(unittest.TestCase):
    def setUp(self):
        self.main = load_main()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(quiet, "STATE_PATH", Path(tmp.name) / "q.json"), mock.patch("core.sync_hub.set_active"), mock.patch("core.sync_hub.claim")):
            p.start()
            self.addCleanup(p.stop)
        f = self.f = self.main.FridayLive.__new__(self.main.FridayLive)
        f.ui = mock.Mock(muted=False)
        f._awake, f._is_speaking, f._quiet_slept, f._wake_enabled = True, False, False, False
        f._snap_detector = f._wake_detector = f.audio_in_queue = None
        f._speaking_lock = threading.Lock()
        f.set_speaking = f.interrupt = mock.Mock()
        f._last_user_text, f._last_user_at, f._last_user_speech = "", 0.0, 0.0

    def hear(self, *at):
        """These seconds have a snap in them; as the microphone's callback does it."""
        rng = np.random.default_rng(3)
        sound = rng.normal(size=16000 * 5) * 20
        for t in at:
            sound[int(t * 16000):int(t * 16000) + SNAPS.shape[1]] += SNAPS[0] * 8000
        z = np.clip(sound, -32768, 32767).astype(np.int16)
        for i in range(0, len(z), 1024):
            ear = self.f._snap_detector
            if ear is None:
                return
            if ear.feed(z[i:i + 1024]):
                self.f._wake_from_snap(ear)

    def tool(self, said, **args):
        """The model calls quiet_mode after these words."""
        self.f._last_user_text, self.f._last_user_at = said, time.monotonic()
        call = types.SimpleNamespace(name="quiet_mode", id="1", args=args)
        ran = []

        async def inner(fc):
            ran.append(fc.name)
            return types.SimpleNamespace(response={"result": "ok"})
        self.f._execute_tool_inner = inner
        self.f._hear_hold = lambda _t: False
        self.f._cleaned_args = lambda _n, a: a
        self.f._hud_card = self.f._bring_to_front = mock.Mock()
        with mock.patch.object(self.main, "dictation", mock.Mock(on=lambda: False)), mock.patch.object(self.main, "skydive", mock.Mock(on=lambda: False)):
            self.f._sky_turn = False
            asyncio.run(self.f._execute_tool(call))
        return ran

    def test_uyu_taken_for_a_meeting_is_still_sleep(self):
        self.assertEqual(self.tool("Uyu.", action="on", listen=False), [])            # the tool never ran
        self.assertFalse(self.f._awake)
        self.assertFalse(quiet.is_on())
        self.hear(1.0)
        self.assertTrue(self.f._awake)

    def test_a_real_meeting_still_is_one(self):
        self.assertEqual(self.tool("Toplantıdayım", action="on", listen=False), ["quiet_mode"])

    def test_a_meeting_begun_for_the_same_words_is_taken_back(self):
        quiet.start(None, "uyu", listen=False)
        self.f._sleep_until_snap()
        self.assertFalse(quiet.is_on())
        quiet.start(60, "toplantı", now=time.time() - 600, listen=False)               # an older one is the user's own
        self.f._sleep_until_snap()
        self.assertTrue(quiet.is_on())

    def test_in_a_meeting_two_snaps_wake_her(self):
        quiet.start(60, "toplantı", listen=False)
        with mock.patch.object(self.f, "_after_reply", lambda then: then()):
            self.f._sleep_after_reply()
        self.assertFalse(self.f._awake)
        self.assertIn("iki kez", self.f.ui.set_sleep_hint.call_args[0][0])
        self.hear(1.0)
        self.assertFalse(self.f._awake)
        self.hear(1.0, 1.8)
        self.assertTrue(self.f._awake)
        self.assertEqual(quiet.chip_note(), "SESSİZ MOD")                             # quiet as asked, but listening
        self.assertFalse(self.f._quiet_slept)

    def test_uyu_in_a_meeting_makes_one_enough(self):
        quiet.start(60, "toplantı", now=time.time() - 600, listen=False)
        self.f._quiet_slept = True
        self.f.sleep("sessiz mod")
        self.f._sleep_until_snap()
        self.assertNotIn("iki kez", self.f.ui.set_sleep_hint.call_args[0][0])
        self.hear(1.0)
        self.assertTrue(self.f._awake)

    def test_no_sleep_is_for_good(self):
        """However she was put to sleep, something listens."""
        self.f.sleep("bir nedenle")
        self.assertIsNotNone(self.f._snap_detector)
        self.assertIn("şıklat", self.f.ui.write_log.call_args[0][0])
        self.f.wake("yazılı komut")
        self.f._wake_enabled, self.f._wake_detector = True, mock.Mock(ready=True)
        self.f.sleep("no speech")
        self.assertIsNone(self.f._snap_detector)                                       # "Hey FRIDAY" listens
        self.assertIn("Hey FRIDAY", self.f.ui.write_log.call_args[0][0])

    def test_a_missed_snap_leaves_a_line_to_tune_by(self):
        said = lambda: [c[0][0] for c in self.f.ui.write_log.call_args_list if "ani ses" in c[0][0]]
        self.f._sleep_until_snap()
        self.f.wake("yazılı komut")
        self.assertIn(" 0 ani ses duydum.", said()[-1])                                # the microphone gave nothing
        quiet.start(60, "toplantı", listen=False)
        self.f._quiet_slept = True
        self.f.sleep("sessiz mod")
        self.hear(1.0)                                                                 # one, where two are wanted
        self.f.wake("yazılı komut")
        self.assertIn(" 1 ani ses duydum; şıklatmaya benzeyeni vardı", said()[-1])
        n = len(said())
        self.f._sleep_until_snap()
        self.hear(1.0)
        self.assertTrue(self.f._awake)
        self.assertEqual(len(said()), n)

    def test_quiet_the_user_asked_for_stays(self):
        quiet.start(60, "film", listen=True)
        self.f._sleep_until_snap()
        self.assertTrue(quiet.is_on())

    def test_the_end_of_a_meeting_does_not_look_like_the_users_hand(self):
        quiet.start(60, "toplantı", listen=False)
        self.f._quiet_slept = True
        self.f.sleep("sessiz mod")
        self.f.wake("remote command")
        self.assertEqual(quiet.chip_note(), "TOPLANTI")


class UnderTheCore(unittest.TestCase):
    def test_it_says_how_to_wake_her(self):
        try:
            import os
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            from PyQt6.QtWidgets import QApplication
        except ImportError as exc:
            self.skipTest(str(exc))
        self.app = QApplication.instance() or QApplication([])
        from gui import hud
        w = hud.HudCanvas("")
        w.resize(900, 700)
        w.state = "SLEEPING"
        plain = w.grab().toImage()
        w.sleep_hint = "parmak şıklat ya da yaz"
        self.assertNotEqual(plain, w.grab().toImage())


if __name__ == "__main__":
    unittest.main()
