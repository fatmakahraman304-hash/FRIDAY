"""A file by its spoken name (core/places.py): the one whose whole name was said comes before one that has more in its name."""
import tempfile
import unittest
from pathlib import Path

from core import places


class Files(unittest.TestCase):
    def test_the_whole_name_wins(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("Kat Planı.pdf", "kat planı v2.pdf", "villa_final.dwg", "villa_final_son.dwg", "kesit A.pdf", "kesit B.pdf"):
                (Path(d) / n).write_text("x", encoding="utf-8")
            for said, want in (("kat planı pdf", "Kat Planı.pdf"), ("kat planı v2", "kat planı v2.pdf"), ("villa final dwg", "villa_final.dwg")):
                with self.subTest(said):
                    self.assertEqual(places.file(said, where=Path(d))[0], Path(d) / want)
            hit, more = places.file("kesit pdf", where=Path(d))
            self.assertIsNone(hit)
            self.assertEqual(sorted(p.name for p in more), ["kesit A.pdf", "kesit B.pdf"])


if __name__ == "__main__":
    unittest.main()
