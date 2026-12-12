"""core/audio_devices against a fake sounddevice: listing, resolving, testing."""
import sys
import types
import unittest

import numpy as np
from unittest.mock import patch

from core import audio_devices as ad


def _fake_sd(devices, apis, broken=()):
    sd = types.ModuleType("sounddevice")
    sd.query_devices = lambda: devices
    sd.query_hostapis = lambda: [{"name": a} for a in apis]
    played = {}

    class _Stream:
        def __init__(self, samplerate=16000, device=None, callback=None, **_k):
            if device in broken:
                raise OSError("Invalid sample rate")
            self.rate, self.cb = samplerate, callback

        def start(self):
            if self.cb:

                self.cb(np.full(1024, 3000, dtype="int16").tobytes(), 1024, None, None)
                self.cb(b"\0" * 2048, self.rate, None, None)   # plenty of frames
        def stop(self): pass
        def close(self): pass
        def write(self, data):
            import time
            time.sleep(len(data) / 2 / self.rate)
        def __enter__(self):
            self.start(); return self
        def __exit__(self, *a): return False

    sd.InputStream = sd.RawInputStream = sd.RawOutputStream = _Stream
    sd.play = lambda tone, samplerate, device: played.update(n=len(tone), device=device)
    sd.wait = lambda: None
    sd.played = played
    return sd


DEVICES = [
    {"name": "Microsoft Sound Mapper - Input", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0},
    {"name": "default", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 2},
    {"name": "surround51:CARD=PCH,DEV=0", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 6},
    {"name": "Logitech G Pro X Surround", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 2},
    {"name": "Headset (Default)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Broken Mic", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
    {"name": "", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
]


class AudioDevices(unittest.TestCase):
    def setUp(self):
        self.sd = _fake_sd(DEVICES, ["MME"], broken={5})
        self.enterContext(patch.dict(sys.modules, {"sounddevice": self.sd}))
        ad._probe_results.clear()
        ad._chosen_api.update(input=None, output=None)
        ad.configure(16000, 24000)

    def test_pseudo_names_only_match_aliases(self):
        for name in ("default", "sysdefault:CARD=PCH", "surround51:CARD=PCH,DEV=0",
                     "dmix", "Microsoft Sound Mapper - Output", "Primary Sound Driver"):
            self.assertTrue(ad._is_pseudo(name), name)
        for name in ("Logitech G Pro X Surround", "Headset (Default)", "Razer Surround Pro",
                     "Realtek HD Audio", "pulse"):
            self.assertFalse(ad._is_pseudo(name), name)

    def test_lists_real_openable_devices_once(self):
        with patch("platform.system", return_value="Windows"):
            inputs = ad.list_devices("input", refresh=True)
            outputs = ad.list_devices("output")
        self.assertEqual(inputs, ["Logitech G Pro X Surround", "Headset (Default)"])
        self.assertEqual(outputs, ["Logitech G Pro X Surround"])

    def test_resolve_exact_missing_and_default(self):
        with patch("platform.system", return_value="Windows"):
            self.assertIsNone(ad.resolve("", "input"))
            self.assertIsNone(ad.resolve(ad.DEFAULT_LABEL, "output"))
            self.assertEqual(ad.resolve("Headset (Default)", "input"), 4)
            self.assertIsNone(ad.resolve("Broken Mic", "input"))
            self.assertIsNone(ad.resolve("Unplugged USB thing", "input"))
            self.assertIsNone(ad.resolve("Logitech", "input"))      # short ≠ truncated
            # MME's 31-character cut of a long name still finds the device.
            self.assertEqual(ad.resolve("Logitech G Pro X Surround Sound Headset (USB)", "input"), 3)

    def test_measure_and_tone(self):
        with patch("platform.system", return_value="Windows"), patch("time.sleep"):
            got = ad.measure_input("Logitech G Pro X Surround", seconds=0.1)
            self.assertTrue(got["ok"])
            self.assertEqual(got["peak"], 3000)
            self.assertIn("çalışıyor", got["verdict"])
            tone = ad.play_tone("Logitech G Pro X Surround", seconds=0.1)
        self.assertTrue(tone["ok"])
        self.assertEqual(self.sd.played["device"], 3)
        self.assertEqual(self.sd.played["n"], 2400)

    def test_measure_reports_open_failure_without_raising(self):
        def boom(**_k):
            raise OSError("device busy")
        self.sd.RawInputStream = boom
        got = ad.measure_input("", seconds=0.1)
        self.assertFalse(got["ok"])
        self.assertIn("device busy", got["verdict"])

    def test_fake_output_sink_is_rejected(self):
        class Fast:
            def __init__(self, **_k): pass
            def start(self): pass
            def write(self, _d): pass        # swallows audio instantly
            def stop(self): pass
            def close(self): pass
        self.sd.RawOutputStream = Fast
        self.assertFalse(ad._transport_works(3, "output", ("x", "output")))


if __name__ == "__main__":
    unittest.main()
