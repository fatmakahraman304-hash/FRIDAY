"""core/reflex.py plays: small games with their own physics on a made-up clock. What counts is the score, not what was called."""
import dataclasses
import io
import json
import random
import time
import unittest

from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

from core import reflex, skydive as sky
from tests.test_skydive_live import Case

W, H = 480, 360
RED, BLUE, GREEN, WHITE = (255, 60, 60), (60, 120, 255), (60, 200, 90), (240, 240, 240)


class Game:
    """Draws itself in red-green-blue; the hands move it; its clock runs only when somebody looks or sleeps."""
    look_s = 0.018                                         # what one look costs on the real desktop, about

    def __init__(self):
        self.t, self.keys, self.mouse, self.log = 0.0, set(), (300, 300), []

    # eyes, hands, clock
    def __call__(self):
        picture = self.draw()
        self.go(self.look_s)                               # the picture is old when it arrives
        return picture[:, :, ::-1]

    def go(self, dt):
        while dt > 1e-9:
            step = min(0.004, dt)
            self.t += step
            self.step(step)
            dt -= step
    put = None
    down = property(lambda self: self.keys)

    def press(self, k):
        self.keys.add(k)
        self.key(k)

    def lift(self, k):
        self.keys.discard(k)

    def move(self, x, y):
        self.put = self.mouse = (int(x), int(y))

    def click(self, x, y):
        self.move(x, y)
        self.hit(x - 100, y - 50)

    def where(self):
        return self.mouse

    def release(self):
        self.keys.clear()
        self.log.append("released")

    def key(self, k):
        return None

    def ground(self):
        return np.full((H, W, 3), (18, 20, 30), np.uint8)

    @staticmethod
    def box(p, x, y, w, h, c):
        p[max(0, int(y)):max(0, int(y + h)), max(0, int(x)):max(0, int(x + w))] = c

    def play(self, seconds, objects, rules, **more):
        """The plan is written from a picture taken a while before play begins, as a model's is."""
        picture = self.draw()
        plan = reflex.Plan.from_model({"region": [0, 0, W, H], "seconds": seconds, "objects": objects, "rules": rules, **more}, picture, {"left": 100, "top": 50, "k": 1.0, "w": W, "h": H})
        self.go(1.5)
        p = reflex.Player(plan, eyes=self, hands=self, clock=lambda: self.t, sleep=self.go)
        return p, p.play()


class Ball(Game):
    """A ball against three walls; below it a paddle, moved by the mouse or by keys."""

    def __init__(self, speed, keys=False, seed=1):
        super().__init__()
        self.by_keys, self.rnd = keys, random.Random(seed)
        self.x, self.y, self.vx, self.vy, self.px = 200.0, 60.0, speed * 0.62, speed * 0.78, 240.0
        self.caught = self.missed = 0

    def draw(self):
        p = self.ground()
        self.box(p, self.x, self.y, 12, 12, WHITE)
        self.box(p, self.px - 35, 330, 70, 10, BLUE)
        self.box(p, 10, 8, 40, 14, WHITE)                  # the score, in the ball's colour
        return p

    def step(self, dt):
        if self.by_keys:
            self.px += dt * 620 * (("right" in self.keys) - ("left" in self.keys))
        else:
            self.px = self.mouse[0] - 100
        self.px = min(max(self.px, 35), W - 35)
        self.x, self.y = self.x + self.vx * dt, self.y + self.vy * dt
        if self.x < 0 and self.vx < 0 or self.x > W - 12 and self.vx > 0:
            self.vx = -self.vx
        if self.y < 0 and self.vy < 0:
            self.vy = -self.vy
        if self.y > 318 and self.vy > 0:
            if abs(self.x + 6 - self.px) < 43:
                self.caught += 1
            else:
                self.missed += 1
            self.vy = -self.vy
            self.vx *= self.rnd.choice((-1, 1)) * self.rnd.uniform(0.9, 1.1)


