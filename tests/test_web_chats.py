"""ChatGPT, Claude … in the owner's Chrome (core/web_chats.py, plugins/ai_chat.py, opChat in the extension).

  • the extension's page code, run in a real Chromium on imitations of ChatGPT's and Claude's pages: types,
    sends, waits while it streams, reads the answer and its code blocks, sees a limit banner and a sign-in page;
  • the driver: a whole question and answer; a limit → that site rests until it reopens and the question goes to
    another AI (never to another account of the same site); a sign-in → the window comes forward and FRIDAY
    waits for the owner — it never signs in, switches accounts or clicks a consent page itself;
  • the tool: site names in Turkish speech, code saved to files, honest messages when Chrome is not ready."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import web_chats as wc

ROOT = Path(__file__).resolve().parent.parent


def _op_chat_source(name: str = "function opChat(") -> str:
    js = (ROOT / "browser_bridge" / "background.js").read_text("utf-8")
    start = js.index(name)
    depth, i = 0, js.index("{", start)
    while True:
        if js[i] == "{":
            depth += 1
        elif js[i] == "}":
            depth -= 1
            if depth == 0:
                return js[start:i + 1]
        i += 1


CHATGPT = """<html><body><main>
<div id="prompt-textarea" class="ProseMirror" contenteditable="true" style="width:400px;height:40px"></div>
<button data-testid="send-button" aria-label="Send prompt" style="width:30px;height:30px">↑</button>
<div id="log"></div></main>
<script>
document.querySelector('[data-testid=send-button]').onclick = () => {
  const q = document.getElementById('prompt-textarea').innerText;
  const stop = document.createElement('button'); stop.setAttribute('data-testid', 'stop-button');
  stop.style.width = '30px'; stop.style.height = '30px'; document.body.appendChild(stop);
  setTimeout(() => {
    const a = document.createElement('div'); a.setAttribute('data-message-author-role', 'assistant');
    a.innerHTML = 'Tamam: ' + q + '<pre><code class="language-python"># selam.py\\nprint("selam")</code></pre>';
    document.getElementById('log').appendChild(a); stop.remove();
  }, 300);
};
</script></body></html>"""

CLAUDE = """<html><body>
<fieldset><div class="ProseMirror" contenteditable="true" style="width:400px;height:40px"></div>
<button aria-label="Send message" style="width:30px;height:30px">↑</button></fieldset>
<div class="font-claude-response" data-is-streaming="true">Yazıyorum…</div>
<div role="alert" style="width:300px;height:30px">You've reached your message limit. Try again in 5 hours.</div>
</body></html>"""

LOGIN = """<html><body><h1>Welcome back</h1><button style="width:80px;height:30px">Log in</button></body></html>"""


def _browser():
    try:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
    except Exception:
        return None, None
    from core.system_audit import _chrome_installed
    for exe in (None, _chrome_installed() or None):           # playwright's own browser, else this computer's Chrome
        try:
            return pw, pw.chromium.launch(executable_path=exe, args=["--no-sandbox"] if exe else [])
        except Exception as exc:
            print(f"[Test] tarayıcı açılmadı: {type(exc).__name__}")
    pw.stop()
    return None, None


GEMINI = """<html><body><button aria-label="Geri bildirim gönder" style="width:30px;height:30px" onclick="window.feedback=1"></button>
<rich-textarea><div class="ql-editor" contenteditable="true" role="textbox" style="width:400px;height:30px">mavi bir daire çiz</div></rich-textarea>
<button aria-label="Mesaj gönder" class="send" disabled style="width:30px;height:30px"></button><div id="log"></div><script>
let left = %d; const box = document.querySelector('.ql-editor'), send = document.querySelector('.send');
setTimeout(() => { send.disabled = false; }, 500);
send.onclick = () => { if (left-- > 0) return; box.innerText = ''; document.getElementById('log').innerHTML = '<model-response>çiziyorum</model-response>'; };
</script></body></html>"""


class SendingToGemini(unittest.TestCase):
    """25.12.2026: FRIDAY waited four minutes for a picture; whether the request had gone was never looked at."""

    @classmethod
    def setUpClass(cls):
        cls.pw, cls.browser = _browser()
        if cls.browser is None:
            raise unittest.SkipTest("Chromium yok (playwright install chromium)")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def send(self, ignored, size=(900, 700), text=None):
        page = self.browser.new_page(viewport={"width": size[0], "height": size[1]})
        page.set_content(GEMINI % ignored)
        if text is not None:
            page.evaluate("t => { document.querySelector('.ql-editor').innerText = t; }", text)
        got = page.evaluate("async () => { const inPage = async (_tab, fn, args) => fn(...args);\n"
                            + _op_chat_source("function opSendStep(") + "\n" + _op_chat_source("async function sendAndSee(") + "\nreturn sendAndSee(1); }")
        self.assertIsNone(page.evaluate("window.feedback || null"))
        page.close()
        return got

    def test_it_waits_for_the_button_and_sees_the_request_go(self):
        self.assertTrue(self.send(0)["sent"])
        self.assertTrue(self.send(0, size=(120, 90))["sent"])                # FRIDAY's own window is minimised

    def test_a_press_the_page_did_not_take_is_made_again(self):
        self.assertTrue(self.send(1)["sent"])

    def test_a_request_that_never_goes_is_said(self):
        got = self.send(99)
        self.assertFalse(got["sent"])
        self.assertIn("yazı kutuda kaldı", got["why"])
        self.assertTrue(self.send(99, size=(120, 90))["hidden"])
        self.assertIn("boş", self.send(0, text="")["why"])


class TheOtherBox(unittest.TestCase):
    """Gemini's page as it was on 25.12.2026: beside the box there is a second one nobody sees, where the editor puts what is pasted.
    In a minimised window everything counts as seen, and FRIDAY wrote into that one: the send button never came."""

    PAGE = """<html><body><rich-textarea><div class="ql-editor ql-blank textarea" contenteditable="true" role="textbox" style="width:400px;height:30px"></div>
