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

    def drag(self, a, b, **kw):
        self.calls.append(("drag", getattr(a, "label", a), getattr(b, "label", b)))
        return Act(True)

    def hover(self, t):
        self.calls.append(("hover", getattr(t, "label", t)))
        return Act(True)

    def focus_app(self, name):
        self.calls.append(("focus", name))
        return Act(True)


def agent(script, els=None, confirm=None, mouse=None, **kw):
    steps = iter(script)
    view = View(els or [El(1, "Adres çubuğu"), El(2, "Ara"), El(3, "Gönder"), El(4, "Şifre", True)])
    hands = Hands()
    a = sa.ScreenAgent("hava durumuna bak", look=lambda: (view, b"jpg", {"left": 0, "top": 0, "k": 1, "w": 100, "h": 100}),
                       decide=lambda *a_: next(steps), hands=hands, confirm=confirm,
                       mouse=mouse or (lambda: (0, 0)), settle=kw.pop('settle', lambda *_: None),
                       recipes_path=kw.pop('recipes_path', None), **kw)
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


class Upgrades(unittest.TestCase):
    def test_batch_runs_several_moves_on_one_look(self):
        looks = []
        a, hands = agent([
            {"plan": ["Adres çubuğuna git", "Ara"], "progress": 1, "thought": "ara",
             "actions": [{"action": "click", "element": 1}, {"action": "type", "text": "hava"},
                         {"action": "hotkey", "keys": "enter"}]},
            {"actions": [{"action": "done"}], "summary": "Yarın 14°, güneşli."}])
        a.look, real = (lambda: (looks.append(1), real())[1]), a.look
        r = a.run()
        self.assertEqual((r.status, r.summary), ("done", "Yarın 14°, güneşli."))
        self.assertEqual(len(looks), 2)                       # three moves, one look
        self.assertEqual([c[0] for c in hands.calls], ["click", "type", "press"])
        self.assertEqual(r.plan, ["Adres çubuğuna git", "Ara"])

    def test_risky_move_inside_a_batch_still_asks(self):
        a, hands = agent([{"actions": [{"action": "click", "element": 1}, {"action": "click", "element": 3}],
                           "thought": "gönder"}], confirm=lambda t, d: False)
        self.assertEqual(a.run().status, "stopped")
        self.assertEqual(hands.calls, [("click", "Adres çubuğu")])

    def test_go_url_clear_and_type_drag_hover(self):
        a, hands = agent([{"actions": [{"action": "go_url", "text": "yr.no"},
                                       {"action": "clear_and_type", "element": 2, "text": "Ankara"},
                                       {"action": "drag", "element": 1, "to_element": 2},
                                       {"action": "hover", "element": 2}]},
                          {"action": "done", "summary": "ok"}])
        self.assertEqual(a.run().status, "done")
        self.assertEqual(hands.calls, [("press", "ctrl+l"), ("type", "yr.no"), ("press", "enter"),
                                       ("click", "Ara"), ("press", "ctrl+a"), ("type", "Ankara"),
                                       ("drag", "Adres çubuğu", "Ara"), ("hover", "Ara")])

    def test_unchanged_screen_is_noticed_and_ends_the_run(self):
        class Same:
            digest = "aynı"
        prompts = []
        plan = iter([{"action": "click", "element": 2, "thought": "ara"}] * 10)

        def decide(goal, view, jpeg, mapping, history, extra=""):
            prompts.append(extra)
            return next(plan)
        view = View([El(2, "Ara")])
        view.digest = "aynı"
        a = sa.ScreenAgent("x", look=lambda: (view, b"", {"left": 0, "top": 0, "k": 1, "w": 1, "h": 1}),
                           decide=decide, hands=Hands(), mouse=lambda: (0, 0), settle=lambda *_: Same(),
                           recipes_path=None)
        r = a.run()
        self.assertEqual(r.status, "failed")
        self.assertIn("tepki vermiyor", r.summary)
        self.assertTrue(any("farklı bir yol dene" in p for p in prompts))
        self.assertFalse(r.steps[0].changed)

    def test_recipe_is_saved_and_offered_next_time(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "r.json"
            a, _ = agent([{"action": "click", "element": 1, "thought": "x"},
                          {"action": "type", "text": "hava durumu"},
                          {"action": "done", "summary": "ok"}], recipes_path=path)
            self.assertEqual(a.run().status, "done")
            hints = sa.similar_recipes("yarın hava durumuna bak", path)
            self.assertEqual(len(hints), 1)
            self.assertIn("hava durumu", sa.recipe_hint(hints))
            seen = []
            b, _ = agent([{"action": "done"}], recipes_path=path)
            b.decide = lambda *args: (seen.append(args[-1]), {"action": "done"})[1]
            b.run()
            self.assertIn("BENZER", seen[0])

    def test_resume_keeps_history_and_plan(self):
        a, _ = agent([{"action": "done", "summary": "bitti"}],
                     history=[sa.Step(1, "click", target="Adres çubuğu")], plan=["Ara"])
        r = a.run()
        self.assertEqual(r.status, "done")
        self.assertEqual(len(r.steps), 1)
        self.assertEqual(r.plan, ["Ara"])

    def test_overlay_is_hidden_before_every_look_and_move(self):
        log = []
        a, hands = agent([{"actions": [{"action": "click", "element": 1}]}, {"action": "done"}],
                         before_act=lambda: log.append("hide"), after_act=lambda k: log.append("ring:" + k))
        a.run()
        self.assertEqual(log, ["hide", "hide", "ring:click", "hide"])

    def test_answering_the_hud_is_not_a_mouse_takeover(self):
        pos = {"p": (0, 0)}

        def confirm(t, d):
            pos["p"] = (900, 900)                    # the user clicked OK on the HUD
            return True
        a, hands = agent([{"action": "click", "element": 3, "thought": "gönder"}, {"action": "done"}],
                         confirm=confirm, mouse=lambda: pos["p"])
        a._remember_mouse()
        self.assertEqual(a.run().status, "done")


class PluginTest(unittest.TestCase):
    def test_plugin_basics(self):
        from plugins import screen_agent as p
        self.assertIn("masaüstü", p.run({"goal": "x"}, player=None))
        self.assertIn("ne yapmamı", p.run({"action": "start"}, player=object()))
        self.assertIn("çalışan bir işim yok", p.run({"action": "stop"}, player=object()))
        self.assertIn("yarım bir ekran işi yok", p.run({"action": "resume"}, player=object()))


if __name__ == "__main__":
    unittest.main()


class OverlayWiring(unittest.TestCase):
    def test_window_slots(self):
        import os
        import threading
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.window import MainWindow
        w = MainWindow("")
        w._close_setup()
        done = threading.Event()
        w._agent_overlay_cmd("status", {"text": "FRIDAY · 1/3 · deneme", "plan": ["a", "b", "c"], "progress": 1})
        self.assertTrue(w._agent_overlay.isVisible())
        w._agent_overlay_cmd("ring", {"kind": "click"})
        self.assertIsNotNone(w._agent_overlay.ring_at)
        w._agent_overlay_cmd("hide", {"done": done})
        self.assertTrue(done.is_set())
        self.assertFalse(w._agent_overlay.isVisible())
        flags = w._agent_overlay.windowFlags()
        from PyQt6.QtCore import Qt
        self.assertTrue(flags & Qt.WindowType.WindowTransparentForInput)
        w._agent_overlay.close()
        w.close()


class Speed(unittest.TestCase):
    """The screen agent thinks hard only when it needs to: the first look, a miss, a move that changed nothing."""

    def test_needs_heavy(self):
        from core import screen_agent as sa
        self.assertTrue(sa.needs_heavy([]))
        self.assertFalse(sa.needs_heavy([sa.Step(1, "click")]))
        self.assertTrue(sa.needs_heavy([sa.Step(1, "click", ok=False)]))
        self.assertTrue(sa.needs_heavy([sa.Step(1, "click", changed=False)]))

    def test_fast_tier_on_an_ordinary_move(self):
        from unittest import mock
        from core import gemini, screen_agent as sa
        view = mock.Mock(); view.to_model_block.return_value = ""
        with mock.patch.object(gemini, "as_json", return_value={"action": "wait"}) as aj:
            sa.default_decide("g", view, b"jpg", {"w": 10, "h": 10}, [sa.Step(1, "click")])
        self.assertEqual(aj.call_args.kwargs["tier"], gemini.FAST)
        with mock.patch.object(gemini, "as_json", return_value={"action": "wait"}) as aj:
            sa.default_decide("g", view, b"jpg", {"w": 10, "h": 10}, [])
        self.assertEqual(aj.call_args.kwargs["tier"], gemini.SMART)
