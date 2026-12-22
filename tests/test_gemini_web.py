"""Gemini web image making: account rotation, limits, and the real driver on an imitation page.

The driver runs against a small local copy of Gemini's page (no internet, no
Google account): /u/0 answers "limit reached", /u/1 draws a picture, any other
number is sent back to /u/0 like Google does. Playwright's own Chromium is used.
"""
import asyncio
import http.server
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import gemini_web

_PAGE = r"""<!doctype html><html><body>
<rich-textarea style="display:none"><div class="ql-editor" contenteditable="true" role="textbox"></div></rich-textarea>
<div style="position:fixed;inset:0;z-index:9;background:transparent"></div>
<rich-textarea><div class="ql-editor" contenteditable="true" role="textbox"></div></rich-textarea>
<button aria-label="Send message" class="send-button" onclick="go()">send</button>
<script>document.querySelectorAll('.ql-editor')[1].addEventListener('keydown', e => { if (e.key === 'Enter') go(); });
document.querySelectorAll('.ql-editor')[1].addEventListener('paste', e => {
  const f = e.clipboardData && e.clipboardData.files[0];
  if (f) { const d = document.createElement('div'); d.className = 'file-preview'; d.style.width = '40px';
           d.style.height = '40px'; d.textContent = f.name + ':' + f.size; document.body.appendChild(d); window.UP = f.name; }
});</script>
<input type="file" style="display:none">
<div id="chat"></div>
<script>
function go(){
  const q = document.querySelectorAll('.ql-editor')[1].innerText;
  const r = document.createElement('model-response');
  const stop = document.createElement('button'); stop.setAttribute('aria-label','Stop response');
  stop.textContent='stop'; r.appendChild(stop);
  document.getElementById('chat').appendChild(r);
  document.querySelectorAll('.ql-editor')[1].innerText='';
  setTimeout(() => {
    stop.remove();
    if (MODE === 'limit') { r.innerText = "You've reached your image generation limit. Try again tomorrow."; return; }
    if (MODE === 'refuse') { r.innerText = "I can't create that image."; return; }
    if (MODE === 'code') {
      r.appendChild(document.createTextNode('İşte oyun: '));
      const pre = document.createElement('pre'); const code = document.createElement('code');
      code.textContent = '<!doctype html><html><head><title>' + q.slice(0, 20) + '</title></head><body><canvas></canvas></body></html>';
      pre.appendChild(code); r.appendChild(pre); return;
    }
    const img = document.createElement('img'); img.src = '/pic.png'; img.width = 512; img.height = 512;
    r.appendChild(document.createTextNode('Here you go: ' + q)); r.appendChild(img);
  }, 800);
}
</script></body></html>"""


_ARENA = r"""<!doctype html><html><body>
<div><div><div><div class="ProseMirror" contenteditable="true" style="width:500px;height:40px"></div>
<button aria-label="Send" onclick="go()">send</button></div></div></div>
<div id="out"></div>
<script>
function go(){
  const q = document.querySelector('.ProseMirror').innerText;
  history.pushState({}, '', '/c/77');
  const stop = document.createElement('button'); stop.setAttribute('aria-label','Stop generation'); stop.textContent='x';
  document.querySelector('.ProseMirror').parentElement.appendChild(stop);
  setTimeout(() => {
    stop.remove();
    const out = document.getElementById('out');
    out.innerHTML = '<div><span>Assistant A</span><p>' + 'A '.repeat(100) + '</p></div>' +
                    '<div><span>Assistant B</span><p>' + 'B '.repeat(100) + '</p></div>' +
                    '<div role="tab" onclick="show(\'a\')">A</div><div role="tab" onclick="show(\'b\')">B</div>' +
                    '<iframe id="fa" src="/pa" style="width:400px;height:300px"></iframe>' +
                    '<iframe id="fb" src="/pb" style="width:400px;height:300px;display:none"></iframe>';
    window.Q = q;
  }, 1200);
}
function show(w){ document.getElementById('fa').style.display = w=='a'?'block':'none';
                  document.getElementById('fb').style.display = w=='b'?'block':'none'; }
</script></body></html>"""


def _png() -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (512, 512), (40, 120, 220)).save(b, "PNG")
    return b.getvalue()


