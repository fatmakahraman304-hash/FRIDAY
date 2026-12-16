"""A live web page on the HUD — a site FRIDAY built or is building, open and usable.

Unlike gui/prototype_panel.py (offline HTML, network blocked), this one loads a
real address (the web-design studio's local preview server, or any site), and
that site needs its scripts and assets from the network to run at all.
Qt thread only; FridayUI.show_web() hands the address over by signal.
"""
from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from gui.style import px_font
from gui.theme import C

try:
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None


class WebPanel(QWidget):
    back_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._url = ""
        self.setStyleSheet(f"color:{C.TEXT};background:{C.BG};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(10, 6, 10, 4)
        btn_css = (f"QPushButton{{color:{C.PRI};background:transparent;border:1px solid {C.BORDER};"
                   f"border-radius:4px;padding:5px 12px;}}QPushButton:hover{{border-color:{C.PRI};}}")
        back = QPushButton("‹  ANA EKRAN")
        back.setFont(px_font(12))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setStyleSheet(btn_css)
        back.clicked.connect(self.back_requested.emit)
        bar.addWidget(back)
        self.title = QLabel("")
        self.title.setFont(px_font(12))
        self.title.setStyleSheet(f"color:{C.PRI_DIM};padding-left:12px;")
        bar.addWidget(self.title)
        bar.addStretch(1)
        ext = QPushButton("TARAYICIDA AÇ")
        ext.setFont(px_font(12))
        ext.setCursor(Qt.CursorShape.PointingHandCursor)
        ext.setStyleSheet(btn_css)
        ext.clicked.connect(lambda: self._url and QDesktopServices.openUrl(QUrl(self._url)))
        bar.addWidget(ext)
        layout.addLayout(bar)
        self.view = None
        if QWebEngineView is None:
            note = QLabel("Canlı önizleme için PyQt6-WebEngine gerekiyor; "
                          "'TARAYICIDA AÇ' ile tarayıcıda açabilirsin.")
            note.setWordWrap(True)
            layout.addWidget(note, 1)
            return
        # Its own profile: a generated site must not see FRIDAY's other pages'
        # storage (the workspace, the map), and they must not see it.
        self.profile = QWebEngineProfile("friday-web-preview", self)
        self.view = QWebEngineView(self)
        self.view.setPage(QWebEnginePage(self.profile, self.view))
        self.view.loadFinished.connect(self._after_load)
        layout.addWidget(self.view, 1)

    # A game sizes its canvas from the window when it starts. The panel is often
    # still being laid out at that moment (0 px tall), so the canvas stayed empty.
    # After loading — and whenever the panel changes size — the page is told its
    # size changed, and the view takes the keyboard so the game's keys work.
    _NUDGE = "window.dispatchEvent(new Event('resize')); try { window.focus(); } catch (e) {}"

    def _after_load(self, ok: bool) -> None:
        if self.view is None or not ok:
            return
        from PyQt6.QtCore import QTimer
        for ms in (0, 250, 900):
            QTimer.singleShot(ms, self._nudge)
        self.view.setFocus()

    def _nudge(self) -> None:
        if self.view is not None and self.view.page() is not None:
            self.view.page().runJavaScript(self._NUDGE)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.view is not None and self._url:
            self._nudge()

    def show_url(self, url: str, title: str = "") -> None:
        self._url = url
        self.title.setText(title or url[:80])
        if self.view is not None:
            self.view.setUrl(QUrl(url))

    def clear(self) -> None:
        if self.view is not None:
            self.view.setUrl(QUrl("about:blank"))
