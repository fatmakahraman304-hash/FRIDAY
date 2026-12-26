"""Tartışma Odası (core/debate.py, gui/debate_room.py, plugins/debate_room.py)."""
import os
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import debate


class FakeBrain(debate.Brain):
    def __init__(self, label, prefix, fail=False):
        self.prompts = []

        def fn(system, prompt):
            self.prompts.append((system, prompt))
            if fail:
                raise debate.BrainError("HTTP 429")
            return f"{prefix.upper()}: {prefix} cevabı {len(self.prompts)}. <think>gizli</think>"
        super().__init__(label, fn)


def run_room(room, action, *args, timeout=5):
    events = []
    done = threading.Event()

    def on(kind, data):
        events.append((kind, data))
        if kind == "idle":
            done.set()
    room.on_event = on
    getattr(room, action)(*args)
    assert done.wait(timeout), events
    return events


class Room(unittest.TestCase):
    def room(self, jfail=False):
        self.j, self.f = FakeBrain("kimi-k2.6", "jarvis", jfail), FakeBrain("gemini", "friday")
        return debate.DebateRoom(brains={debate.JARVIS: self.j, debate.FRIDAY: self.f},
                                 consensus_fn=lambda lines: 62)

    def test_round_both_speak_in_order_and_see_each_other(self):
        room = self.room()
        events = run_room(room, "say", "Evrende yalnız mıyız?")
        lines = [d for k, d in events if k == "line"]
        self.assertEqual([l["who"] for l in lines], ["siz", "jarvis", "friday"])
        self.assertEqual(lines[1]["model"], "kimi-k2.6")
        self.assertEqual(lines[1]["text"], "jarvis cevabı 1.")      # tag and <think> stripped
        self.assertIn("JARVIS: jarvis cevabı 1.", self.f.prompts[0][1])   # FRIDAY heard JARVIS
        self.assertIn("patron", self.f.prompts[0][0])
        self.assertIn(("consensus", {"value": 62}), events)
        self.assertEqual(room.stats()["turns"], 2)

    def test_addressed_speaker_goes_first(self):
        room = self.room()
        lines = [d["who"] for k, d in run_room(room, "say", "Friday, sen ne düşünüyorsun?") if k == "line"]
        self.assertEqual(lines, ["siz", "friday", "jarvis"])

    def test_continue_and_summary(self):
        room = self.room()
        run_room(room, "say", "Konu")
        whos = [d["who"] for k, d in run_room(room, "proceed") if k == "line"]
        self.assertEqual(whos, ["jarvis", "friday"])
        whos = [d["who"] for k, d in run_room(room, "summarize") if k == "line"]
        self.assertEqual(whos, ["özet"])

    def test_failing_brain_reports_and_other_still_answers(self):
        room = self.room(jfail=True)
        events = run_room(room, "say", "Merhaba")
        self.assertTrue(any(k == "error" and "JARVIS" in d["text"] for k, d in events))
        self.assertIn("friday", [d["who"] for k, d in events if k == "line"])

    def test_stop_cancels(self):
        room = self.room()
        room.stop()
        self.assertTrue(room._cancel.is_set())
        room.say("yeni soru")             # a new line clears the stop
        self.assertFalse(room._cancel.is_set())

    def test_clean_and_addressed(self):
        self.assertEqual(debate.clean("**FRIDAY:** Merhaba *patron*"), "Merhaba patron")
        self.assertEqual(debate.addressed("Jarvis ve Friday"), "jarvis")
        self.assertEqual(debate.addressed("bence"), "")

    def test_jarvis_falls_back_to_labelled_stand_in(self):
        from unittest import mock
        with mock.patch("core.nvidia_account.api_key", return_value=""), \
                mock.patch("core.brains.specs", return_value=[]):
            brain = debate.jarvis_brain()
        self.assertTrue(brain.stand_in)
        self.assertIn("yedek", brain.label)

    def test_jarvis_prefers_other_family_on_nvidia(self):
        from unittest import mock
        with mock.patch("core.nvidia_account.api_key", return_value="k"), \
                mock.patch("core.nvidia_account._get_models",
                           return_value=(["z-ai/glm-5.3", "moonshotai/kimi-k2.6"], "ok")):
            brain = debate.jarvis_brain()
        self.assertEqual(brain.label, "kimi-k2.6")
        self.assertFalse(brain.stand_in)


class Plugin(unittest.TestCase):
    class Player:
        def __init__(self):
            self.calls = []
            self.debate_open = False

        def debate(self, cmd, data=None):
            self.calls.append((cmd, data))

    def test_open_with_topic_starts_debate(self):
        from plugins import debate_room
        pl = self.Player()
        out = debate_room.run({"action": "open", "topic": "Yapay zekâ"}, player=pl)
        self.assertIn("açıldı", out)
        self.assertEqual([c for c, _ in pl.calls], ["open", "say"])

    def test_say_opens_room_if_needed_and_no_player(self):
        from plugins import debate_room
        pl = self.Player()
        debate_room.run({"action": "say", "text": "peki ya sen?"}, player=pl)
        self.assertEqual(pl.calls[-1], ("say", {"text": "peki ya sen?"}))
        self.assertIn("masaüstü", debate_room.run({}, player=None))
        self.assertIn("bilinmiyor", debate_room.run({"action": "uç"}, player=pl))


class Views(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_room_view_draws_events(self):
        from gui.debate_room import DebateRoomView
        room = debate.DebateRoom(brains={debate.JARVIS: FakeBrain("kimi", "jarvis"),
                                         debate.FRIDAY: FakeBrain("gemini", "friday")})
        v = DebateRoomView(room=room)
        v.resize(1280, 720)
        v._on_event("line", {"who": "jarvis", "text": "Kesin bilmiyoruz efendim.", "model": "kimi",
                             "stats": {"chars": 24, "tokens": 6, "turns": 1}})
        v._on_event("consensus", {"value": 40})
        v._on_event("thinking", {"who": "friday"})
        self.assertIn("Kesin bilmiyoruz", v.log.toPlainText())
        self.assertEqual(v.consensus, 40)
        self.assertFalse(v.grab().isNull())
        closed = []
        v.closed.connect(lambda: closed.append(1))
        v.close_view()
        self.assertEqual(closed, [1])

if __name__ == "__main__":
    unittest.main()


class MicGate(unittest.TestCase):
    def test_half_imported_module_does_not_raise_in_audio_callback(self):
        import sys
        import types
        import main
        real = sys.modules.get("core.debate")
        try:
            sys.modules["core.debate"] = types.ModuleType("core.debate")   # mid-import: no attributes yet
            self.assertFalse(main._debate_speaking())
            broken = types.ModuleType("core.debate")
            broken.is_speaking = lambda: 1 / 0
            sys.modules["core.debate"] = broken
            self.assertFalse(main._debate_speaking())
        finally:
            sys.modules["core.debate"] = real
        self.assertFalse(main._debate_speaking())
