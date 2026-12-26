"""Tartışma Odası — the room where JARVIS and FRIDAY argue with you (core/debate.py).

Left: the two of them as light orbs, blue JARVIS and amber FRIDAY, each with the
model that is its brain written underneath; the one thinking spins, the one
talking pulses. Right: the transcript. Top: the room's state and a consensus
bar. Bottom: type (or just talk — the voice session forwards your words here),
Devam for another round without you, Özetle, Dur, and the voice switch.

Qt-thread only. The room's worker thread reaches this widget through `event_sig`.
"""
from __future__ import annotations

import html
import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import (QHBoxLayout, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout,
                             QWidget)

from core import debate
from gui.style import btn_css, px_font
from gui.theme import C

JARVIS_COL = "#3fb8ff"
FRIDAY_COL = "#ffa040"
TAG_COL = {debate.USER: C.TEXT_DIM, debate.JARVIS: JARVIS_COL, debate.FRIDAY: FRIDAY_COL,
           debate.SUMMARY: C.GREEN}


class DebateRoomView(QWidget):
    event_sig = pyqtSignal(str, object)
    closed = pyqtSignal()

    def __init__(self, parent=None, room: debate.DebateRoom | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.room = room or debate.DebateRoom()
        self.room.on_event = lambda kind, data: self.event_sig.emit(kind, data)
        self.event_sig.connect(self._on_event)
        self.labels = {debate.JARVIS: "bağlanıyor…", debate.FRIDAY: "bağlanıyor…"}
        self.stand_in = False
        self.state = {"who": "", "what": "idle"}       # what: thinking | speaking | idle
        self.consensus: int | None = None
        self.stats = {"chars": 0, "tokens": 0, "turns": 0}
        self.note = ""
        self.voice_on = False
        self._t0 = time.monotonic()

        self.log = QTextBrowser(self)
        self.log.setOpenLinks(False)
        self.log.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.log.setFont(px_font(13))
        self.log.setStyleSheet(
            f"QTextBrowser {{ background: transparent; color: {C.TEXT}; border: none; }}"
            f"QScrollBar:vertical {{ background: transparent; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {C.BORDER_A}; border-radius: 3px; }}")
        self.log.document().setDefaultStyleSheet(
            "td { padding: 4px 6px; vertical-align: top; }"
            ".tag { font-weight: bold; letter-spacing: 1px; font-size: 11px; }")

        self.entry = QLineEdit(self)
        self.entry.setPlaceholderText('Yazın ya da konuşun: "Friday, sen ne düşünüyorsun?"')
        self.entry.setFont(px_font(14))
        self.entry.setStyleSheet(
            f"QLineEdit {{ background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER_B};"
            f" border-radius: 3px; padding: 6px 12px; }}")
        self.entry.returnPressed.connect(self._send)
        self.buttons = {}
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.entry, 1)
        for key, text, kind, slot in (
                ("send", "Gönder", "primary", self._send),
                ("more", "Devam", "choice", self.room.proceed),
                ("sum", "Özetle", "choice", self.room.summarize),
                ("stop", "Dur", "dim", self.stop),
                ("voice", "Ses: kapalı", "off", self.toggle_voice)):
            b = QPushButton(text, self)
            b.setFont(px_font(13, QFont.Weight.DemiBold))
            b.setFixedHeight(36)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(btn_css(kind, "center"))
            b.clicked.connect(slot)
            row.addWidget(b)
            self.buttons[key] = b
        self._bar = QWidget(self)
        self._bar.setLayout(row)

        self._anim = QTimer(self)
        self._anim.setInterval(33)
        self._anim.timeout.connect(self.update)

    # ── public ────────────────────────────────────────────────────────────
    def open(self, topic: str = "", voice: bool | None = None) -> None:
        if topic and topic != self.room.topic and self.room.lines:
            self.room.lines.clear()
            self.log.clear()
            self.consensus = None
        self.room.open(topic)
        if voice is not None and voice != self.voice_on:
            self.toggle_voice()
        self.update()

    def say(self, text: str) -> None:
        if self.room.say(text):
            self.entry.clear()

    def command(self, name: str) -> None:
        {"continue": self.room.proceed, "summary": self.room.summarize, "stop": self.stop,
         "close": self.close_view, "voice_on": lambda: self.voice_on or self.toggle_voice(),
         "voice_off": lambda: self.voice_on and self.toggle_voice()}.get(name, lambda: None)()

    def stop(self) -> None:
        self.room.stop()
        debate.stop_voice()
        self.state = {"who": "", "what": "idle"}
        self.note = "Durduruldu."
        self.update()

    def toggle_voice(self) -> bool:
        if self.voice_on:
            self.voice_on, self.room.speak = False, None
            debate.stop_voice()
        else:
            speaker = debate.make_speaker()
            if speaker is None:
                self.note = "Sesli okuma için Gemini anahtarı ve hoparlör gerekli — yazıyla devam."
            self.voice_on, self.room.speak = speaker is not None, speaker
        b = self.buttons["voice"]
        b.setText("Ses: açık" if self.voice_on else "Ses: kapalı")
        b.setStyleSheet(btn_css("on" if self.voice_on else "off", "center"))
        self.update()
        return self.voice_on

    def close_view(self) -> None:
        self.room.stop()
        debate.stop_voice()
        self.closed.emit()

    # ── events from the room (Qt thread via signal) ──────────────────────
    def _on_event(self, kind: str, data) -> None:
        data = data or {}
        if kind == "ready":
            self.labels.update(data.get("labels") or {})
            self.stand_in = bool(data.get("stand_in"))
        elif kind == "thinking":
            self.state = {"who": data.get("who", ""), "what": "thinking"}
            self.note = ""
            self.labels.update(self.room.labels())
        elif kind == "speaking":
            self.state = {"who": data.get("who", ""), "what": "speaking"}
        elif kind == "quiet":
            self.state = {"who": "", "what": "idle"}
        elif kind == "line":
            self._append(data)
            self.stats = data.get("stats") or self.stats
            if data.get("who") in (debate.JARVIS, debate.FRIDAY) and self.state["what"] == "thinking":
                self.state = {"who": data["who"], "what": "speaking"}
        elif kind == "consensus":
            self.consensus = data.get("value")
        elif kind == "error":
            self.note = str(data.get("text") or "")
        elif kind == "idle":
            self.state = {"who": "", "what": "idle"}
        self.update()

    def _append(self, line: dict) -> None:
        who = line.get("who", "")
        text = html.escape(str(line.get("text") or "")).replace("\n", "<br>")
        if who == debate.USER:
            text = f"<i>{text}</i>"
        color = TAG_COL.get(who, C.TEXT)
        body_col = C.TEXT_MED if who == debate.USER else C.TEXT
        self.log.append(
            f'<table width="100%" cellspacing="0"><tr>'
            f'<td width="70"><span class="tag" style="color:{color}">{debate.NAMES.get(who, who)}</span></td>'
            f'<td style="color:{body_col}">{text}</td></tr></table>')
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _send(self) -> None:
        self.say(self.entry.text())

    # ── layout & input ────────────────────────────────────────────────────
    def _split(self) -> float:
        return self.width() * (0.52 if self.width() >= 900 else 0.0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w, h = self.width(), self.height()
        x = self._split()
        if x:
            self.log.setGeometry(int(x + 20), 70, int(w - x - 40), int(h - 70 - 76))
        else:                                       # narrow: orbs on top, transcript under
            self.log.setGeometry(16, int(h * 0.42), w - 32, int(h * 0.58 - 76))
        self._bar.setGeometry(16, h - 60, w - 32, 44)

    def showEvent(self, e):
        super().showEvent(e)
        self._anim.start()
        self.entry.setFocus()

    def hideEvent(self, e):
        self._anim.stop()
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
            self.close_view()
        else:
            super().keyPressEvent(e)

    # ── drawing ───────────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        g = QRadialGradient(QPointF(w * 0.28, h * 0.5), max(w, h) * 0.8)
        g.setColorAt(0, QColor("#0a1d2c"))
        g.setColorAt(1, QColor(C.DARK))
        p.fillRect(self.rect(), g)
        self._top(p, w)
        split = self._split()
        stage = QRectF(0, 62, split or w, (h - 62 - 76) if split else h * 0.42 - 82)
        if split:
            line = QColor(C.BORDER_B)
            line.setAlpha(60)
            p.setPen(QPen(line, 1))
            p.drawLine(QPointF(split, 62), QPointF(split, h - 76))
        self._stage(p, stage)
        p.setPen(QPen(QColor(C.BORDER_A), 1))
        p.drawLine(QPointF(0, h - 72), QPointF(w, h - 72))
        p.end()

    def _top(self, p: QPainter, w: int) -> None:
        bar = QColor(C.PANEL)
        bar.setAlpha(200)
        p.fillRect(QRectF(0, 0, w, 62), bar)
        p.setPen(QPen(QColor(C.ACC), 1))
        p.drawLine(QPointF(0, 62), QPointF(w, 62))
        p.setFont(px_font(15, QFont.Weight.Bold, spacing=4.0))
        p.setPen(QColor(C.PRI))
        p.drawText(QRectF(22, 0, 260, 62), Qt.AlignmentFlag.AlignVCenter, "TARTIŞMA ODASI")
        who, what = self.state["who"], self.state["what"]
        chip = ({"thinking": f"{debate.NAMES.get(who, '')} DÜŞÜNÜYOR",
                 "speaking": f"{debate.NAMES.get(who, '')} KONUŞUYOR"}.get(what)
                or ("SÖZ SİZDE" if self.room.lines else "KONU BEKLENİYOR"))
        col = QColor(JARVIS_COL if who == debate.JARVIS else FRIDAY_COL if who == debate.FRIDAY else C.TEXT_DIM)
        p.setFont(px_font(10, QFont.Weight.Bold, spacing=1.6))
        cw = 30 + 7.2 * len(chip)
        r = QRectF(238, 19, cw, 24)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(col, 1.2))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(col)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, chip)
        # consensus
        right = w - 70
        if w >= 760:
            bx = right - 320
            p.setFont(px_font(10, QFont.Weight.Bold, spacing=1.6))
            p.setPen(QColor(C.TEXT_DIM))
            p.drawText(QRectF(bx, 10, 80, 20), Qt.AlignmentFlag.AlignVCenter, "UZLAŞMA")
            track = QRectF(bx + 80, 17, 150, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C.BAR_BG))
            p.drawRoundedRect(track, 3, 3)
            if self.consensus is not None:
                v = self.consensus / 100
                fill = QColor(C.GREEN if v >= 0.66 else C.ACC if v >= 0.33 else C.RED)
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(track.left(), track.top(), track.width() * v, 6), 3, 3)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(C.TEXT))
            p.drawText(QRectF(track.right() + 8, 10, 60, 20), Qt.AlignmentFlag.AlignVCenter,
                       "—" if self.consensus is None else f"%{self.consensus}")
            p.setFont(px_font(10, mono=True))
            p.setPen(QColor(C.TEXT_DIM))
            s = self.stats
            p.drawText(QRectF(bx, 34, 320, 18), Qt.AlignmentFlag.AlignVCenter,
                       f"~{s['tokens']} token · {s['chars']} karakter · {s['turns']} tur")
        r = self._close_rect()
        p.setPen(QPen(QColor(C.BORDER_B), 1.3))
        p.drawEllipse(r)
        p.setFont(px_font(17, QFont.Weight.Bold))
        p.setPen(QColor(C.TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "×")

    def _stage(self, p: QPainter, r: QRectF) -> None:
        t = time.monotonic() - self._t0
        rad = max(40.0, min(r.width() * 0.17, r.height() * 0.28))
        cy = r.top() + r.height() * 0.46
        for who, fx, col in ((debate.JARVIS, 0.29, JARVIS_COL), (debate.FRIDAY, 0.71, FRIDAY_COL)):
            c = QPointF(r.left() + r.width() * fx, cy)
            active = self.state["who"] == who
            what = self.state["what"] if active else "idle"
            self._orb(p, c, rad, QColor(col), what, t + (0 if who == debate.JARVIS else 1.3))
            p.setFont(px_font(12, QFont.Weight.Bold, spacing=4.0))
            p.setPen(QColor(col))
            p.drawText(QRectF(c.x() - 120, c.y() + rad * 1.22, 240, 20), Qt.AlignmentFlag.AlignCenter,
                       debate.NAMES[who])
            p.setFont(px_font(10, mono=True))
            p.setPen(QColor(C.TEXT_DIM))
            p.drawText(QRectF(c.x() - 140, c.y() + rad * 1.22 + 20, 280, 16), Qt.AlignmentFlag.AlignCenter,
                       self.labels.get(who, ""))
        if cy + rad * 1.22 + 40 > r.bottom() - 38:     # no room under the orbs (narrow window)
            if self.note:
                self._note_line(p, QRectF(r.left() + 20, r.bottom() - 4, r.width() - 40, 20))
            return
        hint = self.note or ("JARVIS için ayrı beyin yok — ücretsiz NVIDIA anahtarı eklersen farklı model olur."
                             if self.stand_in else "mikrofon açık · konuşun, yazın ya da sözü kesin")
        p.setFont(px_font(11))
        p.setPen(QColor(C.ACC if (self.note or self.stand_in) else C.TEXT_DIM))
        p.drawText(QRectF(r.left() + 20, r.bottom() - 30, r.width() - 40, 22), Qt.AlignmentFlag.AlignCenter, hint)
        line = QColor(C.TEXT_DIM)
        line.setAlpha(90)
        p.setPen(QPen(line, 1))
        p.drawLine(QPointF(r.center().x() - r.width() * 0.25, r.bottom() - 38),
                   QPointF(r.center().x() + r.width() * 0.25, r.bottom() - 38))

    def _note_line(self, p: QPainter, rect: QRectF) -> None:
        p.setFont(px_font(11))
        p.setPen(QColor(C.ACC))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.note)

    def _orb(self, p: QPainter, c: QPointF, rad: float, col: QColor, what: str, t: float) -> None:
        pulse = 1 + (0.07 * math.sin(t * 9) if what == "speaking" else 0.02 * math.sin(t * 1.6))
        core = rad * 0.42 * pulse
        glow = QRadialGradient(c, core * 2.2)
        inner = QColor(col)
        inner.setAlpha(255 if what != "idle" else 210)
        mid = QColor(col)
        mid.setAlpha(110 if what != "idle" else 70)
        glow.setColorAt(0, QColor("#ffffff"))
        glow.setColorAt(0.18, inner)
        glow.setColorAt(0.55, mid)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, core * 2.2, core * 2.2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        ring = QColor(col)
        ring.setAlpha(140 if what != "idle" else 80)
        p.setPen(QPen(ring, 1.2))
        p.drawEllipse(c, rad, rad)
        faint = QColor(col)
        faint.setAlpha(45)
        p.setPen(QPen(faint, 1, Qt.PenStyle.DashLine))
        p.drawEllipse(c, rad * 1.1, rad * 1.1)
        # rotating arcs; fast while thinking
        speed = 3.2 if what == "thinking" else 0.5
        arc = QColor(col)
        arc.setAlpha(230 if what != "idle" else 130)
        p.setPen(QPen(arc, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        box = QRectF(c.x() - rad * 0.86, c.y() - rad * 0.86, rad * 1.72, rad * 1.72)
        start = int((t * speed * 57.3) % 360 * 16)
        p.drawArc(box, start, 110 * 16)
        p.drawArc(box, start + 180 * 16, 60 * 16)
        if what == "speaking":
            wave = QColor(col)
            for i in range(3):
                k = ((t * 0.9 + i / 3) % 1)
                wave.setAlpha(int(120 * (1 - k)))
                p.setPen(QPen(wave, 1.4))
                p.drawEllipse(c, rad * (1 + k * 0.45), rad * (1 + k * 0.45))
