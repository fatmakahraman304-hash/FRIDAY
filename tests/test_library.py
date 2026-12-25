"""The document library: Turkish as it is typed, private files left alone, an unplugged drive not forgotten."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from core import library as lib


class Library(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name) / "belge"
        self.root.mkdir()
        p = patch.object(lib, "path", lambda: Path(d.name) / "veri" / "library.sqlite3")
        p.start()
        self.addCleanup(p.stop)

    def write(self, name, text):
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        return f

    def ask(self, q, **k):
        return [Path(h["file"]).name for h in lib.search(q, **k)]

    def test_turkish_as_it_is_typed(self):
        self.write("a.txt", "IŞIKLIK GENİŞLİĞİ en az 1,50 m olmalıdır.")
        self.write("b.md", "Merdiven kolu genişlikleri konutlarda 120 cm.")
        lib.refresh([self.root])
        for q in ("ışıklık genişliği", "ISIKLIK", "ışıklığın genişliğini söyle", "isiklik"):
            self.assertEqual(self.ask(q)[0], "a.txt", q)
        self.assertEqual(self.ask("merdivenin genişliği kaç")[0], "b.md")
        self.assertEqual(self.ask("ne kaç mı"), [])                       # nothing but small words is not a question
        self.assertEqual(self.ask('" OR * NEAR('), [])                    # and no query language gets through
        self.assertEqual(self.ask("genişlik", name="b."), ["b.md"])

    def test_secrets_hidden_and_foreign_files_are_not_read(self):
        for name in ("Şifrelerim.txt", "recovery key.txt", ".gizli.txt", "node_modules/x.txt", "~$acik.docx", "resim.jpg"):
            self.write(name, "zemin etüdü")
        self.write("rapor.txt", "zemin etüdü")
        lib.refresh([self.root])
        self.assertEqual(self.ask("zemin etüdü"), ["rapor.txt"])

    def test_an_unplugged_drive_is_not_a_deleted_folder(self):
        self.write("rapor.txt", "zemin etüdü")
        lib.refresh([self.root])
        away = self.root.rename(self.root.with_name("cikarildi"))
        self.assertEqual(lib.refresh([self.root])["gone"], 0)
        self.assertEqual(self.ask("zemin"), ["rapor.txt"])
        away.rename(self.root)
        (self.root / "rapor.txt").unlink()
        self.assertEqual(lib.refresh([self.root])["gone"], 1)
        self.assertEqual(self.ask("zemin"), [])

    def test_stopping_half_way_forgets_nothing(self):
        for i in range(4):
            self.write(f"{i}.txt", f"kolon {i}")
        lib.refresh([self.root])
        stop = threading.Event()
        stop.set()
        self.assertEqual(lib.refresh([self.root], stop=stop)["gone"], 0)
        self.assertEqual(lib.status()["files"], 4)

    def test_unchanged_files_are_not_read_again(self):
        self.write("a.txt", "kiriş")
        lib.refresh([self.root])
        with patch.object(lib, "read", side_effect=AssertionError("read again")):
            self.assertEqual(lib.refresh([self.root]), {"read": 0, "kept": 1, "gone": 0, "bad": 0})

    def test_long_text_is_cut_at_sentences_and_nothing_is_lost(self):
        text = " ".join(f"Madde {i} böyle der." for i in range(400))
        pieces = list(lib._pieces(text))
        self.assertTrue(all(len(p) <= lib.PIECE for p in pieces))
        self.assertEqual(" ".join(pieces), text)

    def test_a_pdf_names_its_page(self):
        def page(n, text):
            body = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET"
            return (f"{n} 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 7 0 R>>>>/Contents {n + 1} 0 R>>endobj\n"
                    f"{n + 1} 0 obj<</Length {len(body)}>>stream\n{body}\nendstream endobj\n")
        parts = ["1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n", "2 0 obj<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>endobj\n",
                 page(3, "Genel hukumler"), page(5, "Otopark rampasi egimi en cok yuzde yirmi"), "7 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"]
        out, at = "%PDF-1.4\n", {}
        for part in parts:
            for obj in part.split("endobj\n")[:-1]:
                at[int(obj.split()[0])] = len(out)
                out += obj + "endobj\n"
        table = "".join(f"{at[i]:010} 00000 n \n" for i in range(1, 8))
        (self.root / "otopark.pdf").write_bytes((out + f"xref\n0 8\n0000000000 65535 f \n{table}trailer<</Size 8/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF").encode())
        self.assertEqual(lib.refresh([self.root])["bad"], 0)
        self.assertEqual([h["place"] for h in lib.search("rampa eğimi")], ["sayfa 2"])

    def test_a_zip_bomb_is_refused(self):
        import zipfile
        f = self.root / "bomba.docx"
        with patch("core.office_read.MOST_UNPACKED", 1000):
            with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("word/document.xml", "0" * 5000)
            self.assertEqual(lib.refresh([self.root])["bad"], 1)


if __name__ == "__main__":
    unittest.main()
