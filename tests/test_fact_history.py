"""What used to be true, and Turkish questions over English notes."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from memory import continuity, fact_history, memory_manager as mm
from memory.recall_words import same_meaning


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for p in (mock.patch.object(mm, "MEMORY_PATH", self.dir / "long_term.json"),
                  mock.patch.object(mm, "BACKUP_PATH", self.dir / "long_term.json.bak"),
                  mock.patch.object(mm, "ARCHIVE_PATH", self.dir / "long_term_archive.json"),
                  mock.patch.object(continuity, "data_dir", lambda: self.dir), mock.patch.object(mm, "_log", lambda *_a: None)):
            p.start()
            self.addCleanup(p.stop)

    def past(self):
        return fact_history.load(self.dir / "long_term_history.json")


class TheOldValue(Case):
    def test_a_changed_fact_keeps_its_past_and_the_present_comes_first(self):
        mm.remember("city", "Izmir", "identity")
        mm.remember("city", "Ankara", "identity")
        out = mm.search_memory("hangi şehirde yaşıyorum")
        self.assertRegex(out, r"identity/city: Ankara \(önceden: Izmir, \d{4}-\d\d-\d\d tarihine kadar\)")
        self.assertNotIn("Izmir", mm.format_memory_for_prompt(mm.load_memory()))      # the prompt carries what is true now

    def test_it_is_found_by_what_it_used_to_be(self):
        mm.remember("villa", "two floors", "projects")
        mm.remember("villa", "three storeys and a cellar", "projects")
        self.assertIn("three storeys", mm.search_memory("two"))

    def test_the_same_value_again_is_no_change(self):
        mm.remember("city", "Izmir", "identity")
        mm.remember("city", "izmir", "identity")
        self.assertEqual(self.past(), {})

    def test_forgetting_forgets_the_past_too(self):
        mm.remember("door_code", "4471-KIRMIZI", "notes")
        mm.remember("door_code", "9920-MAVI", "notes")
        self.assertIn("4471-KIRMIZI", (self.dir / "long_term_history.json").read_text(encoding="utf-8"))
        mm.forget("door_code", "notes")
        for file in self.dir.glob("long_term*"):
            text = file.read_text(encoding="utf-8")
            self.assertNotIn("4471-KIRMIZI", text, file.name)
            self.assertNotIn("9920-MAVI", text, file.name)

    def test_forgotten_on_another_device_forgets_the_past_here(self):
        from core import sync_hub
        mm.remember("city", "Izmir", "identity")
        mm.remember("city", "Ankara", "identity")
        with mock.patch.object(sync_hub, "_log", lambda *_a: None, create=True):
            sync_hub._merge_local_memory({"identity": {}, "_deleted": {"identity/city": "2099-01-01T00:00:00Z"}})
        self.assertEqual(self.past(), {})

    def test_it_does_not_grow_without_end(self):
        for i in range(12):
            mm.remember("mood_colour", f"value {i}", "notes")
        self.assertEqual([e["value"] for e in self.past()["notes/mood_colour"]], [f"value {i}" for i in range(6, 11)])

    def test_kept_lists_have_no_past(self):
        mm.remember("teslim: ödev", "2027-01-05", "notes")
        mm.remember("teslim: ödev", "2027-01-09", "notes")
        self.assertEqual(self.past(), {})

    def test_a_broken_past_never_stops_the_memory(self):
        (self.dir / "long_term_history.json").write_text("{bozuk", encoding="utf-8")
        mm.remember("city", "Izmir", "identity")
        mm.remember("city", "Ankara", "identity")
        self.assertIn("Ankara", mm.search_memory("city"))
        real = mm._atomic_json
        with mock.patch.object(mm, "_atomic_json", side_effect=lambda p, d: (_ for _ in ()).throw(OSError("disk dolu"))
                               if "history" in str(p) else real(p, d)):
            mm.remember("city", "Bursa", "identity")
        self.assertEqual(mm.load_memory()["identity"]["city"]["value"], "Bursa")

    def test_the_settings_page_gets_it(self):
        mm.remember("city", "Izmir", "identity")
        mm.remember("city", "Ankara", "identity")
        row = next(r for r in mm.all_entries_for_ui() if r["key"] == "city")
        self.assertEqual(row["value"], "Ankara")
        self.assertIn("Izmir", row["before"])


class OneFactOneKey(Case):
    def test_another_name_for_the_same_fact_corrects_it(self):
        mm.remember("city", "Izmir", "identity")
        mm.remember("current_city", "Ankara", "identity")
        self.assertEqual({k: v["value"] for k, v in mm.load_memory()["identity"].items()}, {"city": "Ankara"})

    def test_two_old_names_do_not_get_a_third(self):
        old = {"identity": {"city": {"value": "Izmir", "updated": "2026-01-01T00:00:00Z"}, "current_city": {"value": "Ankara", "updated": "2026-05-01T00:00:00Z"}}}
        mm.save_memory({**mm.load_memory(), **old})
        mm.remember("my_city", "Bolu", "identity")
        self.assertEqual({k: v["value"] for k, v in mm.load_memory()["identity"].items()}, {"city": "Izmir", "current_city": "Bolu"})

    def test_different_facts_stay_apart(self):
        for key in ("sister_name", "sister_birthday", "new_address", "address", "work_address"):
            mm.remember(key, key, "notes")
        self.assertEqual(len(mm.load_memory()["notes"]), 5)

    def test_deleting_an_archived_fact_leaves_the_live_one(self):
        mm.remember("city", "Izmir", "notes")
        mm.ARCHIVE_PATH.write_text(json.dumps({"notes": {"current_city": {"value": "Van"}}}), encoding="utf-8")
        mm.forget("current_city", "notes")
        self.assertIn("city", mm.load_memory()["notes"])


class TurkishQuestions(unittest.TestCase):
    def test_measured_recall_does_not_fall_back(self):
        """2026-12-23: known 5/30 → 30/30, never seen 0/24 → 22/24 in the first three."""
        from tools import measure_recall as m
        top3 = lambda ranks: sum(1 <= r <= 3 for r in ranks.values())
        self.assertGreaterEqual(top3(m.measure()), 29)
        self.assertGreaterEqual(top3(m.measure(m.UNSEEN_FACTS, m.UNSEEN)), 21)

    def test_endings_are_recognised_and_strangers_are_not(self):
        self.assertIn("sister", same_meaning("kardesimin"))
        self.assertIn("color", same_meaning("rengi"))
        for word in ("acaba", "karar", "eski", "karanlik", "anlamadim", "satranc", "yasak", "babylon"):
            self.assertFalse(same_meaning(word), word)


if __name__ == "__main__":
    unittest.main()
