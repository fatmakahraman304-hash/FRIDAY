"""The Holo Masa's 3D picture: web/holo in a window of its own, closed to everything but its files and the model it is given.

The page has no bridge to Python. FRIDAY calls window.holo; the page answers with console lines that begin "HOLO:". Qt thread only.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from PyQt6.QtCore import QTimer, QUrl, pyqtSignal
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from gui.theme import C

HOLO_ROOT = Path(__file__).resolve().parent.parent / "web" / "holo"
PAGE = frozenset(HOLO_ROOT / n for n in ("index.html", "holo.css", "three.bundle.js", "build.js", "holo.js"))
EVENTS = frozenset({"ready", "broken", "added", "state", "ask", "file", "shelf", "own", "other", "note", "change", "undo", "adjust", "save", "packed", "find_parts", "name_parts", "again", "dress", "engines", "engine", "page", "guide", "inside", "outside", "thumb", "shot", "error"})


def available() -> bool:
    try:
        from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
    except ImportError:
        return False
    return True


class HoloStage(QWidget):
    said = pyqtSignal(str, dict)                       # what the page says

    def __init__(self, parent=None):
        super().__init__(parent)
        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        self._files: set[Path] = set()                  # the user's files the page may read: those put on the table
        self.live, self.state, self._wait, self._token, self._done = False, {}, [], 0, {}
        self._frame_busy = False
        stage = self

        class Resources(QWebEngineUrlRequestInterceptor):
            def interceptRequest(self, request):
                request.block(not stage.allowed(request.requestUrl()))

        class Page(QWebEnginePage):
            def acceptNavigationRequest(self, url, kind, main_frame):
                return main_frame and url.isLocalFile() and Path(url.toLocalFile()).resolve() == HOLO_ROOT / "index.html"

            def chooseFiles(self, mode, old_files, accepted_types):
                return []

            def createWindow(self, kind):
                return None

            def javaScriptConsoleMessage(self, level, message, line, source):
                stage._heard(level, message, line)
        self.profile = QWebEngineProfile(self)
        self.interceptor = Resources(self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.view = QWebEngineView(self)
        page = Page(self.profile, self.view)
        page.setBackgroundColor(page.backgroundColor().fromString(C.BG))
        A = QWebEngineSettings.WebAttribute
        page.settings().setAttribute(A.LocalContentCanAccessFileUrls, True)       # the interceptor decides which
        for off in (A.LocalContentCanAccessRemoteUrls, A.JavascriptCanOpenWindows, A.LocalStorageEnabled, A.ScreenCaptureEnabled):
            page.settings().setAttribute(off, False)
        page.featurePermissionRequested.connect(lambda origin, feature: page.setFeaturePermission(origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser))
        self.view.setPage(page)
        self.view.renderProcessTerminated.connect(self._fell)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.view.load(QUrl.fromLocalFile(str(HOLO_ROOT / "index.html")))
        self.profile.setParent(None)                    # the profile must outlive the page (as in gui/earth_panel.py)
        self.destroyed.connect(page.deleteLater)
        self.destroyed.connect(self.profile.deleteLater)
        self._falls = 0

    def allowed(self, url: QUrl) -> bool:
        if url.scheme() in ("data", "blob"):
            return True
        if not url.isLocalFile():
            return False
        path = Path(url.toLocalFile()).resolve()
        return path in PAGE or path in self._files

    # ── the page speaks ──
    def _heard(self, level, message: str, line: int) -> None:
        if not message.startswith("HOLO:"):
            if getattr(level, "value", 0) == 2:
                print(f"[Holo Masa] sayfa {line}: {message[:300]}")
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
        if name == "ready":
            self.live = True
            self.recolour()
            waiting, self._wait = self._wait, []
            for call, args in waiting:
                self._js(call, *args)
        elif name in ("added", "packed"):
            done = self._done.pop(words.get("token"), None)
            if done:
                done(words)
        # out of the page's own call before anything opens a dialog
        QTimer.singleShot(0, lambda: self.said.emit(name, words))

    def _fell(self, *_):
        """The page's process died (a driver, memory): it is loaded again, the table is empty."""
        self.live, self.state = False, {}
        for done in list(self._done.values()):
            done({"error": "3D görüntü çöktü; masa yeniden açılıyor."})
        self._done.clear()
        self._falls += 1
        if self._falls <= 3:
            QTimer.singleShot(400, self.view.reload)
        else:
            self.said.emit("broken", {"text": "3D görüntü üst üste çöktü."})

    # ── FRIDAY speaks ──
    def _js(self, call: str, *args, back=None) -> None:
        if not self.live:
            if call not in ("hands", "frame"):
                self._wait.append((call, args))
            return
        code = f"window.holo.{call}({','.join(json.dumps(a) for a in args)})"
        page = self.view.page()
        page.runJavaScript(code, back) if back else page.runJavaScript(code)

    def command(self, order: dict, back) -> None:
        """back(result) is called with the page's answer; at once when the page is not there yet."""
        if not self.live:
            back({"ok": False, "error": "Holo Masa daha açılıyor; bir saniye sonra yeniden dene."})
            return
        self._js("cmd", order, back=lambda r: back(r if isinstance(r, dict) else {"ok": False, "error": "Masa yanıt vermedi."}))

    def put(self, thing: dict, done=None) -> None:
        self._token += 1
        d = {k: v for k, v in thing.items() if k not in ("file", "others", "n", "look_again", "did", "name_parts", "src", "space", "show", "open")}
        d["again"] = bool(thing.get("src"))
        if thing.get("file"):
            path = Path(thing["file"]).resolve()
            self._files.add(path)
            d["url"] = QUrl.fromLocalFile(str(path)).toString(QUrl.ComponentFormattingOption.FullyEncoded)
        if done:
            self._done[self._token] = done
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

    def shelf(self, ready: list[dict], own: list[dict]) -> None:
        rows = []
        for r in own:
            img = ""
            if r.get("thumb"):
                path = Path(r["thumb"]).resolve()
                self._files.add(path)
                img = QUrl.fromLocalFile(str(path)).toString(QUrl.ComponentFormattingOption.FullyEncoded)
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
