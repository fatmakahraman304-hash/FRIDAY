"""Ekran ajanı: look → decide → act loop with its safety rules, on fakes."""
import unittest

from core import screen_agent as sa


class El:
    def __init__(self, eid, name, protected=False):
        self.eid, self.label, self.protected = eid, name, protected
        self.interactable = True


class View:
    app, title = "chrome", "Yeni sekme"

    def __init__(self, els):
        self.elements = els


class Act:
    def __init__(self, ok=True, what=""):
        self.ok, self.what = ok, what

    def __bool__(self):
        return self.ok

    def __str__(self):
        return self.what


class Hands:
    def __init__(self):
        self.calls = []

    def click(self, t):
        self.calls.append(("click", getattr(t, "label", t)))
        return Act(True, "click")

    double_click = right_click = click

    def type_text(self, text, target=None):
        self.calls.append(("type", text))
        return Act(True, "type")

    def press(self, keys):
        self.calls.append(("press", keys))
        return Act(True, "press")

    def scroll(self, direction, amount=3):
        self.calls.append(("scroll", direction))
        return Act(True)

    def focus_app(self, name):
        self.calls.append(("focus", name))
        return Act(True)


def agent(plan, els=None, confirm=None, mouse=None, **kw):
    steps = iter(plan)
    view = View(els or [El(1, "Adres çubuğu"), El(2, "Ara"), El(3, "Gönder"), El(4, "Şifre", True)])
    hands = Hands()
    a = sa.ScreenAgent("hava durumuna bak", look=lambda: (view, b"jpg", {"left": 0, "top": 0, "k": 1, "w": 100, "h": 100}),
                       decide=lambda *a_: next(steps), hands=hands, confirm=confirm,
                       mouse=mouse or (lambda: (0, 0)), settle=lambda: None, **kw)
    return a, hands


class Loop(unittest.TestCase):
    def test_click_type_press_then_done(self):
        a, hands = agent([
            {"action": "click", "element": 1, "thought": "adres çubuğuna tıkla"},
            {"action": "type", "text": "hava durumu", "thought": "yaz"},
            {"action": "press", "keys": "enter", "thought": "ara"},
            {"action": "done", "summary": "Hava durumu açıldı."}])
        r = a.run()
        self.assertEqual(r.status, "done")
        self.assertEqual(hands.calls, [("click", "Adres çubuğu"), ("type", "hava durumu"), ("press", "enter")])
        self.assertEqual(len(r.steps), 3)

    def test_risky_click_needs_ok(self):
        a, hands = agent([{"action": "click", "element": 3, "thought": "maili gönder"}], confirm=lambda t, d: False)
        r = a.run()
        self.assertEqual(r.status, "stopped")
        self.assertEqual(hands.calls, [])
        a, hands = agent([{"action": "click", "element": 3, "thought": "maili gönder"},
                          {"action": "done", "summary": "gönderildi"}], confirm=lambda t, d: True)
        self.assertEqual(a.run().status, "done")
        self.assertEqual(hands.calls, [("click", "Gönder")])

    def test_model_flagged_risk_without_confirm_is_never_done(self):
        a, hands = agent([{"action": "click", "element": 2, "risky": True, "thought": "öde"}])
        self.assertEqual(a.run().status, "stopped")
        self.assertEqual(hands.calls, [])

    def test_never_types_secrets(self):
        a, hands = agent([{"action": "type", "element": 4, "text": "1234", "thought": "şifreyi yaz"}])
        r = a.run()
        self.assertEqual(r.status, "stopped")
        self.assertIn("şifre", r.summary)
        self.assertEqual(hands.calls, [])

    def test_user_moving_the_mouse_stops_it(self):
        pos = iter([(0, 0), (0, 0), (500, 400), (500, 400)])
        a, hands = agent([{"action": "click", "element": 1, "thought": "x"},
                          {"action": "click", "element": 2, "thought": "y"}],
                         mouse=lambda: next(pos, (500, 400)))
        a._remember_mouse()
        r = a.run()
        self.assertEqual(r.status, "stopped")
        self.assertIn("Fareyi", r.summary)

    def test_stop_and_limits(self):
        a, _ = agent([{"action": "wait", "seconds": 0}] * 5, max_steps=3)
        self.assertEqual(a.run().status, "limit")
        a, _ = agent([None, "x", {"action": "zıpla"}])
        self.assertEqual(a.run().status, "failed")
        a, _ = agent([{"action": "click", "element": 1, "thought": "x"}])
        a.stop()
        self.assertEqual(a.run().status, "stopped")
        a, _ = agent([{"action": "ask_user", "summary": "Hangi hesabı seçeyim?"}])
        self.assertEqual(a.run().status, "asked")

    def test_vision_point_maps_back_to_mouse_units(self):
        from core.screenact import Point
        a, _ = agent([])
        target, label = a._target(View([]), {"x": 200, "y": 100}, {"left": 10, "top": 20, "k": 0.5, "w": 1, "h": 1})
        self.assertIsInstance(target, Point)
        self.assertEqual((target.x, target.y, target.origin), (410, 220, "vision"))


class PluginTest(unittest.TestCase):
    def test_plugin_basics(self):
        from plugins import screen_agent as p
        self.assertIn("masaüstü", p.run({"goal": "x"}, player=None))
        self.assertIn("ne yapmamı", p.run({"action": "start"}, player=object()))
        self.assertIn("çalışan bir işim yok", p.run({"action": "stop"}, player=object()))


if __name__ == "__main__":
    unittest.main()
