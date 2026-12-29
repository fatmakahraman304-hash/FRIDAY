"""A channel of clips from films one may use: the folder, the moments, own comments, a day of it."""
from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from core import youtube_channel as yc, youtube_clipper as cl, youtube_cut as cut, youtube_film as yf
from plugins import youtube_studio as ys
from tests.test_youtube_channels import A, Kept

LINES = [{"s": i * 5.0, "e": i * 5.0 + 4.5, "text": f"Line {i} here."} for i in range(24)]


def model(prompt):
    if "A Turkish channel" in prompt:
        n = len(re.findall(r"^\d+\. ", prompt.split("LINES:")[1], re.M))
        return {"title": "Neden durmadı", "headline": "Bak şimdi", "description": "İki cümle.", "tags": ["a"], "tr": [f"Satır {i}" for i in range(n)], "open": "Şuna dikkat et", "middle": {"after": 2, "text": "Burada planı değiştiriyor ve bu çok zekice"}, "end": "Sen olsan ne yapardın?"}
    at = float(re.search(r"^\[(\d+\.\d)", prompt, re.M).group(1))
    return {"moments": [{"start": at, "end": at + 24, "title": f"At {at:.0f}", "headline": "Go", "description": "Two."}, {"start": at + 30, "end": at + 54, "title": f"At {at + 30:.0f}"}]}


