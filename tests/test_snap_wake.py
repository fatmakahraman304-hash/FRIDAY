"""After "uyu" only a finger snap wakes FRIDAY: real ones do, typing and people talking beside her do not."""
import unittest
from pathlib import Path

import numpy as np

from core.snap_wake import SnapDetector
from core.trials import voice

SNAPS = np.load(Path(voice.__file__).with_name("snaps.npy")).astype(float) / 20000


def woken(sound, chunk=1024):
    ear, z = SnapDetector(16000), np.clip(sound, -32768, 32767).astype(np.int16)
    return [round(i / 16000, 2) for i in range(0, len(z), chunk) if ear.feed(z[i:i + chunk])]


def room(seconds, noise=20):
    return np.random.default_rng(5).normal(size=int(seconds * 16000)) * noise


class Snap(unittest.TestCase):
    def test_a_real_snap_wakes_her_near_or_far(self):
        for n, snap in enumerate(SNAPS):
            for loud in (20000, 8000, 3000):
                sound = room(3)
                sound[16000:16000 + len(snap)] += snap * loud
                at = woken(sound)
                self.assertEqual(len(at), 1, (n, loud, at))
                self.assertLess(at[0], 1.7, (n, loud))

    def test_however_the_sound_is_cut_up(self):
        sound = room(3)
        sound[16000:16000 + SNAPS.shape[1]] += SNAPS[0] * 9000
        for chunk in (100, 480, 1024, 5000):
            self.assertEqual(len(woken(sound, chunk)), 1, chunk)

    def test_typing_does_not(self):
        rng = np.random.default_rng(2)
        for loud in (2500, 8000, 20000):
            sound, t = room(20), 0.5
            while t < 19:
                at, key = int(t * 16000), rng.normal(size=1600) * np.exp(-np.arange(1600) / rng.uniform(60, 160))
                sound[at:at + 1600] += key / np.abs(key).max() * loud * rng.uniform(0.5, 1)
                t += rng.uniform(0.09, 0.3)
            self.assertEqual(woken(sound), [], loud)

    def test_talking_does_not(self):
        for pitch, seed in ((120, 9), (210, 1), (170, 4)):
            self.assertEqual(woken(room(12) + voice._speech(seed, pitch, 12.0, 16000) * 12000), [], pitch)

    def test_a_snap_in_the_middle_of_typing_is_not_one(self):
        """Among other knocks nobody can tell; she stays asleep rather than wake at every key."""
        sound = room(4)
        for k in range(12):
            key = np.random.default_rng(k).normal(size=1600) * np.exp(-np.arange(1600) / 90)
            sound[8000 + k * 3000:9600 + k * 3000] += key / np.abs(key).max() * 9000
        self.assertEqual(woken(sound), [])

    def test_in_a_meeting_it_takes_two(self):
        def twice(sound):
            ear, z = SnapDetector(16000, twice=True), np.clip(sound, -32768, 32767).astype(np.int16)
            return [round(i / 16000, 2) for i in range(0, len(z), 1024) if ear.feed(z[i:i + 1024])]
        for n, snap in enumerate(SNAPS):
            for apart, wakes in ((None, 0), (0.7, 1), (1.3, 1), (3.0, 0)):
                sound = room(6)
                sound[16000:16000 + len(snap)] += snap * 8000
                if apart:
                    at = int(16000 * (1 + apart))
                    sound[at:at + len(snap)] += snap * 8000
                self.assertEqual(len(twice(sound)), wakes, (n, apart))

    def test_a_long_noise_and_silence(self):
        self.assertEqual(woken(np.zeros(32000)), [])
        self.assertEqual(woken(np.sin(np.arange(48000) / 8) * 9000), [])
        self.assertEqual(woken(np.r_[np.zeros(16000), np.random.default_rng(1).normal(size=32000) * 4000]), [])


if __name__ == "__main__":
    unittest.main()
