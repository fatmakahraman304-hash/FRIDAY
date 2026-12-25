"""The user's own folders and files by the words people use, and never losing what already stands in a file."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import places


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for name in ("Desktop/Teslim", "Documents/Villa Projesi/pafta", "Downloads"):
            (self.home / name).mkdir(parents=True)
        for patch in (mock.patch.object(Path, "home", lambda: self.home), mock.patch.object(places, "_windows", lambda _id: ""),
                      mock.patch.dict(os.environ, {v[2]: "" for v in places._KINDS.values()})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_words_for_a_folder(self):
        for said, want in {"masaüstü": "Desktop", "Masaüstüne": "Desktop", "belgeler": "Documents", "indirilenler klasörü": "Downloads", "masaüstü/Teslim": "Desktop/Teslim"}.items():
            with self.subTest(said):
                self.assertEqual(places.path(said), self.home / want)
        self.assertEqual(places.folder("villa projesi klasörü"), (self.home / "Documents/Villa Projesi", []))
        self.assertEqual(places.folder("olmayan"), (None, []))

    def test_a_file_by_its_name(self):
        for name in ("Documents/Villa Projesi/pafta/zemin kat planı.pdf", "Documents/kat planı eski.pdf", "Desktop/bütçe.xlsx"):
            (self.home / name).write_text("x", encoding="utf-8")
        self.assertEqual(places.file("butce")[0], self.home / "Desktop/bütçe.xlsx")
        hit, more = places.file("kat planı")
        self.assertIsNone(hit)                                    # two fit: the tool asks
        self.assertEqual(len(more), 2)
        self.assertEqual(places.file("zemin kat planı.pdf")[0].name, "zemin kat planı.pdf")

    def test_onedrive_moved_the_desktop(self):
        real = self.home / "OneDrive" / "Masaüstü"
        real.mkdir(parents=True)
        ids = {places._PROFILE: str(self.home), places._KINDS["desktop"][1]: str(real)}
        with mock.patch.object(places.platform, "system", lambda: "Windows"), mock.patch.object(places, "_windows", lambda i: ids.get(i, "")):
            self.assertEqual(places.known("desktop"), real)
            self.assertEqual(places.path("masaüstü/a.txt"), real / "a.txt")
        ids[places._PROFILE] = str(self.home / "baskasi")          # a trial's own home never reaches the user's real desktop
        with mock.patch.object(places.platform, "system", lambda: "Windows"), mock.patch.object(places, "_windows", lambda i: ids.get(i, "")):
            self.assertEqual(places.known("desktop"), self.home / "Desktop")

    def test_an_addition_keeps_the_files_own_letters(self):
        f = self.home / "eski.txt"
        f.write_bytes("çay, şeker".encode("cp1254"))
        places.add_text(f, "ığdır")
        self.assertEqual(f.read_bytes().decode("cp1254"), "çay, şeker\nığdır")
        places.add_text(f, "🙂")                                  # not in the old alphabet: the whole file becomes UTF-8
        self.assertEqual(f.read_text(encoding="utf-8"), "çay, şeker\nığdır\n🙂")
        f.write_bytes("bir\r\niki".encode("utf-16"))
        places.add_text(f, "üç")
        self.assertEqual(f.read_bytes().decode("utf-16"), "bir\r\niki\r\nüç")

    def test_words_are_not_written_into_a_drawing(self):
        from actions import file_controller as fc
        f = self.home / "Desktop/plan.docx"
        f.write_bytes(b"PK\x03\x04")
        with mock.patch.object(fc, "_is_safe_path", lambda _p: True):
            self.assertIn("düz yazı dosyası değil", fc.write_file(str(f), "", "not", append=True))
        self.assertEqual(f.read_bytes(), b"PK\x03\x04")


class Code(unittest.TestCase):
    """actions/code_helper.py: what was there is not lost."""
    def setUp(self):
        from actions import code_helper as ch
        from core import undo
        self.ch, tmp = ch, tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.said = "print('yeni')"
        model = mock.Mock(generate_content=lambda _c: mock.Mock(text=self.said))
        for patch in (mock.patch.object(ch, "_get_gemini", lambda *_a: model), mock.patch.object(ch, "DESKTOP", self.dir), mock.patch.object(undo, "_store", lambda: self.dir / "kopya")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_second_program_does_not_replace_the_first(self):
        for want in ("hesap_makinesi.py", "hesap_makinesi_2.py"):
            self.assertIn(want, self.ch.code_helper({"action": "write", "description": "bana bir hesap makinesi yaz"}))
            self.assertTrue((self.dir / want).is_file())

    def test_an_empty_or_half_answer_never_replaces_a_file(self):
        f = self.dir / "uzun.py"
        f.write_text("x = 1\n" * 20000, encoding="utf-8")
        self.assertIn("dokunmadım", self.ch.code_helper({"action": "optimize", "file_path": str(f)}))
        self.assertIn("dokunmadım", self.ch.code_helper({"action": "edit", "file_path": str(f), "description": "y ekle"}))
        f.write_text("x = 1\n", encoding="utf-8")
        self.said = ""
        self.assertIn("not changed", self.ch.code_helper({"action": "edit", "file_path": str(f), "description": "y ekle"}))
        self.assertEqual(f.read_text(encoding="utf-8"), "x = 1\n")
        self.said = "x = 2"
        self.assertIn("geri al", self.ch.code_helper({"action": "edit", "file_path": str(f), "description": "2 yap"}))


class AsItIsAskedFor(unittest.TestCase):
    """25.12.2026: "villa projesindeki zemin kat planını" found nothing, although the file stood in the folder "Villa Projesi"."""

    def test_folder_ending_and_newest(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for i, f in enumerate(("Villa Projesi/zemin kat planı.pdf", "Villa Projesi/1. kat planı.pdf", "Villa Projesi/A-A kesiti.pdf", "Kafe/zemin kat planı.pdf", "Kafe/render_son.png", "Okul/2027_Bahar/Yapı Fiziği ödevi.docx", "fatura-ocak.pdf",
                                   "CV Türkçe.docx", "sözleşme taslağı v2.docx", "sözleşme taslağı.docx")):
                p = home / f
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x", encoding="utf-8")
                os.utime(p, (1e9 + (900 if "v2" in f else i),) * 2)
            with mock.patch.object(places, "_bases", lambda: [home]):
                for said, want in {"villa projesindeki zemin kat planını": "Villa Projesi/zemin kat planı.pdf", "kafenin zemin kat planı": "Kafe/zemin kat planı.pdf", "birinci kat planı": "Villa Projesi/1. kat planı.pdf",
                                   "yapı fiziği ödevimi": "Okul/2027_Bahar/Yapı Fiziği ödevi.docx", "ocak faturasını": "fatura-ocak.pdf", "cv'mi": "CV Türkçe.docx", "sözleşmenin son hali": "sözleşme taslağı v2.docx",
                                   "kafe render'ı": "Kafe/render_son.png", "villanın kesitini": "Villa Projesi/A-A kesiti.pdf"}.items():
                    with self.subTest(said):
                        self.assertEqual(places.file(said), (home / want, []))
                self.assertEqual(len(places.file("zemin kat planını")[1]), 2)                        # two of them: asked
                for said in ("tatil fotoğrafı", "dosya", "villa"):
                    with self.subTest(said):
                        self.assertEqual(places.file(said), (None, []))


if __name__ == "__main__":
    unittest.main()
