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
REST = dict(flow=2.3, t=5.1, energy=.62, amp=0, listen=0, think=0, cpu=.34, ram=.61, born=1)
POSES = {
    "kor": REST, "buz": REST, "mor": REST,
    "kor speaking": dict(REST, t=12.4, energy=.95, amp=.7, cpu=.72, ram=.48),
    "buz thinking": dict(REST, t=30.3, energy=.95, think=1, cpu=.9, ram=.8),
    "mor gathering": dict(REST, t=7.7, born=.62),
}


def laptop(kind, pose):
    from PyQt6.QtCore import QBuffer, QIODevice
    from PyQt6.QtGui import QColor, QImage, QPainter

    from gui.reactor import FRAME, ArcReactor
    core = ArcReactor(kind)
    for k, v in pose.items():
        setattr(core, k if k in ("flow", "t", "cpu", "ram", "born") else "_" + k, v)
    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#02070d"))
    p = QPainter(img)
    core.paint(p, SIZE / 2, SIZE / 2, SIZE / 2 / FRAME)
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
        got = {}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": SIZE, "height": SIZE})
            page.set_content(f"<style>body{{margin:0;background:#02070d}}canvas{{display:block;width:{SIZE}px;height:{SIZE}px}}</style><canvas id=c></canvas>")
            page.add_script_tag(path=str(ROOT / "web" / "reactor.js"))
            page.evaluate("window.r=FridayReactor(document.getElementById('c'));r.paused=true")
            for name, pose in POSES.items():
                page.evaluate("([k,p])=>{r.kind=k;r.pose(p)}", [name.split()[0], pose])
                got[name] = page.screenshot()
            browser.close()

        def soft(data):
            return Image.open(io.BytesIO(data)).convert("RGB").filter(ImageFilter.GaussianBlur(2))

        def apart(a, b):
            return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3
        for name, pose in POSES.items():
            worst = apart(soft(laptop(name.split()[0], pose)), soft(got[name]))
            self.assertLess(worst, 3.0, f"{name}: mean difference {worst:.2f}")
        # and the measure does tell two different cores apart
        self.assertGreater(apart(soft(laptop("kor", REST)), soft(got["buz"])), 3.0)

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

    def test_same_numbers(self):
        """The proportions, the light, the skin and the places on the face's sheet are the laptop's."""
        import json

        from core import look
        from gui import reactor
        js = (ROOT / "web" / "reactor.js").read_text(encoding="utf-8")
        self.assertEqual([int(x) for x in re.search(r"TICKS=(\d+),BARS=(\d+),WEAVE=(\d+),DUST=(\d+)", js).groups()],
                         [reactor.N_TICKS, reactor.N_BARS, reactor.N_WEAVE, reactor.N_DUST])
        flat = re.sub(r"\s", "", js)
        for kind, light in look.LIGHT.items():
            self.assertIn(kind + ":{" + ",".join(f"{k}:[{','.join(map(str, v))}]" for k, v in light.items()) + "}", flat)
            self.assertIn(kind + ":[" + ",".join(f"'{c}'" for c in look.SKIN[kind]) + "]", flat)
            self.assertIn(f"{kind}:'{look.EDGE[kind]}'", flat)
            self.assertIn(f"{kind}:'{look.NAMES[kind]}'", flat)
        meta = json.loads((ROOT / "core/friday_face_art/face.json").read_text(encoding="utf-8"))
        for key in ("frame", "centre", "middle", "mouth", "mouths_at", "lids", "lids_at", "eyes"):
            self.assertIn(f"{key}:{json.dumps(meta[key], separators=(',', ':'))}", flat)
        for name in ("face.webp", "eye.webp"):
            art = (ROOT / "core/friday_face_art" / name).read_bytes()
            self.assertEqual(art, (ROOT / "web" / name).read_bytes(), name)
            self.assertEqual(art, (ROOT / "dashboard/static" / name).read_bytes(), name)


if __name__ == "__main__":
    unittest.main()
