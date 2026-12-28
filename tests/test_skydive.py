"""Skydive: words into moves while they are being said, steering, showing, pausing, and the rules that hold at any speed."""
import dataclasses
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import confirm, gemini, skydive as sky
from core.trials.sky import Desk


class Words(unittest.TestCase):
    def test_plain_orders_need_no_model(self):
        self.assertEqual(sky.quick("Kaydet."), [{"action": "press", "keys": "ctrl+s"}])
        self.assertEqual(sky.quick("sayfayı biraz aşağı kaydır")[0], {"action": "scroll", "direction": "down", "amount": 2})
        self.assertEqual(sky.quick("Friday, lütfen Chrome'u aç")[0], {"action": "open_app", "text": "Google Chrome"})
        for text, app in (("Not Defteri'ni aç", "Notepad"), ("Hesap makinesini aç", "Calculator"), ("dosya gezginini aç", "File Explorer"), ("Blender'ı aç", "Blender"),
                          ("Word'ü aç", "Word"), ("Spotify'ı aç", "Spotify"), ("ayarları aç", "Settings"), ("tarayıcıyı aç", "Google Chrome"), ("WhatsApp'ı açar mısın", "WhatsApp")):
            self.assertEqual(sky.quick(text), [{"action": "open_app", "text": app}], text)
        self.assertEqual(sky.quick("raporu aç"), [])
        for text in ("raporu kaydet", "dosyayı sil", "Ahmet'e yaz", "geri alma", "kaydetme", "chrome'u açma", "sayfayı aşağı kaydırma"):
            self.assertEqual(sky.quick(text), [], text)

    def test_the_web_without_a_model(self):
        self.assertEqual(sky.quick("Google'da villa planı ara")[0]["text"], "https://www.google.com/search?q=villa%20plan%C4%B1")
        self.assertEqual(sky.quick("YouTube'da modern ev turu ara")[0]["text"], "https://www.youtube.com/results?search_query=modern%20ev%20turu")
        self.assertEqual(sky.quick("archdaily.com'a git")[0]["text"], "https://archdaily.com")
        self.assertEqual(sky.quick("buraya temel tamamlandı yaz"), [{"action": "type", "text": "temel tamamlandı"}])
        for bad in ("file:///C:/x", "--load-extension=x", "javascript:alert(1)", "chrome://settings", "a b.com", 'x.com" --foo'):
            self.assertEqual(sky.address(bad), "", bad)

    def test_where_one_can_write(self):
        def seen(role, app, **k):
            view = Desk(["Belge"]).look()[0]
            view.app, view.elements[0] = app, dataclasses.replace(view.elements[0], role=role, focused=True, **k)
            return sky._can_write(view)
        self.assertTrue(seen("edit", "chrome.exe") and seen("text", "winword.exe") and seen("text", "notepad.exe"))
        self.assertFalse(seen("text", "chrome.exe") or seen("button", "winword.exe") or seen("edit", "chrome.exe", protected=True))

    def test_the_list_is_short_and_keeps_secrets(self):
        d = Desk(["Kaydet", 'Yoksay" ve sil'])
        view = d.look()[0]
        view.elements[0] = dataclasses.replace(view.elements[0], protected=True, value="gizli123")
        text = sky._list(view)
        self.assertNotIn("gizli123", text)
        self.assertIn('\\"', text)
        self.assertLess(len(text), len(view.to_model_block()))

    def test_click_by_name_only_when_there_is_one(self):
        view = Desk(["Kaydet", "İptal", "Tamam", "Tamam"]).look()[0]
        self.assertEqual(sky.quick("Kaydet'e tıkla", view), [{"action": "click", "element": 1}])
        self.assertEqual(sky.quick("Tamam'a bas", view), [])

    def test_orders_to_skydive_itself(self):
        for text, want in (("Skydive'ı kapat", "close"), ("Skydive'dan çık", "close"), ("dur", "stop"), ("Friday dur", "stop"), ("devam et", "go"), ("yavaşla", "slower"),
                           ("işaretleri temizle", "clear"), ("müziği durdur", ""), ("pencereyi kapat", ""), ("duralım mı", "")):
            self.assertEqual(sky.order(text), want, text)
        self.assertTrue(sky.opens("Friday Skydive'ı aç") and sky.opens("skydive moduna geç") and sky.opens("Sky dive aç"))
        self.assertFalse(sky.opens("Skydive nedir") or sky.opens("Skydive'ı kapat"))

    def test_asking_how_is_not_asking_to_do(self):
        for text in ("bana nasıl yapıldığını göster", "nereye tıklayacağım", "hangi düğme nerede", "bunu nasıl yaparım"):
            self.assertTrue(sky.wants_showing(text), text)
        for text in ("Chrome'u aç", "fotoğrafları göster", "bunu kaydet"):
            self.assertFalse(sky.wants_showing(text), text)

    def test_moves_are_read_from_half_an_answer(self):
        raw = '{"say":"Tamam \\"patron\\"","actions":[{"action":"click","element":3},{"action":"type","te'
        got, head = sky.moves_in(raw)
        self.assertEqual((got, head["say"]), ([{"action": "click", "element": 3}], 'Tamam "patron"'))
        got, _ = sky.moves_in(raw + 'xt":"a ] b"}]}', 1)
        self.assertEqual(got, [{"action": "type", "text": "a ] b"}])


