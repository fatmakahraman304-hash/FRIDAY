"""Tartışma Odası — JARVIS and ULTRON at one table with you (core/debate.py).

Three columns side by side: JARVIS, you, ULTRON. Each has its name at the top, in the middle, and under it what that one said. What is
being said now is lit word by word with the voice. What you put on the table, what the web says and the summary stand in your
column, between the two.

Nothing here moves by itself. The room was a sheet of light in motion once, and stuttered on the user's laptop (29.12.2026): now
something is painted only when something was said, and then only where it stands.

Qt-thread only. The room's worker threads reach this widget through `event_sig`.
"""
from __future__ import annotations

import html
import time

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (QColor, QDesktopServices, QFont, QGuiApplication, QImage, QKeySequence, QPainter, QPen, QTextBlockFormat,
                         QTextCharFormat, QTextCursor)
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from core import debate
from gui.style import px_font, scroll_css
from gui.theme import C

NIGHT = "#05060b"
JARVIS_COL, ULTRON_COL, USER_COL, PROOF_COL = "#58b8ff", "#ff3a4c", "#ffd27a", "#8fe0b8"
COLOR = {debate.PROOF: PROOF_COL, debate.JARVIS: JARVIS_COL, debate.ULTRON: ULTRON_COL, debate.USER: USER_COL}
TOPICS = ("Yapay zekâ mimarın yerini alır mı?", "Beton mu, ahşap mı?", "Mars'ta ilk ev nasıl olmalı?")
SIDE = 400                                  # the transcript's width
NARROW = 220                                # a column below this cannot be read: the transcript then takes the whole place


