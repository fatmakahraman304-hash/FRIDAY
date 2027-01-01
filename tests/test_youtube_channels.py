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
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from core.chrome_bridge import BridgeError
from core import youtube_brand as yb, youtube_channel as yc, youtube_cut as cut, youtube_film as yf, youtube_numbers as yn, youtube_open as yo
from plugins import youtube_studio as ys
from tests import own_chrome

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


# what stands over every page of YouTube: a search box in a form of its own, and a button "Oluştur"
HEAD = """<div id=masthead-container><form action="/results"><input class="ytSearchboxComponentInput" name="search_query" role=combobox type=text placeholder="Ara"><button type=submit>Ara</button></form><div role=search><input type=file onchange="fetch('/searched')"></div>
<button aria-label="Oluştur" onclick="fetch('/masthead')">Oluştur</button><a role=button href="#">Bildirimler</a></div>"""
PAGE = """<!doctype html><meta charset=utf-8><body><script>window.ytcfg={d:{CHANNEL_ID:"%s",SESSION_INDEX:"@@",DELEGATED_SESSION_ID:"123"},get(k){return this.d[k]}}</script>%s</body>"""
FORM = """<button onclick="document.getElementById('d').hidden=false">Kanal oluşturun</button><input type=checkbox id=other>
<div role=dialog id=d hidden><label>Ad <input type=text id=n value="Fatma Kahraman"></label><label>Kullanıcı adı <input type=text id=h oninput="document.getElementById('x').hidden=this.value!=='dolu'"></label><p id=x hidden>Bu kullanıcı adı kullanılamıyor</p>
<input type=file id=f><label><input type=checkbox id=c onchange="document.getElementById('m').disabled=!this.checked"> Yeni bir kanal oluşturduğumu anlıyorum</label>
<button id=m disabled onclick="fetch('/made?n='+encodeURIComponent(n.value)+'&h='+encodeURIComponent(h.value)+'&f='+f.files.length+'&o='+other.checked).then(()=>location='/channel/UC'+'n'.repeat(22))">Kanal oluştur</button></div>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):                                                  # noqa: N802
        path = self.path
        self.server.seen.append(path)
        body = ""
        who = [("Fatma Kahraman", "fatmakahraman@gmail.com"), ("Öteki Hesap", "Oteki@gmail.com")]
        if path.startswith("/me/u/"):
            n = int(path.split("/")[3])
            if n >= len(who):                                          # Google sends an unknown number back to the first account
                self.send_response(302)
                self.send_header("Location", "/me/u/0/")
                self.end_headers()
                return
            body = PAGE % (A, f'<a aria-label="Google Hesabı: {who[n][0]} &#10;({who[n][1]})" href="/x">o</a>')
        elif path.startswith("/signin"):
            q = dict(urllib.parse.parse_qsl(path.split("?", 1)[1]))
            self.server.session = q["authuser"] if self.server.obeys else "0"
            self.send_response(302)
            self.send_header("Location", q["next"])
            self.end_headers()
            return
        elif path.startswith("/switcher"):
            body = PAGE % (A, HEAD + f'<a href="/channel/{A}">Bir</a><a href="/channel/{B}">İki</a><ytd-account-item-renderer onclick="fetch(\'/as\')"><div>Kaşe ve Kupa</div><div>Abone yok</div></ytd-account-item-renderer><ytd-account-item-renderer><div>Fatma</div><div>Kanal yok</div></ytd-account-item-renderer>' + self.server.form)
        elif path.startswith("/channel/"):
            name = next((dict(urllib.parse.parse_qsl(p.split("?")[1]))["n"] for p in self.server.seen if p.startswith("/made")), "")
            face = "yeni" if "/saved" in self.server.seen and "/round" in self.server.seen else "hesap"
            body = PAGE % (path[9:33], HEAD + f'<meta property="og:image" content="https://yt3/{face}=s900"><meta property="og:title" content="{self.server.shows or name}">Yeni kanal')
        elif path.startswith("/youtubeoptions"):
            body = PAGE % (A, "<h1>Kanalı sil</h1><button onclick=\"fetch('/deleted')\">İçeriğimi sil</button>")
        elif path.startswith("/studio/channel/") and path.count("/") == 3:     # Studio's settings as seen there on 1.1.2027
            body = PAGE % (A, """<div id=settings-item onclick="document.querySelector('ytcp-settings-dialog').hidden=false">Ayarlar</div>
