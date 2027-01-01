"""Days, clocks, amounts and names as they are said (core/turkish.py), and the same reading on the phone (web/turkish.js)."""
import json
import shutil
import subprocess
import unittest
from datetime import datetime
from pathlib import Path

from core import turkish as t
from core.action_loader import coerce_parameters

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
NOW = datetime(2026, 12, 24, 10, 0)                       # a Thursday
DAYS = {"bundan iki gün sonra": "2026-12-26", "bugünden itibaren üç gün sonra": "2026-12-27", "bundan sonra": None, "bugünden itibaren": None, "yarın": "2026-12-25", "dün": "2026-12-23", "bu akşam": "2026-12-24", "bu": None, "haftaya cuma": "2027-01-01", "cuma": "2026-12-25", "perşembe": "2026-12-31", "bu perşembe": "2026-12-24",
        "geçen cuma": "2026-12-18", "15 Ocak": "2027-01-15", "15 Ocak cuma": "2027-01-15", "15 Ocak pazartesi": None, "29 Şubat": "2028-02-29", "ayın 15'i": "2027-01-15",
        "gelecek ayın 5'i": "2027-01-05", "ay sonu": "2026-12-31", "iki hafta sonra": "2027-01-07", "31 Ocak'a kadar": "2027-01-31", "2027-02-30": None, "15.01.2027": "2027-01-15",
        "hafta sonu": None, "bir ay sonra": "2027-01-24", "cumartesi günü": "2026-12-26", "deneme": None,
        "yarından sonra": "2026-12-26", "iki haftaya": "2027-01-07", "üç güne": "2026-12-27", "iki hafta sonra salı": "2027-01-05", "seneye bugün": "2027-12-24", "ilk pazartesi": "2026-12-28",
        "ocağın 15'i": "2027-01-15", "martın biri": "2027-03-01", "martın birinde": "2027-03-01", "mart 1": "2027-03-01", "mart ayının 5'i": "2027-03-05", "şubatın dördünde": "2027-02-04", "mayısın on dokuzunda": "2027-05-19",
        "yirmi üç nisan": "2027-04-23", "on beş mart": "2027-03-15", "15 ocağa kadar": "2027-01-15", "31 aralığa": "2026-12-31", "ayın 30'unda": "2026-12-30", "ayın beşinde": "2027-01-05", "önümüzdeki ayın 10'unda": "2027-01-10",
        "ay sonunda": "2026-12-31", "yıl sonu": "2026-12-31", "yılbaşında": "2027-01-01", "martın sonunda": "2027-03-31", "şubat sonu": "2027-02-28", "ocağın ilk pazartesisi": "2027-01-04", "ocak ayının son cuması": "2027-01-29",
        "ayın ilk pazartesisi": "2027-01-04", "gelecek ayın üçüncü salısı": "2027-01-19", "kurban bayramında": "2027-05-16", "ramazan bayramı": "2027-03-09", "şeker bayramı": "2027-03-09", "kurban bayramından sonra": "2027-05-20",
        "bayramdan sonra": "2027-03-12", "bayramın ikinci günü": "2027-03-10", "kurban arifesinde": "2027-05-15", "cumhuriyet bayramı": "2027-10-29", "bayramdan önce": None, "paskalya bayramı": None, "şubatın beşinci pazartesisi": None,
        "bugünkü": "2026-12-24", "yarınki": "2026-12-25", "dünkü": "2026-12-23", "yarına kadar": "2026-12-25", "salı günkü": "2026-12-29", "cumaki": "2026-12-25", "pazartesinin": "2026-12-28", "öbür güne": "2026-12-26",
        "yirmi yedisi": "2026-12-27", "otuzunda": "2026-12-30", "yirmi ikisinde": "2027-01-22", "24'ü": "2026-12-24", "15'inde": "2027-01-15", "yirmi yedisi pazar": "2026-12-27", "yirmi yedisi salı": None, "24'ü perşembe": "2026-12-24",
        "bugün perşembe": "2026-12-24", "bugün cuma": None, "bugün yirmi dört aralık": "2026-12-24", "beş mart iki bin yirmi sekiz": "2028-03-05", "on dokuz mayıs bin dokuz yüz on dokuzda": "1919-05-19",
        "2 mart'taki": "2027-03-02", "üç hazirandaki": "2027-06-03", "seneye iki mart": "2027-03-02", "bu yıl on nisan": "2026-04-10", "bu ayın 22'si": "2026-12-22", "ayın 22'si": "2027-01-22", "bu ay yirmi sekizi": "2026-12-28",
        "ayın son günü": "2026-12-31", "ayın ilk günü": "2027-01-01", "gelecek ayın son günü": "2027-01-31", "beşi": None, "15": None, "her ikisi": None, "cumadan sonra": None, "dünden beri": None, "iki bin yirmi sekiz": None,
        "32 ocak": None, "otuz iki mart": None, "gelecek ay": None, "iki": None, "20 iş günü sonra": None, "ocak ortası": None,
        "sevgililer günü": "2027-02-14", "anneler günü": "2027-05-09", "babalar günü": "2027-06-20", "öğretmenler günü": "2027-11-24", "kadınlar günü": "2027-03-08", "şubatın son günü": "2027-02-28", "martın ilk günü": "2027-03-01", "yılın son günü": "2026-12-31"}