<div class="ql-clipboard" contenteditable="true" tabindex="-1" style="position:absolute;left:-9999px;width:108px;height:1px;overflow:hidden"></div></rich-textarea>
<div id="b"></div><div id="log"></div><script>
const box = document.querySelector('.ql-editor');
box.addEventListener('input', () => { const b = document.createElement('button'); b.setAttribute('aria-label', 'Mesaj gönder'); b.style = 'width:30px;height:30px';
  b.onclick = () => { document.getElementById('log').innerHTML = '<user-query></user-query>'; window.went = box.innerText; box.innerText = ''; }; document.getElementById('b').replaceChildren(b); });
</script></body></html>"""

    def test_the_request_is_written_where_it_is_sent_from(self):
        pw, browser = _browser()
        if browser is None:
            self.skipTest("Chromium yok (playwright install chromium)")
        self.addCleanup(pw.stop)
        self.addCleanup(browser.close)
        for size in ((900, 700), (120, 90)):
            with self.subTest(size=size):
                page = browser.new_page(viewport={"width": size[0], "height": size[1]})
                page.set_content(self.PAGE)
                self.assertTrue(page.evaluate(f"t => ({_op_chat_source('function opType(')})(t)", "mavi bir daire çiz")["ok"])
                got = page.evaluate("async () => { const inPage = async (_tab, fn, args) => fn(...args);\n"
                                    + _op_chat_source("function opSendStep(") + "\n" + _op_chat_source("async function sendAndSee(") + "\nreturn sendAndSee(1); }")
                self.assertEqual((got["sent"], page.evaluate("window.went")), (True, "mavi bir daire çiz"))
                page.close()

    def test_no_code_takes_it(self):
        for file in ("browser_bridge/background.js", "core/gemini_web.py"):
            text = (Path(wc.__file__).resolve().parent.parent / file).read_text(encoding="utf-8")
            self.assertEqual(text.count("rich-textarea [contenteditable=true]"), text.count("rich-textarea [contenteditable=true]:not(.ql-clipboard)"), file)


class DriverSending(unittest.TestCase):
    def test_the_driver_stops_at_once_when_it_did_not_go(self):
        import asyncio
        from core import gemini_web as gw

        class Bridge:
            async def acall(self, op, _timeout, **_k):
                return {"type": {"ok": True}, "send": answer}[op]
        for answer, fails in (({"sent": False, "why": "düğme"}, True), ({"sent": True}, False), (True, False), (False, False)):
            with self.subTest(answer=answer):
                drv = gw.GeminiBridge(bridge=Bridge())
                if fails:
                    with self.assertRaisesRegex(gw.PageError, "gönderilemedi"):
                        asyncio.run(drv._ask("x", None))
                else:
                    asyncio.run(drv._ask("x", None))


    def ask(self, *answers):
        """The driver with these answers to 'send', one after another: (what was asked of the bridge, the error)."""
        import asyncio
        from core import gemini_web as gw
        did, left = [], list(answers)

        class Bridge:
            async def acall(self, op, _timeout, **_k):
                did.append(op)
                return {"ok": True} if op == "type" else left.pop(0) if op == "send" else True

        async def no_wait(_s):
            return None
        drv = gw.GeminiBridge(bridge=Bridge())
        with patch.object(gw.asyncio, "sleep", no_wait):
            try:
                asyncio.run(drv._ask("x", None))
            except gw.PageError as exc:
                return did, str(exc)
        return did, ""

    def test_a_page_that_is_not_drawn_is_shown_for_a_moment_and_asked_again(self):
        stayed = {"sent": False, "hidden": True, "why": "düğme kapalı"}
        self.assertEqual(self.ask(stayed, {"sent": True}), (["type", "send", "show", "send", "hide"], ""))
        did, error = self.ask(stayed, stayed)
        self.assertEqual(did[-1], "hide")                                    # it goes away again, whatever came of it
        self.assertIn("düğme kapalı", error)
        self.assertEqual(self.ask({"sent": False, "hidden": False, "why": "boş"})[0], ["type", "send"])


class ExtensionPageCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw, cls.browser = _browser()
        if cls.browser is None:
            raise unittest.SkipTest("Chromium yok (playwright install chromium)")
        cls.fn = _op_chat_source()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def op(self, page, kind, site, text=""):
        return page.evaluate(f"([k, s, t]) => ({self.fn})(k, s, t)", [kind, site, text])

    def test_a_minimised_window_still_finds_the_editor_and_sends(self):
        """FRIDAY works in a minimised Chrome window: the page may be laid out at 0×0 while Chrome still calls it
        'visible'. The audit of 21.12.2026 found no editor on all six sites for this reason."""
        page = self.browser.new_page(viewport={"width": 120, "height": 90})
        page.set_content(CHATGPT.replace("width:400px;height:40px", "width:0;height:0")
                         .replace("width:30px;height:30px", "width:0;height:0"))
        st = self.op(page, "state", "chatgpt")
        self.assertTrue(st["editor"], st)
        self.assertTrue(self.op(page, "type", "chatgpt", "merhaba")["ok"])
        self.assertTrue(self.op(page, "send", "chatgpt").get("ok"))
        page.close()

    def test_a_really_hidden_editor_is_not_taken(self):
        page = self.browser.new_page(viewport={"width": 120, "height": 90})
        page.set_content(CHATGPT.replace('contenteditable="true"', 'contenteditable="true" hidden'))
        self.assertFalse(self.op(page, "state", "chatgpt")["editor"])
        page.close()

    def test_chatgpt_question_and_answer_with_code(self):
        page = self.browser.new_page()
        page.set_content(CHATGPT)
        st = self.op(page, "state", "chatgpt")
        self.assertTrue(st["editor"])
        self.assertFalse(st["login"])
        self.assertTrue(self.op(page, "type", "chatgpt", "Bir selam programı yaz")["ok"])
        self.assertTrue(self.op(page, "send", "chatgpt")["ok"])
        self.assertTrue(self.op(page, "state", "chatgpt")["busy"])          # stop button while it writes
        page.wait_for_timeout(500)
        st = self.op(page, "state", "chatgpt")
        self.assertFalse(st["busy"])
        self.assertEqual(st["answers"], 1)
        ans = self.op(page, "answer", "chatgpt")
        self.assertIn("Bir selam programı yaz", ans["text"])
        self.assertEqual(ans["codes"][0]["lang"], "python")
        self.assertIn('print("selam")', ans["codes"][0]["code"])
        page.close()

    NEWS = """<html><body><main id="shell" aria-hidden="true"><div class="ProseMirror" contenteditable="true" style="width:400px;height:24px"></div></main>
