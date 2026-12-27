"""Skydive's live half: what it sees between two questions to a model, what never reaches one, what is asked first, what is taken back,
and what a lost line or a long day does to it."""
import dataclasses
import io
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from core import brains, confirm, pdf_ocr, screen_agent as sa, screen_secrets as secrets, screen_stream, screen_watch as sw, screenview as sv, skydive as sky, skydive_meter as meters
from core.trials.sky import Desk
from tests.test_skydive import panel

DONE = {"actions": [{"action": "done"}]}


def click(n=1, **more):
    return {"actions": [{"action": "click", "element": n, **more}, {"action": "done"}]}


def view(*rows, **k):
    els = [sv.Element(i, r[0], r[1], r[2] if len(r) > 2 else "", *(r[3] if len(r) > 3 else (100, 100 + 60 * i, 200, 30))) for i, r in enumerate(rows)]
    return sv.View(source="uia", degraded=False, app="chrome.exe", title="Sayfa", bounds=(0, 0, 1920, 1080), window_rect=(0, 0, 1920, 1080), elements=els, **k)


class Case(unittest.TestCase):
    def setUp(self):
        self.addCleanup(confirm.bind, None, None)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "yarim.json"
        p = mock.patch.object(meters, "_path", lambda: self.file)
        p.start()
        self.addCleanup(p.stop)

    def desk(self, *a, **k):
        d = Desk(*a, **k)
        d.s.open()
        self.addCleanup(d.s.close)
        return d

    def fields(self, d, **values):
        """Controls that hold something and change when they are clicked and written into, as real ones do. values: name=(role, value)."""
        d.values, d.at, d.all = dict(values), [None], [False]
        d.labels[:] = list(values)

        def look():
            v = type(d).look(d)[0]
            v.elements = [dataclasses.replace(e, role=d.values[e.name][0], value=d.values[e.name][1]) for e in v.elements]
            v.digest = json.dumps(d.values, sort_keys=True)
            return v, b"jpg", {"left": 0, "top": 0, "k": 1.0, "w": 1000, "h": 800}

        def moved():
            what, on = d.hands.did[-1]
            d.mouse[0] += 150 if what == "click" else 0           # a hand that clicks moves the pointer
            role, was = d.values.get(on, ("", ""))
            if what == "click":
                d.at[0], d.all[0] = on, False
                if role == "checkbox":
                    d.values[on] = (role, "off" if was == "on" else "on")
                if role == "button":
                    d.values[on] = (role, "basıldı")
                if role == "radio":
                    d.values.update({k: (r, "selected" if k == on else "") for k, (r, _v) in d.values.items() if r == "radio"})
            elif what == "press" and on == "ctrl+a":
                d.all[0] = True
            elif what == "press" and on == "delete" and d.all[0]:
                d.values[d.at[0]] = ("edit", "")
            elif what == "type_text":
                role, was = d.values[d.at[0]]
                d.values[d.at[0]] = (role, on if d.all[0] or role == "combobox" else was + on)
                d.all[0] = False
        d.s.pilot.look, d.s.pilot.settle, d.hands.each = look, lambda _stop=None: look()[0], moved
        return d


