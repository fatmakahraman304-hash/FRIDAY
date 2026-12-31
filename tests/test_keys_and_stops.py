"""What is said in a fright stops everything, and a key that is reported as pressed was pressed (31.12.2026)."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import hold, reflex, screenact, skydive

ROOT = Path(__file__).resolve().parents[1]


class Keys(unittest.TestCase):
    def setUp(self):
        self.sent = sent = []
        fake = SimpleNamespace(press=sent.append, hotkey=lambda *k: sent.append("+".join(k)), keyDown=sent.append, keyUp=lambda _k: None,
                               isValidKey=lambda k: len(k) == 1 or k in {"ctrl", "shift", "alt", "tab", "enter", "esc", "add", "subtract", "winleft", "pageup", "command"})
        for p in (mock.patch.object(screenact, "pyautogui", fake), mock.patch.object(screenact, "available", lambda: (True, "")),
                  mock.patch.object(screenact, "_self_has_keyboard", lambda: False), mock.patch.object(screenact, "AFTER_KEY_S", 0), mock.patch.object(screenact, "_OS", "windows")):
            p.start()
            self.addCleanup(p.stop)

    def test_the_plus_sign_is_a_key_too(self):
        for said, want in {"ctrl++": "ctrl+add", "ctrl + +": "ctrl+add", "ctrl+-": "ctrl+subtract", "ctrl+shift++": "ctrl+shift+add", "ctrl+plus": "ctrl+add", "+": "+", "-": "-", "ctrl+shift+n": "ctrl+shift+n",
                           "alt tab": "alt+tab", "Win+D": "winleft+d", "PgUp": "pageup"}.items():
            with self.subTest(said):
                self.sent.clear()
                self.assertTrue(screenact.press(said).ok)
                self.assertEqual(self.sent, [want])

    def test_a_key_nobody_has_is_not_pressed_and_not_reported(self):
        for act in (screenact.press("ctrl+kaydet"), screenact.press("arrowupp"), screenact.hold_key("zipla", 0.05)):
            self.assertFalse(act.ok)
        self.assertEqual(self.sent, [])

    def test_the_computer_control_tool_says_so_too(self):
        from actions import computer_control as cc
        with mock.patch.object(cc, "pyautogui", screenact.pyautogui), mock.patch.object(cc, "_require_pyautogui", lambda: None):
            cc._hotkey(*screenact.split_keys("ctrl++"))
            cc._press("escape")
            self.assertEqual(self.sent, ["ctrl+add", "esc"])
            with self.assertRaisesRegex(ValueError, "tuş yok"):
                cc._press("bosluktusu")

    def test_a_game_may_be_given_the_plus(self):
        self.assertEqual(reflex.keys_of("+"), ["+"])
        self.assertEqual(reflex.keys_of("w+space"), ["w", "space"])

    def test_a_code_editor_is_no_guarded_game(self):
        for app, guarded in {"Code.exe": False, "Codex": False, "codeblocks": False, "cod.exe": True, "codhq": True, "cs2": True, "VALORANT-Win64": True}.items():
            with self.subTest(app):
                self.assertEqual(bool(reflex.GUARDED.match(app)), guarded)


class Orders(unittest.TestCase):
    def test_plain_orders_need_no_model(self):
        press = lambda k, n=1: [{"action": "press", "keys": k}] * n                                                        # noqa: E731
        for said, want in {"enter'a bas": press("enter"), "Enter tuşuna bas": press("enter"), "escape'e bas": press("esc"), "iki kere tab'a bas": press("tab", 2), "f5'e bas": press("f5"),
                           "bir önceki sekmeye geç": press("ctrl+shift+tab"), "sonraki sekmeye geç": press("ctrl+tab"), "ikinci sekmeye geç": press("ctrl+2"), "yeni sekme aç": press("ctrl+t"),
                           "sayfanın en altına in": press("ctrl+end"), "YouTube'a git": [{"action": "go_url", "text": "https://www.youtube.com"}], "Gmail'e gir": [{"action": "go_url", "text": "https://mail.google.com"}],
                           "eve git": [], "kapıya bas": [], "bu sekmeye geç": [], "sonraki slayta geç": []}.items():
            with self.subTest(said):
                self.assertEqual(skydive.quick(said), want)

    def test_stop_said_again_and_again(self):
        for said in ("dur", "dur dur dur", "Dur! Dur!", "bekle biraz", "yok dur"):
            with self.subTest(said):
                self.assertEqual(skydive.order(said), "stop")
        for said in ("durma", "duruma bak", "bekleme odası çiz"):
            with self.subTest(said):
                self.assertEqual(skydive.order(said), "")


class Emergency(unittest.TestCase):
    def test_however_it_is_said(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(hold, "_path", lambda: Path(d) / "hold.json"), mock.patch.object(hold, "_state", None):
            for said in ("acil dur acil dur", "dur dur acil dur", "Friday acil dur! Acil dur!", "hepsini durdur", "her şeyi durdur", "her şeyi kes", "ACİL DUR"):
                with self.subTest(said):
                    hold._set(False)
                    self.assertEqual(hold.hear(said), "held")
                    self.assertTrue(hold.on())
                    self.assertEqual(hold.hear("çalışmaya devam et"), "released")
            for said in ("acil durum ne demek", "her şeyi durdurma", "acil dur düğmesi nerede", "müziği durdur"):
                with self.subTest(said):
                    self.assertEqual(hold.hear(said), "")


class FromThePhone(unittest.TestCase):
    def box(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for p in (mock.patch.object(hold, "_path", lambda: Path(d.name) / "hold.json"), mock.patch.object(hold, "_state", None)):
            p.start()
            self.addCleanup(p.stop)

    @unittest.skipUnless(shutil.which("node"), "node yok")
    def test_the_same_words_as_here(self):
        """The page hears the stop itself; it was left to the phone's model before."""
        said = ["acil dur", "Acil dur!", "acil dur acil dur", "dur dur acil dur", "Friday acil dur", "hepsini durdur", "her şeyi durdur", "her şeyi kes", "çalışmaya devam et", "tamam çalışmaya devam et", "kilidi kaldır",
                "acil durum ne demek", "her şeyi durdurma", "müziği durdur", "dur", "devam et", "acil dur düğmesi nerede", ""]
        r = subprocess.run([shutil.which("node"), str(ROOT / "tests/js/source_cli.js")], input=json.dumps({"hold": said}).encode(), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        here = ["on" if hold._said(s, hold.ON) else "off" if hold._said(s, hold.OFF) else "" for s in said]
        self.assertEqual(json.loads(r.stdout)["hold"], here)
        self.assertEqual(here[:11], ["on"] * 8 + ["off"] * 3)
        self.assertEqual(set(here[11:]), {""})

    def test_it_stops_the_laptop_and_only_his_own_words_end_it(self):
        from core import phone_panel, sync_hub
        self.box()
        lines, answers = [], []
        with mock.patch.object(hold, "_show", lines.append), mock.patch.object(sync_hub, "_reply_locked", lambda _c, t: answers.append(t)):
            got = phone_panel.handle("hold", {"on": True})
            self.assertTrue(got["ok"] and hold.on())
            self.assertIn("Laptopta her şey durdu", got["got"]["words"])
            self.assertIn("NOT EXECUTED", hold.refuse("send_message", {"action": "send"}))
            with mock.patch.dict(sync_hub._state, {"inject": None}), mock.patch.object(sync_hub, "_ensure_pending_locked"), mock.patch.object(sync_hub, "_set_reply_locked"):
                sync_hub._run_command("c1", "çalışmaya devam et", "Telefon")            # a model's command cannot open it again
            self.assertTrue(hold.on())
            self.assertFalse(phone_panel.handle("hold", {})["got"]["held"])               # the page's own line can
            self.assertFalse(hold.on())
            sync_hub._run_command("c2", "acil dur", "Telefon")                            # passed on by the phone's model: the stop counts
            self.assertTrue(hold.on())
        self.assertEqual(len(lines), 3)
        self.assertIn("Laptopta her şey durdu", answers[-1])


if __name__ == "__main__":
    unittest.main()
