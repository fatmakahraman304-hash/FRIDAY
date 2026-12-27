"""Hourly weather and outdoor work, gold and how a rate moved, timers that pause, monthly costs, the line's speed."""
from datetime import date, datetime, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from core import expenses, hours, money, open_data, timers
from plugins import currency, network_check
from plugins import expenses as ledger
from plugins import timers as clock

FRI = date(2026, 12, 25)


def sky(days=7, first=FRI, **over):
    """Dry, mild, calm hours; over: field=function(day number, hour)."""
    base = {"temperature_2m": 15, "precipitation_probability": 5, "precipitation": 0, "weather_code": 1, "wind_speed_10m": 12, "wind_gusts_10m": 20, "relative_humidity_2m": 60}
    out = {"time": [(datetime.combine(first, datetime.min.time()) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(24 * days)]}
    for key, value in base.items():
        out[key] = [over[key](h // 24, h % 24) if key in over else value for h in range(24 * days)]
    return {"hourly": out}


class Weather(unittest.TestCase):
    def test_when(self):
        for said, want in {"yarın öğlen": (1, (11, 14)), "cumartesi saat 15:00": (1, (15, 16)), "bu akşam": (0, (18, 22)), "yarın saat 3'te": (1, (15, 16)), "pazar sabahı": (2, (7, 11)),
                           "tomorrow": (1, None), "today": (0, None), "saat 9:30": (0, (9, 10))}.items():
            self.assertEqual(hours.asked(said, FRI), (FRI + timedelta(days=want[0]), want[1]), said)
        for said in ("bu hafta", "week", "", "3 gün"):
            self.assertEqual(hours.asked(said, FRI), (None, None), said)

    def test_part_of_a_day(self):
        js = sky(precipitation_probability=lambda d, h: 80 if d == 1 and h in (12, 13) else 5, precipitation=lambda d, h: 1.5 if d == 1 and h in (12, 13) else 0,
                 weather_code=lambda d, h: 61 if d == 1 and h in (12, 13) else 1, wind_gusts_10m=lambda d, h: 55)
        text = hours.told(js, "Mağusa", FRI + timedelta(days=1), (11, 14), FRI)
        for part in ("Yarın 11:00–14:00", "15°C", "hafif yağmurlu", "%80 (12:00–14:00, toplam 3,0 mm)", "hamlesi 55"):
            self.assertIn(part, text)

    def test_concrete(self):
        js = sky(precipitation_probability=lambda d, h: 90 if d == 1 or (d == 2 and h == 15) else 5, temperature_2m=lambda d, h: -2 if d == 4 and h < 6 else 2 if d == 5 else 15)
        text = hours.work(js, "Lefkoşa", "beton", (FRI.isoformat(), 6), FRI)
        self.assertIn("Bugün 07:00–18:00", text)
        self.assertIn("Pazar 07:00–11:00;", text)                          # four dry hours have to follow
        self.assertIn("Pazartesi 07:00–18:00 (gece -2°C: don", text)
        self.assertIn("Uygun değil: Yarın (yağış), Çarşamba (soğuk)", text)
        self.assertNotIn("Bugün", hours.work(js, "L", "beton", (FRI.isoformat(), 16), FRI).split("Uygun değil")[0])

    def test_wind_stops_a_crane_not_the_paint_words(self):
        js = sky(wind_gusts_10m=lambda d, h: 60)
        self.assertIn("aralık görünmüyor", hours.work(js, "L", "vinc", (FRI.isoformat(), 6), FRI))
        self.assertEqual([hours.job_of(x) for x in ("beton dökümü", "dış cephe boyası", "vinç", "çatı membranı", "rölöve", "piknik")], ["beton", "boya", "vinc", "cati", "olcu", ""])

    def test_the_tool_asks_for_the_hours_only_then(self):
        from actions.weather_report import weather_action
        with mock.patch.object(open_data, "geocode", lambda c: {"lat": 1, "lon": 2, "name": c}), mock.patch.object(hours, "fetch", lambda *_a: sky(first=date.today())), \
                mock.patch.object(open_data, "weather", lambda **k: "günlük"):
            self.assertIn("beton dökümü", weather_action({"city": "Girne", "work": "beton"}))
            self.assertIn("Yarın 11:00–14:00", weather_action({"city": "Girne", "time": "yarın öğlen"}))
            for plain in ("today", "tomorrow", "yarın", "week", None):
                self.assertEqual(weather_action({"city": "Girne", "time": plain}), "günlük")


class Rates(unittest.TestCase):
    def answers(self, url, timeout=12):
        if "gold-api" in url:
            return {"price": 3110.34768 if "XAU" in url else 31.1034768}
        if ".." in url:
            return {"rates": {"2026-11-25": {"TRY": 40.0}, "2026-12-10": {"TRY": 44.0}, "2026-12-24": {"TRY": 42.0}}}
        return {"rates": {"TRY": 42.0}, "amount": 1, "date": "2026-12-24"}

    def test_gold(self):
        with mock.patch.object(open_data, "_get", self.answers):
            self.assertIn("gram altın ≈ 4.200 TRY", currency.run({"base": "altın"}))
            self.assertIn("2 çeyrek altın ≈ 13.505,80 TRY", currency.run({"base": "çeyrek", "amount": 2}))
            self.assertIn("gram gümüş ≈ 42 TRY", currency.run({"base": "gümüş"}))
            self.assertIn("gram altın ≈ 100 USD", currency.run({"base": "gram altın", "targets": "dolar"}))

    def test_how_it_moved(self):
        with mock.patch.object(open_data, "_get", self.answers):
            text = currency.run({"base": "dolar", "since": "ay"})
            for part in ("25.11.2026 40 TRY", "24.12.2026 42 TRY", "%5,0 arttı", "En yüksek 44 (10.12.2026)"):
                self.assertIn(part, text)
            self.assertIn("Hangi süre", currency.run({"base": "dolar", "since": "zıpzıp"}))


class Box(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.box = Path(self.tmp.name)


class Timers(Box):
    def test_pause_go_on_and_more_time(self):
        with mock.patch.object(timers, "_path", lambda: self.box / "t.json"):
            timers.start(600, "çay", now=1000)
            timers.start(60, "yumurta", now=1000)
            self.assertIsNone(timers.change("", "pause", now=1010))                       # two are running
            self.assertAlmostEqual(timers.change("çayı", "pause", now=1100)["left"], 500)
            self.assertEqual([t["name"] for t in timers.take_due(5000)], ["yumurta"])     # a paused one does not run out
            timers.change("çay", "extend", 60, now=5000)
            self.assertAlmostEqual(timers.change("", "resume", now=6000)["end"], 6560)
            self.assertAlmostEqual(timers.change("çay", "extend", -500, now=6000)["end"], 6060)
            self.assertEqual([t["name"] for t in timers.take_due(6061)], ["çay"])
            self.assertIn("Çalışan sayaç yok", clock.run({"action": "pause"}))

    def test_the_stopwatch_outlives_a_restart_and_counts_laps(self):
        with mock.patch.object(timers, "_path", lambda: self.box / "t.json"), mock.patch.object(clock.time, "time") as now:
            now.return_value = 1000.0
            clock.run({"action": "watch_start"})
            now.return_value = 1060.0
            self.assertEqual(clock.run({"action": "watch_lap"}), "1. tur 1 dakika; toplam 1 dakika.")
            now.return_value = 1150.0
            self.assertEqual(clock.run({"action": "watch_stop"}), "2 dakika 30 saniye; kronometre durdu. Turlar: 1 dakika, 1 dakika 30 saniye.")
            self.assertIn("çalışmıyor", clock.run({"action": "watch"}))


class Monthly(Box):
    def test_rent_writes_itself_down(self):
        with mock.patch.object(expenses, "_path", lambda: self.box / "g.json"):
            expenses.set_monthly("kira", 1500000, "Fatura", dom=31, today=date(2026, 9, 10))
            self.assertEqual(expenses.settle(date(2026, 9, 29)), 0)
            self.assertEqual(expenses.settle(date(2026, 12, 5)), 3)
            self.assertEqual([i["day"] for i in expenses.load()["items"]], ["2026-09-30", "2026-10-31", "2026-11-30"])
            self.assertEqual(expenses.settle(date(2026, 12, 6)), 0)                       # not twice
            expenses.set_monthly("Kira", 1600000, "Fatura", dom=31, today=date(2026, 12, 6))
            self.assertEqual((expenses.settle(date(2027, 1, 1)), expenses.load()["items"][-1]["kurus"], len(expenses.load()["monthly"])), (1, 1600000, 1))
            self.assertTrue(expenses.set_monthly("kira", None))
            self.assertEqual(expenses.settle(date(2027, 6, 1)), 0)

    def test_begun_after_its_day_starts_next_month(self):
        with mock.patch.object(expenses, "_path", lambda: self.box / "g.json"):
            expenses.set_monthly("net", 50000, dom=1, today=date(2026, 12, 26))
            self.assertEqual((expenses.settle(date(2026, 12, 31)), expenses.settle(date(2027, 1, 1))), (0, 1))

    def test_beside_last_month(self):
        def item(day, kurus):
            return {"day": day, "kurus": kurus, "currency": "TRY"}
        rows = [item("2026-11-05", 10000), item("2026-11-28", 90000), item("2026-12-04", 15000)]
        self.assertEqual(expenses.against_last_month(rows, date(2026, 12, 10)), "Geçen ayın bu gününe göre %50 fazla (100 TL).")
        self.assertEqual(expenses.against_last_month(rows[2:], date(2026, 12, 10)), "")

    def test_said(self):
        with mock.patch.object(expenses, "_path", lambda: self.box / "g.json"):
            self.assertIn("her ayın 5. günü 15.000 TL", ledger.run({"action": "monthly", "what": "kira", "amount": "15.000", "day": 5}))
            self.assertIn("kira: her ayın 5. günü 15.000 TL", ledger.run({"action": "monthly"}))
            self.assertIn("yazılmayacak", ledger.run({"action": "monthly", "what": "kira", "amount": "0"}))


class Line(unittest.TestCase):
    def test_words(self):
        self.assertEqual(network_check.speed_line(80, 9.5), " İndirme 80 Mbit/sn, yükleme 9,5 Mbit/sn: 4K video ve büyük render dosyaları için yeterli. 1 GB dosya yaklaşık 2 dakikada iner.")
        self.assertIn("ölçülemedi", network_check.speed_line(None, None))

    def test_measured_only_when_asked_and_when_there_is_a_line(self):
        with mock.patch.object(network_check, "tcp_ms", lambda *_a: 20), mock.patch.object(network_check, "dns_ms", lambda: 10), mock.patch.object(network_check, "local_ip", lambda: "10.0.0.2"), \
                mock.patch.object(network_check, "_rate", side_effect=[40.0, 8.0]) as rate:
            network_check.run({})
            rate.assert_not_called()
            self.assertIn("İndirme 40", network_check.run({"speed": True}))


if __name__ == "__main__":
    unittest.main()