class Secrets(unittest.TestCase):
    def test_what_is_hidden_and_what_is_not(self):
        for text in ("Kart: 4111 1111 1111 1111", "5500-0000-0000-0004", "Doğrulama kodunuz 483920", "483 920 onay kodunuz", "Your verification code is: 482913", "CVV 123", "şifre: hunter22x"):
            self.assertIn(secrets.HIDDEN, secrets.hide(text), text)
        for text in ("Toplam 1.234.567,89 TL", "Tel 0533 123 45 67", "ISBN 978-3-16-148410-0", "Teslim: 14 Mart 2026", "Oda 101, kat 3", "4111 1111 1111 1112", "Çizim ölçeği 1:100"):
            self.assertEqual(secrets.hide(text), text)

    def test_list_and_picture_lose_them_together(self):
        v = view(("text", "Kart no 4111 1111 1111 1111", "", (100, 100, 300, 40)), ("text", "Doğrulama kodunuz", "", (600, 100, 200, 30)), ("text", "731 204", "", (620, 150, 90, 30)),
                 ("edit", "Şifre", "acik123", (100, 400, 200, 30)), ("text", "731 204", "", (1500, 900, 90, 30)), ("text", "Proje 2026", "", (100, 600, 200, 30)))
        v.elements.append(dataclasses.replace(v.elements[3], eid=9, name="Gizli", value="", protected=True, left=900))
        white = Image.new("RGB", (1920, 1080), "white")
        with mock.patch.object(sv, "capture", lambda *_a: (white, {"left": 0, "top": 0, "width": 1920, "height": 1080}, 1.0)):
            got, jpeg, m = sa.default_look(view=v)
            again = sa.default_look(view=v)[1]                       # the same reading used twice: the places are still known
        text = sky._list(got)
        for bad in ("4111", "acik123"):
            self.assertNotIn(bad, text)
        self.assertEqual(text.count("731 204"), 1)                   # beside the words that call it a code it is one; far away it is a number
        self.assertIn("Proje 2026", text)
        for picture in (jpeg, again):
            shot = np.asarray(Image.open(io.BytesIO(picture)).convert("L"))

            def dark(x, y):
                return shot[int(y * m["k"]), int(x * m["k"])] < 60
            self.assertTrue(dark(250, 135) and dark(660, 170) and dark(200, 425) and dark(1000, 425))
            self.assertFalse(dark(1545, 935) or dark(150, 635))

    def test_a_page_that_only_contains_the_secret_stays_visible(self):
        v = view(("text", "Kart 4111 1111 1111 1111 ve uzun bir sayfa", "", (0, 0, 1900, 1000)), ("text", "4111 1111 1111 1111", "", (50, 50, 200, 30)))
        self.assertEqual(secrets.cover(v), [(50, 50, 200, 30)])

    def test_words_history_and_card_go_out_clean(self):
        step = sa.Step(1, "type", target="Kart 4111 1111 1111 1111", text="x")
        asked = sky.question("kartım 4111 1111 1111 1111", view(("button", "A")), {"w": 1, "h": 1}, [step], "kod: doğrulama kodu 445566")
        self.assertNotIn("4111", asked)
        self.assertNotIn("445566", asked)


class Typing(Case):
    def test_a_card_number_is_never_typed(self):
        d = self.desk(["Not"], {"actions": [{"action": "type", "element": 1, "text": "4111 1111 1111 1111"}]})
        d.s.tell("notu dolduruver")
        d.idle()
        self.assertEqual(d.hands.did, [])
        self.assertIn("kart numarası", json.dumps(d.shown, ensure_ascii=False))
        d.s.tell("buraya 4111 1111 1111 1111 yaz")
        d.idle()
        self.assertEqual(d.hands.did, [])


