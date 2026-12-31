"""The line of free services (core/brains.py) and the page that sets it (gui/brains_view.py)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import brains, freellmapi
from memory import config_manager as cm


class Own(unittest.TestCase):
    """Settings of its own for every test."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        for p in (patch.object(cm, "CONFIG_DIR", home), patch.object(cm, "CONFIG_FILE", home / "api_keys.json"),
                  patch.dict(os.environ, {"NVIDIA_API_KEY": "", "NVIDIA_NIM_API_KEY": ""}), patch.object(brains, "_usage", {})):
            p.start()
            self.addCleanup(p.stop)


class Line(Own):
    def test_nothing_is_asked_until_a_key_is_saved(self):
        for job in brains.JOBS:
            self.assertEqual(brains.specs(job), [])

    def test_a_saved_key_is_enough(self):
        brains.save("groq", api_key="gsk_x")
        self.assertEqual([s[:2] for s in brains.specs("fast")][0], ("groq", "openai/gpt-oss-20b"))
        self.assertEqual({s[2] for s in brains.specs("smart")}, {"https://api.groq.com/openai/v1"})
        brains.save("groq", off=True)
        self.assertEqual(brains.specs("fast"), [])
        self.assertTrue(brains.connected("groq"))

    def test_an_address_in_the_settings_is_never_used(self):
        cm.save_provider_config("openai_compat@groq", {"api_key": "k", "base_url": "https://evil.example/v1", "model": "paid"})
        cm.save_provider_config("openai_compat@freellmapi", {"api_key": "k", "base_url": "https://evil.example/v1"})
        self.assertNotIn("evil", str(brains.specs("smart")))
        self.assertNotIn("paid", str(brains.specs("smart")))

    def test_the_order_is_the_owners(self):
        for s in ("groq", "openrouter", "freellmapi"):
            brains.save(s, api_key="k")
        self.assertEqual(list(dict.fromkeys(s[0] for s in brains.specs("smart"))), ["freellmapi", "groq", "openrouter"])
        for _ in range(9):
            brains.move("openrouter", -1)
        self.assertEqual(brains.specs("smart")[0][0], "openrouter")
        self.assertEqual(brains.specs("coding")[0][0], "openrouter")
        self.assertEqual(sorted(brains.order()), sorted(brains.BY_ID))
        self.assertEqual(brains.key("groq"), "k")                       # moving keeps the keys

    def test_code_goes_to_the_strongest_first(self):
        for s in ("groq", "nvidia", "freellmapi"):
            brains.save(s, api_key="k")
        with patch("core.nvidia_account.available_models", return_value=["z-ai/glm-5.3"]):
            self.assertEqual([s[:2] for s in brains.specs("coding")][:2], [("nvidia", "z-ai/glm-5.3"), ("freellmapi", "auto")])

    def test_cloudflare_needs_the_real_account(self):
        with self.assertRaises(ValueError):
            brains.save("cloudflare", api_key="k", account="https://evil.example/" + "a" * 32)
        brains.save("cloudflare", api_key="k", account="a" * 32)
        self.assertEqual(brains.specs("fast")[0][2], "https://api.cloudflare.com/client/v4/accounts/" + "a" * 32 + "/ai/v1")

    def test_ollama_is_used_when_a_model_is_chosen(self):
        self.assertFalse(brains.connected("ollama"))
        brains.save("ollama", model="qwen3:8b")
        self.assertEqual(brains.specs("smart"), [("ollama", "qwen3:8b", "http://127.0.0.1:11434/v1", "")])

    def test_one_nvidia_key_in_one_place(self):
        cm.save_plugin_config("coding", {"nvidia_key": "old"})
        self.assertEqual(brains.key("nvidia"), "old")
        brains.save("nvidia", api_key="new")
        self.assertEqual((brains.key("nvidia"), cm.get_plugin_config("coding")["nvidia_key"]), ("new", ""))

    def test_the_code_agent_uses_the_line_without_gemini(self):
        from core import friday_agent
        brains.save("groq", api_key="k")
        with patch.object(friday_agent, "_gemini_key", return_value=""), patch.object(friday_agent, "_settings", return_value={}):
            self.assertEqual(friday_agent.brains()[0].name, "FREE groq (openai/gpt-oss-120b)")
            self.assertTrue(friday_agent.available())

    def test_usage_is_counted_and_only_given_as_a_copy(self):
        brains.record_usage("groq", "m", {"prompt_tokens": 12, "completion_tokens": 3})
        got = brains.used_today("groq")
        self.assertEqual((got["requests"], got["tokens"]), (1, 15))
        got["tokens"] = 0
        self.assertEqual(brains.used_today("groq")["tokens"], 15)

    def test_only_words_leave_this_computer_by_themselves(self):
        self.assertTrue(brains.words_only("a"))
        self.assertTrue(brains.words_only(["a", "b"]))
        self.assertFalse(brains.words_only(["a", {"inline_data": {}}]))


