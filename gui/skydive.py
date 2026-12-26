"""Skydive on the desktop (core/skydive.py): a small panel at the top of the screen and a see-through layer for the marks.

The panel shows what was heard and what is being done; it takes typed orders, has Stop, and carries the yes/no of a question
so that FRIDAY's own window can stay out of the way. The layer draws the light around the pointer while FRIDAY moves it, and
the circles, boxes, arrows and notes of "göster". Clicks go straight through the layer.

Both are left out of every screenshot where Windows can do that (excluded()), so they stay in sight while FRIDAY looks. Where it
cannot, they hide for the moment of the look, as the screen agent's overlay does. Qt thread only.
"""
from __future__ import annotations

import math
import platform
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from core.swallowed import note as _swallowed
from gui.style import btn_css, chamfer, px_font
from gui.theme import C

STATE_TR = {"listening": "Seni dinliyorum", "looking": "Ekrana bakıyorum", "working": "Yapıyorum", "asking": "Onayın gerekiyor",
            "paused": "Bekliyorum", "showing": "Gösteriyorum"}
WIDTH = 620


def excluded(widget: QWidget) -> bool:
    """Keep this window out of screenshots (Windows 10 2004 and later). True when the system agreed."""
    if platform.system() != "Windows":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        return bool(user32.SetWindowDisplayAffinity(wintypes.HWND(int(widget.winId())), 0x11))
    except Exception as exc:
        _swallowed(exc)
        return False


def _front_window() -> int:
    if platform.system() != "Windows":
        return 0
    import ctypes
    return int(ctypes.windll.user32.GetForegroundWindow() or 0)


def _to_front(handle: int) -> None:
    if handle and platform.system() == "Windows":
        import ctypes
        from ctypes import wintypes
        ctypes.WinDLL("user32").SetForegroundWindow(wintypes.HWND(handle))


def screen_at(left: float, top: float):
    """The Qt screen that begins at this mouse coordinate; the main one when none does."""
    screens = QApplication.screens()
    near = min(screens, key=lambda s: abs(s.geometry().x() - left) + abs(s.geometry().y() - top), default=None)
    return near or QApplication.primaryScreen()