class Asking(Case):
    def test_the_six_kinds_are_asked_once_and_yes_does_them(self):
        for label, words in (("Öde", "ödemeyi yap hadi"), ("Siparişi onayla", "siparişi ver"), ("Sil", "şu dosyayı siler misin"), ("Gönder", "maili gönderir misin"), ("Yükle", "programı kur buraya"),
                             ("Kaldır", "programı kaldırıver")):
            for yes in (True, False):
                d = self.desk([label], click(), asks=True)
                panel(asked := [], yes)
                d.s.tell(words)
                d.idle()
                self.assertEqual(asked, [label + "?"], (words, yes))
                self.assertEqual(d.hands.did, [("click", label)] if yes else [], (words, yes))
                self.assertIn("asking", [x.get("state") for _n, x in d.shown])

    def test_ordinary_work_is_not_asked_about(self):
        d = self.desk(["Önizle", "Kabul et"], {"actions": [{"action": "click", "element": 1}, {"action": "click", "element": 2}, {"action": "done"}]}, asks=True)
        panel(asked := [])
        d.s.tell("siteye bir bakıver, önizlemeyi görelim")
        d.idle()
        self.assertEqual((asked, len(d.hands.did)), ([], 2))

    def test_the_box_that_follows_is_the_same_act_and_the_next_one_is_not(self):
        d = self.desk(["Sil", "Evet, sil", "Kat planı"], {"actions": [{"action": "click", "element": 1}, {"action": "click", "element": 2}, {"action": "click", "element": 3},
                                                                       {"action": "click", "element": 1}, {"action": "done"}]}, asks=True)
        panel(asked := [])
        d.s.tell("bu iki dosyayı da sil")
        d.idle()
        self.assertEqual(asked, ["Sil?", "Sil?"])
        self.assertEqual(len(d.hands.did), 4)

    def test_nobody_there_means_no(self):
        d = self.desk(["Sil"], click(), asks=True)
        d.s.tell("şu dosyayı sil bakalım")
        d.idle()
        self.assertEqual(d.hands.did, [])

    def test_spoken_yes_counts_for_a_deletion_but_not_for_money(self):
        for label, words, done in (("Sil", "dosyayı siler misin", True), ("Öde", "ödemeyi yap hadi", False)):
            d = self.desk([label], click(), asks=True)
            panel([], None)
            d.s.tell(words)
            self.assertTrue(d.until(confirm.waiting))
            d.s.tell("evet")
            if done:
                d.idle()
            else:
                time.sleep(0.3)
                self.assertTrue(confirm.waiting(), "a spoken yes must not take the payment question away")
                d.s.tell("dur")
                d.idle()
            self.assertEqual(d.hands.did, [("click", label)] if done else [], words)
            self.assertIsNone(confirm.waiting())

    def test_stop_and_new_words_take_the_question_away(self):
        for word in ("dur", "vazgeçtim, önizlemeye bas sen"):
            d = self.desk(["Sil", "Önizle"], click(1), click(2), asks=True)
            panel([], None)
            d.s.tell("dosyayı siler misin")
            self.assertTrue(d.until(confirm.waiting))
            d.s.tell(word)
            d.idle()
            self.assertTrue(d.until(lambda: not confirm.waiting()))
            self.assertNotIn(("click", "Sil"), d.hands.did)

    def test_system_settings_ask_once_for_a_job(self):
        d = self.desk(["Bluetooth", "Uçak modu"], {"actions": [{"action": "click", "element": 1}, {"action": "click", "element": 2}, {"action": "done"}]}, asks=True)
        self.fields(d, **{"Bluetooth": ("checkbox", "off"), "Uçak modu": ("checkbox", "on")})
        look = d.s.pilot.look
        d.s.pilot.look = lambda: (setattr((got := look())[0], "app", "SystemSettings.exe"), got)[1]
        panel(asked := [])
        d.s.tell("bluetooth açılsın uçak modu kapansın")
        d.idle()
        self.assertEqual((asked, len(d.hands.did)), (["Bluetooth?"], 2))

    def test_dropping_on_the_bin_is_deleting(self):
        for words, asked_for in (("masaüstünü toparlar mısın", []), ("raporu çöpe at", ["rapor.docx: Geri Dönüşüm Kutusu sil?"])):
            d = self.desk(["rapor.docx", "Geri Dönüşüm Kutusu"], {"actions": [{"action": "drag", "element": 1, "to_element": 2}, {"action": "done"}]}, asks=True)
            panel(asked := [])
            d.s.tell(words)
            d.idle()
            self.assertEqual(asked, asked_for, words)
            self.assertEqual(len(d.hands.did), len(asked_for))
        agent = sa.ScreenAgent("x", hands=d.hands, look=d.look, confirm=lambda *_a, **_k: False, decide=lambda *_a: {"actions": [{"action": "drag", "element": 1, "to_element": 2}]},
                               mouse=lambda: (1, 1), settle=lambda _s=None: None, recipes_path=None)
        before = len(d.hands.did)
        self.assertEqual((agent.run().status, len(d.hands.did)), ("stopped", before))

    def test_the_switch_is_kept_and_obeyed(self):
        self.assertEqual([sky.order(t) for t in ("onay sorma", "yine onay sor", "yaptığını geri al", "geri al", "eski haline getir")], ["noask", "ask", "back", "", "back"])
        d, kept = self.desk(["Sil"], click(), asks=True), {}
        with mock.patch.object(sky, "_save", lambda **v: kept.update(v)):
            d.s.tell("onay sorma")
        panel(asked := [])
        d.s.tell("dosyayı siler misin")
        d.idle()
        self.assertEqual((asked, d.hands.did, kept), ([], [("click", "Sil")], {"asks": False}))


