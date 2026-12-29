"""28.12.2026: "tartışma odasına girince çok kasıyor". One busy thread and the window showed five pictures a second, because drawing one
asked for the interpreter a hundred times. The pictures come from a process of their own now (gui/drawn_apart.py, gui/draw_page.py)."""
import os
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget


def _a_core() -> dict:
    from gui.reactor import ArcReactor
    core = ArcReactor()
    core.born = 1.0
    return core.said()


CORE = _a_core()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from gui import drawn_apart
        self.da = drawn_apart
        fresh = drawn_apart.Painter()
        self.addCleanup(lambda: (fresh.end(), setattr(drawn_apart, "_painter", None)))
        patch = mock.patch.object(drawn_apart, "_painter", fresh)
        patch.start()
        self.addCleanup(patch.stop)
        self.him = fresh

    def until(self, ok, seconds=40):
        end = time.monotonic() + seconds
        while not ok() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.002)
        return ok()

    def core(self):
        from gui.hud import HudCanvas
        v = HudCanvas("")
        v.resize(700, 600)
        v.show()
        v.end_opening()
        v.hud_style = "core"
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.hide)
        front = mock.patch.object(HudCanvas, "_in_front", return_value=True)
        front.start()
        self.addCleanup(front.stop)
        return v


class Pictures(Base):
    def test_the_core_draws_itself_until_the_other_does(self):
        v = self.core()
        self.assertIsNone(v._sheet.image())
        self.assertFalse(v.grab().isNull())
        self.assertTrue(self.until(lambda: v._sheet.came), list(self.him.errors))
        there = v._sheet.image().copy()
        w = there.width()
        self.assertGreater(max(there.pixelColor(x, y).lightness() for x in range(0, w, 6) for y in range(0, w, 6)), 120, "the picture is empty")
        with mock.patch.object(v._reactor, "picture") as here:
            v.grab()
        here.assert_not_called()

    def test_the_core_rests_under_a_whole_screen(self):
        v = self.core()
        self.assertTrue(self.until(lambda: v._sheet.came), list(self.him.errors))
        v.covered = lambda: True
        self.until(lambda: False, .5)
        n = v._sheet._n
        self.until(lambda: False, .8)
        self.assertEqual(v._sheet._n, n)
        v.covered = lambda: False
        self.assertTrue(self.until(lambda: v._sheet._n > n + 5, 5), "it did not go on when the screen was closed")

    def test_the_network_page_does_not_draw_its_core(self):
        from gui.control_center import NetworkCanvas
        v = NetworkCanvas()
        v.resize(900, 640)
        v.show()
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.hide)
        v.set_data({"web": 3}, {"web": time.time()}, "Merhaba", set(), {"web": "ok"})
        for _ in range(60):
            v.advance(.03)
        self.assertFalse(v.grab().isNull())
        self.assertTrue(self.until(lambda: v._sheet.came or v.advance(.01)), list(self.him.errors))
        with mock.patch.object(v._reactor, "picture") as here, mock.patch.object(v, "_paint_ground") as ground:
            v.grab()
        here.assert_not_called()
        ground.assert_not_called()
        old = v._ground[0]
        v.set_data({"web": 4}, {}, "Başka", set(), {"web": "fail"})
        v.grab()
        self.assertIsNot(v._ground[0], old)

    def test_the_window_moves_though_a_thread_is_busy(self):
        v = self.core()
        self.assertTrue(self.until(lambda: v._sheet.came), list(self.him.errors))
        stop, shown = threading.Event(), []

        def burn():
            x = 0
            while not stop.is_set():
                for i in range(2000):
                    x += i * i
        v._sheet.arrived.connect(lambda: shown.append(time.monotonic()))
        busy = threading.Thread(target=burn, daemon=True)
        import sys
        before = sys.getswitchinterval()
        sys.setswitchinterval(.001)
        busy.start()
        try:
            self.until(lambda: False, 3)
        finally:
            stop.set()
            busy.join()
            sys.setswitchinterval(before)
        print(f"\n[akıcılık] yoğun iş varken saniyede {len(shown) / 3:.0f} resim")
        self.assertGreater(len(shown), 18)                     # it was fifteen in three seconds; a slow test computer gets some room

    def test_the_core_under_a_page_is_not_drawn(self):
        from gui.hud import HudCanvas
        box = QWidget()
        lay = QVBoxLayout(box)
        hud = HudCanvas("")
        lay.addWidget(hud)
        box.resize(700, 600)
        box.show()
        self.addCleanup(box.deleteLater)
        self.addCleanup(box.hide)
        hud.end_opening()
        with mock.patch.object(HudCanvas, "_in_front", return_value=True):
            self.assertTrue(self.until(lambda: hud._sheet.came), list(self.him.errors))
            page = QWidget(box)
            page.setAutoFillBackground(True)
            page.setGeometry(box.rect())
            page.show()
            self.until(lambda: False, .8)
            n = hud._sheet._n
            self.until(lambda: False, 1)
            self.assertLess(hud._sheet._n - n, 4)
            page.hide()
            n = hud._sheet._n
            self.assertTrue(self.until(lambda: hud._sheet._n > n + 5, 5), "it did not go on when the page was gone")

    def test_it_ends_three_times_and_the_room_draws_itself(self):
        v = self.core()
        for _ in range(self.da.LIVES):
            self.assertTrue(self.until(lambda: self.him.heard and self.him.proc is not None and v._sheet.came), list(self.him.errors))
            v._sheet.came, old = 0.0, self.him.proc
            old.kill()
            self.assertTrue(self.until(lambda: self.him.proc is not old))
        self.until(lambda: False, .3)
        self.assertIsNone(self.him.proc)
        with mock.patch.object(v._reactor, "picture", wraps=v._reactor.picture) as here:
            self.assertTrue(self.until(lambda: here.called, 3))

    def test_one_that_hangs_is_replaced(self):
        sheet = self.da.Sheet()
        self.assertTrue(self.until(lambda: sheet.ask(64, 64, core=CORE, face=None) and sheet.came))
        first, sheet.waits = self.him.proc, time.monotonic() - self.da.SILENT - 1
        sheet.ask(64, 64, core=CORE, face=None)
        self.assertIsNot(self.him.proc, first)
        first.wait(10)
        sheet.close()

    def test_it_ends_with_friday(self):
        sheet = self.da.Sheet()
        sheet.ask(64, 64, core=CORE, face=None)
        proc = self.him.proc
        proc.stdin.close()
        self.assertEqual(proc.wait(30), 0)

    def test_the_face_too(self):
        from core.avatar import HoloAvatar
        from gui.reactor import ArcReactor
        face, core, sheet = HoloAvatar(), ArcReactor(), self.da.Sheet()
        if face.broken:
            self.skipTest("yüzün resmi yok")
        core.born = 1.0
        face.step(.03, .5, speaking=True)
        self.assertTrue(self.until(lambda: sheet.ask(260, 260, core=core.said(), face=face.looks()) and sheet.came), list(self.him.errors))
        with_face = sheet.image().copy()
        self.assertTrue(self.until(lambda: not sheet.waits))                    # one with the face may still be on its way
        sheet.came = 0.0
        self.assertTrue(self.until(lambda: sheet.ask(260, 260, core=core.said(), face=None) and sheet.came))
        self.assertNotEqual(with_face, sheet.image().copy())
        sheet.close()


