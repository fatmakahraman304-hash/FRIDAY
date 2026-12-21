"""Web Stüdyosu: brief → page → browser check → fix → versions → served preview."""
import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from core import web_studio as ws

GOOD = """<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Kahraman Mimarlık</title>
<style>body{margin:0;font-family:sans-serif}section{padding:40px}</style></head>
<body><header><h1>Kahraman Mimarlık</h1></header>
<section><h2>Projeler</h2><p>Konut, ofis ve iç mimarlık projelerinde yirmi yıllık deneyim. İstanbul ve Bükreş'te
tasarladığımız yapılar ışığı, malzemeyi ve insanı merkeze alıyor.</p></section>
<script>document.querySelector('h1').dataset.ok='1'</script></body></html>"""

BROKEN = GOOD.replace("<script>document.querySelector('h1').dataset.ok='1'</script>",
                      "<script>undefinedFunction()</script><div style='width:900px'>geniş</div>")


class Ask:
    """A fake model: first the brief, then pages in order."""

    def __init__(self, *pages):
        self.pages = list(pages)
        self.prompts = []

    def __call__(self, prompt, tier=None):
        self.prompts.append(prompt)
        if "JSON design brief" in prompt:
            return json.dumps({"name": "Kahraman Mimarlık", "language": "Turkish", "sections": [],
                               "hero_image": ""})
        return "```html\n" + self.pages.pop(0) + "\n```"


def _has_browser():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


HAVE_BROWSER = _has_browser()


class PureTests(unittest.TestCase):
    def test_extract_html_from_fences_and_prose(self):
        self.assertTrue(ws.extract_html("Here:\n```html\n" + GOOD + "\n```\nenjoy").startswith("<!doctype"))
        self.assertTrue(ws.extract_html("blah " + GOOD + " blah").rstrip().endswith("</html>"))
        self.assertEqual(ws.extract_html("no page here"), "")

    def test_static_problems(self):
        self.assertEqual(ws.static_problems(GOOD), [])
        bad = GOOD.replace('<meta name="viewport" content="width=device-width, initial-scale=1">', "")
        bad = bad.replace("</head>", '<script src="https://cdn.example.com/x.js"></script></head>')
        bad = bad.replace("Projeler", "Lorem ipsum")
        probs = " | ".join(ws.static_problems(bad))
        self.assertIn("viewport", probs)
        self.assertIn("cdn.example.com", probs)
        self.assertIn("lorem", probs)
        fonts = GOOD.replace("</head>", '<link href="https://fonts.googleapis.com/css2?family=Inter" rel="stylesheet"></head>')
        self.assertEqual(ws.static_problems(fonts), [])

    def test_slug_and_versions_and_undo(self):
        self.assertEqual(ws.slug("Kahraman Mimarlık Ofisi!"), "kahraman-mimarlik-ofisi")
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "s"
            d.mkdir()
            ws.save_version(d, "one")
            ws.save_version(d, "two")
            self.assertEqual((d / "index.html").read_text(), "two")
            self.assertTrue(ws.undo(d))
            self.assertEqual((d / "index.html").read_text(), "one")
            self.assertFalse(ws.undo(d))


