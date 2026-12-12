import types
import unittest
from unittest.mock import patch

from core import gemini


def reply(parts):
    content = types.SimpleNamespace(parts=parts)
    return types.SimpleNamespace(candidates=[types.SimpleNamespace(content=content)],
                                 text="".join(getattr(p, "text", "") for p in parts))


class Ladder(unittest.TestCase):
    def setUp(self):
        gemini._cooldown.clear() if hasattr(gemini, "_cooldown") else None

    def run_ladder(self, answers):
        seen = []

        def generate(model, contents, config=None):
            seen.append(model)
            a = answers[len(seen) - 1] if len(seen) <= len(answers) else answers[-1]
            if isinstance(a, Exception):
                raise a
            return a
        fake = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=generate))
        with patch.object(gemini, "client", return_value=fake), \
             patch.object(gemini, "api_key", return_value="k"), \
             patch.object(gemini, "_provider_rungs", return_value=()), \
             patch.object(gemini, "usable_rungs", lambda ladder: [m for m in ladder if m != gemini.LIVE]), \
             patch("core.free_models.enabled", return_value=False):
            return gemini.call("hi", tier="model-a"), seen

    def test_empty_reply_falls_through_to_next_model(self):
        blocked = types.SimpleNamespace(candidates=[types.SimpleNamespace(content=None)], text=None)
        good = reply([types.SimpleNamespace(text="merhaba")])
        resp, seen = self.run_ladder([blocked, good])
        self.assertEqual(resp.text, "merhaba")
        self.assertEqual(len(seen), 2)

    def test_image_only_reply_is_kept(self):
        image = reply([types.SimpleNamespace(inline_data=b"png")])
        resp, seen = self.run_ladder([image])
        self.assertIs(resp, image)
        self.assertEqual(len(seen), 1)

    def test_quota_then_answer(self):
        good = reply([types.SimpleNamespace(text="ok")])
        resp, seen = self.run_ladder([RuntimeError("429 RESOURCE_EXHAUSTED"), good])
        self.assertEqual(resp.text, "ok")
        self.assertEqual(seen[0], "model-a")

    def test_bad_key_stops_gemini_rungs(self):
        resp, seen = self.run_ladder([RuntimeError("API key not valid. API_KEY_INVALID")])
        self.assertIsNone(resp)
        self.assertEqual(len(seen), 1)

    def test_parse_json_variants(self):
        self.assertEqual(gemini.parse_json('<think>{x}</think>```json\n[{"a":1},{"b":2}]\n```'), [{"a": 1}, {"b": 2}])
        self.assertEqual(gemini.parse_json('Sonuç: {"ok": true} tamam {'), {"ok": True})
        self.assertEqual(gemini.parse_json("yok", default=7), 7)


if __name__ == "__main__":
    unittest.main()
