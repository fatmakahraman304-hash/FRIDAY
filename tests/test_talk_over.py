"""Talking over FRIDAY: she stops for a person, and never for her own voice coming back from the speaker."""
import asyncio
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from core import echo
from core.echo import EchoGuard
from core.trials.voice import talk_over


class OwnVoice(unittest.TestCase):
    def test_her_own_echo_never_stops_her(self):
        for delay in (0.12, 0.3, 0.6):
            for loud in (0.03, 0.12, 0.5):
                self.assertEqual(talk_over(delay=delay, echo=loud), [], (delay, loud))

    def test_typing_beside_her_does_not_stop_her(self):
        """Fourteen of seventeen real rooms with somebody typing stopped her; an architect works while she talks."""
        for loud in (0.7, 1.5, 3.0):
            self.assertEqual(talk_over(typing_at=6.0, loud=loud), [], loud)

    def test_typing_does_not_hide_a_person(self):
        stops = [s for s in talk_over(typing_at=5.0, person_at=8.0, loud=1.5) if s > 8]
        self.assertTrue(stops and stops[0] < 10.0, stops)

    def test_a_microphone_that_turns_itself_up(self):
        for at in (4.0, 6.0, 9.0):                                # it used to stop her three times a second from then on
            self.assertLessEqual(len(talk_over(turned_up_at=at)), 1, at)

    def test_headphones_let_nothing_back(self):
        self.assertEqual(talk_over(quieter_until=99), [])

    def test_headphones_pulled_out_do_not_silence_her_for_good(self):
        guard, start, cut = EchoGuard(), 100.0, []
        self.assertEqual(talk_over(quieter_until=99, guard=guard, start=start), [])
        for n in range(5):                                       # five replies on the speaker, each one ending at its first stop
            guard.reset()
            start += 30
            cut.append(bool(talk_over(guard=guard, start=start, seconds=5)))
        self.assertFalse(cut[-1], cut)

    def test_a_sound_nothing_of_hers_explains(self):
        loud = np.full(1024, 9000, np.int16)
        self.assertTrue(EchoGuard().is_user_speech(loud, 16000, 0.5))      # she is not playing anything
        self.assertFalse(EchoGuard().is_user_speech(loud, 16000, 0.01))


class Person(unittest.TestCase):
    def test_a_person_stops_her_within_a_second(self):
        for loud in (1.0, 1.5, 3.0):
            stops = talk_over(person_at=8.0, loud=loud)
            self.assertTrue(stops and 8.0 < stops[0] < 9.0, (loud, stops))

    def test_with_headphones_too(self):
        stops = talk_over(person_at=8.0, quieter_until=99)
        self.assertTrue(stops and 8.0 < stops[0] < 9.0, stops)

    def test_in_a_later_reply(self):
        guard = EchoGuard()
        talk_over(guard=guard)
        guard.reset()
        stops = talk_over(person_at=2.0, loud=1.5, guard=guard, start=200.0)
        self.assertTrue(stops and 2.0 < stops[0] < 3.0, stops)


class KnownRoom(unittest.TestCase):
    """Measuring takes the first second and a half; what an earlier run learned lets the very first sentence be stopped."""

    def test_the_first_sentence_too(self):
        learned = EchoGuard()
        talk_over(guard=learned)
        fresh = EchoGuard()
        self.assertTrue(fresh.begin_with(json.loads(json.dumps(learned.room()))))
        soon = talk_over(person_at=1.0, loud=1.5, seconds=6, guard=fresh, start=500.0)
        cold = talk_over(person_at=1.0, loud=1.5, seconds=6)
        self.assertTrue(soon and 1.0 < soon[0] < 2.0 and soon[0] < cold[0], (soon, cold))
        again = EchoGuard()
        again.begin_with(learned.room())
        self.assertEqual(talk_over(seconds=6, guard=again, start=500.0), [])                   # and her own voice still does not stop her

    def test_only_where_and_as_loud_as_it_was(self):
        learned = EchoGuard()
        self.assertIsNone(learned.room())
        talk_over(guard=learned)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(echo, "_rooms_file", lambda: Path(tmp) / "oda.json"):
            self.assertFalse(echo.keep_room("mik|hoparlör", None, learned))
            self.assertTrue(echo.keep_room("mik|hoparlör", 40, learned))
            self.assertEqual(echo.known_room("mik|hoparlör", 43)["lag"], learned.room()["lag"])
            self.assertIsNone(echo.known_room("mik|hoparlör", 70))
            self.assertIsNone(echo.known_room("mik|kulaklık", 40))
            for n in range(9):
                echo.keep_room(f"oda{n}", 40, learned)
            self.assertEqual(len(echo._rooms()), 6)

    def test_nonsense_is_not_a_room(self):
        for odd in ({}, {"lag": 3, "gain": [0.1] * 19}, {"lag": 99, "gain": [0.1] * 20}, {"lag": 3, "gain": [float("nan")] * 20}, {"lag": 3, "gain": [0.0] * 20}, {"lag": "x", "gain": 5}):
            guard = EchoGuard()
            self.assertFalse(guard.begin_with(odd), odd)
            self.assertFalse(guard.calibrated)


