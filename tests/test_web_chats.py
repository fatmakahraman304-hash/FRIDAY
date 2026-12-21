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


def _op_chat_source() -> str:
    js = (ROOT / "browser_bridge" / "background.js").read_text("utf-8")
    start = js.index("function opChat(")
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
        return pw, pw.chromium.launch()
    except Exception:
        return None, None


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
