"""Skydive's own words on the screen: where they stand, how they look, when they are there, comments, captions; and thinking ahead."""
import io
import json
import os
import threading
import time
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from core import gemini, skydive as sky, skydive_text as texts
from core.skydive import plain
from core.trials.sky import Desk
from tests.test_skydive_live import Case, click

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def bubbles(d):
    return [x for n, x in d.shown if n == "bubble"]


class Words(unittest.TestCase):
    def test_what_goes_on_the_screen_as_it_is(self):
        for said, want in {"ekrana Merhaba patron yaz": "Merhaba patron", "Ekrana şunu yaz: bugün 5 iş var": "bugün 5 iş var", "ekrana 1967 yaz": "1967", "ekrana komik bir şey yaz": "",
                           "ekrana bunun çevirisini yaz": "", "buraya Merhaba yaz": "", "ekranı temizle": ""}.items():
            self.assertEqual(texts.on_screen(said), want, said)

    def test_her_look_and_not_the_documents(self):
        now = dict(texts.STYLE)
        self.assertEqual(texts.look_order(plain("balonların arka planını beyaz, yazısını mavi yap"), now), {"color": "#3d8bff", "background": "#ffffff", "size": 17})
        self.assertEqual(texts.look_order(plain("ekrandaki yazıları büyüt"), now)["size"], 22)
        yellow = texts.look_order(plain("balonları sarı yap"), now)
        self.assertTrue(yellow["background"] == texts.COLOURS["sari"] and texts.readable(yellow["color"], yellow["background"]))
        for other in ("yazıyı kırmızı yap", "başlığı büyüt", "arka planı beyaz yap", "balon resmi çiz"):
            self.assertIsNone(texts.look_order(plain(other), now), other)
        self.assertTrue(texts.readable(**{k: v for k, v in texts.style({"color": "bozuk", "size": "x"}, color="beyaz", background="beyaz").items() if k != "size"}))

    def test_comments_and_captions_are_told_apart(self):
        for said in ("ben oynarken yorum yap", "ekranı izle ve komik yorumlar yap", "videoyu izleyip bana anlat"):
            self.assertTrue(texts.follows(plain(said)), said)
        for said in ("bu videoya yorum yaz", "yorumları oku", "dosyayı kaydet"):
            self.assertFalse(texts.follows(plain(said)), said)
        self.assertEqual([texts.captions(plain(t)) for t in ("söylediklerimi İngilizce altyazı yap", "konuştuklarımı ekrana yaz", "altyazıyı kapat", "videoyu aç")],
                         [{"to": "İngilizce"}, {"to": ""}, {}, None])

    def test_a_half_written_answer(self):
        self.assertEqual([texts.said_so_far(t) for t in ('{"say":"Merh', '{"say":"Mer\\u01', '{"say":"a\\', '{"thought":"q","actions":[{"say":"x"')], ["Merh", "Mer", "a", ""])


class Place(unittest.TestCase):
    def test_calm_near_and_over_nothing(self):
        im = Image.new("RGB", (1600, 900), (16, 17, 20))
        pen = ImageDraw.Draw(im)
        for y in range(180, 760, 6):                                                    # a busy picture in the middle, a page of lines on its left
            for x in range(420, 1000, 6):
                pen.rectangle((x, y, x + 2, y + 2), fill="white")
        for y in range(180, 760, 14):
            pen.line((40, y, 380, y), fill="white", width=5)
        buf = io.BytesIO()
        im.save(buf, "JPEG")
        need, near = texts.room("Saçlar bana 1956 diyor", 17, 1600, 900), (420 / 1600, 0.2, 580 / 1600, 0.64)
        x, y = texts.place(buf.getvalue(), need, near=near)
        self.assertTrue(x >= 0.62 and x < 0.75 and 0.15 < y < 0.8, (x, y))
        x2, y2 = texts.place(buf.getvalue(), need, near=near, taken=[(x, y, *need)])
        self.assertTrue(abs(y2 - y) >= need[1] * 0.95 or abs(x2 - x) >= need[0] * 0.95, "one over the other")
        button = (0.62, 0.15, 0.2, 0.25)
        x3, y3 = texts.place(buf.getvalue(), need, near=near, words=[button])
        self.assertFalse(x3 < 0.82 and x3 + need[0] > 0.62 and y3 < 0.4 and y3 + need[1] > 0.15, "over a control")

    def test_it_is_quick_and_needs_no_picture(self):
        at = time.monotonic()
        x, y = texts.place(b"bozuk", (0.2, 0.08), words=[(i / 200, 0.5, 0.05, 0.03) for i in range(200)])
        self.assertLess(time.monotonic() - at, 0.6)
        self.assertTrue(0 < x < 0.8 and 0 < y < 0.93)


