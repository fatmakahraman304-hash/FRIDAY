"""The place of the globe in FRIDAY's window. What stands there is another process's window (gui/globe_page.py): when the
graphics card brings that down, FRIDAY hears `died` and nothing else of her happens. The Holo Masa (gui/holo_stage.py) stands
on the same ground with a page of its own (`PAGE`)."""
from __future__ import annotations

import base64
import collections
import importlib.util
import json
import os
import queue
import subprocess
import threading
import time
import weakref
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QWindow
from PyQt6.QtWidgets import QVBoxLayout, QWidget

ROOT = Path(__file__).resolve().parent.parent
SILENT = 15                 # seconds without an answer: it hangs, and a window inside FRIDAY's that hangs holds her up too
# The ways the globe is drawn, one after the other when a way does not hold (EarthPanel._globe_died):
#   card      with the graphics card
#   software  the card is not asked for anything, neither by the page nor by the window it is shown in (28.12.2026: the window
#             still used it, so on the owner's computer the "software" globe ended like the first one)
#   pictures  as software, and no window of another process in FRIDAY's: the page sends pictures of itself
WAYS = ("card", "software", "pictures")
# QtWebEngine for Windows has no SwiftShader: asked for it, it opened the graphics card without a word (seen by watching
# D3D11CreateDevice, 28.12.2026). WARP is Windows' own drawing without a card, and that it does take.
WITHOUT_THE_CARD = "--disable-gpu --use-gl=angle " + ("--use-angle=d3d11-warp" if os.name == "nt" else "--use-angle=swiftshader --enable-unsafe-swiftshader")


def available() -> bool:
    """Whether PyQt6-WebEngine is there, without loading it into FRIDAY."""
    try:
        return importlib.util.find_spec("PyQt6.QtWebEngineCore") is not None
    except (ImportError, ValueError):
        return False


class _Process:
    """One life of the page's process. The threads only pass words on; `say(kind, value)` is a signal of the widget."""

    def __init__(self, say, way: str = "card", page: str = "gui.globe_page"):
        from core.self_tests import _HIDE, console_python
        env = dict(os.environ)
        if way != "card":
            env["QT_QUICK_BACKEND"] = "software"
            env["QTWEBENGINE_CHROMIUM_FLAGS"] = (env.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " " + WITHOUT_THE_CARD).strip()
        if way == "pictures":
            env["QT_QPA_PLATFORM"] = "offscreen"
        self.proc = subprocess.Popen([console_python(), "-X", "utf8", "-m", page, *(["pictures"] if way == "pictures" else [])], cwd=str(ROOT), env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_HIDE)
        self._say, self._out, self._ended = say, queue.Queue(), False
        self._last, self._hung, self._heard_once = time.monotonic(), False, False
        self._errors: collections.deque = collections.deque(maxlen=12)
        self._err = threading.Thread(target=self._mutter, daemon=True, name="friday-globe-err")
        self._err.start()
        for run in (self._write, self._read, self._bury, self._watch):
            threading.Thread(target=run, daemon=True, name="friday-globe" + run.__name__).start()

    def send(self, **said):
        self._out.put(json.dumps(said).encode("ascii") + b"\n")

    def end(self):
        """Closed on purpose: nobody is told."""
        self._ended = True
        self._out.put(None)
        self._kill()

    def _kill(self):
        """With its helpers: one that lives on keeps the pipe open, and the end would not be heard."""
        import psutil
        try:
            helpers = psutil.Process(self.proc.pid).children(recursive=True)
        except psutil.Error:                                   # it ended by itself
            helpers = []
        self.proc.kill()
        for helper in helpers:
            try:
                helper.kill()
            except psutil.Error:                               # it went with the first
                continue

    def _tell(self, kind, value=None):
        if self._ended:
            return
        try:
            self._say(self, kind, value)
        except RuntimeError:                                   # the widget is gone already
            self.end()

    def _write(self):
        try:
            with self.proc.stdin as to:
                while (line := self._out.get()) is not None:
                    to.write(line)
                    to.flush()
        except (OSError, ValueError):                          # it ended; _read says so
            return

    def _read(self):
        with self.proc.stdout as from_it:
            for line in from_it:
                self._last, self._heard_once = time.monotonic(), True
                try:
                    said = json.loads(line)
                except ValueError:
                    continue                                   # a library's own words
                if isinstance(said, dict) and "picture" in said:
                    said = {"picture": QImage.fromData(base64.b64decode(said["picture"]))}
                if isinstance(said, dict) and "pong" not in said:
                    self._tell("said", said)

    def _bury(self):
        """Hears the end from the process itself, not from its pipe."""
        code = self.proc.wait()
        self._out.put(None)
        self._err.join(2)
        self._tell("died", "cevap vermedi" if self._hung else f"kod {code & 0xFFFFFFFF:#x}" + "".join(" | " + x for x in list(self._errors)[-3:]))

    def _mutter(self):
        with self.proc.stderr as from_it:
            for line in from_it:
                self._errors.append(line.decode("utf-8", "replace").strip()[:200])

    def _watch(self):
        seen = time.monotonic()
        while self.proc.poll() is None:
            self.send(ping=1)
            time.sleep(3)
            now = time.monotonic()
            if now - seen > 8:                                 # the computer slept, not the globe
                self._last = now
            seen = now
            if now - self._last > SILENT + (0 if self._heard_once else 45):
                self._hung = True
                self._kill()