class Run(Game):
    """Something runs towards the player, faster and faster; space jumps."""

    def __init__(self):
        super().__init__()
        self.y, self.vy, self.things, self.speed, self.hits, self.passed, self.next, self.rnd = 0.0, 0.0, [420.0], 320.0, 0, 0, 1.4, random.Random(3)

    def key(self, k):
        if k == "space" and self.y == 0:
            self.vy = 620.0

    def step(self, dt):
        self.vy -= 2000 * dt
        self.y = max(0.0, self.y + self.vy * dt)
        self.speed += 9 * dt
        before = self.things
        self.things = [x - self.speed * dt for x in before if x > -30]
        for x in self.things:
            if x < 66 and x + 18 > 44 and self.y < 30:
                self.hits += 1
                self.things.remove(x)
                break
        self.passed += sum(x <= 20 < x + self.speed * dt for x in self.things)
        self.next -= dt
        if self.next <= 0:
            self.things.append(W + 5.0)
            self.next = self.rnd.uniform(0.9, 1.6)

    def draw(self):
        p = self.ground()
        self.box(p, 44, 280 - self.y, 22, 30, GREEN)
        for x in self.things:
            self.box(p, x, 280, 18, 30, RED)
        return p


class LateRun(Run):
    """The same on a slow desktop: 25 looks a second, what is seen is 45 ms old, a key lands 25 ms after it is pressed."""
    look_s = 0.04

    def __init__(self, seed):
        super().__init__()
        self.rnd, self.shown, self.due, self.speed = random.Random(seed), [], [], 420.0

    def key(self, k):
        self.due.append((self.t + 0.025, k))

    def step(self, dt):
        for at, k in [d for d in self.due if d[0] <= self.t]:
            self.due.remove((at, k))
            super().key(k)
        super().step(dt)
        self.shown = [*self.shown[-40:], (self.t, self.y, self.things)]
        if self.t < 1.5:
            self.hits = 0                                  # the plan is still being written: nobody plays yet

    def draw(self):
        now = self.y, self.things
        self.y, self.things = next((s[1:] for s in reversed(self.shown) if s[0] <= self.t - 0.045), now)
        try:
            return super().draw()
        finally:
            self.y, self.things = now


class Targets(Game):
    """Round targets that stay for half a second."""

    def __init__(self):
        super().__init__()
        self.rnd, self.at, self.until, self.shot, self.gone, self.wrong = random.Random(5), (200, 150), 2.4, 0, 0, 0

    def step(self, _dt):
        if self.t > self.until:
            self.gone += self.at is not None
            self.new()

    def new(self):
        self.at, self.until = (self.rnd.randint(20, W - 50), self.rnd.randint(40, H - 50)), self.t + 0.5

    def hit(self, x, y):
        if self.at and self.at[0] <= x <= self.at[0] + 28 and self.at[1] <= y <= self.at[1] + 28:
            self.shot += 1
            self.new()
        else:
            self.wrong += 1

    def draw(self):
        p = self.ground()
        self.box(p, *self.at, 28, 28, RED)
        return p


