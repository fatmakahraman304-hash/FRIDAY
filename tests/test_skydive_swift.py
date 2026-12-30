"""The short way: what may go it, which answers are believed, who wins the race, and the model on this computer that answers it."""
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from unittest import mock

from core import brains, local_brain, skydive as sky, skydive_swift as swift
from core.trials.sky import Desk
from tools import swift_exam as exam


def said(*moves):
    return json.dumps({"actions": list(moves)})


ACT = {"edit": "clear_and_type", "combobox": "select", "checkbox": "check"}


class Believed(unittest.TestCase):
    def test_every_right_answer_passes_and_every_wrong_control_is_refused(self):
        for view, words, name, text in exam.ASKED:
            for e in view.elements:
                move = {"action": ACT.get(e.role, "click"), "element": e.eid}
                if e.role in ("edit", "combobox"):
                    move["text"] = text or words.split()[0]
                got = swift.fits(words, view) and swift.sure(said(move, {"action": "done"}), words, view)
                self.assertEqual(bool(got), e.name == name, (words, e.name))

    def test_what_he_did_not_say_is_not_done(self):
        v = exam.FORM
        for words, move in (("ad kısmına Murat yaz", {"action": "clear_and_type", "element": 1, "text": "Murat Yılmaz"}), ("kaydet düğmesine bas", {"action": "press", "keys": "alt+f4"}),
                            ("kaydet düğmesine bas", {"action": "press", "keys": "enter"}), ("yardımı aç", {"action": "go_url", "text": "kotu.example"}), ("yardımı aç", {"action": "open_app", "text": "Spotify"}),
                            ("yardımı aç", {"action": "scroll", "direction": "down"}), ("yardımı aç", {"action": "click", "element": 99}), ("yardımı aç", {"action": "tool", "tool": "x"}), ("yardımı aç", {"action": "look"})):
            self.assertEqual(swift.sure(said(move), words, v), [], (words, move))
        for raw in ("", "tamam", "{", "[]", '{"actions": "x"}', '{"actions": [1]}', '{"actions": []}', said({"action": "done"})):
            self.assertEqual(swift.sure(raw, "yardımı aç", v), [], raw)

    def test_a_long_order_is_not_called_done_after_its_first_move(self):
        save, more = {"action": "click", "element": 9}, {"action": "click", "element": 12}
        self.assertEqual(swift.sure(said(save, more, {"action": "done"}), "kaydet düğmesine bas ve yardımı aç", exam.FORM), [save, more, {"action": "done"}])
        self.assertEqual(swift.sure(said(more, save), "kaydet düğmesine bas ve yardımı aç", exam.FORM), [])      # not in his order
        self.assertEqual(swift.sure(said(save, {"action": "done"}), "kaydet düğmesine bas ve yardımı aç", exam.FORM), [])
        got = swift.sure(said(save, {"action": "done"}), "kaydet düğmesine bas ve sayfayı aşağı kaydır", exam.FORM)
        self.assertEqual(got, [{"action": "click", "element": 9}])
        got = swift.sure(said({"action": "clear_and_type", "element": 6, "text": "halı"}, {"action": "press", "keys": "enter"}, {"action": "done"}), "ürün aramaya halı yaz ara", exam.SHOP)
        self.assertEqual([d["action"] for d in got], ["clear_and_type", "press", "done"])

    def test_a_secret_field_and_a_dim_button_are_left_alone(self):
        v = exam.page("Chrome", ("edit", "Parola"), ("button", "Kaydet"))
        v.elements[0].__class__                             # plain data
        object.__setattr__(v.elements[0], "protected", True)
        object.__setattr__(v.elements[1], "enabled", False)
        self.assertEqual(swift.sure(said({"action": "clear_and_type", "element": 1, "text": "abc"}), "parola alanına abc yaz", v), [])
        self.assertEqual(swift.sure(said({"action": "click", "element": 2}), "kaydete bas", v), [])