PAST = {"cuma": "2026-12-18", "perşembe": "2026-12-24", "bu perşembe": "2026-12-24", "15 Ocak": "2026-01-15", "ayın 15'i": "2026-12-15", "kurban bayramında": "2026-05-27", "martın sonunda": "2026-03-31", "ayın ilk salısı": "2026-12-01", "ekimin son cuması": "2026-10-30"}
CLOCKS = {"9": "09:00", "09.30": "09:30", "sabah 8": "08:00", "akşam yedi buçuk": "19:30", "gece 12": "00:00", "gece 2": "02:00", "öğlen": "12:00", "öğleden sonra 3": "15:00",
          "dokuzu çeyrek geçe": "09:15", "sekize on var": "07:50", "on ikiye çeyrek kala": "11:45", "yirmi ikiye beş var": "21:55", "on dokuz otuz": "19:30", "saat dokuzda": "09:00",
          "akşam 8'de": "20:00", "dörtte": "04:00", "14:30:00": "14:30", "25": None, "9:75": None, "akşam": None, "yarın 14:30": None,
          "sabahın 5'inde": "05:00", "saat 6 buçukta akşam": "18:30", "akşam 8 buçuk gibi": "20:30", "gecenin ikisinde": "02:00", "sabahın altısında": "06:00",
          "sabah altıya": "06:00", "akşam yediye": "19:00", "akşam dörde": "16:00", "dokuzu": "09:00", "saat sekizden": "08:00", "sabah altı buçuğa": "06:30", "öğlen on ikiye": "12:00", "sekiz kırk beşe": "08:45", "ö. s. beş": "17:00", "ö.ö. 9": "09:00",
          "ikiye yirmi kalaya": "01:40", "öğleden sonraki ikide": "14:00", "akşamüzeri altıda": "18:00", "gece yarısına": "00:00", "saat yarım": "12:30", "öğlen yarımda": "12:30", "gece yarımda": "00:30", "yarım": None, "yarım saat": None,
          "onu": None, "ona": None, "birden": None, "saat ona": "10:00", "akşam bire": None, "akşam 12": "00:00", "akşam on iki buçukta": "00:30", "akşam 4": "16:00", "yarına": None, "üç yüze": None, "hepsini": None, "sesi": None, "onbir buçukta": "11:30", "gece yarısı": "00:00",
          "sabahın beşinde": "05:00", "akşamın beşinde": "17:00", "beşte": "05:00", "on dört nokta otuz": "14:30", "dokuz nokta beş": None}