class OnTheScreen(Case):
    def test_an_answer_stands_there_while_it_is_written_and_keeps_its_place(self):
        d = self.desk(["Fotoğraf"], {"say": "Saçlar ve etekler bana 1956 diyor, yakın mı?", "actions": [{"action": "done"}]})
        d.s.tell("sence bu hangi yıl olabilir")
        d.idle()
        got = bubbles(d)
        self.assertGreater(len(got), 1)
        self.assertTrue(got[0]["busy"] and got[-1]["text"].startswith(got[0]["text"]) and not got[-1]["busy"])
        self.assertEqual(len({(b["id"], b["at"]) for b in got}), 1)
        self.assertEqual(got[-1]["text"], "Saçlar ve etekler bana 1956 diyor, yakın mı?")

    def test_bubbles_and_sketches_go_with_the_work(self):
        d = self.desk(["Fotoğraf", "Sonraki"], {"actions": [{"action": "bubble", "element": 1, "text": "Bu 50'ler 😄"}, {"action": "sketch", "color": "sarı", "shapes": [{"kind": "circle", "x": 200, "y": 200, "r": 50}]},
                                                             {"action": "click", "element": 2}, {"action": "done"}]})
        d.s.tell("hem laf at hem sonrakine geç")
        d.idle()
        self.assertEqual([h for h in d.hands.did if h[0] == "click"], [("click", "Sonraki")])
        self.assertEqual(bubbles(d)[0]["text"], "Bu 50'ler 😄")
        sketch = next(x for n, x in d.shown if n == "sketch")
        self.assertTrue(sketch["color"] == texts.COLOURS["sari"] and all(0 <= v <= 1 for way in sketch["ways"] for p in way for v in p))
        self.assertEqual(sum(s.action in ("bubble", "sketch") for s in d.s.pilot.history), 0)

    def test_words_he_asked_for_need_no_model_and_stay(self):
        d = self.desk(["A"], click())
        d.s.tell("ekrana Merhaba yaz")
        self.assertEqual([(b["text"], b["stay"]) for b in bubbles(d)], [("Merhaba", True)])
        d.s.tell("şuna basıver bakalım")
        d.idle()
        self.assertEqual(len(d.s.bubbles), 1)
        self.assertIn("EKRANDAKİ BALONLARIN (görüntüde yoklar): Merhaba", d.asked[0])
        d.s.tell("ekrandaki yazıları sil")
        self.assertEqual((d.s.bubbles, d.shown[-1]), ({}, ("clear", {})))

    def test_no_secret_and_never_more_than_four(self):
        d = self.desk(["A"])
        d.s.write("kart 4111 1111 1111 1111")
        self.assertNotIn("4111", bubbles(d)[-1]["text"])
        for i in range(9):
            d.s.write(f"not {i}")
        self.assertLessEqual(len(d.s.bubbles), 4)
        self.assertEqual(len({b["at"] for b in bubbles(d)[-3:]}), 3)

    def test_the_look_is_kept(self):
        kept = {}
        d = self.desk(["A"])
        with mock.patch.object(sky, "_save", lambda **v: kept.update(v)):
            d.s.tell("balonları beyaz yap")
        self.assertEqual((kept["look"]["background"], kept["look"]["color"]), ("#ffffff", "#0b0b0f"))
        self.assertIn(("look", kept["look"]), d.shown)
        self.assertEqual(d.asked, [])

    def test_settings_go_in_and_come_out(self):
        store = {}
        with mock.patch.object(sky, "_save", store.update), mock.patch.object(sky, "_config", lambda: store):
            sky.apply({"speed": "fast", "asks": False, "brain": "local", "fps": 99, "look": {"color": "#ff0000", "background": "#ffffff", "size": 24}, "rules": ["  hep   D'ye kaydet ", ""], "x": 1})
            self.assertEqual(sky.settings(), {"speed": "fast", "asks": False, "brain": "local", "fps": 30, "look": {"color": "#ff0000", "background": "#ffffff", "size": 24}, "rules": ["hep D'ye kaydet"], "humour": "funny", "shortcut": "ctrl+shift+space"})
            self.assertNotIn("x", store)