@unittest.skipUnless(HAVE_BROWSER, "headless browser not available")
class BuildTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)

    def tearDown(self):
        with ws._srv_lock:
            if ws._srv["server"] is not None:
                ws._srv["server"].shutdown()
                ws._srv.update(server=None, root=None)
        self.t.cleanup()

    def test_build_checks_serves_and_keeps_a_version(self):
        stages = []
        res = ws.build("mimarlık ofisi sitesi", root=self.root, ask=Ask(GOOD), images=False, stage=stages.append)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["problems"], [])
        self.assertIn("kontrol ediliyor", stages)
        d = Path(res["dir"])
        self.assertEqual(len(ws.versions(d)), 1)
        self.assertTrue((d / "onizleme.png").is_file())
        body = urllib.request.urlopen(res["url"], timeout=5).read().decode()
        self.assertIn("Kahraman Mimarlık", body)
        self.assertTrue(res["url"].startswith("http://127.0.0.1:"))

    def test_browser_errors_go_back_to_the_model_once(self):
        ask = Ask(BROKEN, GOOD)
        res = ws.build("x", root=self.root, ask=ask, images=False)
        self.assertTrue(res["ok"])
        self.assertEqual(res["problems"], [])
        fix_prompt = ask.prompts[-1]
        self.assertIn("JavaScript", fix_prompt)
        self.assertIn("yana taşıyor", fix_prompt)
        self.assertIn("dataset.ok", (Path(res["dir"]) / "index.html").read_text("utf-8"))

    def test_revise_changes_and_undo_returns(self):
        res = ws.build("x", root=self.root, ask=Ask(GOOD), images=False)
        d = Path(res["dir"])
        ask = Ask(GOOD.replace("Projeler", "Seçili İşler"))
        r2 = ws.revise(d, "başlığı değiştir", root=self.root, ask=ask)
        self.assertTrue(r2["ok"])
        self.assertIn("CURRENT index.html", ask.prompts[0])
        self.assertIn("Seçili İşler", (d / "index.html").read_text("utf-8"))
        self.assertTrue(ws.undo(d))
        self.assertIn("Projeler", (d / "index.html").read_text("utf-8"))


class PluginTests(unittest.TestCase):
    def test_create_returns_at_once_and_reports_through_the_hud(self):
        from plugins import web_studio as plug

        class Player:
            def __init__(self):
                self.cards, self.web, self.logs = [], [], []

            def show_hud(self, c):
                self.cards.append(c)

            def show_web(self, url, title):
                self.web.append((url, title))

            def write_log(self, t):
                self.logs.append(t)

        player = Player()
        fake = {"ok": True, "url": "http://127.0.0.1:1/x/index.html", "dir": "/tmp/x", "name": "X", "note": ""}
        with mock.patch.object(ws, "build", side_effect=lambda *a, **k: time.sleep(0.2) or fake):
            t0 = time.monotonic()
            out = plug.run({"action": "create", "prompt": "bir site"}, player=player)
            self.assertLess(time.monotonic() - t0, 0.15)
            self.assertIn("arka planda", out)
            end = time.monotonic() + 3
            while time.monotonic() < end and not player.web:
                time.sleep(0.02)
        self.assertEqual(player.web[0][0], fake["url"])
        self.assertEqual(player.cards[-1]["state"], "ok")
        self.assertIn("hazır", plug.run({"action": "status"}))

    def test_never_raises(self):
        from plugins import web_studio as plug
        with mock.patch.object(ws, "list_sites", side_effect=RuntimeError("boom")):
            self.assertIn("hata", plug.run({"action": "list"}))


if __name__ == "__main__":
    unittest.main()


GAME = """<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Yıldız Avcısı</title>
<style>html,body{margin:0;height:100%;background:#02070d}canvas{display:block}</style></head><body>
<canvas id="c"></canvas><script>
const c=document.getElementById('c'),g=c.getContext('2d');let W,H,t=0,x=100,on=false,score=0;
function rs(){W=c.width=innerWidth;H=c.height=innerHeight}addEventListener('resize',rs);rs();
addEventListener('keydown',e=>{if(e.key==='Enter')on=true;if(e.key==='ArrowRight')x+=20;});
addEventListener('pointerdown',()=>on=true);
function loop(ts){t+=1;g.fillStyle='#02070d';g.fillRect(0,0,W,H);g.fillStyle='#35d4ff';
g.beginPath();g.arc(x+Math.sin(t/10)*50,H/2,40,0,7);g.fill();g.fillStyle='#fff';g.font='30px sans-serif';
g.fillText(on?'Skor '+(score++):'Başlamak için Enter',40,60);requestAnimationFrame(loop)}requestAnimationFrame(loop);
</script></body></html>"""

FROZEN = GAME.replace("requestAnimationFrame(loop)}requestAnimationFrame(loop);", "}loop(0);")


class GameAsk(Ask):
    def __call__(self, prompt, tier=None):
        self.prompts.append(prompt)
        if "JSON design brief" in prompt:
            return json.dumps({"name": "Yıldız Avcısı", "genre": "arcade"})
        return self.pages.pop(0)


