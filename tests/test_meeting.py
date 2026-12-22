"""Meeting notes: only what was said, never over an unfinished one, and the spoken end reaches the user."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import meeting as m


class Notes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = patch.object(m, "_path", lambda: Path(d.name) / "t.json")
        p.start()
        self.addCleanup(p.stop)

    def test_a_quote_has_to_be_in_what_was_said(self):
        whole = "bu hafta sonu betonu dokuyoruz tamam mi"
        self.assertTrue(m._said("Betonu döküyoruz, tamam mı?", whole))
        self.assertFalse(m._said("betonu dökmüyoruz tamam", whole))
        self.assertFalse(m._said("tamam", whole))                          # one word proves nothing
        self.assertFalse(m._said("", whole))

    def test_unfinished_notes_are_not_written_over(self):
        self.assertTrue(m.begin("A"))
        m.heard("ilk cümle")
        self.assertFalse(m.begin("B"))
        self.assertEqual(m.load()["lines"][0][1], "ilk cümle")

    def test_secrets_said_aloud_are_not_kept(self):
        m.begin()
        m.heard("anahtar ghp_" + "a" * 36 + " bu")
        self.assertNotIn("ghp_aaaa", m.transcript(m.load()))

    def test_a_broken_answer_from_the_model(self):
        m.begin()
        m.heard("yarın kalıp sökülecek dedik")
        from core import gemini
        for bad in (None, [], "x"):
            with patch.object(gemini, "as_json", return_value=bad), self.assertRaises(RuntimeError):
                m.summarise(m.load())
        odd = {"title": None, "tasks": ["x", {"text": ""}, {"text": "Kalıp", "quote": "yarın kalıp sökülecek", "due": "yakında", "who": None}], "decisions": None}
        with patch.object(gemini, "as_json", return_value=odd):
            got = m.summarise(m.load())
        self.assertEqual([(t["text"], t["due"], t["who"]) for t in got["tasks"]], [("Kalıp", "", "")])
        self.assertIn("Kalıp", m.as_text(got))


if __name__ == "__main__":
    unittest.main()
