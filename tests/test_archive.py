"""Archives open under the names their writer gave, into a folder of their own, whole or not at all."""
import gzip
import io
import os
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import archive

SAMPLES = Path(archive.__file__).with_name("trials") / "samples.zip"
NAMES = ["Ödev çizimi/güney cephe ığ.txt", "Ödev çizimi/ŞANTİYE Üst.txt"]


def old_zip(path: Path, names: list, code: str) -> Path:
    """As Windows writes one: the names in DOS or Windows letters and no word about it."""
    with zipfile.ZipFile(path, "w") as z:
        for k, n in enumerate(names):
            z.writestr(zipfile.ZipInfo(f"{k:02d}" + "x" * (len(n.encode(code)) - 2)), f"içerik {k}")
    data = path.read_bytes()
    for k, n in enumerate(names):
        raw = n.encode(code)
        data = data.replace(b"%02d" % k + b"x" * (len(raw) - 2), raw)
    path.write_bytes(data)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def files(self, folder="ac"):
        root = self.tmp / folder
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())

    def refused(self, path, word):
        before = sorted(p.name for p in self.tmp.iterdir())
        with self.assertRaisesRegex(archive.ArchiveError, word):
            archive.unpack(path, self.tmp / "ac")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), before)

    def sample(self, name):
        with zipfile.ZipFile(SAMPLES) as z:
            z.extract(name, self.tmp)
        return self.tmp / name


class Names(Base):
    def test_turkish_names_of_old_zips(self):
        for code in ("cp857", "cp1254", "utf-8"):
            with self.subTest(code=code):
                p = old_zip(self.tmp / f"{code}.zip", NAMES, code)
                self.assertEqual([e.name for e in archive.entries(p)], NAMES)
                self.assertEqual(archive.unpack(p, self.tmp / code), 2)
                self.assertEqual(self.files(code), sorted(NAMES))
        with zipfile.ZipFile(self.tmp / "yeni.zip", "w") as z:
            z.writestr(NAMES[0], "x")
        self.assertEqual(archive.entries(self.tmp / "yeni.zip")[0].name, NAMES[0])

    def test_names_windows_cannot_hold(self):
        with zipfile.ZipFile(self.tmp / "a.zip", "w") as z:
            for n in ("a:b?.txt", "CON.txt", "son. /x ", "/kok.txt", "C:/surucu.txt", "Plan.txt", "plan.TXT", "__MACOSX/._x", ".DS_Store"):
                z.writestr(n, n)
        self.assertEqual(archive.unpack(self.tmp / "a.zip", self.tmp / "ac"), 7)
        self.assertEqual(self.files(), sorted(["a_b_.txt", "_CON.txt", "son/x", "kok.txt", "surucu.txt", "Plan.txt", "plan (2).TXT"]))
        self.assertEqual((self.tmp / "ac/plan (2).TXT").read_text(), "plan.TXT")

    def test_an_old_tar(self):
        with tarfile.open(self.tmp / "a.tar.gz", "w:gz", encoding="cp1254", format=tarfile.GNU_FORMAT) as t:
            info = tarfile.TarInfo(NAMES[0])
            info.size = 3
            t.addfile(info, io.BytesIO(b"abc"))
        archive.unpack(self.tmp / "a.tar.gz", self.tmp / "ac")
        self.assertEqual(self.files(), [NAMES[0]])


