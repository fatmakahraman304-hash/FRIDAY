"""The Holo Masa's workshop: the strength sums agree with the textbook, Marks are kept and brought back, the files to make a thing from are whole."""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core import holo_engine as he, holo_shop as shop
from plugins import holo_desk as command

ROOT = Path(__file__).resolve().parent.parent


class Strength(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_sums_agree_with_the_textbook(self):
        got = subprocess.run(["node", str(ROOT / "tests" / "holo_strength.test.js")], capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "ok"), got.stderr)

    def test_the_page_may_read_its_workshop(self):
        from gui import holo_page
        for name in ("strength.js", "forge.js"):
            self.assertIn(holo_page.HOLO_ROOT / name, holo_page.PAGE)
            self.assertIn(f'src="{name}"', (holo_page.HOLO_ROOT / "index.html").read_text(encoding="utf-8"))


class Marks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        p = patch.object(he, "folder", lambda: self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_marks_of_a_ready_model_go_with_its_changed_copy(self):
        ref = he.ready("jet")["ref"]
        shop.mark(ref, "fabrika hali")
        part = he._drawings[ref]["plan"]["parts"][0]["name"]
        new = he.adjust(ref, part, scale=[1, 2, 1])["ref"]
        self.assertNotEqual(new, ref)
        self.assertEqual([(m["n"], m["now"], m["note"]) for m in shop.rows(new)], [(1, False, "fabrika hali")])
        self.assertEqual(shop.mark(new)["n"], 2)
        self.assertEqual(len(shop.rows(ref)), 1)
        back = shop.back(new, 1)
        self.assertEqual((back["did"], back["replaces"], back["plan"]), ("Mark 1 masada.", new, he.ready("jet")["plan"]))

    def test_what_is_not_there_is_said(self):
        ref = he.ready("jet")["ref"]
        with self.assertRaisesRegex(he.Nothing, "hiç Mark"):
            shop.back(ref, 3)
        for bad in ("", "../x", "indirilen"):
            with self.assertRaises((ValueError, he.Nothing)):
                shop.mark(bad)
            self.assertEqual(shop.rows(bad), [])

    def test_half_files_make_no_folder(self):
        stl = bytes(80) + struct.pack("<I", 1) + bytes(50)
        head = b'{"title":"../A","parts":[{"name":"a/b","mm":[1,2,3],"at":0,"size":134}]}'
        whole = struct.pack("<I", len(head)) + head + stl
        for bad in (b"", whole[:-1], whole[:20], struct.pack("<I", 2) + b"{}"):
            with self.assertRaises(ValueError):
                shop.produce(bad, self.tmp)
        self.assertEqual(list(self.tmp.iterdir()), [])
        out = Path(shop.produce(whole, self.tmp)["path"])
        self.assertEqual((out.parent, sorted(f.name for f in out.iterdir())), (self.tmp, ["01 a b.stl", "Üretim listesi.html"]))

    def test_a_trial_is_told_with_its_own_numbers(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "started"}
        self.assertTrue(command.run({"mode": "test", "kind": "drop", "height": 99999}, player).startswith("[started]"))
        order = player.holo_desk_command.call_args[0][0]
        self.assertEqual((order["kind"], order["height"]), ("drop", 1000))
        said = []
        with patch.object(command, "_told", lambda _p, t: said.append(t)), patch("threading.Thread", lambda target, args, **_k: Mock(start=lambda: target(*args))):
            order["report"]({"asked": "Raf", "tested": "En çok ≈ 80 kg taşır."})
        self.assertIn("≈ 80 kg", said[0])


if __name__ == "__main__":
    unittest.main()
