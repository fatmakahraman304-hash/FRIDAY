"""Kod Ajanı's editor and terminal for real: the pages are loaded in Qt's browser, keys are typed into them, files on the disk are looked at.

    python tools/verify_kod_editoru.py        prints one line of JSON; exit code 0 when everything was as it should be

A process of its own, because Qt's browser must be told of itself before the first window.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " --disable-gpu"
if hasattr(os, "geteuid") and os.geteuid() == 0:
    os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"           # Chromium refuses its sandbox to root; the pages are our own


def main() -> int:
    from PyQt6.QtCore import QCoreApplication, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["kod-editoru"])
    from code_chat.settings import Settings
    from code_chat.workbench import Bench
    out: dict = {}
    room = Path(tempfile.mkdtemp())
    folder = room / "proje"
    folder.mkdir()
    (folder / "a.py").write_bytes(b"def alan(a, b):\r\n    return a * b\r\n")
    (folder / "b.py").write_text("from a import alan\nprint(alan(6, 7))\n", encoding="utf-8")
    bench = Bench(Settings(room), room)
    heard, told = [], []
    bench.command.connect(heard.append)
    bench.told.connect(told.append)
    bench.resize(900, 700)
    bench.show()

    def until(ready, seconds=40.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            if ready():
                return True
            time.sleep(0.01)
        return False

    def js(page, code):
        box: list = []
        page.ask(code, box.append)
        until(lambda: box, 10)
        return box[0] if box else None

    def keys(page, text="", key=None, how=Qt.KeyboardModifier.NoModifier):
        to = page.view.focusProxy() or page.view
        QTest.keyClicks(to, text) if text else QTest.keyClick(to, key, how)
    ctrl = Qt.KeyboardModifier.ControlModifier
    out["editor"] = until(lambda: bench.editor.ready)
    bench.set_folder(folder)
    bench.open_file("a.py")
    bench.open_file("b.py")
    out["tabs"] = until(lambda: bench.now == "b.py" and len(bench.open) == 2)
    bench.editor.focus()
    until(lambda: False, 0.5)
    js(bench.editor, "ide.focus()")
    keys(bench.editor, "x = 1  # ")
    out["saved_by_itself"] = until(lambda: (folder / "b.py").read_text(encoding="utf-8").startswith("x = 1  # from a"), 10)
    keys(bench.editor, key=Qt.Key.Key_Z, how=ctrl)
    out["undo"] = until(lambda: "x = 1" not in js(bench.editor, "ide.look()")["text"], 5)
    keys(bench.editor, key=Qt.Key.Key_P, how=ctrl)
    out["key_reaches_window"] = until(lambda: "files" in heard, 5)
    bench.jump("definition", "alan", "b.py", 2)
    out["definition"] = until(lambda: bench.now == "a.py", 15)
    (folder / "a.py").write_bytes(b"def alan(a, b):\r\n    return a * b + 0\r\n")
    bench.look_again()
    out["follows_disk"] = until(lambda: "b + 0" in js(bench.editor, "ide.look()")["text"], 5)
    js(bench.editor, "ide.focus()")
    keys(bench.editor, key=Qt.Key.Key_End)
    keys(bench.editor, "  # not")
    out["line_ends_stay"] = until(lambda: b"# not" in (folder / "a.py").read_bytes(), 10) and (folder / "a.py").read_bytes().count(b"\r\n") == 2
    (folder / "bozuk.py").write_text("def (:\n", encoding="utf-8")
    bench.open_file("bozuk.py")
    out["fault_is_marked"] = until(lambda: js(bench.editor, "document.getElementById('faults').textContent") == "1 sorun", 10)
    bench.show_terminal(True)
    out["terminal"] = until(lambda: bench.terminal.ready and bench._terms) and until(lambda: len(js(bench.terminal, "term.look()") or "") > 3, 30)
    t = next(iter(bench._terms.values()))
    t.write(f'"{sys.executable}" b.py\r' if not (os.name == "nt" and bench.terminal) else f'& "{sys.executable}" b.py\r')
    out["terminal_runs"] = until(lambda: "\n42" in (js(bench.terminal, "term.look()") or ""), 40)
    out["said"] = told
    if not out["terminal_runs"]:
        out["screen"] = (js(bench.terminal, "term.look()") or "")[-600:]
    t.write("exit\r")
    out["terminal_ends"] = until(lambda: not bench._terms, 15)
    out["ok"] = all(v for k, v in out.items() if k not in ("said", "screen"))
    print(json.dumps(out, ensure_ascii=False), flush=True)
    bench.shutdown()
    os._exit(0 if out["ok"] else 1)


if __name__ == "__main__":
    main()
