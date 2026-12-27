"""FRIDAY Köprüsü: the real extension, loaded into Chromium, drives an imitation Gemini page."""
import http.server
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import chrome_bridge, gemini_web
from tests.test_gemini_web import _Handler, _png


def _port_free(port):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)     # a just-closed test server lingers in TIME_WAIT
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _https(server, home):
    """Put a server behind https with a certificate of its own: the browser of the test takes it for every site."""
    import datetime
    import ssl

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "deneme")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=2)).sign(key, hashes.SHA256()))
    pem = Path(home) / "deneme.pem"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
                    + cert.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    server.socket = context.wrap_socket(server.socket, server_side=True)


class _Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<title>sayfa</title><p>merhaba</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_a):
        pass


class StaticTests(unittest.TestCase):
    def test_manifest_key_gives_the_id_friday_trusts(self):
        import base64
        import hashlib
        import json
        m = json.loads((chrome_bridge.FOLDER / "manifest.json").read_text("utf-8"))
        h = hashlib.sha256(base64.b64decode(m["key"])).hexdigest()[:32]
        self.assertEqual("".join(chr(ord("a") + int(c, 16)) for c in h), chrome_bridge.EXTENSION_ID)
        self.assertEqual(m["manifest_version"], 3)

    def test_extension_never_evaluates_what_it_is_sent(self):
        js = (chrome_bridge.FOLDER / "background.js").read_text("utf-8")
        for bad in ("eval(", "new Function", "Function(", "world: 'MAIN'", "msg.code", "msg.func"):
            self.assertNotIn(bad, js)
        self.assertIn("127.0.0.1:47115", js)


