"""28.12.2026: "tartışma odasına girince çok kasıyor". One busy thread and the window showed five pictures a second, because drawing one
asked for the interpreter a hundred times. The pictures come from a process of their own now (gui/drawn_apart.py, gui/draw_page.py)."""
import os
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget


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

    def room(self):
        from core import debate
        from gui.debate_room import DebateRoomView
        v = DebateRoomView(room=debate.DebateRoom(brains={}))
        v.resize(1280, 720)
        v.show()
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.hide)
        return v


class Pictures(Base):
    def test_the_room_draws_itself_until_the_other_does(self):
        v = self.room()
        self.assertIsNone(v._sheet.image())
        self.assertFalse(v.grab().isNull())
        self.assertTrue(self.until(lambda: v._sheet.came), list(self.him.errors))
        self.assertEqual((v._sheet.image().width(), v._sheet.image().height()), (1280, 432))
        there = v._sheet.image().copy()
        self.assertGreater(max(there.pixelColor(x, 216 + d).blue() for x in range(60, 400, 4) for d in range(-60, 60, 3)), 120, "the picture is empty")
        with mock.patch.object(v.silk, "onto") as here:
            v.grab()
        here.assert_not_called()

    def test_the_window_moves_though_a_thread_is_busy(self):
        v = self.room()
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
        v = self.room()
        for _ in range(self.da.LIVES):
            self.assertTrue(self.until(lambda: self.him.heard and self.him.proc is not None and v._sheet.came), list(self.him.errors))
            v._sheet.came, old = 0.0, self.him.proc
            old.kill()
            self.assertTrue(self.until(lambda: self.him.proc is not old))
        self.until(lambda: False, .3)
        self.assertIsNone(self.him.proc)
        with mock.patch.object(v.silk, "onto", wraps=v.silk.onto) as here:
            self.assertTrue(self.until(lambda: here.called, 3))

    def test_one_that_hangs_is_replaced(self):
        sheet = self.da.Sheet()
        self.assertTrue(self.until(lambda: sheet.ask(64, 64, silk=[0.0, .5, 0, 0, 0, .5, 0]) and sheet.came))
        first, sheet.waits = self.him.proc, time.monotonic() - self.da.SILENT - 1
        sheet.ask(64, 64, silk=[0.0, .5, 0, 0, 0, .5, 0])
        self.assertIsNot(self.him.proc, first)
        first.wait(10)
        sheet.close()

    def test_it_ends_with_friday(self):
        sheet = self.da.Sheet()
        sheet.ask(64, 64, silk=[0.0, .5, 0, 0, 0, .5, 0])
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


if __name__ == "__main__":
    unittest.main()
