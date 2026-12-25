"""Countdowns, the days of every year, and the ledger."""
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core import expenses as ex, timers, yearly
from core.trials import _kit


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        for p in (patch.object(timers, "_path", lambda: self.tmp / "t.json"), patch.object(ex, "_path", lambda: self.tmp / "g.json"), patch.object(timers, "ring", lambda: None)):
            p.start()
            self.addCleanup(p.stop)


class Timers(Base):
    def test_the_thread_tells_in_time_and_in_order(self):
        told = []
        with patch.object(timers, "_say", None), patch.object(timers, "_running", False):
            timers.bind(lambda text, name: told.append((name, time.time())))
            t0 = time.time()
            timers.start(1.4, "ikinci")
            timers.start(1, "birinci")                             # shorter than the one it is already waiting for
            end = time.monotonic() + 6
            while len(told) < 2 and time.monotonic() < end:
                time.sleep(.02)
            self.assertEqual([n for n, _t in told], ["birinci", "ikinci"])
            self.assertLess(told[0][1] - t0, 1.6)

    def test_names_limits_and_spans(self):
        self.assertEqual([timers.start(60, "çay")["name"], timers.start(60, "Çay")["name"], timers.start(90)["name"]], ["çay", "Çay 2", "1 dakika 30 saniye sayacı"])
        for bad in (0, -5, 25 * 3600):
            with self.assertRaises(ValueError):
                timers.start(bad)
        self.assertEqual([timers.span(s) for s in (59.6, 3600, 3661, 0)], ["1 dakika", "1 saat", "1 saat 1 dakika", "0 saniye"])
        self.assertEqual(sorted(timers.cancel("sayacı")), ["1 dakika 30 saniye sayacı"])
        self.assertEqual((timers.cancel("çay"), timers.cancel(), timers.load()), (["çay"], ["Çay 2"], []))

    def test_in_the_kitchen_it_is_still_said_and_the_phone_rings(self):
        from tests._main_import import load_main
        main = load_main()
        for away in (True, False):
            me = SimpleNamespace(ui=Mock(), session=object(), _loop=object(), _say_queue=[], _outbox=[], _user_away=lambda a=away: a)
            with patch("core.away.push_to_phones") as push:
                main.FridayLive._timer_done(me, "[TIMER_DONE] x", "çay")
                time.sleep(.1)
            self.assertEqual((len(me._say_queue), push.called), (1, away))
        me = SimpleNamespace(ui=Mock(), session=None, _loop=None, _say_queue=[], _outbox=[], _user_away=lambda: False)
        main.FridayLive._timer_done(me, "[TIMER_DONE] x", "çay")
        self.assertEqual(me._outbox, ["[TIMER_DONE] x"])


class Junk(Base):
    def test_what_is_not_a_number_or_a_file_gets_a_plain_answer(self):
        self.assertIn("Başladı", _kit.use("timers", {"action": "start", "minutes": "on"}))                     # "on dakika"
        timers.cancel("")
        for minutes in ("çok", "nan", "inf", "1e999", {"a": 1}, -3):
            said = _kit.use("timers", {"action": "start", "minutes": minutes})
            self.assertNotIn("error:", said, minutes)
        self.assertEqual(timers.load(), [])
        broken = self.tmp / "b.docx"
        broken.write_bytes(b"PK\x03\x04")
        self.assertIn("bozuk ya da yarım", _kit.use("doc_compare", {"action": "compare", "old": str(broken), "new": str(self._txt())}))
        for tool, key in (("ifc_model", "file"), ("doc_compare", "old")):
            self.assertNotIn("error:", _kit.use(tool, {"action": "report" if key == "file" else "compare", key: "x" * 5000, "new": "y"}))

    def _txt(self):
        p = self.tmp / "a.txt"
        p.write_text("Bir cümle.", encoding="utf-8")
        return p


