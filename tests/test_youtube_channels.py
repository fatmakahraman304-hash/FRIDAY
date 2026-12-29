"""Several channels, all the numbers, a new channel on an imitation of YouTube's page, films of every field, a long recording cut."""
from __future__ import annotations

import asyncio
import http.server
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import youtube_brand as yb, youtube_channel as yc, youtube_cut as cut, youtube_film as yf, youtube_numbers as yn, youtube_open as yo
from plugins import youtube_studio as ys

A, B, NEW = "UC" + "a" * 22, "UC" + "b" * 22, "UC" + "n" * 22


def two() -> dict:
    row = lambda name, cid: {"channel_id": cid, "refresh_token": "r" + name, "channel": name, "uploads": "UU", "scopes": yc.EARNED}
    return {"client_id": "1", "client_secret": "s", "channels": {A: row("Bir", A), B: row("İki Kanal", B)}, **row("Bir", A)}


class Kept(unittest.TestCase):
    def setUp(self):
        self.cfg, self.dir = two(), Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        for p in (mock.patch("memory.config_manager.get_plugin_config", lambda _n: json.loads(json.dumps(self.cfg))), mock.patch("memory.config_manager.save_plugin_config", lambda _n, v: self.cfg.update(v)),
                  mock.patch.object(ys, "_path", lambda: self.dir / "youtube.json"), mock.patch.object(yf, "HOME", self.dir / "YouTube")):
            p.start()
            self.addCleanup(p.stop)
        ys._job.update(state="idle", note="", stage="")

    def over(self):
        end = time.monotonic() + 20
        while ys._job["state"] == "running" and time.monotonic() < end:
            time.sleep(0.02)


class Channels(Kept):
    def test_the_chosen_one(self):
        self.assertEqual([c["name"] for c in yc.channels()], ["Bir", "İki Kanal"])
        self.assertIn("İki Kanal", ys.run({"action": "use_channel", "channel": "iki"}))
        self.assertEqual((yc.channel_id(), yc.channel_name(), self.cfg["refresh_token"]), (B, "İki Kanal", "rİki Kanal"))
        self.assertIn("bulamadım", ys.run({"action": "use_channel", "channel": "üç"}))

    def test_work_stays_with_its_channel(self):
        with yc.on(B):
            self.assertEqual(yc.channel_id(), B)
            seen = []
            t = threading.Thread(target=lambda: seen.append(yc.channel_id()))
            t.start()
            t.join()
        self.assertEqual((seen, yc.channel_id()), ([A], A))            # only that thread
        with self.assertRaises(yc.ChannelError), yc.on(NEW):
            pass

    def test_a_question_is_about_its_channel(self):
        """Asked for one channel, another chosen before the yes: the deed belongs to the first."""
        from core import confirm
        kept, done = [], []
        film = {"id": "v1", "title": "Eski", "description": "", "tags": [], "privacy": "public", "views": 5, "likes": 0, "comments": 0}
        with mock.patch.object(confirm, "request", lambda *a: kept.append(a[3]) or "SORULDU"), mock.patch.object(yc, "films", lambda *_a: [film]), mock.patch.object(yc, "delete", lambda _v: done.append(yc.channel_id()) or True):
            self.assertEqual(ys.run({"action": "delete", "video": "eski"}), "SORULDU")
            yc.use(B)
            self.assertIn("silindi", kept[0]())
        self.assertEqual(done, [A])

    def test_forgetting_one_leaves_the_other(self):
        with mock.patch.object(yc, "_http", lambda: mock.Mock()):
            yc.forget()
        self.assertEqual([c["id"] for c in yc.channels()], [B])
        self.assertTrue(yc.connected())

    def test_ideas_stay_with_their_theme(self):
        ys._change(lambda b: b.update(theme="tarih", ideas=["Truva"]))
        ys._turn_to("bilim")
        self.assertEqual(ys._book()["ideas"], [])
        ys._change(lambda b: b.update(ideas=["Kara delik"]))
        ys._turn_to("tarih")
        self.assertEqual(ys._book()["ideas"], ["Truva"])

    def test_a_time_to_open(self):
        with self.assertRaises(ValueError):
            ys._moment("2020-01-01 10:00")
        with self.assertRaises(ValueError):
            ys._moment("yarın")
        self.assertEqual(ys._local(ys._moment("2099-05-04 18:30")), "04.05.2099 18:30")