class Playing(unittest.TestCase):
    def test_a_fast_ball_is_caught_with_the_mouse(self):
        for speed in (500, 1000, 1500):                    # 1500: across the whole field in a quarter of a second
            g = Ball(speed)
            p, _why = g.play(25, [{"name": "top", "x": 206, "y": 66}], [{"do": "mouse", "object": "top", "axis": "x", "meet": 325}])
            self.assertGreater(g.caught, 12)
            self.assertLessEqual(g.missed, max(1, (g.caught + g.missed) * 0.08), (speed, g.caught, g.missed))
            self.assertIn("bakış", p.report)

    def test_and_with_keys(self):
        g = Ball(620, keys=True)
        g.play(25, [{"name": "top", "x": 206, "y": 66}, {"name": "raket", "x": 240, "y": 335}],
               [{"do": "steer", "player": "raket", "object": "top", "axis": "x", "keys": ["ArrowLeft", "ArrowRight"], "meet": 325}])
        self.assertLessEqual(g.missed, max(1, (g.caught + g.missed) * 0.1), (g.caught, g.missed))
        self.assertEqual((g.keys, g.log[-1]), (set(), "released"))

    def test_it_jumps_in_time_while_the_game_gets_faster(self):
        g = Run()
        g.play(40, [{"name": "ben", "x": 55, "y": 295}, {"name": "engel", "x": 428, "y": 295, "many": True}],
               [{"do": "press", "keys": "space", "when": {"object": "engel", "player": "ben", "within": 0.14}, "cooldown": 0.3}])
        self.assertGreater(g.passed, 25)
        self.assertLessEqual(g.hits, 2, (g.passed, g.hits, g.speed))

    def test_it_jumps_in_time_though_the_desktop_is_late(self):
        for within in (0.18, 0.25):                         # the jump itself needs 0.12 s to be high enough
            hits = passed = 0
            for seed in range(6):
                g = LateRun(seed)
                g.play(20, [{"name": "ben", "x": 55, "y": 295}, {"name": "engel", "x": 428, "y": 295, "many": True}],
                       [{"do": "press", "keys": "space", "when": {"object": "engel", "player": "ben", "within": within}, "cooldown": 0.35}])
                hits, passed = hits + g.hits, passed + g.passed
            self.assertGreater(passed, 60)
            self.assertLessEqual(hits, passed * 0.05, (within, passed, hits))

    def test_targets_are_shot_and_not_shot_twice(self):
        g = Targets()
        g.play(15, [{"name": "hedef", "x": 214, "y": 164, "many": True}], [{"do": "click", "object": "hedef", "cooldown": 0.05}])
        self.assertGreater(g.shot, 60)
        self.assertLessEqual(g.gone, 3)
        self.assertLessEqual(g.wrong, g.shot * 0.1)

    def test_a_signal_is_answered_at_once(self):
        class Signal(Game):
            lit, pressed = 3.0, None

            def step(self, _dt):
                return None

            def key(self, _k):
                self.pressed = self.pressed or self.t

            def draw(self):
                p = self.ground()
                self.box(p, 100, 100, 200, 100, GREEN if self.t > self.lit else RED)
                return p
        g = Signal()
        g.play(3, [], [{"do": "press", "keys": "space", "when": {"changed": [120, 120, 100, 50]}}], still=30)
        self.assertTrue(0 < g.pressed - g.lit < 0.06, g.pressed)


class Ending(unittest.TestCase):
    PLAN = ([{"name": "top", "x": 206, "y": 66}], [{"do": "mouse", "object": "top"}])

    def player(self, g, **k):
        plan = reflex.Plan.from_model({"region": [0, 0, W, H], "seconds": 20, "objects": self.PLAN[0], "rules": self.PLAN[1]}, g.draw(), {"left": 100, "top": 50, "k": 1.0})
        return reflex.Player(plan, eyes=g, hands=g, clock=lambda: g.t, sleep=g.go, **k)

    def test_still_picture_other_program_his_mouse_and_a_stop(self):
        g = Ball(0)
        self.assertIn("sahne durdu", self.player(g).play())
        g = Ball(400)
        self.assertIn("başka bir program", self.player(g, front=lambda: "oyun" if g.t < 1 else "whatsapp").play())
        g = Ball(400)
        g.where = lambda: (900, 700) if g.t > 1 else g.mouse
        self.assertIn("kullanıcı", self.player(g).play())
        self.assertLess(g.t, 1.5)
        g = Ball(400)
        g.keys.add("left")

        def stop():
            if g.t > 1:
                raise KeyError("dur")
        with self.assertRaises(KeyError):
            self.player(g, check=stop).play()
        self.assertEqual(g.keys, set())

    def test_a_better_plan_takes_over_while_playing(self):
        g = Ball(500)
        p = self.player(g)
        bad = p.plan
        good = reflex.Plan(bad.region, bad.things, [{"do": "mouse", "object": "top", "axis": "x", "meet": 325.0, "when": {}}], 20)
        bad.rules[0]["axis"] = "y"
        p.check = lambda: p.swap(good) if g.t > 6 and p.plan is bad else None
        p.play()
        self.assertIs(p.plan, good)
        self.assertGreater(g.caught, 5)