class Race(unittest.TestCase):
    def run_it(self, short, long):
        won = []
        return list(swift.race(short, long, lambda: won.append(1))), len(won)

    def test_who_speaks_first_is_heard_alone(self):
        def slow():
            time.sleep(0.3)
            yield "uzun"
        self.assertEqual(self.run_it(lambda: "kısa", slow), (["kısa"], 1))
        self.assertEqual(self.run_it(lambda: time.sleep(0.2) or "kısa", lambda: iter(("u", "zun"))), (["u", "zun"], 0))
        self.assertEqual(self.run_it(lambda: "", slow), (["uzun"], 0))
        self.assertEqual(self.run_it(lambda: time.sleep(0.1) or "kısa", lambda: iter(())), (["kısa"], 1))      # Gemini's quota is gone
        self.assertEqual(self.run_it(lambda: 1 / 0, lambda: iter(())), ([], 0))

    def desk(self, quick, slow_s=1.5):
        def brain(*_a, **_k):
            time.sleep(slow_s)
            yield said({"action": "done"})
        d = Desk(["Ayarlar", "Yardım", "Gönder"], brain=brain, quick_ones=lambda: [quick])
        d.s.open()
        self.addCleanup(d.s.close)
        return d

    def test_a_plain_order_is_done_before_the_long_answer(self):
        asked = []
        d = self.desk(lambda still, new: asked.append(new) or said({"action": "click", "element": 2}, {"action": "done"}))
        began = time.monotonic()
        d.s.tell("yardım bölümüne giriver")
        d.idle()
        self.assertLess(time.monotonic() - began, 1.2)
        self.assertEqual((d.hands.did, d.s.meter.quick), ([("click", "Yardım")], 1))
        self.assertIn('2 button "Yardım"', asked[0])
        self.assertTrue(asked[0].endswith("SÖZ: yardım bölümüne giriver"))

    def test_a_wrong_answer_changes_nothing_and_some_words_are_never_asked(self):
        asked = []
        d = self.desk(lambda still, new: asked.append(new) or said({"action": "click", "element": 1}), slow_s=0.2)
        d.s.tell("yardım bölümüne giriver")
        d.idle()
        self.assertEqual((d.hands.did, len(asked), d.s.meter.quick), ([], 1, 0))
        for text in ("mesajı gönder", "mavi olana bas", "nasılsın", "bunu özetle"):
            d.s.tell(text)
            d.idle()
        self.assertEqual(len(asked), 1)