MOMENTS = {"bugün saat 3'te": "2026-12-24 15:00", "bugün 9 buçukta": "2026-12-24 21:30", "bugün 03:00": "2026-12-24 03:00", "bugün sabah 8": "2026-12-24 08:00", "bugün sabahın beşinde": "2026-12-24 05:00",
           "bu gece 12'de": "2026-12-25 00:00", "bu gece ikide": "2026-12-25 02:00", "yarın gece 12": "2026-12-26 00:00", "yarın gece yarısı": "2026-12-26 00:00", "cuma gecesi 1'de": "2026-12-26 01:00", "31 aralık gece 12": "2027-01-01 00:00",
           "bu akşam on ikide": "2026-12-25 00:00", "yarın 00:00": "2026-12-25 00:00", "yarın 3": "2026-12-25 03:00", "yarın gece 11": "2026-12-25 23:00", "yarın üçü beş geçe": "2026-12-25 03:05",
           "yarın sabah altıya": "2026-12-25 06:00", "yirmi yedisinde akşam 8": "2026-12-27 20:00", "ayın otuzunda sabah dokuza": "2026-12-30 09:00", "on biri yirmi geçe": None, "yarın sabah 9": "2026-12-25 09:00", "yarın akşam 8": "2026-12-25 20:00", "bu akşam sekiz buçukta": "2026-12-24 20:30", "15 Ocak 14:30": "2027-01-15 14:30",
           "cuma günü akşam 8": "2026-12-25 20:00", "3 gün sonra öğleden sonra üçte": "2026-12-27 15:00", "yarın": None, "akşam 8": None, "2027-01-15T09:00:00": "2027-01-15 09:00",
           "pazar akşamı 8'de": "2026-12-27 20:00", "cumartesi gecesi 11'de": "2026-12-26 23:00", "pazartesi sabahı saat 8'de": "2026-12-28 08:00", "yarın saat 10 gibi": "2026-12-25 10:00",
           "ayın 30'unda saat 10'da": "2026-12-30 10:00", "yarın akşama doğru 5'te": "2026-12-25 17:00", "yarın saat ondört otuzda": "2026-12-25 14:30", "yılbaşı günü saat 12": "2027-01-01 12:00",
           "yarın sabah erkenden 6'da": "2026-12-25 06:00", "öbür gün 14.30 civarında": "2026-12-26 14:30", "bayramın ikinci günü saat 10'da": "2027-03-10 10:00", "ayın ilk pazartesisi sabah 9": "2027-01-04 09:00", "martın birinde 14:00": "2027-03-01 14:00"}
NUMBERS = {"iki bin beş yüz": 2500, "%30": 30, "yüzde otuz": 30, "1.250,50": 1250.5, "12,500": None, "yarım": 0.5, "bir buçuk milyon": 1500000, "elli bin": 50000, "beş yirmi": None, "3 metre": None,
           "sekizyüzelli": 850, "binbeşyüz": 1500, "onüç": 13, "5bin": 5000, "ikibin beşyüz": 2500, "yarım milyon": 500000, "birbir": None, "onur": None, "binbir gece": None,
           "üç virgül beş": 3.5, "yüz yirmi üç nokta beş": 123.5, "bir nokta sıfır beş": 1.05, "iki virgül yirmi beş": 2.25, "eksi beş": -5, "eksi üç virgül beş": -3.5, "nokta beş": None, "beş nokta": None, "eksi": None}
LEVELS = {"yüzde otuz beşe": (35, True), "%40'a": (40, True), "yirmi": (20, False), "yirmiye": (20, True), "dörde": (4, True), "ona": (10, True), "yüze": (100, True), "yüzde yetmişte": (70, True), "yarıya": (50, True), "sonuna kadar": (100, True),
          "maksimuma": (100, True), "en yükseğe": (100, True), "tam güce": (100, True), "biraz": None, "bir tık": None, "iki kademe": None, "tam ekran": None, "ortalama": None, "yüzde": None, "sesi elli beşe getir": (55, True)}
