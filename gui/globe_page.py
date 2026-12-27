"""The globe's page, in a process of its own.

    python -m gui.globe_page          words in on stdin, words out on stdout: one JSON object a line

QtWebEngine draws with the graphics card from inside the program that shows it: one fault of the driver ended the whole of
FRIDAY, most often when a way was drawn (27.12.2026, tried with chrome://gpucrash). Here it ends only this process;
gui/globe_view.py starts it again. It also ends by itself when FRIDAY does: her end of stdin closes."""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtCore import QEvent, QObject, QRect, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QRegion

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


def main() -> int:
    from PyQt6.QtCore import QCoreApplication
    from PyQt6.QtWidgets import QApplication
    out, lock = sys.stdout.buffer, threading.Lock()

    def tell(**said):
        with lock:
            out.write(json.dumps(said).encode("ascii") + b"\n")
            out.flush()
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["friday-globe"])
    app.setQuitOnLastWindowClosed(False)
    try:
        view = make_view()
    except ImportError:
        tell(missing=True)
        return 4
    # Shown far outside every screen until FRIDAY takes it in; the keyboard stays with her, so that her shortcuts go on.
    view.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    view.setGeometry(-32000, -32000, 900, 600)
    page = view.page()
    page.renderProcessTerminated.connect(lambda how, code: os._exit(70))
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
    ears = _Ears()
    ears.heard.connect(hear)

    def listen():
        for line in sys.stdin.buffer:
            ears.heard.emit(json.loads(line))
        os._exit(0)                                            # FRIDAY closed, or ended
    view.handle_apart = _Handle(view, tell)
    view.show()
    view.load(QUrl.fromLocalFile(str(EARTH_ROOT / "index.html")))
    threading.Thread(target=listen, daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    os._exit(main())