class TakingBack(Case):
    def test_a_whole_job_is_taken_back_and_read_again(self):
        d = self.desk(["x"], {"actions": [{"action": "clear_and_type", "element": 1, "text": "Kule"}, {"action": "click", "element": 2}, {"action": "click", "element": 4}, {"action": "done"}]})
        self.fields(d, **{"Ad": ("edit", "Villa"), "Havuz": ("checkbox", "off"), "Beton": ("radio", "selected"), "Taş": ("radio", "")})
        was = dict(d.values)
        d.s.tell("adını Kule yap, havuz olsun, cephe taş olsun")
        d.idle()
        self.assertEqual([v for _r, v in d.values.values()], ["Kule", "on", "", "selected"])
        d.s.tell("yaptığını geri al")
        d.idle()
        self.assertEqual(d.values, was)
        self.assertIn("Geri aldım: Taş, Havuz, Ad", json.dumps(d.shown[-3:], ensure_ascii=False))
        n = len(d.hands.did)
        d.s.tell("yaptığını geri al")
        d.idle()
        self.assertEqual(len(d.hands.did), n)

    def test_an_empty_field_becomes_empty_and_a_changed_one_is_left(self):
        for later, end in (("", ""), ("benim yazdığım", "benim yazdığım")):
            d = self.desk(["x"], {"actions": [{"action": "clear_and_type", "element": 1, "text": "Kule"}, {"action": "done"}]})
            self.fields(d, Ad=("edit", ""))
            d.s.tell("adı Kule olsun bakalım")
            d.idle()
            if later:
                d.values["Ad"] = ("edit", later)
            d.s.tell("hepsini geri al")
            d.idle()
            self.assertEqual(d.values["Ad"][1], end)

    def test_what_has_no_way_back_is_named(self):
        d = self.desk(["Önizle"], click())
        d.s.tell("önizlemeyi görelim bakalım")
        d.idle()
        d.s.tell("yaptığını geri al")
        d.idle()
        self.assertIn("Geri alınamayan: Önizle", d.said[-1])


