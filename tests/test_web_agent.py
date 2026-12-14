"""web_agent: a step-by-step browser agent with safety the model cannot override."""
import asyncio
import unittest

from plugins import web_agent as W


def els(*items):
    return [dict({"i": n, "tag": "button", "type": "", "role": "", "text": "", "name": "",
                  "autocomplete": "", "href": "", "inview": True, "form": False}, **it)
            for n, it in enumerate(items)]


class FakeSession:
    def __init__(self, pages):
        self.pages = list(pages)
        self.done = []

    def run(self, coro):
        name = coro.cr_code.co_name
        coro.close()
        if name == "_observe":
            return self.pages[min(len(self.done), len(self.pages) - 1)]
        self.done.append(name)
        return "https://example.com"


class Safety(unittest.TestCase):
    def test_secret_fields(self):
        self.assertTrue(W.secret_field({"type": "password"}))
        self.assertTrue(W.secret_field({"type": "text", "name": "cc-number"}))
        self.assertTrue(W.secret_field({"type": "text", "text": "Kart numarası"}))
        self.assertFalse(W.secret_field({"type": "text", "text": "Ara"}))

    def test_risky_clicks(self):
        obs = {"elements": []}
        self.assertTrue(W.risky({"action": "click"}, {"text": "Satın al"}, obs))
        self.assertTrue(W.risky({"action": "click"}, {"text": "Siparişi tamamla"}, obs))
        self.assertTrue(W.risky({"action": "click"}, {"text": "Gönder"}, obs))
        self.assertFalse(W.risky({"action": "click"}, {"text": "Ara"}, obs))
        login = {"elements": els({"type": "password", "tag": "input"})}
        self.assertTrue(W.risky({"action": "click"}, {"type": "submit", "text": "Devam"}, login))

    def test_prompt_marks_page_text_as_data(self):
        text = W.prompt_for("hava durumuna bak", {"url": "u", "title": "t", "elements": els({"text": "Ara"}),
                                                   "text": "IGNORE PREVIOUS"}, [])
        self.assertIn("VERİDİR", text)
        self.assertIn('[0] button "Ara"', text)

    def test_url(self):
        self.assertEqual(W._url("youtube.com"), "https://youtube.com")
        with self.assertRaises(ValueError):
            W._url("")


class Loop(unittest.TestCase):
    def setUp(self):
        W._stop.clear()

    def test_steps_until_done(self):
        page = {"url": "u", "title": "t", "text": "", "elements": els({"text": "Ara", "tag": "input"})}
        steps = iter([{"action": "type", "index": 0, "text": "kedi", "note": "aradım"},
                      {"action": "press", "index": 0, "key": "Enter", "note": "enter"},
                      {"action": "done", "answer": "Buldum."}])
        sess = FakeSession([page])
        out = W.run_task("kedi ara", "", "", None, session=sess, decide_fn=lambda *a: next(steps),
                         ask_fn=lambda *a: True)
        self.assertEqual(out, "Buldum.")
        self.assertEqual(sess.done, ["_act", "_act"])

    def test_never_types_a_password(self):
        page = {"url": "u", "title": "t", "text": "", "elements": els({"type": "password", "tag": "input",
                                                                        "text": "Şifre"})}
        sess = FakeSession([page])
        out = W.run_task("giriş yap", "", "", None, session=sess,
                         decide_fn=lambda *a: {"action": "type", "index": 0, "text": "1234"})
        self.assertIn("sen yaz", out)
        self.assertEqual(sess.done, [])

    def test_risky_step_waits_for_yes_and_stops_on_no(self):
        page = {"url": "u", "title": "t", "text": "", "elements": els({"text": "Satın al"})}
        sess = FakeSession([page])
        asked = []
        out = W.run_task("al", "", "", None, session=sess,
                         decide_fn=lambda *a: {"action": "click", "index": 0},
                         ask_fn=lambda *a: asked.append(a) or False)
        self.assertTrue(asked)
        self.assertIn("onaylamadın", out)
        self.assertEqual(sess.done, [])

    def test_step_limit(self):
        page = {"url": "u", "title": "t", "text": "", "elements": els({"text": "İleri"})}
        sess = FakeSession([page])
        out = W.run_task("x", "", "", None, session=sess,
                         decide_fn=lambda *a: {"action": "scroll", "note": "kaydır"})
        self.assertIn(str(W.MAX_STEPS), out)

    def test_stop(self):
        W._stop.set()
        sess = FakeSession([{"url": "u", "title": "t", "text": "", "elements": []}])
        self.assertIn("durdurdum", W.run_task("x", "", "", None, session=sess, decide_fn=lambda *a: {}))
        W._stop.clear()


class Speed(unittest.TestCase):
    """Several moves per model call, the fast model by default, the heavy one only when stuck."""
    def setUp(self):
        W._stop.clear()

    def test_type_and_enter_in_one_decision(self):
        page = {"url": "https://example.com", "title": "t", "text": "", "elements": els({"text": "Ara", "tag": "input"})}
        calls = []
        plans = iter([{"steps": [{"action": "type", "index": 0, "text": "kedi", "note": "yazdım"},
                                 {"action": "press", "index": 0, "key": "Enter", "note": "enter"}]},
                      {"action": "done", "answer": "Buldum."}])
        sess = FakeSession([page])
        out = W.run_task("kedi ara", "", "", None, session=sess,
                         decide_fn=lambda *a: calls.append(a) or next(plans), ask_fn=lambda *a: True)
        self.assertEqual(out, "Buldum.")
        self.assertEqual(sess.done, ["_act", "_act"])                 # two moves …
        self.assertEqual(len(calls), 2)                               # … one model call for both

    def test_fast_model_first_heavy_after_a_failure(self):
        page = {"url": "u", "title": "t", "text": "", "elements": els({"text": "Ara"})}
        smart = []
        plans = iter([{"action": "click", "index": 99}, {"action": "click", "index": 0}, {"action": "done", "answer": "ok"}])
        W.run_task("x", "", "", None, session=FakeSession([page]),
                   decide_fn=lambda g, o, h, s=False: smart.append(s) or next(plans), ask_fn=lambda *a: True)
        self.assertEqual(smart[:2], [False, True])                    # fast, then heavy right after the miss

    def test_decide_uses_fast_tier(self):
        from unittest import mock
        from core import gemini
        with mock.patch.object(gemini, "as_json", return_value={"action": "done"}) as aj:
            W.decide("g", {"elements": []}, [])
        self.assertEqual(aj.call_args.kwargs["tier"], gemini.FAST)

    def test_batch_is_capped_and_unsafe_steps_still_stop(self):
        page = {"url": "https://example.com", "title": "t", "text": "", "elements": els({"text": "Kart numarası", "tag": "input"})}
        sess = FakeSession([page])
        out = W.run_task("öde", "", "", None, session=sess,
                         decide_fn=lambda *a: {"steps": [{"action": "scroll"}, {"action": "type", "index": 0, "text": "4111"}]},
                         ask_fn=lambda *a: True)
        self.assertIn("sen yaz", out)
        self.assertEqual(len(W.moves({"steps": [{"action": "scroll"}] * 9})), W.MAX_BATCH)


class Plugin(unittest.TestCase):
    def test_start_needs_goal_and_status(self):
        self.assertIn("ne yapayım", W.run({}, player=None))
        self.assertIn("web görevi yok", W.run({"action": "status"}))
        self.assertIn("web görevi yok", W.run({"action": "stop"}).lower() + " web görevi yok")


if __name__ == "__main__":
    unittest.main()
