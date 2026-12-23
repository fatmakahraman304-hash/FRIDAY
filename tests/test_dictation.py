"""Dictation: marks, capitals and spaces as one would type them; silence ends it; the clipboard comes back."""
import types
import unittest
from unittest.mock import patch

from core import dictation as d


class Compose(unittest.TestCase):
    def test_marks(self):
        for said, tail, want in (
                ("merhaba virgül nasılsın soru işareti", "", "Merhaba, nasılsın?"),
                ("ilk satır nokta yeni satır ikinci satır", "", "İlk satır.\nikinci satır"),
                ("bu noktada duralım", "", "Bu noktada duralım"),
                ("nokta koyalım nokta", "", "Nokta koyalım."),
                ("ölçü parantez aç metre parantez kapa üç", "x", " ölçü (metre) üç"),
                ("ışık az", "Bitti.", " Işık az"),
                ("virgül sonra devam", "önce", ", sonra devam"),
                ("yeni paragraf", "son", "\n\n"),
                ("Virgüllü sayı 3,5 metre.", "", "Virgüllü sayı 3,5 metre."),
                ("", "a", "")):
            self.assertEqual(d.compose(said, tail), want, said)

    def test_ends_by_itself_and_never_lets_a_forgotten_one_block_the_tools(self):
        d.arm()
        self.assertFalse(d.on())
        d.turn_over(spoke=True)
        self.assertTrue(d.on())
        with patch.object(d.time, "monotonic", lambda t=d.time.monotonic() + d.SILENT_END["page"] + 1: t):
            self.assertFalse(d.on())
        self.assertFalse(d.on())

    def test_own_window_is_told_once(self):
        import os
        d.arm()
        d.turn_over(True)
        self.addCleanup(d.stop)
        with patch.object(d, "_where", lambda: ("python.exe", "FRIDAY", os.getpid())), patch.object(d, "_write", side_effect=AssertionError):
            self.assertIn("bir kez tıkla", d.hear("merhaba"))
            self.assertEqual(d.hear("merhaba"), "")

    def test_what_was_copied_is_put_back(self):
        from actions import computer_control as cc
        board = ["eski kopya"]
        clip = types.SimpleNamespace(paste=lambda: board[-1], copy=board.append)
        keys = []
        with patch.object(cc, "pyperclip", clip), patch.object(cc, "_PYPERCLIP", True), patch.object(cc, "_require_pyperclip", lambda: True), \
                patch.object(cc, "_require_pyautogui", lambda: None), patch.object(cc, "pyautogui", types.SimpleNamespace(hotkey=lambda *k: keys.append(k))):
            d._write("çğış")
        self.assertEqual((board, keys[0][-1]), (["eski kopya", "çğış", "eski kopya"], "v"))


if __name__ == "__main__":
    unittest.main()
