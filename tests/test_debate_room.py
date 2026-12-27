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


class Words(unittest.TestCase):
    def test_orders(self):
        for text, name in (("Durun!", "stop"), ("Tamam, devam edin.", "continue"), ("Özetler misiniz", ""), ("özetle lütfen", "summary"),
                           ("Friday, odayı kapat", "close"), ("sessiz olun", "voice_off"), ("sesli konuşun", "voice_on"),
                           ("dur ama ben öyle demedim", ""), ("kapıyı kapat demek kolay", ""), ("dökümü göster", "log_on")):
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

    def test_it_shows_what_is_said_and_by_whom(self):
        v = self.view()
        v.show()
        for kind, data in (("line", {"who": "jarvis", "text": "Kesin bilmiyoruz efendim.", "model": "kimi"}), ("consensus", {"value": 40}),
                           ("thinking", {"who": "ultron"}), ("saying", {"who": "ultron", "text": "Biliyoruz. " * 40, "seconds": 1.0}),
                           ("hearing", {"text": "bir dakika"}), ("line", {"who": "özet", "text": "Anlaşamadılar.", "model": "m"})):
            v._on_event(kind, data)
            v._tick()
            self.assertFalse(v.grab().isNull())
        self.assertIn("Kesin bilmiyoruz", v.log.toPlainText())
        self.assertEqual((v.consensus, v.labels["jarvis"]), (40, "kimi"))
        for size in ((820, 580), (1920, 1080)):
            v.resize(*size)
            v.toggle_log()
            self.assertFalse(v.grab().isNull())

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
