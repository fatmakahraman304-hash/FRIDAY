"""The quick buttons other devices press on this computer."""
import unittest
from unittest import mock

from core import remote_control, youtube_find


class QuickActionTest(unittest.TestCase):
    def test_unknown_action(self):
        ok, msg, extra = remote_control.perform("format_disk")
        self.assertFalse(ok)
        self.assertEqual(extra, {})

    def test_the_buttons_do_what_the_spoken_words_do(self):
        from actions import computer_settings as cs
        with mock.patch.object(cs, "_volume_step") as step, mock.patch.object(cs, "media_next") as following:
            self.assertTrue(remote_control.perform("volume_up", 3)[0])
            self.assertTrue(remote_control.perform("next")[0])
        step.assert_called_once_with(6)
        following.assert_called_once_with()

    def test_youtube_links(self):
        self.assertEqual(youtube_find.first("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3")[0], "dQw4w9WgXcQ")
        self.assertEqual(youtube_find.first("https://youtu.be/dQw4w9WgXcQ")[0], "dQw4w9WgXcQ")
        self.assertEqual(youtube_find.first(""), ("", ""))


if __name__ == "__main__":
    unittest.main()