class Following(Case):
    def test_she_comments_on_what_changes_and_touches_nothing(self):
        d = self.desk(["Oyun"], {"say": "Güzel başladın!", "actions": [{"action": "click", "element": 1}]}, {"say": "", "actions": [{"action": "done"}]}, {"say": "Bu yakındı 😅", "actions": [{"action": "done"}]})
        d.s.follow_s = 0.2
        d.s.tell("ben oynarken yorum yap")
        self.assertTrue(d.until(lambda: any(x.get("text", "").startswith("İzliyorum") for n, x in d.shown if n == "state")))
        time.sleep(0.6)
        self.assertEqual(len(d.asked), 1)                                                # nothing changed: nobody is asked
        d.mouse[0] += 300                                                                # it is his game: his mouse stops nothing
        for n in (2, 3):
            d.hands.did.append(("oyun", "sahne"))
            self.assertTrue(d.until(lambda n=n: len(d.asked) == n))
        self.assertTrue(d.until(lambda: any("yakındı 😅" in b["text"] for b in bubbles(d))))
        self.assertIn("Şunları söyledin, tekrarlama: Güzel başladın!", d.asked[1])
        self.assertFalse([h for h in d.hands.did if h[0] == "click"])
        d.s.tell("dur")
        d.idle()
        self.assertFalse(d.s.busy)

    def test_new_words_end_it(self):
        d = self.desk(["A"], {"say": "Bakıyorum", "actions": [{"action": "done"}]}, click())
        d.s.follow_s = 0.1
        d.s.tell("ekranı izle ve yorum yap")
        self.assertTrue(d.until(lambda: d.s.following and d.asked))
        time.sleep(0.2)
        d.s.tell("tamam, şimdi şuna basıver")
        self.assertTrue(d.until(lambda: ("click", "A") in d.hands.did))

    def test_captions(self):
        d = self.desk(["A"])
        d.s.translate = lambda ask: iter(["Hello ", "everyone"]) if "Merhaba" in ask and "İngilizce" in ask else iter(())
        d.s.tell("söylediklerimi İngilizce altyazı yap")
        d.s.tell("Merhaba arkadaşlar")
        d.idle()
        self.assertEqual((bubbles(d)[-1]["id"], bubbles(d)[-1]["text"]), ("caption", "Hello everyone"))
        self.assertEqual(d.asked, [])
        d.s.tell("altyazıyı kapat")
        d.s.tell("konuştuklarımı ekrana yaz")
        with mock.patch.object(sky, "_now", d.s):
            sky.heard("bugün size")
            sky.heard("bugün size projeyi anlatacağım")
        self.assertEqual([b["text"] for b in bubbles(d)[-2:]], ["bugün size", "bugün size projeyi anlatacağım"])
        d.s.tell("dur")
        self.assertIsNone(d.s.captions)