SECONDS = {"yirmi dakikalığına": 1200, "on beş dakikalık": 900, "bir saatliğine": 3600, "iki günlüğüne": 172800, "günlük": None, "aylık": None, "yarım saat": 1800, "1 saat 20 dakika": 4800, "bir saat yirmi": 4800, "bir buçuk saat": 5400, "çeyrek saat": 900, "5": None}
METRES = {"4,20 m": 4.2, "420 cm": 4.2, "iki metre seksen": 2.8, "4 metre 20 santim": 4.2, "3 metre 5": None, "1,5": None, "üç virgül yirmi metre": 3.2, "iki nokta beş metre": 2.5}
ITEMS = {"süt, ekmek ve yumurta": ["süt", "ekmek", "yumurta"], "kapı ve pencere detayı": ["kapı ve pencere detayı"], "": []}
ALIKE = {("maketi", "maket"): True, ("OFİS", "ofis"): True, ("kitabı", "kitap"): True, ("toplantıyı", "toplantısı"): True, ("suyu", "su"): True, ("süt", "süs"): False, ("masa", "masaj"): False,
         ("kapı", "kapak"): False, ("kesin", "kesit"): False}
NTH = {"ikinci": 2, "ikincisini": 2, "3.": 3, "5'inci": 5, "2 numara": 2, "ikinci kural": 2, "sonuncu": 9, "ilkini": 1, "ikinci kat": None, "bitki": None, "on": None}
FIELDS = {"at": ("STRING", 'saat "HH:MM" ya da "YYYY-MM-DD HH:MM"'), "when": ("STRING", "YYYY-MM-DD HH:MM"), "date": ("STRING", "YYYY-MM-DD"), "spent": ("STRING", "YYYY-MM-DD, boş: bugün"),
          "minutes": ("NUMBER", "kaç dakika"), "width": ("NUMBER", "en, m"), "days": ("INTEGER", "kaç gün"), "clip": ("STRING", "HH:MM:SS"), "name": ("STRING", "ad")}
DECL = {"parameters": {"type": "OBJECT", "properties": {k: {"type": a, "description": b} for k, (a, b) in FIELDS.items()}}}


def iso(d):
    return d.isoformat() if d else None


class Reading(unittest.TestCase):
    def check(self, cases, read):
        for said, want in cases.items():
            with self.subTest(said):
                self.assertEqual(read(said), want)

    def test_days_clocks_moments(self):
        self.check(DAYS, lambda s: iso(t.day(s, NOW.date())))
        self.check(PAST, lambda s: iso(t.day(s, NOW.date(), past=True)))
        self.check(CLOCKS, t.clock)
        self.check(MOMENTS, lambda s: t.moment(s, NOW))

    def test_amounts(self):
        self.check(NUMBERS, t.number)
        self.check(SECONDS, t.duration)
        self.check(METRES, lambda s: None if t.metres(s) is None else round(t.metres(s), 6))

    def test_spans_and_weekdays(self):
        self.check({"09:00-18:00": ("09:00", "18:00"), "sabah 9 ile akşam 6 arası": ("09:00", "18:00"), "dokuzdan altıya kadar": ("09:00", "18:00"), "gece 11'den sabah 7'ye": ("23:00", "07:00"), "22": None}, t.span)
        self.check({"hafta içi": [1, 2, 3, 4, 5], "salı ve perşembe": [2, 4], "pazartesiden cumaya": [1, 2, 3, 4, 5], "pazartesi cuma": [1, 5], "her gün": list(range(1, 8)), "bir ara": None,
                    "pazar hariç her gün": [1, 2, 3, 4, 5, 6], "cuma hariç": [1, 2, 3, 4, 6, 7], "çarşamba hariç hafta içi": [1, 2, 4, 5], "hafta sonu dışında": [1, 2, 3, 4, 5], "her gün pazar hariç": [1, 2, 3, 4, 5, 6], "bir ara hariç": None}, t.weekdays)

    def test_places_in_a_list(self):
        self.check(NTH, lambda s: t.nth(s, 9))

    def test_names(self):
        for (a, b), want in ALIKE.items():
            with self.subTest(a + "/" + b):
                self.assertEqual(t.alike(a, b), want)
        self.assertEqual(t.find("toplantıyı", ["Proje toplantısı", "diş"]), ["Proje toplantısı"])
        self.assertEqual(t.find("olmayan", ["a", "b"]), [])
        self.assertEqual(t.pick("", [{"n": 1}], lambda r: r["n"]), [{"n": 1}])
        self.assertEqual(t.upper("film ızgara"), "FİLM IZGARA")

    def test_the_fields_of_every_tool(self):
        """The words become the form a field asks for; a day never disappears, a film's position is no time of day."""
        now = datetime.now()
        got = coerce_parameters({"date": "2027-01-15", "minutes": "yarım saat", "width": "420 cm", "days": "üç", "clip": "9", "name": "yarın"}, DECL["parameters"])
        self.assertEqual(got, {"date": "2027-01-15", "minutes": 30, "width": 4.2, "days": 3, "clip": "9", "name": "yarın"})
        self.assertEqual(t.text_field("time", "yarın 14:30", "HH:MM", NOW), "yarın 14:30")
        self.assertEqual(t.text_field("time", "bu akşam 8", "HH:MM", NOW), "20:00")
        self.assertEqual(t.text_field("spent", "cuma", FIELDS["spent"][1], NOW), "2026-12-18")
        self.assertEqual(coerce_parameters({"date": "yarın"}, DECL["parameters"])["date"], iso(t.day("yarın", now.date())))


