"""FRIDAY NVIDIA Build API: anahtar gizliliği, model seçimi ve otomatik yedekler."""
import json
import unittest
import urllib.error
from unittest import mock

from core import nvidia_account as nvidia
from core import friday_agent


class _Reply:
    def __init__(self, body):
        self.body = json.dumps(body).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False
    def read(self, *_):
        return self.body


class NvidiaAccountTests(unittest.TestCase):
    def setUp(self):
        nvidia._CACHE.update(key=None, at=0., models=None, reason=None)

    def test_key_can_be_loaded_from_environment(self):
        with mock.patch("memory.config_manager.get_plugin_config", return_value={}), \
             mock.patch("memory.config_manager.get_provider_config", return_value={}), \
             mock.patch.dict("os.environ", {"NVIDIA_API_KEY": "nvapi-secret"}):
            self.assertEqual(nvidia.api_key(), "nvapi-secret")

    def test_catalog_models_filtered_to_available_ids(self):
        result = {"data": [{"id": "z-ai/glm-5.3-flash"},
                           {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b"},
                           {"id": "other/unknown"}]}
        with mock.patch.object(nvidia.urllib.request, "urlopen", return_value=_Reply(result)) as req, \
             mock.patch("memory.config_manager.get_plugin_config", return_value={}), \
             mock.patch("memory.config_manager.get_provider_config", return_value={}):
            models = nvidia.available_models("private", refresh=True)
        self.assertEqual(models[:2], ["nvidia/nemotron-3.5-super-vl-120b-a12b",
                                     "z-ai/glm-5.3-flash"])
        request = req.call_args.args[0]
        self.assertEqual(request.full_url, "https://integrate.api.nvidia.com/v1/models")
        self.assertNotIn("private", repr(models))
        self.assertEqual(request.headers.get("Authorization"), "Bearer private")

    def test_free_limit_is_not_assumed_unlimited(self):
        err = urllib.error.HTTPError("https://integrate.api.nvidia.com/v1/models",
                                     429, "rate limit", {}, None)
        with mock.patch.object(nvidia.urllib.request, "urlopen", side_effect=err):
            self.assertEqual(nvidia.available_models("rate-key", refresh=True), [])
        self.assertEqual(nvidia._CACHE["reason"], "limit")
        with mock.patch.object(nvidia, "api_key", return_value="rate-key"), \
             mock.patch.object(nvidia.urllib.request, "urlopen", side_effect=err):
            text = nvidia.status_text()
        self.assertIn("429", text)
        self.assertNotIn("rate-key", text)

    def test_network_error_is_not_claimed_as_zero_quota(self):
        with mock.patch.object(nvidia.urllib.request, "urlopen", side_effect=OSError("offline")), \
             mock.patch("memory.config_manager.get_plugin_config", return_value={}), \
             mock.patch("memory.config_manager.get_provider_config", return_value={}):
            available = nvidia.available_models("test-key", refresh=True)
        self.assertIn("z-ai/glm-5.3", available)          # strongest free agent model first
        self.assertEqual(nvidia._CACHE["reason"], "unavailable")

    def test_offline_catalog_is_briefly_cached_and_cannot_confirm_a_selection(self):
        with mock.patch.object(nvidia.urllib.request, "urlopen", side_effect=OSError("offline")) as req:
            self.assertTrue(nvidia.available_models("test"))
            self.assertEqual(nvidia.available_models("test", verified_only=True), [])
            req.assert_called_once()
            nvidia.available_models("test", refresh=True)
            self.assertEqual(req.call_count, 2)

    def test_complete_request_and_secret_never_in_error(self):
        models = ["z-ai/glm-5.3-flash"]
        with mock.patch.object(nvidia, "api_key", return_value="private-key"), \
             mock.patch.object(nvidia, "available_models", return_value=models), \
             mock.patch.object(nvidia.urllib.request, "urlopen",
                               return_value=_Reply({"choices": [
                                   {"message": {"content": "Kod hazır."}}]})) as req:
            self.assertEqual(nvidia.complete_text("kod yaz"), "Kod hazır.")
        request = req.call_args.args[0]
        self.assertEqual(request.full_url,
                         "https://integrate.api.nvidia.com/v1/chat/completions")
        sent = json.loads(request.data)
        self.assertEqual(sent["model"], "z-ai/glm-5.3-flash")
        self.assertEqual(request.headers.get("Authorization"), "Bearer private-key")
        self.assertNotIn("private-key", repr(sent))
        err = urllib.error.HTTPError(request.full_url, 429, "rate limited", {},
                                     None)
        with mock.patch.object(nvidia, "api_key", return_value="private-key"), \
             mock.patch.object(nvidia, "available_models", return_value=models), \
             mock.patch.object(nvidia.urllib.request, "urlopen", side_effect=err):
            with self.assertRaisesRegex(RuntimeError, "NVIDIA 429") as failure:
                nvidia.complete_text("iş")
        self.assertNotIn("private-key", str(failure.exception))


class NvidiaRoutingTests(unittest.TestCase):
    def test_nvidia_then_gemini(self):
        with mock.patch.object(nvidia, "api_key", return_value="nvapi-secret"), \
             mock.patch.object(nvidia, "available_models",
                               return_value=["z-ai/glm-5.3-flash"]), \
             mock.patch.object(friday_agent, "_settings", return_value={}), \
             mock.patch.object(friday_agent, "_gemini_key", return_value="gemini"), \
             mock.patch.object(friday_agent, "gemini_models",
                               return_value=["gemini-2.5-pro"]):
            names = [model.name for model in friday_agent.brains()]
        self.assertEqual(names, [
            "NVIDIA (z-ai/glm-5.3-flash)", "Gemini (gemini-2.5-pro)"])

    def test_nvidia_agent_tool_call_keeps_tools(self):
        response = {"choices": [{"message": {"tool_calls": [
            {"id": "a", "function": {"name": "read_file",
                                     "arguments": '{"path":"main.py"}'}}]}}]}
        brain = friday_agent.OpenAIBrain(nvidia.BASE_URL, "secret", "z-ai/glm-5.3-flash", "NVIDIA")
        with mock.patch.object(friday_agent, "_http_json", return_value=response) as request:
            _, calls, _ = brain.turn([{"role": "user", "text": "dosyayı oku"}])
        self.assertEqual(calls[0]["name"], "read_file")
        self.assertEqual(request.call_args.args[0],
                         "https://integrate.api.nvidia.com/v1/chat/completions")
        self.assertIn("tools", request.call_args.args[1])

if __name__ == "__main__":
    unittest.main()


class ModelAttemptTests(unittest.TestCase):
    def test_refused_key_skips_shared_credentials_but_keeps_provider(self):
        from core import brains, gemini
        client = mock.Mock()
        client.models.generate_content.side_effect = RuntimeError("401 UNAUTHENTICATED")
        provider = gemini.PROVIDER_PREFIX + "groq:fallback"
        with mock.patch.dict(gemini._LADDERS, {gemini.FAST: ("one", "two")}), mock.patch.object(
                brains, "words_only", return_value=False), mock.patch.object(
                brains, "seeing", return_value=[("groq", "fallback", "x", "k")]), mock.patch.object(
                gemini, "client", return_value=client), mock.patch.object(
                gemini, "_provider_call", return_value="ok"), mock.patch.object(gemini, "_recent_attempts", []):
            self.assertEqual(gemini.call("selam", key="test"), "ok")
            stats = gemini.model_report()
        client.models.generate_content.assert_called_once()
        self.assertEqual(stats["one"]["last_error"], "auth")
        self.assertEqual(stats[provider]["errors"], 0)
        self.assertNotIn("two", stats)
