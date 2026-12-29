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
        with mock.patch.object(holo_model, "token", return_value="hf_x"), mock.patch.object(holo_model, "ask_owner", return_value=(True, "x")), \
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


class ComposioAccounts(unittest.TestCase):
    def test_candidates_from_a_multi_account_reply(self):
        from core import composio
        reply = {"results": [{"error": "Multiple googlecalendar accounts: a@x.com, b@y.com",
                              "accounts": [{"id": "ca_abc12345", "email": "a@x.com"}]}]}
        got = composio.account_candidates(reply)
        self.assertEqual(got[0], "ca_abc12345")
        self.assertIn("b@y.com", got)

    def test_the_working_account_is_kept(self):
        from core import composio
        calls = []

        def fake(slug, args, _retry=True, _account=""):
            calls.append(_account)
            if not _account:
                return {"ok": False, "error": "Multiple google calendar accounts connected", "data": None}
            return {"ok": _account == "b@y.com", "error": "" if _account == "b@y.com" else "no", "data": None}
        # drive the selection loop through its public entry with Composio's reply faked
        with mock.patch.object(composio, "_c", return_value={"results": [{"error":
                "Multiple googlecalendar accounts connected: a@x.com, b@y.com"}]}), \
             mock.patch.object(composio, "_saved_accounts", return_value={}), \
             mock.patch.object(composio, "_save_account") as saved, \
             mock.patch.object(composio, "_account_ids", return_value=[]):
            real = composio._c_execute

            def step(slug, args=None, _retry=True, _account=""):
                if _account:
                    return fake(slug, args, _retry, _account)
                return real(slug, args, _retry, _account)
            with mock.patch.object(composio, "_c_execute", side_effect=step):
                out = composio._c_execute("GOOGLECALENDAR_LIST_CALENDARS", {})
        self.assertTrue(out["ok"], out)
        saved.assert_called_with("googlecalendar", "b@y.com")


class FreeLLMAPIProgram(unittest.TestCase):
    def test_saved_program_is_used_first(self):
        import tempfile
        from pathlib import Path
        from core import freellmapi
        exe = Path(tempfile.mkdtemp()) / "FreeLLMAPI.exe"
        exe.write_bytes(b"x")
        with mock.patch("memory.config_manager.get_plugin_setting", return_value=str(exe)):
            self.assertEqual(freellmapi._launcher(), str(exe))