REPEATS = {"iki günde bir": {"every_days": 2}, "gün aşırı": {"every_days": 2}, "her iki haftada bir": {"every_days": 14}, "iki haftada bir salı": {"every_days": 14, "weekday": 2}, "haftada bir cuma": {"days": [5]},
           "her ayın ilk pazartesi": {"nth": (1, 1)}, "ayın son cuması": {"nth": (-1, 5)}, "her ayın ikinci cumasında": {"nth": (2, 5)}, "her ayın 15'inde": {"monthly_day": 15}, "her ayın beşi": {"monthly_day": 5}, "her ayın son günü": {"monthly_day": 31},
           "üç ayda bir ayın 5'inde": {"monthly_day": 5, "months": 3}, "her yıl 4 mayıs": {"yearly": (5, 4)}, "her yılın 10 kasımında": {"yearly": (11, 10)}, "her 29 şubat": {"yearly": (2, 29)}, "iki saatte bir": {"minutes": 120},
           "her üç saatte": {"minutes": 180}, "yarım saatte bir": {"minutes": 30}, "her salı ve perşembe": {"days": [2, 4]}, "salı günleri ve cuma günleri": {"days": [2, 5]}, "pazartesiler": {"days": [1]}, "her akşam": {"days": [1, 2, 3, 4, 5, 6, 7]},
           "hafta içi her gün": {"days": [1, 2, 3, 4, 5]}, "bir daha": None, "her şey": None, "beşte bir": None, "her ayın kırkı": None, "her 1 ocak 2027": None, "iki buçuk günde bir": None, "ara sıra": None,
           "pazar hariç her gün": {"days": [1, 2, 3, 4, 5, 6]}}


class HowOften(unittest.TestCase):
    def test_read(self):
        for said, want in REPEATS.items():
            with self.subTest(said):
                self.assertEqual(t.repeat(said), want)


class Levels(unittest.TestCase):
    def test_how_far_it_is_turned(self):
        for said, want in LEVELS.items():
            with self.subTest(said):
                self.assertEqual(t.level(said), want)

    def test_in_a_tool(self):
        """"Yüzde otuz beşe" was refused as no number, and the volume went to 30."""
        from plugins import wiz_light
        read = lambda **p: coerce_parameters(p, wiz_light.PLUGIN["parameters"])                          # noqa: E731
        self.assertEqual(read(action="brightness", brightness="yüzde otuz beşe"), {"action": "brightness", "brightness": 35})
        self.assertEqual(read(action="dimmer", brightness="biraz"), {"action": "dimmer"})
        self.assertEqual(read(action="brightness", brightness="mavi")["brightness"], "mavi")


