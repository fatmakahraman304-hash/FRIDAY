"""27.12.2026, the owner's laptop: little empty "pythonw" windows in the code page, FRIDAY "closing" when a way was asked for on the globe,
and everything a second late during Skydive and the audit. Each cause, so that it does not come back."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


_kept = []


def _app():
    from PyQt6.QtWidgets import QApplication
    if QApplication.instance() is None:
        _kept.append(QApplication([]))                     # nobody else holds it
    return QApplication.instance()


class NoStrayWindows(unittest.TestCase):
    def test_no_piece_of_the_code_page_is_ever_a_window_of_its_own(self):
        from PyQt6.QtCore import QEvent
        from PyQt6.QtWidgets import QApplication, QWidget
        _app()
        from code_chat import settings_page as sp
        from code_chat.view import CodeChatView
        seen, real = [], QWidget.setVisible

        def shown(self, on):
            if on and self.parent() is None and self is not view:
                seen.append(f"{type(self).__name__} {getattr(self, 'text', lambda: '')()}"[:80])
            real(self, on)
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d, "LOCALAPPDATA": d}):
            view = CodeChatView()
            view.resize(1300, 800)
            real(view, True)
            with mock.patch.object(QWidget, "setVisible", shown), mock.patch.object(QWidget, "show", lambda self: shown(self, True)):
                view.show_settings()
                page = view.findChild(sp.SettingsPage)
                for key, _name in sp.SECTIONS:
                    page.show_section(key)
                    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            page.close_page()
            view.close()
        self.assertEqual(seen, [])

    def test_nobody_listens_to_every_event_of_the_application(self):
        """An event filter on the application runs Python for every event of every object: slow, and it crashed PyQt."""
        found = [f"{p.relative_to(ROOT)}" for d in ("core", "gui", "code_chat", "actions", "plugins") for p in (ROOT / d).rglob("*.py")
                 if "app.installEventFilter(" in p.read_text(encoding="utf-8") or "instance().installEventFilter(" in p.read_text(encoding="utf-8")]
        self.assertEqual(found, [])


class GlobeApart(unittest.TestCase):
    """What draws with the graphics card runs beside FRIDAY, not inside her (27.12.2026: a way on the globe ended her)."""

    def _panel(self):
        app = _app()
        from gui.globe_view import available
        if not available():
            self.skipTest("PyQt6-WebEngine yok")
        env = {"QT_QPA_PLATFORM": "offscreen", "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu --no-sandbox"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        self.kept = [0]
        for name, stand in (("get_globe_way", lambda: self.kept[-1]), ("save_globe_way", self.kept.append)):
            patch = mock.patch("memory.config_manager." + name, stand)
            patch.start()
            self.addCleanup(patch.stop)
        from gui.earth_panel import EarthPanel
        panel = EarthPanel()
        self.addCleanup(lambda: (panel.view and panel.view.stop(), panel.close()))

        def wait(check, seconds=40):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not check():
                app.processEvents()
                time.sleep(.01)
            return bool(check())
        return panel, wait

    def test_the_page_dies_and_the_globe_is_drawn_in_the_next_way(self):
        """28.12.2026: on the owner's computer it ended three times and nothing was left of Dünya."""
        panel, wait = self._panel()
        self.assertTrue(wait(lambda: panel._loaded))
        way = {"points": [[33.9, 35.1], [33.3, 35.2]], "start": "Mağusa", "end": "Lefkoşa", "distance": 69023, "duration": 4141, "way": "car", "words": "69 km"}
        panel.show_route(way)
        seen = [panel.view.way]
        for _ in range(3):
            now = panel.view._proc
            now.proc.kill()
            self.assertTrue(wait(lambda: panel._loaded and panel.view._proc not in (None, now)))
            self.assertIsNotNone(panel._drawn_route)                  # it is drawn again on the new globe
            seen.append(panel.view.way)
        self.assertEqual(seen, ["card", "software", "pictures", "pictures"])
        self.assertEqual(self.kept[-1], 2)                            # the next opening begins with what held
        panel.resize(900, 600)
        panel.show()
        self.assertTrue(wait(lambda: panel.view._picture is not None and not panel.view._picture.isNull()))
        panel.view._proc.proc.kill()
        self.assertTrue(wait(lambda: panel.flat is not None))
        quake = {"id": "d1", "lat": 35.1, "lon": 33.6, "size": 5.0, "when": time.time(), "title": "Kıbrıs", "lines": ["Büyüklük 5,0"]}
        with mock.patch("core.world_live.quakes", return_value=[quake]):
            panel.set_layer("quakes", True)
            self.assertTrue(wait(lambda: panel.flat.rows.get("quakes")))
        self.assertEqual(panel.flat.route_points, way["points"])
        self.assertIn("1 deprem", panel.status.text())
        panel.go_to(35, 33)
        middle = panel.flat.centre()
        self.assertAlmostEqual(middle["lat"], 35, places=4)
        self.assertAlmostEqual(middle["lon"], 33, places=4)
        panel.flat.grab()
        self.assertFalse(panel.again_button.isHidden())
        panel.try_globe()
        self.assertTrue(wait(lambda: panel._loaded))
        self.assertEqual((panel.view.way, panel.flat), ("card", None))

    def test_a_click_on_the_flat_world_tells_what_is_there(self):
        app = _app()
        from PyQt6.QtCore import QPoint, Qt
        from PyQt6.QtTest import QTest

        from gui.flat_world import FlatWorld
        world = FlatWorld()
        self.addCleanup(world.close)
        world.resize(600, 400)
        with mock.patch.object(world, "load_tiles"):
            world.show()
            row = {"id": "p1", "lat": 35.0, "lon": 33.0, "heading": 90, "title": "THY 1", "lines": ["9.000 m"]}
            world.call("draw", "show", "planes", [row])
            QTest.mouseClick(world, Qt.MouseButton.LeftButton, pos=world.rect().center())
            self.assertIs(world.chosen, row)
            world.grab()
            QTest.mouseClick(world, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
            self.assertIsNone(world.chosen)
            world.call("draw", "hide", "planes")
            self.assertEqual(world.rows, {})
        app.processEvents()

    def test_without_the_card_means_without_it(self):
        from gui import globe_view
        asked = {}
        for way in globe_view.WAYS:
            with mock.patch.object(globe_view.subprocess, "Popen", side_effect=lambda cmd, env, **kw: asked.update({way: (cmd, env)}) or (_ for _ in ()).throw(OSError())), \
                    mock.patch.dict(os.environ, {"QTWEBENGINE_CHROMIUM_FLAGS": "", "QT_QUICK_BACKEND": ""}):
                self.assertRaises(OSError, globe_view._Process, print, way)
        self.assertEqual(asked["card"][1]["QTWEBENGINE_CHROMIUM_FLAGS"], "")
        for way in ("software", "pictures"):
            _cmd, env = asked[way]
            self.assertIn("--use-angle=" + ("d3d11-warp" if os.name == "nt" else "swiftshader"), env["QTWEBENGINE_CHROMIUM_FLAGS"])
            self.assertEqual(env["QT_QUICK_BACKEND"], "software")         # the window it is shown in, too
        self.assertEqual((asked["pictures"][0][-1], asked["pictures"][1]["QT_QPA_PLATFORM"]), ("pictures", "offscreen"))

    def test_a_page_that_cannot_draw_goes_to_the_next_way(self):
        panel, wait = self._panel()
        self.assertTrue(wait(lambda: panel._loaded))
        panel._page_says("")
        panel._page_says("Harita görüntüleri alınamadı.")             # the internet, not the drawing
        self.assertEqual(panel._way, 0)
        panel._page_says("3D dünya başlatılamadı: WebGL")
        self.assertEqual(panel._way, 1)

    def test_a_page_that_hangs_is_ended(self):
        import psutil

        from gui import globe_view
        panel, wait = self._panel()
        self.assertTrue(wait(lambda: panel._loaded))
        first = panel.view._proc
        with mock.patch.object(globe_view, "SILENT", 4):
            # In a Windows .venv python.exe only starts the real one: stopping it alone left the globe answering.
            page = psutil.Process(first.proc.pid)
            for one in [page, *page.children(recursive=True)]:
                one.suspend()
            self.assertTrue(wait(lambda: panel.view._proc is not None and panel.view._proc is not first and panel._loaded, 60))
        self.assertEqual(panel._way, 1)

    def test_the_end_is_heard_though_a_helper_keeps_the_pipe(self):
        """A helper that outlives the hanging page held its pipe open, and FRIDAY went on waiting for it (27.12.2026, the release's tests)."""
        import psutil

        from gui import globe_view
        helper = "import time; time.sleep(60)"
        page = f"import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', {helper!r}]); print(p.pid, flush=True); time.sleep(60)"
        real, heard = subprocess.Popen, []

        def popen(_cmd, **kw):
            return real([sys.executable, "-c", page], **kw)
        with mock.patch.object(globe_view.subprocess, "Popen", popen):
            process = globe_view._Process(lambda _p, kind, value: heard.append(value) if kind == "died" else None)
        parent, end = psutil.Process(process.proc.pid), time.monotonic() + 20
        while not (kids := parent.children(recursive=True)) and time.monotonic() < end:
            time.sleep(.05)
        self.addCleanup(lambda: [k.kill() for k in kids if k.is_running()])
        process.proc.kill()                                          # only the page: its helper lives on
        end = time.monotonic() + 8
        while not heard and time.monotonic() < end:
            time.sleep(.05)
        self.assertEqual(len(heard), 1)

    def test_it_ends_with_friday_and_rests_when_asked(self):
        panel, wait = self._panel()
        self.assertTrue(wait(lambda: panel._loaded))
        proc = panel.view._proc
        proc.proc.stdin.close()                                       # what happens when FRIDAY ends, however she ends
        self.assertEqual(proc.proc.wait(10), 0)
        self.assertTrue(wait(lambda: panel._loaded and panel.view._proc is not proc))
        second = panel.view._proc
        panel.rest()
        self.assertFalse(panel.view.running())
        second.proc.wait(10)
        panel.show()
        self.assertTrue(wait(lambda: panel._loaded and panel.view.running()))

    def test_friday_herself_does_not_load_the_web_engine_for_it(self):
        code = ("import sys; from PyQt6.QtWidgets import QApplication; a = QApplication(['x']); from gui.earth_panel import EarthPanel; p = EarthPanel(); "
                "print('YUKLU' if any('WebEngine' in m for m in sys.modules) else 'TEMIZ', flush=True); p.view and p.view.stop()")
        got = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT)},
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        self.assertIn("TEMIZ", got.stdout, got.stderr[-600:])

    def test_a_card_over_the_globe_gets_its_hole(self):
        app = _app()
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QVBoxLayout, QWidget

        from gui.globe_view import GlobeView
        win = QWidget()
        win.resize(600, 400)
        page = QWidget()
        lay = QVBoxLayout(win)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(page)
        inner = QVBoxLayout(page)
        inner.setContentsMargins(10, 20, 10, 10)
        globe = GlobeView()
        inner.addWidget(globe)
        win.show()
        card, glow = QWidget(win), QWidget(win)
        glow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)   # an effect that is only seen, over everything
        for w, r in ((card, (110, 120, 200, 100)), (glow, (0, 0, 600, 400))):
            w.setGeometry(*r)
            w.show()
            w.raise_()
        app.processEvents()
        sent = []
        globe._proc = mock.Mock(send=lambda **said: sent.append(said))
        globe._look_over()
        globe._look_over()
        card.hide()
        globe._look_over()
        globe._proc = None
        self.assertEqual(sent, [{"holes": [[100, 100, 200, 100]]}, {"holes": []}])
        win.close()


