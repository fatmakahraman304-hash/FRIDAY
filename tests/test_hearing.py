"""The hearing test: a sentence cut out of the microphone, the marks, the choice; and what each Live model is told."""
import asyncio
import math
import struct
import types
import unittest
from unittest import mock

from core import gemini, hearing
from tests._main_import import load_main

OLD, _OLDER, FOUR, THREE8 = gemini.LIVE_MODELS


def tone(blocks, loud):
    return [struct.pack("<1024h", *(int(loud * math.sin(i / 5)) for i in range(1024))) for _ in range(blocks)]


class Marks(unittest.TestCase):
    def test_numbers_and_small_marks_do_not_count_as_mistakes(self):
        self.assertEqual(hearing.likeness("Salonun duvarını yirmi santim sola kaydır.", "salonun duvarını 20 cm sola kaydır"), 1.0)
        self.assertLess(hearing.likeness("Işığı kapatma, sadece biraz kıs.", "la patata"), 0.5)
        self.assertEqual(hearing.likeness("a", ""), 0.0)

    def test_only_a_clearly_better_model_takes_over(self):
        def mark(model, ok, cut=False, problem=""):
            said = hearing.SENTENCES
            return hearing.Mark(model, [(s, s, cut) if i < ok else ("", "", False) for i, s in enumerate(said)], problem)
        self.assertEqual(hearing.best([mark(OLD, 5), mark(FOUR, 6)], OLD), FOUR)
        self.assertEqual(hearing.best([mark(OLD, 6), mark(FOUR, 6)], OLD), OLD)
        self.assertEqual(hearing.best([mark(OLD, 6, cut=True), mark(THREE8, 6)], OLD), THREE8)
        self.assertEqual(hearing.best([mark(OLD, 0), mark(FOUR, 6, problem="kapalı")], OLD), OLD)
        self.assertIn("hiç duymadı", mark(OLD, 4).line())

    def test_one_sentence_is_cut_out_with_its_pause(self):
        r = hearing.Reader()
        blocks = [*tone(20, 20), *tone(15, 6000), *tone(12, 20), *tone(15, 6000), *tone(40, 20)]
        for b in blocks:
            r.feed(b)
        self.assertTrue(r.done.is_set())
        n = len(r.clip()) // hearing.BLOCK
        self.assertTrue(42 <= n <= 55, n)                 # both halves, a little before and after
        silent = hearing.Reader()
        for b in tone(100, 20):
            silent.feed(b)
        self.assertEqual((silent.done.is_set(), silent.clip()), (False, b""))


class EachModel(unittest.TestCase):
    def test_newer_models_wait_for_tools_and_get_the_words(self):
        decls = [{"name": "a"}, {"name": "b", "behavior": "NON_BLOCKING"}]
        self.assertIs(gemini.live_tools(OLD, decls), decls)
        self.assertEqual([d["behavior"] for d in gemini.live_tools(THREE8, decls)], ["BLOCKING", "NON_BLOCKING"])
        self.assertNotIn("behavior", decls[0])
        self.assertIn("Blender", gemini.ears(FOUR).custom_vocabulary)
        self.assertFalse(gemini.ears(OLD).custom_vocabulary)
        self.assertEqual(gemini.ears(OLD).language_codes[0], "tr-TR")

    def test_the_session_asks_each_model_only_for_what_it_knows(self):
        main = load_main()
        with mock.patch.object(main.FridayLive, "_resume_interrupted_work", lambda *_a: None):
            live = main.FridayLive(mock.Mock(muted=False))
        live._tuned_live = live._enhanced_live = True
        with mock.patch.object(main, "get_proactive_audio_enabled", lambda: True), mock.patch.object(main, "get_thinking_enabled", lambda: True):
            for model, newer in ((OLD, False), (FOUR, True)):
                with mock.patch.object(main, "LIVE_MODEL", model):
                    cfg = live._build_config()
                first = cfg.tools[0].function_declarations[0]
                self.assertEqual((cfg.proactivity is None, cfg.thinking_config is None, bool(first.behavior)), (newer,) * 3, model)

    def test_a_chosen_model_rests_like_any_other(self):
        with mock.patch("memory.config_manager.get_plugin_setting", lambda *_a: FOUR):
            self.assertEqual(gemini.live_model(), FOUR)
            with mock.patch.object(gemini, "_cooling", lambda m: m == FOUR):
                self.assertEqual(gemini.live_model(), OLD)
        with mock.patch("memory.config_manager.get_plugin_setting", lambda *_a: "models/baska"):
            self.assertEqual(gemini.live_model(), OLD)


class OneSentenceInTwoTurns(unittest.TestCase):
    def heard(self, *events):
        main = load_main()
        with mock.patch.object(main.FridayLive, "_resume_interrupted_work", lambda *_a: None):
            live = main.FridayLive(mock.Mock(muted=False))
        S, seen = types.SimpleNamespace, []

        async def receive():
            for wrote, said, turn in events:
                sc = S(interrupted=False, input_transcription=S(text=wrote), output_transcription=S(text=said), turn_complete=turn)
                yield S(server_content=sc, data=None, tool_call=None)
                seen.append(live._last_user_text)
            raise ConnectionResetError
        live.session = S(receive=receive)
        live._dashboard = None
        with mock.patch("traceback.print_exc"), self.assertRaises(ConnectionResetError):
            asyncio.run(live._receive_audio())
        return seen[-1]

    def test_the_rest_joins_its_beginning(self):
        self.assertEqual(self.heard(("salondaki ışığı", "", True), ("sakın kapatma", "", False)), "salondaki ışığı sakın kapatma")

    def test_an_answered_sentence_is_over(self):
        self.assertEqual(self.heard(("saat kaç", "üç", True), ("ışığı aç", "", False)), "ışığı aç")


if __name__ == "__main__":
    unittest.main()
