"""Letters, invitations, parcels from the map, e-books, and the files that only their own program opens."""
import json
import math
import random
import struct
import tempfile
import types
import unittest
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from actions import file_processor as fp
from core import calendar_file as cf, epub_read, file_kinds, geo_parcel as gp, mail_read as mr
from tests._cfb import build

HERE = timezone(timedelta(hours=3))


class Base(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = Path(box.name)

    def file(self, name, body):
        path = self.box / name
        path.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
        return path

    def use(self, path, **more):
        return fp.file_processor({"file_path": str(path), **more})


EML = ("From: =?iso-8859-9?Q?Ay=FEe_=C7elik?= <ayse@ornek.com.tr>\r\nTo: Mimar <m@ornek.org>, \"Kaya, Can\" <can@ornek.org>\r\nReply-To: baska@uzak.xyz\r\nDate: Mon, 11 Jan 2027 14:05:00 +0300\r\n"
       "Subject: =?utf-8?B?UGFmdGEg?= =?utf-8?B?a29udHJvbMO8?=\r\nAuthentication-Results: mx; spf=fail; dkim=pass\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=b\r\n\r\n"
       "--b\r\nContent-Type: multipart/alternative; boundary=c\r\n\r\n--c\r\nContent-Type: text/plain; charset=windows-1254\r\nContent-Transfer-Encoding: 8bit\r\n\r\nKapı ölçüsü 90 olacak.\r\n--c\r\n"
       "Content-Type: text/html\r\n\r\n<p>Kapi</p><a href=\"http://kotu.xyz/x\">www.banka.com.tr</a>\r\n--c--\r\n"
       "--b\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; filename*=utf-8''..%2F%2Fkat%20plan%C4%B1.pdf\r\nContent-Transfer-Encoding: base64\r\n\r\nJVBERi0x\r\n"
       "--b\r\nContent-Type: application/octet-stream; name=fatura.pdf.exe\r\nContent-Disposition: attachment\r\nContent-Transfer-Encoding: base64\r\n\r\nTVqQ\r\n--b--\r\n").encode("cp1254")


def props(head, *rows):
    out = bytes(head)
    for kind, tag, value in rows:
        out += struct.pack("<HHI", kind, tag, 6) + (struct.pack("<ii", value, 0) if kind == 3 else struct.pack("<Q", value))
    return out


def u(text):
    return text.encode("utf-16-le")


class Letters(Base):
    def test_a_letter(self):
        m = mr.read(self.file("a.eml", EML))
        self.assertEqual((m.sender, m.address, m.subject, m.text), ("Ayşe Çelik", "ayse@ornek.com.tr", "Pafta kontrolü", "Kapı ölçüsü 90 olacak."))
        self.assertEqual(m.to, ["Mimar <m@ornek.org>", "Kaya, Can <can@ornek.org>"])
        self.assertEqual(m.when, datetime(2027, 1, 11, 14, 5, tzinfo=HERE))
        self.assertEqual([n for n, _d in m.files], ["kat planı.pdf", "fatura.pdf.exe"])
        self.assertEqual(len(m.doubts), 4, m.doubts)
        for word in ("baska@uzak.xyz", "SPF", "kotu.xyz", "fatura.pdf.exe"):
            self.assertIn(word, " ".join(m.doubts))

    def test_a_program_that_came_by_mail_is_not_written(self):
        said = self.use(self.file("a.eml", EML), action="extract")
        self.assertIn("Not saved: fatura.pdf.exe", said)
        self.assertEqual([p.name for p in (self.box / "a ekleri").iterdir()], ["kat planı.pdf"])
        self.assertEqual(sorted(p.name for p in self.box.iterdir()), ["a ekleri", "a.eml"])

    def test_what_a_letter_says_is_not_the_user_speaking(self):
        self.assertIn("UNTRUSTED", self.use(self.file("a.eml", EML)))

    def test_headers_without_any_encoding(self):
        for code in ("utf-8", "cp1254"):
            m = mr.read(self.file("b.eml", "From: Işıl Öğün <i@x.org>\nSubject: Şantiye günlüğü\n\nMerhaba, ölçü ğüş".encode(code)))
            self.assertEqual((m.sender, m.subject, m.text), ("Işıl Öğün", "Şantiye günlüğü", "Merhaba, ölçü ğüş"), code)

    def outlook(self, **more):
        inner = {"__properties_version1.0": props(24), "__substg1.0_0037001F": u("Eski yazı"), "__substg1.0_1000001F": u("İçteki söz"), "__substg1.0_0C1A001F": u("Can")}
        return build({"__properties_version1.0": props(32, (3, 0x3FFD, 1254), (0x40, 0x0039, 134447403000000000)), "__substg1.0_0037001E": "Kiriş şeması".encode("cp1254"), "__substg1.0_0C1A001F": u("Ayşe Çelik"),
                      "__substg1.0_5D01001F": u("ayse@ornek.org"), "__recip_version1.0_#00000000": {"__properties_version1.0": props(8, (3, 0x0C15, 1)), "__substg1.0_3001001F": u("Mimar"), "__substg1.0_39FE001F": u("m@ornek.org")},
                      "__recip_version1.0_#00000001": {"__properties_version1.0": props(8, (3, 0x0C15, 2)), "__substg1.0_3001001F": u("Şef")},
                      "__attach_version1.0_#00000000": {"__properties_version1.0": props(8), "__substg1.0_3707001F": u("detay.dwg"), "__substg1.0_37010102": b"AC1032" * 200},
                      "__attach_version1.0_#00000001": {"__properties_version1.0": props(8), "__substg1.0_3701000D": inner}, **more})

    def test_outlook(self):
        m = mr.read(self.file("a.msg", self.outlook(**{"__substg1.0_1000001F": u("Kiriş 30/60 olsun.\r\n\r\n\r\n\r\nAyşe")})))
        self.assertEqual((m.sender, m.address, m.subject, m.text, m.to, m.cc), ("Ayşe Çelik", "ayse@ornek.org", "Kiriş şeması", "Kiriş 30/60 olsun.\n\nAyşe", ["Mimar <m@ornek.org>"], ["Şef"]))
        self.assertEqual((m.when.year, m.when.month), (2027, 1))
        self.assertEqual([(n, len(d)) for n, d in m.files][0], ("detay.dwg", 1200))
        self.assertIn("İçteki söz", m.files[1][1].decode("utf-8"))

    def test_outlook_that_kept_only_formatted_text(self):
        plain = br"{\rtf1\ansi\ansicpg1254 Kap\'fd 90 cm}"
        for packed in (struct.pack("<II", len(plain) + 12, len(plain)) + b"MELA" + bytes(4) + plain,
                       struct.pack("<II", 60, len(plain)) + b"LZFu" + bytes(4) + b"".join(b"\0" + plain[i:i + 8] for i in range(0, len(plain), 8))):
            self.assertEqual(mr.read(self.file("r.msg", self.outlook(**{"__substg1.0_10090102": packed}))).text, "Kapı 90 cm")
        page = br"{\rtf1\ansi\ansicpg1254\fromhtml1 {\*\htmltag64 <p>}\htmlrtf {\htmlrtf0 \'d6l\'e7\'fc 5 m{\*\htmltag72 </p>}\htmlrtf\par}\htmlrtf0 }"
        self.assertEqual(mr.read(self.file("h.msg", self.outlook(**{"__substg1.0_10090102": struct.pack("<II", len(page) + 12, len(page)) + b"MELA" + bytes(4) + page}))).text, "Ölçü 5 m")

    def test_what_is_no_letter_and_damage(self):
        for name, body in (("x.eml", b"merhaba"), ("x.eml", b""), ("x.msg", b"merhaba"), ("x.msg", build({"WordDocument": b"x"}))):
            with self.assertRaises(mr.MailError):
                mr.read(self.file(name, body))
        luck = random.Random(4)
        for whole in (EML, self.outlook()):
            for _ in range(150):
                hurt = bytearray(whole)
                for _ in range(luck.randint(1, 12)):
                    hurt[luck.randrange(len(hurt))] = luck.randrange(256)
                try:
                    mr.report(mr.read(self.file("h.eml", bytes(hurt[:luck.randrange(1, len(hurt))] if luck.random() < .3 else hurt))))
                except mr.MailError:
                    continue


ICS = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTIMEZONE\r\nTZID:Bizim Saat\r\nBEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+0300\r\nTZOFFSETTO:+0200\r\nRRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10;BYHOUR=3;BYMINUTE=0\r\nEND:STANDARD\r\n"
       "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+0200\r\nTZOFFSETTO:+0300\r\nRRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
       "BEGIN:VEVENT\r\nDTSTART;TZID=\"Bizim Saat\":20270715T140000\r\nDURATION:PT1H30M\r\nSUMMARY:Jüri\\, 2. aşama ve çok uzun bir başlık ki satır\r\n  bölünsün\r\nLOCATION:B Blok\r\nORGANIZER;CN=Hoca:mailto:h@x.org\r\n"
       "ATTENDEE;CN=\"Kaya, Can\":mailto:c@x.org\r\nDESCRIPTION:Pafta\\nMaket\r\nBEGIN:VALARM\r\nTRIGGER:-P1D\r\nDESCRIPTION:başka\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


class Invitations(Base):
    def test_an_invitation(self):
        e = cf.read(self.file("a.ics", ICS))[0]
        self.assertEqual((e.title, e.where, e.host, e.people, e.note, e.alarm), ("Jüri, 2. aşama ve çok uzun bir başlık ki satır bölünsün", "B Blok", "Hoca <h@x.org>", ("Kaya, Can <c@x.org>",), "Pafta\nMaket", 1440))
        self.assertEqual(e.start.astimezone(timezone.utc), datetime(2027, 7, 15, 11, 0, tzinfo=timezone.utc))        # summer time as the file tells it
        winter = cf.parse(ICS.replace("20270715", "20270115"))[0]
        self.assertEqual(winter.start.astimezone(timezone.utc).hour, 12)

    def test_what_comes_again(self):
        def first(rule, start, since, n=4):
            out = []
            for t in cf.comes(rule, start, since=since):
                out.append(f"{t:%Y-%m-%d}")
                if len(out) == n:
                    break
            return out
        s = datetime(2027, 1, 4, 9)
        for rule, want in (("FREQ=WEEKLY;BYDAY=MO,TH", ["2027-01-04", "2027-01-07", "2027-01-11", "2027-01-14"]), ("FREQ=MONTHLY;BYDAY=-1FR", ["2027-01-29", "2027-02-26", "2027-03-26", "2027-04-30"]),
                           ("FREQ=MONTHLY;BYMONTHDAY=31", ["2027-01-31", "2027-03-31", "2027-05-31", "2027-07-31"]), ("FREQ=YEARLY;INTERVAL=2;COUNT=2", ["2027-01-04", "2029-01-04"]), ("FREQ=DAILY;UNTIL=20270105", ["2027-01-04", "2027-01-05"]),
                           ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", ["2027-01-29", "2027-02-26", "2027-03-31", "2027-04-30"])):
            self.assertEqual(first(rule, s, None), want, rule)
        self.assertEqual(first("FREQ=YEARLY", datetime(1601, 3, 14), datetime(2027, 1, 1), 1), ["2027-03-14"])
        with self.assertRaises(ValueError):
            first("FREQ=HOURLY", s, None)

    def test_written_and_read_back(self):
        luck = random.Random(6)
        for _ in range(60):
            whole, d = luck.random() < .5, date(2027, 1, 1) + timedelta(days=luck.randrange(400))
            s = d if whole else datetime(d.year, d.month, d.day, luck.randrange(24), 15, tzinfo=HERE)
            e = cf.Event(luck.choice(["Toplantı; mimar, statik", "Ölçü \\ kontrol", "Çok uzun bir başlık " * 7 + "son"]), s, s + (timedelta(days=3) if whole else timedelta(hours=2)), luck.choice(["", "Lefkoşa, ofis"]), luck.choice(["", "a;b\nc"]), alarm=luck.choice([None, 900]))
            path = cf.write([e], self.box / "x.ics")
            self.assertLessEqual(max(map(len, path.read_bytes().split(b"\r\n"))), 75)
            got = cf.read(path)[0]
            at = lambda t: t.astimezone(timezone.utc) if isinstance(t, datetime) else t                  # noqa: E731
            self.assertEqual((got.title, at(got.start), at(got.end), got.where, got.note, got.alarm), (e.title, at(e.start), at(e.end), e.where, e.note, e.alarm))

    def test_the_same_event_on_another_day_keeps_its_name(self):
        def names(day):
            return [ln for ln in cf.write([cf.Event("Temel", day), cf.Event("Temel", day)], self.box / "u.ics").read_text("utf-8").splitlines() if ln.startswith("UID")]
        self.assertEqual(names(date(2027, 1, 1)), names(date(2027, 2, 2)))
        self.assertEqual(len(set(names(date(2027, 1, 1)))), 2)

    def test_said(self):
        self.assertEqual([cf.repeats(r) for r in ("FREQ=WEEKLY;BYDAY=MO,WE", "FREQ=MONTHLY;BYDAY=-1FR", "FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=15", "FREQ=DAILY;COUNT=5", "")],
                         ["her hafta pazartesi ve çarşamba", "her ay son cuma", "3 ayda bir ayın 15. günü", "her gün, 5 kez", ""])
        text = cf.report([cf.Event("Aidat", date(2026, 1, 1), repeat="FREQ=MONTHLY"), cf.Event("Eski", date(2020, 1, 1))], date(2027, 1, 15))
        self.assertIn("sıradaki 1 Şubat 2027", text)
        self.assertIn("Geçmişten:\n  Eski", text)

    def test_odd_files(self):
        with self.assertRaises(cf.CalendarError):
            cf.parse("merhaba")
        for line in ("DTSTART:99991231\r\nDTEND:99991231", "DTSTART:20270101\r\nDURATION:P999999999999D", "DTSTART:20271399", "DTSTART;A=\"b" + ",c" * 5000 + ":20270101", "DTSTART:20270101\r\nRRULE:FREQ=YEARLY;BYMONTHDAY=31;BYMONTH=2"):
            cf.report(cf.parse(f"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n{line}\r\nEND:VEVENT\r\nEND:VCALENDAR"), date(2027, 1, 1))

    def test_out_of_the_users_own_lists(self):
        from core import identity
        from plugins import calendar_days, work_plan
        with mock.patch.object(identity, "data_home", lambda: self.box), mock.patch("actions.file_controller._get_documents", lambda: self.box), mock.patch("core.open_data.home_city", return_value=""):
            work_plan.run({"action": "make", "name": "Villa", "start": "2027-03-01", "tasks": [{"name": "Kazı", "days": 5}, {"name": "Temel", "days": 9}]})
            self.assertIn("2 kayıt", work_plan.run({"action": "calendar"}))
            self.assertIn("kayıt", calendar_days.run({"action": "calendar", "year": 2027}))
        got = cf.read(self.box / "FRIDAY" / "Takvim" / "Villa.ics")
        self.assertEqual([(e.title, e.start, e.end) for e in got], [("Kazı", date(2027, 3, 1), date(2027, 3, 5)), ("Temel", date(2027, 3, 6), date(2027, 3, 19))])


LAND = [[32.85, 39.92], [32.850281, 39.92], [32.850281, 39.920234], [32.85014, 39.920234], [32.85, 39.92027], [32.85, 39.92]]


class Parcels(Base):
    def geo(self, **about):
        return json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [LAND]}, "properties": {"Ada": "112", "ParselNo": "7", "Mahalle": "Örnek", "Alan": "648,10", **about}}]})

    def test_the_registry_s_parcel(self):
        path = self.file("p.geojson", self.geo())
        said = gp.report(path)
        self.assertIn("Ada 112 Parsel 7 (Örnek): 648,10 m², 5 köşe", said)
        self.assertIn("24,02 m (güney), 25,98 m (doğu)", said)
        self.assertNotIn("farklı", said)
        self.assertIn("çizimden 23,90 m² farklı", gp.report(self.file("q.geojson", self.geo(Alan="672,00"))))
        # as the PROJ library measures the same ring on the ellipsoid
        self.assertAlmostEqual(gp.area(gp.read(path)[0]), 648.096, delta=0.02)

    def test_the_same_in_google_earth_s_form(self):
        ring = " ".join(f"{x},{y},0" for x, y in LAND)
        kml = f'<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Arsam</name><Polygon><outerBoundaryIs><LinearRing><coordinates>\n{ring}\n</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark></Document></kml>'
        with zipfile.ZipFile(self.box / "p.kmz", "w") as z:
            z.writestr("doc.kml", kml)
        for path in (self.file("p.kml", kml), self.box / "p.kmz"):
            self.assertEqual(gp.parcel(gp.read(path)), gp.parcel(gp.read(self.file("p.geojson", self.geo()))))
            self.assertIn("Arsam: 648,10 m²", gp.report(path))

    def test_metres_are_not_stretched(self):
        for lat in (35.2, 41.0, 60.0):
            north, _ = gp.metres([(33.0, lat), (33.0, lat + 0.001), (33.001, lat)])
            self.assertAlmostEqual(math.dist(north[0], north[1]), 110.95 if lat < 38 else 111.05 if lat < 50 else 111.42, delta=0.06)

    def test_country_coordinates_are_metres_already(self):
        ring = [[500000, 4400000], [500020, 4400000], [500020, 4400030], [500000, 4400030], [500000, 4400000]]
        path = self.file("tm.geojson", json.dumps({"type": "Polygon", "coordinates": [ring]}))
        self.assertIn("600,00 m²", gp.report(path))
        self.assertEqual(gp.parcel(gp.read(path)), [[-10.0, -15.0], [10.0, -15.0], [10.0, 15.0], [-10.0, 15.0]])

    def test_two_parcels_are_not_chosen_between(self):
        two = json.loads(self.geo())
        two["features"] *= 2
        self.assertEqual(gp.parcel(gp.read(self.file("iki.geojson", json.dumps(two)))), [])

    def test_as_a_drawing_and_for_the_architect(self):
        from core import dxf_read, parcel
        from plugins import architect
        path = self.file("p.json", self.geo())                          # saved as .json it is still a map
        self.assertIn("Saved: p_parsel.dxf", self.use(path, action="convert"))
        self.assertAlmostEqual(dxf_read.area(dxf_read.parcel(dxf_read.load(self.box / "p_parsel.dxf"))), 648.1, delta=0.1)
        self.assertIn("Saved: p_parsel.png", self.use(path, action="convert", format="png"))
        parts, _label = architect.material_parts(path)
        plan = {"site": {"boundary": [[-10, -10], [10, -10], [10, 10], [-10, 10]]}}
        parcel.apply(plan, parts[0])
        self.assertEqual(len(plan["site"]["boundary"]), 5)
        self.assertIn("latitude 39.92", parts[0])

    def test_odd_maps(self):
        for name, body in (("a.kml", b"<kml>"), ("a.kml", b""), ("a.kmz", b"PK\x03\x04bozuk"), ("a.geojson", b"{"), ("a.geojson", b"[1]"), ("a.kml", b"merhaba"), ("a.geojson", b'{"type":"Polygon","coordinates":[[[1,2],[null,3],["a",1]]]}'),
                           ("a.geojson", b'{"type":"FeatureCollection","features":[5,{"type":"Feature","geometry":null,"properties":null}]}')):
            try:
                gp.report(self.file(name, body))
            except gp.GeoError:
                continue


