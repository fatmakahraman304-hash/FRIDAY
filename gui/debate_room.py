"""Tartışma Odası — JARVIS and ULTRON at one table with you (core/debate.py).

One sheet of light fills the room. On JARVIS's side it is water: slow, round, blue. On ULTRON's it is broken glass: sharp, red.
Whoever speaks takes the sheet over, in his own movement and to his own voice; where the two meet it shivers while they disagree
and calms as they agree. When you speak it bends towards you, in gold. What you put on the table hangs above it as a small picture. What is being said stands under it, word by word with the
voice. Everything else keeps out of the way: one line to write in, a few quiet words as buttons, the transcript when asked for.

Qt-thread only. The room's worker threads reach this widget through `event_sig`.
"""
from __future__ import annotations

import html
import math
import time

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QDesktopServices, QFont, QFontMetricsF, QGuiApplication, QImage, QKeySequence, QLinearGradient,
                         QPainter, QPainterPath, QPen, QPolygonF)
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QPushButton, QTextBrowser, QWidget

from core import debate
from gui.style import px_font, scroll_css
from gui.theme import C

JARVIS_COL, ULTRON_COL, USER_COL = "#58b8ff", "#ff3a4c", "#ffd27a"
PROOF_COL = "#8fe0b8"
COLOR = {debate.PROOF: PROOF_COL, debate.JARVIS: JARVIS_COL, debate.ULTRON: ULTRON_COL, debate.USER: USER_COL}
NIGHT = "#05060b"
TOPICS = ("Yapay zekâ mimarın yerini alır mı?", "Beton mu, ahşap mı?", "Mars'ta ilk ev nasıl olmalı?")
LINES, POINTS = 30, 110
FADE = (np.arange(256) * 0.70).astype(np.uint8)              # rounded down, so that nothing stays behind for ever


