"""Real footage: searched, looked at, fetched only from the two sites; the owner's text is read word for word; several films in a row."""
import io
import json
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from core import youtube_clips as yk, youtube_film as yf, youtube_sound as snd
from plugins import youtube_studio as ys


class R:
    def __init__(self, code=200, data=None, body=b""):
        self.status_code, self._d, self._b = code, data, body

    def json(self):
        return self._d

    def iter_bytes(self):
        yield self._b


def picture():
    from PIL import Image
    b = io.BytesIO()
    Image.effect_noise((160, 90), 60).convert("RGB").save(b, "JPEG")
    return b.getvalue()


class Sites:
    def __init__(self):
        self.asked, self.fetched, self.code, self.evil = [], [], 200, False

    def get(self, url, params=None, headers=None, timeout=0):
        self.asked.append((url, dict(params), dict(headers or {})))
        n = len(self.asked) * 100
        if "pexels" in url:
            host = "https://evil.example" if self.evil else "https://videos.pexels.com"
            return R(self.code, {"videos": [{"id": n + i, "duration": 9, "image": "https://images.pexels.com/t.jpg", "url": "https://www.pexels.com/v", "user": {"name": f"Ayşe {i}"},
                                             "video_files": [{"file_type": "video/mp4", "width": w, "height": h, "link": f"{host}/{n + i}-{w}.mp4"} for w, h in ((360, 640), (1080, 1920), (2160, 3840))]} for i in range(5)]})
        return R(self.code, {"hits": [{"id": n, "duration": 6, "user": "Can", "pageURL": "p", "videos": {"large": {"url": "", "width": 0}, "small": {"url": "https://cdn.pixabay.com/a.mp4", "width": 960, "height": 540, "thumbnail": "https://cdn.pixabay.com/a.jpg"}}}]})

    @contextmanager
    def stream(self, _m, url, **_k):
        self.fetched.append(url)
        yield R(200, body=picture() if url.endswith(".jpg") else b"v" * 5000)


def film(n=4):
    return {"format": "gercek", "cover": {}, "scenes": [{"kind": "clip", "search": f"thing {i}", "title": "", "lines": [{"text": "söz"}]} for i in range(n)]}


