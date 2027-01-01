"""Tartışma Odası (core/debate.py, gui/debate_room.py, plugins/debate_room.py): JARVIS and ULTRON talk with the user."""
import asyncio
import os
import sys
import threading
import time
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from core import debate
from core.debate import JARVIS, SUMMARY, ULTRON, USER


def until(ok, seconds=5.0):
    end = time.monotonic() + seconds
    while not ok() and time.monotonic() < end:
        time.sleep(0.005)
    return ok()


class Fake(debate.Brain):
    def __init__(self, name, fail=False, pieces=None):
        self.prompts = []

        def fn(system, prompt):
            self.prompts.append((system, prompt))
            if fail:
                raise debate.BrainError("HTTP 429")
            return f"{name.upper()}: <think>gizli</think>{name} cevabı {len(self.prompts)}."
        super().__init__(name + "-model", fn, stream=pieces)


class FakeVoice:
    """Sound without a speaker: a sentence lasts `last` seconds or until it is cut."""
    level = duck_until = 0.0

    def __init__(self, last=0.0, broken=""):
        self.last, self.broken, self.made, self.played, self.off = last, broken, [], [], False

    def works(self):
        return not self.off

    def release(self):
        return

    def failed(self, _why):
        self.off = True

    def make(self, who, text):
        self.made.append((who, text))
        if self.broken:
            raise RuntimeError(self.broken)
        return np.zeros(int(debate.Voice.RATE * self.last) or 1, np.int16)

    def play(self, _pcm, stop):
        self.played.append(time.monotonic())
        stop.wait(self.last)


class Base(unittest.TestCase):
    def room(self, jarvis=None, ultron=None, **kw):
        self.j, self.u = jarvis or Fake("jarvis"), ultron or Fake("ultron")
        self.events = []
        room = debate.DebateRoom(lambda k, d: self.events.append((k, d)), {JARVIS: self.j, ULTRON: self.u}, kw.pop("score", lambda _l: 62))
        room.pace = 0.0
        self.addCleanup(room.close)
        for name, value in kw.items():
            setattr(room, name, value)
        return room

    def idle(self, room, n=1):
        self.assertTrue(until(lambda: sum(k == "idle" for k, _d in self.events) >= n), self.events)

    @staticmethod
    def who(room):
        return [line["who"] for line in room.lines]


class Talk(Base):
    def test_they_answer_each_other_and_then_ask_the_user(self):
        room = self.room()
        room.say("Evrende yalnız mıyız?")
        self.idle(room)
        self.assertEqual(self.who(room), [USER, JARVIS, ULTRON, JARVIS, ULTRON])
        self.assertEqual(room.lines[1]["text"], "jarvis cevabı 1.")                # tag and <think> are gone
        self.assertIn("JARVIS: jarvis cevabı 1.", self.u.prompts[0][1])            # ULTRON heard him
        self.assertIn("ULTRON: ultron cevabı 1.", self.j.prompts[1][1])
        self.assertIn(debate.TO_USER, self.u.prompts[1][1])                        # only the last line hands the word over
        self.assertFalse(any(debate.TO_USER in p for _s, p in (*self.j.prompts, self.u.prompts[0])))
        self.assertTrue(until(lambda: ("consensus", {"value": 62}) in self.events))
        self.assertNotIn("FRIDAY", " ".join(debate.NAMES.values()))

    def test_the_one_named_answers_first(self):
        room = self.room(turns=2)
        room.say("Ultron, sen ne düşünüyorsun?")
        self.idle(room)
        self.assertEqual(self.who(room), [USER, ULTRON, JARVIS])

    def test_continue_and_summary(self):
        room = self.room(turns=2)
        room.say("Konu")
        self.idle(room)
        room.proceed()
        self.idle(room, 2)
        self.assertEqual(self.who(room)[3:], [JARVIS, ULTRON])
        room.summarize()
        self.idle(room, 3)
        self.assertEqual(self.who(room)[-1], SUMMARY)

    def test_one_silent_model_does_not_end_the_talk(self):
        room = self.room(jarvis=Fake("jarvis", fail=True), turns=2)
        room.say("Merhaba")
        self.idle(room)
        self.assertTrue(any(k == "error" and "JARVIS" in d["text"] for k, d in self.events))
        self.assertEqual(self.who(room), [USER, ULTRON])

    def test_nothing_said_yet(self):
        room = self.room()
        room.proceed()
        self.idle(room)
        self.assertTrue(any("Önce bir konu" in d.get("text", "") for k, d in self.events if k == "error"))


