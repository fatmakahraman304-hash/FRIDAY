"""This computer's end of the direct line to the owner's phone, in a process of its own.

    python -m gui.line_page          words in on stdin, words out on stdout: one JSON object a line (core/phone_line.py)

The line is a WebRTC data channel, encrypted end to end, made by the browser that comes with FRIDAY; there is no server and no account
in between. The two ends find each other through the private shared memory. The screen is looked at and touched here, so that neither
its pictures nor the finger wait for FRIDAY's own threads; everything else the phone asks for goes to FRIDAY. Ends when FRIDAY does."""
from __future__ import annotations

import base64
import json
import os
import struct
import sys
import threading
import time
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PEER = Path(__file__).resolve().with_name("line_peer.html")
ICE = [{"urls": ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]}]
PIECE = 48 * 1024                                     # of a picture or a file; every browser takes a message of this size
FASTEST = 0.07                                        # seconds between two pictures


class Screen(threading.Thread):
    """Sends pictures while the phone watches: the next one only when the last has arrived, and only when something changed."""

    def __init__(self, send, ask: dict):
        super().__init__(daemon=True, name="line-screen")
        self._send, self._ask, self.over, self.arrived = send, ask, threading.Event(), threading.Event()

    def run(self) -> None:
        from core.phone_screen import Eye
        try:
            eye = Eye(int(self._ask.get("screen") or 0), int(self._ask.get("width") or 1280), int(self._ask.get("quality") or 58))
        except Exception as exc:                      # noqa: BLE001 - told on the phone
            self._send({"push": "screen", "error": f"Ekran görülemiyor: {str(exc)[:160]}"})
            return
        at, wrong = [], 0
        while not self.over.is_set():
            began = time.monotonic()
            try:
                picture, about = eye.look()
                wrong = 0
            except Exception as exc:                  # noqa: BLE001 - a locked screen or a question of Windows: tried again
                wrong += 1
                if wrong == 3:
                    self._send({"push": "screen", "error": f"Ekran şu an görülemiyor (kilitli olabilir): {str(exc)[:120]}"})
                self.over.wait(0.8)
                continue
            if picture:
                self.arrived.clear()
                self._send({"push": "screen", **about}, picture, "image/jpeg")
                self.arrived.wait(3)
            elif about["at"] != at:
                self._send({"push": "pointer", "at": about["at"]})
            at = about["at"]
            self.over.wait(max(0.01, (FASTEST if picture else 0.12) - (time.monotonic() - began)))
        eye.close()


