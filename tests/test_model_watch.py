"""What is known of the thinking models outlives a restart; a refusal lasts as long as it says; no request leaves this file."""
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch

from core import gemini, model_watch as mw


class Watch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "modeller.json"
        self.cool, self.gone = dict(gemini._cooldown), set(gemini._gone)
        self.known = {k: (v.copy() if hasattr(v, "copy") else v) for k, v in mw._known.items()}
        gemini._cooldown.clear()
        gemini._gone.clear()
        self.addCleanup(self.back)

    def back(self):
        gemini._cooldown.clear()
        gemini._cooldown.update(self.cool)
        gemini._gone.clear()
        gemini._gone.update(self.gone)
        mw._known.update(self.known)
        mw._file = None
        gemini._live_down[:] = ["", 0, 0.0]

    def test_a_refusal_lasts_as_long_as_it_says(self):
        self.assertEqual(mw.quota_rest("429 … 'retryDelay': '37s'", 300), 38)
        self.assertEqual(mw.quota_rest("429 Please retry in 12.5s.", 300), 13.5)
        self.assertEqual(mw.quota_rest("429 RESOURCE_EXHAUSTED", 300), 300)
        self.assertGreater(mw.quota_rest("429 GenerateRequestsPerDayPerProjectPerModel-FreeTier retryDelay: 20s", 300), 59)
        noon = datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc)               # noon in California
        self.assertAlmostEqual(mw._till_new_day(noon), 12 * 3600, delta=120)

    def test_a_long_rest_is_remembered_and_belongs_to_its_key(self):
        mw.begin("anahtar-1", self.file)
        with patch("builtins.print"):
            gemini.note_failure("eski", "404 not found")
            gemini.note_failure("az", "429 retry in 20s")
        gemini._cooldown.clear()
        mw.begin("anahtar-1", self.file)
        self.assertTrue(gemini._cooling("eski"))
        self.assertFalse(gemini._cooling("az"))
        self.assertNotIn("anahtar-1", self.file.read_text(encoding="utf-8"))
        gemini._cooldown.clear()
        mw.begin("anahtar-2", self.file)
        self.assertFalse(gemini._cooling("eski"))

    def test_the_list_of_the_key_shapes_the_ladder(self):
        mw.begin("k", self.file)
        written = (gemini.LIVE, "gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-flash-latest")

        def listed(*names):
            return N(models=N(list=lambda: [N(name=f"models/{n}", supported_actions=["generateContent"]) for n in names] + [N(name="models/ses", supported_actions=["bidiGenerateContent"])]))
        self.assertEqual(mw.refresh(listed("gemini-3.5-flash-lite", "gemini-flash-latest", "gemma-9"), force=True), [])       # the first look is no news
        self.assertEqual(mw.ladder(gemini.SMART, written), (gemini.LIVE, "gemini-3.5-flash-lite", "gemini-flash-latest"))
        new = mw.refresh(listed("gemini-3.5-flash-lite", "gemini-flash-latest", "gemini-9.1-flash", "gemini-9.1-flash-lite", "gemini-9.1-flash-image"), force=True)
        self.assertEqual(new, ["gemini-9.1-flash", "gemini-9.1-flash-lite"])
        self.assertEqual(mw.ladder(gemini.SMART, written)[-2:], ("gemini-9.1-flash", "gemini-9.1-flash-lite"))
        self.assertNotIn("gemini-9.1-flash-lite", mw.ladder(gemini.SEARCH, written))
        self.assertEqual(mw.refresh(listed("bir"), force=True), [])                                 # half a list changes nothing
        self.assertIn("gemini-9.1-flash", mw.ladder(gemini.SMART, written))

    def test_the_exam_marks_and_orders(self):
        right = {"a": "110 m²", "b": "3,7", "c": "kısmak", "d": "Evet", "e": [8, 1, 2027]}
        self.assertEqual(mw.mark(right), 5)
        self.assertEqual(mw.mark({**right, "a": 100, "e": "cuma"}), 3)
        self.assertEqual(mw.mark("bozuk"), 0)
        answers = {"m-yavaş": (5, 9.0, ""), "m-hızlı": (4, 1.0, ""), "m-kötü": (1, 0.4, ""), "m-dolu": (0, 0.0, "kotası dolu")}
        with patch.object(gemini, "api_key", return_value="k"), patch.object(mw, "ladder", lambda *_a: (gemini.LIVE, *answers)), patch("core.brains.specs", return_value=[]):
            got = mw.exam(ask=lambda m, _k: answers[m])
        self.assertEqual((got["fast"][0], got["smart"][0], got["fast"][-1]), ("m-hızlı", "m-yavaş", "m-kötü"))
        self.assertIn("m-hızlı: 5'te 4, 1,0 saniye", mw.report(got))
        self.assertIn("Kotası dolu: m-dolu", mw.report(got))
        with patch.object(mw, "_order", return_value={"fast": ["b", "a"]}):
            self.assertEqual(mw.ladder(gemini.FAST, (gemini.LIVE, "a", "b", "c")), (gemini.LIVE, "b", "a", "c"))

    def test_a_voice_model_whose_server_keeps_failing_gives_way(self):
        a = gemini.LIVE_MODELS[0]
        with patch("builtins.print"):
            self.assertEqual([gemini.note_live_failure(a, "1011 Internal error encountered.") for _ in range(3)], [False, False, True])
            self.assertFalse(gemini.note_live_failure(a, "getaddrinfo failed 1011"))
        with patch("memory.config_manager.get_plugin_setting", return_value=""):
            self.assertNotEqual(gemini.live_model(), a)
            for i, m in enumerate(gemini.LIVE_MODELS):
                gemini._cooldown[m] = time.monotonic() + 500 - 100 * i
            self.assertEqual(gemini.live_model(), gemini.LIVE_MODELS[-1])                          # the one that is back first

    def test_the_rest_ends(self):
        gemini._cool("x", 0.01)
        time.sleep(0.03)
        self.assertFalse(gemini._cooling("x"))
        self.assertLess(datetime.now(timezone.utc) - timedelta(days=1), datetime.now(timezone.utc))


if __name__ == "__main__":
    unittest.main()