class Seeing(Case):
    def stream(self, frames, **k):
        at = [0]

        def grab():
            at[0] += 1
            return frames(at[0])
        s = screen_stream.ScreenStream(grab=grab, fps=30, spots=4, **k).start()
        self.addCleanup(s.stop)
        time.sleep(0.9)
        return s

    def test_what_moves_and_where(self):
        def spinner(i):
            a = np.zeros((90, 160), np.int16)
            a[70:80, 100 + 10 * (i % 3):110 + 10 * (i % 3)] = 200
            return a
        m = self.stream(spinner).motion()
        self.assertEqual(m["kind"], "spot")
        l, t, w, h = m["where"]
        self.assertTrue(0.6 <= l <= 0.66 and 0.75 <= t <= 0.8 and w <= 0.2 and h <= 0.12, m)
        self.assertEqual(self.stream(lambda _i: np.zeros((90, 160), np.int16)).motion()["kind"], "still")
        self.assertEqual(self.stream(lambda i: np.full((90, 160), 100 * (i % 2), np.int16)).motion()["kind"], "scene")

    def test_a_slow_computer_is_asked_less_often(self):
        s = self.stream(lambda _i: time.sleep(0.05) or np.zeros((90, 160), np.int16))
        got = s.stats()
        self.assertLess(got["fps"], 9)                                # 50 ms for one picture: at most a third of the time
        self.assertGreater(got["grab_ms"], 40)
        s.set_fps(500)
        self.assertAlmostEqual(s.period, 1 / 30)

    def test_windows_that_come_and_go(self):
        now, rows = [0.0], [("chrome.exe", "Google"), ("explorer.exe", "İndirilenler")]
        w = sw.Watch(windows=lambda: rows, clock=lambda: now[0])
        w.look()
        self.assertEqual(w.since(-1), [])                             # what was there at the start is no news
        now[0] = 1.0
        rows[:] = [("chrome.exe", "Hava durumu"), ("winword.exe", "Belge1 - Word")]
        w.look()
        self.assertEqual(w.since(0), ["Belge1 - Word (winword.exe) açıldı", "İndirilenler (explorer.exe) kapandı"])
        rows[:] = []
        w.look()
        self.assertEqual(len(w.since(0)), 2)                          # an unreadable list is not "everything was closed"

    def test_loading_and_how_far(self):
        self.assertEqual(sw.loading(view(("progressbar", "İndiriliyor", "%40"))), {"what": "İndiriliyor", "percent": 40})
        self.assertEqual(sw.loading(view(("text", "Yükleniyor… %7")))["percent"], 7)
        self.assertIsNone(sw.loading(view(("progressbar", "Bitti", "%100"))))
        self.assertIsNone(sw.loading(view(("text", "Dosyalar yüklendi"), ("edit", "Not", "yükleniyor yazdım"))))

    def test_waiting_asks_no_model_and_says_how_far(self):
        d = self.desk(["x"], {"actions": [{"action": "wait_until", "until": "text", "text": "Dosyayı aç"}, {"action": "click", "element": 1}]}, {"actions": [{"action": "click", "element": 2}, {"action": "done"}]})
        self.fields(d, **{"İndiriliyor": ("progressbar", "%10")})
        d.s.tell("indirme bitince dosyayı açıver")
        self.assertTrue(d.until(lambda: any("%10" in str(x.get("text")) for _n, x in d.shown)))
        d.values["İndiriliyor"] = ("progressbar", "%60")
        self.assertTrue(d.until(lambda: any("%60" in str(x.get("text")) for _n, x in d.shown)))
        self.assertEqual(len(d.asked), 1)
        d.values.clear()
        d.values.update({"Bitti": ("text", ""), "Dosyayı aç": ("button", "")})
        d.labels[:] = list(d.values)
        d.idle()
        self.assertEqual(d.hands.did[-1], ("click", "Dosyayı aç"))
        self.assertEqual(len(d.asked), 2)
        self.assertEqual(sum(n == "click" for n, _l in d.hands.did), 1)              # the click planned before the waiting was meant for another screen

    def test_done_is_not_believed_while_it_still_loads(self):
        d = self.desk(["x"], {"actions": [{"action": "click", "element": 1}, {"action": "done"}]}, {"actions": [{"action": "click", "element": 2}, {"action": "done"}]})
        self.fields(d, **{"Hazırla": ("button", ""), "Hazırlanıyor": ("progressbar", "%20")})
        d.s.tell("hazırlaya bas, hazır olunca raporu açıver")
        self.assertTrue(d.until(lambda: d.hands.did))
        time.sleep(0.8)
        self.assertEqual(len(d.asked), 1)
        d.values.update({"Hazırlanıyor": ("text", ""), "Raporu aç": ("button", "")})
        d.values.pop("Hazırlanıyor")
        d.labels[:] = list(d.values)
        d.idle()
        self.assertEqual(d.hands.did[-1], ("click", "Raporu aç"))

    def test_asked_to_show_and_told_to_press_it_shows(self):
        d = self.desk(["Kaydet"], click())
        d.s.tell("kaydet düğmesi nerede, göster")
        self.assertTrue(d.until(lambda: any(n == "mark" for n, _x in d.shown)))
        d.idle()
        self.assertEqual((d.hands.did, sum(n == "mark" for n, _x in d.shown)), ([], 1))

    def test_new_words_end_the_waiting(self):
        d = self.desk(["A"], {"actions": [{"action": "wait_until", "until": "text", "text": "hiç gelmeyecek", "seconds": 60}]}, click())
        d.s.tell("o yazı çıkınca söyle bana")
        self.assertTrue(d.until(lambda: any("hiç gelmeyecek" in str(x.get("text")) for _n, x in d.shown)))
        d.s.tell("boş ver, şuna basıver")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "A")])

    def test_waiting_ends_by_itself(self):
        d = self.desk(["A"], {"actions": [{"action": "wait_until", "until": "window", "text": "yok", "seconds": 1}]}, {"actions": [{"action": "fail", "text": "gelmedi"}]})
        d.s.tell("pencere gelince haber et")
        d.idle()
        self.assertIn("1 saniyede olmadı", d.asked[-1] + sa.history_text(d.s.pilot.history))

    def test_an_unchanged_screen_is_not_asked_about_again(self):
        wait = {"actions": [{"action": "wait", "seconds": 0.05}]}
        d = self.desk(["A"], wait, wait, wait, click())
        d.s.tell("biraz bekleyip şuna bas")
        self.assertTrue(d.until(lambda: d.asked))
        time.sleep(1.5)
        self.assertEqual(len(d.asked), 1)                             # before this it was asked some twenty times in that time
        self.assertGreater(d.s.meter.saved, 1)
        d.hands.did.append(("press", "x"))                            # something happened on the screen
        self.assertTrue(d.until(lambda: len(d.asked) == 2))

    def test_moving_pictures_reach_the_model_once(self):
        films = []

        def brain(_w, _v, _j, _m, _h, _e, _heavy, film=()):
            films.append(len(film))
            yield json.dumps({"actions": [{"action": "watch", "seconds": 1}]} if len(films) == 1 else DONE)
        d = self.desk(["A"], brain=brain)
        d.s.tell("bu animasyonda ne oluyor")
        d.idle()
        self.assertEqual(films, [0, sky.FILM])

    def test_events_are_told_to_the_model(self):
        w = sw.Watch(windows=lambda: [])
        w.start = lambda: w
        d = self.desk(["A"], watch=w)
        w.events.append((time.monotonic() + 0.01, "açıldı", "winword.exe", "Belge1"))
        d.s.tell("şunu hallediver bana")
        d.idle()
        self.assertIn("SON OLANLAR: Belge1 (winword.exe) açıldı", d.asked[0])


