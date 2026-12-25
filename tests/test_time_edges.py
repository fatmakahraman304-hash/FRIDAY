"""Midnight, the end of a month, 29 February and the quiet hours: nothing is lost there."""
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core import project_memory
from core.routines import engine as eng
from core.routines import rules

TZ = timezone(timedelta(hours=3))


def at(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


class Repeats(unittest.TestCase):
    def test_a_repeat_that_goes_past_midnight(self):
        rule = rules.rule_from_args({"every_minutes": 30, "between": "22:00-01:00"}, TZ)
        now, got = at("2026-12-31 21:10"), []
        for _ in range(8):
            now = rules.next_fire(rule, now)
            got.append(now.strftime("%d %H:%M"))
        self.assertEqual(got, ["31 22:00", "31 22:30", "31 23:00", "31 23:30", "01 00:00", "01 00:30", "01 01:00", "01 22:00"])

    def test_the_night_belongs_to_the_day_it_began(self):
        friday = {"type": "interval", "minutes": 60, "start": "23:00", "end": "02:00", "days": [5]}
        self.assertEqual(rules.next_fire(friday, at("2026-12-26 00:30")), at("2026-12-26 01:00"))      # Saturday, still Friday's night
        self.assertEqual(rules.next_fire(friday, at("2026-12-26 02:00")), at("2027-01-01 23:00"))

    def test_the_31st_in_a_short_month(self):
        rule = {"type": "monthly", "day": 31, "time": "09:00"}
        self.assertEqual(rules.next_fire(rule, at("2028-01-31 09:00")), at("2028-02-29 09:00"))
        self.assertEqual(rules.next_fire(rule, at("2026-12-31 09:00")), at("2027-01-31 09:00"))


class OtherRhythms(unittest.TestCase):
    def times(self, repeat, now, n=4, **more):
        with mock.patch.object(rules, "datetime", wraps=datetime) as clock:
            clock.now.return_value = at(now)
            rule, got, t = rules.rule_from_args({"repeat": repeat, "time": "09:00", **more}, TZ), [], at(now)
        for _ in range(n):
            t = rules.next_fire(rule, t)
            got.append(f"{t:%Y-%m-%d}")
        return got

    def test_as_they_are_said(self):
        self.assertEqual(self.times("iki günde bir", "2026-12-30 08:00"), ["2026-12-30", "2027-01-01", "2027-01-03", "2027-01-05"])
        self.assertEqual(self.times("iki haftada bir salı", "2026-12-30 10:00"), ["2027-01-05", "2027-01-19", "2027-02-02", "2027-02-16"])
        self.assertEqual(self.times("her ayın ilk pazartesi", "2027-01-04 10:00"), ["2027-02-01", "2027-03-01", "2027-04-05", "2027-05-03"])
        self.assertEqual(self.times("her ayın son cuması", "2026-12-25 10:00"), ["2027-01-29", "2027-02-26", "2027-03-26", "2027-04-30"])
        self.assertEqual(self.times("her ayın beşinci pazartesi", "2027-01-01 10:00", 2), ["2027-03-29", "2027-05-31"])
        self.assertEqual(self.times("üç ayda bir ayın 5'inde", "2026-12-25 10:00"), ["2027-01-05", "2027-04-05", "2027-07-05", "2027-10-05"])
        self.assertEqual(self.times("altı ayda bir", "2026-12-25 10:00", 2), ["2027-06-25", "2027-12-25"])
        self.assertEqual(self.times("her yıl 4 mayıs", "2026-12-25 10:00", 2), ["2027-05-04", "2028-05-04"])
        self.assertEqual(self.times("her 29 şubat", "2026-12-25 10:00", 2), ["2027-02-28", "2028-02-29"])

    def test_not_understood_or_without_a_time_is_asked(self):
        for repeat, time in (("ara sıra", "09:00"), ("iki günde bir", "")):
            with self.subTest(repeat), self.assertRaises(ValueError):
                rules.rule_from_args({"repeat": repeat, "time": time}, TZ)
        with self.assertRaises(ValueError):
            rules.next_fire({"type": "yearly", "month": 6, "day": 31, "time": "09:00"}, at("2027-01-01 00:00"))


class QuietHours(unittest.TestCase):
    def test_a_single_reminder_waits_for_the_end_of_the_quiet_hours(self):
        said, now = [], [at("2026-12-23 23:00").timestamp()]
        host = mock.Mock(spec=["ready", "idle_seconds", "say"], **{"ready.return_value": True, "idle_seconds.return_value": 999.0})
        host.say.side_effect = lambda *a, **k: said.append(a) or True
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(eng.RoutineEngine, "local_dt", lambda _s, ts: datetime.fromtimestamp(ts, TZ)):
            e = eng.RoutineEngine(Path(folder) / "r.json", host, clock=lambda: now[0], mono=lambda: now[0], log=lambda *_: None, autostart=False)
            e.set_quiet_hours("22:00-08:00")
            e.add("ilaç", "say", "ilacını al", quiet=True, trigger={"type": "time", "rule": {"type": "once", "at_ts": at("2026-12-23 23:30").timestamp()}})
            while now[0] < at("2026-12-24 07:59").timestamp():
                now[0] += 60
                e.tick()
            self.assertEqual((said, len(e.list())), ([], 1))
            for _ in range(5):
                now[0] += 60
                e.tick()
            self.assertEqual((len(said), len(e.list())), (1, 0))
            self.assertIn("ilacını al", str(said[0]))


class Days(unittest.TestCase):
    def test_a_day_that_comes_once_in_four_years(self):
        class Today(date):
            @classmethod
            def today(cls):
                return cls(2026, 12, 23)
        with mock.patch.object(project_memory, "date", Today):
            self.assertEqual(project_memory.parse_day("29.02"), "2028-02-29")
            self.assertEqual(project_memory.parse_day("23.12"), "2026-12-23")
            self.assertEqual(project_memory.parse_day("1/1"), "2027-01-01")
            for bad in ("31.02", "40.01", "x"):
                self.assertRaises(ValueError, project_memory.parse_day, bad)


if __name__ == "__main__":
    unittest.main()