def mix(a: str, b: str, k: float) -> QColor:
    a, b = QColor(a), QColor(b)
    return QColor(*(int(x + (y - x) * k) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def alpha(color, a: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def your_name() -> str:
    """The user's name as saved in the settings, in capitals; SEN when none is."""
    from memory.config_manager import get_user_name
    name = " ".join(str(get_user_name() or "").split())[:24]
    return name.replace("i", "İ").replace("ı", "I").upper() or debate.NAMES[debate.USER]


class _Entry(QLineEdit):
    """The line to write in. A picture or a file pasted here goes onto the table."""
    given = pyqtSignal(object)

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.StandardKey.Paste):
            data = QGuiApplication.clipboard().mimeData()
            files = [u.toLocalFile() for u in data.urls() if u.isLocalFile()]
            if files or (data.hasImage() and not data.hasText()):
                self.given.emit(files[0] if files else QImage(data.imageData()))
                return
        super().keyPressEvent(e)


def _pil(image: QImage):
    from PIL import Image
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    return Image.frombuffer("RGB", (image.width(), image.height()), bytes(bits), "raw", "RGB", image.bytesPerLine(), 1).copy()


def _small(picture, wide: int = 520, high: int = 340) -> QImage:
    pic = picture.convert("RGB")
    pic.thumbnail((wide, high))
    return QImage(pic.tobytes(), pic.width, pic.height, pic.width * 3, QImage.Format.Format_RGB888).copy()


class _Picture(QWidget):
    """What lies on the table. A click brings it near."""
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image: QImage | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Büyütmek için tıkla")

    def show_image(self, image: QImage | None) -> None:
        self.image = image
        self.setVisible(image is not None)
        self.update()

    def mousePressEvent(self, _e):
        self.clicked.emit()

    def paintEvent(self, _e):
        if self.image is None:
            return
        size = QSize(self.image.size()).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(0, 0, size.width(), size.height())
        box.moveCenter(QRectF(self.rect()).center())
        p.drawImage(box, self.image)
        p.end()


class Column(QWidget):
    """One of the three: the name, what he is doing, and his words."""

    def __init__(self, who: str, parent=None):
        super().__init__(parent)
        self.who, self.active = who, False
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.timeout.connect(lambda: self._down(True))
        self._live = None                       # (where the open paragraph begins, where the sentence being said begins)
        self._lit = 0
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 16, 8, 10)
        box.setSpacing(2)
        self.name, self.state = QLabel(debate.NAMES[who]), QLabel("")
        for label, font, colour in ((self.name, px_font(27, QFont.Weight.Medium, spacing=2.0), COLOR[who]), (self.state, px_font(13), C.TEXT_DIM)):
            label.setFont(font)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(f"background: transparent; color: {colour}; padding-right: 6px;")
            box.addWidget(label)
        box.addSpacing(10)
        self.picture = _Picture(self)
        self.picture.hide()
        box.addWidget(self.picture)
        box.addSpacing(8)
        self.text = QTextBrowser(self)
        self.text.setOpenLinks(False)
        self.text.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.text.setFont(px_font(17))
        self.text.document().setDocumentMargin(4)
        self.text.document().setMaximumBlockCount(400)
        self.text.document().setUndoRedoEnabled(False)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setStyleSheet(f"QTextBrowser {{ background: transparent; color: {C.TEXT}; border: none; }}" + scroll_css())
        box.addWidget(self.text, 1)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(4)
        self.foot.addStretch(1)
        self.foot.addStretch(1)
        box.addLayout(self.foot)

    def add_button(self, b: QPushButton) -> None:
        self.foot.insertWidget(self.foot.count() - 1, b)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(alpha(COLOR[self.who], 0.85 if self.active else 0.16), 1.4 if self.active else 1.0))
        p.setBrush(QColor(C.PANEL))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        y = self.state.geometry().bottom() + 9.0
        p.setPen(QPen(alpha(COLOR[self.who], 0.9 if self.active else 0.3), 1.6))
        half = self.width() * (0.30 if self.active else 0.10)
        p.drawLine(int(self.width() / 2 - half), int(y), int(self.width() / 2 + half), int(y))
        p.end()

    def resizeEvent(self, e):
        following = self._following()
        super().resizeEvent(e)
        if following:
            self._settle.start(0)               # when the words have been laid out anew

    def set_state(self, text: str, active: bool) -> None:
        if self.state.text() != text:
            self.state.setText(text)
        if self.active != active:
            self.active = active
            self.update()

    # ── words ──
    def _format(self, colour, bold: bool = False) -> QTextCharFormat:
        f = QTextCharFormat()
        f.setFont(px_font(12, QFont.Weight.DemiBold) if bold else px_font(17))
        f.setForeground(QColor(colour))
        return f

    def _following(self) -> bool:
        """He reads the newest words: the column goes on with them. Has he scrolled back, it stays where he is."""
        bar = self.text.verticalScrollBar()
        return bar.value() >= bar.maximum() - 40

    def _down(self, following: bool) -> None:
        if following:
            bar = self.text.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _paragraph(self) -> QTextCursor:
        cur, doc = QTextCursor(self.text.document()), self.text.document()
        cur.movePosition(QTextCursor.MoveOperation.End)
        form = QTextBlockFormat()
        form.setLineHeight(132, 1)
        if doc.isEmpty():
            cur.setBlockFormat(form)
        else:
            form.setTopMargin(16)
            cur.insertBlock(form)
        return cur

    def _open_at(self) -> QTextCursor | None:
        """The paragraph still being said, selected."""
        if self._live is None:
            return None
        cur = QTextCursor(self.text.document())
        cur.setPosition(self._live[0].position())
        cur.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        return cur

    def _mark(self, cur: QTextCursor) -> QTextCursor:
        at = QTextCursor(cur)
        at.setKeepPositionOnInsert(True)
        return at

    def say(self, text: str, dim: bool) -> None:
        """The next sentence of the line being said. `dim`: it is lit word by word (`light`)."""
        following = self._following()
        if self._live is None:
            cur = self._paragraph()
            begin = self._mark(cur)
        else:
            self.light(1.0)
            cur, begin = QTextCursor(self.text.document()), self._live[0]
            cur.movePosition(QTextCursor.MoveOperation.End)
            cur.insertText(" ", self._format(C.TEXT))
        self._live, self._lit, self._words = (begin, self._mark(cur)), 0, text
        cur.insertText(text, self._format(mix(C.TEXT, C.PANEL, 0.62) if dim else C.WHITE))
        if not dim:
            self._lit = len(text)
        self._down(following)

    def grow(self, text: str) -> None:
        """The next words of a line that is spoken live, as they are heard; they carry their own spaces."""
        following = self._following()
        if self._live is None:
            text = text.lstrip()
            if not text:
                return
            cur = self._paragraph()
            self._live, self._words = (self._mark(cur), self._mark(cur)), ""
        else:
            cur = QTextCursor(self.text.document())
            cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertText(" ".join(text.splitlines()), self._format(C.WHITE))
        self._words += text
        self._lit = len(self._words)
        self._down(following)

    def light(self, share: float) -> None:
        """So much of the sentence was said by now. Only words that are new are touched."""
        if self._live is None:
            return
        text = self._words
        upto = len(text) if share >= 1 else text.find(" ", int(max(0.0, share) * len(text)))
        upto = len(text) if upto < 0 else upto
        if upto <= self._lit:
            return
        cur = QTextCursor(self.text.document())
        start = self._live[1].position()
        cur.setPosition(start + self._lit)
        cur.setPosition(start + upto, QTextCursor.MoveMode.KeepAnchor)
        cur.setCharFormat(self._format(C.WHITE))
        self._lit = upto

    def write(self, text: str, who: str = "", cut: bool = False, sources=()) -> None:
        """A whole line; it takes the place of what was being said."""
        following = self._following()
        cur = self._open_at()
        if cur is None:
            cur = self._paragraph()
        else:
            cur.removeSelectedText()
        self._live = None
        cur.beginEditBlock()
        if who and who != self.who:
            cur.insertText(debate.NAMES.get(who, who), self._format(COLOR.get(who, C.TEXT_DIM), bold=True))
            cur.insertText("\u2028", self._format(C.TEXT))             # a new row, not a new paragraph
        cur.insertText(" ".join(str(text or "").split()) + (" —" if cut else ""), self._format(C.TEXT))
        for url in sources:
            host = QUrl(url).host().removeprefix("www.")
            if host:
                cur.insertHtml(f'<br><a style="color:{PROOF_COL}" href="{html.escape(url, quote=True)}">{html.escape(host)}</a>')
        cur.endEditBlock()
        self._down(following)

    def drop_live(self) -> None:
        cur = self._open_at()
        if cur is not None:
            cur.removeSelectedText()
        self._live = None

    def clear(self) -> None:
        self._live = None
        self.text.clear()

    def show_picture(self, image: QImage | None, high: int) -> None:
        self.picture.show_image(image)
        self.picture.setFixedHeight(high if image is not None else 0)


