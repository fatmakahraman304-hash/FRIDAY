"""Google Flights: the address asks for what was asked, and the page is read as it is laid out. The flights are made up."""
import base64
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

from actions import flight_finder as ff
from core import flight_page as fp

TR = """Gidiş dönüş
1
Ekonomi
İstanbul
Ankara
Arama sonuçları
29 sonuç bulundu.
En iyi
En ucuz
en düşük: ₺2.100
En popüler gidiş seçenekleri
08:30
 – 
09:30
Pegasus
1 sa.
SAW–ESB
Aktarmasız
54 kg CO2e
-%24 emisyon
₺2.350
gidiş dönüş
08:00
 – 
09:05
AJetİşleten: Turkish Airlines
1 sa. 5 dk.
SAW–ESB
Aktarmasız
49 kg CO2e
₺2.360
gidiş dönüş
1.339 ağacın bir günde temizlediği miktarda CO2e emisyonunu önler
11:00
 – 
12:10
Turkish Airlines
1 sa. 10 dk.
IST–ESB
Aktarmasız
74 kg CO2e
Tercih edebileceğiniz trenlerVarış noktanıza daha yakın bire ulaşmak için
22:47 – 06:37
Söğütlüçeşme – Ankara
7 sa. 50 dk.
Aktarmasız
₺905
tek yön
Fiyat analizleri
Diğer gidiş uçuşları
21:25
 – 
11:20+1
British AirwaysAmerican, Iberia
21 sa. 55 dk.
IST–ESB
1 aktarma
9 sa. 45 dk. LHR
₺12.747
gidiş dönüş
"""
EN = """One way
2
Economy
Cheapest
from TRY 4,835
1:35 PM
 – 
2:35 PM
SunExpress
4 hr
SAW–STN
Nonstop
232 kg CO2e
TRY 5,702
12:05 AM – 12:50 PM
Turkish AirlinesJetBlue
45 min
IST–LHR
2 stops
$1,204
"""


def _decoded(url):
    code = parse_qs(urlparse(url).query)["tfs"][0]
    return base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))


class TheAddress(unittest.TestCase):
    def test_a_known_trip_is_written_as_the_page_writes_it(self):
        # this very code was opened in a browser: İstanbul IST SAW → Ankara ESB, 24 January, one way, two people, business
        self.assertEqual(parse_qs(urlparse(fp.address("İstanbul", "Ankara", "2027-01-24", None, 2, "business")).query)["tfs"][0],
                         "GiESCjIwMjctMDEtMjRqBRIDSVNUagUSA1NBV3IFEgNFU0JAAUABSAOYAQI")

    def test_the_way_back_goes_along(self):
        code = _decoded(fp.address("istanbul", "TRABZON", "2027-01-24", "2027-02-03"))
        self.assertIn(b"2027-01-24", code)
        self.assertIn(b"2027-02-03", code)
        self.assertEqual(code.count(b"TZX"), 2)
        self.assertTrue(code.endswith(b"\x98\x01\x01"))    # both ways

    def test_an_unknown_place_goes_as_a_sentence_the_page_understands(self):
        self.assertEqual(parse_qs(urlparse(fp.address("Ankara", "Ulan Batur", "2027-01-24")).query)["q"], ["Flights from Ankara to Ulan Batur on 2027-01-24 one way"])
        self.assertEqual(parse_qs(urlparse(fp.address("Ankara", "Ulan Batur", "2027-01-24", "2027-02-03")).query)["q"],
                         ["Flights from Ankara to Ulan Batur on 2027-01-24 through 2027-02-03"])

    def test_places_as_they_are_said(self):
        for said, codes in (("İstanbul, Türkiye", ["IST", "SAW"]), ("Ankara (ESB)", ["ESB"]), ("SAW", ["SAW"]), ("İzmir'e", ["ADB"]), ("Şanlıurfa", ["GNY"]),
                            ("IĞDIR", ["IGD"]), ("Trabzon Havalimanı", ["TZX"]), ("New York", ["JFK", "EWR", "LGA"]), ("bir yer", []), ("", []), ("van", ["VAN"])):
            with self.subTest(said):
                self.assertEqual(fp.airports(said), codes)

    def test_every_code_is_a_code(self):
        for place, codes in fp.PLACES.items():
            self.assertRegex(codes, r"^[A-Z]{3}( [A-Z]{3})*$", place)
            self.assertEqual(place, fp.turkish.fold(place))