class SkyLayer(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.marks: list[dict] = []
        self.flying = False
        self.ring_t0 = -9.0
        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._beat)

    def _beat(self):
        if self.marks or self.flying or time.monotonic() - self.ring_t0 < 0.6:
            self.update()
        else:
            self._timer.stop()
            self.hide()

    def wake(self, screen=None):
        screen = screen or (None if self.marks else QApplication.screenAt(QCursor.pos())) or QApplication.primaryScreen()
        if screen is not None and (not self.marks or not self.isVisible()):
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self._timer.start()

    def mark(self, data: dict) -> None:
        screen = screen_at(*data.get("monitor", (0, 0)))
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.marks.append({**data, "t0": time.monotonic()})
        self.wake(screen)

    def clear(self):
        self.marks = []
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        for i, m in enumerate(self.marks):
            self._mark(p, m, i + 1, now)
        at = QPointF(self.mapFromGlobal(QCursor.pos()))
        if self.flying:                                    # FRIDAY's hand is on the pointer
            glow = QColor(C.PRI)
            for r, a in ((26, 34), (19, 60), (13, 95)):
                glow.setAlpha(a)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(glow)
                p.drawEllipse(at, r, r)
            p.setBrush(Qt.BrushStyle.NoBrush)
        k = (now - self.ring_t0) / 0.5
        if 0 <= k < 1:
            col = QColor(C.ACC)
            col.setAlphaF(1 - k)
            p.setPen(QPen(col, 3))
            p.drawEllipse(at, 12 + 34 * k, 12 + 34 * k)
        p.end()

    def _mark(self, p: QPainter, m: dict, number: int, now: float) -> None:
        w, h = self.width(), self.height()
        fx, fy, fw, fh = m["rect"]
        r = QRectF(fx * w, fy * h, max(8.0, fw * w), max(8.0, fh * h))
        grow = min(1.0, (now - m["t0"]) / 0.45)                            # drawn like by hand, not switched on
        col, halo = QColor(C.ACC), QColor(C.BG)                            # a dark edge: seen on a white page too
        col.setAlphaF(0.93 + 0.07 * math.sin(now * 4.2))
        halo.setAlpha(150)
        shape = m.get("shape", "circle")
        out = r.adjusted(-12, -10, 12, 10)
        for pen in (QPen(halo, 9), QPen(col, 4.4)):
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if shape == "box":
                p.drawPolygon(chamfer(out, 8))
            elif shape == "arrow":
                tip = QPointF(r.left() - 8, r.center().y()) if r.left() > 170 else QPointF(r.right() + 8, r.center().y())
                side = -1 if r.left() > 170 else 1
                tail = QPointF(tip.x() + side * 110 * grow, tip.y() + (-70 if tip.y() > 120 else 70) * grow)
                p.drawLine(tail, tip)
                angle = math.atan2(tip.y() - tail.y(), tip.x() - tail.x())
                for turn in (2.6, -2.6):
                    p.drawLine(tip, QPointF(tip.x() + 20 * math.cos(angle + turn), tip.y() + 20 * math.sin(angle + turn)))
            elif shape != "note":
                p.drawArc(out.adjusted(-6, -6, 6, 6), 100 * 16, int(-360 * 16 * grow))
        text = str(m.get("text") or "")
        if text:
            f = px_font(15, QFont.Weight.DemiBold)
            fm = QFontMetricsF(f)
            need = fm.boundingRect(QRectF(0, 0, 320, 400), int(Qt.TextFlag.TextWordWrap), text)
            box = QRectF(0, 0, need.width() + 30, need.height() + 20)
            y = out.bottom() + 16 if out.bottom() + 16 + box.height() < h - 8 else out.top() - 16 - box.height()
            box.moveTo(min(max(10.0, r.center().x() - box.width() / 2), w - box.width() - 10), max(10.0, y))
            bg = QColor(C.BG)
            bg.setAlpha(238)
            path = QPainterPath()
            path.addRoundedRect(box, 11, 11)
            p.fillPath(path, bg)
            p.setPen(QPen(QColor(C.ACC), 1.4))
            p.drawPath(path)
            p.setFont(f)
            p.setPen(QColor(C.TEXT))
            p.drawText(box.adjusted(15, 10, -15, -10), int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter), text)


class _Orb(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(34, 34)
        self.state = "listening"

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = time.monotonic()
        col = QColor({"asking": C.ACC, "paused": C.MUTED_C, "showing": C.ACC, "listening": C.GREEN}.get(self.state, C.PRI))
        c = QPointF(17, 17)
        beat = 0.5 + 0.5 * math.sin(t * (7 if self.state in ("working", "looking") else 2.4))
        soft = QColor(col)
        soft.setAlpha(int(40 + 60 * beat))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(soft)
        p.drawEllipse(c, 11 + 5 * beat, 11 + 5 * beat)
        p.setBrush(col)
        p.drawEllipse(c, 7, 7)
        if self.state in ("working", "looking"):
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(col, 2))
            p.drawArc(QRectF(3, 3, 28, 28), int(-t * 300 % 360) * 16, 100 * 16)
        p.end()