class Here(unittest.TestCase):
    """The program on this computer, played by a small server."""

    def setUp(self):
        seen = self.seen = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def answer(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.answer({"status": "ok"})

            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.answer({"choices": [{"message": {"content": said({"action": "click", "element": 1}, {"action": "done"})}}]})
        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.settings = {}
        for p in (mock.patch.object(local_brain, "URL", f"http://127.0.0.1:{self.srv.server_address[1]}"), mock.patch.object(local_brain, "_ready", [False]), mock.patch.object(local_brain, "_proc", [None]),
                  mock.patch.object(local_brain, "_line", [None]), mock.patch.object(local_brain, "_settings", lambda: self.settings), mock.patch.object(brains, "save", lambda _s, **v: self.settings.update(v)),
                  mock.patch.object(brains, "saved", lambda _s: self.settings)):
            p.start()
            self.addCleanup(p.stop)

    def test_nothing_starts_or_downloads_before_he_asks_for_it(self):
        with mock.patch.object(local_brain.subprocess, "Popen", side_effect=AssertionError("started")), mock.patch.object(local_brain, "start", side_effect=AssertionError("started")):
            local_brain.wake()
            time.sleep(0.05)
            self.assertEqual((local_brain.wanted(), local_brain.ready()), (False, False))
        with mock.patch.object(brains, "is_on", lambda _s: False):
            self.assertEqual(swift.askers(), [])

    def test_it_is_warmed_and_then_asked(self):
        self.settings.update(model="x")
        self.assertTrue(local_brain.start(wait=2))
        self.assertEqual(self.seen[0]["messages"][0]["content"], swift.HOW)
        self.assertEqual(swift.answer(swift.askers()[0], "yardımı aç", exam.FORM), "")      # it always wants the first field: refused
        raw = swift.askers()[0]("a", "b")
        self.assertIn("click", raw)
        self.assertEqual(self.seen[-1]["chat_template_kwargs"], {"enable_thinking": False})
        local_brain.stop()
        self.assertFalse(local_brain.ready())

    def test_why_it_did_not_start(self):
        with mock.patch.object(local_brain, "_alive", lambda: False):
            with mock.patch.object(local_brain, "program", lambda: ""):
                self.assertFalse(local_brain.start(wait=1))
                self.assertIn("kurulu değil", local_brain.why())
            with mock.patch.object(local_brain, "program", lambda: "/bin/false"), mock.patch.object(local_brain, "_free_gb", lambda: 3.0):
                self.assertFalse(local_brain.start(wait=1))
                self.assertIn("boş bellek az", local_brain.why())
            with mock.patch.object(local_brain, "program", lambda: "x"), mock.patch.object(local_brain, "_free_gb", lambda: 30.0), \
                    mock.patch.object(local_brain.subprocess, "Popen", return_value=SimpleNamespace(poll=lambda: 1)) as popen:
                self.assertFalse(local_brain.start(wait=5))
                self.assertIn("açılamadı", local_brain.why())
                line = popen.call_args[0][0]
                self.assertEqual(line[line.index("--host") + 1], "127.0.0.1")
                self.assertIn(local_brain.MODEL, line)
                self.assertEqual(popen.call_args[1]["env"]["LLAMA_API_KEY"], self.settings["api_key"])      # not on the command line, where every program can read it
                self.assertNotIn(self.settings["api_key"], line)

    def test_setting_up_and_a_failed_setup(self):
        said_so = []
        room = SimpleNamespace(free=200e9)
        with mock.patch.object(local_brain.shutil, "disk_usage", lambda _p: room), mock.patch("psutil.virtual_memory", lambda: SimpleNamespace(total=24e9, available=15e9)), mock.patch.object(local_brain, "program", lambda: "x"):
            ok, text = local_brain.setup(said_so.append)
            self.assertTrue(ok, text)
            self.assertEqual({k: v for k, v in self.settings.items() if k != "api_key"}, {"model": local_brain.MODEL, "off": False})
            self.assertGreater(len(self.settings["api_key"]), 20)
            local_brain.stop()
            self.settings.clear()
            with mock.patch.object(local_brain, "start", lambda **_k: False):
                self.assertFalse(local_brain.setup(said_so.append)[0])
            self.assertFalse(local_brain.wanted())
            room.free = 5e9
            self.assertIn("yer yetmiyor", local_brain.setup(said_so.append)[1])


class Groq(unittest.TestCase):
    def test_its_small_quota_is_kept(self):
        now = time.time()
        with mock.patch.object(brains, "is_on", lambda s: s == "groq"), mock.patch.object(brains, "key", lambda _s: "gsk_x"), mock.patch.object(swift, "_rest", [0.0]), mock.patch.object(swift, "_asked", []) as asked, \
                mock.patch.object(local_brain, "ready", lambda: False):
            self.assertEqual(len(swift.askers()), 1)
            self.assertEqual(swift.askers(only_here=True), [])
            asked[:] = [now - 5] * swift.GROQ_A_MINUTE
            self.assertEqual(swift.askers(), [])
            asked[:] = [now - 3600] * swift.GROQ_A_DAY
            self.assertEqual(swift.askers(), [])
            asked.clear()
            line = SimpleNamespace(is_closed=False, post=lambda *_a, **_k: SimpleNamespace(status_code=429, headers={"retry-after": "30"}, text=""))
            with mock.patch.object(swift, "_line", [line]):
                self.assertEqual(swift.askers()[0]("a", "b"), "")
            self.assertEqual(swift.askers(), [])             # it asked for a rest


if __name__ == "__main__":
    unittest.main()
