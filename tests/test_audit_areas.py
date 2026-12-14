"""Per-feature-area percentages of the SİSTEM DENETİMİ and the new wish checks."""
import sys
import types
import unittest
from unittest import mock

from core import system_audit as sa


def row(group, title, status):
    return {"group": group, "title": title, "status": status, "detail": "", "fix": "", "seconds": 0}


class AreaScores(unittest.TestCase):
    def test_every_wish_has_an_area(self):
        for title, _fn in sa.WISHES:
            self.assertIn(title, sa._WISH_AREA, title)
            self.assertIn(sa._WISH_AREA[title], sa.AREAS)

    def test_scores_per_area(self):
        rows = [row(sa.G_WISH, "Blender'da büyük yapılar", sa.OK),
                row(sa.G_WISH, "Blender'da tasarımcı sensin", sa.FAIL),
                row(sa.G_ENV, "Blender", sa.WARN),
                row(sa.G_WISH, "Akıllı ev", sa.SKIP),
                row(sa.G_PARTS, "Hafıza — Geçici hafızaya yazma", sa.OK),
                row(sa.G_DEV, "📱 Telefon", sa.WARN)]
        areas = sa.area_scores(rows)
        self.assertEqual(areas["Blender"]["score"], 50)          # (1 + 0 + ½) / 3
        self.assertIsNone(areas["Akıllı ev"]["score"])            # no device: not measured, not 100
        self.assertEqual(areas["Tek beyin ve cihazlar"]["score"], 75)
        self.assertNotIn("Kod ajanı", areas)
        self.assertEqual(list(areas), [a for a in sa.AREAS if a in areas])

    def test_summary_and_report_carry_areas(self):
        rows = [row(sa.G_WISH, "Akıllı ev", sa.SKIP), row(sa.G_CODE, "Bütün kod derleniyor", sa.OK)]
        s = sa.summary(rows)
        self.assertEqual(s["score"], 100)
        self.assertIn("Sistem sağlığı", s["areas"])
        text = sa.report(rows)
        self.assertIn("ALAN PUANLARI", text)
        self.assertIn("Akıllı ev: — (cihaz yok, ölçülmedi)", text)
        self.assertIn("Sistem sağlığı: %100", text)

    def test_all_skipped_overall_is_zero_not_error(self):
        self.assertEqual(sa.summary([row(sa.G_WISH, "Akıllı ev", sa.SKIP)])["score"], 0)


class NewWishes(unittest.TestCase):
    def test_static_wishes_pass_on_this_source(self):
        for fn in (sa.wish_learn, sa.wish_front):
            status, detail, _fix = fn()
            self.assertEqual(status, sa.OK, detail)

    def test_two_voices_rejects_a_stored_clone(self):
        from memory import config_manager as cm
        with mock.patch.object(cm, "load_api_keys", return_value={}):
            self.assertEqual(sa.wish_two_voices()[0], sa.OK)
        clone = {"providers": {"creds": {"xtts@local": {"speaker_wav": "C:/ses.wav"}}}}
        with mock.patch.object(cm, "load_api_keys", return_value=clone):
            status, detail, fix = sa.wish_two_voices()
        self.assertEqual(status, sa.FAIL)
        self.assertIn("xtts@local", detail)

    def test_mic_silent_stream_fails_and_sound_passes(self):
        import numpy as np
        fake = types.SimpleNamespace()
        fake.rec = lambda n, **kw: np.zeros((n, 1), dtype="int16")
        with mock.patch.dict(sys.modules, {"sounddevice": fake}):
            self.assertEqual(sa.wish_mic_live()[0], sa.FAIL)
            fake.rec = lambda n, **kw: np.full((n, 1), 900, dtype="int16")
            status, detail, _ = sa.wish_mic_live()
        self.assertEqual(status, sa.OK)
        self.assertIn("kaydedilmedi", detail)

    def test_mic_that_cannot_open_names_the_privacy_switch(self):
        def boom(*_a, **_k):
            raise RuntimeError("Error opening InputStream")
        with mock.patch.dict(sys.modules, {"sounddevice": types.SimpleNamespace(rec=boom)}):
            status, _detail, fix = sa.wish_mic_live()
        self.assertEqual(status, sa.FAIL)
        self.assertIn("Mikrofon", fix)

    def test_debate_stand_in_is_a_warning(self):
        from core import debate
        stand_in = debate.Brain("gemini (yedek)", lambda *_: "", stand_in=True)
        with mock.patch.object(debate, "jarvis_brain", return_value=stand_in):
            self.assertEqual(sa.wish_debate()[0], sa.WARN)
        with mock.patch.object(debate, "jarvis_brain", return_value=debate.Brain("llama-3.3", lambda *_: "")):
            status, detail, _ = sa.wish_debate()
        self.assertEqual(status, sa.OK)
        self.assertIn("llama-3.3", detail)

    def test_chrome_wish(self):
        with mock.patch.object(sa, "_chrome_installed", return_value=""):
            self.assertEqual(sa.wish_chrome()[0], sa.FAIL)
        with mock.patch.object(sa, "_chrome_installed", return_value="chrome.exe"):
            self.assertEqual(sa.wish_chrome()[0], sa.OK)
        from actions import browser_control as bc
        with mock.patch.dict(bc._ALIASES, {"msedge": "msedge"}):
            self.assertEqual(sa.wish_chrome()[0], sa.FAIL)

    def test_smart_home_without_devices_is_skipped(self):
        from plugins import smart_home, self_check
        with mock.patch.object(smart_home, "_cfg", return_value={}):
            self.assertEqual(sa.wish_smart_home()[0], sa.SKIP)
            self.assertEqual(self_check.check_home()[0], self_check.SKIP)

    def test_self_check_does_not_count_skip_as_a_problem(self):
        from plugins import self_check as sc
        rows = [("Akıllı ev", sc.SKIP, "bağlı değil", ""), ("Disk", sc.OK, "boş yer", "")]
        with mock.patch.object(sc, "run_checks", return_value=rows):
            self.assertIn("sorun bulunmadı", sc.run({}))


if __name__ == "__main__":
    unittest.main()