class Numbers(Kept):
    def test_everything_and_what_is_missing(self):
        rows = {"": [{"views": 500, "estimatedMinutesWatched": 6000, "averageViewPercentage": 41, "subscribersGained": 12, "subscribersLost": 2}], "country": [{"country": "TR", "views": 90}, {"country": "DE", "views": 10}]}

        def ask(metrics, *, by="", **_k):
            if metrics == yn.MONEY or by == "ageGroup,gender":
                raise yc.ChannelError("403")
            return rows.get(by, [])
        with mock.patch.object(yn, "ask", ask), mock.patch.object(yc, "stats", lambda **_k: {"channel": "Bir", "subscribers": 37, "views": 12345, "videos": []}), \
                mock.patch.object(yc, "goal", lambda: {"subscribers": 1000, "hours": 4000, "shorts": 10_000_000, "watched": 20.0}):
            e = yn.everything(28)
            said = yn.as_text(e)
        for x in ("37 abone", "12.345", "500 izlenme", "100 saat", "Türkiye %90", "yaş ve cinsiyet", "gelir bilgisi vermedi"):
            self.assertIn(x, said)
        tiles = {n: v for n, v, _u in yn.headline(e)}
        self.assertEqual((tiles["Abone"], tiles["Gelir"]), ("37", "—"))     # unread income is not zero income


class Fields(Kept):
    def test_facts_are_looked_up_first(self):
        with mock.patch.object(yf, "research", lambda *_a, **_k: None), self.assertRaises(yf.FilmError):
            yf.make("enflasyon nedir", "para", home=self.dir, ask=lambda *_a, **_k: self.fail("araştırmadan yazdı"))

    def test_every_field_has_a_name_and_a_length(self):
        for k in ("haber", "bilim", "tarih", "gizem", "para", "nasil", "yemek", "seyahat", "spor", "oyun", "saglik", "tanitim", "podcast", "uzun_belgesel"):
            self.assertTrue(yf.FORMATS[k]["name"] and 20 <= yf.FORMATS[k]["seconds"] <= yf.LONGEST, k)
        for said, k in ys._NAMES.items():
            self.assertIn(k, yf.FORMATS, said)


LINES = [{"s": i * 5.0, "e": i * 5.0 + 4.6, "text": f"Cümle {i} burada."} for i in range(20)]