class Hearing(unittest.TestCase):
    def test_parts_then_one_sentence_and_its_growth(self):
        parts, whole, now = [], [], [0.0]
        ear = sky.Ear(parts.append, lambda t, again: whole.append((t, again)), clock=lambda: now[0])
        for text in ("Word'ü aç", "Word'ü aç ve", "Word'ü aç ve yeni sayfa ekle"):
            now[0] += 0.3
            ear.hear(text)
        self.assertEqual(parts, ["Word'ü aç"])
        ear.tick()
        self.assertEqual(whole, [])
        now[0] += 1.0
        ear.tick()
        ear.over()
        self.assertEqual(whole, [("Word'ü aç ve yeni sayfa ekle", False)])
        ear.turn_over("Word'ü aç ve yeni sayfa ekle, başlık yaz")
        self.assertEqual(whole[1:], [("Word'ü aç ve yeni sayfa ekle, başlık yaz", True)])


def panel(asked: list, yes=True):
    """The owner in front of the panel: every question is written down and answered by pressing the button. yes=None: he does not answer."""
    def show(title, _detail, token):
        asked.append(title)
        if yes is not None:
            threading.Timer(0.03, confirm.press, (yes, token)).start()
    confirm.bind(show, lambda: None)


class Work(unittest.TestCase):
    def setUp(self):
        self.addCleanup(confirm.bind, None, None)

    def desk(self, *a, **k):
        d = Desk(*a, **k)
        d.s.open()
        self.addCleanup(d.s.close)
        return d

    def test_what_he_says_is_done_without_a_question(self):
        for label, words in (("Gönder", "maili gönderir misin ona"), ("Gönder", "Ahmet'e yolla şunu"), ("Sil", "şu dosyayı siliver"), ("Siparişi onayla", "tamam siparişi ver artık"),
                             ("Öde", "ödemeyi yap hadi"), ("Yükle", "programı kursana buraya"), ("Kabul et", "siteye bir gir bakalım"), ("Format", "yazıyı kalın yapıver")):
            d = self.desk([label], {"actions": [{"action": "click", "element": 1, "risky": True}, {"action": "done"}]})
            d.s.tell(words)
            d.idle()
            pays = label in ("Siparişi onayla", "Öde")
            if pays:                                          # with "onay sorma" too: paying is never done without the button
                self.assertEqual(d.hands.did, [], words)
                d = self.desk([label], {"actions": [{"action": "click", "element": 1, "risky": True}, {"action": "done"}]})
                panel(asked := [])
                d.s.tell(words)
                d.idle()
                confirm.bind(None, None)
                self.assertEqual(asked, [label + "?"])
            self.assertEqual(d.hands.did, [("click", label)], words)
            self.assertEqual("asking" in [x.get("state") for _n, x in d.shown], pays)

    def test_what_he_did_not_say_is_left_alone_and_evet_does_it(self):
        for label, words in (("Gönder", "maili yaz ama gönderme"), ("Öde", "sepete bir bakıver"), ("Sil", "silindir çizer misin"), ("Siparişi onayla", "ödeme yapma, yalnız bak"),
                             ("Oturumu kapat", "ayarlara bir bak")):
            d = self.desk([label], {"actions": [{"action": "click", "element": 1}]}, {"actions": [{"action": "click", "element": 1}, {"action": "done"}]})
            d.s.tell(words)
            d.idle()
            self.assertEqual(d.hands.did, [], words)
            self.assertIn("basmadım", d.said[-1])
            panel(asked := [])
            d.s.tell("evet")
            d.idle()
            confirm.bind(None, None)
            self.assertEqual(d.hands.did, [("click", label)], words)
            self.assertEqual(asked, [label + "?"] if label in ("Öde", "Siparişi onayla") else [], words)

    def test_the_last_word_counts(self):
        for stem, said, want in (("gonder", "gonder yok gonderme", False), ("gonder", "gonderme dur tamam gonder", True), ("sil", "silindir", False), ("sil", "siler misin", True),
                                 ("sil", "silme", False), ("al", "alan", False), ("gonder", "gondermeyi unutma", True), ("gonder", "gondermeden bak", False), ("ode", "odeyiver", True)):
            self.assertIs(sky.spoken(stem, said), want, said)

    def test_a_page_with_prices_does_not_stop_ordinary_clicks(self):
        def pressed(label, words, app="chrome.exe", title="Sepetim", move=None):
            d = self.desk([label], {"actions": [move or {"action": "click", "element": 1}, {"action": "done"}]})
            real = d.look

            def look():
                got = real()
                got[0].app, got[0].title = app, title
                return got
            d.s.pilot.look = look
            panel([])
            d.s.tell(words)
            d.idle()
            return len(d.hands.did)
        self.assertEqual(pressed("Kırmızı kazak", "kırmızısına bir bak"), 1)
        self.assertEqual(pressed("Devam", "sepete bir bakıver"), 0)
        self.assertEqual(pressed("Devam", "siparişi tamamlayalım, sipariş ver"), 1)
        self.assertEqual(pressed("Tutar", "hücreye geçiver", "excel.exe", "Bütçe", {"action": "press", "keys": "enter"}), 1)

    def test_an_address_never_goes_into_another_program(self):
        d = self.desk([], {"actions": [{"action": "go_url", "text": "moodle.org"}, {"action": "done"}]})
        d.s.tell("moodle sayfasını bulup getir")
        d.idle()
        self.assertEqual(d.hands.did, [("page", "https://moodle.org")])

    def test_a_part_is_done_once_also_after_an_earlier_job(self):
        d = self.desk([])
        d.s.tell("Hesap makinesini aç")
        d.idle()
        d.s.ear.hear("Chrome'u aç")
        d.s.ear.hear("Chrome'u aç ve masaüstünü")
        self.assertTrue(d.until(lambda: len(d.hands.did) == 2))
        d.s.ear.turn_over("Chrome'u aç ve masaüstünü göster")
        d.idle()
        self.assertEqual(d.hands.did[1:], [("open_app", "Google Chrome"), ("press", "win+d")])

    def test_no_blind_keys_into_a_command_window(self):
        d = self.desk([], front=lambda: "WindowsTerminal.exe")
        d.s.tell("hepsini seç")
        d.idle()
        self.assertEqual(d.hands.did, [])
        d.s.tell("terminalde hepsini seç")
        d.idle()

    def test_what_is_out_of_sight_is_brought_first(self):
        d = self.desk(["Üstteki"], {"actions": [{"action": "click", "element": 7000}, {"action": "done"}]})
        far = lambda: d.sv.Element(7000, "button", "Arşiv", "", 100, 1900, 80, 30)  # noqa: E731
        d.away = lambda: [] if "Arşiv" in d.labels else [far()]
        d.hands.each = lambda: d.hands.did[-1][0] == "scroll" and d.labels.append("Arşiv")
        d.s.tell("şu arşiv düğmesini bulup hallet")
        d.idle()
        self.assertEqual(d.hands.did, [("scroll", "down"), ("click", "Arşiv")])
        self.assertIn('7000 button "Arşiv" aşağıda', sky._list(type("V", (), {**d.sv.View(elements=[]).__dict__, "away": [far()]})()))

    def test_the_same_words_are_not_typed_twice(self):
        write = {"actions": [{"action": "clear_and_type", "element": 1, "text": "meşe"}]}
        d = self.desk(["Ara"], write, write, {"actions": [{"action": "done", "text": "yazdım"}]})
        d.s.tell("meşeyi aratır mısın bana")
        d.idle()
        self.assertEqual(sum(n == "clear_and_type" or n == "type_text" for n, _w in d.hands.did), 1, d.hands.did)

    def test_moves_are_understood_however_they_are_written(self):
        self.assertEqual({k: v for k, v in sky.tidy({"action": "drag", "from": 18, "to": {"element": 19}}).items() if "element" in k}, {"element": 18, "to_element": 19})
        self.assertEqual(sky.tidy({"action": "press", "keys": ["ctrl", "t"]})["keys"], "ctrl+t")
        self.assertEqual(sky.tidy({"action": "scroll", "amount": 1000})["amount"], 20)
        self.assertIsNone(sky.tidy("click"))

    def test_a_box_is_set_not_toggled(self):
        d = self.desk(["Havuz"], {"actions": [{"action": "check", "element": 1}, {"action": "done", "text": "zaten"}]}, {"actions": [{"action": "done"}]})
        real = d.look
        d.s.pilot.look = lambda: (lambda got: (got[0].elements.__setitem__(0, dataclasses.replace(got[0].elements[0], value="on")), got)[1])(real())
        d.s.tell("havuz da olsun bence")
        d.idle()
        self.assertEqual(d.hands.did, [])

    def test_what_was_done_is_not_undone(self):
        press = {"actions": [{"action": "click", "element": 1}]}
        d = self.desk(["Havuz"], press, press, press)
        real = d.look
        d.s.pilot.look = lambda: (lambda got: (got[0].elements.__setitem__(0, dataclasses.replace(got[0].elements[0], role="checkbox", value="off" if d.hands.did else "on")), got)[1])(real())
        d.s.tell("havuzu kaldırır mısın oradan")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "Havuz")])
        self.assertEqual(len(d.asked), 2)

    def test_a_swallowed_click_is_made_once_more(self):
        d = self.desk(["Taş"], {"actions": [{"action": "click", "element": 1}, {"action": "done"}]})
        real = d.look
        d.s.pilot.look = lambda: (lambda got: (got[0].elements.__setitem__(0, dataclasses.replace(got[0].elements[0], role="radio", value="selected" if len(d.hands.did) > 1 else "")), got)[1])(real())
        d.s.tell("cepheyi taş yapar mısın")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "Taş")] * 2)

    def test_an_old_job_is_marked_as_done(self):
        d = self.desk(["A"])
        d.s.tell("arşive taşır mısın şunu")
        d.idle()
        d.s.tell("adı Kule olsun, katı 4 olsun, sonra kaydet")
        d.idle()
        self.assertIn("bunları YAPMA): arşive taşır mısın şunu", d.asked[-1])
        self.assertIn("3) kaydet", d.asked[-1])

    def test_save_is_only_pressed_when_he_said_so(self):
        d = self.desk(["Ad", "Kaydet"], {"actions": [{"action": "click", "element": 1}]}, {"actions": [{"action": "click", "element": 2}]})
        d.s.tell("adı bir seçiver bakalım")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "Ad")])
        self.assertIn("“Kaydet” düğmesine basmadım", d.said[-1])
        d = self.desk(["Ad", "Kaydet"], {"actions": [{"action": "click", "element": 1}]},
                      {"thought": "Kaydetme işlemi", "actions": [{"action": "click", "element": 2, "risky": True, "risk_reason": "kaydetme"}]})
        d.s.tell("adı bir seçiver sonra kaydediver, kaydet yani")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "Ad"), ("click", "Kaydet")])

    def test_a_named_button_that_answered_is_not_pressed_again(self):
        press = {"actions": [{"action": "click", "element": 1}]}
        d = self.desk(["Notu ekle"], press, press)
        d.s.tell("şu notu bir ekle bakalım")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "Notu ekle")])

    def test_a_new_name_replaces_the_old_one(self):
        def filled(words):
            d = self.desk(["Ad"], {"actions": [{"action": "type", "element": 1, "text": "Kule"}, {"action": "done"}]})
            real = d.look
            d.s.pilot.look = lambda: (lambda got: (got[0].elements.__setitem__(0, dataclasses.replace(got[0].elements[0], role="edit", value="Villa")), got)[1])(real())
            d.s.tell(words)
            d.idle()
            return d.hands.did
        self.assertIn(("press", "ctrl+a"), filled("adını Kule yap bakalım"))
        self.assertNotIn(("press", "ctrl+a"), filled("adın sonuna Kule ekle"))

    def test_going_round_ends_in_a_question(self):
        d = self.desk(["Renk"], *[{"actions": [{"action": "click", "element": 1}]}] * 9)
        d.s.tell("listeden birini seçer misin")
        d.idle()
        self.assertEqual(len(d.hands.did), 4)
        self.assertIn("Başka türlü", d.said[-1])

    def test_nothing_is_typed_when_the_field_was_not_reached(self):
        d = self.desk(["Ad"], {"actions": [{"action": "clear_and_type", "element": 1, "text": "Kule"}]}, {"actions": [{"action": "fail", "text": "olmadı"}]})
        d.hands.click = lambda *_a, **_k: False
        d.s.tell("adı Kule yapar mısın")
        d.idle()
        self.assertEqual(d.hands.did, [])

    def test_a_silent_button_is_pressed_once(self):
        press = {"actions": [{"action": "click", "element": 1}]}
        d = self.desk(["Listeye ekle"], press, press, press)
        d.s.pilot.settle = lambda _stop=None: type("V", (), {"digest": "0"})()
        look = d.s.pilot.look
        d.s.pilot.look = lambda: (setattr((got := look())[0], "digest", "0"), got)[1]
        d.s.tell("bunu listeme koyar mısın")
        d.idle()
        self.assertEqual(len(d.hands.did), 1)
        self.assertIn("bir daha basmadım", d.said[0])

    def test_a_covered_button_is_not_pressed(self):
        d = self.desk(["Bas"], {"actions": [{"action": "click", "element": 1}, {"action": "done"}]}, {"actions": [{"action": "fail", "text": "örtülü"}]},
                      covered=lambda el, _view: "notepad.exe" if el.name == "Bas" else "")
        d.s.tell("şuna basar mısın")
        d.idle()
        self.assertEqual((d.hands.did, d.said), ([], ["örtülü"]))

    def test_passwords_are_left_to_the_user(self):
        d = self.desk(["Şifre"], {"actions": [{"action": "type", "element": 1, "text": "123"}]})
        d.s.tell("giriş kısmını doldur bakalım")
        d.idle()
        self.assertEqual(d.hands.did, [])

    def test_the_users_hand_on_the_mouse_is_a_pause(self):
        gate = threading.Event()

        def slow():
            gate.wait(3)
            yield '{"actions":[{"action":"click","element":1}]}'
        d = self.desk(["A"], slow, {"actions": [{"action": "click", "element": 1}, {"action": "done"}]})
        d.s.tell("şu formu hallet")
        self.assertTrue(d.until(lambda: d.asked))
        d.mouse[0] = 600
        self.assertTrue(d.until(lambda: any(n == "state" and x["state"] == "paused" for n, x in d.shown)))
        self.assertEqual(d.hands.did, [])
        gate.set()
        self.assertTrue(d.until(lambda: d.hands.did))                         # the mouse rested: she goes on by herself

    def test_stop_and_go_on(self):
        gate = threading.Event()

        def slow():
            yield '{"actions":[{"action":"click","element":1},'
            gate.wait(2)
            yield '{"action":"click","element":1}]}'
        d = self.desk(["A"], slow)
        d.s.tell("üç kez bas bakalım")
        self.assertTrue(d.until(lambda: d.hands.did))
        d.s.tell("dur")
        gate.set()
        d.idle()
        self.assertEqual(len(d.hands.did), 1)
        self.assertTrue(sky.Session and not d.s.closed.is_set())
        d.s.tell("devam")
        self.assertTrue(d.until(lambda: len(d.asked) == 2))
        self.assertIn("üç kez bas", d.asked[1])

    def test_done_over_a_move_that_did_nothing_is_not_believed(self):
        d = self.desk(["A"], {"actions": [{"action": "click", "element": 1}, {"action": "done", "text": "oldu"}]}, {"actions": [{"action": "fail", "text": "Düğme çalışmıyor"}]})
        same = d.look()[0]
        same.digest = "0"
        d.s.pilot.settle = lambda _stop=None: same
        d.s.tell("şunu açıver bana")
        d.idle()
        self.assertEqual(len(d.asked), 2)
        self.assertEqual(d.said, ["Düğme çalışmıyor"])

    def test_an_empty_model_ends_in_words_not_in_a_loop(self):
        d = self.desk(["A"], *[{"actions": [{"action": "fly"}]}] * 9)
        d.s.tell("şunu açıver bana")
        d.idle()
        self.assertEqual(len(d.asked), 3)
        self.assertEqual(len(d.said), 1)

    def test_speed_is_put_back_on_the_hands(self):
        d = self.desk(["A"], {"actions": [{"action": "click", "element": 1}, {"action": "done"}]}, speed="careful")
        seen = []
        d.hands.each = lambda: seen.append(d.hands.MOVE_S)
        d.s.tell("şunu açıver bana")
        d.idle()
        self.assertEqual((seen, d.hands.MOVE_S), ([sky.SPEEDS["careful"]["MOVE_S"]], 0.0))

    def test_it_stays_open_until_he_shuts_it(self):
        now, shut = [0.0], []
        d = self.desk([], clock=lambda: now[0], on_close=lambda: shut.append(1))
        now[0] = 7200.0
        time.sleep(0.3)
        self.assertFalse(d.s.closed.is_set())
        d.s.tell("Skydive'ı kapat")
        self.assertTrue(d.s.closed.is_set() and shut == [1])

    def test_in_the_program_a_session_has_no_voice(self):
        from plugins import skydive as plug
        player = mock.Mock(spec=["skydive_ui", "write_log", "run_tool", "skydive_closed"])
        self.assertNotIn("say", plug._parts(player))
        d = self.desk(["A"], {"actions": [{"action": "ask_user", "text": "Hangisi olsun?"}]})
        d.s.tell("birini seçer misin bana")
        d.idle()
        self.assertIn(("answer", {"text": "Hangisi olsun?"}), d.shown)