class Ahead(Case):
    def test_the_answer_is_there_when_the_sentence_is_over(self):
        d = self.desk(["A"], lambda: (time.sleep(0.5), (yield json.dumps(click()))))
        d.s.ahead_too = True
        d.s.ear.hear("şu düğmeye bir basar mısın")
        said = time.monotonic()
        self.assertTrue(d.until(lambda: d.s.ahead is not None))
        self.assertEqual((d.hands.did, bubbles(d)), ([], []))                            # nothing is done before the sentence is over
        self.assertTrue(d.until(lambda: d.hands.did))
        self.assertLess(time.monotonic() - said, sky.SENTENCE_S + 0.45)                  # without it: 0.9 + 0.5 and the look
        d.idle()
        self.assertEqual((d.hands.did, d.s.meter.ahead), ([("click", "A")], 1))

    def test_a_sentence_that_goes_on_is_asked_anew(self):
        d = self.desk(["A", "B"], click(1), click(2))
        d.s.ahead_too = True
        d.s.ear.hear("şu düğmeyi dener misin")                # ("şu düğmeye bir" is half a sentence: nobody is asked about it)
        self.assertTrue(d.until(lambda: d.s.ahead is not None))
        d.s.ear.hear("şu düğmeyi dener misin yok yok, öbürüne basıver")
        d.s.ear.over()
        d.idle()
        self.assertTrue(d.until(lambda: d.hands.did))
        self.assertEqual(d.hands.did, [("click", "B")])

    def test_short_orders_ask_nobody(self):
        d = self.desk(["A"])
        d.s.ahead_too = True
        for text in ("aşağı kaydır", "dur", "ekrana selam yaz", "kaydet", "bunu özetle"):
            self.assertFalse(d.s._needs_thinking(text), text)
        self.assertTrue(d.s._needs_thinking("şu tabloyu düzenler misin"))


class Race(unittest.TestCase):
    def race(self, first, second=None, hedge=0.1, limit=2.0):
        asked = []

        def pieces(_cl, model, *_a):
            asked.append(model)
            wait, words = first if model == "a" else second
            time.sleep(wait)
            if isinstance(words, Exception):
                raise words
            yield from words
        with mock.patch.object(gemini, "_pieces", pieces):
            try:
                return list(gemini._raced(None, ["a", "b"] if second else ["a"], [], None, limit, hedge)), asked
            except Exception as exc:
                return type(exc).__name__, asked

    def test_only_a_silent_model_gets_company_and_answers_are_never_mixed(self):
        self.assertEqual(self.race((0.0, ["x", "y"]), (0, ["z"])), (["x", "y"], ["a"]))
        self.assertEqual(self.race((0.6, ["x"]), (0.0, ["z", "w"])), (["z", "w"], ["a", "b"]))
        self.assertEqual(self.race((0.3, ["x"]), (0.0, RuntimeError("dolu"))), (["x"], ["a", "b"]))
        self.assertEqual(self.race((0.0, RuntimeError("dolu")), (0, ["z"])), ("RuntimeError", ["a"]))
        self.assertEqual(self.race((1.0, ["x"]), limit=0.3)[0], "SlowStart")


