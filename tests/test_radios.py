"""Wi-Fi and Bluetooth (core/radios.py): the switch that needs no administrator, and an answer that is what the computer says."""
import os
import subprocess
import unittest
from unittest.mock import patch

from actions import computer_settings as cs
from core import radios


class Words(unittest.TestCase):
    def test_on_off_and_a_question_are_three_things(self):
        for text, want in (("wifi'yi kapat", ("toggle_wifi", "off")), ("Wi-Fi'yi aç", ("toggle_wifi", "on")), ("bluetooth'u aç", ("toggle_bluetooth", "on")),
                           ("bilgisayarın bluetooth'unu kapat", ("toggle_bluetooth", "off")), ("wifi açık mı", ("toggle_wifi", "status")),
                           ("turn wifi off", ("toggle_wifi", "off")), ("internet off", ("toggle_wifi", "off")), ("wifi'yi kapatma", ("", None)),
                           ("bilgisayarı kapat", ("shutdown", None))):
            with self.subTest(text):
                got = cs._detect_action(text)
                self.assertEqual((got["action"], got["value"]), want)


class Windows(unittest.TestCase):
    def said(self, out, err="", on=None):
        with patch.object(radios.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, out, err)):
            return radios._windows(radios.WIFI, on)

    def test_the_answer_is_what_windows_says(self):
        self.assertTrue(self.said("STATE On\n"))
        self.assertFalse(self.said("STATE Off\n", on=True))        # asked for on, still off
        for out, words in (("STATE none\n", "yok"), ("", "okunamadı")):
            with self.subTest(out), self.assertRaisesRegex(radios.NoRadio, words):
                self.said(out)

    def test_the_script_can_be_handed_over_as_one_argument(self):
        self.assertNotIn('"', radios._SCRIPT)

    @unittest.skipUnless(os.name == "nt", "gerçek Windows'ta")
    def test_a_real_windows_answers(self):
        for kind in (radios.WIFI, radios.BLUETOOTH):
            with self.subTest(kind):
                try:
                    self.assertIn(radios.get(kind), (True, False))
                except radios.NoRadio as exc:                       # a rented computer has none; it must say so, not "could not be read"
                    self.assertIn("yok", str(exc))


@unittest.skipUnless(cs._PYAUTOGUI, "pyautogui yok")
class Tool(unittest.TestCase):
    def test_no_radio_is_said_and_nothing_is_asked(self):
        def none(_kind):
            raise radios.NoRadio("bu bilgisayarda Wi-Fi yok")
        with patch.object(radios, "get", none), patch.object(cs.confirm, "request", side_effect=AssertionError("sordu")):
            self.assertIn("status=failed", cs.computer_settings({"action": "toggle_wifi", "value": "off"}))

    def test_a_question_changes_nothing(self):
        with patch.object(radios, "get", lambda _k: True), patch.object(radios, "put", side_effect=AssertionError("değiştirdi")):
            self.assertIn("wifi=on", cs.computer_settings({"action": "toggle_wifi", "value": "status"}))


if __name__ == "__main__":
    unittest.main()