class Clips(Kept):
    def setUp(self):
        super().setUp()
        self.folder = self.dir / "kaynak"
        self.folder.mkdir()
        self.asked = []

        def render(_e, _s, props, out, **_k):
            self.asked.append(props)
            Path(out).write_bytes(b"x")
            return True, ""
        from core import media, video_studio as vs
        from types import SimpleNamespace
        engine = self.dir / "engine"
        engine.mkdir()
        for p in (mock.patch.object(vs, "engine_dir", lambda: engine), mock.patch.object(vs, "refresh_engine", lambda: None), mock.patch.object(vs, "browser", lambda: ""), mock.patch.object(vs, "render", render),
                  mock.patch.object(media, "probe", lambda _p: SimpleNamespace(film=True, sound=True, seconds=120.0)), mock.patch.object(media, "upright", lambda _a, out, *_t, **_k: out.write_bytes(b"x")),
                  mock.patch.object(media, "frame", self.frame), mock.patch.object(cut, "listen", lambda *_a, **_k: LINES), mock.patch.object(yf, "_ask", model),
                  mock.patch.object(cl, "_see", lambda *_a: {"order": [2, 1], "side": {"2": 0.8}})):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def frame(_a, out, *_t):
        from PIL import Image
        Image.new("RGB", (64, 36), "red").save(out)

    def conf(self, mode="kampanya", used=None):
        return {"who": "MrBeast", "folder": str(self.folder), "mode": mode, "tags": "#mrbeast #mrbeastpartner", "used": used or {}}

    def test_no_moment_twice_and_the_strongest_first(self):
        (self.folder / "a.mp4").write_bytes(b"film")
        used, seen = {}, []
        for _i in range(9):
            try:
                film = cl.next_one(self.conf(used=used))
            except cut.CutError as exc:
                self.assertIn("kalmadı", str(exc))
                break
            used.update(film["used"])
            seen.append(film["title"])
        spans = sorted(next(iter(used.values())))
        self.assertEqual(seen[0], "At 30")                             # what the pictures said, not the order of the words
        self.assertGreaterEqual(len(spans), 3)
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), spans)

    def test_a_campaign_keeps_the_language_and_says_it_is_paid(self):
        (self.folder / "a.mp4").write_bytes(b"film")
        film = cl.next_one(self.conf())
        self.assertTrue(film["paid"] and film["campaign"] == "MrBeast")
        self.assertIn("#mrbeast #mrbeastpartner", film["description"])
        self.assertIn("Unofficial", film["description"])
        self.assertEqual((self.asked[0]["segs"], self.asked[0]["lines"][0]["text"]), ([], "Line 6 here."))

    def test_own_words_between(self):
        (self.folder / "a.mp4").write_bytes(b"film")
        film = cl.next_one(self.conf("yorum"), speak=lambda _t: np.zeros(48000, dtype=np.float32))
        p = self.asked[0]
        self.assertEqual([s["kind"] for s in p["segs"]], ["note", "play", "note", "play", "note"])
        for a, b in zip(p["segs"], p["segs"][1:]):
            self.assertAlmostEqual(a["from"] + a["dur"], b["from"], places=2)
        self.assertAlmostEqual(p["segs"][-1]["from"] + p["segs"][-1]["dur"], p["seconds"], places=2)
        plays = [(s["from"], s["from"] + s["dur"]) for s in p["segs"] if s["kind"] == "play"]
        for x in p["lines"]:                                           # no caption over a standing picture
            self.assertTrue(any(a - 0.02 <= x["from"] and x["from"] + x["dur"] <= b + 0.02 for a, b in plays), x)
        self.assertEqual((film["title"], film["paid"], p["lines"][0]["text"]), ("Neden durmadı", False, "Satır 0"))

    def test_an_empty_folder_is_said(self):
        with self.assertRaisesRegex(cut.CutError, "video yok"):
            cl.next_one(self.conf())

    def test_from_the_yes_to_the_day(self):
        from core import confirm
        from core.routines import desktop
        from core.trials.assistant import _Host, _engine
        eng, asked, sent = _engine(self.dir, _Host()), [], []
        with mock.patch.object(desktop, "_engine", eng), mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(ys, "_open", lambda *_a: None), mock.patch.object(confirm, "request", lambda *a: asked.append(a) or a[3]()), \
                mock.patch.object(yc, "upload", lambda _v, **k: sent.append((yc.channel_id(), k)) or f"vid{len(sent)}"), mock.patch.object(yc, "cover", lambda *_a: None), mock.patch.object(yc, "state", lambda _v: {"privacy": "public"}):
            self.assertIn("mode ile", ys.run({"action": "clip_channel", "topic": "MrBeast"}))
            self.assertIn("etiketleri", ys.run({"action": "clip_channel", "topic": "Biri", "mode": "kampanya"}))
            self.assertIn("bulamadım", ys.run({"action": "clip_channel", "topic": "MrBeast", "mode": "kampanya", "folder": "/yok/burada"}))
            self.assertEqual(asked, [])
            self.assertIn("kuruldu", ys.run({"action": "clip_channel", "topic": "MrBeast", "mode": "kampanya", "folder": str(self.folder), "count": 2}))
            self.assertIn("iznin olan", asked[0][2])
            r = next(r for r in eng.list() if r.get("builtin") == "youtube_daily" and r["enabled"])
            (self.folder / "a.mp4").write_bytes(b"film")
            said = []
            ys.daily(r["options"], None, said.append)
            self.over()
            self.assertIn("Vyro'ya", said[-1])
            self.assertEqual([c for c, _k in sent], [A, A])
            self.assertTrue(all(k["paid"] and k["language"] == "en" and k["kids"] is False for _c, k in sent))
            self.assertIn("zaten", ys.daily(r["options"]))
            self.assertIn("shorts/vid1", ys.run({"action": "clip_links"}))
            self.assertIn("kapattım", ys.run({"action": "clip_off"}))

    def test_paid_promotion_goes_to_youtube(self):
        seen = {}

        class Http:
            @staticmethod
            def post(_u, params=None, json=None, **_k):
                seen.update(params=params, meta=json)
                raise OSError("dur")
        film = self.dir / "v.mp4"
        film.write_bytes(b"x")
        with mock.patch.object(yc, "_http", lambda: Http), mock.patch.object(yc, "_bearer", lambda: "t"), self.assertRaises(yc.ChannelError):
            yc.upload(film, title="a", description="b", tags=[], paid=True)
        self.assertEqual((seen["params"]["part"], seen["meta"]["paidProductPlacementDetails"]), ("snippet,status,paidProductPlacementDetails", {"hasPaidProductPlacement": True}))


if __name__ == "__main__":
    unittest.main()
