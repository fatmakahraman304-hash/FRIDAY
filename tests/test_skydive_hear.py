"""How Skydive hears: many ways of saying one order, names written down as they sound, half sentences, his voice beside the words, and small talk."""
import json
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from core import gemini, skydive as sky, skydive_hear as hear
from core.trials.sky import Desk

LOUD, QUIET = b"\x10\x27" * 1024, b"\0\0" * 1024          # 64 ms each


class Orders(unittest.TestCase):
    def test_one_order_many_ways(self):
        for text in ("kaydet", "Kaydeder misin", "kaydetsene", "bi kaydet ya", "hadi kaydediver", "şimdi bunu kaydeder misin lütfen", "kaydetmeni istiyorum"):
            self.assertEqual(sky.quick(text), [{"action": "press", "keys": "ctrl+s"}], text)
        for text in ("sayfayı aşağı kaydırır mısın", "aşağı insene", "aşağı kaydırıver"):
            self.assertEqual(sky.quick(text)[0]["direction"], "down", text)
        self.assertEqual(sky.quick("üç kere geri al"), [{"action": "press", "keys": "ctrl+z"}] * 3)
        self.assertEqual(sky.quick("YouTube'u açar mısın")[0]["text"], "https://www.youtube.com")

    def test_a_no_and_a_question_are_no_orders(self):
        for text in ("kaydetme", "kaydetmesene", "kaydetmez misin", "chrome'u açma", "chrome'u açar", "chrome'u açtın mı", "geri alma", "sayfayı kaydırma", "sekmeyi kapatma", "YouTube'u açma", "raporu kaydeder misin"):
            self.assertEqual(sky.quick(text), [], text)

    def test_names_as_they_sound(self):
        for text, app in (("krom'u aç", "Google Chrome"), ("Blendır'ı aç", "Blender"), ("blendir i açar mısın", "Blender"), ("fotoşop'u aç", "Photoshop"), ("votsap'ı aç", "WhatsApp"), ("spotifay'ı aç", "Spotify"),
                          ("eksel'i aç", "Excel"), ("pavırpoint'i aç", "PowerPoint"), ("hesap makinasını aç", "Calculator"), ("not defterimi aç", "Notepad"), ("oto cad'i aç", "AutoCAD")):
            self.assertEqual(sky.quick(text), [{"action": "open_app", "text": app}], text)
        for text in ("projeyi aç", "ışığı aç", "resmi aç", "salon planını aç", "pencereyi aç", "müziği aç", "kapıyı aç", "sayfayı aç", "klasörü aç", "raporu aç", "çizimi aç"):
            self.assertEqual(sky.quick(text), [], text)

    def test_a_button_heard_a_little_wrong(self):
        view = Desk(["Önizleme", "Vazgeç", "Gönderiler", "Hesabı sil"]).look()[0]
        self.assertEqual(sky.quick("Önizlemeye tıkla", view), [{"action": "click", "element": 1}])
        self.assertEqual(sky.quick("ön izlemeye bas", view), [{"action": "click", "element": 1}])
        for text in ("hesabi sill'e bas", "gönderilen'e bas"):                 # not guessed: it could not be taken back
            self.assertEqual(sky.quick(text, view), [], text)
        self.assertEqual(sky.quick("proje bir'e bas", Desk(["Proje 1a", "Proje 1b"]).look()[0]), [])

    def test_the_name_of_the_mode(self):
        for text in ("Skay dive'ı kapat", "sky drive'ı kapat", "skydayv'ı kapat", "Skydive'ı kapat"):
            self.assertEqual(sky.order(text), "close", text)
        self.assertTrue(sky.opens("iskaydayv aç"))
        for text in ("skype'ı aç", "spotify'ı aç", "one drive'ı aç", "sınıfı kapat"):
            self.assertFalse(sky.opens(text) or sky.order(text), text)


