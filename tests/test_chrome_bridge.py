"""FRIDAY Köprüsü: the real extension, loaded into Chromium, drives an imitation Gemini page."""
import http.server
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import chrome_bridge, gemini_web
from tests import own_chrome
from tests.test_gemini_web import _Handler, _png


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


class LiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = own_chrome.of(cls)
        cls.bridge, cls.ctx = cls.chrome.bridge, cls.chrome.ctx
        _Handler.png = _png()
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.addClassCleanup(cls.srv.server_close)
        cls.addClassCleanup(cls.srv.shutdown)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.home = f"http://127.0.0.1:{cls.srv.server_port}"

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
        drv = gemini_web.GeminiWeb(bridge=self.bridge, home=self.home)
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
        drv = gemini_web.GeminiWeb(bridge=self.bridge, home=self.home)
        ans = drv.call(drv.ask_text("uzay oyunu yap"), 120)
        self.assertEqual(ans["account"], 1)
        self.assertEqual(len(ans["codes"]), 1)
        self.assertIn("<canvas></canvas>", ans["codes"][0])
        self.assertIn("uzay oyunu", ans["codes"][0])
        drv.call(drv.close(), 20)

    def test_a_picture_is_uploaded_to_gemini_for_editing(self):
        _Handler.modes = {0: "draw"}
        gemini_web.set_accounts([0])
        drv = gemini_web.GeminiWeb(bridge=self.bridge, home=self.home)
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
        asked = []
        with mock.patch.object(chrome_bridge.Bridge, "get", return_value=self.bridge), mock.patch.object(chrome_bridge, "ready", return_value=""), \
                mock.patch("core.confirm.request", lambda _k, _t, detail, run, **_kw: asked.append(detail) or run()):
            self.assertIn("yalnız senin Chrome'un", bc.browser_control({"action": "get_text", "browser": "firefox"}))
            self.assertIn("status=done", bc.browser_control({"action": "smart_type", "description": "Ad", "text": "Murat"}))
            self.assertIn("bulunamadı", bc.browser_control({"action": "smart_click", "description": "Böyle bir düğme yok"}))
            self.assertIn("Yükle", bc.browser_control({"action": "smart_click", "description": "Yükle"}))
            text = bc.browser_control({"action": "get_text"})
        self.assertEqual(len(asked), 2)
        self.assertIn("/form", asked[0])                               # he sees which page it is about
        self.assertIn("Gönderildi: Murat", text)
        self.assertIn("Ödev", text)
        page.close()

    def test_a_page_that_changed_after_the_question_is_left_alone(self):
        from actions import browser_control as bc
        page = self.ctx.new_page()
        page.goto(self.home + "/form")
        page.bring_to_front()
        time.sleep(0.5)

        def later(_k, _t, _d, run, **_kw):
            page.fill("#ad", "başkası yazdı")
            return run()
        with mock.patch.object(chrome_bridge.Bridge, "get", return_value=self.bridge), mock.patch.object(chrome_bridge, "ready", return_value=""), \
                mock.patch("core.confirm.request", later):
            self.assertIn("page changed", bc.browser_control({"action": "smart_click", "description": "Yükle"}))
        self.assertNotIn("Gönderildi", page.inner_text("body"))
        page.close()

    def _windows(self):
        return self.chrome.windows()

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
        out = wa.run_task("ödevi yükle", self.home + "/form", None, session=sess, decide_fn=decide,
                          ask_fn=lambda t, d: True)
        self.assertEqual(out, "Ödev yüklendi.")
        self.assertIn("/form", seen[0]["url"])
        self.bridge.call("close", 10, job=wa.BridgeSession.JOB)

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


class NoOtherChrome(unittest.TestCase):
    """Without the extension he is told how to connect it. Nothing is done in another browser instead."""

    def setUp(self):
        self.enterContext(mock.patch.object(chrome_bridge, "ready", return_value="uzantı bağlı değil."))

    def test_web_agent(self):
        from plugins import web_agent as wa
        self.assertEqual(wa.run_task("youtube'da müzik aç", "", None, decide_fn=lambda *a: {"action": "done"}), "uzantı bağlı değil.")

    def test_a_step_on_a_page(self):
        from actions import browser_control as bc
        for action in ("get_text", "click", "type"):
            said = bc.browser_control({"action": action})
            self.assertTrue(said.startswith("status=failed ") and "uzantı bağlı değil" in said, said)

    def test_gemini(self):
        with mock.patch.dict("os.environ", {"FRIDAY_GEMINI_WEB_IN_TESTS": "1"}), mock.patch.object(gemini_web, "order", return_value=[0]):
            data, _, why = gemini_web.draw("kale")
        self.assertIsNone(data)
        self.assertIn("Gemini: uzantı bağlı değil", why)

    def test_youtube(self):
        from core import youtube_open as yo
        with self.assertRaisesRegex(yo.PageError, "uzantı bağlı değil"):
            yo.accounts()

    def test_shipped_version_matches_the_folder(self):
        import json
        v = json.loads((chrome_bridge.FOLDER / "manifest.json").read_text("utf-8"))["version"]
        self.assertEqual(chrome_bridge.shipped_version(), v)
        self.assertFalse(chrome_bridge.outdated(v))


if __name__ == "__main__":
    unittest.main()