class Safe(Base):
    def test_nothing_lands_outside(self):
        with zipfile.ZipFile(self.tmp / "a.zip", "w") as z:
            z.writestr("iyi.txt", "x")
            z.writestr("../kacti.txt", "x")
        self.refused(self.tmp / "a.zip", "dışına")
        with tarfile.open(self.tmp / "b.tar", "w") as t:
            link = tarfile.TarInfo("disari")
            link.type, link.linkname = tarfile.SYMTYPE, ".."
            t.addfile(link)
            info = tarfile.TarInfo("disari/kacti.txt")
            info.size = 1
            t.addfile(info, io.BytesIO(b"x"))
        archive.unpack(self.tmp / "b.tar", self.tmp / "ac")             # the link is not made, so the file stays inside
        self.assertEqual(self.files(), ["disari/kacti.txt"])
        self.assertFalse((self.tmp / "kacti.txt").exists())

    def test_one_that_lies_about_its_size(self):
        with zipfile.ZipFile(self.tmp / "a.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("buyuk.bin", b"\0" * 5_000_000)
        with patch.object(archive, "MOST_BYTES", 1_000_000):
            self.refused(self.tmp / "a.zip", "yer yok")
        with gzip.open(self.tmp / "b.gz", "wb") as f:                  # says nothing of its size
            f.write(b"\0" * 5_000_000)
        with patch.object(archive, "MOST_BYTES", 1_000_000):
            self.refused(self.tmp / "b.gz", "çok daha büyük")

    def test_half_an_archive(self):
        with zipfile.ZipFile(self.tmp / "a.zip", "w") as z:
            for k in range(20):
                z.writestr(f"{k}.txt", "yazı" * 200)
        data = (self.tmp / "a.zip").read_bytes()
        (self.tmp / "yarim.zip").write_bytes(data[:len(data) // 2])
        self.refused(self.tmp / "yarim.zip", "yarım")
        broken = bytearray(data)
        broken[500:520] = b"#" * 20
        (self.tmp / "bozuk.zip").write_bytes(broken)
        self.refused(self.tmp / "bozuk.zip", "bozuk")                   # nineteen good files are not "extracted"

    def test_a_full_folder_is_left_alone(self):
        with zipfile.ZipFile(self.tmp / "a.zip", "w") as z:
            z.writestr("x", "yeni")
        (self.tmp / "ac").mkdir()
        (self.tmp / "ac/x").write_text("benim")
        with self.assertRaisesRegex(archive.ArchiveError, "dolu"):
            archive.unpack(self.tmp / "a.zip", self.tmp / "ac")
        self.assertEqual((self.tmp / "ac/x").read_text(), "benim")

    def test_one_packed_file(self):
        with gzip.open(self.tmp / "nokta bulutu.xyz.gz", "wb") as f:
            f.write(b"1 2 3")
        self.assertEqual(archive.unpack(self.tmp / "nokta bulutu.xyz.gz", self.tmp / "ac"), 1)
        self.assertEqual((self.tmp / "ac/nokta bulutu.xyz").read_bytes(), b"1 2 3")


class Locked(Base):
    def test_a_password(self):
        p = self.sample("parolali.zip")
        self.assertTrue(archive.entries(p)[-1].locked)
        with self.assertRaisesRegex(archive.NeedsPassword, "parolalı"):
            archive.unpack(p, self.tmp / "ac")
        with self.assertRaisesRegex(archive.NeedsPassword, "bu değil"):
            archive.unpack(p, self.tmp / "ac", "yanlış")
        self.assertEqual(archive.unpack(p, self.tmp / "ac", "1234"), 1)
        self.assertEqual((self.tmp / "ac/Ödev çizimi/güney cephe ığ.txt").read_text(encoding="utf-8"), "Işık şöyle\n")

    def test_a_program_that_turns_in_circles_is_stopped(self):
        """Found 2026-12-25: a damaged .rar kept the unpacker busy for five hours; FRIDAY would have waited half an hour."""
        import sys
        import time
        box = self.tmp / "dönen"
        box.mkdir()
        with patch.object(archive, "STILL", 1.5):
            start = time.monotonic()
            with self.assertRaisesRegex(archive.ArchiveError, "takılıp kaldı"):
                archive._ask([sys.executable, "-c", "while True: pass"], growing=box)
            self.assertLess(time.monotonic() - start, 20)
            slow = "import sys,time\nfor n in range(6):\n open(sys.argv[1]+'/'+str(n),'w').write('x'); time.sleep(.7)\nprint('bitti')"
            self.assertIn("bitti", archive._ask([sys.executable, "-c", slow, str(box)], growing=box))       # slow, but it goes on
        with self.assertRaisesRegex(archive.ArchiveError, "çok uzun sürdü"):
            archive._ask([sys.executable, "-c", "while True: pass"], 1)

    def test_with_another_program(self):
        p, q = self.sample("arsiv.7z"), self.sample("yenikilit.zip")
        found = archive.tool()
        if found and found[0] != "unrar":
            self.assertEqual([e.name for e in archive.entries(p) if not e.folder], [NAMES[0]])
            self.assertEqual(archive.unpack(p, self.tmp / "ac"), 1)
            self.assertEqual(self.files(), [NAMES[0]])
            if found[0] == "7z":
                with self.assertRaises(archive.NeedsPassword):
                    archive.unpack(q, self.tmp / "ac2", "yanlış")
                self.assertEqual(archive.unpack(q, self.tmp / "ac2", "1234"), 1)
        with patch.object(archive, "tool", lambda: None), self.assertRaisesRegex(archive.ArchiveError, "winget install"):
            archive.entries(p)

    def test_names_printed_in_the_letters_of_a_turkish_windows(self):
        """Windows' own tar prints them so; found on the owner's laptop, where there is no 7-Zip."""
        line = "-rw-rw-rw-  0 0      0          12 Dec 25 20:15 " + NAMES[0] + "\n"
        for code in ("cp1254", "cp857", "utf-8"):
            with self.subTest(code), patch.object(archive, "tool", lambda: ("tar", "tar")):
                said = archive._ask([sys.executable, "-c", f"import sys; sys.stdout.buffer.write(bytes.fromhex('{line.encode(code).hex()}'))"])
                self.assertEqual(said.splitlines()[0], line.rstrip())
                with patch.object(archive, "_ask", lambda *_a, **_k: said):
                    self.assertEqual([(e.name, e.size) for e in archive._listed(self.tmp / "a.7z", "")], [(NAMES[0], 12)])

    @unittest.skipUnless(os.name == "nt", "Windows'un kendi tar programı")
    def test_the_tar_of_this_windows(self):
        exe = Path(os.environ["SystemRoot"]) / "System32" / "tar.exe"
        name = next((n for n in (NAMES[0], "Ödev çizimi/güney cephe.txt") if n.encode("mbcs", "replace").decode("mbcs") == n), "")
        if not exe.is_file() or not name:
            self.skipTest("tar yok ya da bu Windows'un dilinde bu harfler yok")
        with zipfile.ZipFile(self.tmp / "a.zip", "w") as z:
            z.writestr(name, "içerik")
        with patch.object(archive, "tool", lambda: ("tar", str(exe))):
            self.assertEqual([e.name for e in archive._listed(self.tmp / "a.zip", "")], [name])


if __name__ == "__main__":
    unittest.main()
