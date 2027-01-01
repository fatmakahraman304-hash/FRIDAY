"""The Holo Masa's page, in a process of its own (gui/globe_page.py says why): when the graphics card brings it down, FRIDAY goes on.

    python -m gui.holo_page            words in on stdin, words out on stdout: one JSON object a line
    python -m gui.holo_page pictures   the same, but with no window: what it draws goes out as pictures

The page is closed to everything but its own files and the models FRIDAY puts on the table ("allow")."""
from __future__ import annotations

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QColor

HOLO_ROOT = Path(__file__).resolve().parent.parent / "web" / "holo"
PAGE = frozenset(HOLO_ROOT / n for n in ("index.html", "holo.css", "three.bundle.js", "build.js", "strength.js", "forge.js", "holo.js"))


def allowed(url: QUrl, files) -> bool:
    if url.scheme() in ("data", "blob"):
        return True
    if not url.isLocalFile():
        return False
    path = Path(url.toLocalFile()).resolve()
    return path in PAGE or path in files


def make_view(tell):
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    files: set[Path] = set()                                    # the user's files the page may read: those put on the table

    class Resources(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, request):
            request.block(not allowed(request.requestUrl(), files))

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main_frame):
            return main_frame and url.isLocalFile() and Path(url.toLocalFile()).resolve() == HOLO_ROOT / "index.html"

        def chooseFiles(self, mode, old_files, accepted_types):
            return []

        def createWindow(self, kind):
            return None

        def javaScriptConsoleMessage(self, level, message, line, source):
            if message.startswith("HOLO:") or level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                tell(console=message, line=line)

    view = QWebEngineView()
    view.files = files
    view.profile_apart = QWebEngineProfile(None)                # off the record
    view.interceptor = Resources(view.profile_apart)
    view.profile_apart.setUrlRequestInterceptor(view.interceptor)
    page = Page(view.profile_apart, view)
    page.setBackgroundColor(QColor("#050507"))
    A = QWebEngineSettings.WebAttribute
    page.settings().setAttribute(A.LocalContentCanAccessFileUrls, True)       # the interceptor decides which
    for off in (A.LocalContentCanAccessRemoteUrls, A.JavascriptCanOpenWindows, A.LocalStorageEnabled, A.ScreenCaptureEnabled):
        page.settings().setAttribute(off, False)
    page.featurePermissionRequested.connect(lambda origin, feature: page.setFeaturePermission(
        origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser))
    view.setPage(page)
    return view


def _more(view, said: dict) -> bool:
    if "allow" not in said:
        return False
    view.files.add(Path(said["allow"]).resolve())
    return True


def main() -> int:
    from gui.globe_page import serve
    return serve(make_view, HOLO_ROOT / "index.html", written_into=True, more=_more)


if __name__ == "__main__":
    os._exit(main())