class Books(Base):
    def book(self, lock=""):
        path = self.box / "k.epub"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="O/a.opf"/></rootfiles></container>')
            z.writestr("O/a.opf", '<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Mekân Üzerine</dc:title><dc:creator>A. Yazar</dc:creator></metadata><manifest>'
                                  '<item id="n" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/><item id="b2" href="iki.xhtml" media-type="application/xhtml+xml"/><item id="b1" href="bir%20.xhtml" media-type="application/xhtml+xml"/></manifest>'
                                  '<spine><itemref idref="b1"/><itemref idref="b2"/></spine></package>')
            z.writestr("O/nav.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><nav><a href="bir%20.xhtml">Işık</a></nav></body></html>')
            z.writestr("O/bir .xhtml", "<html><body><p>Gölge ışığın ölçüsüdür.</p></body></html>")
            z.writestr("O/iki.xhtml", "<html><body><h1>Malzeme</h1><p>Taş ağırdır.</p></body></html>")
            if lock:
                z.writestr("META-INF/encryption.xml", '<encryption xmlns:e="http://www.w3.org/2001/04/xmlenc#">' + "".join(f'<e:EncryptedData><e:CipherData><e:CipherReference URI="{n}"/></e:CipherData></e:EncryptedData>' for n in lock.split("|")) + "</encryption>")
        return path

    def test_chapters_in_reading_order(self):
        b = epub_read.read(self.book())
        self.assertEqual((b.title, b.author, [n for n, _t in b.chapters]), ("Mekân Üzerine", "A. Yazar", ["Işık", "Malzeme"]))
        self.assertIn("Gölge ışığın ölçüsüdür.", b.chapters[0][1])
        self.assertIn("2 bölüm", self.use(self.book(), action="info"))
        epub_read.read(self.book("O/yazi.otf"))                         # a scrambled font is no lock

    def test_one_that_is_locked(self):
        self.assertIn("DRM", self.use(self.book("O/bir .xhtml|O/iki.xhtml"), action="info"))


class Known(Base):
    def test_named_with_its_version(self):
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.new("RGB", (128, 128), "red").save(buf, "PNG")
        png = buf.getvalue()
        rvt = build({"BasicFileInfo": u("..Worksharing: Not enabled\r\nFormat: 2024\r\nBuild: 1"), "RevitPreview4.0": b"\1" * 235 + png, "Contents": b"x" * 100})
        said = self.use(self.file("ev.rvt", rvt), action="preview")
        self.assertIn("Revit 2024 ile kaydedilmiş", said)
        self.assertIn("IFC", said)
        self.assertTrue((self.box / "ev_onizleme.png").is_file())
        skp = b"\xff\xfe\xff\x0e" + u("SketchUp Model") + b"\xff\xfe\xff\x0a" + u("{22.0.354}") + bytes(60) + png
        self.assertIn("SketchUp 2022", file_kinds.about(self.file("a.skp", skp)))
        self.assertEqual(file_kinds.preview(self.box / "a.skp").size, (128, 128))
        bits = struct.pack("<IiiHHIIiiII", 40, 40, 40, 1, 24, 0, 0, 0, 0, 0, 0) + b"\0\0\xff" * 1600
        dwg = bytearray(b"AC1015" + bytes(200))
        struct.pack_into("<I", dwg, 13, 40)
        dwg[60] = 1
        struct.pack_into("<BII", dwg, 61, 2, len(dwg), len(bits))
        self.assertEqual(file_kinds.preview(self.file("a.dwg", bytes(dwg) + bits)).size, (40, 40))
        self.assertIn("AutoCAD 2000–2002", file_kinds.about(self.box / "a.dwg"))

    def test_a_model_is_not_asked_about_what_it_cannot_see(self):
        with mock.patch("core.gemini.call", side_effect=AssertionError("asked")):
            for name, body, word in (("x.qqq", b"\0\1\2\3" * 900, "not text"), ("x.pln", b"ARCHICAD" * 200, "ArchiCAD"), ("x.exe", b"MZ" + bytes(200), "çalıştırmadım"), ("y.qqq", bytes(range(128, 256)) * 9, "not text")):
                self.assertIn(word, self.use(self.file(name, body)), name)
        with mock.patch("core.gemini.call", return_value=types.SimpleNamespace(text="Bir ayar dosyası.")) as asked:
            said = self.use(self.file("ayar.conf", "genişlik=5\nölçü=ğüş\n".encode("cp1254")))
            self.assertIn("ölçü=ğüş", str(asked.call_args))
            self.assertIn("UNTRUSTED", said)

    def test_subtitles_without_their_times(self):
        path = self.file("a.srt", "1\n00:00:01,000 --> 00:00:02,500\n<i>Merhaba</i>\n\n2\n00:00:03,000 --> 00:00:04,000\n1970 yılı\n")
        self.assertEqual(fp._text_of(path, "text"), "Merhaba\n1970 yılı")


if __name__ == "__main__":
    unittest.main()