class DebateRoomView(QWidget):
    event_sig = pyqtSignal(str, object)
    closed = pyqtSignal()
    to_friday = pyqtSignal(str)

    def __init__(self, parent=None, room: debate.DebateRoom | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.room = room or debate.DebateRoom()
        self.room.on_event = self._from_room
        self.setAcceptDrops(True)
        self._listing = False
        self._large: QImage | None = None               # what lies on the table, looked at closely
        self._closely = False
        self._lying: tuple = ("", None)                 # name and small picture of what is on the table
        self.event_sig.connect(self._on_event)
        self.labels = {debate.JARVIS: "", debate.ULTRON: ""}
        self.stand_in = False
        self.state = {"who": "", "what": "idle"}       # what: thinking | speaking | idle
        self.consensus: int | None = None
        self.note_text = ""
        self.voice_on = False
        self._voice = None
        self._asked_voice = False
        self.words = {"who": "", "from": 0.0, "seconds": 0.0}       # the sentence being said

        self.columns = {who: Column(who, self) for who in (debate.JARVIS, debate.USER, debate.ULTRON)}
        for who, column in self.columns.items():
            column.text.anchorClicked.connect(self._followed)
            column.text.setAcceptDrops(False)           # a file dropped on it is for the room
            if who != debate.USER:
                name = debate.NAMES[who]
                for text, tip, slot in (("Söz ver", f"Sıradaki sözü {name} alsın", lambda _on=False, w=who: self.room.proceed(w)),
                                        ("Haklı", f"{name} haklı de; öteki ona cevap versin", lambda _on=False, w=who: self.agree(w))):
                    b = self._word_button(text, 13)
                    b.setFixedHeight(32)
                    b.setToolTip(tip)
                    b.clicked.connect(slot)
                    column.add_button(b)
        self.columns[debate.USER].picture.clicked.connect(self._look_closely)

        self.log = QTextBrowser(self)
        self.log.setOpenLinks(False)
        self.log.setAcceptDrops(False)
        self.log.anchorClicked.connect(self._followed)
        self.log.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.log.setFont(px_font(14))
        self.log.setStyleSheet(f"QTextBrowser {{ background: {C.PANEL}; color: {C.TEXT}; border: none; border-radius: 14px; padding: 14px 12px; }}"
                               + scroll_css())
        self.log.hide()

        self.entry = _Entry(self)
        self.entry.setAcceptDrops(False)
        self.entry.given.connect(self.put)
        self.entry.setPlaceholderText("Konuş ya da yaz…")
        self.entry.setFont(px_font(15))
        self.entry.setStyleSheet(
            f"QLineEdit {{ background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 21px; padding: 0 20px; }}"
            f"QLineEdit:focus {{ border-color: {C.BORDER_A}; }}")
        self.entry.returnPressed.connect(self._send)
        self.buttons = {}
        for key, text, tip, slot in (
                ("log", "Döküm", "Konuşulanların tamamı sırasıyla, ve eski tartışmalar", self.toggle_log),
                ("proof", "Kanıt", "Son iddiayı internette araştırsınlar", self.room.prove),
                ("put", "+", "Masaya plan, resim ya da belge koy", self.choose),
                ("sum", "Özetle", "Kim ne savundu, nerede anlaştınız", self.room.summarize),
                ("new", "Yeni konu", "Bu tartışmayı bırakıp yenisine başla", self.new_topic),
                ("more", "Devam", "Sen karışmadan sürdürsünler", self.room.proceed),
                ("stop", "Dur", "İkisi de sussun", self.stop),
                ("voice", "Ses kapalı", "Sesli konuşma", self.toggle_voice)):
            b = self._word_button(text, 14)
            b.setToolTip(tip)
            b.clicked.connect(lambda _on=False, go=slot: go())
            self.buttons[key] = b
        self._bar = QWidget(self)
        row = QHBoxLayout(self._bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for key in ("log", "new", "sum", "proof", "put"):
            row.addWidget(self.buttons[key])
        self.entry.setFixedHeight(42)
        row.addWidget(self.entry, 1)
        for key in ("more", "stop", "voice"):
            row.addWidget(self.buttons[key])

        self.topics = QWidget(self.columns[debate.USER])         # nothing said yet: what could be talked about
        chips = QVBoxLayout(self.topics)
        chips.setContentsMargins(4, 0, 10, 0)
        chips.setSpacing(10)
        ask = QLabel("Bugün neyi tartışalım?")
        ask.setFont(px_font(21, QFont.Weight.Light))
        ask.setWordWrap(True)
        ask.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ask.setStyleSheet(f"background: transparent; color: {C.TEXT};")
        chips.addStretch(1)
        chips.addWidget(ask)
        chips.addSpacing(8)
        for text in TOPICS:
            b = self._word_button(text, 14, framed=True)
            b.clicked.connect(lambda _on=False, said=text: self.hear(said))
            chips.addWidget(b)
        chips.addStretch(2)

        self.near = _Picture(self)                               # the picture on the table, large
        self.near.setAutoFillBackground(True)
        colours = self.near.palette()
        colours.setColor(self.near.backgroundRole(), QColor(NIGHT))
        self.near.setPalette(colours)
        self.near.setToolTip("Yerine koymak için tıkla")
        self.near.clicked.connect(self.step_back)
        self.near.hide()

        self._reader = QTimer(self)                              # runs only while a sentence is being said
        self._reader.setInterval(90)
        self._reader.timeout.connect(self._read_along)
        self._note_gone = QTimer(self)
        self._note_gone.setSingleShot(True)
        self._note_gone.timeout.connect(lambda: self.note(""))
        self._show_state()

    def _word_button(self, text: str, px: int, framed: bool = False) -> QPushButton:
        b = QPushButton(text, self)
        b.setFont(px_font(px))
        b.setFixedHeight(38)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        edge = f"1px solid {C.BORDER}" if framed else "1px solid transparent"
        b.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.TEXT_MED}; border: {edge}; border-radius: {b.height() // 2 - 3}px; padding: 0 12px; }}"
                        f"QPushButton:hover {{ color: {C.WHITE}; background: {C.PANEL2}; }}"
                        f"QPushButton:focus {{ border-color: {C.BORDER_A}; }}")
        return b

    # ── public ────────────────────────────────────────────────────────────
    def open(self, topic: str = "", voice: bool | None = None) -> None:
        if topic and topic != self.room.topic and self.room.lines:
            self._clear()
        if voice is None and not self._asked_voice:         # opened with a click: they talk, unless switched off before
            voice = True
        if voice is not None and voice != self.voice_on:
            self.toggle_voice()                             # before the room is told: with voices it opens their Live lines
        self.room.open(topic)
        self.room.keeps = True
        debate.show(self.room)
        if self.voice_on:
            self.room.warm()
        self._place()
        self.update()

    def put(self, given) -> None:
        """A path, or a picture from the clipboard, onto the table."""
        if isinstance(given, QImage):
            if not given.isNull():
                self.room.put(picture=_pil(given), name="Yapıştırılan resim")
        elif given:
            self.room.put(given)

    def choose(self) -> None:
        self.put(QFileDialog.getOpenFileName(self, "Masaya ne koyalım?", "", "Plan, resim, belge (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff "
                                             "*.pdf *.dxf *.dwg *.rvt *.skp *.docx *.pptx *.xlsx *.odt *.txt *.md);;Bütün dosyalar (*)")[0])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasImage():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.put(files[0])
            if len(files) > 1:
                self.note("Masaya bir seferde tek dosya konur; ilkini aldım.")
        elif e.mimeData().hasImage():
            self.put(QImage(e.mimeData().imageData()))
        e.acceptProposedAction()

    def take_up(self, ident: str = "") -> None:
        """An earlier debate, the last one when none is named, goes on."""
        from core import debate_table
        row = next((r for r in debate_table.kept() if not ident or r["id"] == ident), None)
        if row is None:
            self.note("Kayıtlı bir tartışma yok.")
            return
        self._clear()
        self.room.take_up(row)
        self.consensus = self.room.consensus
        for line in self.room.lines:
            self._append(line)
        self.note("Kaldığınız yerden: konuş, yaz ya da Devam'a bas.")
        self._place()
        self.update()

    def say(self, text: str) -> None:
        if self.room.say(text):
            self.entry.clear()

    def hear(self, text: str) -> None:
        """A whole sentence of the user, spoken or written: it steers the room, is for FRIDAY, or joins the debate."""
        text = str(text or "").strip()
        name, rest = debate.order(text)
        if name == "topic":
            self.new_topic()
            if rest:
                self.say(rest)
        elif name in ("log_on", "log_off"):
            self.toggle_log(name == "log_on")
        elif name:
            self.command(name)
        elif debate.for_friday(text):
            self.stop()
            self.to_friday.emit(text)
        else:
            self.say(text)
        if name or debate.for_friday(text):
            self.entry.clear()

    def agree(self, who: str) -> None:
        """The user sides with `who`; the other one has to answer that."""
        if not self.room.lines:
            self.note("Önce bir konu ya da soru söyle.")
            return
        self.say(f"{debate.NAMES[debate.other(who)]}, bence bu noktada {debate.NAMES[who]} haklı. Buna ne diyorsun?")

    def note(self, text: str) -> None:
        self.note_text = str(text or "")
        if self.note_text:
            self._note_gone.start(int(5000 + 60 * len(self.note_text)))
        self.update(0, 0, self.width(), self._top_height())

    def command(self, name: str) -> None:
        {"continue": self.room.proceed, "summary": self.room.summarize, "stop": self.stop,
         "close": self.close_view, "voice_on": lambda: self.voice_on or self.toggle_voice(),
         "voice_off": lambda: self.voice_on and self.toggle_voice(), "proof": self.room.prove, "table_off": self.room.clear_table,
         "last": lambda: self.room.proceed() if self.room.lines else self.take_up()}.get(name, lambda: None)()

    def looking_closely(self) -> bool:
        return self._closely

    def _look_closely(self) -> None:
        if self._large is not None:
            self._closely = True
            self.near.show_image(self._large)
            self.near.raise_()

    def step_back(self) -> None:
        """Esc: the drawing goes back to its place; the next time the room closes."""
        if self._closely:
            self._closely = False
            self.near.hide()
        else:
            self.close_view()

    def stop(self) -> None:
        self.room.stop()
        self._now("", "idle")

    def new_topic(self) -> None:
        self.room.fresh()
        self._clear()
        self._place()
        self.entry.setFocus()

    def _clear(self) -> None:
        self.log.clear()
        self._table(None)
        self.consensus = None
        for column in self.columns.values():
            column.clear()
        if not self.log.isHidden():
            self._list_old()
        self._now("", "idle")
        self.update(0, 0, self.width(), self._top_height())

    def toggle_log(self, on: bool | None = None) -> None:
        self.log.setVisible(self.log.isHidden() if on is None else bool(on))
        if not self.room.lines and not self.log.isHidden():
            self._list_old()
        self._place()

    def toggle_voice(self) -> bool:
        self._asked_voice = True
        if self.voice_on:
            self._voice.muted = True
            self.room.hang_up()
            self.voice_on, self.room.voice = False, None
        else:
            self._voice = self._voice or debate.make_speaker()
            if self._voice is not None:
                self._voice.muted, self._voice._rest_until = False, 0.0
            if self._voice is None:
                self.note("Sesli konuşma için Gemini anahtarı ve hoparlör gerekli; yazıyla sürüyor.")
            self.voice_on, self.room.voice = self._voice is not None, self._voice
        self.buttons["voice"].setText("Ses açık" if self.voice_on else "Ses kapalı")
        self.update()
        return self.voice_on

    def close_view(self) -> None:
        self.room.stop()
        self.closed.emit()

    def _list_old(self) -> None:
        """With nothing said yet the transcript's place shows the earlier debates."""
        from core import debate_table
        rows = debate_table.kept()
        self.log.clear()
        self._listing = True
        if not rows:
            self.log.append(f'<p style="color:{C.TEXT_DIM}">Tartışmaların burada birikecek; istediğine geri dönebilirsin.</p>')
            return
        self.log.append(f'<p style="margin:0 0 14px 0; color:{C.TEXT_DIM}">Eski tartışmalar</p>')
        for r in rows:
            day = time.strftime("%d.%m.%Y", time.localtime(r["at"]))
            agreed = f" · uzlaşma %{r['consensus']}" if r["consensus"] >= 0 else ""
            self.log.append(f'<p style="margin:0 0 14px 0"><a style="color:{C.TEXT}; text-decoration:none" href="ac:{r["id"]}">{html.escape(r["topic"][:110])}</a><br>'
                            f'<span style="color:{C.TEXT_DIM}">{day}{agreed} · </span><a style="color:{C.TEXT_DIM}" href="sil:{r["id"]}">sil</a></p>')
        self.log.verticalScrollBar().setValue(0)

    def _followed(self, url: QUrl) -> None:
        kind, _, rest = url.toString().partition(":")
        if kind == "ac":
            self.take_up(rest)
        elif kind == "sil":
            from core import debate_table
            debate_table.forget(rest)
            self._list_old()
        elif kind in ("http", "https") and url.host() and not url.userInfo():
            QDesktopServices.openUrl(url)

    # ── events from the room ──────────────────────────────────────────────
    def _from_room(self, kind: str, data) -> None:
        try:
            self.event_sig.emit(kind, data)
        except RuntimeError:                       # the window is gone; the last words have nowhere to go
            return

    def _on_event(self, kind: str, data) -> None:
        data = data or {}
        who = data.get("who", "")
        if kind == "ready":
            self.labels.update(data.get("labels") or {})
            self.stand_in = bool(data.get("stand_in"))
            if self.stand_in:
                self.note("JARVIS için ayrı model yok, o da Gemini'yle konuşuyor. Ayarlar → Zekâ'ya ücretsiz Groq ya da NVIDIA anahtarı eklersen değişir.")
            self._show_state()
        elif kind == "thinking":
            self._now(who, "thinking")
        elif kind == "saying":
            self._now(who, "speaking")
            self._said(who, data.get("text"), float(data.get("seconds") or 0))
        elif kind == "words":                      # spoken live: the words come with the voice
            if who in self.columns:
                self.columns[who].grow(str(data.get("text") or ""))
        elif kind == "hearing":
            self._now(debate.USER, "speaking")
            mine = self.columns[debate.USER]
            mine.drop_live()
            if str(data.get("text") or "").strip():
                mine.say(" ".join(str(data["text"]).split()), dim=False)
        elif kind == "line":
            if who in debate.SPEAKERS:
                self.labels[who] = data.get("model") or self.labels[who]
            self._append(data)
            self._now("", "idle")
        elif kind == "table":
            self._table(data.get("thing"))
        elif kind == "consensus":
            self.consensus = data.get("value")
            self.update(0, 0, self.width(), self._top_height())
        elif kind == "error":
            self.note(str(data.get("text") or ""))
        elif kind in ("idle", "cut"):
            self._now("", "idle")

    def _now(self, who: str, what: str) -> None:
        self.state = {"who": who, "what": what}
        if what != "speaking":
            self._reader.stop()
        self._show_state()

    def _show_state(self) -> None:
        who, what = self.state["who"], self.state["what"]
        yours = {debate.TABLE: "masadakine bakıyorlar…", debate.PROOF: "kaynaklara bakıyorlar…", debate.SUMMARY: "özetleniyor…"}
        begun = any(not c.text.document().isEmpty() for c in self.columns.values())
        for name, column in self.columns.items():
            active = who == name and what != "idle"
            if name == debate.USER:
                waits = what == "idle" and begun
                column.set_state(yours.get(who, "") if what == "thinking" else "konuşuyorsun" if active else "söz sende" if waits else "", active or waits)
            else:
                column.set_state({"thinking": "düşünüyor…", "speaking": "konuşuyor"}[what] if active else self.labels.get(name, ""), active)
        fresh = what == "idle" and not begun
        self.topics.setVisible(fresh)
        if fresh:
            self.topics.raise_()

    def _said(self, who: str, text, seconds: float) -> None:
        if who not in debate.SPEAKERS:                       # a proof: its line is there already
            return
        text = " ".join(str(text or "").split())
        if not text:
            return
        self.words = {"who": who, "from": time.monotonic(), "seconds": seconds}
        self.columns[who].say(text, dim=seconds > 0)
        if seconds > 0:
            self._reader.start()

    def _read_along(self) -> None:
        share = (time.monotonic() - self.words["from"]) / max(0.1, self.words["seconds"])
        self.columns[self.words["who"]].light(share * 1.04)
        if share >= 1:
            self._reader.stop()

    def _table(self, thing) -> None:
        picture = None if thing is None else thing.picture
        self._lying = ("", None) if thing is None else (thing.name, None if picture is None else _small(picture))
        self._large = None if picture is None else _small(picture, 1800, 1200)
        self._closely = False
        self.near.hide()
        self.columns[debate.USER].show_picture(self._lying[1], self._picture_height())

    def _append(self, line: dict) -> None:
        """A whole line: into the column of the one who said it, and into the transcript."""
        who = line.get("who", "")
        self.columns.get(who, self.columns[debate.USER]).write(line.get("text"), who, bool(line.get("cut")), line.get("sources") or ())
        text = html.escape(str(line.get("text") or "")).replace("\n", "<br>") + (" —" if line.get("cut") else "")
        if self._listing:
            self.log.clear()                       # the list of earlier debates makes room
            self._listing = False
        for url in line.get("sources") or []:
            host = QUrl(url).host().removeprefix("www.")
            if host:
                text += f'<br><a style="color:{PROOF_COL}" href="{html.escape(url, quote=True)}">{html.escape(host)}</a>'
        name = your_name() if who == debate.USER else debate.NAMES.get(who, who)
        self.log.append(f'<p style="margin:0 0 14px 0"><span style="color:{COLOR.get(who, C.TEXT_DIM)}; font-weight:600">'
                        f'{html.escape(name)}</span><br>{text}</p>')
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _send(self) -> None:
        if self.entry.text().strip():
            self.hear(self.entry.text())

    # ── layout & input ────────────────────────────────────────────────────
    @staticmethod
    def _top_height() -> int:
        return 60

    def _picture_height(self) -> int:
        return int(max(90, min(200, self.height() * 0.22)))

    def _place(self) -> None:
        w, h, gap, top = self.width(), self.height(), 14, self._top_height()
        high, stage = h - top - 78, w - 2 * gap
        if not self.log.isHidden():
            beside = (stage - SIDE - 3 * gap) / 3 >= NARROW
            self.log.setGeometry(w - gap - SIDE if beside else gap, top, SIDE if beside else stage, high)
            if beside:
                stage -= SIDE + gap
            else:
                self.log.raise_()
        wide = (stage - 2 * gap) // 3
        for i, column in enumerate(self.columns.values()):
            column.setGeometry(gap + i * (wide + gap), top, wide, high)
        mine = self.columns[debate.USER]
        self.topics.setGeometry(8, 96, wide - 16, high - 110)
        if self._lying[1] is not None:
            mine.show_picture(self._lying[1], self._picture_height())
        self.near.setGeometry(gap, top, w - 2 * gap, high)
        inner = min(1120, w - 48)
        self._bar.setGeometry(int((w - inner) / 2), h - 60, int(inner), 44)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def showEvent(self, e):
        super().showEvent(e)
        self.columns[debate.USER].name.setText(your_name())
        self._show_state()
        self.entry.setFocus()

    def hideEvent(self, e):
        self._reader.stop()
        if not e.spontaneous() and debate._on_screen[0] is self.room:        # a window put down into the taskbar goes on talking
            debate.show(None)
            self.room.close()
        super().hideEvent(e)

    def _close_rect(self) -> QRectF:
        return QRectF(self.width() - 52, 14, 36, 36)

    def mousePressEvent(self, e):
        if self._close_rect().contains(e.position()):
            self.close_view()
        else:
            super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.step_back()
        else:
            super().keyPressEvent(e)

    # ── drawing: the strip at the top; the rest are widgets ────────────────
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(e.rect(), QColor(NIGHT))
        if e.rect().top() >= self._top_height():
            p.end()
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(px_font(14))
        middle, edge = Qt.AlignmentFlag.AlignVCenter, self.width() - 70.0
        if self.consensus is not None:
            words = f"Uzlaşma %{self.consensus}"
            wide = p.fontMetrics().horizontalAdvance(words) + 6
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(QRectF(edge - wide, 12, wide, 36), Qt.AlignmentFlag.AlignRight | middle, words)
            line = QRectF(edge - wide - 134, 28, 120, 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C.BORDER))
            p.drawRoundedRect(line, 2.5, 2.5)
            p.setBrush(QColor(PROOF_COL))
            p.drawRoundedRect(QRectF(line.x(), line.y(), max(5.0, line.width() * self.consensus / 100), 5), 2.5, 2.5)
            edge = line.x() - 18
        room = QRectF(24, 8, max(60.0, edge - 24), 44)
        if self.note_text:
            p.setPen(QColor(C.TEXT))
            p.drawText(room, int(Qt.AlignmentFlag.AlignLeft | middle) | int(Qt.TextFlag.TextWordWrap), self.note_text)
        else:
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(room, Qt.AlignmentFlag.AlignLeft | middle,
                       p.fontMetrics().elidedText(self.room.topic or "Tartışma odası", Qt.TextElideMode.ElideRight, int(room.width())))
        p.setFont(px_font(22, QFont.Weight.Light))
        p.setPen(QColor(C.TEXT_MED))
        p.drawText(self._close_rect(), Qt.AlignmentFlag.AlignCenter, "×")
        p.end()