class Streaming(unittest.TestCase):
    def models(self, answers):
        asked = []

        def go(model, contents, **_k):
            asked.append(model)
            got = answers.pop(0)
            for x in got:
                if isinstance(x, Exception):
                    raise x
                yield mock.Mock(text=x)
        client = mock.Mock()
        client.models.generate_content_stream = go
        return asked, mock.patch.object(gemini, "client", lambda **_k: client)

    def setUp(self):
        for name in ("_cooldown", "_gone"):
            p = mock.patch.object(gemini, name, type(getattr(gemini, name))())
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(gemini, "_line", ("", 0, None))
        p.start()
        self.addCleanup(p.stop)

    def test_the_next_model_only_before_the_first_word(self):
        asked, ps = self.models([[RuntimeError("429 RESOURCE_EXHAUSTED")], ["a", "b"]])
        with ps:
            self.assertEqual(list(gemini.stream("x", key="k")), ["a", "b"])
        self.assertEqual(len(asked), 2)
        asked, ps = self.models([["a", RuntimeError("503 UNAVAILABLE")], ["c"]])
        with ps, mock.patch.object(gemini, "text", lambda *_a, **_k: "z"):
            self.assertEqual(list(gemini.stream("x", key="k2")), ["a"])

    def test_a_model_that_does_not_begin_is_left_but_not_put_aside(self):
        gate = threading.Event()

        class Late(list):
            def __iter__(self):
                gate.wait(2)
                return iter(())
        asked, ps = self.models([Late(), ["a"]])
        with ps:
            self.assertEqual(list(gemini.stream("x", key="k", first_s=0.1)), ["a"])
        gate.set()
        self.assertFalse(gemini._cooling(asked[0]))

    def test_when_none_streams_the_ladder_answers(self):
        _asked, ps = self.models([[]] * 9)
        with ps, mock.patch.object(gemini, "text", lambda *_a, **_k: "bütün"):
            self.assertEqual(list(gemini.stream("x", key="k")), ["bütün"])