class _Handler(http.server.BaseHTTPRequestHandler):
    modes = {0: "limit", 1: "draw"}
    png = b""

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/code", "/c/77", "/pa", "/pb"):
            if self.path in ("/pa", "/pb"):
                body = f"<!doctype html><html><body><h1>Önizleme {self.path}</h1></body></html>".encode()
            else:
                body = _ARENA.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/form":
            body = ("<!doctype html><html><head><title>Ödev</title></head><body><h1>Ödev yükleme</h1>"
                    "<input id='ad' placeholder='Ad'><button onclick=\"document.getElementById('sonuc')"
                    ".textContent='Gönderildi: '+document.getElementById('ad').value\">Yükle</button>"
                    "<p id='sonuc'></p></body></html>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/pic.png":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.end_headers()
            self.wfile.write(self.png)
            return
        parts = self.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "u" and parts[2] == "app":
            n = int(parts[1])
            print("TANI sunucu", self.path, self.modes, flush=True)
            if n not in self.modes:
                self.send_response(302)
                self.send_header("Location", "/u/0/app")
                self.end_headers()
                return
            body = _PAGE.replace("MODE", repr(self.modes[n])).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()


class AccountRotationTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(gemini_web, "_STATE", Path(self.d.name) / "g.json")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    def test_order_starts_at_current_and_skips_resting(self):
        gemini_web.set_accounts([0, 1, 2])
        self.assertEqual(gemini_web.order(), [0, 1, 2])
        gemini_web.rest(0)
        self.assertEqual(gemini_web.order(), [1, 2])
        gemini_web._mark_current(2)
        self.assertEqual(gemini_web.order(), [2, 1])
        self.assertEqual(gemini_web.order(now=time.time() + gemini_web.REST_SECONDS + 5), [2, 0, 1])

    def test_summary_and_disable(self):
        gemini_web.set_accounts([0, 1])
        gemini_web.rest(1)
        s = gemini_web.summary()
        self.assertIn("hesap 1: hazır", s)
        self.assertIn("hesap 2: limit doldu", s)
        gemini_web.set_enabled(False)
        with mock.patch.dict("os.environ", {"FRIDAY_GEMINI_WEB_IN_TESTS": "1"}):
            data, _, why = gemini_web.draw("x")
        self.assertIsNone(data)
        self.assertIn("kapalı", why)

    def test_never_opens_chrome_in_tests_by_default(self):
        self.assertEqual(gemini_web.draw("x"), (None, "", ""))

    def test_limit_words(self):
        for t in ("You've reached your image generation limit", "Günlük sınırınıza ulaştınız",
                  "Limitinize ulaştınız. Daha sonra tekrar deneyin"):
            self.assertTrue(gemini_web.LIMIT_RE.search(t), t)
        self.assertFalse(gemini_web.LIMIT_RE.search("Here is your image"))


class ImitationPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import playwright.async_api  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("playwright yok")
        _Handler.png = _png()
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.home = f"http://127.0.0.1:{cls.srv.server_port}"
        cls.drv = gemini_web.GeminiWeb(home=cls.home)

        async def setup():
            from playwright.async_api import async_playwright
            cls.pw = await async_playwright().start()
            try:
                cls.browser = await cls.pw.chromium.launch()
            except Exception as e:
                raise unittest.SkipTest(f"chromium yok: {e}")
            cls.drv.use_page(await cls.browser.new_page())
        cls.drv.call(setup(), 60)

    @classmethod
    def tearDownClass(cls):
        async def down():
            await cls.browser.close()
            await cls.pw.stop()
        try:
            cls.drv.call(down(), 30)
        finally:
            cls.srv.shutdown()

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(gemini_web, "_STATE", Path(self.d.name) / "g.json")
        self.p.start()
        _Handler.modes = {0: "limit", 1: "draw"}

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    def test_full_account_rests_and_next_account_draws(self):
        gemini_web.set_accounts([0, 1])
        said = []
        data, mime, note = self.drv.call(self.drv.draw("a blue square", say=said.append), 90)
        self.assertEqual(data, _Handler.png)
        self.assertEqual(mime, "image/png")
        self.assertEqual(note, "gemini-web/u1")
        self.assertTrue(any("hesap 2 ile" in s for s in said), said)
        self.assertEqual(gemini_web.order(), [1])           # account 1 rests, 2 is current
        # the next request goes straight to the working account
        data, _, note = self.drv.call(self.drv.draw("again"), 90)
        self.assertEqual(note, "gemini-web/u1")

    def test_all_full_returns_none_with_reason(self):
        _Handler.modes = {0: "limit", 1: "limit"}
        gemini_web.set_accounts([0, 1])
        data, _, why = self.drv.call(self.drv.draw("x"), 90)
        self.assertIsNone(data)
        self.assertIn("hesap 1 limit doldu", why)
        self.assertIn("hesap 2 limit doldu", why)
        self.assertEqual(gemini_web.order(), [])

    def test_unknown_account_is_skipped(self):
        gemini_web.set_accounts([3, 1])     # Google sends /u/3 back to /u/0
        data, _, note = self.drv.call(self.drv.draw("x"), 90)
        self.assertEqual(note, "gemini-web/u1")
        self.assertEqual(self.drv.call(self.drv.scan(), 60), [0, 1])

    def test_refusal_is_a_sentence(self):
        _Handler.modes = {0: "refuse"}
        gemini_web.set_accounts([0])
        with self.assertRaises(gemini_web.PageError) as c:
            self.drv.call(self.drv.draw("x"), 90)
        self.assertIn("reddetti", str(c.exception))


class ImageStudioUsesWebFirst(unittest.TestCase):
    def test_web_picture_is_saved_and_api_not_called(self):
        from core import image_studio
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(image_studio, "out_dir", return_value=Path(d)), \
                mock.patch.object(image_studio, "_STATE", Path(d) / "s.json"), \
                mock.patch.object(gemini_web, "draw", return_value=(_png(), "image/png", "gemini-web/u2")), \
                mock.patch.object(image_studio, "_call") as api:
            path, info = image_studio.make("a fox")
            self.assertTrue(path and path.is_file())
            api.assert_not_called()
            self.assertEqual(image_studio.history_entry(path).get("engine"), "gemini-web/u2")

    def test_web_failure_falls_back_to_api(self):
        from core import image_studio
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(image_studio, "out_dir", return_value=Path(d)), \
                mock.patch.object(image_studio, "_STATE", Path(d) / "s.json"), \
                mock.patch.object(gemini_web, "draw", return_value=(None, "", "tüm Gemini hesaplarının limiti dolu")), \
                mock.patch.object(image_studio, "_key", return_value="k"), \
                mock.patch.object(image_studio, "_call", return_value=(_png(), "image/png", "")):
            path, _ = image_studio.make("a fox")
            self.assertTrue(path and path.is_file())


if __name__ == "__main__":
    unittest.main()


class HonestRouteTests(unittest.TestCase):
    def test_route_names_the_free_painter_and_why(self):
        from core import image_studio
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(image_studio, "out_dir", return_value=Path(d)), \
                mock.patch.object(image_studio, "_STATE", Path(d) / "s.json"), \
                mock.patch.object(gemini_web, "draw", return_value=(None, "", "Gemini web: yazı kutusu yok")), \
                mock.patch.object(image_studio, "_key", return_value=""), \
                mock.patch.object(image_studio, "_free_call", return_value=(_png(), "image/png", "")), \
                mock.patch.object(image_studio, "describe", side_effect=lambda p, b="": p):
            path, _ = image_studio.make("a castle")
        self.assertTrue(path)
        r = image_studio.last_route
        self.assertEqual(r["engine"], "free")
        self.assertIn("yazı kutusu", r["web"])
        self.assertIn("anahtarı yok", r["api"])
        self.assertIn("pollinations", image_studio.engine_name("free"))
        self.assertEqual(image_studio.engine_name("gemini-web/u2"), "Gemini sayfası, hesap 3")


class ImageDownloadTests(ImitationPageTests):
    """Pictures on another origin (googleusercontent) are fetched with the browser's cookies, not from the page."""

    def test_cross_origin_picture_is_downloaded(self):
        other = self.home.replace("127.0.0.1", "localhost")      # a different origin, no CORS headers
        data, mime = self.drv.call(self.drv.fetch_image(other + "/pic.png"), 30)
        self.assertEqual(data, _Handler.png)
        self.assertEqual(mime, "image/png")

    def test_scan_stops_at_a_repeated_account(self):
        gemini_web.set_accounts([0])
        with mock.patch.object(gemini_web.GeminiWeb, "_open",
                               new=lambda self, a: asyncio.sleep(0, {"account": "ayni@gmail.com", "editor": True})):
            self.assertEqual(self.drv.call(self.drv.scan(), 30), [0])


class WordsBeforeThePicture(unittest.TestCase):
    """The audit on 21.12.2026: 'Gemini resim yerine yazıyla cevap verdi'. Gemini's picture model writes a line
    first and adds the picture seconds later; when it really answers in words, FRIDAY asks once more."""

    def _driver(self, states, asked):
        import asyncio
        from core import gemini_web as gw

        class Fake(gw.GeminiWeb):
            def __init__(self):
                self.states = list(states)

            async def state(self):
                return self.states.pop(0) if len(self.states) > 1 else self.states[0]

            async def _open(self, account):
                return {"responses": 0}

            async def _ask(self, text, src):
                asked.append(text)

            async def fetch_image(self, src):
                return b"png", "image/png"
        return Fake(), asyncio

    def test_a_late_picture_after_words_is_waited_for(self):
        from unittest.mock import patch
        from core import gemini_web as gw
        asked = []
        words = {"responses": 1, "text": "İşte resminiz", "imgs": []}
        pic = {"responses": 1, "text": "İşte resminiz", "imgs": ["blob:x"]}
        drv, asyncio = self._driver([{"responses": 1, "stop": True}] + [words] * 10 + [pic], asked)
        with patch.object(gw.asyncio, "sleep", side_effect=lambda s: asyncio.sleep(0)):
            got = asyncio.run(drv.draw_one(0, "kırmızı kedi", None))
        self.assertEqual(got, (b"png", "image/png"))
        self.assertEqual(len(asked), 1)                       # no second request needed

    def test_words_only_gets_one_more_request_for_the_picture(self):
        from unittest.mock import patch
        from core import gemini_web as gw
        asked = []
        words = {"responses": 1, "text": "Bir kedi tarif ediyorum…", "imgs": []}
        pic = {"responses": 2, "text": "", "imgs": ["blob:y"]}
        seq = [words] * (gw.LATE_IMAGE_SECONDS + 3) + [{"responses": 1}] + [pic] * 3
        drv, asyncio = self._driver(seq, asked)
        with patch.object(gw.asyncio, "sleep", side_effect=lambda s: asyncio.sleep(0)):
            got = asyncio.run(drv.draw_one(0, "kırmızı kedi", None))
        self.assertEqual(got[0], b"png")
        self.assertEqual(len(asked), 2)
        self.assertIn("görsel olarak", asked[1])

    def test_words_twice_is_said_honestly(self):
        from unittest.mock import patch
        from core import gemini_web as gw
        asked = []
        words = {"responses": 1, "text": "Resim çizemem ama anlatayım", "imgs": []}
        drv, asyncio = self._driver([words], asked)
        drv.states = [words]
        with patch.object(gw.asyncio, "sleep", side_effect=lambda s: asyncio.sleep(0)), \
                patch.object(gw, "TIME_LIMIT", 0.5):
            with self.assertRaisesRegex(gw.PageError, "iki kez|zamanında"):
                asyncio.run(drv.draw_one(0, "kedi", None))


class PictureAddress(unittest.TestCase):
    """21.12.2026: Gemini drew the picture but FRIDAY asked for an empty address ("adres yok") — in the
    minimised window the picture had not loaded yet."""

    def test_waits_for_a_real_address(self):
        import asyncio
        from unittest.mock import patch
        from core import gemini_web as gw
        drv = gw.GeminiWeb.__new__(gw.GeminiWeb)
        later = [{"imgs": [""]}, {"imgs": ["blob:https://gemini.google.com/abc"]}]

        async def state():
            return later.pop(0) if later else {"imgs": []}
        drv.state = state
        with patch.object(gw.asyncio, "sleep", side_effect=lambda s: asyncio.sleep(0)):
            got = asyncio.run(drv._picture_address({"imgs": ["", "about:blank"]}))
        self.assertEqual(got, "blob:https://gemini.google.com/abc")

    def test_no_address_is_said_honestly(self):
        import asyncio
        from unittest.mock import patch
        from core import gemini_web as gw
        drv = gw.GeminiWeb.__new__(gw.GeminiWeb)

        async def state():
            return {"imgs": [""]}
        drv.state = state
        with patch.object(gw.asyncio, "sleep", side_effect=lambda s: asyncio.sleep(0)):
            with self.assertRaisesRegex(gw.PageError, "adresi gelmedi"):
                asyncio.run(drv._picture_address({"imgs": []}))