def main() -> int:
    # The phone at home finds this computer by its own address only when the browser does not hide it; the address goes into the
    # private shared memory and nowhere else.
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "") +
                                                " --disable-features=WebRtcHideLocalIpsWithMdns --disable-gpu").strip()
    out, lock = sys.stdout.buffer, threading.Lock()
    sys.stdout = sys.stderr                           # whatever else is printed must not mix with the words

    def tell(**said):
        with lock:
            out.write(json.dumps(said).encode("ascii") + b"\n")
            out.flush()
    # Loaded now, before anybody is on the line. Loaded at the first touch, these held the interpreter for eighteen seconds on a busy Windows
    # (29.12.2026): no picture, no answer to the phone's "are you there", and the line was given up for dead.
    began = time.monotonic()
    from core import phone_screen
    phone_screen.ready()
    if time.monotonic() - began > 3:
        print(f"ekran araçları {time.monotonic() - began:.0f} saniyede yüklendi", file=sys.stderr)
    try:
        from PyQt6.QtCore import QCoreApplication, QObject, Qt, QUrl, pyqtSignal
        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
        from PyQt6.QtWidgets import QApplication
    except ImportError:
        tell(missing=True)
        return 4
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["friday-line"])
    app.setQuitOnLastWindowClosed(False)

    class Hands(QObject):
        """What the threads want done on the page, in the order they wanted it."""
        js = pyqtSignal(str)
        heard = pyqtSignal(dict)

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, _kind, _main):
            return url.scheme() in ("data", "about") or url.host() == "friday.invalid"

        def javaScriptConsoleMessage(self, _level, text, _line, _source):
            if text.startswith("LINE "):
                from_page(json.loads(text[5:]))

    hands, state = Hands(), {"screen": None, "blob": 0}
    room, sending = threading.Event(), threading.Lock()
    room.set()
    work: list = []                                   # touches, one after the other
    more = threading.Condition()

    def send(words: dict, body: bytes | None = None, mime: str = "", path: Path | None = None) -> None:
        """Words, and after them a picture or a file in pieces. From any thread but Qt's."""
        with sending:
            size = len(body) if body is not None else path.stat().st_size if path is not None else 0
            if size:
                state["blob"] = number = state["blob"] % 0xFFFFFFFE + 1
                words = {**words, "blob": {"n": number, "size": size, "mime": mime}}
            hands.js.emit(f"words({json.dumps(json.dumps(words))})")
            if not size:
                return
            source = open(path, "rb") if path is not None else None
            try:
                left, at = size, 0
                while left > 0:
                    if not room.wait(20):
                        return                        # the phone is gone
                    piece = source.read(min(PIECE, left)) if source else body[at:at + PIECE]
                    if not piece:
                        return
                    at, left = at + len(piece), left - len(piece)
                    full = left <= 0 or at // PIECE % 16 == 0
                    if full:
                        room.clear()
                    hands.js.emit(f"bytes('{base64.b64encode(struct.pack('>I', number) + piece).decode()}',{int(full)})")
            finally:
                if source:
                    source.close()

    def stop_screen() -> None:
        if state["screen"] is not None:
            state["screen"].over.set()
            state["screen"].arrived.set()
            state["screen"] = None

    def from_page(m: dict) -> None:                   # on Qt's thread
        if "room" in m:
            room.set()
        elif "eye" in m:
            tell(eye=m["eye"])
        elif "heard" in m:
            try:
                ask = json.loads(m["heard"])
                op, n, args = str(ask.get("op") or ""), ask.get("n"), ask.get("args") or {}
            except (ValueError, AttributeError):
                return
            if op == "screen.got":
                if state["screen"] is not None:
                    state["screen"].arrived.set()
            elif op == "ping":                        # answered here: a busy FRIDAY is not a dead line
                threading.Thread(target=send, args=({"n": n, "ok": True, "got": {}},), daemon=True).start()
            elif op == "screen.stop":
                stop_screen()
            elif op.startswith("screen."):
                with more:
                    work.append((op[7:], n, args))
                    more.notify()
            else:
                tell(ask={"op": op, "n": n, "args": args, "own": ask.get("own") is True})
        else:
            if m.get("state") and m["state"] != "open":
                stop_screen()
                room.set()
            tell(**m)

    def hand() -> None:
        while True:
            with more:
                while not work:
                    more.wait()
                op, n, args = work.pop(0)
            try:
                if op == "watch":
                    stop_screen()
                    got = {"screens": phone_screen.monitors()}
                    state["screen"] = Screen(send, args)
                    state["screen"].start()
                else:
                    got = phone_screen.touch(op, args)
                said = {"n": n, "ok": True, "got": got}
            except Exception as exc:                  # noqa: BLE001 - told on the phone
                said = {"n": n, "ok": False, "why": str(exc)[:200]}
            if n is not None:
                send(said)

    profile = QWebEngineProfile(None)                 # no name: nothing is kept
    page = Page(profile, None)
    page.renderProcessTerminated.connect(lambda how, code: os._exit(70))
    hands.js.connect(page.runJavaScript)

    def hear(said: dict) -> None:
        if "offer" in said:
            room.set()
            page.runJavaScript(f"offer({json.dumps(said['id'])},{json.dumps(said['offer'])},{json.dumps(ICE if said.get('ice', True) else [])})")
        elif "answer" in said:                        # FRIDAY's answer to what the phone asked
            path = said.get("path")
            threading.Thread(target=_guard, args=(send, said["answer"], None, said.get("mime") or "", Path(path) if path else None), daemon=True).start()
        elif "push" in said:                          # FRIDAY has something to say by herself: a job has ended
            threading.Thread(target=_guard, args=(send, said["push"]), daemon=True).start()
        elif "shut" in said:
            stop_screen()
            page.runJavaScript("shut()")

    def _guard(fn, *a):                           # a[0]: the words
        try:
            fn(*a)
        except OSError as exc:
            send({"n": a[0].get("n"), "ok": False, "why": f"Dosya okunamadı: {exc.strerror or exc}"})
    hands.heard.connect(hear)

    def listen():
        for line in sys.stdin.buffer:
            hands.heard.emit(json.loads(line))
        os._exit(0)                                   # FRIDAY closed, or ended

    def ready(ok):
        tell(loaded=bool(ok))
        threading.Thread(target=listen, daemon=True).start()
        threading.Thread(target=hand, daemon=True, name="line-hand").start()
    page.loadFinished.connect(ready)
    page.setHtml(PEER.read_text(encoding="utf-8"), QUrl("https://friday.invalid/"))
    return app.exec()


if __name__ == "__main__":
    os._exit(main())
