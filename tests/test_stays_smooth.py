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
    from gui.window import _ready_for_the_globe
    _ready_for_the_globe(c)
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

    def test_a_dead_globe_does_not_take_friday_along(self):
        _app()
        from gui.earth_panel import LAYERS, EarthPanel
        from types import SimpleNamespace
        said, loads = [], []
        me = SimpleNamespace(_loaded=True, _layers={n: {"busy": True, "due": 9.0} for n in LAYERS}, _say=said.append, _again=lambda: loads.append(1), view=object())
        with mock.patch("gui.earth_panel.QTimer.singleShot", lambda _ms, fn: fn()):
            for _ in range(3):
                EarthPanel._globe_died(me)
        self.assertEqual(len(loads), 2)
        self.assertIn("Düz harita", said[-1])
        self.assertFalse(me._loaded)


class AuditApart(unittest.TestCase):
    def test_what_computes_long_does_not_run_inside_friday(self):
        from core import audit_apart, audit_mode
        audit_mode.begin()
        used = time.process_time()
        with audit_mode.running():
            status, detail, _fix = audit_apart.run("core.system_audit", "chat_lines")
        self.assertEqual(status, "ok", detail)
        self.assertLess(time.process_time() - used, 0.6)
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
