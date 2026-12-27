"""What the agent made, alive beside the conversation: the page itself, at computer or phone width, with the answer it waits for.

The page runs in a browser of its own that keeps nothing and shares nothing with FRIDAY's other pages. Without PyQt6-WebEngine the
picture the agent took of it is shown, and the user's own browser opens it.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from code_chat import studio
from code_chat.look import P, button, font, glyph_button, label, shorten

PHONE = 390


def _web(parent):
    """A browser view, or None when this computer has none."""
    try:
        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
        from PyQt6.QtWebEngineWidgets import QWebEngineView
    except ImportError:
        return None

    class Out(QWebEnginePage):
        """What the page wanted in a new window: the user's own browser gets it."""

        def acceptNavigationRequest(self, url, _kind, _main):
            if url.scheme() in ("https", "http"):
                QDesktopServices.openUrl(url)
                self.deleteLater()
            return url.scheme() == "about"

    class Page(QWebEnginePage):
        """Stays with the page it was given; a link to another site opens in the user's own browser."""
        home = ""

        def acceptNavigationRequest(self, url, kind, main):
            at = f"{url.host()}:{url.port()}"
            if not main or url.scheme() in ("about", "data", "blob") or at == self.home:
                return True
            if kind == QWebEnginePage.NavigationType.NavigationTypeLinkClicked and url.scheme() in ("https", "http", "mailto", "tel"):
                QDesktopServices.openUrl(url)
            return False

        def createWindow(self, _kind):
            return Out(self)

        def javaScriptConsoleMessage(self, *_a):              # looked for by studio.look; here it would only fill the log
            pass
    view = QWebEngineView(parent)
    profile = QWebEngineProfile(view)                         # no name: nothing of it is written to the disk
    page = Page(profile, view)
    for what in (QWebEngineSettings.WebAttribute.PluginsEnabled, QWebEngineSettings.WebAttribute.PdfViewerEnabled):
        page.settings().setAttribute(what, True)
    view.setPage(page)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    return view


class Preview(QWidget):
    answered = pyqtSignal(str)                                # "yes" | "change" | "again"
    take = pyqtSignal(str)                                    # the path to download

    def __init__(self, parent=None):
        super().__init__(parent)
        self.folder, self.item, self.url, self.web, self.phone = None, {}, "", None, False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.name = label("", 13, P.DIM)
        bar.addWidget(self.name, 1)
        self.wide_btn, self.phone_btn = button("Bilgisayar", "quiet", 13, 30), button("Telefon", "quiet", 13, 30)
        for b, phone in ((self.wide_btn, False), (self.phone_btn, True)):
            b.setCheckable(True)
            b.setStyleSheet(b.styleSheet() + f"QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
            b.clicked.connect(lambda _c, on=phone: self.set_phone(on))
            bar.addWidget(b)
        for glyph, tip, fn in (("again", "Yenile", self.reload), ("link", "Tarayıcıda aç", self.outside), ("download", "İndir", lambda: self.take.emit(self.item.get("path", "")))):
            b = glyph_button(glyph, tip, 30)
            b.clicked.connect(fn)
            bar.addWidget(b)
            if glyph == "download":
                self.down_btn = b
        lay.addLayout(bar)
        self.frame = QWidget()
        self.frame.setObjectName("sheet")
        self.frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.frame.setStyleSheet(f"#sheet {{ background: {P.CODE}; border-radius: 8px; }}")
        self.stage = QHBoxLayout(self.frame)
        self.stage.setContentsMargins(0, 0, 0, 0)
        self.still = QLabel()                                 # where there is no browser: the picture of it
        self.still.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.still.setWordWrap(True)
        self.still.setFont(font(14))
        self.still.setStyleSheet(f"color: {P.DIM}; background: transparent;")
        self.stage.addWidget(self.still)
        lay.addWidget(self.frame, 1)
        self.ask = QWidget()
        row = QHBoxLayout(self.ask)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        for b in verdicts(self.answered.emit):
            row.addWidget(b)
        row.addStretch(1)
        lay.addWidget(self.ask)
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(500)
        self._later.timeout.connect(self.reload)
        self.set_phone(False)

    def show_item(self, folder: Path, item: dict, picture: Path | None) -> None:
        """One design of the conversation. item: {path, note, past, …}"""
        self.folder, self.item = Path(folder), item
        path = item.get("path", "")
        self.name.setText(shorten(path or "Çalışan uygulama", self.name.font(), 220, Qt.TextElideMode.ElideMiddle))
        self.name.setToolTip(path)
        self.down_btn.setVisible(bool(path))
        self.set_asking(not item.get("past"))
        self._picture = picture
        app = None if path else studio.app_of(self.folder)
        there = (self.folder / path).is_file() if path else app is not None
        self.url = (studio.shelf(self.folder).url(path) if path else app.url) if there else ""
        self._draw()

    def set_asking(self, on: bool) -> None:
        self.ask.setVisible(on)

    def set_phone(self, on: bool) -> None:
        self.phone = on
        self.wide_btn.setChecked(not on)
        self.phone_btn.setChecked(on)
        if self.web is not None:
            self.web.setMaximumWidth(PHONE if on else 16_777_215)

    def changed(self) -> None:
        """A file was written: look again when the writing pauses."""
        if self.url and self.isVisible():
            self._later.start()

    def reload(self) -> None:
        if self.web is not None and self.url:
            self.web.reload()

    def outside(self) -> None:
        if self.url:
            QDesktopServices.openUrl(QUrl(self.url))

    def _draw(self) -> None:
        if not self.isVisible():
            return
        if self.url and self.web is None:
            self.web = _web(self.frame)
            if self.web is not None:
                self.stage.addWidget(self.web)
                self.set_phone(self.phone)
        live = bool(self.url and self.web is not None)
        if self.web is not None:
            self.web.setVisible(live)
        self.still.setVisible(not live)
        if live:
            u = urlsplit(self.url)
            self.web.page().home = f"{u.hostname}:{u.port}"
            if self.web.url() != QUrl(self.url):
                self.web.setUrl(QUrl(self.url))
            else:
                self.web.reload()
            return
        seen = QPixmap(str(self._picture)) if getattr(self, "_picture", None) else QPixmap()
        if seen.isNull():
            self.still.setText("Bu dosya artık yok." if self.item.get("path") and not self.url else "Uygulama şu an çalışmıyor. ‘Uygulamayı yeniden başlat’ yazarsan açılır."
                               if not self.url else "Burada göstermek için PyQt6-WebEngine gerekiyor. Yukarıdan tarayıcıda açabilirsin.")
        else:
            self.still.setPixmap(seen.scaled(self.frame.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._draw)

    def hideEvent(self, e):
        """A closed page is really closed: no music, no game running on unseen."""
        super().hideEvent(e)
        if self.web is not None:
            self.web.setUrl(QUrl("about:blank"))


def verdicts(answer) -> list:
    """The three answers to a design, as buttons."""
    out = []
    for text, what, kind, tip in (("Beğendim, devam et", "yes", "main", "Bu tasarımla sürdürür"), ("Değiştir…", "change", "plain", "Neyi değiştireceğini yaz"),
                                  ("Baştan yap", "again", "plain", "Bunu bırakır, başka bir tasarım yapar")):
        b = button(text, kind, 14, 34)
        b.setToolTip(tip)
        b.clicked.connect(lambda _c, w=what: answer(w))
        out.append(b)
    return out