class Microphone(unittest.TestCase):
    """main.py's microphone callback: softer at the first doubt, silent when certain, and no word of the person lost."""

    def run_blocks(self, answers, **state):
        from tests._main_import import load_main
        main = load_main()
        live = main.FridayLive.__new__(main.FridayLive)
        guard = mock.Mock(playing=True)
        guard.is_user_speech.return_value = True
        guard.cutting_in.side_effect = answers
        live.__dict__.update(dict(
            ui=mock.Mock(muted=False), _phone_active=False, _yield_voice=False, _ptt_enabled=False, _ptt_held=False, _awake=True,
            _speaking_lock=threading.Lock(), _is_speaking=True, _echo=guard, _duck_until=0.0, _tail_until=0.0, _turn_done_event=None,
            _interrupted=False, _mic_heartbeat=0.0, _snap_detector=None, _wake_detector=None), **state)
        live.interrupt = mock.Mock(side_effect=lambda: live.__dict__.update(_is_speaking=False))
        sent, opened = [], []
        live._queue_mic_audio = lambda q, item: sent.append(item["data"][0])

        class Stream:
            def __init__(self, callback=None, **k):
                opened.append(callback)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
            start = stop = close = lambda self: None

        async def go():
            live.out_queue = asyncio.Queue()
            task = asyncio.create_task(live._listen_audio())
            for _ in range(100):
                await asyncio.sleep(0.01)
                if opened:
                    break
            for n in range(len(answers)):
                opened[0](np.full((1024, 1), n, np.int16), 1024, None, None)
                await asyncio.sleep(0)
            await asyncio.sleep(0.02)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        with mock.patch.object(main.sd, "InputStream", Stream, create=True), \
                mock.patch.object(main.audio_devices, "resolve", return_value=None):
            asyncio.run(go())
        return live, sent

    def test_stops_and_hands_over_the_whole_beginning(self):
        live, sent = self.run_blocks(["", "", "", "maybe", "maybe", "yes"])
        live.interrupt.assert_called_once()
        self.assertEqual(sent, [0, 1, 2, 3, 4, 5])
        self.assertGreater(live._duck_until, time.monotonic())

    def test_talking_over_the_debate_room(self):
        """JARVIS or ULTRON is talking: he is softer at the first doubt, stops when it is certain, and the whole sentence is sent."""
        from core import debate
        room = mock.Mock(voice=mock.Mock(duck_until=0.0))
        with mock.patch.object(debate, "_on_screen", [room]), mock.patch.object(debate, "is_speaking", side_effect=[True] * 6 + [False]):
            _live, sent = self.run_blocks(["", "", "", "maybe", "maybe", "yes"], _is_speaking=False, _out_latency=0.1)
            room.cut_in.assert_called_once()
            self.assertEqual(sent, [0, 1, 2, 3, 4, 5])
            self.assertGreater(room.voice.duck_until, time.monotonic())
            room.cut_in.reset_mock()
            debate.is_speaking.side_effect = [True] * 20
            _live, sent = self.run_blocks([""] * 20, _is_speaking=False, _out_latency=0.1)
            room.cut_in.assert_not_called()
            self.assertEqual(sent, [])

    def test_her_echo_is_not_sent(self):
        live, sent = self.run_blocks([""] * 20)
        live.interrupt.assert_not_called()
        self.assertEqual((sent, live._duck_until), ([], 0.0))

    def test_a_doubt_only_lowers_her_voice(self):
        live, sent = self.run_blocks(["", "maybe", ""])
        live.interrupt.assert_not_called()
        self.assertEqual(sent, [])
        self.assertGreater(live._duck_until, time.monotonic())

    def test_an_instant_answer_after_her_last_word(self):
        live, sent = self.run_blocks(["", "maybe"], _is_speaking=False, _tail_until=time.monotonic() + 60)
        self.assertEqual(sent, [0, 1])
        self.assertEqual(live._tail_until, 0.0)


class SpeakerSide(unittest.TestCase):
    def test_the_guard_is_told_what_really_sounds(self):
        """At night she plays at 55%, and softer still while someone may be cutting in: that is what comes back."""
        from tests._main_import import load_main
        main = load_main()
        heard = []

        async def go():
            live = main.FridayLive.__new__(main.FridayLive)
            live.__dict__.update(
                ui=mock.Mock(), audio_in_queue=asyncio.Queue(), _turn_done_event=asyncio.Event(), _yield_voice=False,
                _interrupted=False, _playback_epoch=0, _play_cursor=0.0, _out_latency=0.05, _visemes=mock.Mock(),
                _echo=SimpleNamespace(note_output=lambda pcm, sr: heard.append((int(np.abs(pcm).max()), sr))),
                _voice_gain=0.5, _gain_checked=time.monotonic(), _engine=None, _duck_until=0.0)
            live.set_speaking = lambda v: None
            task = asyncio.create_task(live._play_audio())
            await live.audio_in_queue.put(np.full(2400, 10000, dtype=np.int16).tobytes())
            await asyncio.sleep(0.15)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        speaker = SimpleNamespace(latency=0.05, start=lambda: None, stop=lambda: None, close=lambda: None, abort=lambda: None,
                                  write=lambda data: None)
        with mock.patch.object(main.sd, "RawOutputStream", lambda **k: speaker, create=True), \
                mock.patch.object(main.audio_devices, "resolve", return_value=None):
            asyncio.run(go())
        self.assertEqual(heard, [(5000, main.RECEIVE_SAMPLE_RATE)])


if __name__ == "__main__":
    unittest.main()