<div role="dialog" id="news" style="width:600px;height:300px"><h2>Mistral 5 ile tanışın</h2>%s</div><script>
window.pressed = [];
const away = () => { document.getElementById('news').remove(); document.getElementById('shell').removeAttribute('aria-hidden'); };
document.querySelectorAll('button').forEach(b => b.addEventListener('click', () => { pressed.push(b.innerText || b.getAttribute('aria-label')); if (b.className === 'x') away(); }));
if (%s) document.addEventListener('keydown', e => { if (e.key === 'Escape') away(); });</script></body></html>"""
    BUTTONS = """<button style="width:200px;height:40px">Mistral 5'i denemek için yükseltme yapın.</button>
<button class="x" style="width:200px;height:40px">Vibe'a Devam Edin</button><button class="x" aria-label="Kapat" style="width:30px;height:30px"></button>"""

    def news(self, buttons, escape, polls=4):
        page = self.browser.new_page()
        page.set_content(self.NEWS % (buttons, "true" if escape else "false"))
        states = [self.op(page, "state", "mistral") for _ in range(polls)]
        pressed = page.evaluate("pressed")
        page.close()
        return states, pressed

    def test_news_over_the_page_is_put_away_without_buying_anything(self):
        """25.12.2026: Le Chat became Vibe and laid 'meet Mistral 5' over its page; FRIDAY said the page was unknown."""
        states, pressed = self.news(self.BUTTONS, escape=True)
        self.assertEqual([s["editor"] for s in states], [False, True, True, True])
        self.assertFalse(states[0]["login"])
        self.assertEqual(pressed, [])
        states, pressed = self.news(self.BUTTONS, escape=False)
        self.assertTrue(states[-1]["editor"])
        self.assertEqual(pressed, ["Vibe'a Devam Edin"])

    def test_a_box_about_terms_or_an_offer_is_left_to_the_owner(self):
        size = 'style="width:200px;height:40px"'
        for buttons in (f"<p>Devam ederek şartlar ve gizlilik politikasını kabul edersiniz.</p><button class='x' {size}>Devam Edin</button>",
                        f"<button class='x' {size}>Pro'ya yükselt ve devam et</button>", f"<button class='x' {size}>Continue with Google</button>"):
            with self.subTest(buttons[:40]):
                states, pressed = self.news(buttons, escape=False, polls=9)
                self.assertFalse(any(s["editor"] for s in states))
                self.assertEqual(pressed, [])
        self.assertTrue(states[-1]["login"])                                 # the last one asks for the account: that is said in the end

    def test_claude_streaming_and_limit(self):
        page = self.browser.new_page()
        page.set_content(CLAUDE)
        st = self.op(page, "state", "claude")
        self.assertTrue(st["editor"])
        self.assertTrue(st["busy"])                                          # data-is-streaming
        self.assertIn("limit", st["limit"])
        page.close()

    def test_sign_in_page_is_recognised(self):
        page = self.browser.new_page()
        page.set_content(LOGIN)
        self.assertTrue(self.op(page, "state", "chatgpt")["login"])
        page.close()

    def test_every_site_has_page_code(self):
        page = self.browser.new_page()
        page.set_content("<p>boş</p>")
        for site in wc.SITES:
            st = self.op(page, "state", site)
            self.assertIn("editor", st, site)
        self.assertFalse(self.op(page, "state", "deepseek").get("ok", True))  # removed at the owner's wish
        page.close()