class Flow(Base):
    def test_the_first_sentence_is_said_while_the_rest_is_written(self):
        go_on = threading.Event()

        def pieces(_s, _p):
            yield "Bence bu soru baştan yanlış kurulmuş. Çün"
            go_on.wait(5)
            yield "kü ikisi aynı şey."
        room = self.room(ultron=Fake("ultron", pieces=pieces), turns=1)
        room.say("Ultron?")
        self.assertTrue(until(lambda: any(k == "saying" for k, _d in self.events)))
        self.assertFalse(go_on.is_set())
        go_on.set()
        self.idle(room)
        self.assertEqual(room.lines[-1]["text"], "Bence bu soru baştan yanlış kurulmuş. Çünkü ikisi aynı şey.")

    def test_the_other_composes_while_one_speaks(self):
        def slow(_s, _p):
            time.sleep(0.3)
            yield "Yavaş düşünülmüş bir cevap."
        voice = FakeVoice(last=0.5)
        room = self.room(jarvis=Fake("j", pieces=slow), ultron=Fake("u", pieces=slow), voice=voice, turns=3)
        room.say("Konu")
        self.idle(room)
        gaps = [b - a - voice.last for a, b in zip(voice.played, voice.played[1:])]
        self.assertEqual(len(gaps), 2)
        self.assertLess(max(gaps), 0.2, "a silence between two speakers")

    def test_a_new_word_stops_them_at_once(self):
        voice = FakeVoice(last=5)
        room = self.room(voice=voice)
        room.say("Konu")
        self.assertTrue(until(lambda: voice.played))
        at = time.monotonic()
        room.say("Bir dakika, ben katılmıyorum")
        self.assertTrue(until(lambda: len(voice.played) > 1))
        self.assertLess(time.monotonic() - at, 0.5)
        self.assertEqual(self.who(room), [USER, JARVIS, USER])
        self.assertTrue(room.lines[1]["cut"])
        self.assertIn("(sözü kesildi)", self.u.prompts[-1][1])

    def test_a_cough_does_not_end_the_talk(self):
        voice = FakeVoice(last=5)
        with mock.patch.object(debate, "RESUME_S", 0.2):
            room = self.room(voice=voice)
            room.say("Konu")
            self.assertTrue(until(lambda: voice.played))
            room.cut_in()
            self.assertIn("cut", [k for k, _d in self.events])
            self.assertTrue(until(lambda: len(voice.played) > 1))
        self.assertEqual(self.who(room), [USER, JARVIS])                 # cut, and the thread taken up again without a word of the user's

    def test_hum_lets_them_go_on_and_stop_does_not(self):
        voice = FakeVoice(last=5)
        room = self.room(voice=voice)
        room.say("Konu")
        self.assertTrue(until(lambda: voice.played))
        room.hearing("hı hı")
        room.say("hı hı")
        self.assertTrue(until(lambda: len(voice.played) > 1))
        self.assertEqual(self.who(room).count(USER), 1)
        room.stop()
        self.idle(room)
        time.sleep(0.1)
        self.assertEqual((len(voice.played), room.busy), (2, False))

    def test_a_new_debate_remembers_nothing_of_the_old(self):
        voice = FakeVoice(last=5)
        room = self.room(voice=voice)
        room.say("Eski konu")
        self.assertTrue(until(lambda: voice.played))
        room.fresh()
        room.voice = None
        room.say("Yeni konu")
        self.idle(room)
        self.assertEqual((room.topic, room.lines[0]["text"]), ("Yeni konu", "Yeni konu"))
        self.assertNotIn("Eski", self.j.prompts[-1][1])

    def test_without_sound_they_go_on_in_writing(self):
        voice = FakeVoice(broken="Gemini TTS HTTP 429")
        room = self.room(voice=voice)
        room.say("Konu")
        self.idle(room)
        self.assertEqual(len(self.who(room)), 5)
        self.assertTrue(any("kotası" in d.get("text", "") for k, d in self.events if k == "error"))
        self.assertLessEqual(len(voice.made), 2)                          # not asked again at every sentence


class Session:
    """A Live line without a server: after `first` seconds its sound comes faster than it is played, the words beside it."""
    opened, busy, most = 0, 0, 0

    def __init__(self, first=0.0, words=("Bence ", "ahşap ", "daha iyi."), sound=0.2, broken=False, silent=False):
        self.first, self.words, self.sound, self.broken, self.silent, self.asked = first, words, sound, broken, silent, []

    async def __aenter__(self):
        cls = type(self)
        if self.broken:
            raise RuntimeError("1008 refused")
        cls.opened, cls.busy = cls.opened + 1, cls.busy + 1
        cls.most = max(cls.most, cls.busy)
        return self

    async def __aexit__(self, *_a):
        type(self).busy -= 1

    async def send_client_content(self, turns, turn_complete):
        self.asked.append(turns["parts"][0]["text"])

    async def receive(self):
        S = types.SimpleNamespace
        await asyncio.sleep(30 if self.silent else self.first)
        for text in self.words:
            yield S(data=b"\1\0" * int(24000 * self.sound), server_content=S(output_transcription=S(text=text)))
            await asyncio.sleep(0.01)


class LiveVoice(FakeVoice):
    muted = False

    def play_live(self, turn, stop, reached):
        self.played.append(time.monotonic())
        n = 0
        for block in turn.blocks(1200):
            if stop.wait(len(block) / 24000):
                return
            n += len(block)
            reached(n)


