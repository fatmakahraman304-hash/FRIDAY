import types
import unittest
from unittest.mock import patch

from actions import computer_control as cc


class Typing(unittest.TestCase):
    def setUp(self):
        self.calls = []
        fake = types.SimpleNamespace(
            typewrite=lambda t, interval=0: self.calls.append(("typewrite", t)),
            hotkey=lambda *k: self.calls.append(("hotkey", k)),
            press=lambda k: self.calls.append(("press", k)))
        clip = types.SimpleNamespace(copy=lambda t: self.calls.append(("copy", t)))
        self.enterContext(patch.object(cc, "pyautogui", fake, create=True))
        self.enterContext(patch.object(cc, "pyperclip", clip, create=True))
        self.enterContext(patch.object(cc, "_PYPERCLIP", True))
        self.enterContext(patch.object(cc, "_require_pyautogui", lambda: None))
        self.enterContext(patch.object(cc, "_get_os", lambda: "windows"))
        self.enterContext(patch("time.sleep"))

    def test_turkish_text_goes_through_clipboard(self):
        cc._type("Merhaba dünya")
        self.assertIn(("copy", "Merhaba dünya"), self.calls)
        self.assertIn(("hotkey", ("ctrl", "v")), self.calls)
        self.assertFalse(any(c[0] == "typewrite" for c in self.calls))

    def test_ascii_is_typed(self):
        cc._type("hello")
        self.assertEqual(self.calls, [("typewrite", "hello")])

    def test_hotkey_forms(self):
        for raw in ("ctrl+c", "Ctrl + C", "ctrl,c", ["ctrl", "c"], "ctrl c"):
            self.calls.clear()
            cc._computer_control({"action": "hotkey", "keys": raw})
            self.assertEqual(self.calls, [("hotkey", ("ctrl", "c"))], raw)
        self.assertIn("failed", cc._computer_control({"action": "hotkey", "keys": " , "}))      # a lone "+" is the plus key
        # Through the registry a list for this STRING field arrives joined.
        from core.action_loader import coerce_parameters
        self.calls.clear()
        cc._computer_control(coerce_parameters({"action": "hotkey", "keys": ["ctrl", "shift", "esc"]},
                                               cc.TOOL["parameters"]))
        self.assertEqual(self.calls, [("hotkey", ("ctrl", "shift", "esc"))])


if __name__ == "__main__":
    unittest.main()


class CloseApp(unittest.TestCase):
    def matches(self, *names):
        from core.appidentity import Match
        return [Match(pid=i + 10, name=n + ".exe", score=50, is_self=False) for i, n in enumerate(names)]

    def run_close(self, app, confirmed, names):
        closed = []
        with patch.object(cc.appidentity, "_PSUTIL", True), \
             patch.object(cc.appidentity, "running", return_value=self.matches(*names)), \
             patch.object(cc.appidentity, "request_close",
                          side_effect=lambda m: (closed.append(m.label) or True, "")):
            return cc._close_app(app, confirmed_index=confirmed), closed

    def test_tie_asks_first(self):
        out, closed = self.run_close("word", None, ["Word", "WordPad"])
        self.assertIn("which one", out)
        self.assertEqual(closed, [])

    def test_confirmed_answer_closes_the_named_one_not_the_first(self):
        out, closed = self.run_close("WordPad", True, ["Word", "WordPad"])
        self.assertEqual(closed, ["WordPad"])

    def test_confirmed_but_still_ambiguous_asks_again(self):
        out, closed = self.run_close("w", True, ["Word", "WordPad"])
        self.assertIn("which one", out)
        self.assertEqual(closed, [])
