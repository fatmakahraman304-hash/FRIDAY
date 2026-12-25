"""The coding hologram and the click effects."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget

from core import friday_agent as ja


class Scripted:
    name = "test"

    def __init__(self, turns):
        self.turns = list(turns)

    def turn(self, history):
        return self.turns.pop(0)


def call(name, **args):
    return {"id": "c0", "name": name, "args": args}


class Events(unittest.TestCase):
    def test_agent_narrates_its_work(self):
        seen = []
        ja.add_listener(seen.append)
        self.addCleanup(ja.remove_listener, seen.append)
        py = Path(sys.executable).name if " " not in sys.executable else "python"
        with tempfile.TemporaryDirectory() as d:
            brain = Scripted([
                ("", [call("plan", steps=["yaz", "test et"])], None),
                ("", [call("write_file", path="app.py", content="print('ok')\n")], None),
                ("", [call("run", command=f"{py} app.py")], None),
                ("", [call("review_changes")], None),
                ("", [call("finish", summary="bitti")], None),
            ])
            ja.run(Path(d), "yaz", log=lambda m: None, brain_list=[brain])
        kinds = [e["type"] for e in seen]
        self.assertEqual(kinds[0], "start")
        self.assertEqual(seen[0]["module"], Path(d).name)
        for k in ("plan", "write", "run", "run_result", "finish"):
            self.assertIn(k, kinds)
        write = next(e for e in seen if e["type"] == "write")
        self.assertEqual((write["path"], write["content"]), ("app.py", "print('ok')\n"))
        self.assertEqual(next(e for e in seen if e["type"] == "run_result")["code"], 0)

    def test_failure_is_announced_and_a_bad_listener_is_ignored(self):
        seen = []

        def broken(_e):
            raise RuntimeError("audience fell over")
        for fn in (broken, seen.append):
            ja.add_listener(fn)
            self.addCleanup(ja.remove_listener, fn)
        with tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
            ja.run(Path(d), "x", log=lambda m: None, brain_list=[Scripted([("a", [], None), ("b", [], None)])])
        self.assertEqual([e["type"] for e in seen], ["start", "step", "step", "fail"])


class Hologram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["friday-tests"])

    def pump(self, seconds=0.1):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def setUp(self):
        from gui.code_holo import CodeHolo
        self.host = QWidget()
        self.host.resize(1000, 640)
        self.host.show()
        self.holo = CodeHolo(self.host)
        self.addCleanup(self.host.deleteLater)

    def test_a_job_seen_from_start_to_finish(self):
        h = self.holo
        self.assertFalse(h.isVisible())
        h.on_event({"type": "start", "module": "yalan-haber"})
        self.assertTrue(h.isVisible())
        self.assertGreater(h.width(), 600)
        for f in ("a.ts", "b.ts"):
            h.on_event({"type": "write", "path": f, "content": "const x = 1;\n" * 40, "line": 1})
        h.on_event({"type": "run", "command": "npx tsc"})
        h.on_event({"type": "run_result", "command": "npx tsc", "code": 0})
        self.assertEqual(h.state["files"], ["a.ts", "b.ts"])
        self.assertEqual(h.state["done"], {"a.ts"})
        self.assertLess(h._typed, len(h.state["content"]))     # still typing
        self.pump(0.3)
        self.assertGreater(h._typed, 0)
        self.assertFalse(h.grab().isNull())                     # paints without error
        h.on_event({"type": "finish"})
        self.assertEqual(h.state["phase"], "done")
        self.assertTrue(h._hide_timer.isActive())
        self.assertIn("✓ modül hazır", h.state["term"])
        self.assertFalse(h.grab().isNull())

    def test_click_hides_until_the_next_job(self):
        h = self.holo
        h.on_event({"type": "start", "module": "m"})
        from PyQt6.QtTest import QTest
        QTest.mouseClick(h, Qt.MouseButton.LeftButton)
        self.assertFalse(h.isVisible())
        h.on_event({"type": "write", "path": "x.py", "content": "x"})
        self.assertFalse(h.isVisible())
        h.on_event({"type": "start", "module": "m2"})
        self.assertTrue(h.isVisible())

    def test_edit_continues_from_the_changed_line(self):
        h = self.holo
        h.on_event({"type": "start", "module": "m"})
        text = "".join(f"line {i}\n" for i in range(1, 40))
        h.on_event({"type": "write", "path": "x.py", "content": text, "line": 1})
        h.on_event({"type": "write", "path": "x.py", "content": text, "line": 20, "edit": True})
        self.assertEqual(h._typed, float(text.index("line 20")))

    def test_progress_and_highlighting(self):
        from gui.code_holo import progress, tokens
        self.assertEqual(progress({"phase": "done"}), 100)
        self.assertEqual(progress({"plan": ["[x] a", "[x] b", "c", "d"]}), 50)
        self.assertLess(progress({"files": ["a"], "step": 2}), 50)
        self.assertLessEqual(progress({"files": list("abcdefghij"), "step": 90}), 95)
        colours = dict(tokens("const s = 'merhaba'; // not"))
        from gui.theme import C
        self.assertEqual(colours["const"], C.ACC)
        self.assertEqual(colours["'merhaba'"], C.GREEN)
        self.assertEqual(colours["// not"], C.TEXT_DIM)


class ClickEffects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["friday-tests"])

    def test_every_button_pulses_and_still_clicks(self):
        from gui import click_fx
        fx = click_fx.install(self.app)
        self.assertIs(click_fx.install(self.app), fx)            # once per process
        win = QWidget()
        win.resize(300, 200)
        button = QPushButton("Tamam", win)
        button.move(100, 80)
        clicked = []
        button.clicked.connect(lambda: clicked.append(1))
        win.show()
        self.addCleanup(win.deleteLater)
        self.app.processEvents()                                 # the window comes to the front
        before = fx.pulses
        from PyQt6.QtTest import QTest
        click = lambda: QTest.mouseClick(win.windowHandle(), Qt.MouseButton.LeftButton, pos=button.geometry().center())
        click()                                                  # through the window, as a real mouse does
        self.assertEqual(clicked, [1])
        self.assertEqual(fx.pulses, before + 1)
        pulses = [c for c in win.findChildren(click_fx.Pulse)]
        self.assertTrue(pulses)
        self.assertTrue(pulses[0].testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        button.setEnabled(False)
        click()
        self.assertEqual(fx.pulses, before + 1)                   # disabled: no effect

    def test_reveal_over_an_opened_page(self):
        from gui import click_fx
        page = QWidget()
        page.resize(500, 300)
        page.show()
        self.addCleanup(page.deleteLater)
        click_fx.reveal(page)
        self.assertEqual(len(page.findChildren(click_fx.Reveal)), 1)
        click_fx.reveal(None)


class WebEffects(unittest.TestCase):
    def test_phone_has_the_pulse(self):
        root = Path(__file__).resolve().parent.parent
        stark = (root / "web" / "stark.js").read_text(encoding="utf-8")
        self.assertIn("stark-pulse", stark)
        self.assertIn("{passive:true}", stark)
        self.assertEqual(stark, (root / "dashboard" / "static" / "stark.js").read_text(encoding="utf-8"))
        css = (root / "web" / "friday-theme.css").read_text(encoding="utf-8")
        self.assertIn("@keyframes stark-ring", css)
        self.assertIn("prefers-reduced-motion", css)


if __name__ == "__main__":
    unittest.main()
