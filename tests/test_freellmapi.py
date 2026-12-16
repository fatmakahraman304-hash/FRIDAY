"""FreeLLMAPI: one local address in front of many providers' free tiers."""
import unittest

from core import free_models
from providers import llm_openai


class FreeLLMAPITests(unittest.TestCase):
    def block(self, key="freellmapi-abc", base=None):
        cfg = {"api_key": key}
        if base:
            cfg["base_url"] = base
        return {"free_multi": True, "creds": {"openai_compat@freellmapi": cfg}}

    def test_first_in_every_role_when_its_key_is_saved(self):
        for role in ("fast", "smart", "coding"):
            specs = free_models.specs(role, self.block())
            self.assertEqual(specs[0][:2], ("freellmapi", "auto"), role)
            self.assertTrue(specs[0][2].startswith("http://127.0.0.1:"), role)

    def test_skipped_without_a_key_or_on_another_address(self):
        self.assertEqual(free_models.specs("smart", self.block(key="")), [])
        self.assertEqual(free_models.specs("smart", self.block(base="https://evil.example/v1")), [])

    def test_offered_in_the_provider_list(self):
        entry = next(e for e in llm_openai.CATALOG if e["id"] == "freellmapi")
        self.assertFalse(entry["local"])     # hosted models behind it: full tool list
        self.assertEqual(entry["values"]["base_url"], "http://127.0.0.1:31415/v1")   # the desktop app's port
        self.assertEqual(entry["values"]["model"], "auto")

    def test_any_local_port_but_nothing_remote(self):
        self.assertEqual(free_models.freellmapi_base("http://localhost:3001"), "http://127.0.0.1:3001/v1")
        self.assertEqual(free_models.freellmapi_base("http://127.0.0.1:31415/v1"), "http://127.0.0.1:31415/v1")
        self.assertEqual(free_models.freellmapi_base("https://evil.example/v1"), "")

    def test_finds_the_running_app(self):
        import socket
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("127.0.0.1", 3001))
        except OSError:
            self.skipTest("3001 in use")
        srv.listen()
        try:
            from unittest import mock
            with mock.patch.object(free_models, "FREELLMAPI_PORTS", (1, 3001)):
                self.assertEqual(free_models.freellmapi_base(""), "http://127.0.0.1:3001/v1")
        finally:
            srv.close()


if __name__ == "__main__":
    unittest.main()
