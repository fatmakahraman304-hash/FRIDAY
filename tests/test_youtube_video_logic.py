import sys
import types
import unittest
from unittest.mock import create_autospec, patch

from actions import youtube_video as yt
from core import youtube_find
from core import outcome

URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class YouTubeVideo(unittest.TestCase):
    def test_video_id_forms(self):
        for url in (URL, "https://youtu.be/dQw4w9WgXcQ?t=3", "https://youtube.com/shorts/dQw4w9WgXcQ",
                    "https://www.youtube.com/embed/dQw4w9WgXcQ"):
            self.assertEqual(youtube_find.id_in(url), "dQw4w9WgXcQ")
        self.assertEqual(youtube_find.id_in("https://example.com"), "")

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
        with patch("core.youtube_find.first", return_value=("", "")), \
             patch.object(yt, "_open_url", opened.append):
            got = yt.youtube_video({"action": "play", "query": "lo-fi müzik"})
        self.assertIn("search", got)
        self.assertIn("search_query=lo-fi+m%C3%BCzik", opened[0])

    def transcript(self, manual=None, generated=None, rest=(), error=None):
        """_get_transcript against the installed library's own classes: a call it does not have fails here."""
        import youtube_transcript_api as lib

        def words(text):
            t = create_autospec(lib.Transcript, instance=True)
            t.fetch.return_value = [lib.FetchedTranscriptSnippet(part, 0.0, 1.0) for part in text.split("|")]
            return t

        def find(text):
            return {"return_value": words(text)} if text else {"side_effect": lib.NoTranscriptFound("x", ["tr"], None)}
        found = create_autospec(lib.TranscriptList, instance=True)
        found.find_manually_created_transcript.configure_mock(**find(manual))
        found.find_generated_transcript.configure_mock(**find(generated))
        found.__iter__.side_effect = lambda: iter([words(t) for t in rest])
        api = create_autospec(lib.YouTubeTranscriptApi, instance=True)
        api.list.configure_mock(**({"side_effect": error} if error else {"return_value": found}))
        with patch.object(yt, "YouTubeTranscriptApi", lambda: api):
            return yt._get_transcript("dQw4w9WgXcQ")

    def test_the_words_of_a_video(self):
        self.assertEqual(self.transcript(manual="elle|yazılmış", generated="x"), "elle yazılmış")
        self.assertEqual(self.transcript(generated="kendiliğinden"), "kendiliğinden")
        self.assertEqual(self.transcript(rest=("başka dilde",)), "başka dilde")
        self.assertIsNone(self.transcript())

    def test_a_library_from_before_the_change_still_works(self):
        import types as kinds
        words = kinds.SimpleNamespace(fetch=lambda: [{"text": "eski"}, {"text": "biçim"}])
        found = kinds.SimpleNamespace(find_manually_created_transcript=lambda _l: words, find_generated_transcript=lambda _l: words)
        with patch.object(yt, "YouTubeTranscriptApi", kinds.SimpleNamespace(list_transcripts=lambda _v: found)):
            self.assertEqual(yt._get_transcript("dQw4w9WgXcQ"), "eski biçim")

    def test_no_captions_and_no_answer_are_two_things(self):
        import youtube_transcript_api as lib
        self.assertIsNone(self.transcript(error=lib.TranscriptsDisabled("x")))
        for error in (lib.RequestBlocked("x"), OSError("ağ yok")):
            self.assertRaises(ConnectionError, self.transcript, error=error)
        with patch.object(yt, "_get_transcript", side_effect=ConnectionError("vermedi")):
            self.assertIn("failed: vermedi", yt.youtube_video({"action": "summarize", "url": URL}))


if __name__ == "__main__":
    unittest.main()