class FakeBridge:
    """Answers the extension's operations the way the real one would on a working site."""

    def __init__(self, answers=("Cevap",), limit_first=False):
        self.calls, self.answers, self.limit = [], list(answers), limit_first
        self.state_n = 0

    def call(self, op, timeout=30, job="", **kw):
        self.calls.append((op, kw))
        if op == "chat_state":
            self.state_n += 1
            if self.limit:
                return {"editor": True, "busy": False, "answers": 0, "limit": "You've reached your limit", "text": ""}
            if self.state_n <= 1:
                return {"editor": True, "busy": False, "answers": 0, "text": ""}
            if self.state_n == 2:
                return {"editor": True, "busy": True, "answers": 1, "text": "yazıyor"}
            return {"editor": True, "busy": False, "answers": 1, "text": self.answers[0]}
        if op in ("chat_type", "chat_send"):
            return {"ok": True}
        if op == "chat_answer":
            return {"text": self.answers[0], "codes": [{"lang": "python", "code": "print(1)"}],
                    "url": "https://chatgpt.com/c/abc"}
        return {"ok": True}


class Driver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(wc, "_STATE", Path(self.tmp.name) / "web_chats.json")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_a_whole_question_and_answer_and_the_conversation_is_kept(self):
        fb = FakeBridge(answers=("Merhaba patron",))
        out = wc.WebChat("chatgpt", bridge=fb, poll=0, sleep=lambda s: None).ask("selam")
        self.assertEqual(out["text"], "Merhaba patron")
        ops = [o for o, _ in fb.calls]
        self.assertLess(ops.index("chat_type"), ops.index("chat_send"))
        self.assertEqual(wc.last_conversation("chatgpt"), "https://chatgpt.com/c/abc")

    def test_limit_rests_the_site_and_says_when_it_reopens(self):
        fb = FakeBridge(limit_first=True)
        chat = wc.WebChat("claude", bridge=fb, poll=0, sleep=lambda s: None)
        with self.assertRaisesRegex(wc.LimitReached, "limiti doldu.*açılır"):
            chat.ask("kodu yaz")
        self.assertGreater(wc.resting_until("claude"), 0)
        self.assertFalse(any(op in ("chat_forget", "click") for op, _ in fb.calls))   # no account switching

    def test_a_resting_site_hands_the_question_to_another_ai(self):
        wc.rest("chatgpt")
        asked = []

        class Fake:
            def __init__(self, site):
                self.site = site

            def ask(self, prompt, **kw):
                asked.append(self.site)
                return {"text": "Cevap", "url": ""}
        with patch.object(wc, "available", return_value=(True, "")), patch.object(wc, "WebChat", Fake):
            out = wc.ask("chatgpt", "fikri geliştir")
        self.assertTrue(out["ok"])
        self.assertEqual(asked, ["claude"])
        self.assertEqual(out["site"], "claude")
        self.assertIn("ChatGPT limiti dolu", out["note"])

    def test_without_fallback_the_limit_is_said_honestly(self):
        wc.rest("chatgpt")
        with patch.object(wc, "available", return_value=(True, "")):
            out = wc.ask("chatgpt", "x", fallback=False)
        self.assertFalse(out["ok"])
        self.assertIn("açılır", out["note"])

    def test_a_sign_in_page_is_left_to_the_owner(self):
        fb = FakeBridge()
        fb.state = lambda: {"login": True}
        chat = wc.WebChat("chatgpt", bridge=fb, poll=0, sleep=lambda s: None)
        seen = []
        with patch.object(chat, "state", side_effect=[{"login": True}] * 3 + [{"editor": True}] * 5):
            chat._wait_ready(seen.append, deadline=__import__("time").monotonic() + 5)
        self.assertTrue(any("giriş" in t for t in seen))
        self.assertFalse(any(op in ("fill", "click", "chat_forget") for op, _ in fb.calls))
        self.assertFalse(hasattr(wc.WebChat, "sign_in"))
        self.assertFalse(hasattr(wc, "next_account"))


