"""AR HUD: news/weather/to-do/system pages over the camera, turned by hand."""
import os
import time
import types
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import news
from plugins import ar_hud

RSS = b"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>Deprem: AFAD a&#231;&#305;klama yapt&#305; - AFAD</title><link>https://n/1</link>
<pubDate>Sun, 13 Dec 2026 07:41:00 GMT</pubDate><source url="https://afad">AFAD</source></item>
<item><title>Faiz karar&#305; a&#231;&#305;kland&#305; - Bloomberg HT</title><link>https://n/2</link>
<pubDate>Sat, 12 Dec 2026 07:30:00 GMT</pubDate><source url="x">Bloomberg HT</source></item>
<item><title>Faiz karar&#305; a&#231;&#305;kland&#305; - Bloomberg HT</title><link>https://n/3</link></item>
<item><title>Kaynaks&#305;z ba&#351;l&#305;k - NTV</title></item>
<item><title></title></item>
</channel></rss>"""


class News(unittest.TestCase):
    def test_parse_cleans_titles_sources_and_duplicates(self):
        items = news.parse(RSS)
        self.assertEqual([(i["title"], i["source"]) for i in items],
                         [("Deprem: AFAD açıklama yaptı", "AFAD"), ("Faiz kararı açıklandı", "Bloomberg HT"),
                          ("Kaynaksız başlık", "NTV")])
        self.assertRegex(items[0]["published"], r"^\d\d:\d\d$|^\d\d\.\d\d \d\d:\d\d$")
        self.assertEqual(news.parse(RSS, limit=1)[0]["link"], "https://n/1")

    def test_errors_are_sentences(self):
        with self.assertRaisesRegex(news.NewsError, "okunamadı"):
            news.parse(b"<rss><unclosed>")
        with patch.object(news, "_fetch", side_effect=OSError("offline")), \
             self.assertRaisesRegex(news.NewsError, "internet"):
            news.headlines()
        with patch.object(news, "_fetch", return_value=b"<rss><channel></channel></rss>"), \
             self.assertRaisesRegex(news.NewsError, "'uzay' hakkında"):
            news.headlines("uzay")

    def test_topic_goes_into_the_search_feed(self):
        seen = []
        with patch.object(news, "_fetch", side_effect=lambda url: seen.append(url) or RSS):
            news.headlines("yapay zekâ")
            news.headlines()
        self.assertIn("rss/search?q=yapay+zek%C3%A2", seen[0])
        self.assertEqual(seen[1], news.FEED)


class Builders(unittest.TestCase):
    def test_news_pages_of_three(self):
        items = [{"title": f"Başlık {i}", "source": "S", "published": "09:00", "link": ""} for i in range(7)]
        with patch.object(news, "headlines", return_value=items):
            p = ar_hud.news_payload("")
        self.assertEqual([len(x) for x in p["pages"]], [3, 3, 1])
        self.assertEqual(p["pages"][0][0], {"meta": "S · 09:00", "title": "Başlık 0", "body": ""})
        self.assertEqual(p["title"], "HABERLER")
        with patch.object(news, "headlines", return_value=items[:1]):
            self.assertEqual(ar_hud.news_payload("uzay")["title"], "HABERLER · UZAY")

    def test_weather_now_and_days(self):
        import core.open_data as od
        js = {"current": {"temperature_2m": 4.2, "apparent_temperature": 1.1, "weather_code": 2, "wind_speed_10m": 14},
              "daily": {"time": ["2026-12-13", "2026-12-14", "2026-12-15"], "temperature_2m_min": [-1, 0, 2],
                        "temperature_2m_max": [6, 8, 9], "weather_code": [2, 61, 3],
                        "precipitation_probability_max": [10, 70, 30]}}
        with patch.object(od, "geocode", return_value={"lat": 1, "lon": 2, "name": "Ankara, Türkiye"}), \
             patch.object(od, "_get", return_value=js):
            p = ar_hud.weather_payload("Ankara")
        cards = [c for page in p["pages"] for c in page]
        self.assertEqual((cards[0]["value"], cards[0]["title"]), ("4°", "parçalı bulutlu"))
        self.assertEqual((cards[2]["meta"], cards[2]["value"]), ("Yarın", "0° / 8°"))
        with patch.object(ar_hud, "_home_city", return_value=""), self.assertRaisesRegex(ValueError, "Hangi şehrin"):
            ar_hud.weather_payload("")

    def test_todo_system_custom(self):
        with patch("plugins.todo_list._items", return_value=["yapılacak: süt al", "yapılacak: fatura"]):
            self.assertEqual([c["title"] for c in ar_hud.todo_payload()["pages"][0]], ["süt al", "fatura"])
        with patch("plugins.todo_list._items", return_value=[]):
            self.assertIn("boş", ar_hud.todo_payload()["pages"][0][0]["title"])
        sys_cards = [c for pg in ar_hud.system_payload()["pages"] for c in pg]
        self.assertEqual([c["meta"] for c in sys_cards[:2]], ["işlemci", "bellek"])
        self.assertEqual(ar_hud.custom_payload("liste", "bir\niki")["pages"][0][1]["title"], "iki")
        with self.assertRaises(ValueError):
            ar_hud.custom_payload("x", [])

    def test_run_returns_at_once_and_shows_in_the_background(self):
        shown, cmds, logs = [], [], []
        player = types.SimpleNamespace(show_ar=shown.append, ar_command=cmds.append, write_log=logs.append)
        with patch.object(ar_hud, "news_payload", side_effect=lambda q: time.sleep(0.05) or {"title": "H", "pages": [[{"title": "x"}]]}):
            t0 = time.monotonic()
            out = ar_hud.run({"topic": "news"}, player=player)
            self.assertLess(time.monotonic() - t0, 0.04)
            self.assertIn("Haberler", out)
            end = time.monotonic() + 2
            while not shown and time.monotonic() < end:
                time.sleep(0.01)
        self.assertEqual(shown[0]["camera"], True)
        with patch.object(ar_hud, "news_payload", side_effect=RuntimeError("Haberlere ulaşılamadı")):
            ar_hud.run({"topic": "news", "camera": False}, player=player)
            end = time.monotonic() + 2
            while len(shown) < 2 and time.monotonic() < end:
                time.sleep(0.01)
        self.assertEqual((shown[1]["pages"][0][0]["title"], shown[1]["camera"]), ("Haberlere ulaşılamadı", False))
        self.assertTrue(logs)
        self.assertEqual(ar_hud.run({"action": "next"}, player=player), "Sonraki sayfa.")
        self.assertEqual(cmds, ["next"])
        self.assertIn("Seçenekler", ar_hud.run({"topic": "uzay"}, player=player))
        self.assertIn("masaüstündeki", ar_hud.run({"topic": "news"}, player=None))


class View(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["friday-tests"])

    def setUp(self):
        from gui.ar_view import ArView
        self.v = ArView()
        self.v.resize(1200, 760)
        self.v.show_payload({"title": "T", "pages": [[{"title": "a"}], [{"title": "b"}], [{"title": "c"}]]})
        self.v.show()
        self.addCleanup(self.v.deleteLater)

    def test_turning_by_hand_keys_and_drag(self):
        from PyQt6.QtCore import Qt, QPoint
        from PyQt6.QtTest import QTest
        v = self.v
        gen = v._gen
        v._on_swipe(gen, 1)
        self.assertEqual(v.page, 1)
        v._on_swipe(gen - 1, 1)                       # a swipe from an old camera session
        self.assertEqual(v.page, 1)
        QTest.keyClick(v, Qt.Key.Key_Right)
        self.assertEqual(v.page, 2)
        self.assertFalse(v.turn(1))                   # end of the deck: stays, shakes
        self.assertEqual(v.page, 2)
        QTest.mousePress(v, Qt.MouseButton.LeftButton, pos=QPoint(400, 400))
        QTest.mouseRelease(v, Qt.MouseButton.LeftButton, pos=QPoint(600, 400))
        self.assertEqual(v.page, 1)                   # dragged right: back
        self.assertFalse(v.grab().isNull())

    def test_close_and_camera_messages(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        closed = []
        self.v.closed.connect(lambda: closed.append(1))
        self.v._on_camera_state(self.v._gen, "Kamera açılamadı — ← → ya da sürükleyerek gez.")
        self.assertIsNone(self.v.frame)
        self.assertIn("açılamadı", self.v.camera_note)
        self.v._on_camera_state(self.v._gen, "")
        self.assertIn("sağa savur", self.v.camera_note)
        QTest.keyClick(self.v, Qt.Key.Key_Escape)
        self.assertEqual(closed, [1])
        self.v.show_payload({"title": "boş", "pages": []})
        self.assertEqual(len(self.v.payload["pages"]), 1)
        self.assertFalse(self.v.grab().isNull())

    def test_window_shows_it_over_everything_and_obeys_commands(self):
        import tempfile
        from pathlib import Path
        from memory import config_manager
        with tempfile.TemporaryDirectory() as home, \
             patch.object(config_manager, "CONFIG_DIR", Path(home) / "config"), \
             patch.object(config_manager, "CONFIG_FILE", Path(home) / "config" / "api_keys.json"):
            from gui.window import MainWindow
            w = MainWindow("")
            self.addCleanup(w.deleteLater)
            w._close_setup()
            w.resize(1300, 820)
            w.show()
            self.app.processEvents()
            w._show_ar({"title": "HABERLER", "pages": [[{"title": "a"}], [{"title": "b"}]], "camera": False})
            self.app.processEvents()
            ar = w._ar
            self.assertTrue(ar.isVisible())
            self.assertEqual(ar.geometry(), w.centralWidget().rect())
            w._ar_command("next")
            self.assertEqual(ar.page, 1)
            w._ar_command("close")
            self.assertFalse(ar.isVisible())
            w.close()


if __name__ == "__main__":
    unittest.main()
