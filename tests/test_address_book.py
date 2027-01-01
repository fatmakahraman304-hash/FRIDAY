"""Numbers and address books as phones, Outlook and people write them."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import whatsapp_contacts as book


class Numbers(unittest.TestCase):
    def test_one_number_written_many_ways(self):
        for said in ("0532 123 45 67", "532 123 45 67", "(0532) 123-45-67", "+90 532 123 45 67", "+90 (0)532 123 45 67", "+90 0532 123 45 67", "0090 532 1234567", "905321234567", "9005321234567", "(+90) 532 123 4567",
                     "\u202a+90\u00a0532\u00a0123\u00a045\u00a067\u202c", "＋90 532 123 45 67", "tel:+90-532-123-45-67;ext=12", "0532 123 45 67 dahili 105", "0532 123 45 67 / 0212 555 44 33", "Cep: 0532 123 45 67", "٠٥٣٢ ١٢٣ ٤٥ ٦٧"):
            self.assertEqual(book.digits(said), "905321234567", said)

    def test_other_countries_keep_theirs(self):
        for said, want in (("+44 (0)20 7946 0958", "442079460958"), ("+49 0171 2345678", "491712345678"), ("+39 06 1234 5678", "390612345678"), ("+501 622-1234", "5016221234"), ("0392 228 11 11", "903922281111"), ("0212 555 44 33", "902125554433"),
                           ("", ""), (None, ""), ("Ahmet", ""), (5321234567, "905321234567")):
            self.assertEqual(book.digits(said), want, said)

    def test_a_number_already_in_the_book_is_not_given_another_country(self):
        kept = book._merge([{"name": "Ana", "phone": "5351234567", "saved": True}], [{"name": "Berk", "phone": "0535 123 45 67", "saved": True}])
        self.assertEqual({p["name"]: p["phone"] for p in kept}, {"Ana": "5351234567", "Berk": "905351234567"})


class Names(unittest.TestCase):
    def test_a_name_with_a_picture_in_it(self):
        people = [{"name": n, "phone": f"90533000{i:04d}", "saved": True} for i, n in enumerate(("Kerem❤️", "🏗️ Usta Veli", "Deniz (Lefkoşa)"))]
        with mock.patch.object(book, "load", lambda: {"people": people, "groups": []}):
            for said, want in (("Kerem'e", "Kerem❤️"), ("kereme", "Kerem❤️"), ("Kerem", "Kerem❤️"), ("Usta Veli", "🏗️ Usta Veli"), ("Deniz", "Deniz (Lefkoşa)")):
                self.assertEqual([p["name"] for p in book.find(said)], [want], said)


class Files(unittest.TestCase):
    def bring(self, name, data):
        with tempfile.TemporaryDirectory() as box, mock.patch.object(book, "FILE", Path(box) / "book.json"):
            path = Path(box) / name
            path.write_bytes(data)
            book.import_file(path)
            return [(p["name"], p["phone"]) for p in book.load()["people"]]

    def test_cards(self):
        card = ("BEGIN:VCARD\r\nVERSION:2.1\r\nN;CHARSET=ISO-8859-9;ENCODING=QUOTED-PRINTABLE:=DDnce;=C7a=F0la\r\nTEL;CELL:0532 123 45 67\r\nTEL;WORK;FAX:0212 111 22 33\r\nPHOTO;ENCODING=BASE64;JPEG:TEL\r\n TEL\r\nEND:VCARD\r\n"
                "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Yapı Ltd\\, Şti\r\nitem1.TEL;type=WORK:+90 212 555 44 33\r\nEND:VCARD\r\n"
                "BEGIN:VCARD\r\nVERSION:4.0\r\nORG:Deneme İnşaat;Proje\r\nTEL;VALUE=uri:tel:+90-312-444-5566;ext=7\r\nEND:VCARD\r\n")
        want = [("Çağla İnce", "905321234567"), ("Deneme İnşaat", "903124445566"), ("Yapı Ltd, Şti", "902125554433")]
        for code in ("utf-8", "cp1254", "utf-16"):
            self.assertEqual(sorted(self.bring("k.vcf", card.encode(code))), sorted(want), code)

    def test_lists(self):
        for name, text in (("google", "Name,Phone 1 - Type,Phone 1 - Value\nAyşe Kaya,Mobile,0532 123 45 67 ::: 0212 555 44 33\n"),
                           ("google yeni", "First Name,Middle Name,Last Name,Phone 1 - Label,Phone 1 - Value,Phone 2 - Label,Phone 2 - Value\nAyşe,,Kaya,Mobile,0532 123 45 67,Work,0212 555 44 33\n"),
                           ("outlook", "Ad;Soyadı;İş Faksı;Cep Telefonu;İş Telefonu\nAyşe;Kaya;0212 000 00 00;0532 123 45 67;0212 555 44 33\n"),
                           ("düz", "Ad Soyad\tTelefon\tGSM\nAyşe Kaya\t0212 555 44 33\t0532 123 45 67\n")):
            for code in ("utf-8-sig", "cp1254"):
                self.assertEqual(sorted(self.bring("k.csv", text.encode(code))), [("Ayşe Kaya", "902125554433"), ("Ayşe Kaya", "905321234567")], f"{name} {code}")

    def test_nothing_in_it_is_said(self):
        for name, data in (("a.vcf", b"BEGIN:VCARD\nFN:Ali\nEND:VCARD"), ("a.csv", b"a,b\n1,2\n"), ("a.vcf", bytes(range(256))), ("a.csv", b"")):
            with self.assertRaises(ValueError):
                self.bring(name, data)


if __name__ == "__main__":
    unittest.main()