def _mix(a: str, b: str, k: float) -> QColor:
    a, b = QColor(a), QColor(b)
    return QColor(*(int(x + (y - x) * k) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def _alpha(color, a: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _saw(z):
    """A wave with corners, -1 to 1."""
    return 2 * np.abs(2 * (z % 1.0) - 1) - 1


class Silk:
    """The sheet of light. `step` moves it, `image` is its picture, at half the size of the room: soft, and light work."""

    def __init__(self):
        self.x = np.linspace(0.0, 1.0, POINTS)
        self.u = np.linspace(-1.0, 1.0, LINES)[:, None]
        self.hold = np.sin(np.pi * self.x) ** 0.55              # gathered at both ends, open in the middle
        self.t = self.seam_phase = 0.0
        self.seam, self.loud = 0.5, {debate.JARVIS: 0.0, debate.ULTRON: 0.0, debate.USER: 0.0}
        self.tension, self.stir = 0.6, 0.0
        self.image: QImage | None = None
        self._poly = QPolygonF([QPointF()] * POINTS)
        view = self._poly.data()
        view.setsize(POINTS * 16)
        self._xy = np.frombuffer(view, dtype=np.float64).reshape(POINTS, 2)

    def step(self, dt: float, who: str, what: str, level: float, user: float, tension: float) -> None:
        self.t += dt
        soft = 1 - math.exp(-dt * 3.2)
        quick = 1 - math.exp(-dt * 11)
        target = {debate.JARVIS: 0.76, debate.ULTRON: 0.24}.get(who, 0.5) if what != "idle" else 0.5 + 0.05 * math.sin(self.t * 0.5)
        if what == "thinking":
            target = 0.5 + (target - 0.5) * 0.45
        self.seam += (target - self.seam) * soft
        for name in self.loud:
            now = level if name == who and what == "speaking" else user if name == debate.USER else 0.0
            self.loud[name] += (now - self.loud[name]) * quick
        self.tension += (tension - self.tension) * soft
        self.stir += ((1.0 if what == "thinking" else 0.0) - self.stir) * soft

    def heights(self) -> np.ndarray:
        """Where every line runs, as a share of the height."""
        x, u, t = self.x, self.u, self.t
        side = 1 / (1 + np.exp(-(x - self.seam) / 0.045))                     # 0 is JARVIS's, 1 is ULTRON's
        j, k, me = self.loud[debate.JARVIS], self.loud[debate.ULTRON], self.loud[debate.USER]
        water = np.sin(7.0 * x - 1.1 * t + 1.3 * u) + 0.55 * np.sin(14.5 * x + 1.6 * t - 2.1 * u) + 0.8 * j * np.sin(27 * x - 6 * t + 1.1 * u)
        glass = _saw(2.6 * x + 0.16 * t + 0.21 * u) + 0.6 * _saw(6.4 * x - 0.31 * t + 0.4 * u) + 1.1 * k * _saw(15 * x - 1.4 * t - 0.5 * u)
        wave = (1 - side) * water * (0.055 + 0.13 * j) + side * glass * (0.050 + 0.14 * k)
        near = np.exp(-(((x - self.seam) / 0.07) ** 2))
        wave = wave + near * self.tension * 0.030 * np.sin(95 * x + 17 * t + 9 * u) + self.stir * 0.012 * np.sin(40 * x - 9 * t + 4 * u)
        well = np.exp(-(((x - 0.5) / 0.13) ** 2))
        bend = well * me * (0.27 + 0.05 * np.sin(9 * t + 3 * u))
        return 0.5 + self.hold * (u * (0.17 + 0.05 * max(j, k)) + wave) + bend

    def colours(self) -> QBrush:
        s, me = self.seam, min(1.0, self.loud[debate.USER] * 1.6)
        grad = QLinearGradient(0, 0, self.image.width(), 0)
        meet = _mix(_mix(JARVIS_COL, ULTRON_COL, 0.5).name(), "#ffffff", 0.45)
        stops = [(0.0, _alpha(JARVIS_COL, 0)), (0.10, _alpha(JARVIS_COL, .9)), (s - 0.10, QColor(JARVIS_COL)), (s, meet),
                 (s + 0.10, QColor(ULTRON_COL)), (0.90, _alpha(ULTRON_COL, .9)), (1.0, _alpha(ULTRON_COL, 0))]
        for at, colour in stops:
            gold = me * math.exp(-(((at - 0.5) / 0.22) ** 2))
            c = _mix(colour.name(), USER_COL, gold)
            c.setAlphaF(colour.alphaF())
            grad.setColorAt(max(0.0, min(1.0, at)), c)
        grad.setColorAt(0.5, _mix(meet.name() if abs(s - .5) < .1 else (JARVIS_COL if s > .5 else ULTRON_COL), USER_COL, me))
        return QBrush(grad)

    def draw(self, w: int, h: int) -> QImage:
        if self.image is None or (self.image.width(), self.image.height()) != (w, h):
            self.image = QImage(w, h, QImage.Format.Format_RGB32)
            self.image.fill(0)
        bits = self.image.bits()
        bits.setsize(self.image.sizeInBytes())
        seen = np.frombuffer(bits, dtype=np.uint8)
        np.take(FADE, seen, out=seen, mode="clip")                           # the last moment fades instead of vanishing
        p = QPainter(self.image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.colours(), 1.0))                                  # any wider costs five times as much
        rows = self.heights() * h
        self._xy[:, 0] = self.x * w
        for i in range(LINES):
            self._xy[:, 1] = rows[i]
            p.setOpacity(0.20 + 0.55 * (1 - abs(float(self.u[i, 0]))) ** 1.4)
            p.drawPolyline(self._poly)
        p.end()
        return self.image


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
        self._large: QImage | None = None               # the same picture, looked at closely
        self._lying_at, self._closely = QRectF(), False
        self._lying: tuple = ("", None)                 # name and small picture of what is on the table
        self.event_sig.connect(self._on_event)
        self.labels = {debate.JARVIS: "", debate.ULTRON: ""}
        self.stand_in = False
        self.state = {"who": "", "what": "idle"}       # what: thinking | speaking | idle
        self.consensus: int | None = None
        self.note_text, self._note_until = "", 0.0
        self.voice_on = False
        self._voice = None
        self._asked_voice = False
        self.words = {"who": "", "text": "", "from": 0.0, "seconds": 1.0}       # what stands under the sheet
        self.silk = Silk()
        self._last = time.monotonic()
        self._wrapped: tuple = ((), [])

        self.log = QTextBrowser(self)
        self.log.setOpenLinks(False)
        self.log.anchorClicked.connect(self._followed)
        self.log.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.log.setFont(px_font(14))
        self.log.setStyleSheet(f"QTextBrowser {{ background: {C.PANEL}; color: {C.TEXT}; border: none; border-radius: 14px; padding: 14px 12px; }}"
                               + scroll_css())
        self.log.hide()

        self.entry = _Entry(self)
        self.entry.setAcceptDrops(False)                # a file dropped on it is for the room
        self.entry.given.connect(self.put)
        self.entry.setPlaceholderText("Konuş ya da yaz…")
        self.entry.setFont(px_font(15))
        self.entry.setStyleSheet(
            f"QLineEdit {{ background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 21px; padding: 0 20px; }}"
            f"QLineEdit:focus {{ border-color: {C.BORDER_A}; }}")
        self.entry.returnPressed.connect(self._send)
        self.buttons = {}
        for key, text, tip, slot in (
                ("log", "Döküm", "Konuşulanların tamamı ve eski tartışmalar", self.toggle_log),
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
        self.topics = QWidget(self)
        chips = QHBoxLayout(self.topics)
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(10)
        chips.addStretch(1)
        for text in TOPICS:
            b = self._word_button(text, 15, framed=True)
            b.clicked.connect(lambda _on=False, said=text: self.hear(said))
            chips.addWidget(b)
        chips.addStretch(1)

        self._anim = QTimer(self)
        self._anim.setTimerType(Qt.TimerType.PreciseTimer)
        self._anim.setInterval(33)
        self._anim.timeout.connect(self._tick)

    def _word_button(self, text: str, px: int, framed: bool = False) -> QPushButton:
        b = QPushButton(text, self)
        b.setFont(px_font(px))
        b.setFixedHeight(38)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        edge = f"1px solid {C.BORDER}" if framed else "1px solid transparent"
        b.setStyleSheet(f"QPushButton {{ background: transparent; color: {C.TEXT_MED}; border: {edge}; border-radius: 19px; padding: 0 14px; }}"
                        f"QPushButton:hover {{ color: {C.WHITE}; background: {C.PANEL2}; }}"
                        f"QPushButton:focus {{ border-color: {C.BORDER_A}; }}")
        return b

    # ── public ────────────────────────────────────────────────────────────
    def open(self, topic: str = "", voice: bool | None = None) -> None:
        if topic and topic != self.room.topic and self.room.lines:
            self._clear()
        self.room.open(topic)
        self.room.keeps = True
        debate.show(self.room)
        if voice is None and not self._asked_voice:         # opened with a click: they talk, unless switched off before
            voice = True
        if voice is not None and voice != self.voice_on:
            self.toggle_voice()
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
        last = self.room.lines[-1]
        self._words(last["who"], last["text"], 0)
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

    def note(self, text: str) -> None:
        self.note_text, self._note_until = str(text or ""), time.monotonic() + 5 + 0.06 * len(str(text or ""))
        self.update()

    def command(self, name: str) -> None:
        {"continue": self.room.proceed, "summary": self.room.summarize, "stop": self.stop,
         "close": self.close_view, "voice_on": lambda: self.voice_on or self.toggle_voice(),
         "voice_off": lambda: self.voice_on and self.toggle_voice(), "proof": self.room.prove, "table_off": self.room.clear_table,
         "last": lambda: self.room.proceed() if self.room.lines else self.take_up()}.get(name, lambda: None)()

    def looking_closely(self) -> bool:
        return self._closely

    def step_back(self) -> None:
        """Esc: the drawing goes back to its place; the next time the room closes."""
        if self._closely:
            self._closely = False
            self.update()
        else:
            self.close_view()

    def stop(self) -> None:
        self.room.stop()
        self.state = {"who": "", "what": "idle"}
        self.update()

    def new_topic(self) -> None:
        self.room.fresh()
        self._clear()
        self._place()
        self.entry.setFocus()

    def _clear(self) -> None:
        self.log.clear()
        self._lying, self._large, self._closely = ("", None), None, False
        self.consensus = None
        if not self.log.isHidden():
            self._list_old()
        self.words = {"who": "", "text": "", "from": 0.0, "seconds": 1.0}
        self.state = {"who": "", "what": "idle"}

    def toggle_log(self, on: bool | None = None) -> None:
        self.log.setVisible(self.log.isHidden() if on is None else bool(on))
        if not self.room.lines and not self.log.isHidden():
            self._list_old()
        self._place()
        self.update()

    def toggle_voice(self) -> bool:
        self._asked_voice = True
        if self.voice_on:
            self._voice.muted = True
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
        elif kind == "thinking":
            self.state = {"who": who, "what": "thinking"}
        elif kind == "saying":
            self.state = {"who": who, "what": "speaking"}
            self._words(who, data.get("text"), data.get("seconds"))
        elif kind == "hearing":
            self.state = {"who": debate.USER, "what": "idle"}
            self._words(debate.USER, data.get("text"), 0)
        elif kind == "line":
            self._append(data)
            if who in debate.SPEAKERS:
                self.labels[who] = data.get("model") or self.labels[who]
            elif who in (debate.TABLE, debate.PROOF):
                self.state = {"who": "", "what": "idle"}
            elif who == debate.USER:
                self._words(who, data.get("text"), 0)
            else:
                self.state = {"who": "", "what": "idle"}
                self._words(who, data.get("text"), 0)
        elif kind == "table":
            thing = data.get("thing")
            self._lying = ("", None) if thing is None else (thing.name, _small(thing.picture) if thing.picture is not None else None)
            self._large = _small(thing.picture, 1800, 1200) if thing is not None and thing.picture is not None else None
            self._closely = False
        elif kind == "consensus":
            self.consensus = data.get("value")
        elif kind == "error":
            self.note(str(data.get("text") or ""))
        elif kind in ("idle", "cut"):
            self.state = {"who": "", "what": "idle"}
        self._place_topics()
        self.update()

    def _words(self, who: str, text, seconds) -> None:
        self.words = {"who": who, "text": " ".join(str(text or "").split()), "from": time.monotonic(), "seconds": float(seconds or 0)}

    def _append(self, line: dict) -> None:
        who = line.get("who", "")
        text = html.escape(str(line.get("text") or "")).replace("\n", "<br>") + (" —" if line.get("cut") else "")
        if self._listing:
            self.log.clear()                       # the list of earlier debates makes room
            self._listing = False
        for url in line.get("sources") or []:
            host = QUrl(url).host().removeprefix("www.")
            if host:
                text += f'<br><a style="color:{PROOF_COL}" href="{html.escape(url, quote=True)}">{html.escape(host)}</a>'
        self.log.append(f'<p style="margin:0 0 14px 0"><span style="color:{COLOR.get(who, C.TEXT_DIM)}; font-weight:600">'
                        f'{debate.NAMES.get(who, who)}</span><br>{text}</p>')
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _send(self) -> None:
        if self.entry.text().strip():
            self.hear(self.entry.text())

    # ── layout & input ────────────────────────────────────────────────────
    def _stage(self) -> QRectF:
        """What the transcript leaves free."""
        side = min(400, self.width() * 0.42) if not self.log.isHidden() else 0
        return QRectF(0, 0, self.width() - side, self.height())

    def _place(self) -> None:
        w, h = self.width(), self.height()
        s = self._stage()
        self.log.setGeometry(int(s.width()), 66, int(w - s.width() - 16), int(h - 66 - 84))
        inner = min(1120, w - 48)
        self._bar.setGeometry(int((w - inner) / 2), h - 64, int(inner), 44)
        self.topics.setGeometry(int(s.left() + 16), int(h * 0.80), int(s.width() - 32), 44)
        self._place_topics()

    def _place_topics(self) -> None:
        fresh = not self.words["text"] and not self.room.lines and self.state["what"] == "idle"
        self.topics.setVisible(fresh and self._stage().width() >= 860)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def showEvent(self, e):
        super().showEvent(e)
        self._last = time.monotonic()
        self._anim.start()
        self.entry.setFocus()

    def hideEvent(self, e):
        self._anim.stop()
        if not e.spontaneous() and debate._on_screen[0] is self.room:        # a window put down into the taskbar goes on talking
            debate.show(None)
            self.room.stop()
        super().hideEvent(e)

    def _close_rect(self) -> QRectF:
        return QRectF(self.width() - 52, 14, 36, 36)

    def mousePressEvent(self, e):
        if self._close_rect().contains(e.position()):
            self.close_view()
        elif self._closely or (self._large is not None and self._lying_at.contains(e.position())):
            self._closely = not self._closely           # a click brings the drawing near, another puts it back
            self.update()
        else:
            super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.step_back()
        else:
            super().keyPressEvent(e)

    # ── drawing ───────────────────────────────────────────────────────────
    def _tick(self) -> None:
        now = time.monotonic()
        dt, self._last = min(0.1, now - self._last), now
        who, what = self.state["who"], self.state["what"]
        level = self._voice.level if self._voice is not None else 0.0
        if what == "speaking" and level < 0.05 and now - self.words["from"] < self.words["seconds"]:      # they write: the sheet reads along
            level = 0.34 + 0.22 * math.sin(now * 7.3) * math.sin(now * 2.9)
        me = min(1.0, self.room.mic_level * 3)
        if self.words["who"] == debate.USER and now - self.words["from"] < 1.2:
            me = max(me, 0.55)
        elif what != "idle":
            me = 0.0
        self.room.mic_level *= 0.8
        tension = 0.6 if self.consensus is None else 1 - self.consensus / 100
        self.silk.step(dt, who, what, level, me, tension)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        s = self._stage()
        p.fillRect(self.rect(), QColor(NIGHT))
        scale = 0.5 if w * h < 2_400_000 else 0.4
        sheet = QRectF(s.left(), h * 0.09, s.width(), h * 0.60)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.drawImage(sheet, self.silk.draw(max(80, int(sheet.width() * scale)), max(60, int(sheet.height() * scale))))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._table(p, s, h)
        self._names(p, s, h)
        if self._closely and self._large is not None:
            self._near(p, s, h)
        self._said(p, s, h)
        self._top(p, w)
        p.end()

    def _table(self, p: QPainter, s: QRectF, h: float) -> None:
        """What lies on the table, top left; its name under it."""
        name, small = self._lying
        if not name:
            return
        x, y, bottom = 34.0, 62.0, 62.0
        if small is not None:
            high = min(h * 0.19, 170.0)
            wide = min(high * small.width() / max(1, small.height()), s.width() * 0.26)
            high = wide * small.height() / max(1, small.width())
            box, shape = QRectF(x, y, wide, high), QPainterPath()
            shape.addRoundedRect(box, 10, 10)
            p.save()
            p.setClipPath(shape)
            p.drawImage(box, small)
            p.restore()
            bottom, self._lying_at = y + high + 6, box
        if name == self.room.topic:                       # it is written above already
            return
        p.setFont(px_font(13))
        p.setPen(QColor(C.TEXT_MED))
        p.drawText(QRectF(x, bottom, max(180.0, s.width() * 0.26), 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, int(max(180.0, s.width() * 0.26))))

    def _near(self, p: QPainter, s: QRectF, h: float) -> None:
        big, room = self._large, QRectF(s.left() + 34, 60, s.width() - 68, h * 0.66 - 60)
        k = min(room.width() / big.width(), room.height() / big.height())
        box = QRectF(0, 0, big.width() * k, big.height() * k)
        box.moveCenter(room.center())
        p.fillRect(QRectF(s.left(), 52, s.width(), h * 0.70 - 52), _alpha(NIGHT, 0.86))
        p.drawImage(box, big)

    def _names(self, p: QPainter, s: QRectF, h: float) -> None:
        size = max(20, min(40, s.width() * 0.026))
        for who, left in ((debate.JARVIS, True), (debate.ULTRON, False)):
            active = self.state["who"] == who
            r = QRectF(s.left() + 34, h * 0.60, s.width() - 68, size * 1.3)
            side = Qt.AlignmentFlag.AlignLeft if left else Qt.AlignmentFlag.AlignRight
            p.setFont(px_font(size, QFont.Weight.Light))
            p.setPen(_alpha(_mix(COLOR[who], "#ffffff", .35 if active else 0), 1.0 if active else 0.62))
            p.drawText(r, side | Qt.AlignmentFlag.AlignVCenter, debate.NAMES[who])
            state = {"thinking": "düşünüyor", "speaking": "konuşuyor"}.get(self.state["what"], "") if active else ""
            p.setFont(px_font(13))
            p.setPen(QColor(C.TEXT_MED if state else C.TEXT_DIM))
            p.drawText(r.translated(0, size * 1.3), side | Qt.AlignmentFlag.AlignTop, state or self.labels.get(who, ""))

    def _wrap(self, text: str, font: QFont, width: float) -> list:
        """[(word, x, row)], centred; measured once for each sentence."""
        key = (text, font.pixelSize(), int(width))
        if self._wrapped[0] == key:
            return self._wrapped[1]
        fm = QFontMetricsF(font)
        gap, rows, row, at = fm.horizontalAdvance(" "), [], [], 0.0
        for word in text.split():
            wide = fm.horizontalAdvance(word)
            if row and at + wide > width:
                rows.append((row, at - gap))
                row, at = [], 0.0
            row.append((word, at))
            at += wide + gap
        rows.append((row, at - gap))
        placed = [(word, (width - total) / 2 + x, n) for n, (row, total) in enumerate(rows) for word, x in row]
        self._wrapped = (key, placed)
        return placed

    def _said(self, p: QPainter, s: QRectF, h: float) -> None:
        now = time.monotonic()
        text, who = self.words["text"], self.words["who"]
        busy = {debate.TABLE: "Masadakine bakıyorlar…", debate.PROOF: "Kaynaklara bakıyorlar…", debate.SUMMARY: "Özetleniyor…"}
        if self.state["what"] == "thinking" and self.state["who"] in busy:
            text, who = busy[self.state["who"]], ""
        top, room = h * 0.715, h - 84 - h * 0.715
        width = min(860.0, s.width() - 60)
        left = s.center().x() - width / 2
        if not text:
            if self.room.lines or self.state["what"] != "idle":
                return
            p.setFont(px_font(30, QFont.Weight.Light))
            p.setPen(QColor(C.TEXT))
            p.drawText(QRectF(left, top, width, 44), Qt.AlignmentFlag.AlignCenter, "Bugün neyi tartışalım?")
            return
        for px in (27, 24, 21, 18, 16, 14):               # as large as the room under the sheet allows
            font = px_font(px, QFont.Weight.Normal)
            words = self._wrap(text, font, width)
            if (words[-1][2] + 1) * px * 1.42 <= room - 24:
                break
        if who not in debate.SPEAKERS:                    # their own names light up already
            p.setFont(px_font(13, QFont.Weight.DemiBold))
            p.setPen(QColor(COLOR.get(who, C.TEXT_DIM)))
            p.drawText(QRectF(left, top - 6, width, 20), Qt.AlignmentFlag.AlignCenter, debate.NAMES.get(who, ""))
        p.setFont(font)
        if not who:
            share = 9.0
        else:
            share = (now - self.words["from"]) / self.words["seconds"] if self.words["seconds"] > 0 else 9.0
        letters, total = 0, max(1, len(text))
        ink = _mix(COLOR.get(who, C.TEXT), "#ffffff", 0.80)
        for word, x, row in words:
            lit = max(0.0, min(1.0, (share * total * 1.04 - letters) / 6))
            letters += len(word) + 1
            p.setPen(_alpha(ink, 0.20 + 0.80 * lit))
            p.drawText(QPointF(left + x, top + 24 + px * (1.0 + 1.42 * row)), word)

    def _top(self, p: QPainter, w: int) -> None:
        now = time.monotonic()
        p.setFont(px_font(14))
        fm = p.fontMetrics()
        note = self.note_text if now < self._note_until else ""
        left = note or self.room.topic
        right = "" if self.consensus is None else f"Uzlaşma %{self.consensus}"
        edge = w - 72
        if right:
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(QRectF(edge - 160, 14, 160, 36), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right)
            edge -= 180
        p.setPen(QColor(C.TEXT if note else C.TEXT_DIM))
        room = QRectF(34, 14, max(60, edge - 34), 54 if note else 36)
        if note:
            p.drawText(room, Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, note)
        else:
            p.drawText(room, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fm.elidedText(left, Qt.TextElideMode.ElideRight, int(room.width())))
        r = self._close_rect()
        p.setFont(px_font(22, QFont.Weight.Light))
        p.setPen(QColor(C.TEXT_MED))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "×")
