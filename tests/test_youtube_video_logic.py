import sys
import types
import unittest
from unittest.mock import patch

from actions import youtube_video as yt
from core import outcome

URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class YouTubeVideo(unittest.TestCase):
    def test_video_id_forms(self):
        for url in (URL, "https://youtu.be/dQw4w9WgXcQ?t=3", "https://youtube.com/shorts/dQw4w9WgXcQ",
                    "https://www.youtube.com/embed/dQw4w9WgXcQ"):
            self.assertEqual(yt._extract_video_id(url), "dQw4w9WgXcQ")
        self.assertIsNone(yt._extract_video_id("https://example.com"))

    def test_url_comes_from_argument_or_clipboard_never_a_window(self):
        self.assertEqual(yt._ask_for_url("x", {"url": URL}), URL)
        clip = types.SimpleNamespace(paste=lambda: URL)
        with patch.dict(sys.modules, {"pyperclip": clip}):
            self.assertEqual(yt._ask_for_url("x", {}), URL)
        with patch.dict(sys.modules, {"pyperclip": types.SimpleNamespace(paste=lambda: "hello")}):
            self.assertIsNone(yt._ask_for_url("x", {}))
        with patch.dict(sys.modules, {"tkinter": None}):     # importing it would fail loudly
            yt._ask_for_url("x", {"url": "nope"})

    def test_summarize_uses_url_and_returns_once(self):
        spoken = []
        with patch.object(yt, "_TRANSCRIPT_OK", True), \
             patch.object(yt, "_get_transcript", return_value="words " * 50), \
             patch.object(yt, "_summarize_with_gemini", return_value="SUMMARY"):
            got = yt.youtube_video({"action": "summarize", "url": URL}, speak=spoken.append)
        self.assertEqual(outcome.unwrap(got), "SUMMARY")
        self.assertNotIn("SUMMARY", spoken)

    def test_summarize_without_link_asks(self):
        with patch.object(yt, "_TRANSCRIPT_OK", True), \
             patch.dict(sys.modules, {"pyperclip": types.SimpleNamespace(paste=lambda: "")}):
            got = yt.youtube_video({"action": "summarize"})
        self.assertIn("link", got)

    def test_play_falls_back_to_search_page(self):
        opened = []
        with patch.object(yt, "_scrape_first_video_url", return_value=None), \
             patch.object(yt, "_open_url", opened.append):
            got = yt.youtube_video({"action": "play", "query": "lo-fi müzik"})
        self.assertIn("search", got)
        self.assertIn("search_query=lo-fi+m%C3%BCzik", opened[0])


if __name__ == "__main__":
    unittest.main()