class Yearly(Base):
    def test_dates_as_they_are_said(self):
        for text, want in (("03-14", (None, 3, 14)), ("1960-03-14", (1960, 3, 14)), ("14.03", (None, 3, 14)), ("14.3.1960", (1960, 3, 14)), ("02-29", (None, 2, 29)),
                           ("1961-02-29", None), ("13-40", None), ("yarın", None)):
            self.assertEqual(yearly.parse(text), want, text)

    def test_which_year_it_is(self):
        memory = {"notes": {"önemli gün: nikâh": {"value": "2015-12-30"}, "önemli gün: anne": {"value": "01-02"}, "önemli gün: bozuk": {"value": "?"}, "başka": {"value": "01-02"}}}
        self.assertEqual(yearly.entries(memory, date(2026, 12, 23)), [("nikâh", date(2026, 12, 30), 11), ("anne", date(2027, 1, 2), None)])


class Ledger(Base):
    def test_sums_the_way_they_are_written_here(self):
        for text, want in (("850", 85000), ("1.250,50", 125050), ("1250.5", 125050), ("12.500", 1250000), ("1,250.75", 125075), ("12.500 TL", 1250000), ("₺99,90", 9990), ("0,335", None), ("12,500", None), ("1,250,000", 125000000),
                           ("0", None), ("-5", None), ("", None), ("beş yüz", 50000), ("iki bin beş yüz lira", 250000), ("20 dolar", 2000), ("çok", None), ("1.2.3", None), ("99999999999", None)):
            self.assertEqual(ex.kurus(text), want, text)
        for text, want in (("yüz elli lira elli kuruş", 15050), ("150 lira 50 kuruş", 15050), ("12 lira 5 kuruş", 1205), ("50 kuruş", 50), ("150 lira 500 kuruş", None), ("binbeşyüz", 150000), ("5bin TL'ye", 500000), ("5 bin TL'ye", 500000),
                           ("850 Türk Lirası", 85000), ("850 lirayı", 85000), ("850,-", 85000), ("yaklaşık 500 lira", 50000), ("500 lira civarında", 50000), ("yarım milyon", 50000000), ("500-600", None), ("500 ile 600 arası", None), ("100 küsur", None)):
            self.assertEqual(ex.kurus(text), want, text)
        for text, want in (("15 euroya", "EUR"), ("20 doları", "USD"), ("850 TL'ye", "TRY"), ("£10", "GBP"), ("850", "")):
            self.assertEqual(ex.coin_of(text), want, text)
        self.assertEqual([ex.tl(n) for n in (85000, 125050, 5)], ["850 TL", "1.250,50 TL", "0,05 TL"])

    def test_kurus_never_drift(self):
        for _ in range(300):
            ex.add(10, "x")
        self.assertEqual(ex.totals(ex.load()["items"]), {"TRY": 3000})

    def test_what_is_not_clear_is_asked(self):
        for what in ("çay", "çay bardağı"):
            _kit.use("expenses", {"action": "add", "amount": "10", "what": what})
        self.assertIn("Hangisi", _kit.use("expenses", {"action": "remove", "what": "çay"}))
        self.assertIn("daha gelmedi", _kit.use("expenses", {"action": "add", "amount": "10", "what": "x", "date": "2999-01-01"}))
        self.assertIn("defter tutmuyorum", _kit.use("expenses", {"action": "add", "amount": "10", "what": "x", "currency": "XYZ"}))
        self.assertEqual(len(ex.load()["items"]), 2)

    def test_the_limit_warns_before_and_after(self):
        ex.set_limit(100000)
        for amount, want in ((70000, []), (15000, ["Aylık sınırına 150 TL kaldı"]), (20000, ["Aylık sınırı 50 TL aşıldı"])):
            i = ex.add(amount, "x", "Market")
            self.assertEqual(ex.over(ex.load(), i["day"][:7], "Market"), want)


if __name__ == "__main__":
    unittest.main()