<ytcp-settings-dialog hidden style="display:block"><ul><li id=studio>Genel</li><li id=channel onclick="tabs.hidden=false">Kanal</li></ul>
<div id=tabs hidden><div role=tab>Temel bilgiler</div><div role=tab onclick="adv.hidden=false">Gelişmiş ayarlar</div></div><div id=adv hidden><a target=_blank href="/youtubeoptions">YouTube içeriğini kaldır</a></div></ytcp-settings-dialog>
<style>[hidden]{display:none!important}</style>""")
        elif "/editing/profile" in path:
            if self.server.locked and not any(p.startswith("/as") for p in self.server.seen):
                body = PAGE % (A, "<title>Hata</title><h1>Bu sayfayı görüntüleme izniniz yok</h1>")
            else:
                body = PAGE % (A, """<div id=masthead><input type=file onchange="fetch('/searched')"></div><section><ytcp-banner-upload><p>Banner resmi</p><p>Bu resim kanalınızın üst kısmında gösterilir</p><div><p>En iyi sonucu almak için en az 2048 x 1152 piksel bir resim kullanın.</p><input type=file onchange="fetch('/banner')"></div></ytcp-banner-upload></section>
<section><ytcp-profile-image-upload><p>Resim</p><p>Profil resminiz videolarınızın yanında görünür</p><div><p>En az 98 x 98 piksel, PNG veya statik GIF kullanın.</p><input type=file onchange="fetch('/round');ROUND"></div></ytcp-profile-image-upload></section>
<section><ytcp-video-watermark-upload><p>Video filigranı</p><div><p>150 x 150 piksel bir resim önerilir.</p><input type=file onchange="fetch('/watermark')"></div></ytcp-video-watermark-upload></section>
<div id=bad role=dialog hidden><h1>Hata</h1><p>Resimler en az 98 x 98 piksel olmalıdır</p><button onclick="fetch('/cancelled',{keepalive:true});this.parentNode.hidden=true">İptal</button></div>
<h2>Ad</h2><ytcp-channel-editing-channel-name><input></ytcp-channel-editing-channel-name><button onclick="fetch('/saved').then(()=>this.remove())">Yayınla</button>""")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.replace("ROUND", "bad.hidden=false" if self.server.refuses else "").replace("@@", self.server.session).encode())

    def log_message(self, *_a):
        pass


class Opening(unittest.TestCase):
    """The whole way in a real Chromium with the real extension, on an imitation of Google's and YouTube's pages."""

    @classmethod
    def setUpClass(cls):
        cls.chrome = own_chrome.of(cls)

    def go(self, work, form=FORM, obeys=True, shows="", locked=False, refuses=False):
        chrome = self.chrome
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        srv.seen, srv.form, srv.session, srv.obeys, srv.shows, srv.locked, srv.refuses = [], form, "0", obeys, shows, locked, refuses
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        at = f"http://127.0.0.1:{srv.server_port}"
        o = yo.ChannelOpener(chrome.bridge, switcher=at + "/switcher", studio=at + "/studio", me=at + "/me/u/{n}/", signin=at + "/signin?authuser={n}{brand}&next={next}", add=at + "/add", pace=0.02)
        before = chrome.windows()
        try:
            return o.call(work(o), 120), srv.seen
        finally:
            o.call(o.end(), 60)
            self.assertEqual(srv.session, "0")                         # his own YouTube is with his own account again
            ins = [p for p in srv.seen if p.startswith("/signin")]
            self.assertTrue(not ins or "authuser=0&pageid=123&" in ins[-1], ins)      # and with the channel he had chosen there
            self.assertEqual(chrome.windows(), before)                 # and no window is left

    def test_a_new_channel(self):
        pic = Path(tempfile.mkdtemp()) / "p.png"
        self.addCleanup(shutil.rmtree, pic.parent, True)
        pic.write_bytes(b"x")

        async def work(o):
            return await o.accounts(), await o.open("oteki@gmail.com", {"name": "Zaman Kapsülü", "handle": "dolu"}, pic)
        (rows, got), seen = self.go(work)
        self.assertEqual(rows, [{"n": 0, "email": "fatmakahraman@gmail.com", "name": "Fatma Kahraman"}, {"n": 1, "email": "oteki@gmail.com", "name": "Öteki Hesap"}])
        self.assertEqual((got["id"], got["picture"]), (NEW, True))
        made = [p for p in seen if p.startswith("/made")]
        self.assertEqual(len(made), 1)                                 # one yes, one channel
        self.assertNotIn("Fatma", urllib.parse.unquote(made[0]))       # Google had filled in the owner's own name
        self.assertRegex(made[0], r"h=dolu\d+&f=0&o=false")           # a taken @name is changed; boxes outside the form are left alone

    def test_a_page_that_looks_different_is_not_guessed(self):
        async def work(o):
            with self.assertRaises(yo.PageError):
                await o.open("oteki@gmail.com", {"name": "X", "handle": "x"}, None)
        _none, seen = self.go(work, form="<p>Bambaşka bir sayfa</p>")
        self.assertFalse([p for p in seen if p.startswith("/made")])

    def test_the_wrong_account_is_never_worked_in(self):
        """YouTube stays with the owner's own account although the other one was asked for: nothing is opened, nothing is changed."""
        async def work(o):
            with self.assertRaisesRegex(yo.PageError, "hiçbir şey yapmadım"):
                await o.open("oteki@gmail.com", {"name": "X Kanal", "handle": "x"}, None)
            with self.assertRaisesRegex(yo.PageError, "hiçbir şey yapmadım"):
                await o.dress(A, name="Yeni", account="oteki@gmail.com")
        _none, seen = self.go(work, obeys=False)
        self.assertFalse([p for p in seen if p.startswith(("/made", "/saved"))])

    def test_a_button_that_takes_no_click(self):
        """Something lies over the buttons for good: the channel is opened all the same, once."""
        over = FORM + '<div style="position:fixed;inset:0;z-index:9999"></div>'
        got, seen = self.go(lambda o: o.open("oteki@gmail.com", {"name": "Zaman", "handle": "zaman"}, None), over)
        self.assertEqual((got["id"], len([p for p in seen if p.startswith("/made")])), (NEW, 1))

    def test_an_account_that_has_channels_already(self):
        """The tile is no button but plain text; the search box and 'Oluştur' at the top of YouTube are not the form's; what was there stays."""
        tile = FORM.replace("<button onclick=\"document.getElementById('d').hidden=false\">Kanal oluşturun</button>", "<div onclick=\"document.getElementById('d').hidden=false\"><span>Kanal oluştur</span></div>")
        self.assertNotEqual(tile, FORM)
        got, seen = self.go(lambda o: o.open("oteki@gmail.com", {"name": "Merak Kuşu", "handle": "merakkusu"}, None), tile)
        made = [urllib.parse.unquote(p) for p in seen if p.startswith("/made")]
        self.assertEqual((got["id"], got["name"], len(made)), (NEW, "Merak Kuşu", 1))
        self.assertIn("n=Merak Kuşu&h=merakkusu", made[0])
        self.assertFalse([p for p in seen if p.startswith(("/masthead", "/results"))])

    def test_another_channel_is_not_taken_for_the_new_one(self):
        async def work(o):
            o._studio = mock.AsyncMock(side_effect=AssertionError("eski kanala dokundu"))
            with self.assertRaisesRegex(yo.PageError, "Eski kanalım"):
                await o.open("oteki@gmail.com", {"name": "Merak Kuşu", "handle": "m"}, Path("/yok.png"))
        self.go(work, shows="Eski kanalım")

    def test_the_channels_of_every_account(self):
        async def work(o):
            return await o.look_in()
        rows, seen = self.go(work)
        self.assertEqual([(r["email"], r["inside"]) for r in rows], [("fatmakahraman@gmail.com", ["Kaşe ve Kupa"]), ("oteki@gmail.com", ["Kaşe ve Kupa"])])
        self.assertFalse([p for p in seen if p.startswith(("/made", "/as"))])      # only looked at

    def test_a_channel_whose_opening_nobody_saw(self):
        async def work(o):
            return await o.find("oteki@gmail.com", "kaşe ve kupa"), await o.find("oteki@gmail.com", "Hiç Açılmamış")
        (got, none), _seen = self.go(work, shows="Kaşe ve Kupa")
        self.assertEqual((got, none), (A, ""))

    def test_youtube_opens_no_more_today(self):
        full = FORM.replace("fetch('/made?n='", "document.body.insertAdjacentHTML('beforeend','<div role=dialog><h1>Hata</h1><p>Çok fazla kanal oluşturdunuz</p></div>');0&&fetch('/made?n='").replace(".then(()=>location", ";0&&(()=>location")
        self.assertNotIn(".then(()=>location", full)

        async def work(o):
            with self.assertRaisesRegex(yo.PageError, "Çok fazla kanal"):
                await o.open("oteki@gmail.com", {"name": "Yeni", "handle": "yeni"}, None)
        self.go(work, full)

    def test_the_page_that_deletes_a_channel(self):
        """As far as Google's page and no further; the channel is the one that was asked for."""
        async def work(o):
            return await o.leave(A, "Kaşe ve Kupa", "oteki@gmail.com")
        got, seen = self.go(work, shows="Kaşe ve Kupa")
        self.assertEqual(got, A)
        self.assertLess(seen.index("/as"), seen.index("/youtubeoptions"))
        self.assertNotIn("/deleted", seen)

        async def other(o):
            with self.assertRaisesRegex(yo.PageError, "hiçbir şey silinmedi"):
                await o.leave(A, "Kaşe ve Kupa", "oteki@gmail.com")
            with self.assertRaisesRegex(yo.PageError, "göremedim"):
                await o.leave(A, "Başka", "oteki@gmail.com")
        _none, seen = self.go(other, shows="Bambaşka Kanal")
        self.assertNotIn("/youtubeoptions", seen)

    def test_a_page_that_never_opens(self):
        async def work(o):
            o.me = "http://127.0.0.1:9/u/{n}/"
            with self.assertRaisesRegex(yo.PageError, "sayfası açılmadı"):
                await o.accounts()
        self.go(work)

    def test_an_account_that_is_not_there(self):
        async def work(o):
            with self.assertRaises(yo.PageError):
                await o.open("yok@gmail.com", {"name": "X Kanal", "handle": "x"}, None)
        _none, seen = self.go(work)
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
        self.assertEqual([p for p in seen if p in ("/round", "/banner", "/watermark", "/searched")], ["/round"])

    def test_a_picture_studio_does_not_take(self):
        """31.12.2026: Studio's own "Hata" stood there and FRIDAY waited for "Yayınla"."""
        pic = Path(tempfile.mkdtemp()) / "p.png"
        self.addCleanup(shutil.rmtree, pic.parent, True)
        pic.write_bytes(b"x")

        async def work(o):
            with self.assertRaisesRegex(yo.PageError, "98 x 98"):
                await o.dress(A, picture=pic)
        _none, seen = self.go(work, refuses=True)
        self.assertIn("/cancelled", seen)
        self.assertNotIn("/saved", seen)

    def test_studio_that_shuts_the_door(self):
        """Another channel is chosen in this account: Studio's address stays, its page says 'izniniz yok'. The right channel is chosen first."""
        pic = Path(tempfile.mkdtemp()) / "p.png"
        self.addCleanup(shutil.rmtree, pic.parent, True)
        pic.write_bytes(b"x")
        got, seen = self.go(lambda o: o.dress(NEW, picture=pic, account="oteki@gmail.com"), shows="Kaşe ve Kupa", locked=True)
        self.assertEqual((got, "/as" in seen), (["profil resmi"], True))

        async def alone(o):
            with self.assertRaises(yo.PageError):
                await o.dress(NEW, picture=pic)
        _none, seen = self.go(alone, locked=True)
        self.assertFalse([p for p in seen if p in ("/round", "/saved")])