@unittest.skipUnless(_port_free(chrome_bridge.PORT), "port 47115 in use")
class LiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("playwright yok")
        _Handler.png = _png()
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.home = f"http://127.0.0.1:{cls.srv.server_port}"
        cls.secret = "ab" * 32                              # the pairing the owner would have confirmed
        cls.pair = mock.patch.object(chrome_bridge, "_saved_secret", return_value=cls.secret)
        cls.pair.start()
        chrome_bridge.pairing_secret()                      # writes browser_bridge/pairing.json (git-ignored)
        cls.bridge = chrome_bridge.Bridge().start()
        cls.pw = sync_playwright().start()
        cls.profile = tempfile.TemporaryDirectory()
        cls.keys = tempfile.TemporaryDirectory()            # youtube.com and WhatsApp stand on this computer
        cls.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Site)
        _https(cls.site, cls.keys.name)
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()
        here = f"127.0.0.1:{cls.site.server_port}"
        ext = str(chrome_bridge.FOLDER)
        try:
            cls.ctx = cls.pw.chromium.launch_persistent_context(
                cls.profile.name, channel="chromium", headless=True,
                args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}", "--ignore-certificate-errors", "--no-proxy-server",
                      f"--host-resolver-rules=MAP www.youtube.com:443 {here}, MAP web.whatsapp.com:443 {here}"])
        except Exception as e:
            cls.pw.stop()
            cls.bridge.stop()
            raise unittest.SkipTest(f"chromium uzantıyla açılamadı: {e}")
        end = time.monotonic() + 30
        while time.monotonic() < end and not cls.bridge.connected():
            time.sleep(0.2)
        if not cls.bridge.connected():
            cls.tearDownClass()
            raise unittest.SkipTest("uzantı bağlanmadı")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.ctx.close()
        finally:
            cls.pw.stop()
            cls.bridge.stop()
            cls.srv.shutdown()
            cls.site.shutdown()
            cls.site.server_close()
            cls.keys.cleanup()
            cls.profile.cleanup()
            cls.pair.stop()
            chrome_bridge.PAIRING_FILE.unlink(missing_ok=True)

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(gemini_web, "_STATE", Path(self.d.name) / "g.json")
        self.p.start()
        _Handler.modes = {0: "limit", 1: "draw"}

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    def test_only_the_extension_may_connect(self):
        from websockets.sync.client import connect
        from websockets.exceptions import InvalidStatus
        with self.assertRaises(InvalidStatus):
            connect(f"ws://127.0.0.1:{chrome_bridge.PORT}/bridge", origin="https://evil.example").close()
        with self.assertRaises(InvalidStatus):
            connect(f"ws://127.0.0.1:{chrome_bridge.PORT}/bridge").close()
        self.assertTrue(self.bridge.connected())          # the extension is still the one connected

    def test_ping_and_refuses_unknown_ops(self):
        self.assertTrue(self.bridge.call("ping", 10)["version"])
        with self.assertRaises(chrome_bridge.BridgeError):
            self.bridge.call("run_code", 10, code="alert(1)")
        with self.assertRaises(chrome_bridge.BridgeError):
            self.bridge.call("open", 10, job="x", url="file:///etc/passwd")

    def test_gemini_draws_through_the_owners_chrome(self):
        gemini_web.set_accounts([0, 1])
        drv = gemini_web.GeminiBridge(bridge=self.bridge, home=self.home)
        said = []
        data, mime, note = drv.call(drv.draw("a blue square", say=said.append), 120)
        self.assertEqual(data, _Handler.png)
        self.assertEqual(note, "gemini-web/u1")
        self.assertTrue(any("hesap 2 ile" in s for s in said), said)
        self.assertEqual(drv.call(drv.scan(), 60), [0, 1])
        drv.call(drv.close(), 20)

    def test_gemini_writes_code_through_the_owners_chrome(self):
        _Handler.modes = {0: "limit", 1: "code"}
        gemini_web.set_accounts([0, 1])
        drv = gemini_web.GeminiBridge(bridge=self.bridge, home=self.home)
        ans = drv.call(drv.ask_text("uzay oyunu yap"), 120)
        self.assertEqual(ans["account"], 1)
        self.assertEqual(len(ans["codes"]), 1)
        self.assertIn("<canvas></canvas>", ans["codes"][0])
        self.assertIn("uzay oyunu", ans["codes"][0])
        drv.call(drv.close(), 20)

    def test_a_picture_is_uploaded_to_gemini_for_editing(self):
        _Handler.modes = {0: "draw"}
        gemini_web.set_accounts([0])
        drv = gemini_web.GeminiBridge(bridge=self.bridge, home=self.home)
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "ofis.png"
            src.write_bytes(_png())
            data, mime, note = drv.call(drv.draw("arka planı gece yap", src=str(src)), 120)
        self.assertEqual(data, _Handler.png)
        self.assertEqual(note, "gemini-web/u0")
        drv.call(drv.close(), 20)

    def test_browser_control_works_in_the_owners_active_tab(self):
        from actions import browser_control as bc
        page = self.ctx.new_page()
        page.goto(self.home + "/form")
        page.bring_to_front()
        time.sleep(0.5)
        with mock.patch.object(chrome_bridge.Bridge, "get", return_value=self.bridge), \
                mock.patch.object(chrome_bridge, "available", return_value=True):
            self.assertTrue(bc._bridge_ok(None))
            self.assertFalse(bc._bridge_ok("firefox"))
            out = bc._via_bridge("type", {"selector": "#ad", "text": "Murat"})
            self.assertIn("status=done", out)
            out = bc._via_bridge("click", {"text": "Yükle"})
            self.assertIn("status=done", out)
            text = bc._via_bridge("get_text", {})
        self.assertIn("Gönderildi: Murat", text)
        self.assertIn("Ödev", text)
        page.close()

    def _windows(self):
        """{window id: [addresses]} as Chrome itself says it."""
        worker = self.ctx.service_workers[0]
        return worker.evaluate("async () => Object.fromEntries((await chrome.windows.getAll({populate: true})).map(w => [w.id, w.tabs.map(t => t.url)]))")

    def _go(self, action, **kw):
        from actions import browser_control as bc
        with mock.patch.object(chrome_bridge.Bridge, "get", return_value=self.bridge), mock.patch.object(chrome_bridge, "available", return_value=True), \
                mock.patch.object(bc, "_open_native", side_effect=AssertionError("yeni bir Chrome açtı")):
            return bc._browser_control({"action": action, **kw})

    def test_a_page_opens_in_the_window_that_is_there_and_youtube_in_its_own_tab(self):
        """27.12.2026: "YouTube'da Yeraltı'nı aç" opened another Chrome window behind the first, every time."""
        page = self.ctx.new_page()
        page.goto(self.home + "/form")
        before = self._windows()
        self.assertIn("status=done", self._go("search", query="Yeraltı 3. bölüm & özet", engine="youtube"))
        after = self._windows()
        self.assertEqual(set(after), set(before), "yeni pencere açıldı")
        tabs = [u for w in after.values() for u in w]
        self.assertEqual(len(tabs), sum(map(len, before.values())) + 1)
        self.assertTrue(any("search_query=Yeralt%C4%B1+3.+b%C3%B6l%C3%BCm+%26+%C3%B6zet" in u for u in tabs), tabs)
        out = self._go("go_to", url="https://www.youtube.com/watch?v=abcdefghijk")
        self.assertIn("reused_tab=true", out.lower())
        now = [u for w in self._windows().values() for u in w]
        self.assertEqual(len(now), len(tabs), "YouTube için bir sekme daha açtı")
        self.assertTrue(any(u.endswith("abcdefghijk") for u in now))
        self.assertTrue(any(u.endswith("/form") for u in now), "kullanıcının sayfasını değiştirdi")
        # WhatsApp followed in the background, then asked for: one and the same tab
        self.assertFalse(self.bridge.call("wa_open", 30)["reused"])
        self.assertEqual(set(self._windows()), set(before), "WhatsApp için pencere açtı")
        self.assertIn("status=done", self._go("go_to", url="https://web.whatsapp.com"))
        now = [u for w in self._windows().values() for u in w]
        self.assertEqual(sum("web.whatsapp.com" in u for u in now), 1, now)
        self.assertTrue(self.bridge.call("wa_open", 30)["reused"])
        self.bridge.call("close", 10, job="whatsapp")
        self.assertFalse(any("web.whatsapp.com" in u for w in self._windows().values() for u in w))
        for p in self.ctx.pages:
            if "youtube" in p.url:
                p.close()
        page.close()

    def test_what_is_shown_is_a_tab_and_what_works_out_of_sight_is_not(self):
        page = self.ctx.new_page()
        page.goto(self.home + "/form")
        before = self._windows()
        self.bridge.call("open", 30, job="deneme", url=self.home + "/form?a", show=True)
        self.bridge.call("open", 30, job="deneme", url=self.home + "/form?b", show=True)
        after = self._windows()
        self.assertEqual(set(after), set(before))
        tabs = [u for w in after.values() for u in w]
        self.assertTrue(any(u.endswith("?b") for u in tabs) and not any(u.endswith("?a") for u in tabs), tabs)
        self.assertTrue(self.bridge.call("hide", 10, job="deneme"))            # never puts the owner's window away
        self.bridge.call("close", 10, job="deneme")
        self.assertEqual(self._windows(), before)
        page.close()

    def test_web_agent_does_a_task_in_the_owners_chrome(self):
        from plugins import web_agent as wa
        seen = []

        def decide(goal, obs, history, smart=False):
            seen.append(obs)
            els = obs.get("elements") or []
            if "Gönderildi: Murat" in obs.get("text", ""):
                return {"action": "done", "answer": "Ödev yüklendi."}
            box = next(e for e in els if e["tag"] == "input")
            btn = next(e for e in els if "Yükle" in e["text"])
            return {"steps": [{"action": "type", "index": box["i"], "text": "Murat", "note": "adı yazdım"},
                              {"action": "click", "index": btn["i"], "note": "Yükle'ye bastım"}]}
        sess = wa.BridgeSession(bridge=self.bridge)
        out = wa.run_task("ödevi yükle", self.home + "/form", "", None, session=sess, decide_fn=decide,
                          ask_fn=lambda t, d: True)
        self.assertEqual(out, "Ödev yüklendi.")
        self.assertIn("/form", seen[0]["url"])
        self.bridge.call("close", 10, job=wa.BridgeSession.JOB)

    def test_web_agent_picks_the_bridge_when_connected(self):
        from plugins import web_agent as wa
        with mock.patch.object(chrome_bridge, "available", return_value=True), \
                mock.patch.object(chrome_bridge.Bridge, "get", return_value=self.bridge):
            self.assertIsInstance(wa.bridge_session(), wa.BridgeSession)
        with mock.patch.object(chrome_bridge, "available", return_value=False):
            self.assertIsNone(wa.bridge_session())

    def test_arena_builds_and_hands_back_both_previews(self):
        from core import arena_web
        stages = []
        patcher = mock.patch.object(arena_web, "TIME_LIMIT", 60)
        patcher.start()
        self.addCleanup(patcher.stop)
        a = arena_web.Arena(bridge=self.bridge, home=self.home, poll=0.5)
        res = a.run("bir uzay oyunu", stage=stages.append)
        self.assertTrue(res["url"].endswith("/c/77"))
        self.assertTrue(res["previews"]["A"].endswith("/pa"))
        self.assertTrue(res["previews"]["B"].endswith("/pb"))
        self.assertIn("A", res["answers"])
        self.assertIn("Arena'da iki model yapıyor", stages)
        # a change continues the same conversation
        res2 = a.run("başlığı büyüt", conversation=res["url"])
        self.assertTrue(res2["previews"]["A"].endswith("/pa"))
        self.bridge.call("close", 10, job=arena_web.JOB)

    def test_driver_prefers_the_bridge(self):
        with mock.patch.object(chrome_bridge, "available", return_value=True):
            self.assertIsInstance(gemini_web.driver(), gemini_web.GeminiBridge)
        with mock.patch.object(chrome_bridge, "available", return_value=False):
            self.assertNotIsInstance(gemini_web.driver(), gemini_web.GeminiBridge)