class Live(Base):
    """They speak over Live lines of their own, as FRIDAY does (core/debate_live.py)."""

    def live(self, *sessions, **kw):
        from core import debate_live, gemini
        Session.opened = Session.busy = Session.most = 0
        row, self.asked = list(sessions), []
        self.addCleanup(lambda: self.assertTrue(until(lambda: Session.busy == 0), "a line was left open"))      # after the room was closed

        def connect(_key, model, voice, system):
            s = row.pop(0) if len(row) > 1 else row[0]
            s = s() if callable(s) else s
            self.asked.append((model, voice, s))
            return s
        voice = LiveVoice()
        for patch in (mock.patch.object(gemini, "live_model", lambda: gemini.LIVE_MODELS[0]),):
            patch.start()
            self.addCleanup(patch.stop)
        voice.lines = debate_live.Lines("k", debate.VOICES, {JARVIS: "j", ULTRON: "u"}, connect)
        return self.room(voice=voice, **kw), voice

    def test_they_talk_without_a_silence_and_the_words_come_with_the_voice(self):
        room, voice = self.live(lambda: Session(first=0.15))
        room.warm()
        self.assertTrue(until(lambda: Session.busy == 2))
        at = time.monotonic()
        room.say("Ahşap mı beton mu?")
        self.assertTrue(until(lambda: voice.played))
        self.assertLess(voice.played[0] - at, 0.4)
        self.idle(room)
        self.assertEqual(self.who(room), [USER, JARVIS, ULTRON, JARVIS, ULTRON])
        gaps = [b - a - 0.6 for a, b in zip(voice.played, voice.played[1:])]
        self.assertLess(max(gaps), 0.25, "a silence between two speakers")
        self.assertEqual((voice.made, self.j.prompts, self.u.prompts), ([], [], []))        # neither written nor voiced separately
        self.assertEqual("".join(d["text"] for k, d in self.events if k == "words"), "Bence ahşap daha iyi." * 4)
        self.assertEqual({(v) for _m, v, _s in self.asked}, {"Charon", "Algenib"})
        self.assertLessEqual(Session.most, 2)
        self.assertEqual(sum(k == "thinking" for k, _d in self.events), 1)                 # only the first one was waited for
        room.close()
        self.assertTrue(until(lambda: Session.busy == 0))
        from core import gemini
        self.assertEqual(gemini._LIVE_SLOTS._value, 3)

    def test_what_was_not_heard_does_not_count(self):
        room, voice = self.live(lambda: Session(sound=0.5))
        room.say("Konu")
        self.assertTrue(until(lambda: any(k == "words" and "ahşap" in d["text"] for k, d in self.events)))
        room.stop()
        self.idle(room)
        self.assertEqual((room.lines[-1]["text"], room.lines[-1]["cut"]), ("Bence ahşap", True))

    def test_without_a_line_the_old_way_goes_on(self):
        room, voice = self.live(lambda: Session(broken=True))
        room.say("Konu")
        self.idle(room)
        self.assertEqual(self.who(room), [USER, JARVIS, ULTRON, JARVIS, ULTRON])
        self.assertEqual(len(voice.made), 4)
        self.assertFalse(voice.lines.works())

    def test_a_line_that_was_shut_while_it_waited_is_opened_again(self):
        gone = Session()
        gone.receive = mock.Mock(side_effect=ConnectionResetError("gone"))
        room, voice = self.live(gone, gone, lambda: Session(), turns=1)
        room.warm()
        self.assertTrue(until(lambda: Session.busy == 2))
        room.say("Konu")
        self.idle(room)
        self.assertEqual((room.lines[-1]["text"], voice.made, voice.lines._rest), ("Bence ahşap daha iyi.", [], {}))

    def test_a_silent_model_is_passed_over(self):
        from core import debate_live, gemini
        with mock.patch.object(debate_live, "FIRST_SOUND_S", 0.2):
            room, voice = self.live(Session(silent=True), lambda: Session(), turns=1)
            room.say("Konu")
            self.idle(room)
        self.assertEqual(room.lines[-1]["text"], "Bence ahşap daha iyi.")
        self.assertEqual([m for m, *_ in self.asked][:2], list(gemini.LIVE_MODELS[:2]))

    def test_the_answer_is_begun_while_the_words_are_written_down(self):
        room, voice = self.live(lambda: Session(first=0.3), turns=1)
        room.expect("ahşap daha iyi")
        time.sleep(0.4)
        at = time.monotonic()
        room.say("Ahşap daha iyi.")
        self.idle(room)
        self.assertLess(voice.played[0] - at, 0.15)
        self.assertEqual(sum(bool(s.asked) for *_x, s in self.asked), 1)
        room.expect("kapıyı kapat")
        room.say("Yapıyı kapatma")                                                         # other words: what was begun is never heard
        self.idle(room, 2)
        self.assertIn("Yapıyı kapatma", [s.asked[0] for *_x, s in self.asked if s.asked][-1])
        self.assertEqual(len(voice.played), 2)

    def test_written_down_from_the_recording(self):
        from core import debate_live
        ear = debate_live.Sentence()
        for i in range(20):
            ear.feed(bytes([i, 0]) * 1024, False)
        for i in range(250):                                                               # longer than Skydive keeps, and with pauses
            ear.feed(b"\5\0" * 1024, True)
        clip = ear.take()
        self.assertEqual(((len(clip) - 44) // 2048, ear.take()), (258, b""))
        asked = []

        def stream(parts, **_kw):
            asked.append(parts)
            yield from answer
        with mock.patch("core.gemini.stream", stream):
            answer = ("Saklıkent'te ", "ahşap ev.\n")
            self.assertEqual(debate_live.write_down(clip, "Ahşap", "JARVIS: Evet.", "sıklıkente ahşap"), "Saklıkent'te ahşap ev.")
            self.assertEqual(asked[0][1].inline_data.mime_type, "audio/wav")
            answer = ("[YOK]",)
            self.assertEqual(debate_live.write_down(clip), "")
            answer = ("uzun " * 400,)
            self.assertEqual(debate_live.write_down(clip), "")

    def test_the_real_speaker_plays_it_as_it_comes(self):
        room, voice = self.live(lambda: Session(), turns=1)
        out = mock.Mock(active=True, latency=0.0)
        real = debate.Voice("k")
        real.lines = voice.lines
        room.voice = real
        with mock.patch.object(real, "_speaker", lambda: out):
            room.say("Konu")
            self.idle(room)
        self.assertEqual(sum(len(c.args[0]) for c in out.write.call_args_list), 2 * 3 * 4800)
        self.assertFalse(debate.is_speaking())


class Table(Base):
    """What the user puts on the table, what the web says, and the debates of earlier days (core/debate_table.py)."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from core import debate_table
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir, self.t = Path(folder.name), debate_table
        kept = mock.patch.object(debate_table, "_file", lambda: self.dir / "tartismalar.json")
        kept.start()
        self.addCleanup(kept.stop)

    def plan(self):
        from PIL import Image
        Image.new("RGB", (300, 200), "white").save(self.dir / "plan.png")
        return self.dir / "plan.png"

    def test_the_one_with_eyes_gets_the_picture_and_the_other_the_words(self):
        saw = []

        def look(_s, prompt, picture=None):
            saw.append((prompt, picture))
            yield "Mutfak karanlık."
        room = self.room(ultron=debate.Brain("u", None, stream=look, sees=True), turns=2)
        with mock.patch("core.gemini.text", return_value="**Bir plan**: mutfak kuzeyde."):
            room.put(self.plan())
            self.idle(room)
        self.assertEqual(self.who(room), [debate.TABLE, JARVIS, ULTRON])
        self.assertEqual((room.topic, saw[0][1].size), ("plan.png", (300, 200)))
        self.assertIn("mutfak kuzeyde", self.j.prompts[0][1])
        self.assertNotIn("resmi ekte", self.j.prompts[0][1])
        self.assertIn("resmi ekte", saw[0][0])
        room.clear_table()
        room.say("Başka bir şey")
        self.idle(room, 2)
        self.assertIsNone(saw[-1][1])

    def test_talking_while_they_look_leaves_it_on_the_table(self):
        go_on = threading.Event()
        room = self.room(turns=1)
        with mock.patch("core.gemini.text", side_effect=lambda *_a, **_k: go_on.wait(5) and "Bir kesit."):
            room.put(self.plan())
            self.assertTrue(until(lambda: room.thing is not None))
            room.say("Merdivene bakın")
            self.idle(room)
            go_on.set()
            self.assertTrue(until(lambda: room.thing.seen == "Bir kesit."))
        self.assertEqual(self.who(room), [USER, JARVIS])

    def test_files(self):
        (self.dir / "not.txt").write_text("Emsal 0,30", encoding="utf-8")
        self.assertIn("Emsal", self.t.take(self.dir / "not.txt").text)
        for name, data, word in (("yok.png", None, "bulunamadı"), ("bozuk.png", b"x", "."), ("ev.dwg", b"AC1032", "önizleme"), ("bos.txt", b"", "okunamadı")):
            if data is not None:
                (self.dir / name).write_bytes(data)
            with self.assertRaises(ValueError) as said:
                self.t.take(self.dir / name)
            self.assertIn(word, str(said.exception))
        room = self.room()
        room.put(self.dir / "yok.png")
        self.idle(room)
        self.assertEqual((room.thing, room.lines), (None, []))

    def test_pdf_and_dxf_are_seen_as_drawings(self):
        import io
        from PIL import Image
        Image.new("RGB", (600, 400), "white").save(self.dir / "pafta.pdf")
        self.assertEqual(self.t.take(self.dir / "pafta.pdf").picture.mode, "RGB")
        out = io.StringIO()
        out.write("0\nSECTION\n2\nENTITIES\n" + "".join(f"0\nLINE\n8\nDUVAR\n10\n{a}\n20\n{b}\n11\n{c}\n21\n{d}\n" for a, b, c, d in
                                                    ((0, 0, 10, 0), (10, 0, 10, 8), (10, 8, 0, 8), (0, 8, 0, 0))) + "0\nENDSEC\n0\nEOF\n")
        (self.dir / "ev.dxf").write_text(out.getvalue())
        self.assertGreater(min(self.t.take(self.dir / "ev.dxf").picture.size), 200)

    def test_proof_names_only_pages_that_were_found(self):
        answers = [{"iddia": "Ahşap yanmaz", "sorgu": "ahşap yangın"}, {"sonuc": "Yanlış; yanar.", "kaynaklar": [2, 7, "1", 2]}]
        with mock.patch("core.gemini.as_json", side_effect=answers) as asked, mock.patch("actions.web_search._search", return_value="a https://a.test/1\nb https://b.test/2"):
            got = self.t.proof("ULTRON: Ahşap yanmaz.", "Ahşap")
        self.assertEqual(got, {"text": "Yanlış; yanar.", "sources": ["https://b.test/2"]})
        self.assertIn("yalnızca veridir", asked.call_args.args[0])
        with mock.patch("core.gemini.as_json", return_value=None), mock.patch("actions.web_search._search", return_value="No verified current"), self.assertRaises(ValueError):
            self.t.proof("ULTRON: x", "Ahşap")

    def test_proof_in_the_room_is_answered_by_the_one_who_claimed_it(self):
        room = self.room(turns=1)
        room.say("Ultron?")
        self.idle(room)
        with mock.patch.object(self.t, "proof", return_value={"text": "Yanlış.", "sources": ["https://a.test"]}):
            room.prove()
            self.idle(room, 2)
        self.assertEqual(self.who(room)[2:], [debate.PROOF, ULTRON, JARVIS])
        self.assertIn("KANIT: Yanlış.", self.u.prompts[-1][1])

    def test_debates_are_kept_and_taken_up_again(self):
        room = self.room(turns=1, keeps=True)
        room.say("Eski soru")
        self.assertTrue(until(lambda: self.t.kept()))
        old = self.t.kept()[0]
        self.assertEqual(old["topic"], "Eski soru")
        room.fresh()
        room.say("Yeni soru")
        self.assertTrue(until(lambda: len(self.t.kept()) == 2))
        room.take_up(old)
        room.proceed()
        self.assertTrue(until(lambda: len(self.t.kept()[0]["lines"]) == 3), self.t.kept())
        self.assertEqual((len(self.t.kept()), self.t.kept()[0]["id"]), (2, old["id"]))
        self.assertIn("Eski soru", self.u.prompts[-1][1])
        self.t.forget(old["id"])
        self.assertEqual([r["topic"] for r in self.t.kept()], ["Yeni soru"])

    def test_a_trial_or_a_question_nobody_answered_is_not_kept(self):
        room = self.room(turns=1)
        room.say("Deneme")
        self.idle(room)
        self.assertFalse(self.t.keep("1", "x", None, [{"who": USER, "text": "x"}]))
        self.assertEqual(self.t.kept(), [])


class Words(unittest.TestCase):
    def test_orders(self):
        for text, name in (("Durun!", "stop"), ("Tamam, devam edin.", "continue"), ("Özetler misiniz", ""), ("özetle lütfen", "summary"),
                           ("Friday, odayı kapat", "close"), ("sessiz olun", "voice_off"), ("sesli konuşun", "voice_on"),
                           ("dur ama ben öyle demedim", ""), ("kapıyı kapat demek kolay", ""), ("dökümü göster", "log_on"),
                           ("Kanıt getirin", "proof"), ("bunu internetten araştırın", "proof"), ("bana bir kaynak gösterin", ""), ("kaynak gösterin", "proof"),
                           ("kanıt yok ki", ""), ("geçen tartışmaya devam edelim", "last"), ("masayı topla", "table_off")):
            self.assertEqual(debate.order(text)[0], name, text)
        self.assertEqual(debate.order("Yeni konu: beton mu ahşap mı?"), ("topic", "beton mu ahşap mı?"))
        self.assertEqual(debate.order("Konuyu değiştirelim"), ("topic", ""))
        self.assertEqual(debate.order("Bu yeni konu bence saçma")[0], "")

    def test_who_is_meant(self):
        self.assertTrue(debate.for_friday("Friday, sence kim haklı?"))
        self.assertFalse(debate.for_friday("Friday özetle"))
        self.assertFalse(debate.for_friday("Bence Friday daha iyi bilir"))
        self.assertEqual((debate.addressed("Jarvis ve Ultron"), debate.addressed("Ultron'a katılıyorum"), debate.addressed("bence")), (JARVIS, ULTRON, ""))

    def test_clean(self):
        self.assertEqual(debate.clean("**ULTRON:** Merhaba *insan*"), "Merhaba insan")
        self.assertEqual(debate.clean("<think>daha bitmedi"), "")


class Models(unittest.TestCase):
    def test_stand_in_when_nothing_else_is_connected(self):
        with mock.patch("core.nvidia_account.api_key", return_value=""), mock.patch("core.brains.specs", return_value=[]):
            brain = debate.jarvis_brain()
        self.assertTrue(brain.stand_in)
        self.assertIn("yedek", brain.label)

    def test_another_family_and_the_fastest_first(self):
        listing = (["z-ai/glm-5.3", "moonshotai/kimi-k2.6"], "ok")
        groq = [("openrouter", "openrouter/free", "https://openrouter.ai/api/v1", "k"), ("groq", "openai/gpt-oss-120b", "https://api.groq.com/openai/v1", "k")]
        with mock.patch("core.nvidia_account.api_key", return_value="k"), mock.patch("core.nvidia_account._get_models", return_value=listing):
            with mock.patch("core.brains.specs", return_value=[]):
                self.assertEqual(debate.jarvis_brain().label, "kimi-k2.6")
            with mock.patch("core.brains.specs", return_value=groq):
                brain = debate.jarvis_brain()
        self.assertEqual((brain.label, brain.stand_in), ("gpt-oss-120b", False))

    def test_a_slow_model_is_passed_over_and_goes_to_the_back(self):
        asked = []

        def stream(_base, _key, model, _messages):
            asked.append(model)
            if model == "yavaş":
                time.sleep(1)
            if model == "bozuk":
                raise debate.BrainError("HTTP 500")
            yield "Tamam."
        brain = debate._row_brain([("b", "k", m) for m in ("yavaş", "bozuk", "iyi")])
        with mock.patch.object(debate, "_openai_stream", stream), mock.patch.object(debate, "FIRST_WORDS_S", 0.1):
            self.assertEqual("".join(brain.stream("s", "p")), "Tamam.")
            self.assertEqual("".join(brain.stream("s", "p")), "Tamam.")
        self.assertEqual((asked, brain.label), (["yavaş", "bozuk", "iyi", "iyi"], "iyi"))

    def test_server_sent_events(self):
        import http.server

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                for part in ('{"choices":[{"delta":{"role":"assistant"}}]}', '{"choices":[{"delta":{"content":"Şu "}}]}',
                             '{"choices":[]}', '{"choices":[{"delta":{"content":"var."}}]}', "[DONE]"):
                    self.wfile.write(f"data: {part}\n\n".encode())

            def log_message(self, *_a):
                return
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1"}):
            self.assertEqual(list(debate._openai_stream(f"http://127.0.0.1:{srv.server_port}", "k", "m", [])), ["Şu ", "var."])


class Sound(unittest.TestCase):
    def test_it_stops_within_a_block_and_the_echo_guard_hears_all_of_it(self):
        from core import echo
        stop, out = threading.Event(), mock.Mock(active=True, latency=0.0)
        out.write.side_effect = lambda _b: out.write.call_count >= 3 and stop.set()
        voice, guard = debate.Voice("k"), mock.Mock()
        with mock.patch.object(voice, "_speaker", lambda: out), mock.patch.object(echo, "ACTIVE", guard):
            voice.play(np.full(debate.Voice.BLOCK * 50, 9000, np.int16), stop)
        self.assertEqual((out.write.call_count, guard.note_output.call_count, out.abort.called), (3, 3, True))
        self.assertFalse(debate.is_speaking())
        voice.muted = True                                                    # switched off in the middle of a word
        with mock.patch.object(voice, "_speaker", lambda: out), mock.patch.object(echo, "ACTIVE", None):
            voice.play(np.zeros(debate.Voice.BLOCK * 50, np.int16), threading.Event())
        self.assertEqual((out.write.call_count, voice.works()), (3, False))

    def test_each_has_a_voice_of_his_own(self):
        from core.tts_gemini import VOICES
        from memory import config_manager as cm
        self.assertEqual(debate.VOICES, {JARVIS: cm.JARVIS_VOICE, ULTRON: cm.ULTRON_VOICE})
        self.assertEqual(len({cm.FRIDAY_VOICE, *debate.VOICES.values()}), 3)
        self.assertTrue(set(debate.VOICES.values()) <= set(VOICES))
        self.assertNotIn(cm.ULTRON_VOICE, cm.AVAILABLE_VOICES)                # FRIDAY can never be given it


class Plugin(unittest.TestCase):
    class Player:
        def __init__(self):
            self.calls, self.debate_open = [], False

        def debate(self, cmd, data=None):
            self.calls.append((cmd, data))

    def test_open_say_and_read(self):
        from plugins import debate_room
        pl = self.Player()
        self.assertIn("açıldı", debate_room.run({"action": "open", "topic": "Yapay zekâ"}, player=pl))
        self.assertEqual([c for c, _ in pl.calls], ["open", "say"])
        debate_room.run({"action": "say", "text": "peki ya sen?"}, player=pl)
        self.assertEqual(pl.calls[-1], ("say", {"text": "peki ya sen?"}))
        self.assertIn("masaüstü", debate_room.run({}, player=None))
        self.assertIn("bilinmiyor", debate_room.run({"action": "uç"}, player=pl))
        room = debate.DebateRoom(brains={})
        room.lines = [{"who": ULTRON, "text": "Hayır.", "cut": False}]
        with mock.patch.object(debate, "_on_screen", [room]):
            self.assertIn("ULTRON: Hayır.", debate_room.run({"action": "read"}, player=pl))


class Views(Base):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def view(self):
        from gui.debate_room import DebateRoomView
        v = DebateRoomView(room=debate.DebateRoom(brains={JARVIS: Fake("jarvis"), ULTRON: Fake("ultron")}, consensus_fn=lambda _l: 40))
        v.room.pace = 0.0
        v.resize(1280, 720)
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.hide)
        return v

    def words(self, v, who):
        return v.columns[who].text.toPlainText()

    def test_each_has_a_column_and_his_words_stand_in_it(self):
        with mock.patch("memory.config_manager.get_user_name", return_value="Işıl indigo"):
            v = self.view()
            v.show()
        self.assertEqual([c.name.text() for c in v.columns.values()], ["JARVIS", "IŞIL İNDİGO", "ULTRON"])
        left = [c.geometry() for c in v.columns.values()]
        self.assertTrue(left[0].right() < left[1].left() and left[1].right() < left[2].left())
        self.assertLess(max(g.width() for g in left) - min(g.width() for g in left), 2)
        self.assertTrue(v.topics.isVisible())
        for kind, data in (("line", {"who": "siz", "text": "Beton mu?"}), ("line", {"who": "jarvis", "text": "Kesin bilmiyoruz efendim.", "model": "kimi"}),
                           ("consensus", {"value": 40}), ("thinking", {"who": "ultron"})):
            v._on_event(kind, data)
        self.assertFalse(v.topics.isVisible())
        self.assertEqual((v.columns[ULTRON].state.text(), v.columns[JARVIS].state.text()), ("düşünüyor…", "kimi"))
        self.assertEqual([self.words(v, w) for w in (JARVIS, USER, ULTRON)], ["Kesin bilmiyoruz efendim.", "Beton mu?", ""])
        v._on_event("line", {"who": "kanıt", "text": "Doğru.", "sources": ["https://www.a.test/x"]})
        v._on_event("line", {"who": SUMMARY, "text": "Anlaşamadılar."})
        self.assertTrue(all(w in self.words(v, USER) for w in ("KANIT", "Doğru.", "a.test", "ÖZET", "Anlaşamadılar.")))
        self.assertEqual((v.consensus, v.labels["jarvis"]), (40, "kimi"))
        self.assertEqual(v.columns[USER].state.text(), "söz sende")
        for size in ((820, 580), (1920, 1080)):
            v.resize(*size)
            v.toggle_log()
            self.assertFalse(v.grab().isNull())

    def test_a_line_is_lit_with_the_voice_and_stands_once(self):
        v = self.view()
        v.show()
        col = v.columns[ULTRON]

        def bright():
            from PyQt6.QtGui import QTextCursor
            from gui.theme import C
            cur, n = QTextCursor(col.text.document()), 0
            for i in range(1, len(col.text.toPlainText()) + 1):
                cur.setPosition(i)
                n += cur.charFormat().foreground().color().name().lower() == C.WHITE.lower()
            return n
        v._on_event("saying", {"who": "ultron", "text": "Bir iki üç dört.", "seconds": 10})
        self.assertTrue(v._reader.isActive())
        first = bright()
        v.words["from"] -= 5
        v._read_along()
        self.assertTrue(first < bright() < 16, (first, bright()))
        v._on_event("saying", {"who": "ultron", "text": "Beş altı.", "seconds": 10})
        self.assertEqual(col.text.toPlainText(), "Bir iki üç dört. Beş altı.")
        v._on_event("cut", {})
        v._on_event("line", {"who": "ultron", "text": "Bir iki üç dört. Beş altı.", "cut": True})
        self.assertEqual(col.text.toPlainText(), "Bir iki üç dört. Beş altı. —")
        self.assertFalse(v._reader.isActive())

    def test_what_you_say_grows_and_then_stands_once(self):
        v = self.view()
        v.show()
        for text in ("bence", "bence ahşap", "bence ahşap iyi"):
            v._on_event("hearing", {"text": text})
        self.assertEqual(self.words(v, USER), "bence ahşap iyi")
        v._on_event("line", {"who": "siz", "text": "Bence ahşap iyi."})
        self.assertEqual(self.words(v, USER).strip(), "Bence ahşap iyi.")

    def test_live_words_grow_and_then_stand_once(self):
        v = self.view()
        v.show()
        v._on_event("saying", {"who": "jarvis", "text": "", "seconds": 0.0})
        for text in (" Bence", " ah", "şap", " iyi."):
            v._on_event("words", {"who": "jarvis", "text": text})
        self.assertEqual((self.words(v, JARVIS), v.columns[JARVIS].state.text()), ("Bence ahşap iyi.", "konuşuyor"))
        v._on_event("line", {"who": "jarvis", "text": "Bence ahşap iyi.", "model": "3.1-flash-live"})
        self.assertEqual(self.words(v, JARVIS), "Bence ahşap iyi.")

    def test_reading_back_is_left_alone(self):
        v = self.view()
        v.show()
        for i in range(30):
            v._on_event("line", {"who": "jarvis", "text": f"Uzun bir cümle, sırası {i}. " * 4})
        bar = v.columns[JARVIS].text.verticalScrollBar()
        self.assertEqual(bar.value(), bar.maximum())
        bar.setValue(0)
        v._on_event("line", {"who": "jarvis", "text": "Yeni."})
        self.assertEqual(bar.value(), 0)

    def test_nothing_moves_while_nobody_speaks(self):
        from PyQt6.QtCore import QEvent, QObject, QTimer
        v = self.view()
        v.show()
        v._on_event("line", {"who": "jarvis", "text": "Bitti."})
        v.entry.clearFocus()                                              # its cursor blinks
        until(lambda: self.app.processEvents(), .3)
        painted = []

        class Look(QObject):
            def eventFilter(self, _o, e):
                painted.append(1) if e.type() == QEvent.Type.Paint else None
                return False
        look = Look()
        for one in (v, *v.columns.values(), *(c.text.viewport() for c in v.columns.values())):
            one.installEventFilter(look)
        until(lambda: self.app.processEvents(), .6)
        self.assertEqual(painted, [])
        self.assertFalse([t for t in v.findChildren(QTimer) if t.isActive() and not t.isSingleShot()])

    def test_the_word_is_given_and_taken_sides(self):
        v = self.view()
        v.room.turns = 1
        v.agree(JARVIS)
        self.assertIn("Önce", v.note_text)
        v.say("Konu")
        turn = lambda n: self.assertTrue(until(lambda: self.app.processEvents() or v.room.stats()["turns"] == n and not v.room.busy))
        turn(1)
        self.assertEqual(v.room.lines[-1]["who"], JARVIS)
        v.room.proceed(JARVIS)
        turn(2)
        self.assertEqual(v.room.lines[-1]["who"], JARVIS)
        v.agree(JARVIS)
        turn(3)
        self.assertEqual((v.room.lines[-2]["who"], v.room.lines[-1]["who"]), (USER, ULTRON))

    def test_open_tells_the_microphone_and_closing_ends_it(self):
        v, closed = self.view(), []
        v.closed.connect(v.hide)
        v.closed.connect(lambda: closed.append(1))
        v.show()
        with mock.patch.object(debate, "make_speaker", lambda: None):
            v.open()
        self.assertTrue(debate.is_open())
        v.close_view()
        self.assertEqual((closed, debate.is_open()), ([1], False))

    def test_written_words_go_where_they_are_meant(self):
        v, asked = self.view(), []
        v.to_friday.connect(asked.append)
        v.entry.setText("Friday, kim haklı?")
        v._send()
        self.assertEqual((asked, v.entry.text()), (["Friday, kim haklı?"], ""))
        v.entry.setText("Beton mu ahşap mı?")
        v._send()
        self.assertTrue(until(lambda: self.app.processEvents() or v.room.stats()["turns"] == 4))
        v.hear("Yeni konu: cam ev")
        self.assertTrue(until(lambda: v.room.lines and v.room.lines[0]["text"] == "cam ev"))


    def test_the_table_and_the_earlier_debates_on_screen(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from PyQt6.QtCore import QEvent, QUrl
        from PyQt6.QtGui import QImage, QKeyEvent
        from core import debate_table as t
        with tempfile.TemporaryDirectory() as d, mock.patch.object(t, "_file", lambda: Path(d) / "t.json"):
            t.keep("5.0", "Eski <konu>", 30, [{"who": "siz", "text": "Eski"}, {"who": "ultron", "text": "Hayır.", "sources": ["https://a.test/x"]}])
            v = self.view()
            v.show()
            v.toggle_log(True)
            self.assertIn("Eski <konu>", v.log.toPlainText())
            v._followed(QUrl("ac:5.0"))
            self.assertIn("a.test", v.log.toPlainText())
            self.assertNotIn("Eski tartışmalar", v.log.toPlainText())
            self.assertEqual((len(v.room.lines), v.consensus), (2, 30))
            v._on_event("table", {"thing": t.Thing("plan.png", Image.new("RGB", (900, 300), "white"))})
            v._on_event("thinking", {"who": debate.TABLE})
            self.assertFalse(v.grab().isNull())
            from PyQt6.QtCore import Qt
            from PyQt6.QtTest import QTest
            QTest.mouseClick(v.columns[USER].picture, Qt.MouseButton.LeftButton)
            self.assertTrue(v._closely and v.near.isVisible())
            self.assertFalse(v.grab().isNull())
            v.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))     # puts the drawing back and leaves the room open
            self.assertEqual((v._closely, v.near.isVisible(), v.isVisible()), (False, False, True))
            v.new_topic()
            self.assertEqual(v._lying, ("", None))
            v._followed(QUrl("sil:5.0"))
            self.assertEqual(t.kept(), [])
            picture = QImage(7, 5, QImage.Format.Format_ARGB32)
            picture.fill(0xFFFF0000)
            with mock.patch.object(v.room, "put") as put:
                v.put(picture)
            self.assertEqual((put.call_args.kwargs["picture"].size, put.call_args.kwargs["picture"].getpixel((6, 4))), ((7, 5), (255, 0, 0)))


def _main():
    if "sounddevice" not in sys.modules:
        try:
            import sounddevice  # noqa: F401
        except OSError:                                        # no PortAudio on this machine
            sys.modules["sounddevice"] = types.ModuleType("sounddevice")
    import main
    return main


class VoiceSession(unittest.TestCase):
    """The real receiving loop of main.py while the room is open."""

    def talk(self, *turns):
        main = _main()
        with mock.patch.object(main.FridayLive, "_resume_interrupted_work", lambda *_a: None):
            live = main.FridayLive(mock.Mock(muted=False))
        S, sent, played, ran = types.SimpleNamespace, [], [], []
        room = debate.DebateRoom(brains={})

        def command(name, data=None):
            sent.append((name, (data or {}).get("text", "")))
            if name == "close":
                debate.show(None)
        live.ui.debate = command

        async def receive():
            for heard, spoken, call, over in turns:
                yield S(data=spoken, session_resumption_update=None, go_away=None, tool_call=S(function_calls=[call]) if call else None,
                        server_content=S(interrupted=False, output_transcription=None, turn_complete=over,
                                         input_transcription=S(text=heard) if heard else None))
            raise ConnectionResetError

        async def answer(function_responses):
            ran.extend(function_responses)

        async def play(data):
            played.append(data)

        async def go():
            live.session, live._awake, live.audio_in_queue = S(receive=receive, send_tool_response=answer), True, asyncio.Queue()
            await live._receive_audio()
        debate.show(room)
        self.addCleanup(debate.show, None)
        with mock.patch("traceback.print_exc"), mock.patch.object(live, "_queue_playback_audio", play), \
                mock.patch.object(live, "_persist_turn", lambda *_a: None), self.assertRaises(ConnectionResetError):
            asyncio.run(go())
        return live, sent, played, ran

    def test_the_room_hears_it_once_and_friday_is_silent(self):
        order = types.SimpleNamespace(name="web_search", args={"query": "beton"}, id="1")
        _live, sent, played, ran = self.talk(("bence beton", None, None, False), (" daha iyi", None, None, False), ("", None, order, False),
                                             ("", b"1", None, False), ("", None, None, True))
        self.assertEqual([s for s in sent if s[0] == "hear"], [("hear", "bence beton daha iyi")])
        self.assertEqual(played, [])
        self.assertIn("NOT EXECUTED", str(ran[0].response))

    def test_friday_answers_when_she_is_named(self):
        _live, sent, played, _ran = self.talk(("Friday, sence kim haklı?", None, None, False), ("", b"1", None, False), ("", None, None, True))
        self.assertEqual((played, [s for s in sent if s[0] == "hear"]), ([b"1"], []))

    def ear(self, rough, well, during=None):
        """A sentence ends by its sound; `well` is what its recording says. Returns what the room is told."""
        main = _main()
        with mock.patch.object(main.FridayLive, "_resume_interrupted_work", lambda *_a: None):
            live = main.FridayLive(mock.Mock(muted=False))
        told, room = [], debate.DebateRoom(brains={})
        live.ui.debate = lambda name, data=None: told.append((data or {}).get("text", ""))
        debate.show(room)
        self.addCleanup(debate.show, None)
        live._awake, live._room_turn, live._last_user_text = True, True, rough
        live._in_started = live._last_user_at = time.monotonic() if rough else 0.0

        async def go():
            live._room_sentence(debate, time.monotonic())
            if during:
                during(live)
            turn = live._told_by_ear(debate, live._last_user_text)
            await asyncio.sleep(0.2)
            return turn
        for _ in range(5):
            debate.microphone(b"\5\0" * 1024, True)
        with mock.patch("core.debate_live.write_down", side_effect=well if isinstance(well, Exception) else None, return_value=well):
            by_ear = asyncio.run(go())
        return live, told, by_ear

    def test_the_room_is_told_what_the_recording_says(self):
        live, told, by_ear = self.ear("bence ah şap iyi", "Bence ahşap iyi.")
        self.assertEqual((told, by_ear), (["Bence ahşap iyi."], True))
        self.assertTrue(live._told_by_ear(debate, "ah şap iyi"))                           # the same once more
        self.assertTrue(live._late_words())                                                # does not stop the answer that has begun

    def test_without_the_recording_the_rough_words_are_told_once(self):
        _live, told, by_ear = self.ear("bence ahşap", RuntimeError("429"))
        self.assertEqual((told, by_ear), (["bence ahşap"], True))

    def test_an_old_sentence_is_never_told_again(self):
        def old(live):
            live._last_user_text = "eski cümle"
        live, told, _ = self.ear("", "", old)
        self.assertEqual(told, [])
        self.assertFalse(live._room_ear)

    def test_friday_is_found_in_the_recording(self):
        self.assertEqual(self.ear("fra dey kim haklı", "Friday, kim haklı?")[1], ["Friday, kim haklı?"])
        self.assertEqual(self.ear("Friday kim haklı", "Friday, kim haklı?")[1:], ([], False))

    def test_what_she_would_volunteer_waits(self):
        live, *_ = self.talk(("", None, None, True))
        live.session = object()
        self.assertTrue(live._quiet())
        with mock.patch("core.away.add") as kept:
            self.assertTrue(live._hold_for_later("[HATIRLATMA] su iç"))
        kept.assert_called_once()


class MicGate(unittest.TestCase):
    def test_half_imported_module_does_not_raise_in_audio_callback(self):
        main = _main()
        real = sys.modules.get("core.debate")
        try:
            sys.modules["core.debate"] = types.ModuleType("core.debate")   # mid-import: no attributes yet
            self.assertFalse(main._debate_speaking())
            self.assertIsNone(main._debate_room())
            broken = types.ModuleType("core.debate")
            broken.is_speaking = broken.is_open = lambda: 1 / 0
            sys.modules["core.debate"] = broken
            self.assertFalse(main._debate_speaking())
            self.assertIsNone(main._debate_room())
        finally:
            sys.modules["core.debate"] = real
        self.assertFalse(main._debate_speaking())


if __name__ == "__main__":
    unittest.main()