class Sentences(unittest.TestCase):
    def ear(self):
        self.now, self.got = 100.0, []
        return sky.Ear(lambda _c: None, lambda t, again: self.got.append((t, again)), clock=lambda: self.now)

    def wait(self, ear, seconds):
        for _ in range(round(seconds / 0.05)):
            self.now += 0.05
            ear.tick()

    def test_a_breath_does_not_cut_a_sentence(self):
        ear = self.ear()
        ear.hear("Blender'ı")
        ear.turn_over("Blender'ı")                          # the server took the breath for the end
        self.wait(ear, 1.2)
        self.assertEqual(self.got, [])
        ear.hear("aç ve")
        ear.turn_over("aç ve")
        self.wait(ear, 1.0)
        for text in ("yeni bir", "yeni bir proje", "yeni bir proje başlat"):
            ear.hear(text)
            self.wait(ear, 0.3)
        ear.turn_over("yeni bir proje başlat")
        self.wait(ear, 3)
        self.assertEqual(self.got, [("Blender'ı aç ve yeni bir proje başlat", False)])
        ear.hear("kaydet")
        ear.turn_over("kaydet")
        self.assertEqual(self.got[1:], [("kaydet", False)])

    def test_half_a_sentence_that_stays_half_is_still_heard(self):
        ear = self.ear()
        ear.hear("Kaydet düğmesi ve")
        ear.turn_over("Kaydet düğmesi ve")
        self.wait(ear, 3)
        self.assertEqual(self.got, [("Kaydet düğmesi ve", False)])
        ear.hear("aşağı kaydır")
        ear.turn_over("aşağı kaydır")
        self.assertEqual(self.got[1:], [("aşağı kaydır", False)])

    def test_a_finished_order_waits_half_as_long_and_a_dangerous_one_does_not(self):
        for text, least, most in (("Chrome'u aç", 0.45, 0.6), ("dosyayı sil", 0.85, 1.0), ("salonun rengi", 0.85, 1.0), ("aç Chrome'u", 0.45, 1.0), ("biraz daha", 0.85, 1.0)):
            ear = self.ear()
            ear.hear(text)
            self.wait(ear, least)
            self.assertEqual(self.got, [], text)
            self.wait(ear, most - least + 0.05)
            self.assertEqual([t for t, _a in self.got], [text])


