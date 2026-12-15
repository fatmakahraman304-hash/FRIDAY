"""Settings → Hafıza shows, adds and forgets what FRIDAY remembers."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QLabel

app = QApplication.instance() or QApplication([])


class MemoryViewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        from memory import memory_manager as mm, continuity
        self.patches = [
            patch.object(mm, "MEMORY_PATH", root / "long_term.json"),
            patch.object(mm, "BACKUP_PATH", root / "long_term.json.bak"),
            patch.object(mm, "ARCHIVE_PATH", root / "long_term_archive.json"),
            patch.object(continuity, "data_dir", lambda: root),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        mm.remember("meslek", "mimar", "identity")
        mm.remember("tarayici", "Chrome", "preferences")
        continuity.record("user", "Gemini'de bir resim yap")

    def texts(self, view):
        return " ".join(l.text() for l in view.findChildren(QLabel))

    def test_shows_facts_by_category_and_conversation(self):
        from gui.memory_view import MemoryView
        v = MemoryView()
        t = self.texts(v)
        for word in ("KİMLİK", "meslek", "mimar", "TERCİHLER", "Chrome", "bir resim yap",
                     "2 kalıcı bilgi"):
            self.assertIn(word, t)

    def test_add_search_and_forget(self):
        from gui.memory_view import MemoryView
        from memory import memory_manager as mm
        v = MemoryView()
        v.add_key.setText("ofis adı")
        v.add_val.setText("Kahraman Mimarlık")
        v._add()
        self.assertIn("Kahraman Mimarlık", self.texts(v))
        v.search.setText("kahraman")
        self.assertNotIn("Chrome", self.texts(v))
        v._forget("notes", "ofis_adı")
        self.assertNotIn("ofis_adı", [r["key"] for r in mm.all_entries_for_ui()])


if __name__ == "__main__":
    unittest.main()
