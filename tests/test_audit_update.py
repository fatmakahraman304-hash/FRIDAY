"""The audit follows what was added and removed: FRIDAY's Chrome, Gemini, the Hafıza page, tidy start-up rows."""
import unittest
from unittest import mock

from core import function_tests as ft
from core import function_tests_real as ftr
from core import system_audit as sa


class NewFeatures(unittest.TestCase):
    def test_browser_area_exists_and_holds_chrome_and_gemini(self):
        self.assertIn("Tarayıcı ve Gemini", sa.AREAS)
        rows = {t: a for t, a, _ in ft.tests()}
        self.assertEqual(rows["Gemini hesapları durumu"], "Tarayıcı ve Gemini")
        self.assertEqual(rows["Chrome'da sayfa aç ve kapat"], "Tarayıcı ve Gemini")
        self.assertEqual(rows["FRIDAY'in kendi Chrome'u (görünmez)"], "Tarayıcı ve Gemini")
        self.assertEqual(rows["Gemini açılıyor, oturum açık"], "Tarayıcı ve Gemini")
        self.assertEqual(sa._WISH_AREA["Yalnız Chrome, Edge asla"], "Tarayıcı ve Gemini")

    def test_no_chrome_is_a_skip_not_an_error(self):
        with mock.patch("core.friday_chrome.chrome_exe", return_value=""):
            self.assertEqual(ftr.t_friday_chrome()[0], ft.SKIP)
            self.assertEqual(ftr.t_gemini_page()[0], ft.SKIP)

    def test_google_account_is_masked(self):
        import json, tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "Default"; p.mkdir()
            (p / "Preferences").write_text(json.dumps({"account_info": [{"email": "kahraman@gmail.com"}]}))
            with mock.patch("core.friday_chrome.PROFILE", pathlib.Path(d)):
                self.assertEqual(ftr._chrome_google_account(), "ka…@gmail.com")
        with mock.patch("core.friday_chrome.PROFILE", pathlib.Path("/nonexistent")):
            self.assertEqual(ftr._chrome_google_account(), "")


class Tidy(unittest.TestCase):
    def test_every_settings_hint_names_a_real_page(self):
        self.assertEqual(sa.stale_hints(), [])

    def test_a_removed_page_is_caught(self):
        self.assertNotIn(sa._tr_lower("Modeller"), sa._settings_places())
        self.assertNotIn(sa._tr_lower("Motor ve sağlayıcılar"), sa._settings_places())
        self.assertIn(sa._tr_lower("Hafıza"), sa._settings_places())

    def test_loader_lines_fold_but_failures_stay(self):
        rows = [{"text": "Actions: Action loaded: open_app", "status": "ok"},
                {"text": "Actions: Action loaded: web_search", "status": "ok"},
                {"text": "Plugins: Plugin loaded: architect (x)", "status": "ok"},
                {"text": "Plugins: Plugin loaded: broken", "status": "fail"},
                {"text": "Ses başladı", "status": "ok"}]
        out = sa._fold_loads(rows)
        texts = [r["text"] for r in out]
        self.assertEqual(len(out), 4)
        self.assertIn("Araçlar yüklendi: 2 — open_app, web_search", texts)
        self.assertIn("Eklentiler yüklendi: 1 — architect", texts)
        self.assertIn("Plugins: Plugin loaded: broken", texts)

    def test_no_duplicate_memory_button_in_settings(self):
        src = open("gui/settings_page.py", encoding="utf-8").read()
        self.assertNotIn("action(brain, 'Hafıza'", src)


if __name__ == "__main__":
    unittest.main()