class Window(unittest.TestCase):
    def test_bubbles_the_small_panel_and_the_settings(self):
        from PyQt6.QtWidgets import QApplication

        from gui import skydive as gui, ui_tour
        app = QApplication.instance() or QApplication([])
        self.assertTrue(app)
        with ui_tour._Errors() as caught, mock.patch.object(gui, "REST_S", 0.2):
            desk = gui.SkyDesk()
            desk.command("open", {"speed": "dengeli"})
            layer, panel = desk.layer, desk.panel
            desk.command("bubble", {"id": "b1", "text": "Kısa", "at": (0.97, 0.95), "busy": True, "seconds": 5})
            small = layer.bubbles["b1"]["rect"]
            desk.command("bubble", {"id": "b1", "text": "Kısa ama sonra uzayan ve iki satıra taşan bir söz 😅", "at": (0.97, 0.95), "seconds": 0.2})
            self.assertGreater(layer.bubbles["b1"]["rect"].height(), small.height())
            self.assertTrue(layer.rect().toRectF().contains(layer.bubbles["b1"]["rect"]))
            desk.command("bubble", {"id": "b2", "text": "Kalan", "at": (0.1, 0.5), "stay": True, "seconds": 0})
            desk.command("sketch", {"ways": [[(0.1, 0.1), (0.4, 0.4)]], "color": "#ffd84d", "width": 5})
            desk.command("look", {"color": "#0b0b0f", "background": "#ff0000", "size": 20})
            ui_tour.pump(1.2)
            self.assertEqual(list(layer.bubbles), ["b2"])                                 # read and gone; what he asked for stays
            r = layer.bubbles["b2"]["rect"]
            shot = layer.grab().toImage()
            self.assertGreater(shot.pixelColor(int(r.center().x()), int(r.top() + 4)).red(), 200)
            self.assertGreater(shot.pixelColor(int(layer.width() * 0.25), int(layer.height() * 0.25)).green(), 150)
            self.assertTrue(panel.small and panel.width() == gui.SMALL and panel.halt.isVisible() and not panel.gear.isVisible())
            desk.command("answer", {"text": "ekranda", "bubble": "b2"})
            self.assertTrue(panel.small)
            desk.command("answer", {"text": "Hangi dosya?"})
            self.assertTrue(not panel.small and panel.width() == gui.WIDTH and panel.gear.isVisible())
            desk.command("clear", {"keep": True})
            self.assertEqual((list(layer.bubbles), layer.sketches), (["b2"], []))
            desk.command("clear", {})
            self.assertEqual(layer.bubbles, {})
            box, got = gui.SkySettings({"speed": "balanced", "asks": True, "brain": "auto", "fps": 20, "look": texts.style(None), "rules": ["a"]}), []
            box.on_apply = got.append
            box.picks["speed", "fast"].click()
            box.picks["background", texts.COLOURS["beyaz"]].click()
            box.picks["shortcut", "ctrl+alt+space"].click()
            box.rules.setPlainText("hep D'ye kaydet\n\nkısa yaz")
            box.save.click()
            desk.command("close", {})
            self.assertEqual((got[0]["speed"], got[0]["look"]["background"], got[0]["rules"]), ("fast", "#ffffff", ["hep D'ye kaydet", "kısa yaz"]))
            self.assertEqual(got[0]["shortcut"], "ctrl+alt+space")
            desk.command("open", {})
            desk.command("typing", {})
            self.assertFalse(panel.edit.isHidden())
            desk.command("typing", {})
            self.assertTrue(panel.edit.isHidden())
            desk.command("close", {})
            self.assertTrue(texts.readable(got[0]["look"]["color"], got[0]["look"]["background"]))
        self.assertFalse(caught.items, caught.items)


class Shortcut(unittest.TestCase):
    def test_a_new_shortcut_is_kept_and_heard_at_once(self):
        kept, told = {}, []
        with mock.patch.object(sky, "_config", lambda: dict(kept)), mock.patch.object(sky, "_save", lambda **v: kept.update(v)), \
                mock.patch.object(sky, "keys_changed", lambda: told.append(sky.shortcut())):
            self.assertEqual(sky.shortcut(), "ctrl+shift+space")
            sky.apply({"shortcut": "ctrl+alt+space"})
            sky.apply({"shortcut": "ctrl+alt+space"})
            sky.apply({"shortcut": "enter"})
            self.assertEqual((sky.settings()["shortcut"], told), ("ctrl+alt+space", ["ctrl+alt+space"]))
        from core.hotkey import _KEYS
        for key in (*sky.KEYS, sky.TYPE_KEY):
            self.assertTrue(all(k in _KEYS for k in key.split("+")), key)


if __name__ == "__main__":
    unittest.main()
