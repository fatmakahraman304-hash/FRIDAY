"""Offline regressions: all live public lookups and search modes use fresh sources.

No provider keys, external requests, or billable model calls in these tests.
"""
import unittest
from unittest.mock import patch

from actions import web_search as web


class LivePublicSearchTests(unittest.TestCase):
    @patch.object(web, "_gemini_search")
    @patch.object(web, "_ddg_search")
    def test_all_search_modes_use_live_source_before_model(self, ddg, gemini):
        ddg.return_value = [{
            "title": "Current listing",
            "snippet": "A dated listing from the site",
            "url": "https://example.org/info",
            "date": "2026-11-23",
        }]
        calls = (
            lambda: web._search("test"),
            lambda: web._research("test"),
            lambda: web._price("test"),
            lambda: web._compare(["test-a", "test-b"], "features"),
        )
        for fn in calls:
            with self.subTest(fn=fn):
                text = fn()
                self.assertIn("https://example.org/info", text)
                self.assertIn("2026-11-23", text)
        gemini.assert_not_called()
        self.assertGreaterEqual(ddg.call_count, 5)

    @patch.object(web, "_gemini_search", side_effect=RuntimeError("offline"))
    @patch.object(web, "_wiki_search", return_value=[])                  # the last resort answers too on a computer with internet
    @patch.object(web, "_ddg_search", return_value=[])
    def test_no_cached_answer_when_all_searches_fail(self, ddg, wiki, gemini):
        self.assertIn("No verified current", web._search("breaking news"))
        self.assertIn("No verified current", web._research("breaking news"))
        self.assertIn("No verified current", web._price("phone"))
        self.assertIn("No verified current", web._compare(["a", "b"], "price"))


if __name__ == "__main__":
    unittest.main()
