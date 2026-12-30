"""The globe's page, in a process of its own.

    python -m gui.globe_page          words in on stdin, words out on stdout: one JSON object a line
    python -m gui.globe_page pictures the same, but with no window: what it draws goes out as pictures (gui/globe_view.py, WAYS)

QtWebEngine draws with the graphics card from inside the program that shows it: one fault of the driver ended the whole of
FRIDAY, most often when a way was drawn (27.12.2026, tried with chrome://gpucrash). Here it ends only this process;
gui/globe_view.py starts it again. It also ends by itself when FRIDAY does: her end of stdin closes.
The Holo Masa's page (gui/holo_page.py) lives the same way, through the same `serve`."""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtCore import QBuffer, QCoreApplication, QEvent, QIODevice, QObject, QPoint, QPointF, QRect, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QFocusEvent, QImage, QKeyEvent, QMouseEvent, QRegion, QWheelEvent

EARTH_ROOT = Path(__file__).resolve().parent.parent / "web" / "earth"
REMOTE_HOSTS = frozenset({"cesium.com", "services.arcgisonline.com"})


def allowed_resource(url: QUrl) -> bool:
    if url.scheme() in ("data", "blob", "qrc"):
        return True
    if url.scheme() == "https":
        return url.host() in REMOTE_HOSTS and url.port(443) == 443 and not url.userInfo()
    if url.isLocalFile():
        return Path(url.toLocalFile()).resolve() in {
            EARTH_ROOT / name for name in ("index.html", "earth.js", "layers.js", "earth.css")
        }
    return False


def make_view(parent=None):
    """The view with its isolated page. ImportError where PyQt6-WebEngine is missing."""
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    class Resources(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, request):
            request.block(not allowed_resource(request.requestUrl()))

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main_frame):
            return main_frame and url.isLocalFile() and Path(url.toLocalFile()).resolve() == EARTH_ROOT / "index.html"

        def chooseFiles(self, mode, old_files, accepted_types):
            return []

        def createWindow(self, kind):
            return None

    view = QWebEngineView(parent)
    view.profile_apart = QWebEngineProfile(None)               # off the record, no login cookies
    view.interceptor = Resources(view.profile_apart)
    view.profile_apart.setUrlRequestInterceptor(view.interceptor)
    page = Page(view.profile_apart, view)
    options = QWebEngineSettings.WebAttribute
    # Only the bundled files pass the request interceptor.
    for option in (options.LocalContentCanAccessRemoteUrls, options.LocalContentCanAccessFileUrls):
        page.settings().setAttribute(option, True)
    for option in (options.JavascriptCanOpenWindows, options.LocalStorageEnabled, options.ScreenCaptureEnabled):
        page.settings().setAttribute(option, False)
    page.featurePermissionRequested.connect(lambda origin, feature: page.setFeaturePermission(
        origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser))
    view.setPage(page)
    return view


class _Pictures(QObject):
    """The page without a window: its picture goes to FRIDAY, her mouse comes here. A picture is sent when the last one has
    been drawn and something has changed, so a slow computer gets fewer and nothing piles up."""
    WIDEST = 1500                                               # drawn without the card: more points than this and it stutters

    def __init__(self, view, tell):
        super().__init__(view)
        self._view, self._tell, self._last, self._wanted, self._scale = view, tell, None, False, 1.0
        self._clock = QTimer(self)
        self._clock.setInterval(40)
        self._clock.timeout.connect(self._look)
        self._clock.start()

    def want(self):
        self._wanted = True

    def size(self, width, height, ratio):
        self._scale = max(.3, min(float(ratio), self.WIDEST / max(1, width)))
        self._view.resize(max(50, round(width * self._scale)), max(50, round(height * self._scale)))
        self._view.setZoomFactor(max(.25, min(5.0, self._scale)))

    def _look(self):
        if not self._wanted:
            return
        now = self._view.grab().toImage()
        if now == self._last:
            return
        self._last, self._wanted = now, False
        box = QBuffer()
        box.open(QIODevice.OpenModeFlag.WriteOnly)
        now.convertToFormat(QImage.Format.Format_RGB32).save(box, "JPG", 86)
        self._tell(picture=bytes(box.data().toBase64()).decode("ascii"))

    def mouse(self, kind, x, y, button, buttons, turn):
        to = self._view.focusProxy() or self._view
        at, none = QPointF(x * self._scale, y * self._scale), Qt.KeyboardModifier.NoModifier
        held = Qt.MouseButton(int(buttons))
        if kind == "wheel":
            event = QWheelEvent(at, at, QPoint(), QPoint(0, int(turn)), held, none, Qt.ScrollPhase.NoScrollPhase, False)
        else:
            what = {"down": QEvent.Type.MouseButtonPress, "up": QEvent.Type.MouseButtonRelease}.get(kind, QEvent.Type.MouseMove)
            event = QMouseEvent(what, at, at, Qt.MouseButton(int(button)), held, none)
        QCoreApplication.sendEvent(to, event)


class _Ears(QObject):
    heard = pyqtSignal(dict)


