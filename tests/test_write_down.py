"""The user's words on paper: pieces joined (core/live_transcript.py), sentences written down from their recording (core/write_down.py)."""
import asyncio
import time
import types
import unittest
from unittest import mock

from core import write_down
from core.live_transcript import combined_text, merge_input_chunk
from tests.test_debate_room import _main


def joined(*pieces):
    out = []
    for piece in pieces:
        out = merge_input_chunk(out, piece)
    return combined_text(out)


class Pieces(unittest.TestCase):
    def test_a_word_cut_in_two_is_one_word(self):
        self.assertEqual(joined(" Bence", " ah", "şap", " daha", " iyi", "."), "Bence ahşap daha iyi.")
        self.assertEqual(joined("Mer", "haba", " Saklı", "kent", "'te"), "Merhaba Saklıkent'te")
        self.assertEqual(joined("Duvarı ", "yir", "mi ", "santim ", "kay", "dır"), "Duvarı yirmi santim kaydır")

    def test_pieces_without_spaces_are_words_of_their_own(self):
        self.assertEqual(joined("salonun", "ışığını kıs"), "salonun ışığını kıs")
        self.assertEqual(joined("evet", "evet"), "evet evet")

    def test_a_forgotten_space_after_a_sentence(self):
        self.assertEqual(joined(" Işığı aç.", "Sonra", " müziği kapat"), "Işığı aç. Sonra müziği kapat")
        self.assertEqual(joined(" oran 3", ".", "5"), "oran 3.5")

    def test_the_whole_sentence_sent_again_stands_once(self):
        self.assertEqual(joined(" ışığı", " aç", " ışığı aç lütfen"), "ışığı aç lütfen")


class Sentences(unittest.TestCase):
    def writer(self, *answers):
        answers = list(answers)
        self.asked = []

        def stream(parts, **_kw):
            self.asked.append(parts)
            got = answers.pop(0)
            if isinstance(got, Exception):
                raise got
            yield got
        patch = mock.patch("core.gemini.stream", stream)
        patch.start()
        self.addCleanup(patch.stop)
        return write_down.Writer()

    def say(self, w, rough="", blocks=20, **kw):
        for _ in range(blocks):
            w.ear.feed(b"\5\0" * 1024, True)
        began = w.over(rough, **kw)
        w.words(2)                                                             # the answers below are given in the order of the questions
        return began

    def test_two_sentences_of_one_turn_in_their_order(self):
        w = self.writer("Işığı aç.", "Müziği kapat.")
        self.assertTrue(self.say(w, "ışı aç", lately="User: Salondayım."))
        self.assertTrue(w.words(2))
        self.say(w)
        self.assertEqual(w.take("ışı aç müzi kapat", 2), "Işığı aç. Müziği kapat.")
        self.assertIn("ışı aç", self.asked[0][0])
        self.assertIn("Salondayım", self.asked[0][0])
        self.assertEqual(w.take("sonraki"), "sonraki")

    def test_half_of_it_or_none_leaves_the_rough_words(self):
        w = self.writer("Işığı aç.", "[YOK]")
        self.say(w)
        self.say(w)
        self.assertEqual(w.take("kaba", 2), "kaba")
        self.assertFalse(self.say(w, blocks=3))                                # a click

    def test_it_rests_after_three_failures(self):
        w = self.writer(*[RuntimeError("429")] * 3)
        with mock.patch("builtins.print"):
            for _ in range(3):
                self.say(w)
                self.assertEqual(w.take("kaba", 2), "kaba")
        self.assertFalse(self.say(w))

    def test_a_recording_that_was_told_roughly_is_not_told_again(self):
        w = self.writer("x")
        w.ear.feed(b"\5\0" * 20000, True)                                     # a room that never goes quiet: no end was heard
        self.assertEqual(w.take("eski cümle"), "eski cümle")
        self.assertFalse(self.say(w))
        self.assertTrue(self.say(w))

    def test_the_second_half_told_with_the_first(self):
        w = self.writer("Işığı aç.", "Müziği kapat.")
        self.say(w)
        self.say(w)
        w.take("ışığı aç", 2)
        self.assertTrue(w.told_already("müziği kapat"))
        self.assertFalse(w.told_already("kapıyı kilitle"))
        self.assertFalse(w.told_already(""))