class ThePage(unittest.TestCase):
    def test_turkish(self):
        page = fp.read(TR, ["IST", "SAW"], ["ESB"])
        self.assertEqual((page["way"], page["people"], page["cabin"], page["lowest"]), ("round", 1, "Ekonomi", "₺2.100"))
        self.assertEqual([(f["airline"], f["departure"], f["arrival"], f["duration"], f["stops"], f["from"], f["price"]) for f in page["flights"]], [
            ("Pegasus", "08:30", "09:30", "1h", 0, "SAW", "₺2.350"),
            ("AJet", "08:00", "09:05", "1h 5m", 0, "SAW", "₺2.360"),
            ("Turkish Airlines", "11:00", "12:10", "1h 10m", 0, "IST", ""),              # no price: the train's is not lent to it
            ("British Airways, American, Iberia", "21:25", "11:20+1", "21h 55m", 1, "IST", "₺12.747")])

    def test_english(self):
        page = fp.read(EN)
        self.assertEqual((page["way"], page["people"], page["lowest"]), ("one", 2, "TRY 4,835"))
        self.assertEqual([(f["airline"], f["departure"], f["arrival"], f["duration"], f["stops"], f["price"]) for f in page["flights"]], [
            ("SunExpress", "13:35", "14:35", "4h", 0, "TRY 5,702"), ("Turkish Airlines, JetBlue", "00:05", "12:50", "45m", 2, "$1,204")])

    def test_the_page_of_an_earlier_search_is_not_the_answer(self):
        self.assertEqual(fp.read(TR, ["AYT"], ["ADB"])["flights"], [])

    def test_a_page_without_flights(self):
        for text in ("", "Uçuşlar\nGidiş dönüş\n1\nEkonomi\nLarnaka\nKeşfedin", "Açılış 09:00 – 18:00 hafta içi"):
            self.assertEqual(fp.read(text)["flights"], [])


class TheAnswer(unittest.TestCase):
    def ask(self, text, **more):
        with mock.patch.object(ff, "_search_flights_browser", return_value=(text, "u")), mock.patch("core.gemini.call", side_effect=RuntimeError("kota doldu")) as model:
            return ff.flight_finder({"origin": "İstanbul", "destination": "Ankara", "date": "2099-01-24", **more}), model

    def test_no_model_is_needed(self):
        said, model = self.ask(TR)
        model.assert_not_called()
        self.assertIn("Option 1: Pegasus, departing 08:30 from SAW", said)
        self.assertIn("cheapest of the 4 flights read is Pegasus at 08:30", said)
        self.assertIn("₺2.100", said)

    def test_what_the_prices_are_for(self):
        self.assertIn("ROUND TRIP", self.ask(TR)[0])
        self.assertNotIn("ROUND TRIP", self.ask(TR, return_date="2099-01-28")[0])
        self.assertIn("for 1 person, not for 3", self.ask(TR, passengers=3)[0])
        self.assertIn("not for business", self.ask(TR, cabin="business")[0])
        self.assertIn("ONE WAY", ff._said_with_prices({"way": "one", "people": 2}, "2099-01-28", 2, "economy"))

    def test_an_empty_page_is_not_a_success(self):
        said, model = self.ask("Uçuşlar")
        self.assertIn("status=unverified", said)
        model.assert_not_called()
        self.assertTrue(self.ask("")[0].startswith("status=failed"))


class TheWait(unittest.TestCase):
    def test_read_when_the_list_is_there(self):
        pages = iter(["Yükleniyor", TR[:TR.index("08:00\n")], TR, TR, "never read"])
        with mock.patch.object(ff, "_open", return_value=lambda: next(pages)), mock.patch.object(ff.time, "sleep"):
            text, url = ff._search_flights_browser("İstanbul", "Ankara", "2027-01-24", None, 1, "economy")
        self.assertEqual(text, TR)
        self.assertEqual(next(pages), "never read")

    def test_a_page_that_did_not_open_is_not_waited_for(self):
        with mock.patch.object(ff, "_open", return_value=None), mock.patch.object(ff.time, "sleep") as slept:
            self.assertEqual(ff._search_flights_browser("İstanbul", "Ankara", "2027-01-24", None, 1, "economy")[0], "")
        slept.assert_not_called()


if __name__ == "__main__":
    unittest.main()