class AfterMidnight(unittest.TestCase):
    """"Yarın gece 12'de" was set a whole day early, and "bu gece 2'de" was refused as past."""

    def test_awake_at_one(self):
        one = NOW.replace(hour=1)
        for said, want in {"bu gece 2'de": "2026-12-24 02:00", "bu gece yarısı": "2026-12-25 00:00", "yarın gece 2'de": "2026-12-26 02:00", "bu akşam 8": "2026-12-24 20:00"}.items():
            with self.subTest(said):
                self.assertEqual(t.moment(said, one), want)

    def test_a_day_and_a_clock_in_two_fields(self):
        props = {"date": {"type": "STRING", "description": "Date in YYYY-MM-DD format"}, "time": {"type": "STRING", "description": "Time in HH:MM format (24h)"}, "message": {"type": "STRING"}}
        for date, clock, want in (("yarın", "gece 12", ("2026-12-26", "00:00")), ("2026-12-25", "gece 2", ("2026-12-26", "02:00")), ("yarın", "akşam 8", None), ("yarın", "", None), ("", "gece 12", None)):
            with self.subTest(f"{date} {clock}"):
                self.assertEqual(t.night_fields({"date": date, "time": clock}, props, NOW), dict(zip(("date", "time"), want)) if want else {})
        two_clocks = {**props, "end": {"type": "STRING", "description": "HH:MM"}}
        self.assertEqual(t.night_fields({"date": "yarın", "time": "gece 12"}, two_clocks, NOW), {})

    def test_a_bare_hour_is_the_next_one(self):
        """"3'te hatırlat", said at half past twelve, was set for three in the morning."""
        noon = NOW.replace(hour=12, minute=30)
        for said, want in {"3'te": "2026-12-24 15:00", "saat 5 buçukta": "2026-12-24 17:30", "03:00": "2026-12-25 03:00", "sabah 9": "2026-12-25 09:00", "gece 3": "2026-12-25 03:00", "dokuzu beş geçe": "2026-12-24 21:05", "14:00": "2026-12-24 14:00"}.items():
            with self.subTest(said):
                self.assertEqual(f"{t.when(said, noon):%Y-%m-%d %H:%M}", want)
        self.assertEqual(f"{t.when('7', NOW.replace(hour=22)):%Y-%m-%d %H:%M}", "2026-12-25 07:00")

    def test_a_field_for_the_clock_alone(self):
        self.assertEqual(t.text_field("at", "bu gece 2", "at this time, HH:MM", NOW), "02:00")
        self.assertEqual(t.text_field("at", "yarın gece 2", "at this time, HH:MM", NOW), "yarın gece 2")


