"""core/web_studio.py: a whole page from a model, the checks, the versions. How a site is made: test_code_chat_arena.py."""
import tempfile
import unittest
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

@unittest.skipUnless(HAVE_BROWSER, "headless browser not available")
class GameTests(unittest.TestCase):
    def test_game_check_finds_errors(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "g.html"
            p.write_text(GAME.replace("let W,H", "boom();let W,H"), "utf-8")
            probs, _ = ws.game_check(p)
            self.assertTrue(any("JavaScript" in x for x in probs), probs)
            p.write_text(GAME.replace("requestAnimationFrame(loop)}requestAnimationFrame(loop);", "}loop(0);"), "utf-8")
            self.assertTrue(any("hareket etmiyor" in x for x in ws.game_check(p)[0]))
            p.write_text(GAME, "utf-8")
            self.assertEqual(ws.game_check(p)[0], [])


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


if __name__ == "__main__":
    unittest.main()
