"""A deleted file comes back when the user says "geri al": out of the bin itself, to where it was, over nothing."""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import trash, undo


def record(version: int, path: str, when: int) -> bytes:
    text = path.encode("utf-16-le") + b"\0\0"
    head = struct.pack("<qqq", version, 5, when)
    return head + text.ljust(520, b"\0") if version == 1 else head + struct.pack("<i", len(path) + 1) + text


class WindowsBin(unittest.TestCase):
    """The bin of Windows is two files beside each other; built here by hand, so this is tried on every system."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.mine, self.others = self.dir / "bin" / "S-1-5-21-1", self.dir / "bin" / "S-1-5-18"
        self.mine.mkdir(parents=True)
        self.others.mkdir()
        self.at = self.dir / "Desktop" / "plan.pdf"
        self.at.parent.mkdir()
        for name, value in (("_windows_bins", lambda _p: [self.others, self.mine]), ("_in_desktop_bin", None)):
            patch = mock.patch.object(trash, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(trash.sys, "platform", "win32")
        patch.start()
        self.addCleanup(patch.stop)

    def bin(self, code: str, version: int, path, when: int, text: str):
        (self.mine / f"$I{code}.pdf").write_bytes(record(version, str(path), when))
        (self.mine / f"$R{code}.pdf").write_text(text, encoding="utf-8")

    def test_the_newest_from_that_place(self):
        self.bin("AAAAAA", 1, self.at, 100, "eski")
        self.bin("BBBBBB", 2, self.at, 300, "yeni")
        self.bin("CCCCCC", 2, self.at.with_name("başka.pdf"), 900, "başka")
        (self.mine / "$IDDDDDD.pdf").write_bytes(b"bozuk")
        (self.mine / "$IEEEEEE.pdf").write_bytes(record(2, str(self.at), 999))              # its file is gone
        self.assertEqual(trash.restore(self.at), self.at)
        self.assertEqual(self.at.read_text(encoding="utf-8"), "yeni")
        self.assertFalse((self.mine / "$IBBBBBB.pdf").exists())
        self.assertTrue((self.mine / "$RAAAAAA.pdf").exists())

    def test_nothing_is_written_over(self):
        self.bin("AAAAAA", 2, self.at, 100, "silinen")
        self.at.write_text("yenisi", encoding="utf-8")
        back = trash.restore(self.at)
        self.assertEqual((back.name, back.read_text(encoding="utf-8"), self.at.read_text(encoding="utf-8")), ("plan (2).pdf", "silinen", "yenisi"))

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "bağlantı kurmak Windows'ta yönetici ister")
    def test_a_folder_known_by_two_names(self):
        """The bin wrote the long name, FRIDAY had called it by the short one (C:\\Users\\RUNNER~1)."""
        short = self.dir / "KISA~1"
        short.symlink_to(self.at.parent, target_is_directory=True)
        self.bin("AAAAAA", 2, self.at.parent.resolve() / self.at.name, 100, "a")
        self.assertTrue(trash.restore(short / self.at.name).exists())

    def test_an_emptied_bin_is_said(self):
        with self.assertRaisesRegex(trash.NotInBin, "boşaltılmış"):
            trash.restore(self.at)

    def test_undo_says_which_and_survives_a_restart(self):
        with mock.patch.object(undo, "STORE", self.dir / "store"), mock.patch.object(undo, "_stack", []), mock.patch.object(undo, "_loaded", True):
            self.bin("AAAAAA", 2, self.at, 100, "a")
            undo.push_trash("deleted plan.pdf", [self.at])
            with undo._lock:
                undo._stack.clear()
                undo._loaded = False
                undo._load()
            self.assertIn("plan.pdf", undo.undo_last())
            self.assertTrue(self.at.exists())
            undo.push_trash("deleted plan.pdf", [self.at.with_name("yok.pdf")])
            self.assertTrue(undo.undo_last().startswith("Could not undo"))


@unittest.skipUnless(sys.platform == "win32", "Windows'un kendi geri dönüşüm kutusu")
class RealWindowsBin(unittest.TestCase):
    def test_deleted_and_brought_back(self):
        import shutil

        import send2trash
        home = Path(tempfile.mkdtemp(dir=Path.home()))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        file = home / "şantiye notu.txt"
        file.write_text("beton yarın", encoding="utf-8")
        send2trash.send2trash(str(file))
        self.assertFalse(file.exists())
        self.assertEqual(trash.restore(file), file)
        self.assertEqual(file.read_text(encoding="utf-8"), "beton yarın")


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux'un kendi çöp kutusu")
class RealBin(unittest.TestCase):
    def test_deleted_and_brought_back(self):
        import send2trash
        home = Path(tempfile.mkdtemp(dir=Path.home()))
        self.addCleanup(__import__("shutil").rmtree, home, ignore_errors=True)
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(home / "data")}):
            import importlib

            import send2trash.plat_other as plat
            importlib.reload(plat)
            self.addCleanup(importlib.reload, plat)
            file = home / "şantiye notu.txt"
            file.write_text("beton yarın", encoding="utf-8")
            plat.send2trash(str(file))
            self.assertFalse(file.exists())
            self.assertEqual(trash.restore(file), file)
            self.assertEqual(file.read_text(encoding="utf-8"), "beton yarın")
        self.assertTrue(send2trash)


if __name__ == "__main__":
    unittest.main()
