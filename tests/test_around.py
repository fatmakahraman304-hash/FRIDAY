"""core/around.py, the way with stops, a watched price's past, the bulb's own scenes."""
import time
import unittest
from unittest import mock

from core import around, open_data, page_watch
from plugins import _map_route as mr
from plugins import normal_map, wiz_light


def node(i, lat, lon, **tags):
    return {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": tags}


class Places(unittest.TestCase):
    def test_words(self):
        for said, want in {"eczane": "eczane", "en yakın eczaneye": "eczane", "benzinci": "benzin", "petrol": "benzin", "yapı market": "nalbur", "hırdavatçı": "nalbur", "ATM": "atm", "diş hekimi": "dis", "ozalitçi": "baski",
                           "kahve içecek yer": "kafe", "uzay üssü": ""}.items():
            self.assertEqual(around.kind_of(said), want, said)

    def test_nearest_first_once_each_and_wider_when_empty(self):
        asked = []

        def ask(query):
            asked.append(query)
            return {"elements": [] if len(asked) == 1 else [node(1, 35.13, 33.95, name="Uzak"), node(2, 35.121, 33.941, name="Yakın", opening_hours="08:00-19:00", phone="0392 1"), node(3, 35.121, 33.941, name="Yakın"), {"type": "way", "id": 4}]}
        with mock.patch.object(around, "_ask", ask):
            rows = around.nearby("eczane", 35.12, 33.94)
        self.assertEqual([r["title"] for r in rows], ["Yakın", "Uzak"])
        self.assertIn("around:15000", asked[1])
        self.assertEqual(around.last()[0]["title"], "Yakın")
        said = around.told("eczane", rows, "Mağusa")
        for part in ("saat: 08:00-19:00", "tel: 0392 1", "Nöbetçi", "kuş uçuşu"):
            self.assertIn(part, said)
        self.assertIn("kayıtlı eczane yok", around.told("eczane", [], "Mağusa"))

    def test_the_second_service_when_the_first_is_shut(self):
        import io
        import json
        asked = []

        class Answer(io.BytesIO):
            pass

        def opened(req, **_k):
            asked.append(req.full_url)
            if "overpass" in req.full_url:
                raise OSError("504")
            return Answer(json.dumps([{"osm_type": "node", "osm_id": 7, "lat": "35.121", "lon": "33.941", "name": "Kale Eczanesi", "extratags": {"phone": "0392"}}, {"lat": "x"}]).encode())
        with mock.patch.object(around.urllib.request, "urlopen", opened):
            rows = around.nearby("eczane", 35.12, 33.94)
        self.assertEqual([(r["title"], r["lines"][1]) for r in rows], [("Kale Eczanesi", "tel: 0392")])
        self.assertIn("%5Bamenity%3Dpharmacy%5D", asked[-1])

    def test_through_the_tool(self):
        shown = []
        player = mock.Mock(show_world_layer=lambda n, s: shown.append((n, round(s["lat"], 3))))
        with mock.patch.object(normal_map, "find", lambda p: [{"name": "Gazimağusa, Kıbrıs", "lat": 35.12, "lon": 33.94, "zoom": 12}]), mock.patch.object(around, "_ask", lambda _q: {"elements": [node(2, 35.121, 33.941, name="Yakın")]}):
            said = normal_map.run({"action": "near", "what": "benzinci", "place": "Mağusa"}, player)
        self.assertIn("en yakın benzin istasyonu", said)
        self.assertEqual(shown, [("found", 35.121)])
        self.assertIn("Neyi arayayım", normal_map.run({"action": "near", "what": "uzay üssü", "place": "Mağusa"}))
        self.assertIn("status=ask", normal_map.run({"action": "ground"}))

    def test_ground_falls_the_right_way(self):
        def heights(url, timeout=12):
            # nine points, south to north then west to east: rises 10 m per 100 m to the north
            return {"elevation": [90, 90, 90, 100, 100, 100, 110, 110, 110]}
        with mock.patch.object(open_data, "_get", heights):
            g = around.ground(35, 33)
        self.assertAlmostEqual(g["slope"], 10)
        self.assertAlmostEqual(g["falls"], 180)
        said = around.ground_told(g, "Arsa")
        self.assertIn("güneye doğru alçalıyor, ortalama %10", said)
        self.assertIn("Güneşe bakan", said)
        with mock.patch.object(open_data, "_get", lambda *_a, **_k: {"elevation": [5] * 9}):
            self.assertIn("neredeyse düz", around.ground_told(around.ground(35, 33), "Arsa"))


class Trip(unittest.TestCase):
    def test_stops_hour_and_petrol(self):
        at = {"Mağusa": (35.12, 33.94), "Lefkoşa": (35.18, 33.36), "Girne": (35.34, 33.32)}
        seen = []

        def route(a, b, way="car", stops=None):
            seen.append([s["name"] for s in stops or []])
            return {"start": a["name"], "end": b["name"], "words": "85 km, arabayla 1 saat 20 dakika", "distance": 85000.0, "duration": 4800.0, "legs": [(60000.0, 3300.0), (25000.0, 1500.0)], "points": []}
        with mock.patch.object(normal_map, "find", lambda p: [{"name": p, "lat": at[p][0], "lon": at[p][1]}]), mock.patch.object(mr, "route", route):
            said = mr.start({"origin": "Mağusa", "destination": "Girne", "stops": "Lefkoşa", "arrive": "10:00", "fuel_price": 40})
            self.assertEqual(seen, [["Lefkoşa"]])
            for part in ("Mağusa → Lefkoşa → Girne", "Mağusa – Lefkoşa 60 km, 55 dakika", "08:30 gibi çık (10 dakika pay", "6,0 litre yakar", "yaklaşık 238 tutar"):
                self.assertIn(part, said)
            plain = mr.start({"origin": "Mağusa", "destination": "Girne"})
            self.assertNotIn("litre", plain)
            self.assertNotIn("çık", plain.split("Yol")[0])


class Price(unittest.TestCase):
    def test_past(self):
        w = {"about": "Saat", "last": [], "seen": []}
        for v in (2400, 2400, 1999.9, 2100):
            page_watch._note_price(w, v)
        self.assertEqual([r[1] for r in w["prices"]], [2400, 1999.9, 2100])
        said = page_watch.history(w)
        today = time.strftime("%d.%m")
        self.assertEqual(said, f"{today} 2.400 → şimdi 2.100; en düşük 1.999,90 ({today}), 2 kez değişti")
        self.assertEqual(page_watch.history({}), "")

    def test_the_first_look_notes_the_price_too(self):
        w = {"url": "u", "about": "saat", "below": 2000}
        page_watch.compare(w, "Güzel saat 2.500 TL")
        page_watch.compare(w, "Güzel saat 1.900 TL")
        self.assertEqual([r[1] for r in w["prices"]], [2500.0, 1900.0])


class Light(unittest.TestCase):
    def test_scene(self):
        self.assertEqual(wiz_light._values("scene", {"scene": "şömine gibi"}, {}), {"state": True, "sceneId": 5, "speed": 100})
        self.assertTrue(wiz_light._same({"state": True, "sceneId": 5}, {"state": True, "sceneId": 5, "speed": 100}))
        with self.assertRaises(ValueError):
            wiz_light._values("scene", {"scene": "kara delik"}, {})


if __name__ == "__main__":
    unittest.main()
