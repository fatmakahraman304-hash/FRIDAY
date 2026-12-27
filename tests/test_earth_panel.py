"""The 3D world map panel: loads its local page, searches, and moves the camera."""
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --no-sandbox")

from PyQt6.QtCore import QUrl


class EarthPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("PyQt6-WebEngine is not installed")
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["friday-tests"])

    def wait(self, check, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            if check():
                return True
            time.sleep(.02)
        return False

    def js(self, panel, code):
        box = {}
        panel.view.page().runJavaScript(code, lambda v: box.setdefault("v", v))
        self.wait(lambda: "v" in box, 5)
        return box.get("v")

    def setUp(self):
        from gui.earth_panel import EarthPanel
        self.panel = EarthPanel()
        self.panel.resize(900, 600)
        self.panel.show()

        def dispose():
            from PyQt6.QtCore import QCoreApplication, QEvent
            self.panel.hide()
            self.panel.deleteLater()
            # deleteLater only runs from an event loop; the test has none, so
            # the deferred deletes (panel, then page, then profile — the order
            # QtWebEngine needs) are flushed here explicitly.
            for _ in range(3):
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
                self.app.processEvents()
        self.addCleanup(dispose)

    def test_only_bundled_files_and_two_hosts_are_reachable(self):
        from gui.earth_panel import EARTH_ROOT, allowed_resource
        self.assertTrue(allowed_resource(QUrl.fromLocalFile(str(EARTH_ROOT / "earth.js"))))
        self.assertTrue(allowed_resource(QUrl("https://cesium.com/x.js")))
        for bad in ("https://evil.example/x.js", "http://cesium.com/x.js", "https://u:p@cesium.com/",
                    "https://cesium.com:8443/", "file:///etc/passwd"):
            self.assertFalse(allowed_resource(QUrl(bad)), bad)

    def test_page_loads_and_explains_itself_without_crashing(self):
        self.assertTrue(self.wait(lambda: self.panel._loaded, 20), "index.html did not load")
        self.assertTrue(self.js(self.panel, "typeof window.fridayEarth === 'object'"))
        # With or without the network the page says what it is doing.
        self.assertTrue(self.js(self.panel, "document.getElementById('readout').textContent.length > 0"))

    def test_search_outcomes(self):
        p = self.panel
        cases = [
            ([{"name": "Ankara", "lat": 39.93, "lon": 32.86}], "Ankara"),
            ([], "Yer bulunamadı"),
            ([{"name": "Bozuk", "lat": "x", "lon": None}], "Yer bulunamadı"),
        ]
        for places, expect in cases:
            with patch("plugins.normal_map.search", return_value=places):
                p.query.setText("yer")
                p.search()
                self.assertTrue(self.wait(lambda: p.search_button.isEnabled(), 5))
            self.assertIn(expect, p.status.text())
        self.assertEqual(p._pending, {"lat": 39.93, "lon": 32.86, "zoom": 12})
        with patch("plugins.normal_map.search", side_effect=OSError("offline")):
            p.search()
            self.assertTrue(self.wait(lambda: p.search_button.isEnabled(), 5))
        self.assertIn("ulaşılamadı", p.status.text())
        two = [{"name": "Paris, FR", "lat": 48.85, "lon": 2.35}, {"name": "Paris, TX", "lat": 33.66, "lon": -95.55}]
        with patch("plugins.normal_map.search", return_value=two), \
             patch("PyQt6.QtWidgets.QInputDialog.getItem", return_value=("Paris, TX", True)):
            p.search()
            self.assertTrue(self.wait(lambda: p.search_button.isEnabled(), 5))
        self.assertEqual(p.status.text(), "Paris, TX")
        self.assertEqual(p._pending["lon"], -95.55)

    def test_layers_are_asked_for_shown_and_told(self):
        from core import world_live
        p = self.panel
        self.assertTrue(self.wait(lambda: p._loaded, 20))
        row = {"id": "d1", "lat": 35.0, "lon": 33.0, "size": 4.0, "when": time.time(), "title": "Kıbrıs", "lines": ["Büyüklük 4,0"]}
        sent = []
        with patch.object(world_live, "quakes", return_value=[row]), patch.object(world_live, "planes", side_effect=ConnectionError("Uçuş servislerine ulaşılamadı.")), \
             patch.object(p, "_js", lambda *a: sent.append(a)):
            p.set_layer("quakes", True)
            self.assertTrue(self.wait(lambda: "1 deprem" in p.status.text(), 5), p.status.text())
            self.assertEqual(sent[-1], ("draw", "show", "quakes", [row]))
            p.set_layer("planes", True)
            self.assertTrue(self.wait(lambda: "ulaşılamadı" in p.status.text(), 8), p.status.text())
            self.assertGreater(p._layers["planes"]["due"], time.monotonic() + 20)       # not asked again at once
            p.clear()
            self.assertEqual(p.status.text(), "")
            self.assertFalse(any(s["on"] for s in p._layers.values()))

    def test_a_way_fills_the_fields_and_is_drawn(self):
        p, sent = self.panel, []
        with patch.object(p, "_js", lambda *a: sent.append(a)):
            p.show_route({"points": [[33.9, 35.1], [33.3, 35.2]], "start": "Gazimağusa", "end": "Lefkoşa", "distance": 69023, "duration": 4141, "way": "car"})
        self.assertFalse(p.route_row.isHidden())
        self.assertEqual((p.start.text(), p.end.text()), ("Gazimağusa", "Lefkoşa"))
        self.assertEqual(sent[-1][:2], ("draw", "route"))
        self.assertEqual((sent[-1][2]["far"], sent[-1][2]["long"]), ("69 km", "1 saat 9 dakika"))

    def test_destination_rejects_bad_coordinates(self):
        from gui.earth_panel import destination
        for bad in ((91, 0), (0, 181), (float("nan"), 0)):
            with self.assertRaises(ValueError):
                destination(*bad)
        self.assertEqual(destination(0, 0, 40)["height"], 120.0)


if __name__ == "__main__":
    unittest.main()
