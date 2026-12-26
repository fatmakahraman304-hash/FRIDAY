"""The quick buttons other devices press on this computer."""
import unittest
from unittest import mock

from core import remote_control


class QuickActionTest(unittest.TestCase):
    def test_unknown_action(self):
        ok, msg, extra = remote_control.perform("format_disk")
        self.assertFalse(ok)
        self.assertEqual(extra, {})

    def test_media_key_goes_to_pyautogui(self):
        with mock.patch.object(remote_control.platform, "system", return_value="Windows"), \
             mock.patch.object(remote_control, "_press", return_value=True) as press:
            ok, _msg, _ = remote_control.perform("volume_up", 3)
        self.assertTrue(ok)
        press.assert_called_once_with("volumeup", 3)

    def test_youtube_links(self):
        self.assertEqual(remote_control.youtube_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3")[0], "dQw4w9WgXcQ")
        self.assertEqual(remote_control.youtube_id("https://youtu.be/dQw4w9WgXcQ")[0], "dQw4w9WgXcQ")
        self.assertEqual(remote_control.youtube_id(""), ("", ""))


if __name__ == "__main__":
    unittest.main()