@unittest.skipUnless(HAVE_BROWSER, "headless browser not available")
class GameTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name) / "Oyunlar"

    def tearDown(self):
        with ws._srv_lock:
            if ws._srv["server"] is not None:
                ws._srv["server"].shutdown()
                ws._srv.update(server=None, root=None)
        self.t.cleanup()

    def test_a_game_is_played_checked_and_served(self):
        ask = GameAsk(GAME)
        res = ws.build("uzay oyunu", root=self.root, ask=ask, kind="game")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["problems"], [])
        self.assertIn("PLAYABLE browser game", ask.prompts[1])
        brief = json.loads((Path(res["dir"]) / "brief.json").read_text("utf-8"))
        self.assertEqual(brief["kind"], "game")
        self.assertIn("/Oyunlar/", res["url"])
        self.assertIn("Yıldız Avcısı", urllib.request.urlopen(res["url"], timeout=5).read().decode())

    def test_a_frozen_game_goes_back_for_a_fix(self):
        ask = GameAsk(FROZEN, GAME)
        res = ws.build("uzay oyunu", root=self.root, ask=ask, kind="game")
        self.assertTrue(res["ok"])
        self.assertIn("hareket etmiyor", ask.prompts[-1])
        self.assertIn("requestAnimationFrame(loop)}", (Path(res["dir"]) / "index.html").read_text("utf-8"))

    def test_game_check_finds_errors(self):
        p = Path(self.t.name) / "g.html"
        p.write_text(GAME.replace("let W,H", "boom();let W,H"), "utf-8")
        probs, _ = ws.game_check(p)
        self.assertTrue(any("JavaScript" in x for x in probs), probs)


class CompletePageTests(unittest.TestCase):
    def test_a_cut_off_page_is_continued_and_joined(self):
        half = GOOD.index("<section>")
        parts = ["```html\n" + GOOD[:half], GOOD[half - 30:half + 200], GOOD[half + 200:]]
        calls = []

        def ask(p, tier=None):
            calls.append(p)
            return parts.pop(0)
        page = ws.complete_page(ask, "make it")
        self.assertEqual(page.strip(), GOOD.strip())
        self.assertEqual(len(calls), 3)
        self.assertIn("Continue EXACTLY", calls[1])

    def test_empty_and_prose_replies_say_why(self):
        self.assertEqual(ws.complete_page(lambda p: "", "x"), "")
        self.assertIn("cevap vermedi", ws.last_reply["why"])
        self.assertEqual(ws.complete_page(lambda p: "Üzgünüm, bunu yapamam.", "x"), "")
        self.assertIn("Üzgünüm", ws.last_reply["why"])

    def test_build_reports_the_reason(self):
        with tempfile.TemporaryDirectory() as t:
            res = ws.build("x", root=Path(t), ask=Ask("Sorry, I can only describe it."), images=False,
                           check=lambda *a: ([], ""))
        self.assertFalse(res["ok"])
        self.assertIn("Sorry", res["note"])


class GeminiWriterTests(unittest.TestCase):
    def test_gemini_in_the_owners_chrome_writes_when_connected(self):
        from core import gemini_web
        with mock.patch.object(gemini_web, "ask_code", return_value="```html\n" + GOOD + "```") as g, \
                mock.patch.object(ws, "_model_text") as local:
            out = ws._page_text("make it")
        self.assertIn("Kahraman", out)
        local.assert_not_called()
        self.assertIn("ONE ```html", g.call_args[0][0])
        self.assertIn("Gemini", ws.last_writer["who"])

    def test_falls_back_to_fridays_model(self):
        from core import gemini_web
        with mock.patch.object(gemini_web, "ask_code", return_value=""), \
                mock.patch.object(ws, "_model_text", return_value=GOOD) as local:
            self.assertEqual(ws._page_text("make it"), GOOD)
        local.assert_called_once()
        self.assertIn("FRIDAY", ws.last_writer["who"])


