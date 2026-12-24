"""A web page is read for its words: whole, in order, in its own letters, without what stands around them."""
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from core import page_text, page_watch, sources
from core.tasks import web

LONG = "Yapı ruhsatı için başvuru sahibinin imar durumu belgesi, aplikasyon krokisi ve zemin etüdü raporunu ilgili müdürlüğe vermesi gerekir. "


def page(body, head="", enc="utf-8"):
    return f"<html><head>{head}</head><body>{body}</body></html>".encode(enc)


class Words(unittest.TestCase):
    def test_the_article_without_what_surrounds_it(self):
        got = page_text.read(page(f"""<nav>Ana sayfa Hakkımızda</nav><div class="cookie-bar"><p>Çerezleri kabul edin, size daha iyi hizmet verelim, teşekkürler.</p></div>
            <div class="wrap"><div class="icerik"><h1>Ruhsat</h1><p>{LONG * 3}</p><h2>Belgeler</h2><ul><li>Tapu</li><li><p>Çap</p></li></ul><p>{LONG}<br>Son satır.</p></div>
            <div class="sidebar"><ul><li><a href=1>Bağlantı bir uzun adı</a></li><li><a href=2>Bağlantı iki uzun adı</a></li></ul></div></div>
            <div id="yorumlar"><p>{'Ben de aynı sorunu yaşadım, çok uzun sürdü, bilginize. ' * 4}</p></div><footer>Telif</footer>""", "<title>Ruhsat</title>")).text
        self.assertEqual(got.splitlines()[0], "## Ruhsat")
        self.assertIn("\n## Belgeler\n- Tapu\n- Çap\n", got)
        self.assertEqual(got.splitlines()[-1], "Son satır.")
        for out in ("Hakkımızda", "Çerez", "Bağlantı", "aynı sorunu", "Telif"):
            self.assertNotIn(out, got)

    def test_a_page_that_is_one_big_form(self):
        got = page_text.read(page(f"<form id=aspnetForm><input value=x><div id=ctl00><table><tr><td><span>Duyuru</span><div><p>{LONG * 4}</p></div></td></tr></table></div></form>")).text
        self.assertIn("aplikasyon krokisi", got)

    def test_the_first_article_is_not_always_the_one(self):
        small = "".join(f"<article><h3><a href=/{n}>Başka haber {n}</a></h3><p>Kısa bir özet cümlesi burada durur, tıklayın lütfen.</p></article>" for n in range(4))
        got = page_text.read(page(f"{small}<div><p>{LONG * 9}</p></div>")).text
        self.assertIn("zemin etüdü", got)
        self.assertNotIn("Başka haber", got)

    def test_a_list_of_announcements_is_kept(self):
        rows = "".join(f"<li><a href=/{n}>{n}. duyuru: sınav takvimi ve kayıt günleri</a></li>" for n in range(12))
        raw = page(f"<h1>Duyurular</h1><ul>{rows}</ul>")
        for text in (page_text.read(raw).text, page_text.whole(raw)):
            self.assertEqual(text.count("sınav takvimi"), 12)

    def test_small_signs_and_tables(self):
        got = page_text.read(page(f"<div><p>{LONG * 3}</p><table><tr><th>Oda</th><th>Alan (m<sup>2</sup>)</th></tr><tr><td>Salon</td><td>32,<b>5</b></td></tr></table><p>Emsal 1,50 ve H<sub>2</sub>O, <b>K</b>at 3.</p><pre>a\n  b</pre></div>")).text
        for line in ("Oda | Alan (m²)", "Salon | 32,5", "Emsal 1,50 ve H2O, Kat 3.", "a", "  b"):
            self.assertIn(line, got.splitlines())

    def test_letters(self):
        body = "Işık, şömine, ağaç, İzmir"
        for enc, head, said in (("utf-8", "", ""), ("cp1254", "", ""), ("cp1254", "<meta charset=windows-1254>", ""), ("cp1254", "<meta http-equiv=Content-Type content='text/html; charset=iso-8859-9'>", ""),
                                ("cp1254", "", "iso-8859-9"), ("utf-8", "", "iso-8859-1"), ("utf-16", "", "")):
            with self.subTest(enc=enc, head=head, said=said):
                self.assertEqual(page_text.read(page(f"<p>{body}</p>", head, enc), said).text, body)

    def test_what_the_head_says(self):
        data = '<script type="application/ld+json">{"@graph":[{"@type":"NewsArticle","datePublished":"2026-03-05T10:00","author":[{"name":"Ayşe Yılmaz"}],"articleBody":"' + LONG * 4 + '"}]}</script>'
        got = page_text.read(page("<div id=root></div>", data + "<title>Emsal - Gazete</title>"))
        self.assertEqual((got.title, got.published, got.author), ("Emsal - Gazete", "2026-03-05T10:00", "Ayşe Yılmaz"))
        self.assertIn("aplikasyon krokisi", got.text)                   # a page built by a script

    def test_nothing_breaks_it(self):
        for raw in (b"", b"<", b"\0\0", b"<html>", b"<p" * 9, ("<div>" * 9000 + "derin").encode(), b"<table><tr><td>" * 900, b"<script>x", "yalnız yazı".encode()):
            page_text.read(raw)
            page_text.whole(raw)
        self.assertIn("derin", page_text.whole(("<div>" * 200 + "derin").encode()))


