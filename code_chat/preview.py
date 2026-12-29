"""What the agent made, alive beside the conversation: the page itself, at computer or phone width, its code under it, a way to point at a place
in it and say what should be different, its errors as they happen, and the answer it waits for.

The page runs in a browser of its own that keeps nothing and shares nothing with FRIDAY's other pages. Without PyQt6-WebEngine the
picture the agent took of it is shown, and the user's own browser opens it.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QSplitter, QVBoxLayout, QWidget

from code_chat import beside, studio
from code_chat.look import P, button, font, glyph_button, label, shorten

PHONE = 390


def _web(parent, broke=lambda text: None):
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

        def javaScriptConsoleMessage(self, level, text, line, source):
            if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                broke(f"{text[:300]} ({source.rsplit('/', 1)[-1] or 'sayfa'}:{line})")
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
    wish = pyqtSignal(str, object)                            # words for the agent, and a picture of the marked place or None
    ai = pyqtSignal(dict)                                     # a piece of code and what to do with it
    told = pyqtSignal(str)

    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        self.settings, self.code, self._got, self._faults = settings, None, None, []
        self._whole, self.letter = {}, ""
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
        self.point_btn = button("Göster ve söyle", "quiet", 13, 30)
        self.point_btn.setToolTip("Sayfada bir yere tıkla, orada neyin değişeceğini yaz")
        self.code_btn = button("Kod", "quiet", 13, 30)
        self.code_btn.setToolTip("Sayfanın kodu altında; yazdıkça sayfa değişir")
        for n, (b, fn) in enumerate(((self.point_btn, self.point), (self.code_btn, self.show_code))):
            b.setCheckable(True)
            b.setStyleSheet(b.styleSheet() + f"QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
            b.clicked.connect(fn)
            bar.insertWidget(1 + n, b)
        self.letters = {}                                     # the designs of two models, one beside the other
        for n, letter in enumerate("AB"):
            b = self.letters[letter] = button(letter, "quiet", 14, 30)
            b.setCheckable(True)
            b.setToolTip(f"{letter} tasarımı")
            b.setStyleSheet(b.styleSheet() + f"QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
            b.clicked.connect(lambda _c, x=letter: self.show_letter(x))
            bar.insertWidget(1 + n, b)
            b.hide()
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
        self.halves = QSplitter(Qt.Orientation.Vertical)
        self.halves.setChildrenCollapsible(False)
        self.halves.setStyleSheet(f"QSplitter::handle {{ background: {P.LINE}; }}")
        self.halves.setHandleWidth(1)
        self.frame.setMinimumHeight(160)
        self.halves.addWidget(self.frame)
        lay.addWidget(self.halves, 1)
        self.fault = QWidget()
        row = QHBoxLayout(self.fault)
        row.setContentsMargins(0, 0, 0, 0)
        self.fault_text = label("", 13, P.RED)
        row.addWidget(self.fault_text, 1)
        fix = button("Düzelt", "plain", 13, 28)
        fix.clicked.connect(self._tell_faults)
        row.addWidget(fix)
        self.fault.hide()
        lay.addWidget(self.fault)
        self.place = QWidget()
        row = QHBoxLayout(self.place)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.place_text = label("", 13, P.SOFT)
        row.addWidget(self.place_text)
        self.place_words = QLineEdit()
        self.place_words.setPlaceholderText("Burada ne değişsin? (Enter)")
        self.place_words.setFont(font(14))
        self.place_words.setFixedHeight(34)
        self.place_words.setStyleSheet(f"QLineEdit {{ background: {P.CODE}; color: {P.TEXT}; border: 1px solid {P.LINE}; border-radius: 9px; padding: 0 10px; }}")
        self.place_words.returnPressed.connect(self._send_wish)
        row.addWidget(self.place_words, 1)
        shut = glyph_button("close", "Vazgeç", 28)
        shut.clicked.connect(lambda: self.point(False))
        row.addWidget(shut)
        self.place.hide()
        lay.addWidget(self.place)
        self._listen = QTimer(self)
        self._listen.setInterval(150)
        self._listen.timeout.connect(self._listening)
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
        many = item.get("variants") or []
        one = next((v for v in many if v["letter"] == item.get("at")), many[0] if many else None)
        self._whole, self.letter = item, one["letter"] if one and len(many) > 1 else ""
        if one:
            item = {**item, "path": one["path"]}
        for letter, b in self.letters.items():
            b.setVisible(any(v["letter"] == letter for v in many) and len(many) > 1)
            b.setChecked(letter == self.letter)
        self.folder, self.item = Path(folder), item
        path, away = item.get("path", ""), one["url"] if one and not one["path"] else ""
        self.name.setText(shorten(path or ("Arena'daki canlı sayfa" if away else "Çalışan uygulama"), self.name.font(), 220, Qt.TextElideMode.ElideMiddle))
        self.name.setToolTip(path)
        self.down_btn.setVisible(bool(path))
        self.set_asking(not item.get("past"))
        self._picture = picture
        app = None if path or away else studio.app_of(self.folder)
        there = (self.folder / path).is_file() if path else app is not None
        self.point(False)
        self._clear_faults()
        self.url = away or ((studio.shelf(self.folder).url(path) if path else app.url) if there else "")
        self._draw()
        can = bool(self.settings and there and path and Path(path).suffix.lower() in (*studio.PAGES, ".svg"))
        self.code_btn.setVisible(can)
        self._can_code = can
        self.show_code(can and self.settings["design_code"], keep=False)

    def show_letter(self, letter: str) -> None:
        self.show_item(self.folder, {**self._whole, "at": letter}, self._picture)

    # ── the code under it ─────────────────────────────────────────────────
    def show_code(self, on: bool, keep: bool = True) -> None:
        on = bool(on and self._can_code)
        self.code_btn.setChecked(on)
        if keep and self.settings:
            self.settings.set(design_code=on)
        if on:
            if self.code is None:
                self.code = beside.CodeSide(self.settings, self)
                self.code.setMinimumHeight(140)
                self.code.saved.connect(self.changed)
                self.code.ai.connect(self.ai)
                self.code.told.connect(self.told)
                self.halves.addWidget(self.code)
                self.halves.setSizes([600, 400])
            files = beside.parts(self.folder, self.item["path"])
            if self.code.open and self.item["path"] not in self.code.open:                  # another page, the other design: its own files
                self.code.leave()
            self.code.show_files(self.folder, files, self.item["path"])
        if self.code is not None:
            self.code.setVisible(on)

    # ── pointing at a place ───────────────────────────────────────────────
    def _js(self, text: str, then=None) -> None:
        from PyQt6.QtWebEngineCore import QWebEngineScript
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
        page = self.web.page()
        page.runJavaScript(text, world, then) if then else page.runJavaScript(text, world)

    def point(self, on: bool) -> None:
        on = bool(on and self.url and self.web is not None)
        self.point_btn.setChecked(on)
        self.place.hide()
        self._got = None
        if self.web is not None:
            self._js("window.__kod && window.__kod.off()")
            if on:
                self._js(beside.POINT)
        self._listen.start() if on else self._listen.stop()

    def _listening(self) -> None:
        self._js("window.__kod ? JSON.stringify(window.__kod.got) : 'gone'", self._pointed)

    def _pointed(self, said) -> None:
        if not self._listen.isActive() or said in (None, "null"):
            return
        if said == "gone":                                    # the page was loaded again meanwhile
            self._js(beside.POINT)
            return
        self._listen.stop()
        try:
            self._got = json.loads(said)
        except ValueError:
            return self.point(False)
        self.place_text.setText(shorten(f"{self._got['tag']} " + (f"“{self._got['text']}”" if self._got["text"] else ""), self.place_text.font(), 190))
        self.place_words.clear()
        self.place.show()
        self.place_words.setFocus()

    def _send_wish(self) -> None:
        if self._got and self.place_words.text().strip():
            words, picture = beside.words(self.item.get("path", ""), self._got, self.place_words.text()), self.web.grab()
            self.point(False)
            self.wish.emit(words, None if picture.isNull() else picture)

    # ── what goes wrong while it is used ──────────────────────────────────
    def _broke(self, text: str) -> None:
        if text not in self._faults and len(self._faults) < 20:
            self._faults.append(text)
        n = len(self._faults)
        self.fault_text.setText(shorten((f"{n} hata: " if n > 1 else "Hata: ") + self._faults[0], self.fault_text.font(), max(200, self.width() - 110)))
        self.fault_text.setToolTip("\n".join(self._faults))
        self.fault.show()

    def _clear_faults(self) -> None:
        self._faults = []
        self.fault.hide()

    def _tell_faults(self) -> None:
        rows, path = "\n".join(self._faults), self.item.get("path", "")
        self._clear_faults()
        self.wish.emit(f"{('@' + path + ' ') if path else 'Uygulama '}kullanılırken şu hataları verdi. Aynısını try_page ile oluştur, kök nedeni düzelt, yeniden dene:\n```\n{rows}\n```", None)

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
        if self.code is not None and self.code.isVisible():
            self.code.follow()
        if self.url and self.isVisible():
            self._later.start()

    def reload(self) -> None:
        if self.web is not None and self.url:
            self._clear_faults()
            self.web.reload()
            if self.code is not None and self.code.isVisible() and self.item.get("path"):      # a new style or script file joins the tabs
                new = [r for r in beside.parts(self.folder, self.item["path"]) if r not in self.code.open]
                if new:
                    self.code.show_files(self.folder, new, new[0])

    def outside(self) -> None:
        if self.url:
            QDesktopServices.openUrl(QUrl(self.url))

    def _draw(self) -> None:
        if not self.isVisible():
            return
        if self.url and self.web is None:
            self.web = _web(self.frame, self._broke)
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
            self.point(False)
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