class Cutting(Kept):
    def test_whole_sentences_and_no_overlap(self):
        ask = lambda *_a, **_k: {"moments": [{"start": 11, "end": 41, "title": "Bir"}, {"start": 30, "end": 60, "title": "Üst üste"}, {"start": 0, "end": 400, "title": "Uzun"}, {"start": 90, "end": 93, "title": "Kısa"}, "çöp"]}
        got = cut.choose(LINES, 5, 100.0, ask=ask)
        self.assertEqual([c["title"] for c in got], ["Bir"])
        self.assertAlmostEqual(got[0]["start"], 9.85)
        self.assertEqual(got[0]["lines"][0]["text"], "Cümle 2 burada.")
        for c in cut.choose(LINES, 5, 100.0, ask=lambda *_a, **_k: {"moments": [{"start": 0, "end": 400, "title": "Uzun"}]}):
            self.assertTrue(cut.LEAST <= c["end"] - c["start"] <= cut.MOST + 1)
        with self.assertRaises(cut.CutError):
            cut.choose(LINES, 3, 100.0, ask=lambda *_a, **_k: {})

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg yok")
    def test_a_recording_becomes_shorts(self):
        from core import video_studio as vs
        film = self.dir / "kayıt.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=10:d=40", "-f", "lavfi", "-i", "sine=d=40", "-shortest", "-pix_fmt", "yuv420p", str(film)], check=True)
        engine, asked = self.dir / "engine", []

        def render(_e, _s, props, out, **_k):
            asked.append(props)
            self.assertTrue((engine / "public" / "kesit.mp4").is_file())
            shutil.copy(engine / "public" / "kesit.mp4", out)
            return True, ""
        engine.mkdir()
        with mock.patch.object(vs, "engine_dir", lambda: engine), mock.patch.object(vs, "refresh_engine", lambda: None), mock.patch.object(vs, "browser", lambda: ""), mock.patch.object(vs, "render", render):
            made = cut.make(film, home=self.dir / "çıktı", hear=lambda _f: {"lines": LINES[:8]}, ask=lambda *_a, **_k: {"moments": [{"start": 5, "end": 30, "title": "En iyi an", "headline": "İşte bu"}]})
        self.assertEqual((len(made), made[0]["tall"], made[0]["title"]), (1, True, "En iyi an"))
        self.assertTrue(all((Path(made[0]["folder"]) / f).is_file() for f in ("video.mp4", "kapak.jpg", "kesit.json")))
        self.assertEqual(asked[0]["height"], 1920)

    def test_silence_is_said(self):
        with mock.patch("core.media.speech", lambda *_a: [(0.0, Path("x"))]), self.assertRaises(cut.CutError):
            cut.listen(Path("x"), hear=lambda _f: {"lines": []})