class HisVoice(unittest.TestCase):
    def test_the_recording_is_the_last_sentence_and_nothing_older(self):
        v, now = hear.Voice(), 0.0

        def feed(block, n, speech):
            nonlocal now
            for _ in range(n):
                now += 0.064
                v.feed(block, speech, now)

        def long(clip):
            return (len(clip) - 44) / 2 / hear.RATE
        self.assertEqual(v.clip(now), b"")
        feed(LOUD, 30, True)
        feed(QUIET, 40, False)                              # 2.5 s
        feed(LOUD, 10, True)
        feed(QUIET, 8, False)                               # a breath
        feed(LOUD, 10, True)
        feed(QUIET, 10, False)
        self.assertTrue(v.clip(now).startswith(b"RIFF"))
        self.assertAlmostEqual(long(v.clip(now)), 28 * 0.064 + 0.65, delta=0.2)
        v.over(now)
        self.assertEqual(v.clip(now), b"")
        feed(LOUD, 400, True)
        self.assertLess(long(v.clip(now)), hear.MOST_S + 1)
        self.assertEqual(v.clip(now + 20), b"")

    def test_the_microphone_reaches_it_only_while_skydive_is_open(self):
        import asyncio

        from core.trials.deep import _session
        _main, live = _session()
        sent = []

        class Line:
            async def send_realtime_input(self, **k):
                sent.append(k)

        async def go(blocks):
            live.session, live._awake, live.out_queue = Line(), True, asyncio.Queue()
            for b in blocks:
                live.out_queue.put_nowait({"data": b, "mime_type": "audio/pcm"})
            task = asyncio.create_task(live._send_realtime())
            while live.out_queue.qsize():
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.05)
            task.cancel()
        blocks = [QUIET] * 20 + [LOUD] * 20 + [QUIET] * 20
        hear.voice.clear()
        hear.voice.over(-1e9)
        asyncio.run(go(blocks))
        self.assertEqual(hear.voice.clip(time.monotonic()), b"")
        d = Desk(["A"])
        with mock.patch.object(sky, "_now", d.s):
            asyncio.run(go(blocks))
            long = (len(hear.voice.clip(time.monotonic())) - 44) / 2 / hear.RATE
            self.assertTrue(20 * 0.064 < long < 40 * 0.064, long)      # the sentence and a little around it, not the silence before
        d.s.close()
        self.assertEqual(hear.voice.clip(time.monotonic()), b"")
        self.assertGreater(len([k for k in sent if "audio" in k]), 80)

    def desk(self, *answers, **parts):
        sounds = []

        def brain(words, *_a, **more):
            sounds.append((words, more.get("sound")))
            yield json.dumps(answers[min(len(sounds), len(answers)) - 1])
        d = Desk(["Gönder", "Kes"], brain=brain, hears=True, **parts)
        d.s.sound = lambda _now: b"RIFFses"
        d.s.open()
        self.addCleanup(d.s.close)
        return d, sounds

    def say(self, d, text):
        d.s.ear.hear(text)
        d.s.ear.turn_over(text)
        d.idle()

    def test_the_model_hears_him_once_and_works_by_what_he_said(self):
        d, sounds = self.desk({"heard": "şunu keser misin", "actions": [{"action": "click", "element": 2}]}, {"actions": [{"action": "done"}]})
        self.say(d, "şunu geçer misin")
        self.assertEqual([s for _w, s in sounds], [b"RIFFses", None])
        self.assertIn(hear.WRITTEN[:30], sounds[0][0])
        self.assertIn("SON SÖZÜ: şunu keser misin", sounds[1][0])
        self.assertIn(("heard", {"text": "şunu keser misin"}), d.shown)
        d.s.tell("şunu düzeltiver")                          # typed: no voice, no doubt
        d.idle()
        self.assertEqual(sounds[-1][1], None)
        self.assertNotIn(hear.WRITTEN[:30], sounds[-1][0])

    def test_no_model_can_put_a_yes_into_his_mouth(self):
        d, _sounds = self.desk({"heard": "mesajı gönder", "actions": [{"action": "click", "element": 1, "risky": True}]}, {"actions": [{"action": "done"}]}, asks=True)
        self.say(d, "mesaja bir bakar mısın")
        self.assertEqual(d.hands.did, [])

    def test_who_has_no_ears_gets_the_words(self):
        from google.genai import types
        voice, picture = types.Part.from_bytes(data=b"x", mime_type="audio/wav"), types.Part.from_bytes(data=b"x", mime_type="image/jpeg")
        asked = []

        def stream(parts, **_k):
            asked.append(list(parts))
            yield from (["tamam"] if all(isinstance(p, str) for p in parts) else [])
        with mock.patch.object(gemini, "stream", stream), mock.patch("core.brains.seeing", lambda: []), mock.patch.object(sky, "_config", lambda: {}):
            self.assertEqual(list(sky.pieces(["soru", picture, hear.LISTEN, voice], gemini.FAST, 1000)), ["tamam"])
            self.assertEqual((asked[-1][1:], len(asked)), (["soru"], 2))
            self.assertEqual(list(sky.pieces(["soru", voice], gemini.FAST, 1000)), ["tamam"])
            self.assertEqual(asked[-1], ["soru"])


