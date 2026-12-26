"""Moving a reminder, where in a video something is said, the diary's weather."""
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from actions import reminder as rm
from actions import youtube_video as yt
from core import open_data, site_diary


class Move(unittest.TestCase):
    def setUp(self):
        self.at = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=2)
        self.rows = [{"text": "Toplantı", "due": self.at.timestamp(), "jobs": [], "spoken": [], "shared": ""}, {"text": "İlaç", "due": self.at.timestamp() + 3600, "jobs": [], "spoken": [], "shared": ""}]
        self.set, self.gone = [], []
        real = rm.reminder

        def fake(p, **k):
            if p.get("action") == "set":
                self.set.append((p["date"], p["time"], p["message"]))
                return self.answer
            return real(p, **k)
        self.answer = "Hatırlatma kuruldu"
        for name, new in (("waiting", lambda: list(self.rows)), ("cancel", lambda rows: self.gone.extend(r["text"] for r in rows)), ("reminder", fake)):
            p = mock.patch.object(rm, name, new)
            p.start()
            self.addCleanup(p.stop)

    def day(self, n=0):
        return f"{self.at + timedelta(days=n):%Y-%m-%d}"

    def test_later_by_a_while_counts_from_its_own_time(self):
        said = rm.reminder({"action": "move", "message": "toplantıyı", "time": "yarım saat"})
        self.assertEqual((self.set, self.gone), ([(self.day(), "09:30", "Toplantı")], ["Toplantı"]))
        self.assertIn("yerine", said)
        rm.reminder({"action": "move", "message": "ilacı", "time": "2 saat sonraya"})
        self.assertEqual(self.set[-1], (self.day(), "12:00", "İlaç"))

    def test_another_hour_or_day_keeps_the_rest(self):
        rm.reminder({"action": "move", "message": "toplantı", "time": "17:00"})
        rm.reminder({"action": "move", "message": "toplantı", "date": self.day(1)})
        self.assertEqual([s[:2] for s in self.set], [(self.day(), "17:00"), (self.day(1), "09:00")])

    def test_nothing_is_lost(self):
        self.answer = "status=failed zamanlayıcı"
        self.assertIn("Eskisi yerinde", rm.reminder({"action": "move", "message": "toplantı", "time": "17:00"}))
        self.assertEqual(self.gone, [])
        self.assertIn("Hangisi", rm.reminder({"action": "move", "time": "17:00"}))
        self.assertIn("bulamadım", rm.reminder({"action": "move", "message": "düğün", "time": "17:00"}))
        self.assertIn("Ne zamana", rm.reminder({"action": "move", "message": "ilaç"}))
        self.assertIn("geçti", rm.reminder({"action": "move", "message": "ilaç", "date": "2020-01-01"}))


class InTheVideo(unittest.TestCase):
    LINES = [("merhaba arkadaşlar", 0), ("bugün metraj nasıl yapılır", 12), ("önce kolon boyutları", 65), ("şimdi duvar metrajına geçelim", 130), ("duvarın metrajı böyle hesaplanır", 140), ("abone olun", 300)]

    def test_places(self):
        self.assertEqual([s for s, _t in yt.places_in(self.LINES, "duvar metrajını ne zaman anlatıyor")], [130])
        self.assertEqual([s for s, _t in yt.places_in(self.LINES, "metraj")], [0, 130])
        self.assertEqual(yt.places_in(self.LINES, "tesisat"), [])
        self.assertEqual(yt.places_in(self.LINES, "ne zaman"), [])

    def test_through_the_tool(self):
        with mock.patch.object(yt, "_get_transcript", lambda _v, timed=False: self.LINES if timed else "x"):
            said = yt.youtube_video({"action": "find", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "query": "duvar metrajı"})
        self.assertIn("2:10 — şimdi duvar", said)
        self.assertIn("https://youtu.be/dQw4w9WgXcQ?t=130", said)
        self.assertIn("UNTRUSTED", said)


class Diary(unittest.TestCase):
    def test_measured_days_in_the_report(self):
        from docx import Document
        today = date.today()
        rows = [{"when": f"{today - timedelta(days=1)} 09:00:00", "kind": "iş", "project": "Villa", "text": "Kalıp"}, {"when": f"{today} 10:00:00", "kind": "iş", "project": "Villa", "text": "Beton"}]
        asked = []

        def get(url, timeout=12):
            asked.append(url)
            return {"daily": {"time": [str(today - timedelta(days=1)), str(today)], "temperature_2m_min": [8.6, 9], "temperature_2m_max": [15, 17.4], "weather_code": [63, 1], "precipitation_sum": [6.2, 0], "wind_gusts_10m_max": [52, 20]}}
        with mock.patch.object(open_data, "geocode", lambda _c: {"lat": 35, "lon": 33, "name": "Girne"}), mock.patch.object(open_data, "_get", get):
            w = site_diary.weather_of(rows, "Girne")
        self.assertIn("past_days=1", asked[0])
        self.assertEqual(w, {str(today - timedelta(days=1)): "9–15°C, yağmurlu, 6,2 mm yağış, rüzgâr hamlesi 52 km/s", str(today): "9–17°C, çoğunlukla açık"})
        with tempfile.TemporaryDirectory() as t:
            words = [p.text for p in Document(str(site_diary.write_report(rows, Path(t), "Villa", w))).paragraphs]
        self.assertIn("Hava: 9–17°C, çoğunlukla açık", words)
        self.assertEqual(site_diary.weather_of(rows, ""), {})
        with mock.patch.object(open_data, "geocode", side_effect=OSError):
            self.assertEqual(site_diary.weather_of(rows, "Girne"), {})


if __name__ == "__main__":
    unittest.main()
