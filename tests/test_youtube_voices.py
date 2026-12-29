"""The voices of the films: who gets which, what Google is sent, the library, the engine on this computer, the sound of a place."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from core import tts_gemini as tg, youtube_film as yf, youtube_sound as snd, youtube_voices as yv
from memory import config_manager as cm
from plugins import youtube_studio as ys

WORKER = '''import json, sys, wave
from pathlib import Path
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
print("bir uyarı"); print(json.dumps({"hazir": True}), flush=True)
for row in sys.stdin:
    a = json.loads(row)
    if a["text"] == "dur": break
    if a["text"] == "olmaz": print(json.dumps({"n": a["n"], "hata": "okunamadı"}), flush=True); continue
    f = out / f"{a['n']}.wav"
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b"\\x00\\x20\\x00\\xe0" * 22050)
    print(json.dumps({"n": a["n"], "file": str(f)}), flush=True)
'''


class Casting(unittest.TestCase):
    def film(self, *kinds):
        return yf.fit({"cast": [{"id": f"k{i}", "kind": k, **more} for i, (k, more) in enumerate(kinds)]}, "cizgi_film")

    def test_every_character_has_another_voice(self):
        narrator, parts = yv.assign(self.film(*[("fox", {})] * 5), "Puck")
        used = [narrator["voice"], *(p["voice"] for p in parts.values())]
        self.assertEqual(len(set(used)), 6)
        self.assertTrue(set(used) <= set(yv.GEMINI))
        with mock.patch.object(yv, "local_ready", lambda: True):
            narrator, parts = yv.assign(self.film(("bear", {}), ("girl", {}), ("robot", {})), "Sulafat", local=True)
        self.assertEqual(narrator["voice"], "yerel-F1")
        self.assertEqual([p["voice"][:7] for p in parts.values()], ["yerel-M", "yerel-F", "yerel-M"])
        self.assertTrue(parts["k2"]["robot"])

    def test_the_scripts_choice_counts_and_an_unknown_voice_does_not(self):
        film = self.film(("fox", {"voice": "gacrux"}), ("cat", {"voice": "Morgan Freeman"}))
        self.assertEqual(film["cast"][0]["voice"], "Gacrux")
        self.assertNotIn("voice", film["cast"][1])
        self.assertEqual(yv.assign(film)[1]["k0"]["voice"], "Gacrux")
        self.assertEqual((yv.known("jarvis"), yv.known("FRIDAY"), yv.known(""), yv.known("yok")), ("Charon", "Aoede", "", ""))

    def test_friday_herself_keeps_her_voice(self):
        self.assertEqual(cm.AVAILABLE_VOICES, ["Aoede", "Charon"])
        self.assertEqual(len(tg.VOICES), 3)
        self.assertEqual(len(yv.GEMINI), 30)

    def test_tags_are_said_but_not_shown(self):
        line = yf.fit({"cast": [{"id": "a", "kind": "fox"}], "scenes": [{"kind": "stage", "lines": [{"who": "a", "text": "<laugh> Yakaladım seni! <script>x", "how": 'loud"} <b>happy', "act": "cheer", "mood": "happy"}]}]}, "cizgi_film")["scenes"][0]["lines"][0]
        self.assertEqual(line["text"], "Yakaladım seni! x")
        self.assertEqual(line["say"], "<laugh> Yakaladım seni! x")
        self.assertEqual((line["how"], line["act"], line["mood"]), ("loud b happy", "cheer", "happy"))

    def test_what_google_is_sent(self):
        import base64
        sent = []

        def post(url, json, headers, timeout):
            sent.append((url, json, headers))
            return mock.Mock(status_code=200, content=__import__("json").dumps({"output_audio": {"data": base64.b64encode(b"\x00\x20" * 24000).decode(), "mime_type": "audio/l16;rate=24000"}}).encode())
        with mock.patch.object(tg, "_decode_audio", lambda _d: b"\x00\x20" * 24000):
            x = yv.gemini_line("gizli", tg.MODELS[0], "Merhaba", "Puck", "whispering", post)
        self.assertEqual(len(x), 24000)
        body = sent[0][1]
        self.assertEqual(body["generation_config"], {"speech_config": [{"voice": "Puck"}]})
        self.assertEqual(body["input"][0]["content"][0], {"type": "text", "text": "Merhaba", "annotations": [{"type": "speech_metadata", "style": "whispering"}]})
        self.assertNotIn("gizli", json.dumps(body))
        with self.assertRaisesRegex(RuntimeError, "429"):
            yv.gemini_line("k", tg.MODELS[0], "a", "Puck", "", lambda *_a, **_k: mock.Mock(status_code=429))

    def test_the_library(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(yv, "_library_file", lambda: Path(d) / "s.json"):
            pages = [{"voices": [{"id": "tr-elif", "display_name": "Elif", "gender": "female", "description": "Warm storyteller"}, {"id": "../kötü"}, {"id": "Puck"}], "next_page_token": "2"}, {"voices": [{"id": "tr-can", "gender": "male"}]}]
            get = lambda *_a, **_k: mock.Mock(status_code=200, json=lambda: pages.pop(0))                             # noqa: E731
            self.assertEqual(yv.refresh("k", get), 2)
            self.assertEqual(yv.known("TR-ELIF"), "tr-elif")
            self.assertIn("Elif", yv.label("tr-elif"))
            self.assertIn("tr-elif", yv.for_the_writer())
            self.assertEqual(yv.refresh("k", lambda *_a, **_k: 1 / 0), 2)                                               # read this week already


class OnThisComputer(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / "w.py").write_text(WORKER, "utf-8")
        for name, to in (("local_dir", lambda: self.d), ("_python", lambda _f: Path(sys.executable)), ("WORKER", self.d / "w.py")):
            p = mock.patch.object(yv, name, to)
            p.start()
            self.addCleanup(p.stop)

    def test_it_speaks_says_what_is_wrong_and_ends(self):
        with yv.Local(30) as engine:
            x, rate = engine.say("Merhaba şükrü", "yerel-F1")
            self.assertEqual((rate, len(x)), (44100, 44100))
            self.assertAlmostEqual(len(snd.character(x, yv.spec("yerel-F1"), rate)) / snd.RATE, 1.0, places=2)
            with self.assertRaisesRegex(RuntimeError, "okunamadı"):
                engine.say("olmaz", "yerel-F1")
            engine.say("yine", "yerel-M1")
            with self.assertRaises(RuntimeError):
                engine.say("dur", "yerel-F1")
        self.assertEqual(list((self.d / "cikti").glob("*.wav")), [])

    def test_ready_only_after_it_spoke(self):
        ran = []
        ok, why = yv.install_local(run=lambda cmd, **_k: ran.append(cmd) or mock.Mock(returncode=0))
        self.assertTrue(ok, why)
        self.assertTrue(yv.local_ready())
        self.assertIn(yv.PACKAGE, ran[1])
        ok, why = yv.install_local(run=lambda *_a, **_k: mock.Mock(returncode=1, stderr="No matching distribution", stdout=""))
        self.assertFalse(ok or yv.local_ready())
        self.assertIn("No matching", why)


class Tool(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        p = mock.patch.object(ys, "_path", lambda: Path(t.name) / "y.json")
        p.start()
        self.addCleanup(p.stop)

    def test_the_owner_chooses(self):
        ys._change(lambda b: b.update(series={"name": "D", "world": "", "values": "", "cast": [{"id": "pofi", "name": "Pofi", "kind": "owl", "voice": ""}]}))
        self.assertIn("Puck", ys.run({"action": "voice", "voice": "puck"}))
        self.assertEqual(ys._args({})["voice"], "Puck")
        self.assertEqual(ys._args({"voice": "jarvis"})["voice"], "Charon")
        self.assertIn("Pofi", ys.run({"action": "voice", "voice": "Gacrux", "who": "pofi"}))
        self.assertEqual(ys._book()["series"]["cast"][0]["voice"], "Gacrux")
        self.assertIn("yok", ys.run({"action": "voice", "voice": "Leda", "who": "kim"}))
        self.assertIn("yok", ys.run({"action": "create", "topic": "ay", "kids": True, "voice": "Uydurma"}))
        with mock.patch.object(yv, "local_ready", lambda: False):
            self.assertIn("kurulmadı", ys.run({"action": "voice", "voice": "yerel-F1"}))


class Around(unittest.TestCase):
    def test_places_sound_different_and_stay_quiet(self):
        a, b = snd.air("forest", "day", 4, 1), snd.air("sea", "day", 4, 1)
        self.assertEqual(len(a), 4 * snd.RATE)
        self.assertFalse(np.allclose(a, b))
        for place in yf.PLACES:
            x = snd.air(place, "night", 3, 2)
            self.assertTrue(0.0005 < float(np.sqrt(np.mean(x ** 2))) < 0.04, place)
            self.assertLess(float(np.abs(x).max()), 0.3, place)

    def test_feet_are_heard_when_they_land(self):
        sc = {"actors": [{"id": "a", "act": "idle", "enter": False}, {"id": "b", "act": "walk", "enter": False}], "lines": [{"who": "a", "from": 2.0, "dur": 1.0, "act": "jump"}]}
        got = yf._feet(sc, 5)
        self.assertEqual([round(t, 2) for t, n in got if n == "land"], [2.59, 3.18])
        self.assertTrue(any(n == "step" for _t, n in got))

    def test_everyone_is_as_loud(self):
        t = np.arange(24000) / 24000
        x = np.sin(2 * np.pi * 200 * t).astype(np.float32)
        loud = [float(np.sqrt(np.mean(snd.character(x * k, yv.spec("Puck")) ** 2))) for k in (0.06, 0.6)]
        self.assertAlmostEqual(loud[0], loud[1], delta=0.02)


if __name__ == "__main__":
    unittest.main()