class Footage(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.pub = self.dir / "public"
        self.pub.mkdir()
        self.sites = Sites()
        self.keys = {"pexels": "K" * 20}
        for p in (mock.patch.object(yk, "_http", lambda: self.sites), mock.patch.object(yk, "keys", lambda: self.keys)):
            p.start()
            self.addCleanup(p.stop)

    def fill(self, f, ask, **k):
        yk.fill(f, self.pub, self.dir, True, kids=k.pop("kids", True), ask=ask, **k)
        return f

    def test_search_choose_fetch(self):
        asked = []

        def ask(c):
            asked.append(c[0])
            return json.dumps({"1": ["1.2", "1.1"], "2": ["2.1", "9.9", "1.3"], "3": [], "4": ["4.4"]})
        f = self.fill(film(), ask)
        self.assertIn("unfit for small children", asked[0])
        self.assertEqual([s["kind"] for s in f["scenes"]], ["clip", "clip", "picture", "clip"])          # what does not fit is drawn instead
        self.assertEqual([len(s.get("found", [])) for s in f["scenes"]], [2, 1, 0, 1])
        self.assertTrue(all("-1080.mp4" in u for u in self.sites.fetched if u.endswith(".mp4")))          # neither 360p nor 4K
        self.assertIn("Pexels (Ayşe", f["credits"])
        self.assertTrue((self.pub / f["cover"]["picture"]).is_file())
        first = {x["file"] for s in f["scenes"] for x in s.get("found", [])}
        n = len(self.sites.asked)
        g = self.fill(film(), lambda _c: json.dumps({str(i): [f"{i}.1"] for i in range(1, 5)}))
        self.assertEqual(len(self.sites.asked), n)                                                       # the same question within a day is not sent again
        self.assertFalse(first & {x["file"] for s in g["scenes"] for x in s["found"]})                   # and the next film looks different

    def test_unseen_footage_never_enters_a_childrens_film(self):
        with self.assertRaisesRegex(yk.ClipError, "denetlenmemiş"):
            self.fill(film(), lambda _c: "hmm")
        self.assertEqual(self.fill(film(), lambda _c: "hmm", kids=False)["scenes"][0]["kind"], "clip")

    def test_only_from_the_two_sites(self):
        self.sites.evil = True
        with self.assertRaises(yk.ClipError):
            self.fill(film(), lambda _c: json.dumps({str(i): [f"{i}.1"] for i in range(1, 5)}))
        self.assertFalse([u for u in self.sites.fetched if "evil" in u])
        for u in ("http://videos.pexels.com/a", "https://pexels.com.evil.example/a", "https://evilpexels.com/a", "file:///c:/x"):
            with self.assertRaises(yk.ClipError):
                yk._fetch(u, self.dir / "x")

    def test_keys(self):
        kept = {}
        with mock.patch("memory.config_manager.save_plugin_config", lambda _n, v: kept.update(v)):
            self.assertIn("benzemiyor", yk.save_key("pexels", "kısa"))
            self.sites.code = 401
            said = yk.save_key("pixabay", "gizli-anahtar-1234567")
            self.assertIn("kabul etmedi", said)
            self.assertNotIn("gizli-anahtar", said)
            self.assertEqual(kept, {})
            self.sites.code = 200
            self.assertIn("kaydettim", yk.save_key("pixabay", " gizli-anahtar-1234567\n"))
        self.assertEqual(kept, {"pixabay_key": "gizli-anahtar-1234567"})
        self.assertEqual(self.sites.asked[-1][1]["safesearch"], "true")
        self.keys = {}
        with self.assertRaisesRegex(yk.ClipError, "Kurulum"):
            self.fill(film(), None)

    def test_the_owners_folder(self):
        own = self.dir / "benim"
        own.mkdir()
        for n in ("10.mp4", "2.mp4", "1.jpg", "notlar.txt"):
            (own / n).write_bytes(b"x" * 10)
        f = self.fill(film(), None, folder=str(own))
        self.assertEqual([p.name for p in yk.own(own)], ["1.jpg", "2.mp4", "10.mp4"])
        self.assertEqual([s["found"][0]["file"] for s in f["scenes"]], ["klip1.jpg", "klip2.mp4", "klip3.mp4", "klip1.jpg"])
        self.assertEqual(self.sites.asked, [])

    def test_cuts_fill_the_scene(self):
        f = {"scenes": [{"kind": "clip", "dur": 13.0, "found": [{"file": "a", "still": False, "seconds": 9.0}, {"file": "b", "still": False, "seconds": 3.0}]}, {"kind": "clip", "dur": 4.0, "found": [{"file": "c", "still": True, "seconds": 0.0}]}]}
        yk.cut(f)
        cuts = f["scenes"][0]["clips"]
        self.assertAlmostEqual(sum(c["dur"] for c in cuts), 13.0, places=1)
        self.assertEqual([c["file"] for c in cuts], ["a", "b", "a"])
        self.assertGreater(cuts[2]["start"], 4)                                                          # the second time another part of it
        self.assertLess(cuts[1]["rate"], 1)
        self.assertEqual(len(f["scenes"][1]["clips"]), 1)


class OwnWords(unittest.TestCase):
    TEXT = "Işık çok hızlıdır. İstanbul'dan Ankara'ya göz açıp kapayana dek gider!"

    def script(self, lines):
        return {"title": "Işık", "scenes": [{"kind": "clip", "search": "light", "lines": [{"text": x}]} for x in lines]}

    def test_every_word_and_nothing_else(self):
        good = yf.fit(self.script(["Işık çok hızlıdır.", "İstanbul'dan Ankara'ya", "göz açıp kapayana dek gider!"]), "gercek")
        self.assertEqual([x for x in yf.faults(good, text=self.TEXT) if "scenes" not in x], [])
        for bad in (["Işık çok hızlıdır.", "İstanbul'dan Ankara'ya", "gider!"], ["Işık çok çok hızlıdır.", "İstanbul'dan Ankara'ya", "göz açıp kapayana dek gider!"]):
            self.assertIn("exactly", " ".join(yf.faults(yf.fit(self.script(bad), "gercek"), text=self.TEXT)))

    def test_too_long_for_a_short(self):
        from core import video_studio as vs
        with mock.patch.object(vs, "engine_ready", lambda *_a: True), self.assertRaisesRegex(yf.FilmError, "Shorts"):
            yf.make("x", "gercek", tall=True, text="kelime " * 400)


class Several(unittest.TestCase):
    def test_films_in_a_row_and_what_happens_when_the_voice_ends(self):
        with tempfile.TemporaryDirectory() as d:
            topics = []

            def make(_p, a, *_x, **_k):
                if len(topics) == 2:
                    raise snd.SoundError("ses hakkı doldu")
                topics.append(a["topic"])
                return {"title": f"Film {len(topics)}", "folder": d}
            ys._job.update(state="idle", note="")
            with mock.patch.object(ys, "_path", lambda: Path(d) / "y.json"), mock.patch.object(ys, "_make", make), mock.patch.object(ys, "_engine_first", lambda *_a: ""):
                ys.run({"action": "create", "topic": "ay", "kids": True, "count": 3, "format": "gercek"})
                end = time.monotonic() + 10
                while ys._job["state"] == "running" and time.monotonic() < end:
                    time.sleep(0.01)
        self.assertEqual(ys._job["state"], "done")
        self.assertIn("2 video hazır", ys._job["note"])
        self.assertIn("ses hakkı doldu", ys._job["note"])
        self.assertNotEqual(topics[0], topics[1])

    def test_for_whom_is_asked_for_every_kind(self):
        self.assertIn("çocuklar için mi", ys.run({"action": "create", "topic": "ay", "format": "gercek"}))


if __name__ == "__main__":
    unittest.main()