class SkyPanel(QWidget):
    """on_text(str), on_stop(), on_close(), on_speed(), on_mic() are set by the window; they must return at once."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("FRIDAY Skydive")
        self.setFixedWidth(WIDTH)
        self.on_text = self.on_stop = self.on_close = self.on_speed = self.on_mic = lambda *_a: None
        self.token, self.behind, self.low, self._grip = "", 0, False, None
        whole = QVBoxLayout(self)
        whole.setContentsMargins(18, 12, 14, 12)
        whole.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.orb = _Orb()
        row.addWidget(self.orb)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.line, self.heard = QLabel(STATE_TR["listening"]), QLabel("Ne yapayım patron?")
        self.line.setFont(px_font(15, QFont.Weight.DemiBold))
        self.heard.setFont(px_font(12))
        for lab, colour in ((self.line, C.TEXT), (self.heard, C.TEXT_MED)):
            lab.setStyleSheet(f"color: {colour}; background: transparent;")
            lab.setTextFormat(Qt.TextFormat.PlainText)
            lab.setMinimumWidth(1)
            words.addWidget(lab)
        row.addLayout(words, 1)
        self.speed = self._button("dengeli", "Hızı değiştir", lambda: self.on_speed())
        self.keys = self._button("Yaz", "Konuşmak yerine yaz", self._typing)
        self.mic = self._button("Mikrofon", "Mikrofonu aç ya da kapat", lambda: self.on_mic())
        self.halt = self._button("Dur", "İşi durdur (iki kez Esc)", lambda: self.on_stop())
        self.quit = self._button("✕", "Skydive'ı kapat", lambda: self.on_close())
        for b in (self.speed, self.keys, self.mic, self.halt, self.quit):
            row.addWidget(b)
        whole.addLayout(row)
        self.answer = QLabel("")
        self.answer.setWordWrap(True)
        self.answer.setTextFormat(Qt.TextFormat.PlainText)
        self.answer.setFont(px_font(14))
        self.answer.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent;")
        self.answer.hide()
        whole.addWidget(self.answer)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Ne yapayım? Yaz, Enter'a bas")
        self.edit.setFont(px_font(14))
        self.edit.setFixedHeight(34)
        self.edit.setStyleSheet(f"QLineEdit {{ background: {C.BAR_BG}; color: {C.TEXT}; border: 1px solid {C.BORDER_A}; border-radius: 3px; padding: 0 12px; }}")
        self.edit.returnPressed.connect(self._sent)
        self.edit.hide()
        whole.addWidget(self.edit)
        self.ask = QWidget()
        q = QHBoxLayout(self.ask)
        q.setContentsMargins(0, 0, 0, 0)
        self.question = QLabel("")
        self.question.setWordWrap(True)
        self.question.setTextFormat(Qt.TextFormat.PlainText)
        self.question.setFont(px_font(13))
        self.question.setStyleSheet(f"color: {C.ACC}; background: transparent;")
        q.addWidget(self.question, 1)
        self.yes = self._button("Onayla", "", lambda: self._answered(True), "primary")
        self.no = self._button("Vazgeç", "", lambda: self._answered(False))
        q.addWidget(self.yes)
        q.addWidget(self.no)
        self.ask.hide()
        whole.addWidget(self.ask)
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._beat)

    def _button(self, text, tip, fn, kind="dim"):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setFont(px_font(12))
        b.setFixedHeight(28)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setStyleSheet(btn_css(kind, "center"))
        b.clicked.connect(lambda _=False: fn())
        return b

    # ── life ──
    def open(self, speed: str) -> None:
        self.speed.setText(speed)
        self.behind, self.low = _front_window(), False
        self.show()
        self._fit()
        self._timer.start()

    def done(self) -> None:
        self._timer.stop()
        self.hide()

    def _fit(self) -> None:
        self.adjustSize()
        screen = QApplication.screenAt(QCursor.pos()) if not self.isVisible() else self.screen()
        screen = screen or QApplication.primaryScreen()
        if screen is not None and self._grip is None:
            g = screen.availableGeometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.bottom() - self.height() - 14 if self.low else g.y() + 10)

    def make_way(self, x: float, y: float) -> None:
        """The next click is under the panel (mouse coordinates): go to the other edge of the screen."""
        dpr = self.devicePixelRatioF() if platform.system() == "Windows" else 1.0
        g = self.screen().geometry() if self.screen() else None
        if g is None or not self.isVisible():
            return
        at = QPointF(g.x() + (x - g.x()) / dpr, g.y() + (y - g.y()) / dpr)
        if QRectF(self.geometry()).adjusted(-8, -8, 8, 8).contains(at):
            self.low = not self.low
            self._grip = None
            self._fit()

    def _beat(self) -> None:
        self.orb.update()
        from core import confirm
        q = confirm.waiting()
        token = q[0] if q else ""
        if token != self.token:
            self.token = token
            self.question.setText(f"{q[1]}\n{q[2][:160]}" if q else "")
            self.ask.setVisible(bool(q))
            self._fit()

    # ── what is shown ──
    def set_state(self, state: str, text: str) -> None:
        self.orb.state = state
        self._put(self.line, text or STATE_TR.get(state, ""))

    def _put(self, label: QLabel, text: str) -> None:
        label.setToolTip(text)
        label.setText(QFontMetricsF(label.font()).elidedText(text.replace("\n", " "), Qt.TextElideMode.ElideRight, max(150, label.width())))

    def set_mic(self, open_: bool) -> None:
        self.mic.setText("Mikrofon" if open_ else "Mikrofon kapalı")
        self.mic.setStyleSheet(btn_css("on" if open_ else "dim", "center"))
        self._fit()

    def set_heard(self, text: str) -> None:
        self._put(self.heard, f"“{text}”")
        self.set_answer("")

    def set_answer(self, text: str) -> None:
        self.answer.setText(text)
        if self.answer.isHidden() == bool(text):
            self.answer.setVisible(bool(text))
        self._fit()

    # ── the user's hands on it ──
    def _typing(self) -> None:
        opened = self.edit.isHidden()
        self.edit.setVisible(opened)
        self._fit()
        if opened:
            front = _front_window()
            self.behind = front if front != int(self.winId()) else self.behind
            self.activateWindow()
            self.edit.setFocus()
        else:
            _to_front(self.behind)

    def _sent(self) -> None:
        text = self.edit.text().strip()
        if text:
            self.edit.clear()
            _to_front(self.behind)                        # the keys belong to the program that was in front, not to this box
            self.on_text(text)

    def _answered(self, yes: bool) -> None:
        from core import confirm
        token, self.token = self.token, ""
        self.ask.hide()
        self._fit()
        _to_front(self.behind)
        confirm.press(yes, token)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape and not self.edit.text():
            self.on_stop()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        self._grip = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._grip is not None:
            self.move(e.globalPosition().toPoint() - self._grip)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        bg = QColor(C.BG)
        bg.setAlpha(240)
        p.setBrush(bg)
        p.setPen(QPen(QColor(C.ACC if self.token else C.BORDER_B), 1.5))
        p.drawPolygon(chamfer(r, 16))
        p.end()


class SkyDesk:
    """The two windows as one thing. command(): open | state | heard | answer | mark | clear | aside | back | ring | speed | make_way | close."""

    def __init__(self):
        self.panel, self.layer = SkyPanel(), SkyLayer()
        self.unseen = False                                # both are left out of screenshots
        self._back = QTimer()
        self._back.setSingleShot(True)
        self._back.setInterval(4000)                       # should "back" never come
        self._back.timeout.connect(self._return)
        self.live = False

    def command(self, name: str, d: dict) -> None:
        p, l = self.panel, self.layer
        if name == "open":
            self.live = True
            p.open(d.get("speed", ""))
            l.wake()
            self.unseen = all([excluded(p), excluded(l)])
        elif not self.live:
            return
        elif name == "close":
            self.live = False
            self._back.stop()
            l.clear()
            l.flying = False
            l.hide()
            p.done()
        elif name == "state":
            p.set_state(d.get("state", ""), d.get("text", ""))
            l.flying = d.get("state") == "working"
            if l.flying and not self._back.isActive():
                l.wake()
        elif name == "heard":
            p.set_heard(d.get("text", ""))
        elif name == "answer":
            p.set_answer(d.get("text", ""))
        elif name == "mark":
            l.mark(d)
        elif name == "clear":
            l.clear()
        elif name == "speed":
            p.speed.setText(d.get("text", ""))
        elif name == "make_way":
            p.make_way(d.get("x", 0), d.get("y", 0))
        elif name == "ring":
            l.ring_t0 = time.monotonic()
            if not self._back.isActive():
                l.wake()
        elif name == "aside" and d.get("look") and not self.unseen:        # this look would photograph them
            p.hide()
            l.hide()
            self._back.start()
        elif name == "back" and self._back.isActive():
            self._back.stop()
            self._return()

    def _return(self) -> None:
        if self.live:
            self.panel.show()
            if self.layer.marks or self.layer.flying:
                self.layer.wake()