PAGE = """<!doctype html><meta charset=utf-8><body><script>window.ytcfg={d:{CHANNEL_ID:"%s"},get(k){return this.d[k]}}</script>%s</body>"""
FORM = """<button onclick="document.getElementById('d').hidden=false">Kanal oluşturun</button><input type=checkbox id=other>
<div role=dialog id=d hidden><label>Ad <input type=text id=n></label><label>Kullanıcı adı <input type=text id=h oninput="document.getElementById('x').hidden=this.value!=='dolu'"></label><p id=x hidden>Bu kullanıcı adı kullanılamıyor</p>
<input type=file id=f><label><input type=checkbox id=c onchange="document.getElementById('m').disabled=!this.checked"> Yeni bir kanal oluşturduğumu anlıyorum</label>
<button id=m disabled onclick="fetch('/made?n='+encodeURIComponent(n.value)+'&h='+encodeURIComponent(h.value)+'&f='+f.files.length+'&o='+other.checked).then(()=>location='/channel/UC'+'n'.repeat(22))">Kanal oluştur</button></div>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):                                                  # noqa: N802
        path = self.path
        self.server.seen.append(path)
        body = ""
        if path.startswith("/chooser"):
            body = PAGE % (A, "".join(f'<div data-identifier="{m}" onclick="location=\'/in\'">{m}</div>' for m in ("biri@gmail.com", "Oteki@gmail.com")))
        elif path.startswith("/switcher"):
            body = PAGE % (A, f'<a href="/channel/{A}">Bir</a>' + self.server.form)
        elif path.startswith("/channel/"):
            body = PAGE % (path[9:33], "Yeni kanal")
        elif "/editing/profile" in path:
            body = PAGE % (A, """<div role=dialog><label>Ad <input type=text></label><input type=file></div><button onclick="fetch('/saved').then(()=>this.remove())">Yayınla</button>""")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_a):
        pass


def _chromium():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return Path(p.chromium.executable_path).is_file()
    except Exception:
        return False


@unittest.skipUnless(_chromium(), "Playwright Chromium yok")
class Opening(unittest.TestCase):
    def go(self, work, form=FORM):
        from playwright.async_api import async_playwright
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        srv.seen, srv.form = [], form
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        at = f"http://127.0.0.1:{srv.server_port}"

        async def run():
            async with async_playwright() as p:
                b = await p.chromium.launch()
                try:
                    o = yo.ChannelOpener(at + "/chooser", at + "/switcher", at + "/studio")
                    o.use_page(await b.new_page())
                    return await work(o)
                finally:
                    await b.close()
        return asyncio.run(run()), srv.seen

    def test_a_new_channel(self):
        pic = Path(tempfile.mkdtemp()) / "p.png"
        self.addCleanup(shutil.rmtree, pic.parent, True)
        pic.write_bytes(b"x")

        async def work(o):
            return await o.accounts(), await o.open("oteki@gmail.com", {"name": "Zaman Kapsülü", "handle": "dolu"}, pic)
        (rows, got), seen = self.go(work)
        self.assertEqual(rows, ["biri@gmail.com", "oteki@gmail.com"])
        self.assertEqual((got["id"], got["picture"]), (NEW, True))
        made = [p for p in seen if p.startswith("/made")]
        self.assertEqual(len(made), 1)                                 # one yes, one channel
        self.assertRegex(made[0], r"h=dolu\d+&f=1&o=false")           # a taken @name is changed; boxes outside the form are left alone

    def test_a_page_that_looks_different_is_not_guessed(self):
        async def work(o):
            with self.assertRaises(yo.PageError):
                await o.open("biri@gmail.com", {"name": "X", "handle": "x"}, None)
        _none, seen = self.go(work, form="<p>Bambaşka bir sayfa</p>")
        self.assertFalse([p for p in seen if p.startswith("/made")])

    def test_the_picture_of_a_channel_that_is_there(self):
        pic = Path(tempfile.mkdtemp()) / "p.png"
        self.addCleanup(shutil.rmtree, pic.parent, True)
        pic.write_bytes(b"x")

        async def work(o):
            return await o.dress(A, name="Yeni Ad", picture=pic)
        got, seen = self.go(work)
        self.assertEqual(got, ["ad", "profil resmi"])
        self.assertIn("/saved", seen)


BRAND = {"name": "Zaman Kapsülü", "handle": "zamankapsulu", "theme": "tarih", "format": "tarih", "kids": False, "slogan": "Geçmiş burada", "about": "Tarih videoları.", "keywords": ["tarih"], "country": "TR"}


class NewChannel(Kept):
    def test_designed_shown_and_opened_after_one_yes(self):
        from core import confirm
        from core import video_studio as vs
        asked, opened, said = [], [], []
        pics = {"round": self.dir / "profil.png", "banner": self.dir / "banner.jpg"}
        with mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(vs, "engine_ready", lambda: True), mock.patch.object(yb, "design", lambda *_a, **_k: dict(BRAND)), mock.patch.object(yb, "as_text", lambda _b: "tasarım"), \
                mock.patch.object(yb, "folder_for", lambda _b: self.dir), mock.patch.object(yb, "draw", lambda *_a, **_k: pics), mock.patch.object(yo, "accounts", lambda *_a: ["a@gmail.com", "b@gmail.com"]), \
                mock.patch.object(yo, "open_channel", lambda acc, *_a: opened.append(acc) or {"id": NEW, "name": "Zaman Kapsülü", "account": acc, "picture": True}), mock.patch.object(confirm, "request", lambda *a: asked.append(a) or "SORULDU"):
            self.assertIn("[STARTED]", ys.run({"action": "new_channel"}, None, None, said.append))
            end = time.monotonic() + 15
            while not asked and time.monotonic() < end:
                time.sleep(0.02)
            self.assertEqual(opened, [])                               # nothing before the yes
            self.assertIn("rastgele", asked[0][2])
            self.assertIn("açıyorum", asked[0][3]())
            while len(asked) < 2 and time.monotonic() < end:           # then it asks to be allowed on it
                time.sleep(0.02)
        self.assertEqual(len(opened), 1)
        self.assertIn(opened[0], asked[0][2])
        self.assertEqual(ys._book()["plans"][NEW]["theme"], "tarih")
        self.assertEqual(asked[1][0], "youtube-connect")


if __name__ == "__main__":
    unittest.main()