class Conversation(unittest.TestCase):
    """The real receiving loop of main.py."""

    def talk(self, well, *events, dictating=False):
        main = _main()
        with mock.patch.object(main.FridayLive, "_resume_interrupted_work", lambda *_a: None):
            live = main.FridayLive(mock.Mock(muted=False))
        S, live._writer, wrote = types.SimpleNamespace, write_down.Writer(), []

        async def receive():
            if well is not None:
                for _ in range(20):
                    live._writer.ear.feed(b"\5\0" * 1024, True)
                live._sentence_over(time.monotonic())
            for heard, said, turn in events:
                yield S(server_content=S(interrupted=False, turn_complete=turn, input_transcription=S(text=heard) if heard else None,
                                         output_transcription=S(text=said) if said else None), data=None, tool_call=None)
            raise ConnectionResetError

        async def dictate(text):
            wrote.append(text)
        live.session, live._awake, live._dictate = S(receive=receive), True, dictate
        kept = []
        with mock.patch("core.gemini.stream", lambda *_a, **_k: iter([well or ""])), mock.patch("traceback.print_exc"), mock.patch.object(main.dictation, "on", lambda: dictating), \
                mock.patch.object(live, "_persist_turn", lambda who, text: kept.append((who, text))), self.assertRaises(ConnectionResetError):
            asyncio.run(live._receive_audio())
        return live, kept, wrote, [c.args[0] for c in live.ui.write_log.call_args_list]

    def test_log_and_memory_get_the_sentence_as_it_was_said(self):
        _live, kept, _w, log = self.talk("Salonun ışığını kıs.", (" salon ışı", "", False), ("ğı kız", "", False), ("", " Kıs", False), ("", "tım.", True))
        self.assertEqual(kept, [("Kullanıcı", "Salonun ışığını kıs."), ("FRIDAY", "Kıstım.")])
        self.assertIn("You: Salonun ışığını kıs.", log)

    def test_without_it_the_rough_words_are_whole(self):
        _live, kept, *_ = self.talk(None, (" ah", "", False), ("şap", "", False), ("", " Tamam.", True))
        self.assertEqual(kept[0], ("Kullanıcı", "ahşap"))

    def test_dictation_writes_what_was_said(self):
        self.assertEqual(self.talk("Saklıkent projesi hazır", (" saklı kentt projesi azır", "", True), dictating=True)[2], ["Saklıkent projesi hazır"])
        self.assertEqual(self.talk("Dikteyi bitirin", (" dikteyi bitir", "", True), dictating=True)[2], ["dikteyi bitir"])

    def test_a_tool_is_not_refused_over_a_word_written_down_wrong(self):
        main = _main()
        with mock.patch.object(main.FridayLive, "_resume_interrupted_work", lambda *_a: None):
            live = main.FridayLive(mock.Mock(muted=False))
        live._writer = mock.Mock(words=mock.Mock(side_effect=["", "Müziği kapat."]), waiting=lambda: True)
        live._last_user_text, live._last_user_at = "müziği kapatma", time.monotonic()
        seen = []
        with mock.patch.object(live, "_intent_guard", lambda *_a: seen.append(live._last_user_text) or ("NOT EXECUTED" if "kapatma" in live._last_user_text else "")):
            try:
                asyncio.run(live._execute_tool_inner(types.SimpleNamespace(name="yok_boyle_arac", args={}, id="1")))
            except Exception:
                pass
        self.assertEqual(seen, ["müziği kapatma", "Müziği kapat."])


if __name__ == "__main__":
    unittest.main()