class _Handle(QObject):
    """Tells the window's number once it stays: Qt builds the window anew when the first page is drawn into it."""

    def __init__(self, view, tell):
        super().__init__(view)
        self._view, self._tell, self._told = view, tell, 0
        self._settled = QTimer(self)
        self._settled.setSingleShot(True)
        self._settled.setInterval(80)
        self._settled.timeout.connect(self._now)
        view.installEventFilter(self)

    def _now(self):
        number = int(self._view.winId())
        if number != self._told:
            self._told = number
            self._tell(window=number)

    def eventFilter(self, _watched, event):
        if event.type() in (QEvent.Type.WinIdChange, QEvent.Type.Show):
            self._settled.start()
        return False


class _Hands(QObject):
    """What the user does on a page that is written into: a press on it is told, so that FRIDAY takes the keyboard for it and
    sends the keys here (the page's own window never takes it), and a file let go over it is told too."""

    def __init__(self, view, tell):
        super().__init__(view)
        self._view, self._tell, self._on = view, tell, None
        view.setAcceptDrops(True)
        view.installEventFilter(self)
        view.loadFinished.connect(self._hold)

    def _hold(self, *_):
        inner = self._view.focusProxy()
        if inner is not None and inner is not self._on:
            self._on = inner
            inner.installEventFilter(self)

    def key(self, down, key, modifiers, text, again):
        self._hold()
        to = self._view.focusProxy() or self._view
        QCoreApplication.sendEvent(to, QKeyEvent(QEvent.Type.KeyPress if down else QEvent.Type.KeyRelease, int(key), Qt.KeyboardModifier(int(modifiers)), text, bool(again)))

    def focus(self, on):
        self._hold()
        QCoreApplication.sendEvent(self._view.focusProxy() or self._view, QFocusEvent(QEvent.Type.FocusIn if on else QEvent.Type.FocusOut, Qt.FocusReason.MouseFocusReason))

    def eventFilter(self, _watched, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            self._tell(pressed=True)
        elif kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if files:
                event.acceptProposedAction()
                if kind == QEvent.Type.Drop:
                    self._tell(dropped=files[0])
            return True
        return False


def serve(make, start: Path, written_into: bool = False, more=None) -> int:
    """The life of a page's process. make(tell) → the view; more(view, said): the page's own words from FRIDAY."""
    pictures_only = sys.argv[1:] == ["pictures"]
    from PyQt6.QtWidgets import QApplication
    out, lock = sys.stdout.buffer, threading.Lock()

    def tell(**said):
        with lock:
            out.write(json.dumps(said).encode("ascii") + b"\n")
            out.flush()
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["friday-page"])
    app.setQuitOnLastWindowClosed(False)
    try:
        view = make(tell)
    except ImportError:
        tell(missing=True)
        return 4
    # Shown far outside every screen until FRIDAY takes it in; the keyboard stays with her, so that her shortcuts go on.
    view.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    view.setGeometry(*((0, 0) if pictures_only else (-32000, -32000)), 900, 600)
    page = view.page()
    def fell(how, code):
        print(f"sayfa süreci bitti: {how.name}, kod {code & 0xFFFFFFFF:#x}", file=sys.stderr, flush=True)      # said in FRIDAY's log
        os._exit(70)
    page.renderProcessTerminated.connect(fell)
    view.loadFinished.connect(lambda ok: tell(loaded=bool(ok)))

    def hear(said):
        if "js" in said:
            number = said.get("id")
            if number is None:
                page.runJavaScript(said["js"])
            else:
                page.runJavaScript(said["js"], lambda got, n=number: tell(id=n, got=got))
        elif "holes" in said:                                  # what lies over the globe in FRIDAY's window
            left = QRegion(view.rect())
            for x, y, w, h in said["holes"]:
                left -= QRegion(QRect(x, y, w, h))
            if said["holes"]:
                view.setMask(left if not left.isEmpty() else QRegion(0, 0, 1, 1))
            else:
                view.clearMask()
        elif "ping" in said:
            tell(pong=said["ping"])
        elif "key" in said and hands is not None:
            hands.key(*said["key"])
        elif "focus" in said and hands is not None:
            hands.focus(said["focus"])
        elif more is not None and more(view, said):
            return
        elif pictures is None:
            return
        elif "want" in said:
            pictures.want()
        elif "size" in said:
            pictures.size(*said["size"])
        elif "mouse" in said:
            pictures.mouse(*said["mouse"])
    pictures = _Pictures(view, tell) if pictures_only else None
    hands = _Hands(view, tell) if written_into else None
    ears = _Ears()
    ears.heard.connect(hear)

    def listen():
        for line in sys.stdin.buffer:
            ears.heard.emit(json.loads(line))
        os._exit(0)                                            # FRIDAY closed, or ended
    if not pictures_only:
        view.handle_apart = _Handle(view, tell)
    view.show()
    view.load(QUrl.fromLocalFile(str(start)))
    threading.Thread(target=listen, daemon=True).start()
    return app.exec()


def main() -> int:
    return serve(lambda _tell: make_view(), EARTH_ROOT / "index.html")


if __name__ == "__main__":
    os._exit(main())