class Tool(unittest.TestCase):
    def test_site_names_as_spoken(self):
        for spoken, site in (("ChatGPT", "chatgpt"), ("chat gpt", "chatgpt"), ("Claude", "claude"),
                             ("klod", "claude"), ("Le Chat", "mistral"), ("grok", "grok"), ("Perplexity", "perplexity")):
            self.assertEqual(wc.site_of(spoken), site, spoken)
        self.assertEqual(wc.site_of("deepseek"), "")

    def test_code_is_saved_under_the_files_own_names(self):
        from plugins import ai_chat
        with tempfile.TemporaryDirectory() as t, patch.object(ai_chat, "CODE_DIR", Path(t)):
            files = ai_chat.save_codes([{"lang": "python", "code": "# oyun.py\nprint(1)"},
                                        {"lang": "javascript", "code": "console.log(1)"}], "Yılan oyunu")
            self.assertEqual([f.name for f in files], ["oyun.py", "dosya2.js"])
            self.assertTrue(all(f.read_text("utf-8") for f in files))

    def test_tool_answers_at_once_and_is_honest_when_chrome_is_not_ready(self):
        from plugins import ai_chat
        with patch.object(wc, "available", return_value=(False, "Chrome kapalı.")):
            self.assertIn("Chrome kapalı", ai_chat.run({"action": "ask", "site": "chatgpt", "prompt": "selam"}))
        self.assertIn("Hangi", ai_chat.run({"action": "ask", "site": "deepseek", "prompt": "x"}))
        self.assertIn("ne yazayım", ai_chat.run({"action": "ask", "site": "claude"}))
        self.assertIn("ChatGPT", ai_chat.run({"action": "status"}))

    def test_code_goes_to_claude_by_default(self):
        from plugins import ai_chat
        started = {}
        with patch.object(wc, "available", return_value=(True, "")), \
                patch.object(ai_chat.threading, "Thread") as th:
            th.return_value.start = lambda: None
            out = ai_chat.run({"action": "code", "prompt": "yılan oyunu yaz"})
            started.update(site=th.call_args[1]["args"][1])
        ai_chat._busy.clear()
        self.assertEqual(started["site"], "claude")
        self.assertIn("Claude", out)

    def test_registered_as_a_built_in_tool(self):
        self.assertIn("ai_chat.py", (ROOT / "plugins" / "_shipped.txt").read_text("utf-8").split())
        manifest = json.loads((ROOT / "browser_bridge" / "manifest.json").read_text("utf-8"))
        self.assertGreaterEqual(tuple(map(int, manifest["version"].split("."))), tuple(map(int, wc.NEEDED.split("."))))
        self.assertNotIn("browsingData", manifest["permissions"])        # it never clears a site's sign-in
        js = (ROOT / "browser_bridge" / "background.js").read_text("utf-8")
        for op in ("chat_state", "chat_type", "chat_send", "chat_answer"):
            self.assertIn(f"case '{op}'", js)
        self.assertNotIn("case 'chat_forget'", js)
        self.assertFalse(re.search(r"eval\(|new Function", js))


if __name__ == "__main__":
    unittest.main()