class OneWindow(unittest.TestCase):
    def test_the_first_web_page_does_not_rebuild_the_window(self):
        if sys.platform == "win32":
            env = {"QT_QPA_PLATFORM": "windows"}
        elif os.environ.get("DISPLAY"):
            env = {"QT_QPA_PLATFORM": "xcb", "LIBGL_ALWAYS_SOFTWARE": "1"}
        else:
            self.skipTest("ekran yok")
        script = """
import sys, time
from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget
QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
import PyQt6.QtWebEngineWidgets as web
app = QApplication(sys.argv)
w = QMainWindow(); c = QWidget(); w.setCentralWidget(c); lay = QVBoxLayout(c)
if sys.argv[1] == "ready":
    from gui.window import _ready_for_web_pages
    _ready_for_web_pages(c)
w.resize(500, 300); w.show()
def pump(s):
    end = time.time() + s
    while time.time() < end: app.processEvents(); time.sleep(.005)
pump(1); before = int(w.winId())
v = web.QWebEngineView(); lay.addWidget(v); v.setHtml("<p>x"); pump(2.5)
print("AYNI" if int(w.winId()) == before else "BASKA", flush=True)
import os; os._exit(0)
"""
        env = {**os.environ, **env, "QTWEBENGINE_DISABLE_SANDBOX": "1", "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu", "PYTHONPATH": str(ROOT)}
        def run(how):
            return subprocess.run([sys.executable, "-c", script, how], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        if os.environ.get("GITHUB_ACTIONS"):                # said in the run, so that it is known whether the dot is still needed
            print(f"::notice::pencere, hazırlıksız: {run('plain').stdout.strip()}", file=sys.__stdout__, flush=True)
        got = run("ready")
        self.assertIn("AYNI", got.stdout, got.stderr[-800:])


class Lighter(unittest.TestCase):
    def test_the_small_picture_of_the_screen(self):
        import numpy as np

        from core import screen_stream as ss
        page = np.full((1200, 1920, 4), 250, np.uint8)
        page[300:360, 400:1100, :3] = 20                                       # a line of writing
        a = ss.thumbnail(page)
        self.assertEqual(a.shape, (90, 160))
        self.assertLess(a[24:26, 40:80].mean(), 60)
        moved = np.roll(page, 40, axis=0)
        self.assertGreater(ss._spots(ss.thumbnail(moved), a), 40)
        self.assertEqual(ss._spots(ss.thumbnail(page), a), 0)

    def test_the_stream_rests_until_it_is_asked(self):
        import numpy as np

        from core import screen_stream as ss
        n = []
        with mock.patch.object(ss, "REST_AFTER", 0.3):
            s = ss.ScreenStream(grab=lambda: n.append(1) or np.zeros((2, 2), np.int16), fps=50).start()
            try:
                time.sleep(0.6)
                resting = len(n)
                time.sleep(0.6)
                self.assertLess(len(n) - resting, 5)
                t = time.monotonic()
                s._wait_frames(2, 2.0)                                          # wakes at once, no half second lost
                self.assertLess(time.monotonic() - t, 0.4)
            finally:
                s.stop()

    def test_a_long_way_becomes_light_and_keeps_its_bends(self):
        import math

        from plugins._map_route import _light
        way = [[33 + i * 1e-4, 35 + (.2 if 9000 < i < 9400 else 0) + 1e-6 * math.sin(i)] for i in range(20000)]
        t = time.monotonic()
        got = _light(way)
        self.assertLess(time.monotonic() - t, 5)
        self.assertLessEqual(len(got), 1500)
        self.assertEqual((got[0], got[-1]), (way[0], way[-1]))
        self.assertAlmostEqual(max(p[1] for p in got), 35.2, places=4)
        self.assertEqual(_light(way[:50]), way[:50])

    def test_the_layer_over_the_screen_paints_only_where_something_is(self):
        _app()
        from PyQt6.QtCore import QRect

        from gui.skydive import SkyLayer
        layer = SkyLayer()
        layer.resize(1920, 1080)
        layer.flying, asked = True, []
        with mock.patch.object(SkyLayer, "update", lambda _s, *a: asked.append(a)):
            for _ in range(5):
                layer._beat()
        self.assertTrue(asked and all(a and isinstance(a[0], QRect) and a[0].width() < 200 for a in asked), asked)
        layer.deleteLater()


class AuditApart(unittest.TestCase):
    def test_what_computes_long_does_not_run_inside_friday(self):
        from core import audit_apart, audit_mode
        audit_mode.begin()
        used = time.thread_time()                          # this thread's own: what other tests left running is not the audit's work
        with audit_mode.running():
            status, detail, _fix = audit_apart.run("core.system_audit", "chat_lines")
        self.assertEqual(status, "ok", detail)
        self.assertLess(time.thread_time() - used, 0.6)
        with self.assertRaises(ValueError):
            audit_apart.run("os", "system")
        self.assertEqual(audit_apart.main(["os", "getcwd"]), 2)

    def test_the_window_gets_its_turn_beside_busy_threads(self):
        self.assertIn("sys.setswitchinterval(0.001)", (ROOT / "main.py").read_text(encoding="utf-8"))


class Followed(unittest.TestCase):
    def test_a_closed_tab_is_opened_again_when_chrome_comes_later_than_friday(self):
        from core import chrome_bridge, whatsapp_chat
        asked, there = [], [False]
        driver = mock.Mock(app="Telegram", ready=lambda **_k: asked.append(there[0]))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(chrome_bridge, "available", lambda: there[0]):
            me = whatsapp_chat.Assistant(driver, file=Path(d) / "t.json")
            me.log = me.say = lambda _t: None
            me._trouble("köprü yok")
            me._trouble("köprü yok")
            self.assertEqual(asked, [False])
            there[0] = True
            for _ in range(3):
                me._trouble("sekme yok")
            self.assertEqual(asked, [False, True])                             # once, not every twenty seconds


class HardCrash(unittest.TestCase):
    def test_a_crash_below_python_is_told_at_the_next_start(self):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "PYTHONPATH": str(ROOT)}

            def start(rest):
                code = f"import sys; from pathlib import Path; from core import logbook; logbook.install(Path({str(Path(d) / 'logs')!r})); {rest}"
                return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, timeout=60)
            self.assertNotEqual(start("import ctypes; ctypes.string_at(0)").returncode, 0)
            time.sleep(1.1)                                                     # the runs are told apart by the second
            start("from core import session_record as s; s.end(0)")
            log = (Path(d) / "logs" / "friday.log").read_text(encoding="utf-8")
            self.assertIn("Python'un altında", log)
            self.assertIn("string_at", log)
            time.sleep(1.1)
            start("pass")
            log = (Path(d) / "logs" / "friday.log").read_text(encoding="utf-8")
            self.assertEqual(log.count("Python'un altında"), 1)


if __name__ == "__main__":
    unittest.main()
