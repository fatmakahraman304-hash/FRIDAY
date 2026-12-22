"""592 Turkish utterances as speech gives them (no question marks, any word order), labelled by hand
(nihai Aşama 3). A question or a remark must never set off something that cannot be undone.

The lists were written before the code was tuned to them; niyet_tr_taze.tsv was read once, untouched, at 98.2%
(the older reader: 65.6% on niyet_tr, 39.6% on niyet_tr_sinav)."""
import unittest
from pathlib import Path

from core import intent

DATA = Path(__file__).parent / "data"
LISTS = ("niyet_tr", "niyet_tr_sinav", "niyet_tr_son", "niyet_tr_taze")


def rows(name):
    return [line.split("\t") for line in (DATA / f"{name}.tsv").read_text(encoding="utf-8").splitlines() if line]


class Corpus(unittest.TestCase):
    def test_at_least_98_percent(self):
        total = wrong = 0
        for name in LISTS:
            for want, text in rows(name):
                total += 1
                wrong += intent.kind(text) != want
        self.assertGreaterEqual(total, 300)
        self.assertGreaterEqual(1 - wrong / total, 0.98, f"{wrong}/{total}")

    def test_questions_never_start_anything(self):
        leaks = [t for n in LISTS for want, t in rows(n) if want in ("status", "how", "hypothetical")
                 for tool, args in (("file_manager", {"action": "delete"}), ("send_message", {"to": "x"}), ("open_app", {}))
                 if not intent.guard(tool, args, t)]
        self.assertEqual(leaks, [])

    def test_remarks_never_delete_or_send(self):
        for t in ("o dosyayı ben silmiştim", "Ayşe bana mesaj attı", "patron bugün projeyi iptal etti",
                  "Emre fotoğrafları göndermiş bana", "televizyonu kapattım ben"):
            with self.subTest(t):
                self.assertIn("NOT EXECUTED", intent.guard("file_manager", {"action": "delete"}, t))
                self.assertIn("NOT EXECUTED", intent.guard("send_message", {}, t))
                self.assertEqual(intent.guard("play_music", {}, t), "")        # harmless help is still allowed

    def test_a_yes_still_goes_through(self):
        for t in ("evet", "tamam", "olur", "evet sil", "tamam gönder", "aynen"):
            with self.subTest(t):
                self.assertEqual(intent.guard("send_message", {}, t), "")

    def test_orders_are_not_refused(self):
        refused = [t for n in LISTS for want, t in rows(n) if want == "task" and intent.guard("send_message", {}, t)]
        self.assertLessEqual(len(refused), 3, refused)


if __name__ == "__main__":
    unittest.main()