class DownloadPictureTests(unittest.TestCase):
    def test_download_copies_into_downloads(self):
        from plugins import generate_image as gi
        from core import image_studio
        with tempfile.TemporaryDirectory() as home:
            pic = Path(home) / "kale.png"
            pic.write_bytes(b"\x89PNG....")
            with mock.patch.object(Path, "home", return_value=Path(home)), \
                    mock.patch.object(image_studio, "last_image", return_value=pic):
                out = gi.run({"mode": "download"})
                out2 = gi.run({"mode": "download"})
            self.assertIn("kale.png", out)
            self.assertTrue((Path(home) / "Downloads" / "kale.png").is_file())
            self.assertIn("kale-2.png", out2)


class ArenaRouteTests(unittest.TestCase):
    def test_build_uses_arena_and_keeps_both_designs(self):
        from core import arena_web
        res = {"ok": True, "url": "https://arena.ai/c/1",
               "previews": {"A": "https://a.example/x", "B": "https://b.example/y"}, "note": ""}
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(arena_web, "available", return_value=True), \
                mock.patch.object(arena_web, "build", return_value=res) as b:
            out = ws.build("mimarlık ofisi sitesi", root=Path(t))
            self.assertTrue(out["ok"])
            self.assertEqual(out["url"], "https://a.example/x")
            self.assertIn("Arena", out["note"])
            self.assertIn("REQUEST: mimarlık ofisi sitesi", b.call_args[0][0])
            d = Path(out["dir"])
            self.assertEqual(ws.arena_info(d)["previews"]["B"], "https://b.example/y")
            self.assertIn("https://a.example/x", (d / "index.html").read_text("utf-8"))
            # a change goes to the same Arena conversation
            with mock.patch.object(arena_web, "build", return_value=res) as b2:
                ws.revise(d, "başlığı büyüt")
            self.assertEqual(b2.call_args[1]["conversation"], "https://arena.ai/c/1")

    def test_arena_failure_is_reported_not_handed_to_gemini(self):
        """The owner wants sites from Arena: a failure is said, Gemini is not used behind their back."""
        from core import arena_web
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(arena_web, "available", return_value=True), \
                mock.patch.object(arena_web, "build", return_value={"ok": False, "note": "giriş yok"}), \
                mock.patch.object(ws, "_page_text", side_effect=AssertionError("Gemini kullanılmamalı")), \
                mock.patch.object(ws, "_gemini_fallback_allowed", return_value=False):
            out = ws.build("x", root=Path(t), images=False)
        self.assertFalse(out["ok"])
        self.assertIn("Arena yapamadı", out["note"])
        self.assertIn("Gemini'ye geçmedim", out["note"])

    def test_bridge_missing_is_prepared_then_reported(self):
        from core import arena_web, chrome_bridge
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(arena_web, "available", return_value=False), \
                mock.patch.object(chrome_bridge, "ensure", return_value=False) as ensure, \
                mock.patch.object(chrome_bridge, "why_not", return_value="Chrome kapalı."), \
                mock.patch.object(ws, "_gemini_fallback_allowed", return_value=False):
            out = ws.build("x", root=Path(t), images=False)
        ensure.assert_called_once()                       # FRIDAY tried to open Chrome with the bridge first
        self.assertFalse(out["ok"])
        self.assertIn("Chrome kapalı", out["note"])

    def test_gemini_only_when_asked_or_set(self):
        from core import arena_web
        for kw, allowed in (({"engine": "gemini"}, False), ({}, True)):
            with tempfile.TemporaryDirectory() as t, \
                    mock.patch.object(arena_web, "available", return_value=True), \
                    mock.patch.object(arena_web, "build", return_value={"ok": False, "note": "giriş yok"}) as ab, \
                    mock.patch.object(ws, "_page_text", return_value="```html\n" + GOOD + "```"), \
                    mock.patch.object(ws, "browser_check", return_value=([], "")), \
                    mock.patch.object(ws, "_gemini_fallback_allowed", return_value=allowed):
                out = ws.build("x", root=Path(t), images=False, **kw)
            self.assertTrue(out["ok"], kw)
            if kw:
                ab.assert_not_called()                    # "Gemini ile yap": Arena is not even opened
