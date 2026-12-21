"""Fixes from the 21 Dec audit report."""
import sys
import unittest
from unittest import mock


class Fixes(unittest.TestCase):
    def test_test_runner_is_recognised_but_unittest_mock_alone_is_not(self):
        from core import testing
        self.assertTrue(testing.running_tests())                     # pytest / unittest runs this file
        fake_main = type(sys)("__main__")
        fake_main.__file__ = r"C:\\Murat-MAYK\\main.py"
        with mock.patch.dict(sys.modules, {"__main__": fake_main}):
            saved = {k: sys.modules.pop(k) for k in ("pytest", "_pytest") if k in sys.modules}
            try:
                import unittest.mock  # noqa: F401  — the audit's component checks do this in the app
                self.assertFalse(testing.running_tests())
            finally:
                sys.modules.update(saved)

    def test_new_version_is_not_an_error(self):
        from core import function_tests as ft
        text = "Yeni bir FRIDAY sürümü var (d78e1def, 2 değişiklik).\n- ilk sertifika yazım hatasıyla başarısız sayılıyordu"
        with mock.patch.object(ft, "call", return_value=text), mock.patch.object(ft, "_offline", return_value=False):
            self.assertEqual(ft.t_self_update()[0], "warn")

    def test_broken_spaces_are_a_warning(self):
        from core import holo_model

        class C:
            def __init__(self, space, tok):
                raise RuntimeError("The current space is in the invalid state: RUNTIME_ERROR.")
        with mock.patch.object(holo_model, "token", return_value="hf_x"), \
             mock.patch.object(holo_model, "_client", side_effect=lambda s, t: C(s, t)):
            try:
                import gradio_client  # noqa: F401
            except Exception:
                self.skipTest("gradio_client yok")
            self.assertEqual(holo_model.check(timeout=5)[0], "warn")

    def test_parcel_from_brief_words(self):
        from plugins.architect import site_from_text
        s = site_from_text("Arsa 24 m x 26 m. Çekme: ön 5 m, yan ve arka 3 m. TAKS 0,30, KAKS 0,60.")
        self.assertEqual(s["setbacks"], {"front": 5.0, "side": 3.0, "back": 3.0})
        self.assertEqual((s["taks"], s["kaks"]), (0.3, 0.6))
        self.assertEqual(s["boundary"][2], [12.0, 13.0])
        self.assertIsNone(site_from_text("Yalnız iki katlı bir ev."))


if __name__ == "__main__":
    unittest.main()
