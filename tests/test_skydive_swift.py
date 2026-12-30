"""The short way: what may go it, which answers are believed, who wins the race."""
import json
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from core import brains, skydive_swift as swift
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


class Groq(unittest.TestCase):
    def test_its_small_quota_is_kept(self):
        now = time.time()
        with mock.patch.object(brains, "is_on", lambda s: s == "groq"), mock.patch.object(brains, "key", lambda _s: "gsk_x"), mock.patch.object(swift, "_rest", [0.0]), mock.patch.object(swift, "_asked", []) as asked:
            self.assertEqual(len(swift.askers()), 1)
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