@unittest.skipUnless(NODE, "node not installed")
class SameOnThePhone(unittest.TestCase):
    def test_both_read_alike(self):
        said = {"D": list(DAYS), "P": list(PAST), "C": list(CLOCKS), "M": list(MOMENTS), "N": list(NUMBERS), "U": list(SECONDS), "L": list(METRES), "I": list(ITEMS), "A": [list(k) for k in ALIKE], "H": list(NTH), "V": list(LEVELS),
                "F": [{"at": "akşam 8"}, {"at": "yarın 9"}, {"when": "cuma akşam 8"}, {"date": "haftaya cuma"}, {"date": "bilmem"}, {"spent": "cuma"}, {"minutes": "yarım saat"}, {"width": "420 cm"},
                      {"days": "ayın 3'ü"}, {"days": "3'ü"}, {"days": "üç"}, {"days": "3,5"}, {"clip": "9"}, {"name": "yarın"}], "DECL": DECL}
        js = ("const t=require(process.argv[1]),q=JSON.parse(require('fs').readFileSync(0,'utf8')),T=Date.UTC(2026,11,24),I=x=>x===null?null:t.iso(x);"
              "console.log(JSON.stringify({D:q.D.map(x=>I(t.day(x,T))),P:q.P.map(x=>I(t.day(x,T,true))),C:q.C.map(x=>t.clock(x)),M:q.M.map(x=>t.moment(x,T)),N:q.N.map(x=>t.number(x)),"
              "U:q.U.map(x=>t.duration(x)),L:q.L.map(x=>t.metres(x)),I:q.I.map(x=>t.items(x)),A:q.A.map(([a,b])=>t.alike(a,b)),H:q.H.map(x=>t.nth(x,9)),V:q.V.map(x=>t.level(x)),F:q.F.map(x=>t.fix(q.DECL,x,T))}))")
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web/turkish.js")], input=json.dumps(said), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        got = json.loads(r.stdout)
        here = {"D": [iso(t.day(x, NOW.date())) for x in DAYS], "P": [iso(t.day(x, NOW.date(), True)) for x in PAST], "C": [t.clock(x) for x in CLOCKS], "M": [t.moment(x, NOW) for x in MOMENTS],
                "N": [t.number(x) for x in NUMBERS], "U": [t.duration(x) for x in SECONDS], "L": [t.metres(x) for x in METRES], "I": [t.items(x) for x in ITEMS], "A": [t.alike(a, b) for a, b in ALIKE], "H": [t.nth(x, 9) for x in NTH],
                "V": [v and list(v) for v in map(t.level, LEVELS)]}
        for part, rows in here.items():
            for said_as, a, b in zip(said[part], rows, got[part]):
                with self.subTest(f"{part}: {said_as}"):
                    self.assertAlmostEqual(a, b, places=6) if isinstance(a, float) and b is not None else self.assertEqual(a, b)
        self.assertEqual(got["F"], [{"at": "20:00"}, {"at": "2026-12-25 09:00"}, {"when": "2026-12-25 20:00"}, {"date": "2027-01-01"}, {"date": "bilmem"}, {"spent": "2026-12-18"}, {"minutes": 30},
                                    {"width": 4.2}, {"days": 3}, {"days": 3}, {"days": 3}, {"days": "3,5"}, {"clip": "9"}, {"name": "yarın"}])

    def test_the_feasts_are_the_same_table(self):
        from core.workdays import FEASTS
        said = [[f"{name} bayramı", f"{y}-01-01"] for y in [*FEASTS, max(FEASTS) + 3] for name in ("ramazan", "kurban")]
        js = "const t=require(process.argv[1]),q=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(q.map(([s,d])=>{const x=t.day(s,Date.parse(d));return x===null?null:t.iso(x)})))"
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web/turkish.js")], input=json.dumps(said), capture_output=True, text=True, encoding="utf-8", timeout=60)
        here = [iso(t.day(s, datetime.fromisoformat(d).date())) for s, d in said]
        self.assertEqual(json.loads(r.stdout), here)
        self.assertEqual(here[:2], [f"{y}-{m:02d}-{d:02d}" for y in [min(FEASTS)] for m, d in FEASTS[y]])

    def test_the_phone_does_not_start_what_was_not_said(self):
        """"hayır" is a full string: the camera guard went on when the brain sent it as text. A step a tool does not have starts nothing."""
        decl = {"description": "Güvenlik. action: run | list | save (adım | adım) | delete.", "parameters": {"properties": {"action": {"type": "STRING"}, "on": {"type": "BOOLEAN"}}}}
        js = ("const t=require(process.argv[1]),[d,q]=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(q.map(a=>{const f=t.fix(d,a);return [f.action??null,f.on??null,t.unknownStep(d,f)]})))")
        asked = [{"on": "hayır"}, {"on": "evet"}, {"on": "belki"}, {"on": False}, {"action": "create"}, {"action": "sil"}, {"action": "uçur"}]
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web/turkish.js")], input=json.dumps([decl, asked]), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        got = json.loads(r.stdout)
        self.assertEqual([g[1] for g in got[:4]], [False, True, None, False])
        self.assertEqual([g[0] for g in got[4:]], ["save", "delete", "uçur"])
        self.assertEqual([bool(g[2]) for g in got], [False] * 6 + [True])

    def test_the_page_loads_it_before_the_tools_and_offline(self):
        page = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertLess(page.index("turkish.js"), page.index('"app.js"'))
        for f in ("web/sw.js", "web/denetim.html"):
            self.assertIn("'turkish'", (ROOT / f).read_text(encoding="utf-8"), f)


if __name__ == "__main__":
    unittest.main()