class Fetched(unittest.TestCase):
    def fetch(self, raw, kind):
        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_a):
                pass
        server = HTTPServer(("127.0.0.1", 0), Site)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with patch.object(web, "check_url", lambda u: u):
            return web.fetch_document(f"http://127.0.0.1:{server.server_port}/")

    def test_a_server_that_says_nothing_of_its_letters(self):
        self.assertIn("başvuru sahibinin", self.fetch(page(f"<p>{LONG}</p>"), "text/html")["text"])        # was "baÅŸvuru"
        self.assertIn("başvuru sahibinin", self.fetch(page(f"<p>{LONG}</p>", enc="cp1254"), "text/html")["text"])
        self.assertEqual(self.fetch("Işık şöyle".encode(), "text/plain")["text"], "Işık şöyle")

    def test_the_tools_answer_says_when_it_was_written(self):
        doc = self.fetch(page(f"<p>{LONG}</p>", "<meta property=article:published_time content=2026-03-05><meta name=author content='Ayşe Yılmaz'>"), "text/html; charset=utf-8")
        self.assertIn("PUBLISHED: 2026-03-05\nAUTHOR: Ayşe Yılmaz", web.format_page(doc))


class Users(unittest.TestCase):
    def test_a_watched_page_is_not_news_because_the_reader_changed(self):
        text = "Sınav takvimi yayımlandı bugün\nKayıt günleri belli oldu artık"
        watch = {"seen": ["eski"], "last": ["Eski kesim satırı burada"], "shapes": []}
        self.assertEqual(page_watch.compare(watch, text), "")
        self.assertEqual(page_watch.compare(watch, text), "")
        self.assertIn("Yeni duyuru", page_watch.compare(watch, text + "\nYeni duyuru: jüri günü değişti"))
        price = {"about": "ampul", "seen": ["x"], "last": ["Ampul 9W — 120 TL"]}
        self.assertEqual(page_watch.compare(dict(price), "Ampul 9W | 120 TL"), "")
        self.assertIn("değişti", page_watch.compare(dict(price), "Ampul 9W | 99 TL"))

    def test_a_source_has_the_author_and_year_the_page_gives(self):
        for author, want in (("Ayşe Yılmaz", [{"family": "Yılmaz", "given": "Ayşe"}]), ("Haber Merkezi", []), ("https://x.com/a", []), ("", [])):
            with patch("core.tasks.web.fetch_document", return_value={"title": "Emsal nedir", "text": "x", "url": "u", "author": author, "published": "2026-03-05"}):
                got = sources.by_url("https://gazete.com/a")
            self.assertEqual((got["authors"], got["year"]), (want, 2026))


if __name__ == "__main__":
    unittest.main()
