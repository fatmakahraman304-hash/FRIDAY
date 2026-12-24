"""A reminder can be listed and taken back everywhere it waits: the window, the spoken copy, the other devices."""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from actions import reminder as r
from core import sync_hub
from core.routines import desktop
from core.routines.engine import RoutineEngine


class Cancel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.engine = RoutineEngine(self.dir / "r.json", SimpleNamespace(), log=lambda *_: None, autostart=False)
        self.jobs = []
        ok = lambda *a: self.jobs.append(a) or "ok"                                                  # noqa: E731
        for patch in (mock.patch.object(r, "_scripts_dir", lambda: self.dir), mock.patch.object(desktop, "_engine", self.engine), mock.patch.object(r, "_schedule_windows", ok),
                      mock.patch.object(r, "_schedule_linux", ok), mock.patch.object(r, "_schedule_mac", ok), mock.patch.object(r, "_mirror_to_cloud", lambda *_a: ""),
                      mock.patch.object(sync_hub, "settings", lambda: {"github_token": "t", "gist_id": "g"}), mock.patch.object(sync_hub, "_save_queues_locked", lambda *_a: None),
                      mock.patch.object(sync_hub, "_save_known", lambda: None), mock.patch.object(sync_hub, "_known", lambda: set()),
                      mock.patch.dict(sync_hub._state, {"reminders": [], "rem_new": []})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_once_in_the_list_and_gone_everywhere(self):
        said = r.reminder({"date": "yarın", "time": "akşam 8", "message": "Proje toplantısı"})
        self.assertIn("yarın 20:00 — Proje toplantısı", said)
        self.assertEqual(len(r.waiting()), 1)                       # the window, the spoken copy and the shared one are one reminder
        self.assertTrue(r.waiting()[0]["jobs"] and r.waiting()[0]["spoken"] and r.waiting()[0]["shared"])
        self.assertIn("İptal edildi: Proje toplantısı", r.reminder({"action": "cancel", "message": "toplantıyı"}))
        self.assertEqual((list(self.dir.glob("*.py")), [x for x in self.engine.list() if x.get("source", "").startswith("shared")]), ([], []))
        self.assertTrue(sync_hub._state["rem_new"][-1]["cancelled"])
        self.assertIn("yok", r.reminder({"action": "list"}))

    def test_removing_the_routine_takes_the_window_too(self):
        from actions.routines import routines
        r.reminder({"date": "yarın", "time": "09:00", "message": "ilaç"})
        self.assertIn("status=done", routines({"action": "remove", "name": "ilacı"}))
        self.assertEqual(r.waiting(), [])

    def test_when(self):
        now = datetime.now()
        for (day, clock), want in {("", "10 dakika sonra"): now + timedelta(minutes=10), ("yarın", "sabah 9"): (now + timedelta(days=1)).replace(hour=9, minute=0),
                                   ("", "yarın 14:30"): (now + timedelta(days=1)).replace(hour=14, minute=30)}.items():
            with self.subTest(clock):
                self.assertLess(abs((r._when(day, clock) - want).total_seconds()), 61)
        self.assertIsNone(r._when("cuma", ""))
        self.assertIsNone(r._when("", "bir ara"))
        self.assertIn("geçti", r.reminder({"date": "2020-01-01", "time": "09:00", "message": "x"}))
        self.assertEqual(self.jobs, [])

    def test_several_in_the_same_moment_all_stay(self):
        """A focus plan sets its rounds in one go; two of them fell on one id, and only the later one was left."""
        self.assertEqual(len({sync_hub.new_reminder_id() for _ in range(300)}), 300)
        for n in range(6):
            r.reminder({"date": "yarın", "time": f"1{n}:00", "message": f"tur {n}"})
        self.assertEqual(len(r.waiting()), 6)

    def test_which_one(self):
        for clock, text in (("14:30", "diş"), ("20:00", "fırın"), ("21:00", "fırın")):
            r.reminder({"date": "yarın", "time": clock, "message": text})
        self.assertIn("Hangisi?", r.reminder({"action": "cancel", "message": "fırını"}))
        self.assertIn("diş", r.reminder({"action": "cancel", "message": "iki buçuktakini"}))
        self.assertIn("bulamadım", r.reminder({"action": "cancel", "message": "sinema"}))
        self.assertIn("fırın", r.reminder({"action": "cancel", "message": "hepsini"}))
        self.assertEqual(r.waiting(), [])


if __name__ == "__main__":
    unittest.main()
