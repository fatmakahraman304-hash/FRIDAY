"""Watching other people's films: which address counts, what is kept, how the best are chosen, and that only craft is learned."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import gemini, youtube_channel as yc, youtube_film as yf, youtube_watch as yw
from plugins import youtube_studio as ys

SEEN = {"summary": "Ahtapot üç kalbini gösterir.", "transcript": [{"at": "0:01", "who": "Ahtapot", "text": "Üç <b>kalbim</b> var"}], "scenes": [{"at": "0:00", "seen": "Ahtapot"}, "çöp"], "hook": "soru", "why": ["merak"], "guide": "Ask first."}


def film(i, **more):
    return {"id": f"aaaaaaaaaa{i}", "title": f"Short {i}", "channel": f"K{i}", "seconds": 40, "views": 1000, "likes": 1, "at": "2026-12-01", "daily": 10, "public": True, **more}


class Watch(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for obj, name, to in ((yw, "shelf", lambda: Path(t.name) / "i"), (ys, "_path", lambda: Path(t.name) / "y.json")):
            p = mock.patch.object(obj, name, to)
            p.start()
            self.addCleanup(p.stop)

    def test_only_youtubes_own_addresses(self):
        for good in ("https://youtu.be/dQw4w9WgXcQ?si=x", "bak: https://www.youtube.com/shorts/dQw4w9WgXcQ", "youtube.com/watch?t=3&v=dQw4w9WgXcQ", "https://m.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"):
            self.assertEqual(yw.video_id(good), "dQw4w9WgXcQ", good)
        for bad in ("", "https://evil.com/watch?v=dQw4w9WgXcQ", "https://youtube.com.evil.com/shorts/dQw4w9WgXcQ", "https://youtu.be/kısa", "karıncalar dQw4w9WgXcQ gibi", "https://www.youtube.com/@kanal"):
            self.assertEqual(yw.video_id(bad), "", bad)

    def test_watched_once_and_kept_clean(self):
        see = mock.Mock(return_value=SEEN)
        got = yw.watch("https://youtu.be/aaaaaaaaaa1", film=film(1), see=see)
        self.assertEqual(got["transcript"][0]["text"], "Üç b kalbim /b var")
        self.assertEqual(len(got["scenes"]), 1)
        self.assertEqual(yw.watch("https://youtu.be/aaaaaaaaaa1", see=see)["title"], "Short 1")
        see.assert_called_once()
        self.assertIn("kalbim", yw.as_text(yw.watched()[0]))
        for wrong in (dict(public=False), dict(seconds=9000)):
            with self.assertRaises(yw.WatchError):
                yw.watch("", film=film(2, **wrong), see=see)
        with self.assertRaisesRegex(yw.WatchError, "cevap vermedi"):
            yw.watch("", film=film(3), see=lambda *_a: None)
        self.assertIsNone(yw.kept("../../../x"))

    def test_a_film_goes_only_to_a_model_that_can_see_it(self):
        self.assertTrue(gemini._carries_recording([mock.Mock(file_data=object(), inline_data=None), "x"]))
        self.assertTrue(gemini._carries_recording([{"file_data": {"file_uri": "u"}}]))
        self.assertFalse(gemini._carries_recording(["x", {"text": "y"}]))

    def test_the_best_are_new_short_and_of_different_channels(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 10 * 86400))
        asked = []

        def call(_m, path, params=None, **_k):
            asked.append((path, params))
            if path == "search":
                return {"items": [{"id": {"videoId": f"aaaaaaaaaa{i}"}} for i in range(5)] + [{"id": {}}]}
            rows = [("0", "A", 100, "PT30S"), ("1", "A", 900, "PT30S"), ("2", "B", 5000, "PT20M"), ("3", "Ben", 9000, "PT30S"), ("4", "C", 500, "PT1M5S")]
            return {"items": [{"id": "aaaaaaaaaa" + i, "snippet": {"title": i, "channelTitle": c, "publishedAt": now}, "statistics": {"viewCount": str(v)}, "contentDetails": {"duration": d}, "status": {"privacyStatus": "public"}} for i, c, v, d in rows]}
        with mock.patch.object(yc, "_call", call), mock.patch.object(yc, "channel_name", lambda: "Ben"):
            got = yw.best([("a", "TR", "tr")], kids=True)
        self.assertEqual([f["title"] for f in got], ["1", "4"])
        self.assertEqual(asked[0][1]["safeSearch"], "strict")

    def test_the_lesson_is_craft_and_new_ideas(self):
        prompts = []

        def ask(p):
            prompts.append(p)
            return {"tr": "a", "en": "b"} if p.startswith("Two") else {"text": "t", "guide": "g", "ideas": [{"topic": "Short 1", "format": "liste"}, {"topic": "Flamingo neden pembe", "format": "uydurma"}, {"topic": "Flamingo neden pembe!", "format": "liste"}]}
        got = yw.learn("hayvan", kids=True, formats=yf.FORMATS, past=[], ask=ask, see=lambda *_a: SEEN, find=lambda *_a, **_k: [film(i) for i in range(6)])
        self.assertEqual([(i["topic"], i["format"]) for i in got["ideas"]], [("Flamingo neden pembe", "cocuk_bilgi")])
        self.assertEqual(len(got["from"]), yw.WATCH)
        self.assertNotIn("kalbim", prompts[-1])                                                                       # nobody else's words go to the writer
        with self.assertRaisesRegex(yw.WatchError, "bulamadım"):
            yw.learn("x", kids=True, formats=yf.FORMATS, past=[], ask=ask, find=lambda *_a, **_k: [])

    def test_what_was_learned_reaches_the_script(self):
        ys._change(lambda b: b.update(lesson={"at": time.time(), "subject": "", "text": "t", "guide": "G-LESSON", "ideas": [], "from": []}))
        self.assertEqual(ys._craft(""), "G-LESSON")
        yw.watch("", film=film(1), see=lambda *_a: {**SEEN, "guide": "G-FILM"})
        self.assertEqual(ys._craft("aaaaaaaaaa1"), "G-FILM")
        self.assertEqual(ys._args({"url": "https://youtu.be/aaaaaaaaaa1"})["like"], "aaaaaaaaaa1")
        seen = []
        yf.ask_script("x", "cocuk_bilgi", 40, True, kids=True, craft="G-FILM", ask=lambda p: seen.append(p) or {})
        self.assertIn("G-FILM", seen[0])
        self.assertIn("BECAUSE IT IS A SHORT", seen[0])
        ys._change(lambda b: b["lesson"].update(at=time.time() - 60 * 86400))
        self.assertEqual(ys._craft(""), "")


class Cast(unittest.TestCase):
    def test_clothes_only_from_the_wardrobe(self):
        c = yf.fit({"cast": [{"id": "a", "kind": "girl", "outfit": {"hair": "braids", "hairColor": "#112233", "top": "zırh", "skin": "red", "hat": "cap", "glasses": True}}, {"id": "b", "kind": "fox", "outfit": {"hair": "braids"}}]}, "cocuk_bilgi")["cast"]
        self.assertEqual(c[0]["outfit"], {"hairColor": "#112233", "hair": "braids", "hat": "cap", "glasses": True})
        self.assertNotIn("outfit", c[1])

    def test_the_film_engine_knows_every_character_act_and_feeling(self):
        toon = (Path(yf.__file__).parent.parent / "video_engine" / "src" / "Toon.jsx").read_text("utf-8")
        for k in yf.CAST:
            self.assertTrue(k == "penguin" or f" {k}: ['" in toon, k)
        acts, feels = toon[toon.index("const ACT = {"):toon.index("const ONCE")], toon[toon.index("const FEEL = {"):toon.index("const SIGN")]
        for a in set(yf.DOING) | (set(yf.ACTS) - {"idle", "walk", "run"}):
            self.assertIn(f"{a}: [", acts)
        for f in yf.FEELS:
            self.assertIn(f"{f}: [", feels)
        lock = json.loads((Path(yf.__file__).parent.parent / "video_engine" / "package-lock.json").read_text("utf-8"))
        self.assertIn("node_modules/@anime-studio/kit", lock["packages"])


if __name__ == "__main__":
    unittest.main()
