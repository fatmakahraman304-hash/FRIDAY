"""The audit of 21.12.2026 23:15: 'Web araması yapılamadı' — DuckDuckGo and Gemini's Google search were both
limited at once. Now ddgs' other engines are tried, and Wikipedia's own search (no key, no quota) is the last
source — still real pages with links, never a guess."""
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from actions import web_search as ws


class Fallback(unittest.TestCase):
    def setUp(self):
        ws.web_find.forget()
        ws._resting.clear()

    @staticmethod
    def engines(answers):
        class DDGS:
            def __init__(self, timeout=0):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def text(self, query, max_results=6, backend="auto", region="", timelimit=None):
                return answers(backend)
        return patch.multiple(ws, _get_ddgs=lambda: DDGS, _bing_feed=lambda *_a: [])

    def test_other_engines_are_tried_when_the_first_are_limited(self):
        calls = []

        def answers(name):
            calls.append(name)
            if name in ws.FIRST_ENGINES:
                raise RuntimeError("202 Ratelimit")
            return [{"title": "Ankara", "body": "nüfus", "href": "https://example.org/ankara"}]
        with self.engines(answers):
            got = ws._ddg_search("Ankara nüfusu")
            ws._ddg_search("Ankara tarihi")
        self.assertEqual(got[0]["url"], "https://example.org/ankara")
        self.assertEqual({n: calls.count(n) for n in ("yahoo", "auto")}, {"yahoo": 2, "auto": 2})       # rested: only asked again with the last ones

    def test_an_engine_that_hangs_holds_nobody_up(self):
        gone = threading.Event()

        def answers(name):
            if name == "duckduckgo":
                gone.wait(20)
            if name == "brave":
                return [{"title": "x", "body": "", "href": "/go/v1/AbC"}] * 8          # its own links, of no use outside
            return [{"title": f"{name} {i}", "body": "", "href": f"https://{i}.test/{name}"} for i in range(5)]
        begin = time.monotonic()
        with self.engines(answers):
            got = ws._ddg_search("çelik kiriş", 8)
        gone.set()
        self.assertLess(time.monotonic() - begin, 2)
        self.assertTrue(got and all(r["url"].startswith("https://") for r in got))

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