class Pulse(Base):
    def test_it_says_where_the_window_stood_still(self):
        from gui import pulse
        pulse.halts.clear()
        with mock.patch.object(pulse, "_timer", None):
            pulse.start(self.app)
            self.until(lambda: False, .3)

            def slow_step():
                time.sleep(.6)
            slow_step()
            self.assertTrue(self.until(lambda: pulse.halts, 3))
            pulse.stop()
        row = pulse.worst()[0]
        self.assertGreater(row["longest"], .4)
        self.assertIn("slow_step", row["where"])


class Layers(Base):
    def test_only_what_moves_on_the_whole_screen_is_painted(self):
        from gui.agent_overlay import AgentOverlay
        from gui.hud_cards import HudCards
        v = AgentOverlay()
        self.addCleanup(v.deleteLater)
        v.status("Çalışıyorum")
        v.resize(1920, 1080)
        self.until(lambda: False, .2)
        with mock.patch.object(v, "update") as asked:
            v._beat()
        self.assertLess(asked.call_args.args[0].height(), 140)
        self.assertEqual(v._timer.interval(), 100)
        v.status("")
        v._beat()
        v._beat()
        self.assertFalse(v.isVisible())
        under = QWidget()
        under.resize(1600, 900)
        cards = HudCards(under)
        under.show()
        self.addCleanup(under.deleteLater)
        self.addCleanup(under.hide)
        cards.push({"kind": "action", "id": "a", "title": "İŞ", "state": "running"})
        with mock.patch.object(cards, "update") as asked:
            cards._tick()
        self.assertLess(asked.call_args.args[0].width(), 800)


if __name__ == "__main__":
    unittest.main()
