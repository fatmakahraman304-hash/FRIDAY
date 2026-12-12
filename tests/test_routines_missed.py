"""A one-time spoken reminder that came due while the computer was off."""
import tempfile
import unittest
from pathlib import Path

from core.routines.engine import RoutineEngine


class Host:
    def __init__(self):
        self.said, self.is_ready = [], True

    def say(self, text):
        self.said.append(text)

    def prompt(self, text):
        self.said.append(text)

    def ready(self):
        return self.is_ready

    def idle_seconds(self):
        return 10_000.0

    def log(self, _text):
        pass


class MissedReminder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = [1_800_000_000.0]
        self.host = Host()
        self.eng = RoutineEngine(self.tmp / "r.json", self.host, clock=lambda: self.now[0],
                                 autostart=False, log=lambda *a: None)

    def once(self, in_seconds, kind="say"):
        return self.eng.add("ilaç", kind, text="İlacını al",
                            trigger={"type": "time", "rule": {"type": "once", "at_ts": self.now[0] + in_seconds}})

    def test_said_late_with_a_note_instead_of_vanishing(self):
        self.once(60)
        self.now[0] += 60 + 5 * 3600            # computer was off for five hours
        self.host.is_ready = False
        self.eng.tick()
        self.assertEqual(self.host.said, [])     # waits until FRIDAY can speak
        self.assertEqual(len(self.eng.list()), 1)
        self.host.is_ready = True
        self.eng.tick()
        self.assertEqual(len(self.host.said), 1)
        self.assertIn("Kaçırılan hatırlatma", self.host.said[0])
        self.assertIn("İlacını al", self.host.said[0])
        self.assertEqual(self.eng.list(), [])    # a one-off is done once it is said

    def test_on_time_is_unchanged_and_week_old_is_dropped(self):
        self.once(60)
        self.now[0] += 61
        self.eng.tick()
        self.assertEqual(self.host.said, ["İlacını al"])
        self.host.said.clear()
        self.once(60)
        self.now[0] += 60 + 8 * 24 * 3600
        self.eng.tick()
        self.assertEqual(self.host.said, [])
        self.assertEqual(self.eng.list(), [])


if __name__ == "__main__":
    unittest.main()