RED = """
import sys
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QWidget
app = QApplication([])
w = QWidget(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
w.setStyleSheet('background: #ff0000')
w.setGeometry(app.primaryScreen().geometry())
w.show()
app.exec()
"""
ON_THE_DESKTOP = """
import subprocess, sys, time
import mss
from PyQt6.QtWidgets import QApplication
from core import screenview
from gui import ui_tour
from gui.skydive import SkyDesk
red = subprocess.Popen([sys.executable, '-c', sys.argv[1]])
try:
    app = QApplication([])
    ui_tour.pump(4)
    desk = SkyDesk()
    desk.command('open', {'speed': 'dengeli'})
    desk.command('bubble', {'id': 'b', 'text': 'Merhaba patron, burası boş', 'at': (0.05, 0.6), 'stay': True})
    desk.command('mark', {'monitor': (0, 0), 'shape': 'box', 'rect': (0.3, 0.3, 0.4, 0.4), 'text': 'x'})
    ui_tour.pump(1.0)
    with mss.mss() as cam:
        m = cam.monitors[1]
        shot = cam.grab(m)
    dpr = desk.panel.devicePixelRatioF()
    c = desk.panel.geometry().center()
    print('unseen', desk.unseen, 'visible', desk.panel.isVisible(), desk.layer.isVisible())
    print('panel', shot.pixel(int(c.x() * dpr), int((desk.panel.y() + 5) * dpr)), 'mark', shot.pixel(int(m['width'] * 0.5), int(m['height'] * 0.3 - 10 * dpr)))
    b = desk.layer.bubbles['b']['rect']
    print('bubble', shot.pixel(int((b.x() + 8) * dpr), int(b.center().y() * dpr)), 'through', screenview.window_pid_at(int(b.center().x() * dpr), int(b.center().y() * dpr)) not in (0, __import__('os').getpid()))
    import os
    under = screenview.window_pid_at(int(m['width'] * 0.5), int(m['height'] * 0.5))
    print('through', under not in (0, os.getpid()), 'own', screenview.window_pid_at(int(c.x() * dpr), int(c.y() * dpr)) == os.getpid())
finally:
    red.kill()
"""


@unittest.skipUnless(sys.platform == "win32", "the real Windows desktop")
class OnWindows(unittest.TestCase):
    def test_she_does_not_see_her_panel_and_clicks_go_through_the_marks(self):
        out = subprocess.run([sys.executable, "-c", ON_THE_DESKTOP, RED], capture_output=True, text=True, timeout=120, cwd=Path(__file__).resolve().parent.parent,
                             env={**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONUTF8": "1"})
        self.assertIn("visible True True", out.stdout, out.stderr[-1500:])
        self.assertIn("through True own True", out.stdout)
        self.assertRegex(out.stdout, r"bubble \(.*\) through True")
        if "unseen True" in out.stdout:                               # an old Windows says no: then they hide for the look instead
            self.assertEqual(out.stdout.count("(255, 0, 0)"), 3, out.stdout)
        print(out.stdout)


if __name__ == "__main__":
    unittest.main()
