"""Fluid computer use: the live screen stream and the agent's fast path."""
import threading
import time
import unittest
from unittest import mock

from core import screen_agent as sa
from core.screen_stream import ScreenStream


class Frames:
    """A fake screen: returns `still` after `moving_until`, otherwise a new frame each time."""

    def __init__(self):
        self.i = 0
        self.moving_until = 0.0
        self.lock = threading.Lock()

    def __call__(self):
        import numpy as np
        with self.lock:
            self.i += 1
            if time.monotonic() < self.moving_until:
                return np.full((9, 16), (self.i * 37) % 255, dtype=np.int16)
            return np.zeros((9, 16), dtype=np.int16)


class StreamTests(unittest.TestCase):
    def test_settles_fast_and_sees_changes(self):
        f = Frames()
        s = ScreenStream(grab=f, fps=40).start()
        try:
            t0 = time.monotonic()
            self.assertTrue(s.wait_quiet(0.1, 2.0))
            self.assertLess(time.monotonic() - t0, 1.0)
            mark = time.monotonic()
            self.assertFalse(s.changed_since(mark))
            f.moving_until = time.monotonic() + 0.3
            self.assertTrue(s.wait_change(mark, 1.0))
            self.assertTrue(s.changed_since(mark))
            t1 = time.monotonic()
            self.assertTrue(s.wait_quiet(0.1, 3.0))
            self.assertGreaterEqual(time.monotonic() - t1, 0.2)          # waited for the motion to end
        finally:
            s.stop()
        self.assertFalse(s.running)

    def test_never_settling_returns_false_at_timeout(self):
        f = Frames()
        f.moving_until = time.monotonic() + 60
        s = ScreenStream(grab=f, fps=40).start()
        try:
            self.assertFalse(s.wait_quiet(0.2, 0.5))
        finally:
            s.stop()

    def test_broken_grab_marks_failed(self):
        def bad():
            raise OSError("no display")
        s = ScreenStream(grab=bad, fps=50).start()
        end = time.monotonic() + 2
        while time.monotonic() < end and not s.failed:
            time.sleep(0.02)
        self.assertTrue(s.failed)
        self.assertFalse(s.running)
        self.assertFalse(s.wait_quiet(0.1, 0.2))


class View:
    def __init__(self, n):
        self.n = n
        self.digest = f"d{n}"
        self.app = "Notepad"
        self.elements = []

    def to_model_block(self):
        return ""


class Hands:
    MOVE_S = 0.16

    def __init__(self):
        self.keys = []
        self.typed = []

    def press(self, keys, **kw):
        from types import SimpleNamespace
        self.keys.append(keys)
        return SimpleNamespace(ok=True, note="", changed=True)

    def type_text(self, text, **kw):
        from types import SimpleNamespace
        self.typed.append(text)
        return SimpleNamespace(ok=True, note="", changed=True)


class StillStream:
    running = True

    def __init__(self):
        self.quiet = 0

    def changed_since(self, t):
        return False

    def wait_change(self, after, timeout=1.5, stop=None):
        return True

    def wait_quiet(self, quiet_s=.25, timeout=3.0, stop=None):
        self.quiet += 1
        return True


class FluidAgentTests(unittest.TestCase):
    def _agent(self, decide, stream, hands):
        return sa.ScreenAgent("not defterine merhaba yaz", decide=decide, hands=hands,
                              mouse=lambda: (0, 0), stream=stream, recipes_path=None)

    def test_one_tree_walk_per_step_and_long_chains(self):
        walks = []

        def look_tree(**kw):
            walks.append(1)
            return View(len(walks))

        seen_views = []

        def fake_default_look(view=None):
            seen_views.append(view)
            v = view or look_tree()
            return v, b"jpg", {"left": 0, "top": 0, "k": 1, "w": 100, "h": 100}

        replies = iter([
            {"actions": [{"action": "type", "text": "merhaba"}, {"action": "press", "keys": "enter"},
                         {"action": "type", "text": "dünya"}, {"action": "press", "keys": "ctrl+s"},
                         {"action": "type", "text": "x"}, {"action": "press", "keys": "tab"}]},
            {"action": "done", "summary": "yazıldı"},
        ])
        extras = []

        def decide(goal, view, jpeg, mapping, history, extra=""):
            extras.append(extra)
            return next(replies)

        hands = Hands()
        stream = StillStream()
        with mock.patch.object(sa, "default_look", side_effect=fake_default_look), \
                mock.patch("core.screenview.look", side_effect=look_tree):
            a = self._agent(decide, stream, hands)
            res = a.run()
        self.assertEqual(res.status, "done", res.summary)
        self.assertEqual(len(res.steps), 6)                       # six moves from ONE look
        self.assertIn("AKICI MOD", extras[0])
        # first look reads the tree; the settle reads it once; the second look reuses that read
        self.assertEqual(len(walks), 2)
        self.assertIsNone(seen_views[0])
        self.assertIsNotNone(seen_views[1])
        self.assertEqual(stream.quiet, 1)
        self.assertEqual(hands.MOVE_S, 0.16)                      # restored after the run

    def test_moves_glide_while_running(self):
        hands = Hands()
        seen = []

        def decide(*a, **k):
            seen.append(hands.MOVE_S)
            return {"action": "done", "summary": "ok"}

        with mock.patch.object(sa, "default_look", return_value=(View(1), b"", {"left": 0, "top": 0, "k": 1, "w": 1, "h": 1})):
            self._agent(decide, StillStream(), hands).run()
        self.assertEqual(seen, [sa.FLUID_MOVE_S])
        self.assertEqual(hands.MOVE_S, 0.16)

    def test_without_a_stream_it_falls_back_to_the_old_settle(self):
        class Dead:
            running = False
        calls = []
        replies = iter([{"action": "press", "keys": "enter"}, {"action": "done", "summary": "ok"}])
        with mock.patch.object(sa, "default_look", return_value=(View(1), b"", {"left": 0, "top": 0, "k": 1, "w": 1, "h": 1})), \
                mock.patch.object(sa, "default_settle", side_effect=lambda stop=None: calls.append(1)):
            res = self._agent(lambda *a, **k: next(replies), Dead(), Hands()).run()
        self.assertEqual(res.status, "done")
        self.assertEqual(calls, [1])

    def test_old_mode_still_caps_the_chain(self):
        acts, _ = sa.normalise({"actions": [{"action": "wait"}] * 10})
        self.assertEqual(len(acts), sa.MAX_BATCH)
        acts, _ = sa.normalise({"actions": [{"action": "wait"}] * 10}, sa.FLUID_BATCH)
        self.assertEqual(len(acts), sa.FLUID_BATCH)

    def test_risky_move_in_a_long_chain_still_asks(self):
        asked = []
        replies = iter([{"actions": [{"action": "type", "text": "selam"},
                                     {"action": "press", "keys": "enter", "thought": "mesajı gönder"}]},
                        {"action": "done", "summary": "ok"}])

        def confirm(title, detail):
            asked.append(title)
            return False

        hands = Hands()
        with mock.patch.object(sa, "default_look", return_value=(View(1), b"", {"left": 0, "top": 0, "k": 1, "w": 1, "h": 1})):
            a = sa.ScreenAgent("mesajı gönder", decide=lambda *x, **k: next(replies), hands=hands,
                               mouse=lambda: (0, 0), stream=StillStream(), recipes_path=None, confirm=confirm)
            res = a.run()
        self.assertTrue(asked)
        self.assertNotIn("enter", hands.keys)


if __name__ == "__main__":
    unittest.main()
