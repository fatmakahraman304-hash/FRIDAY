"""The Holo Masa's 3D picture (web/holo): the page lives in a process of its own (gui/holo_page.py), closed to everything but its
files and the models it is given. When a way of drawing brings it down (gui/globe_view.py, WAYS) the next one takes over, the way
that held is remembered, and what stood on the table is put there again.

The page has no bridge to Python. FRIDAY calls window.holo; the page answers with console lines that begin "HOLO:". Qt thread only.
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QTimer, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QKeySequence

from gui.globe_view import WAYS, GlobeView
from gui.theme import C

EVENTS = frozenset({"ready", "broken", "added", "state", "ask", "file", "shelf", "own", "other", "note", "change", "undo", "adjust", "save", "packed", "find_parts", "name_parts", "again", "dress", "engines", "engine", "page", "guide", "inside", "outside", "thumb", "shot", "error", "tested", "mark", "to_mark", "produce"})
FELL = "3D görüntü çöktü; masa yeniden açılıyor."
_EDITING = (Qt.Key.Key_A, Qt.Key.Key_C, Qt.Key.Key_V, Qt.Key.Key_X, Qt.Key.Key_Y, Qt.Key.Key_Z)


def _log(line: str) -> None:
    import logging
    logging.getLogger("friday.holo").warning(line)


class HoloStage(GlobeView):
    PAGE = "gui.holo_page"
    said = pyqtSignal(str, dict)                       # what the page says

    def __init__(self, parent=None, first: bool = False):
        """first: the user asked to try again, so from the first way on."""
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.live, self.state, self._wait, self._token, self._done = False, {}, [], 0, {}
        self._frame_busy = False
        self._files: set[Path] = set()                  # the user's files the page may read: those put on the table
        self._coming: dict[int, dict] = {}              # what is being put on the table: {token: {"thing", "done", "tries"}}
        self._stands: dict | None = None                # what was put there last and stood
        self._fell_at, self._tries, self._asleep = 0.0, 0, False
        from memory.config_manager import get_holo_way
        self._way = 0 if first else min(get_holo_way(), len(WAYS) - 1)
        self._again = QTimer(self)                     # the next way, a moment after one has ended
        self._again.setSingleShot(True)
        self._again.timeout.connect(self._start_again)
        self.died.connect(self._fell)
        self.missing.connect(lambda: self.said.emit("broken", {"text": "PyQt6-WebEngine kurulu değil"}))
        self.start(WAYS[self._way])

    # ── the page's life ──
    def _forget(self):
        asked = list(self._asked.values())
        super()._forget()
        self.live = self._frame_busy = False
        for then in asked:                              # whoever waits for an answer is not left waiting
            then(None)

    def _fell(self, why: str = "") -> None:
        """The page's process ended (a driver, memory): the next way draws it, and the table is laid again."""
        now, before = time.monotonic(), self._fell_at
        self._fell_at, self.state = now, {}
        _log(f"HOLO MASA: “{WAYS[self._way]}” yolu bitti: {why}")
        for done in list(self._done.values()):
            done({"error": FELL})
        self._done.clear()
        self._lay_again()
        self._tries = self._tries + 1 if now - before < 1800 else 1
        if self._way + 1 < len(WAYS):
            self._way += 1
        elif self._tries > len(WAYS):                   # the last way gets a second chance
            self.said.emit("broken", {"text": why})
            return
        from memory.config_manager import save_holo_way
        save_holo_way(self._way)
        self._again.start(400)

    def stop(self):
        self._again.stop()                              # closed right after a crash: it must not come back unseen
        super().stop()

    def _start_again(self):
        if not self.running() and not self._asleep:
            self.start(WAYS[self._way])

    def _lay_again(self) -> None:
        """What stood on the table and what was on its way wait for the page to come back."""
        self._wait = [w for w in self._wait if w[0] not in ("add", "others", "pack")]
        coming, self._coming = list(self._coming.values()), {}
        if self._stands and not any(c["thing"] is self._stands for c in coming):
            coming.insert(0, {"thing": self._stands, "done": None, "tries": 1})
        for c in coming:
            if c["tries"] < len(WAYS):
                self._put(c["thing"], c["done"], c["tries"] + 1)
            elif c["done"]:                             # no way could show it: it is the model itself
                c["done"]({"error": "Bu model 3D görüntüyü çökertti; masaya konmadı."})

    def rest(self) -> None:
        """Not on the screen and the card is wanted elsewhere: the page's process goes, and comes back when the table is opened."""
        if self.isVisible() or not self.running() or self._coming or self._done:
            return
        self._asleep = True
        self.stop()
        self._lay_again()

    def showEvent(self, event):
        super().showEvent(event)
        if self._asleep:
            self._asleep = False
            self._start_again()

    def _own_word(self, value: dict) -> None:
        if "console" in value:
            self._heard_page(value["console"], value.get("line"))
        elif "pressed" in value:
            self.window().activateWindow()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        elif "dropped" in value:
            self.said.emit("dropped", {"path": str(value["dropped"])})

    # ── the keyboard: FRIDAY has it, the page gets the keys ──
    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            ctrl = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
            if not ctrl or event.text().isprintable() and event.text() or event.key() in _EDITING:
                event.accept()
                return True
        return super().event(event)

    def focusNextPrevChild(self, _next):
        return False                                    # Tab goes to the page

    def _key(self, down, event):
        if down and event.matches(QKeySequence.StandardKey.Paste):
            self.runJavaScript(f"document.execCommand('insertText',false,{json.dumps(QGuiApplication.clipboard().text()[:20000])})")
        elif self._proc is not None:
            self._proc.send(key=[down, event.key(), event.modifiers().value, event.text(), event.isAutoRepeat()])
        event.accept()

    def keyPressEvent(self, event):
        self._key(True, event)

    def keyReleaseEvent(self, event):
        self._key(False, event)

    def _focus(self, on):
        if self._proc is not None:
            self._proc.send(focus=on)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._focus(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._focus(False)

    def mousePressEvent(self, event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    # ── the page speaks ──
    def _heard_page(self, message: str, line) -> None:
        if not message.startswith("HOLO:"):
            _log(f"HOLO MASA: sayfa {line}: {message[:300]}")
            return
        try:
            words = json.loads(message[5:])
            name = words.pop("ev")
        except (ValueError, KeyError, AttributeError):
            return
        if name not in EVENTS:
            return
        if isinstance(words.get("state"), dict):
            self.state = words["state"]
        if name == "broken":                            # it could not draw at all: this way does not hold here
            self.stop()
            self._fell(str(words.get("text", "")))
            return
        if name == "ready":
            self.live = True
            if self.way != "card":
                self._js("light")
            self.recolour()
            self.active(self.isVisible())
            waiting, self._wait = self._wait, []
            for call, args in waiting:
                self._js(call, *args)
        elif name == "added":
            come = self._coming.pop(words.get("token"), None)
            if come and not words.get("error"):
                self._stands = come["thing"]
            if come and come["done"]:
                come["done"](words)
        elif name in ("packed", "tested"):
            done = self._done.pop(words.get("token"), None)
            if done:
                done(words)
        if name == "state" and not self.state.get("items") and not self._coming:
            self._stands = None
        # out of the page's own call before anything opens a dialog
        QTimer.singleShot(0, lambda: self.said.emit(name, words))

    # ── FRIDAY speaks ──
    def _js(self, call: str, *args, back=None) -> None:
        if not self.live:
            if call not in ("hands", "frame"):
                self._wait.append((call, args))
            return
        self.runJavaScript(f"window.holo.{call}({','.join(json.dumps(a) for a in args)})", back)

    def command(self, order: dict, back) -> None:
        """back(result) is called with the page's answer; at once when the page is not there yet."""
        if not self.live:
            back({"ok": False, "error": "Holo Masa daha açılıyor; bir saniye sonra yeniden dene."})
            return
        self._js("cmd", order, back=lambda r: back(r if isinstance(r, dict) else {"ok": False, "error": "Masa yanıt vermedi."}))

    def _read(self, file) -> str:
        """The address of a file the page may now read."""
        path = Path(file).resolve()
        self._files.add(path)
        if self._proc is not None:
            self._proc.send(allow=str(path))
        return QUrl.fromLocalFile(str(path)).toString(QUrl.ComponentFormattingOption.FullyEncoded)

    def start(self, way="card"):
        super().start(way)
        for path in self._files:
            self._proc.send(allow=str(path))

    def put(self, thing: dict, done=None) -> None:
        """done(what the page says) when it stands there."""
        self._put(thing, done, 1)

    def _put(self, thing: dict, done, tries: int) -> None:
        self._token += 1
        d = {k: v for k, v in thing.items() if k not in ("file", "others", "n", "look_again", "did", "name_parts", "src", "space", "show", "open")}
        d["again"] = bool(thing.get("src"))
        if thing.get("file"):
            d["url"] = self._read(thing["file"])
        self._coming[self._token] = {"thing": thing, "done": done, "tries": tries}
        self._js("add", d, self._token)
        if "others" in thing:
            self._js("others", thing["others"])
        else:
            self._js("others", [])

    def pack(self, kind: str, done) -> None:
        """done(bytes or None, error): the thing on the table as a file. It comes in pieces; one long string would hold the page up."""
        if not self.live:
            done(None, "Holo Masa daha açılıyor.")
            return
        self._token += 1
        got: list[str] = []

        def packed(said):
            if said.get("error"):
                done(None, said["error"])
                return
            whole = int(said.get("n") or 0)

            def piece(text):
                if not isinstance(text, str) or not text:
                    done(None, "Dosya yarım kaldı.")
                    return
                got.append(text)
                have = sum(map(len, got))
                if have >= whole:
                    done(base64.b64decode("".join(got)), "")
                else:
                    self._js("piece", have, 4_000_000, back=piece)
            self._js("piece", 0, 4_000_000, back=piece)
        self._done[self._token] = packed
        self._js("pack", kind, self._token)

    def test(self, order: dict, done) -> None:
        """done({"text"} or {"error"}): a trial of the thing on the table (web/holo/forge.js); some seconds."""
        if not self.live:
            done({"error": "Holo Masa daha açılıyor; bir saniye sonra yeniden dene."})
            return
        self._token += 1
        self._done[self._token] = done
        self._js("test", order, self._token)

    def marks(self, rows: list[dict]) -> None:
        self._js("marks", rows)

    def shelf(self, ready: list[dict], own: list[dict]) -> None:
        rows = []
        for r in own:
            img = ""
            if r.get("thumb"):
                img = self._read(r["thumb"])
            rows.append({"key": r["key"], "title": r["title"], "img": img})
        self._js("shelf", {"ready": ready, "own": rows})

    def engines(self, sheet: dict) -> None:
        self._js("engines", sheet)

    def guide(self, guide: dict | None, others: list[dict], show: bool = False) -> None:
        self._js("guide", guide, others, show)

    def say(self, text: str) -> None:
        self._js("say", text)

    def work(self, text: str) -> None:
        self._js("work", text)

    def note(self, text: str, locked: bool = False) -> None:
        self._js("note", text, locked)

    def active(self, on: bool) -> None:
        self._js("active", bool(on))

    def recolour(self) -> None:
        self._js("paint", {"bg": C.BG, "panel": C.PANEL, "panel2": C.PANEL2, "line": C.BORDER, "pri": C.PRI, "dim": C.TEXT_DIM, "text": C.TEXT, "ok": C.GREEN, "red": C.RED})

    def hands(self, found: list[dict]) -> None:
        self._js("hands", [{"id": h["id"], "pinch": bool(h["pinch"]), "down": bool(h["down"]), "pointer": [round(float(x), 4) for x in h["pointer"]],
                            "points": [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in h["points"]]} for h in found])

    def frame(self, jpeg: bytes | None) -> None:
        """The camera's picture behind the model; one at a time, so that a slow page never piles them up."""
        if not self.live or self._frame_busy and jpeg:
            return
        self._frame_busy = bool(jpeg)
        self._js("frame", "data:image/jpeg;base64," + base64.b64encode(jpeg).decode() if jpeg else None, back=self._framed)

    def _framed(self, *_):
        self._frame_busy = False