def _end_all(held):
    for process in held:
        process.end()


class GlobeView(QWidget):
    PAGE = "gui.globe_page"
    loadFinished = pyqtSignal(bool)
    died = pyqtSignal(str)
    missing = pyqtSignal()
    _word = pyqtSignal(object, str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._proc = self._box = self._picture = None
        self.way = WAYS[0]
        self.setMouseTracking(True)
        self._asked, self._number, self._holes = {}, 0, []
        self._word.connect(self._heard)
        self._over = QTimer(self)
        self._over.setInterval(120)
        self._over.timeout.connect(self._look_over)
        app = QGuiApplication.instance()
        app.aboutToQuit.connect(self.stop)
        self._held: list = []                                  # the living process, reachable after this object is gone
        # Not on `destroyed`: Python's collector may be clearing that very slot when Qt calls it, which ended the program.
        weakref.finalize(self, _end_all, self._held)

    # as QWebEngineView is asked
    def page(self):
        return self

    def runJavaScript(self, code, then=None):
        if self._proc is None:
            return
        if then is None:
            self._proc.send(js=code)
            return
        self._number += 1
        self._asked[self._number] = then
        self._proc.send(js=code, id=self._number)

    def running(self) -> bool:
        return self._proc is not None

    def start(self, way="card"):
        self.stop()
        self.way = way
        self._proc = _Process(self._word.emit, way, self.PAGE)
        self._held[:] = [self._proc]
        self._sized()

    def stop(self):
        if self._proc is not None:
            self._proc.end()
        self._forget()

    def _forget(self):
        self._proc = None
        self._held.clear()
        self._asked.clear()
        self._holes = []
        self._over.stop()
        self._picture = None
        self.update()
        if self._box is not None:
            self._box.hide()
            self._box.deleteLater()
            self._box = None

    def _heard(self, proc, kind, value):
        if proc is not self._proc:                             # the last words of an earlier one
            return
        if kind == "died":
            self._forget()
            self.died.emit(value)
        elif "window" in value:
            self._take_in(int(value["window"]))
        elif "picture" in value:
            self._picture = value["picture"]
            self.update()
            if self.isVisible():
                self._proc.send(want=1)
        elif "loaded" in value:
            self.loadFinished.emit(bool(value["loaded"]))
        elif "missing" in value:
            self.stop()
            self.missing.emit()
        elif "id" in value:
            then = self._asked.pop(value["id"], None)
            if then is not None:
                then(value.get("got"))
        else:
            self._own_word(value)

    def _own_word(self, value: dict) -> None:
        """What only one kind of page says (gui/holo_stage.py)."""

    # ── the way "pictures": painted here, and the mouse is told ──
    def _sized(self):
        if self._proc is not None and self.way == "pictures":
            self._proc.send(size=[self.width(), self.height(), self.devicePixelRatioF()])
            self._proc.send(want=1)

    def paintEvent(self, event):
        if self._picture is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(self.rect(), self._picture)
            p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sized()

    def showEvent(self, event):
        super().showEvent(event)
        self._sized()

    def _mouse(self, kind, event, turn=0):
        if self._proc is None or self.way != "pictures":
            event.ignore()
            return
        button = 0 if kind == "wheel" else event.button().value
        self._proc.send(mouse=[kind, event.position().x(), event.position().y(), button, event.buttons().value, turn])
        event.accept()

    def mousePressEvent(self, event):
        self._mouse("down", event)

    def mouseReleaseEvent(self, event):
        self._mouse("up", event)

    def mouseMoveEvent(self, event):
        self._mouse("move", event)

    def wheelEvent(self, event):
        self._mouse("wheel", event, event.angleDelta().y())

    def _take_in(self, handle):
        if QGuiApplication.platformName() not in ("windows", "xcb"):       # no screen: a trial
            return
        window = QWindow.fromWinId(handle)
        if window is None:
            return
        if self._box is not None:                              # its window was built anew
            self._box.deleteLater()
        self._box = QWidget.createWindowContainer(window, self)
        self._lay.addWidget(self._box)
        self._over.start()

    def _look_over(self):
        """Another process's window lies over everything of FRIDAY's; where one of her cards is above the globe, the globe
        leaves a hole for it."""
        if self._proc is None or not self.isVisible():
            return
        holes, me, whole = [], self, self.rect()
        while (above := me.parentWidget()) is not None and not me.isWindow():
            mine = False
            for child in above.children():
                if child is me:
                    mine = True
                elif mine and isinstance(child, QWidget) and child.isVisible() and not child.isWindow() \
                        and not child.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
                    r = child.rect().translated(child.mapTo(above, child.rect().topLeft()) - self.mapTo(above, whole.topLeft())) & whole
                    if not r.isEmpty():
                        holes.append([r.x(), r.y(), r.width(), r.height()])
            me = above
        if holes != self._holes:
            self._holes = holes
            self._proc.send(holes=holes)