class Line(Case):
    def test_a_lost_line_is_waited_for_and_the_job_goes_on(self):
        up = [True]

        def dead():
            up[0] = False
            yield from ()
        d = self.desk(["A", "B"], {"actions": [{"action": "click", "element": 1}]}, dead, click(2), online=lambda: up[0], keep=True)
        d.s.tell("iki düğmeye de basıver")
        self.assertTrue(d.until(lambda: any("Bağlantı yok" in str(x.get("text")) for _n, x in d.shown)))
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8"))["words"], ["iki düğmeye de basıver"])
        time.sleep(0.3)
        self.assertEqual(len(d.asked), 2)
        up[0] = True
        self.assertTrue(d.until(lambda: ("click", "B") in d.hands.did))
        d.idle()
        self.assertEqual(d.hands.did, [("click", "A"), ("click", "B")])           # the first is not done again
        self.assertFalse(self.file.exists())

    def test_a_restart_offers_what_was_cut_off_and_begins_nothing(self):
        meters.keep(["formu doldur, kartım 4111 1111 1111 1111"], ["click Ad"])
        self.assertNotIn("4111", self.file.read_text(encoding="utf-8"))
        d = self.desk(["A"], click(), keep=True)
        time.sleep(0.2)
        self.assertEqual(d.hands.did, [])
        self.assertIn("Yarım kalan iş", json.dumps(d.shown, ensure_ascii=False))
        d.s.tell("devam et")
        d.idle()
        self.assertEqual(d.hands.did, [("click", "A")])
        meters.keep(["eski"], [])
        self.assertIsNone(meters.half_done(time.time() + 13 * 3600))
        meters.drop()
        self.assertIsNone(meters.half_done())


class HereOnly(unittest.TestCase):
    def test_the_model_on_this_computer_and_nobody_else(self):
        got = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append(body)
                picture = not isinstance(body["messages"][0]["content"], str)
                self.send_response(400 if picture else 200)
                self.end_headers()
                for w in () if picture else ("mer", "haba"):
                    self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': w}}]})}\n\n".encode())

            def log_message(self, *_a):
                return None
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        from google.genai import types

        from core import gemini
        here = dataclasses.replace(brains.BY_ID["ollama"], url=f"http://127.0.0.1:{srv.server_address[1]}/v1")
        out = mock.Mock(side_effect=AssertionError("went out"))
        parts = ["selam", types.Part.from_bytes(data=b"jpg", mime_type="image/jpeg")]
        with mock.patch.dict(brains.BY_ID, ollama=here), mock.patch.object(brains, "saved", lambda _s: {"model": "küçük"}), mock.patch.object(gemini, "stream", out), \
                mock.patch.object(sky, "_config", lambda: {"brain": "local"}):
            self.assertEqual("".join(sky.pieces(parts, gemini.FAST, 1000)), "merhaba")
            self.assertEqual([b["model"] for b in got], ["küçük", "küçük"])      # one that cannot see is asked with the words alone
        away = dataclasses.replace(here, url="https://example.com/v1")
        with mock.patch.dict(brains.BY_ID, ollama=away), mock.patch.object(brains, "saved", lambda _s: {"model": "x"}):
            self.assertEqual(list(brains.stream_here(["selam"])), [])
        with mock.patch.object(brains, "saved", lambda _s: {}), mock.patch.object(gemini, "stream", out), mock.patch.object(sky, "_config", lambda: {"brain": "local"}):
            self.assertEqual(list(sky.pieces(parts, gemini.FAST, 1000)), [])