BRAND = {"name": "Zaman Kapsülü", "handle": "zamankapsulu", "theme": "tarih", "format": "tarih", "kids": False, "slogan": "Geçmiş burada", "about": "Tarih videoları.", "keywords": ["tarih"], "country": "TR"}


ROWS = [{"n": 0, "email": "fatmakahraman@gmail.com", "name": "Fatma Kahraman"}, {"n": 1, "email": "b@gmail.com", "name": "B"}]


class NewChannel(Kept):
    def test_designed_shown_and_opened_after_one_yes(self):
        from core import confirm
        from core import video_studio as vs
        asked, opened, said = [], [], []
        pics = {"round": self.dir / "profil.png", "banner": self.dir / "banner.jpg"}
        with mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(vs, "engine_ready", lambda: True), mock.patch.object(yb, "design", lambda *_a, **_k: dict(BRAND)), mock.patch.object(yb, "as_text", lambda _b: "tasarım"), \
                mock.patch.object(yb, "folder_for", lambda _b: self.dir), mock.patch.object(yb, "draw", lambda *_a, **_k: pics), mock.patch.object(yo, "accounts", lambda *_a: ROWS), \
                mock.patch.object(yo, "open_channel", lambda acc, *_a: opened.append(acc) or {"id": NEW, "name": "Zaman Kapsülü", "account": acc, "picture": True, "right": True}), mock.patch.object(confirm, "request", lambda *a: asked.append(a) or "SORULDU"):
            self.assertIn("[STARTED]", ys.run({"action": "new_channel"}, None, said.append))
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
        self.assertEqual(opened, ["b@gmail.com"])                      # never the owner's own
        self.assertEqual(ys._book()["mine"], ["fatmakahraman@gmail.com"])
        self.assertEqual((ys._book()["plans"][NEW]["account"], ys._book()["plans"][NEW]["opened"]), ("b@gmail.com", True))

    def test_only_his_own_account_asks_for_another(self):
        from core import video_studio as vs
        known = []
        with mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(vs, "engine_ready", lambda: True), mock.patch.object(yo, "accounts", lambda *_a: ROWS[:1]), \
                mock.patch.object(yo, "another", lambda k, *_a: known.append(k) or (_ for _ in ()).throw(yo.PageError("giriş yapılmadı"))), mock.patch.object(yb, "design", lambda *_a, **_k: self.fail("kendi hesabıyla devam etti")):
            ys.run({"action": "new_channel"})
            self.over()
        self.assertEqual((known, ys._job["state"]), ([["fatmakahraman@gmail.com"]], "failed"))

    def test_his_own_channel_is_left_alone(self):
        with mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(ys, "_begin", lambda *_a, **_k: self.fail("dokundu")):
            self.assertIn("dokunmuyorum", ys.run({"action": "brand", "topic": "tarih"}))
        with mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(ys, "_begin", lambda *_a, **_k: True):
            self.assertIn("[STARTED]", ys.run({"action": "brand", "topic": "tarih", "own": True}))

    def test_accounts_are_marked(self):
        ys._seen(ROWS)
        ys.run({"action": "accounts", "account": "b@gmail.com", "mine": True})
        self.assertEqual(ys._own(ROWS), [r["email"] for r in ROWS])
        ys.run({"action": "accounts", "account": "b@gmail.com", "mine": False})
        self.assertEqual(ys._own(ROWS), ["fatmakahraman@gmail.com"])

    def test_nothing_of_the_owner_on_the_channel(self):
        mine, prompts = yb.words_of(ROWS, "Fatma"), []

        def ask(prompt):
            prompts.append(prompt)
            return {"name": ["Fatma'nın Masalları", "Kahraman Kaşif", "Pıtırcık Orman"][len(prompts) - 1], "about": "Masallar.", "kids": True}
        b = yb.design("", ask=ask, taken=lambda _n: False, mine=mine)
        self.assertEqual((b["name"], b["cast"]), ("Pıtırcık Orman", [{"kind": "fox"}]))
        self.assertIn("a channel for children", prompts[0])

    def test_leave_for_another_channel_is_not_taken(self):
        before = json.loads(json.dumps(self.cfg))
        with mock.patch.object(yc, "_post_token", lambda _f: {"access_token": "t", "refresh_token": "r", "scope": yc.SCOPE}), \
                mock.patch.object(yc, "_call", lambda *_a, **_k: {"items": [{"id": A, "snippet": {"title": "Bir"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]}):
            def press(url):
                q = dict(urllib.parse.parse_qsl(url.split("?", 1)[1]))
                self.assertEqual(q["login_hint"], "b@gmail.com")
                threading.Thread(target=lambda: urllib.request.urlopen(f"{q['redirect_uri']}/?code=c&state={q['state']}").read()).start()
            with self.assertRaises(yc.WrongChannel):
                yc.sign_in(press, 20, expect=NEW, account="b@gmail.com")
        self.assertEqual(self.cfg, before)

    def test_a_page_that_will_never_answer_is_not_waited_for(self):
        began = time.monotonic()
        with self.assertRaisesRegex(yc.ChannelError, "yayınla"):
            yc.sign_in(lambda _u: None, 60, expect=NEW, trouble=lambda: "Uygulamayı yayınla")
        self.assertLess(time.monotonic() - began, 10)


class Look(unittest.TestCase):
    """YouTube that shows a change only some looks later."""
    def put_on(self, *, late: int, alone: bool = True, never: bool = False):
        true = {"channel": {"title": "Kaşe"}, "image": {}}
        shown, clock = [json.loads(json.dumps(true))], [0.0]

        def call(method, path, *, body=None, **_k):
            if method == "GET":
                shown.append(json.loads(json.dumps(true)))
                b = {"channel": {"title": "Kaşe"}, "image": {}} if never else shown[max(0, len(shown) - 1 - late)]
                return {"items": [{"id": NEW, "snippet": {"title": "Kaşe"}, "brandingSettings": b}]}
            if method == "POST":
                if alone:
                    true["image"] = {"bannerExternalUrl": "https://b"}
                return {"url": "https://b"}
            true["channel"] = dict(body["brandingSettings"]["channel"])  # whatever is left out is gone
            true["image"].update(body["brandingSettings"].get("image") or {})
            return {}
        pic = Path(tempfile.mkdtemp()) / "b.jpg"
        self.addCleanup(shutil.rmtree, pic.parent, True)
        pic.write_bytes(b"x")
        with mock.patch.object(yc, "_call", call), mock.patch.object(yc.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), mock.patch.object(yc.time, "monotonic", lambda: clock[0]):
            took = yc.dress(description="Ülkeleri\ntanıtır.", keywords=["ülke", "okul eşyası"], country="TR", banner=pic)
        return took, true

    def test_a_slow_youtube_keeps_the_texts(self):
        for late, alone in ((0, True), (4, True), (4, False), (8, False)):
            took, true = self.put_on(late=late, alone=alone)
            self.assertEqual((true["channel"]["description"], true["image"].get("bannerExternalUrl")), ("Ülkeleri\ntanıtır.", "https://b"), (late, alone))
            self.assertEqual((took, true["channel"]["defaultLanguage"]), (["hakkında yazısı", "anahtar kelimeler", "ülke", "banner"], "tr"))

    def test_what_is_not_seen_is_not_claimed(self):
        self.assertEqual(self.put_on(late=0, never=True)[0], [])


class Stuck(unittest.TestCase):
    """What the owner reads when a page does not answer."""
    def job(self, *ends):
        turns, new = iter(ends), []

        async def work(_o, told):
            told("Google hesaplarına bakılıyor")
            end = next(turns)
            if end == "slow":
                await asyncio.sleep(30)
            if end == "gone":
                raise BridgeError("Chrome 'open' işlemine zamanında cevap vermedi.")
            return end
        with mock.patch.object(yo, "_leave", lambda _o: new.append(1)):
            return yo._do(work, 0.3, "bakma", turns=len(ends)), new

    def test_tried_once_more(self):
        for bad in ("slow", "gone"):
            self.assertEqual(self.job(bad, "tamam"), ("tamam", [1, 1]))      # put away after each try

    def test_the_step_is_named(self):
        for bad in ("slow", "gone"):
            with self.assertRaisesRegex(yo.PageError, "'Google hesaplarına bakılıyor' adımında durdum: sayfa zamanında cevap vermedi"):
                self.job(bad)
        self.assertFalse(yo.opener().busy.locked())

    def test_a_closed_window_is_said(self):
        async def work(_o, _told):
            raise BridgeError("Chrome: pencere yok: youtube-channel")
        with mock.patch.object(yo, "_leave"), self.assertRaisesRegex(yo.PageError, "Chrome penceresi kapandı"):
            yo._do(work, 5, "bakma")

    def test_a_deaf_page_is_no_error_while_waiting(self):
        async def deaf(_o):
            await asyncio.sleep(60)
        with mock.patch.object(yo.ChannelOpener, "trouble", deaf), mock.patch.object(yo.ChannelOpener, "call", side_effect=TimeoutError):
            self.assertEqual((yo.trouble(), yo.put_away()), ("", None))


class Sturdy(Kept):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg yok")
    def test_a_broken_film_is_noticed(self):
        from core import video_studio as vs

        def film(name, picture, sound, long=4):
            out = self.dir / name
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"{picture}:d={long}", "-f", "lavfi", "-i", f"{sound}:d={long}", "-shortest", "-pix_fmt", "yuv420p", str(out)], check=True)
            return out
        self.assertEqual(vs.broken(film("a.mp4", "testsrc=s=320x180:r=10", "sine=f=400"), 4), "")
        self.assertIn("saniye", vs.broken(self.dir / "a.mp4", 20))
        self.assertIn("boş", vs.broken(film("b.mp4", "color=black:s=320x180:r=10", "sine=f=400"), 4))
        self.assertIn("kısık", vs.broken(film("c.mp4", "testsrc=s=320x180:r=10", "anullsrc=r=44100"), 4))

    def test_reading_is_tried_again_but_a_deed_is_not(self):
        tried = []

        class Http:
            @staticmethod
            def request(method, *_a, **_k):
                tried.append(method)
                raise OSError("ağ yok")
        with mock.patch.object(yc, "_http", lambda: Http), mock.patch.object(yc, "_bearer", lambda *_a: "t"), mock.patch.object(yc.time, "sleep", lambda _s: None):
            for m in ("GET", "POST"):
                with self.assertRaises(yc.ChannelError):
                    yc._call(m, "x")
        self.assertEqual((tried.count("GET"), tried.count("POST")), (3, 1))


if __name__ == "__main__":
    unittest.main()
