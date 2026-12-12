import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import desktop


class Tidy(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(desktop, "_get_desktop", lambda: self.dir))

    def test_organize_survives_a_locked_file(self):
        (self.dir / "desktop.ini").write_text("x")
        for n in ("a.pdf", "b.jpg", "locked.pdf"):
            (self.dir / n).write_text("x")
        real = shutil.move

        def move(src, dst):
            if src.endswith("locked.pdf"):
                raise PermissionError("in use")
            return real(src, dst)
        with patch("shutil.move", move):
            out = desktop.organize_desktop()
        self.assertIn("2 files moved", out)
        self.assertIn("in use", out)
        self.assertTrue((self.dir / "locked.pdf").exists())
        self.assertTrue((self.dir / "desktop.ini").exists())

    def test_clean_on_empty_desktop_leaves_no_folder(self):
        out = desktop.clean_desktop()
        self.assertIn("already clean", out)
        self.assertEqual(list(self.dir.iterdir()), [])
        (self.dir / "note.txt").write_text("x")
        self.assertIn("1 files archived", desktop.clean_desktop())


if __name__ == "__main__":
    unittest.main()