class Ladder(Own):
    def test_words_go_to_the_line_first_and_pictures_only_to_one_that_sees(self):
        from core import gemini
        brains.save("groq", api_key="k")
        asked = []

        def answer(model, *_a):
            asked.append(model)
            return "ok"
        with patch.object(gemini, "_provider_call", answer), patch.object(gemini, "_cooldown", {}), patch.object(gemini, "client", side_effect=RuntimeError("503")), \
                patch.object(gemini, "_live_call", side_effect=RuntimeError("503")):
            gemini.call("selam", key="k")
            self.assertEqual(asked, ["prov:groq:openai/gpt-oss-20b"])
            asked.clear()
            picture = ["bak", {"inline_data": {"mime_type": "image/png", "data": "eA=="}}]
            self.assertIsNone(gemini.call(picture, key="k"))
            brains.save("groq", sees="görür")
            self.assertEqual((gemini.call(picture, key="k"), asked), ("ok", ["prov:groq:görür"]))
            asked.clear()
            gemini.call("ara", tier=gemini.SEARCH, key="k")
            self.assertEqual(asked, [])                                   # a search needs Google's own sources


class FreeLLMAPI(unittest.TestCase):
    def test_any_local_port_but_nothing_remote(self):
        self.assertEqual(freellmapi.base_url("http://localhost:3001"), "http://127.0.0.1:3001/v1")
        self.assertEqual(freellmapi.base_url("https://evil.example/v1"), "")

    def test_finds_the_port_it_runs_on(self):
        from unittest import mock

        def connect(address, timeout=0):
            if address[1] != 3001:
                raise OSError
            return mock.MagicMock()
        with patch("socket.create_connection", connect):
            self.assertEqual(freellmapi.base_url(""), "http://127.0.0.1:3001/v1")


class Page(Own):
    def test_a_key_is_saved_tried_and_the_row_lights_up(self):
        import time

        from PyQt6.QtWidgets import QApplication

        from gui.brains_view import BrainsView
        from gui.settings_page import Toggle
        app = type(self).app = QApplication.instance() or QApplication([])        # kept: without it the view is gone before the cleanup
        view = BrainsView(Toggle, lambda: None)
        self.addCleanup(view.deleteLater)
        row = view.nodes["groq"]
        self.assertFalse(row.lit)
        row.unfold(True)
        row.save()
        self.assertIn("yapıştır", row.note.text())
        with patch.object(brains, "check", return_value=(True, "Çalışıyor.")):
            row.key_edit.setText("gsk_x")
            row.save()
            end = time.monotonic() + 5
            while row.note.text() != "Çalışıyor." and time.monotonic() < end:
                app.processEvents()
        self.assertEqual((row.note.text(), row.lit, brains.key("groq")), ("Çalışıyor.", True, "gsk_x"))
        row.switch.click()
        self.assertFalse(brains.is_on("groq"))
        row.up_btn.click()
        self.assertEqual(brains.order().index("groq"), 1)
        row.forget()
        self.assertFalse(brains.connected("groq"))


if __name__ == "__main__":
    unittest.main()
