"""The screen agent's hands: hold, drag in steps, modifier clicks, held keys, every shortcut."""
import unittest
from types import SimpleNamespace
from unittest import mock

from core import screen_agent as sa
from core import screenact as act


class FakePyAutoGui:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        def f(*a, **k):
            self.log.append((name, a, k))
        return f


class HandsTests(unittest.TestCase):
    def setUp(self):
        self.pg = FakePyAutoGui()
        patches = [mock.patch.object(act, "pyautogui", self.pg),
                   mock.patch.object(act, "available", return_value=(True, "")),
                   mock.patch.object(act, "_lands_on_self", return_value=False),
                   mock.patch.object(act, "_on_screen", return_value=True),
                   mock.patch.object(act, "_self_has_keyboard", return_value=False),
                   mock.patch.object(act, "HOVER_S", 0), mock.patch.object(act, "AFTER_CLICK_S", 0)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        act._held["buttons"].clear()
        act._held["keys"].clear()

    def names(self):
        return [n for n, _, _ in self.pg.log]

    def test_hold_move_and_release(self):
        a = act.Point(100, 100, "dosya", "x")
        b = act.Point(400, 300, "klasör", "x")
        self.assertTrue(act.mouse_down(a))
        self.assertEqual(act.held()["buttons"], ["left"])
        self.assertTrue(act.mouse_up(b))
        self.assertEqual(act.held()["buttons"], [])
        self.assertEqual(self.names()[-3:], ["mouseDown", "moveTo", "mouseUp"])

    def test_modifier_click_releases_its_keys(self):
        self.assertTrue(act.modifier_click(act.Point(10, 10, "satır", "x"), "ctrl+shift"))
        n = self.names()
        self.assertLess(n.index("keyDown"), n.index("click"))
        self.assertEqual([a[0] for k, a, _ in self.pg.log if k == "keyUp"], ["shift", "ctrl"])

    def test_hold_key_always_lets_go(self):
        with mock.patch.object(act.time, "sleep", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                act.hold_key("right", 1)
        self.assertEqual(act.held()["keys"], [])
        self.assertIn("keyUp", self.names())

    def test_release_all(self):
        act._held["buttons"].add("left")
        act._held["keys"].add("shift")
        act.release_all()
        self.assertEqual(act.held(), {"buttons": [], "keys": []})
        self.assertEqual(sorted(n for n in self.names()), ["keyUp", "mouseUp"])


class View:
    digest = "d"
    app = "Explorer"
    elements = []

    def to_model_block(self):
        return ""


class RecHands:
    def __init__(self):
        self.calls = []
        self.released = False

    def _ok(self, name):
        def f(*a, **k):
            self.calls.append((name, a, k))
            return SimpleNamespace(ok=True, __bool__=lambda s: True)
        return f

    def __getattr__(self, name):
        if name == "release_all":
            def r():
                self.released = True
            return r
        return self._ok(name)


class AgentTests(unittest.TestCase):
    def run_agent(self, actions, confirm=None):
        replies = iter([{"actions": actions}, {"action": "done", "summary": "ok"}])
        hands = RecHands()
        a = sa.ScreenAgent("dosyayı klasöre taşı", look=lambda: (View(), b"", {"left": 0, "top": 0, "k": 1, "w": 500, "h": 500}),
                           decide=lambda *x, **k: next(replies), hands=hands, mouse=lambda: (0, 0),
                           settle=lambda *_: None, recipes_path=None, confirm=confirm, fluid=False)
        res = a.run()
        return res, hands

    def test_new_actions_reach_the_hands(self):
        res, hands = self.run_agent([
            {"action": "mouse_down", "x": 10, "y": 10},
            {"action": "mouse_up", "x": 200, "y": 200},
            {"action": "modifier_click", "x": 30, "y": 30, "modifiers": "ctrl"},
        ])
        self.assertEqual(res.status, "done", res.summary)
        names = [c[0] for c in hands.calls]
        self.assertEqual(names, ["mouse_down", "mouse_up", "modifier_click"])
        self.assertEqual(hands.calls[2][1][1], "ctrl")
        self.assertTrue(hands.released)                       # nothing stays pressed afterwards

    def test_more_actions(self):
        res, hands = self.run_agent([
            {"action": "triple_click", "x": 5, "y": 5},
            {"action": "middle_click", "x": 5, "y": 5},
            {"action": "hold_key", "keys": "right", "seconds": 2},
            {"action": "scroll", "direction": "right", "amount": 2, "x": 50, "y": 60},
        ])
        self.assertEqual(res.status, "done", res.summary)
        c = {n: (a, k) for n, a, k in hands.calls}
        self.assertEqual(hands.calls[0][2], {"clicks": 3})
        self.assertEqual(hands.calls[1][2], {"button": "middle"})
        self.assertEqual(c["hold_key"][0], ("right", 2.0))
        self.assertIn("target", c["scroll"][1])

    def test_permanent_delete_becomes_recycle_bin(self):
        asked = []
        res, hands = self.run_agent([{"action": "press", "keys": "shift+delete"}],
                                    confirm=lambda t, d: asked.append(t) or True)
        self.assertEqual([c[1][0] for c in hands.calls if c[0] == "press"], ["delete"])
        self.assertTrue(asked)                                # deleting still asks (unless Tam Yetki)

    def test_prompt_lists_the_shortcuts(self):
        text = sa.SYSTEM.format(w=1, h=1, batch=8, actions="|".join(sa.ACTIONS), shortcuts=sa.SHORTCUTS)
        for k in ("ctrl+c", "ctrl+v", "ctrl+a", "ctrl+z", "alt+tab", "win+shift+s", "mouse_down", "right_click"):
            self.assertIn(k, text)


if __name__ == "__main__":
    unittest.main()
