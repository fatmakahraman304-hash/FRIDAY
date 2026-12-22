"""The core on the phone, tablet, TV, projector and watch is the laptop's own: both are drawn and the pictures compared."""
import io
import os
import re
import shutil
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
CHROME = shutil.which("google-chrome") or shutil.which("chromium")
SIZE = 520                 # the size of the core on a 1080p laptop; line widths are the same there
POSES = {
    "idle": dict(flow=2.3, t=5.1, energy=.62, amp=0, listen=0, think=0, cpu=.34, ram=.61, born=1, ripples=[]),
    "speaking": dict(flow=7.7, t=12.4, energy=.95, amp=.7, listen=0, think=0, cpu=.72, ram=.48, born=1, ripples=[.2, .6]),
    "thinking": dict(flow=20.1, t=30.3, energy=.95, amp=0, listen=0, think=1, cpu=.9, ram=.8, born=1, ripples=[]),
}
COLOURS = {"pri": "#35d4ff", "amber": "#ffb341", "pri-dim": "#7fe3ff"}


def laptop(pose):
    from PyQt6.QtCore import QBuffer, QIODevice
    from PyQt6.QtGui import QColor, QImage, QPainter

    from gui.reactor import ArcReactor
    core = ArcReactor()
    core.labels = False
    for k, v in pose.items():
        setattr(core, k if k in ("flow", "t", "cpu", "ram", "born") else "_" + k, v)
    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#02070d"))
    p = QPainter(img)
    core.paint(p, SIZE / 2, SIZE / 2, SIZE / 2 / 1.18, QColor(COLOURS["pri"]), QColor(COLOURS["pri-dim"]), QColor("#fff"),
               pose["amp"], pose["amp"] > .04, amber=QColor(COLOURS["amber"]))
    p.end()
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


class SameCore(unittest.TestCase):
    @unittest.skipUnless(CHROME, "Chrome not installed")
    def test_pictures_match(self):
        from PIL import Image, ImageChops, ImageFilter, ImageStat
        from PyQt6.QtWidgets import QApplication
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright yok")
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        css = ";".join(f"--{k}:{v}" for k, v in COLOURS.items())
        got = {}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": SIZE, "height": SIZE})
            page.set_content(f"<style>:root{{{css}}}body{{margin:0;background:#02070d}}canvas{{display:block;width:{SIZE}px;height:{SIZE}px}}</style><canvas id=c></canvas>")
            page.add_script_tag(path=str(ROOT / "web" / "reactor.js"))
            page.evaluate("window.r=FridayReactor(document.getElementById('c'));r.paused=true")
            for name, pose in POSES.items():
                page.evaluate("p=>{r.state=p.think?'thinking':p.amp?'speaking':'idle';r.pose(p)}", pose)
                got[name] = page.screenshot()
            browser.close()

        def soft(data):
            return Image.open(io.BytesIO(data)).convert("RGB").filter(ImageFilter.GaussianBlur(2))
        for name, pose in POSES.items():
            a, b = soft(laptop(pose)), soft(got[name])
            worst = max(ImageStat.Stat(ImageChops.difference(a, b)).mean)
            self.assertLess(worst, 3.0, f"{name}: mean difference {worst:.2f}")
        # and the measure does tell two different cores apart
        far = max(ImageStat.Stat(ImageChops.difference(soft(laptop(POSES["idle"])), soft(got["thinking"]))).mean)
        self.assertGreater(far, 3.0)

    def test_every_screen_feeds_it_the_laptops_load(self):
        for page in ("web/app.js", "dashboard/static/app.html", "dashboard/static/tv.html"):
            self.assertRegex((ROOT / page).read_text(encoding="utf-8"), r"core\.setLoad\(", page)
        from unittest.mock import patch
        with patch("core.sync_hub.health", return_value={"cpu": 41, "ram": 63, "disk": 90}):
            from dashboard.server import DashboardServer
            srv = DashboardServer.__new__(DashboardServer)
            import types
            srv._screen_ws, srv._state = {}, "IDLE"
            srv._self_info = lambda: {"name": "Laptop"}
            srv._discovery = types.SimpleNamespace(peers=lambda: [])
            srv._screens = types.SimpleNamespace(listing=lambda _on: [])
            me = srv.devices()["self"]
        self.assertEqual((me["cpu"], me["ram"], "disk" in me), (41, 63, False))

    def test_same_proportions(self):
        js = (ROOT / "web" / "reactor.js").read_text(encoding="utf-8")
        from gui import reactor
        self.assertEqual([int(x) for x in re.search(r"TICKS=(\d+),SEGMENTS=(\d+),BARS=(\d+),SPARKS=(\d+)", js).groups()],
                         [reactor.N_TICKS, reactor.N_SEGMENTS, reactor.N_BARS, reactor.N_SPARKS])


if __name__ == "__main__":
    unittest.main()