class WrittenLines(unittest.TestCase):
    def test_lines_join_a_window_that_shows_nothing(self):
        v = sv.View(source="uia", degraded=True, reason="ince", app="oyun.exe", title="Oyun", bounds=(0, 0, 200, 100), window_rect=(0, 0, 200, 100),
                    elements=[sv.Element(0, "window", "Oyun", "", 0, 0, 200, 100), sv.Element(1, "button", "Kapat", "", 150, 0, 50, 20, depth=1)])
        asked = []
        rows = [("Başla", (40, 100, 80, 40)), ("Kapat", (320, 10, 40, 20)), ("Kod: 4111 1111 1111 1111", (40, 160, 200, 20))]
        image = Image.new("RGB", (400, 200), "white")
        with mock.patch.object(pdf_ocr, "available", lambda: True), mock.patch.object(pdf_ocr, "places", lambda im: asked.append(1) or rows), \
                mock.patch.object(sv, "capture", lambda *_a: (image, {"left": 0, "top": 0, "width": 200, "height": 100}, 2.0)), mock.patch.dict(sa._read_lines, mark=None, rows=[]):
            got, _jpeg, m = sa.default_look(view=v)
            sa.default_look(view=dataclasses.replace(v, elements=v.elements[:2]))
            whole = view(("button", "A"))
            self.assertEqual(len(sa.default_look(view=whole)[0].elements), 1)          # a window that lists its controls is not read
        self.assertEqual(len(asked), 1)                                                # the same picture is read once
        self.assertEqual([(e.eid, e.name, e.rect) for e in got.elements[2:3]], [(5000, "Başla", (20, 50, 40, 20))])
        self.assertEqual(sum(e.name == "Kapat" for e in got.elements), 1)              # what the window itself names is not there twice
        self.assertNotIn("4111", sky._list(got))
        target, label = sa.ScreenAgent("x", hands=object())._target(got, {"element": 5000}, m)
        self.assertEqual((label, target.center), ("Başla", (40, 60)))

    @unittest.skipUnless(pdf_ocr.available(), "Windows' own text recognition")
    def test_real_windows_reads_places(self):
        from PIL import ImageDraw, ImageFont
        im = Image.new("RGB", (900, 400), "white")
        ImageDraw.Draw(im).text((300, 200), "START PROJECT 248", fill="black", font=ImageFont.truetype("arial.ttf", 40))
        self.addCleanup(pdf_ocr.close_reader)
        took = []
        for _ in range(3):
            at = time.monotonic()
            rows = pdf_ocr.places(im, timeout=20)
            took.append(time.monotonic() - at)
        text, (l, t, w, h) = next(r for r in rows if "248" in r[0])
        self.assertIn("PROJECT", text)
        self.assertTrue(290 <= l <= 320 and 195 <= t <= 225 and 300 <= w <= 500 and 20 <= h <= 50, rows)
        print("OCR saniye:", [round(x, 2) for x in took])
        self.assertLess(took[-1], 2.0)


class LongDay(Case):
    def test_hundreds_of_jobs_leave_nothing_behind(self):
        d = self.desk(["A"], brain=lambda *_a, **_k: iter([json.dumps(click())]))
        for i in range(40):
            d.s.tell(f"{i}. işi hallediver")
            d.idle()
        threads = threading.active_count()
        for i in range(260):
            d.s.tell(f"{i}. işi hallediver")
            self.assertTrue(d.until(lambda: d.s.jobs.empty() and not d.s.busy))
            time.sleep(0.002)
        d.idle()
        self.assertGreaterEqual(sum(n == "click" for n, _l in d.hands.did), 295)
        self.assertLessEqual(threading.active_count(), threads + 3)
        self.assertLessEqual(len(d.s.pilot.ledger) + len(d.s.last_ledger) + len(d.s.past), 10)
        self.assertGreater(d.s.meter.calls, 290)
        self.assertIn("kez soruldu", d.s.meter.text())


if __name__ == "__main__":
    unittest.main()