if __name__ == "__main__":
    unittest.main()


class OwnChromeOnlyTests(unittest.TestCase):
    def test_web_agent_never_opens_the_separate_window(self):
        from plugins import web_agent as wa
        from actions import browser_control as bc
        with mock.patch.object(chrome_bridge, "available", return_value=False), \
                mock.patch.object(chrome_bridge, "own_only", return_value=True), \
                mock.patch.object(chrome_bridge, "why_not", return_value="uzantı bağlı değil."), \
                mock.patch.object(bc._registry, "get") as guest:
            out = wa.run_task("youtube'da müzik aç", "", "", None, decide_fn=lambda *a: {"action": "done"})
        guest.assert_not_called()
        self.assertIn("uzantı bağlı değil", out)

    def test_browser_steps_refuse_instead_of_the_separate_window(self):
        from actions import browser_control as bc
        with mock.patch.object(chrome_bridge, "available", return_value=False), \
                mock.patch.object(chrome_bridge, "own_only", return_value=True), \
                mock.patch.object(bc._registry, "get") as guest:
            out = bc._browser_control({"action": "get_text"}, None, None)
        guest.assert_not_called()
        self.assertIn("status=failed", out)

    def test_gemini_does_not_fall_back_to_the_separate_window(self):
        with mock.patch.dict("os.environ", {"FRIDAY_GEMINI_WEB_IN_TESTS": "1"}), \
                mock.patch.object(chrome_bridge, "available", return_value=False), \
                mock.patch.object(chrome_bridge, "own_only", return_value=True), \
                mock.patch.object(gemini_web, "order", return_value=[0]), \
                mock.patch.object(gemini_web.GeminiWeb, "get") as guest:
            data, _, why = gemini_web.draw("kale")
        self.assertIsNone(data)
        self.assertIn("Gemini", why)
        guest.return_value.call.assert_not_called()

    def test_shipped_version_matches_the_folder(self):
        import json
        v = json.loads((chrome_bridge.FOLDER / "manifest.json").read_text("utf-8"))["version"]
        self.assertEqual(chrome_bridge.shipped_version(), v)
        self.assertFalse(chrome_bridge.outdated(v))