class Reading(unittest.TestCase):
    def plan(self, **d):
        g = Ball(400)
        return reflex.Plan.from_model({"region": [0, 0, W, H], "objects": [{"name": "top", "x": 206, "y": 66}], "rules": [{"do": "mouse", "object": "top"}], **d}, g.draw(), {"left": 0, "top": 0, "k": 1.0})

    def test_only_what_is_understood_is_done(self):
        for bad in ({"rules": []}, {"rules": [{"do": "exec", "object": "top"}]}, {"rules": [{"do": "press", "keys": "win", "when": {"object": "top"}}]},
                    {"rules": [{"do": "press", "keys": "alt", "when": {"object": "top"}}]}, {"rules": [{"do": "press", "keys": "space"}]}, {"rules": [{"do": "mouse", "object": "yok"}]},
                    {"region": [0, 0, 5, 5]}, {"region": [0, 0, float("nan"), 100]}, {"objects": [{"name": "top"}]}):
            with self.assertRaises((ValueError, TypeError), msg=str(bad)):
                self.plan(**bad)

    def test_colour_and_size_come_from_the_picture_also_beside_the_thing(self):
        g = Ball(400)
        for x, y in ((206, 66), (216, 76), (194, 60)):
            color, area = reflex.learn(g.draw(), x, y)
            self.assertEqual((color, area), (WHITE[::-1], 144.0), (x, y))

    def test_scale_and_place(self):
        p = np.zeros((300, 400, 3), np.uint8)
        p[100:110, 100:110] = 255
        plan = reflex.Plan.from_model({"region": [50, 50, 200, 200], "objects": [{"name": "a", "x": 105, "y": 105}], "rules": [{"do": "press", "keys": "a", "when": {"object": "a", "in": [100, 100, 40, 40]}}]},
                                      p, {"left": 1000, "top": 0, "k": 0.5})
        self.assertEqual((plan.region, plan.things["a"].area, plan.rules[0]["when"]["in"]), ((1100, 100, 400, 400), 400.0, (100.0, 100.0, 80.0, 80.0)))

    def test_guarded_games(self):
        for name in ("VALORANT-Win64-Shipping.exe", "cs2.exe", "FortniteClient-Win64-Shipping.exe", "RobloxPlayerBeta.exe"):
            self.assertTrue(reflex.GUARDED.match(name), name)
        for name in ("chrome.exe", "blender.exe", "minesweeper.exe"):
            self.assertFalse(reflex.GUARDED.match(name), name)

    def test_one_look_is_cheap(self):
        g = Ball(400)
        big = np.repeat(np.repeat(g.draw(), 3, 0), 3, 1)
        t = time.perf_counter()
        for _ in range(20):
            reflex.blobs(big, WHITE, 42, 5)
        self.assertLess((time.perf_counter() - t) / 20, 0.02)


