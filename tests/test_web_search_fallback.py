"""The audit of 21.12.2026 23:15: 'Web araması yapılamadı' — DuckDuckGo and Gemini's Google search were both
limited at once. Now ddgs' other engines are tried, and Wikipedia's own search (no key, no quota) is the last
source — still real pages with links, never a guess."""
import unittest
from unittest.mock import MagicMock, patch

from actions import web_search as ws


class Fallback(unittest.TestCase):
    def test_other_engines_are_tried_when_the_first_is_limited(self):
        calls = []

        class DDGS:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def text(self, query, max_results=6, backend="auto"):
                calls.append(backend)
                if backend == "auto":
                    raise RuntimeError("202 Ratelimit")
                return [{"title": "Ankara", "body": "nüfus", "href": "https://example.org/ankara"}]
        with patch.object(ws, "_get_ddgs", return_value=DDGS), patch.object(ws.time, "sleep"):
            got = ws._ddg_search("Ankara nüfusu")
        self.assertEqual(calls, ["auto", ws.ALT_BACKENDS])
        self.assertEqual(got[0]["url"], "https://example.org/ankara")

    def test_wikipedia_answers_when_every_search_engine_is_down(self):
        resp = MagicMock()
        resp.json.return_value = {"query": {"search": [
            {"title": "Ankara", "snippet": "Ankara <span>nüfusu</span> 5,8 milyon", "timestamp": "2026-11-02T10:00:00Z"}]}}
        with patch.object(ws, "_ddg_search", return_value=[]), \
                patch.object(ws, "_gemini_search", side_effect=RuntimeError("429")), \
                patch("requests.get", return_value=resp) as get:
            out = ws._search("Ankara nüfusu")
        self.assertIn("https://tr.wikipedia.org/wiki/Ankara", out)
        self.assertNotIn("<span>", out)
        self.assertEqual(get.call_args.kwargs["params"]["srsearch"], "Ankara nüfusu")

    def test_nothing_anywhere_is_still_said_honestly(self):
        with patch.object(ws, "_ddg_search", return_value=[]), \
                patch.object(ws, "_gemini_search", return_value=""), \
                patch.object(ws, "_wiki_search", return_value=[]):
            self.assertTrue(ws._search("x").startswith("No verified current"))


if __name__ == "__main__":
    unittest.main()