class SmallTalk(unittest.TestCase):
    def test_what_is_talk(self):
        for text in ("nasılsın", "bugün çok yoruldum", "Selam Friday", "bana bir şaka yap", "betonarme nedir", "Osmanlı ne zaman kuruldu", "sence hangi renk güzel", "teşekkürler"):
            self.assertTrue(hear.talk(text), text)
        for text in ("hava kaç derece", "bu düğme ne işe yarıyor", "chrome'u aç", "selam Chrome'u aç", "merhaba yaz", "kaç metrekare yazıyor", "neden açılmıyor", "villa çizmek istiyorum", "sayfada ne yazıyor", "dolar ne kadar", "salonu büyüt"):
            self.assertFalse(hear.talk(text), text)

    def test_it_is_answered_without_a_look_and_flows(self):
        asked = []

        def talker(ask, sound):
            asked.append((ask, sound))
            yield from ("İyiyim ", "patron, ", "sen nasılsın?")
        d = Desk(["A"], talker=talker)
        looks = []
        look, d.s.pilot.look = d.s.pilot.look, lambda: looks.append(1) or look()
        d.s.open()
        self.addCleanup(d.s.close)
        d.s.tell("nasılsın")
        d.idle()
        d.s.tell("ben de iyiyim, teşekkürler")
        d.s.tell("betonarme nedir")
        d.idle()
        bubbles = [x["text"] for n, x in d.shown if n == "bubble"]
        self.assertEqual((bubbles[0], d.asked, d.hands.did, looks), ("İyiyim", [], [], []))
        self.assertIn("İyiyim patron, sen nasılsın?", bubbles)
        self.assertIn("Kullanıcı: nasılsın\nFRIDAY: İyiyim patron, sen nasılsın?", asked[-1][0])
        self.assertLess(len(asked[0][0]), 1600)

    def test_what_needs_the_screen_after_all_gets_it(self):
        d = Desk(["A"], {"say": "Şurada", "actions": [{"action": "done"}]}, talker=lambda *_a: iter(("EKR", "AN")))
        d.s.open()
        self.addCleanup(d.s.close)
        d.s.tell("sence hangisi güzel")
        d.idle()
        self.assertEqual(len(d.asked), 1)
        self.assertEqual([x["text"] for n, x in d.shown if n == "bubble"][0], "Şurada")

    def test_the_answer_begins_in_the_pause(self):
        begun = threading.Event()

        def talker(_ask, _sound):
            begun.set()
            time.sleep(0.4)
            yield "Buradayım."
        d = Desk(["A"], talker=talker)
        d.s.ahead_too = True
        d.s.open()
        self.addCleanup(d.s.close)
        d.s.ear.hear("orada mısın")
        at = time.monotonic()
        self.assertTrue(d.until(lambda: any(n == "bubble" for n, _x in d.shown)))
        self.assertLess(time.monotonic() - at, 0.4 + sky.AHEAD_S + 0.25)
        self.assertEqual(d.s.meter.ahead, 1)


class Swift(unittest.TestCase):
    def test_a_model_that_will_not_be_hurried_is_asked_as_before(self):
        asked = []

        def ask(model, contents, config=None):
            asked.append((model, config is not None))
            if config is not None and model == "gemini-4-x":
                raise RuntimeError("400 INVALID_ARGUMENT: Thinking level MINIMAL is not supported")
            return iter([SimpleNamespace(text="evet")])
        cl = SimpleNamespace(models=SimpleNamespace(generate_content_stream=ask))
        with mock.patch.object(gemini, "_THINKS_ANYWAY", set()):
            for model in ("gemini-3.5-flash-lite", "gemini-4-x", "gemini-4-x", "gemini-2.5-flash"):
                self.assertEqual(list(gemini._pieces(cl, model, ["x"], gemini.SWIFT, 2.0)), ["evet"])
        self.assertEqual(asked, [("gemini-3.5-flash-lite", True), ("gemini-4-x", True), ("gemini-4-x", False), ("gemini-4-x", False), ("gemini-2.5-flash", False)])


if __name__ == "__main__":
    unittest.main()