class InSkydive(Case):
    """The whole way: his words, the model's plan, the reflexes, the coach, and what ends it."""

    def game(self, *answers, words="şu oyunu oyna bakalım", app="chrome.exe", **parts):
        g, last = Ball(420), [time.perf_counter()]

        def eyes():
            now = time.perf_counter()
            g.go(min(0.1, now - last[0]))
            last[0] = now
            time.sleep(0.004)
            return g.draw()[:, :, ::-1]
        d = self.desk(["Başla"], *answers, game_eyes=lambda _r: eyes, game_hands=lambda: g, **parts)

        def look():
            v = type(d).look(d)[0]
            v.window_rect, v.app = (100, 50, W, H), app
            v.elements = [dataclasses.replace(e, left=self.at[0], top=self.at[1]) for e in v.elements]
            buf = io.BytesIO()
            Image.fromarray(g.draw()).save(buf, "JPEG", quality=75)
            return v, buf.getvalue(), {"left": 100, "top": 50, "k": 1.0, "w": W, "h": H}
        d.s.pilot.look = look
        d.s.tell(words)
        return d, g
    at = (2000, 2000)

    def plan(self, seconds=3, axis="x", do="mouse"):
        return {"actions": [{"action": "play", "region": [0, 0, W, H], "seconds": seconds, "objects": [{"name": "top", "color": "#f0f0f0", "size": 12}], "rules": [{"do": do, "object": "top", "axis": axis, "meet": 325}]}]}

    def test_he_says_play_and_it_plays(self):
        d, g = self.game(self.plan(6), {"actions": [{"action": "done"}]})
        self.assertTrue(d.until(lambda: d.s.played and not d.s.busy, 15))
        self.assertGreater(g.caught, 2)
        self.assertLessEqual(g.missed, 1)
        self.assertIn("HIZLI OYUN", d.asked[0])
        self.assertRegex(d.s.played, r"\d+ hamle, saniyede \d+ bakış; bitti: süre doldu")
        self.assertEqual(d.hands.did, [])

    def test_the_coach_mends_the_plan_while_it_plays(self):
        with mock.patch.object(sky.Session, "coach_s", 0.5):
            d, g = self.game(self.plan(9, axis="y"), self.plan(9))
            self.logs(d)
            self.assertTrue(d.until(lambda: g.t > 0.1))
        self.assertTrue(d.until(lambda: any("oyun planı düzeltildi" in str(x) for x in self.logs(d)), 6))
        caught = g.caught
        self.assertTrue(d.until(lambda: g.caught >= caught + 2, 8))
        self.assertIn("OYUN ŞU AN SÜRÜYOR", d.asked[1])
        d.s.tell("dur")
        d.idle()
        self.assertEqual(g.log[-1], "released")

    def logs(self, d):
        if not hasattr(d, "lines"):
            d.lines = []
            d.s.log = d.lines.append
        return d.lines

    def test_what_moves_goes_to_the_model_as_film(self):
        class Stream:
            def recent(self, n, _over):
                return [(1.8 - 0.6 * i, np.zeros((90, 160, 3), np.uint8)) for i in range(n)]
        d = self.desk([])
        p, view = d.s.pilot, SimpleNamespace(secret_rects=[])
        with mock.patch.object(p, "_stream_ok", lambda: True), mock.patch.object(p, "stream", Stream()):
            film = d.s._recent(view)
            self.assertEqual((len(film), film[0][0]), (4, -1.8))
            self.assertTrue(film[0][1].startswith(b"\xff\xd8"))
            view.secret_rects = [(0, 0, 10, 10)]            # a password on the screen: no film
            self.assertEqual(d.s._recent(view), [])

    def test_words_and_dangers_stop_it(self):
        d, g = self.game(self.plan(60), {"actions": [{"action": "done"}]})
        self.assertTrue(d.until(lambda: g.t > 0.3))
        d.s.tell("tamam bırak, bitirelim bunu")
        self.assertTrue(d.until(lambda: not d.s.busy, 3))
        d, g = self.game(self.plan(60), app="cs2.exe")
        d.idle()
        self.assertEqual(g.t, 0.0)
        self.assertIn("hile koruması", json.dumps(d.shown, ensure_ascii=False))
        self.at = (150, 90)                                 # a button that sends lies in the field that would be clicked into
        d, g = self.game(self.plan(60, do="click"))
        d.labels[:] = ["Gönder"]
        d.idle()
        self.assertEqual(g.t, 0.0)


if __name__ == "__main__":
    unittest.main()
