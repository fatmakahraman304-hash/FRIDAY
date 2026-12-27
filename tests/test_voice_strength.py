"""A quiet microphone is raised and a good one left alone; a sentence outlives a broken line; the user's own names are written as he says."""
import unittest
import unittest.mock
from unittest.mock import patch

import numpy as np

from core import mic_tone, my_words
from core.last_words import LastWords

RATE, BLOCK = 16000, 1024


def speech(level, seconds, noise=8.0, seed=1):
    """Syllables over a room."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    beat = np.clip(np.sin(2 * np.pi * 2.2 * t) + 0.4, 0, 1) * (np.sin(2 * np.pi * 0.31 * t) > -0.6)
    x = level * 1.8 * beat * (np.sin(2 * np.pi * 170 * t) + 0.5 * np.sin(2 * np.pi * 510 * t)) + noise * rng.standard_normal(n)
    x = np.clip(x, -32768, 32767).astype(np.int16)
    return [x[i:i + BLOCK].tobytes() for i in range(0, n - BLOCK, BLOCK)]


def loud(blocks):
    return max(float(np.sqrt((np.frombuffer(b, np.int16).astype(float) ** 2).mean())) for b in blocks)


class Tone(unittest.TestCase):
    def test_quiet_speech_comes_up_and_a_good_one_stays_untouched(self):
        t = mic_tone.Tone()
        out = [t.apply(b) for b in speech(250, 25)]
        self.assertGreater(t.gain, 3)
        self.assertGreater(loud(out[-60:]), 3 * loud(speech(250, 4)))
        self.assertIn("kısık", t.line())
        self.assertTrue(t.changed)
        good, blocks = mic_tone.Tone(), speech(2500, 25)
        self.assertEqual([good.apply(b) for b in blocks], blocks)
        self.assertEqual(good.line(), "Mikrofonun sesi iyi geliyor.")

    def test_a_room_without_speech_is_not_turned_up(self):
        rng = np.random.default_rng(3)
        t = mic_tone.Tone()
        for _ in range(500):
            t.apply((120 * rng.standard_normal(BLOCK)).astype(np.int16).tobytes())
        self.assertEqual((t.gain, t.line()), (1.0, ""))

    def test_a_shout_in_a_quiet_voice_is_not_broken(self):
        t = mic_tone.Tone(8)
        big = (28000 * np.sin(np.arange(BLOCK) / 9)).astype(np.int16).tobytes()
        self.assertLess(np.abs(np.frombuffer(t.apply(big), np.int16).astype(int)).max(), 32000)
        self.assertEqual(t.apply(b""), b"")


class Words(unittest.TestCase):
    def test_the_unanswered_sentence_is_said_once_more(self):
        w, quiet, voice = LastWords(), bytes(2 * BLOCK), b"\x01\x02" * BLOCK
        now = 0.0
        for speaking, n in ((False, 20), (True, 15), (False, 3)):
            for _ in range(n):
                now += BLOCK / RATE
                w.sent(voice if speaking else quiet, speaking, now)
        got = w.take(now + 2)
        self.assertEqual(sum(b == voice for b in got), 15)
        self.assertTrue(5 <= len(got) - 15 <= 12)                       # a moment before it and its end
        self.assertEqual(w.take(now + 2), [])                            # once

    def test_answered_old_or_a_cough_is_not(self):
        for speaking, after, answered in ((15, 60, False), (3, 1, False), (15, 1, True)):
            w, now = LastWords(), 0.0
            for _ in range(speaking):
                now += BLOCK / RATE
                w.sent(b"\x01\x02" * BLOCK, True, now)
            if answered:
                w.answered()
            with self.subTest(speaking=speaking, after=after, answered=answered):
                self.assertEqual(w.take(now + after), [])

    def test_it_stays_short(self):
        w = LastWords()
        for i in range(1000):
            w.sent(bytes(2 * BLOCK), True, i * BLOCK / RATE)
        self.assertLess(len(w.take(1000 * BLOCK / RATE)) * BLOCK / RATE, 15)


class Line(unittest.TestCase):
    def test_the_wait_ends_when_the_internet_is_back(self):
        import asyncio
        import time

        from core.trials.deep import _session
        _main, live = _session()
        tried = []

        async def door(*_a):
            tried.append(1)
            if len(tried) < 3:
                raise OSError("no route")
            return None, unittest.mock.Mock()

        async def nap(s, real=asyncio.sleep):
            await real(min(s, 0.01))
        begin = time.monotonic()
        with patch("asyncio.open_connection", door), patch("asyncio.sleep", nap):
            asyncio.run(live._wait_for_line(60))
        self.assertEqual(len(tried), 3)
        self.assertLess(time.monotonic() - begin, 5)


class Names(unittest.TestCase):
    def setUp(self):
        self.kept = {}
        for name, new in (("get_plugin_setting", lambda ns, k, d=None: self.kept.get((ns, k), d)), ("save_plugin_config", lambda ns, v: self.kept.update({(ns, k): x for k, x in v.items()}))):
            p = patch(f"memory.config_manager.{name}", new)
            p.start()
            self.addCleanup(p.stop)

    def test_taught_corrected_and_forgotten(self):
        self.assertEqual(my_words.teach("Saklıkent", "sıklıkent"), "")
        self.assertEqual(my_words.teach("Nurol Bey"), "")
        self.assertEqual(my_words.fix("Sıklıkent'e gidelim, SIKLIKENT projesini aç"), "Saklıkent'e gidelim, Saklıkent projesini aç")
        self.assertEqual(my_words.fix("sıklıkente bak"), "Saklıkente bak")
        self.assertEqual(my_words.fix("sıklıkentsel dönüşüm"), "sıklıkentsel dönüşüm")           # another word that only begins like it
        self.assertIn("Saklıkent (it often sounds", my_words.prompt_block())
        self.assertIn("kısa", my_words.teach("Eve", "ev"))
        self.assertIn("cümle", my_words.teach("bu çok uzun bir cümle oldu yani"))
        self.assertEqual(my_words.teach("Saklıkent Evleri", "sıklıkent"), "")
        self.assertEqual(my_words.fix("sıklıkent"), "Saklıkent Evleri")                          # one wrong hearing, one word
        self.assertEqual(my_words.forget("saklıkent evleri"), "Saklıkent Evleri")
        self.assertEqual(my_words.words(), ["Saklıkent", "Nurol Bey"])

    def test_the_listening_model_expects_them(self):
        from core import gemini
        my_words.teach("Saklıkent")
        words = gemini.ears("models/gemini-4-live").custom_vocabulary
        self.assertEqual((words[0], "metrekare" in words), ("Saklıkent", True))


if __name__ == "__main__":
    unittest.main()
