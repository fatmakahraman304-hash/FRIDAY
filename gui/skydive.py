"""Skydive on the desktop (core/skydive.py): a small panel at the top of the screen and a see-through layer for the marks.

The panel shows what was heard and what is being done; it takes typed orders, has Stop, and carries the yes/no of a question
so that FRIDAY's own window can stay out of the way. The layer draws the light around the pointer while FRIDAY moves it, and
the circles, boxes, arrows and notes of "göster". Clicks go straight through the layer.

The card opens beside the work when the user asks to be told something ("bunu özetle"): empty at first, then the words come into it
as they are written. It stays after Skydive is shut, until he closes it.

Her own words stand on the same layer as short speech bubbles, wherever core/skydive_text.py found a calm place: they grow while she
writes them, fade after they were read, and wear the colours he asked for. So do drawings over the screen. The panel is large while it
is needed and a small sign with Stop the rest of the time; the pointer on it makes it large again.

They are left out of every screenshot where Windows can do that (excluded()), so they stay in sight while FRIDAY looks. Where it
cannot, they hide for the moment of the look, as the screen agent's overlay does. Qt thread only.
"""
from __future__ import annotations

import math
import platform
import re
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QTextLayout
from PyQt6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from core.swallowed import note as _swallowed
from gui.style import btn_css, chamfer, px_font, scroll_css
from gui.theme import C

STATE_TR = {"listening": "Seni dinliyorum", "looking": "Ekrana bakıyorum", "working": "Yapıyorum", "asking": "Onayın gerekiyor",
            "paused": "Bekliyorum", "showing": "Gösteriyorum"}
WIDTH = 620
SMALL = 292
REST_S = 4.0                                              # nobody has needed the panel for this long: it becomes small
FADE_S = 0.3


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


def _lines(text: str, font, width: float) -> str:
    """The text with its line breaks written into it, so that a word that is still being written does not jump to the next line."""
    out = []
    for part in text.split("\n"):
        units, layout = part.encode("utf-16-le"), QTextLayout(part, font)       # Qt counts in UTF-16: an emoji is two
        layout.beginLayout()
        while (line := layout.createLine()).isValid():
            line.setLineWidth(width)
            out.append(units[line.textStart() * 2:(line.textStart() + line.textLength()) * 2].decode("utf-16-le", "ignore").rstrip())
        layout.endLayout()
        if not part:
            out.append("")
    return "\n".join(out)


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
        self.bubbles: dict[str, dict] = {}
        self.sketches: list[dict] = []
        self.words = {"color": "#ffffff", "background": "#0b0b0f", "size": 17}
        self.flying = False
        self.ring_t0 = -9.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._drawn = QRectF()                 # what stood on the layer last time
        self._timer.timeout.connect(self._beat)

    def _beat(self):
        self._age()
        if self.marks or self.bubbles or self.sketches or self.flying or time.monotonic() - self.ring_t0 < 0.6:
            # Only where something is drawn: the layer is as large as the screen, and the whole of it forty times a second
            # was more work than Skydive itself.
            at = QPointF(self.mapFromGlobal(QCursor.pos()))
            now = QRectF(at.x() - 52, at.y() - 52, 104, 104) if self.flying or time.monotonic() - self.ring_t0 < 0.6 else QRectF()
            for spot in (now, self._drawn):
                if not spot.isEmpty():
                    self.update(spot.toAlignedRect())
            self._drawn = now
            young = any(time.monotonic() - m["t0"] < 0.6 for m in self.marks)
            self._turn = (getattr(self, "_turn", 0) + 1) % 4
            if self.marks and (young or not self._turn):               # a mark that stands only breathes
                self.update()
        else:
            self._timer.stop()
            self.hide()

    # ── her words ──
    @staticmethod
    def _flow(b: dict, now: float) -> bool:
        """The model's words come in lumps, a sentence at a time; on the screen they flow, letter after letter, and are never far behind:
        the more is waiting, the faster it goes. True while letters are still to come."""
        behind = len(b["laid"]) - b["out"]
        if behind <= 0:
            b["beat"] = now
            return False
        b["out"] = min(float(len(b["laid"])), b["out"] + max(110.0, behind * 7.0) * min(0.1, now - b["beat"]))
        b["beat"] = now
        return True

    def _age(self) -> None:
        """Bubbles that were read go; only the places where something changes are painted again."""
        now, flows = time.monotonic(), False
        for key, b in list(self.bubbles.items()):
            if self._flow(b, now):
                flows = True
                self.update(self._around(b))
            if b["until"] is not None and now > b["until"] + FADE_S:
                self.update(self._around(self.bubbles.pop(key)))
            elif now - b["t0"] < FADE_S or (b["until"] is not None and now > b["until"]):
                self.update(self._around(b))
        if not flows and self._timer.interval() != 33:
            self._timer.setInterval(33)
        if any(now - k["t0"] < 0.9 for k in self.sketches):
            self.update()

    @staticmethod
    def _around(b: dict):
        return b["rect"].adjusted(-6, -14, 6, 14).toAlignedRect()

    def _measure(self, b: dict) -> None:
        w, h, size = self.width(), self.height(), int(self.words["size"])
        f = px_font(size, QFont.Weight.DemiBold)
        most = min(size * 21.0, w * 0.45)
        need = QFontMetricsF(f).boundingRect(QRectF(0, 0, most, 2000), int(Qt.TextFlag.TextWordWrap), b["text"])
        b["laid"] = _lines(b["text"], f, math.ceil(need.width()) + 2)
        box = QRectF(0, 0, math.ceil(need.width()) + 2 + size * 1.7, math.ceil(need.height()) + size * 1.15)
        box.moveTo(min(max(6.0, b["at"][0] * w), max(6.0, w - box.width() - 8)), min(max(6.0, b["at"][1] * h), max(6.0, h - box.height() - 8)))
        b["rect"] = box

    def bubble(self, d: dict) -> None:
        now, key = time.monotonic(), str(d.get("id", ""))
        old = self.bubbles.get(key)
        self._on(d)
        b = {"text": str(d.get("text") or ""), "at": tuple(d.get("at") or (0.7, 0.3)), "t0": old["t0"] if old else now,
             "out": old["out"] if old else 0.0, "beat": old["beat"] if old else now,
             "until": None if d.get("stay") or d.get("busy") else now + float(d.get("seconds") or 6.0)}
        self.bubbles[key] = b
        self._timer.setInterval(16)                       # smooth while letters come
        self._measure(b)
        if old:
            self.update(self._around(old))
        self.update(self._around(b))
        self.wake(self.screen())

    def bubble_gone(self, key: str) -> None:
        b = self.bubbles.get(key)
        if b:
            b["until"] = min(b["until"] or math.inf, time.monotonic())

    def restyle(self, d: dict) -> None:
        self.words.update({k: d[k] for k in self.words if d.get(k)})
        for b in self.bubbles.values():
            self._measure(b)
        self.update()

    def sketch(self, d: dict) -> None:
        self._on(d)
        self.sketches = (self.sketches + [{**d, "t0": time.monotonic()}])[-30:]
        self.wake(self.screen())
        self.update()

    def _on(self, d: dict) -> None:
        """The layer lies over the monitor this belongs to."""
        screen = screen_at(*d.get("monitor", (0, 0)))
        if screen is not None and self.geometry() != screen.geometry():
            self.setGeometry(screen.geometry())

    def _busy_with_words(self) -> bool:
        return bool(self.marks or self.bubbles or self.sketches)

    def wake(self, screen=None):
        screen = screen or (None if self._busy_with_words() else QApplication.screenAt(QCursor.pos())) or QApplication.primaryScreen()
        if screen is not None and (not self._busy_with_words() or not self.isVisible()):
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

    def clear(self, keep: bool = False):
        self.marks, self.sketches = [], []
        self.bubbles = {k: b for k, b in self.bubbles.items() if b["until"] is None} if keep else {}
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        for i, m in enumerate(self.marks):
            self._mark(p, m, i + 1, now)
        for k in self.sketches:
            self._sketch(p, k, now)
        for b in self.bubbles.values():
            self._bubble(p, b, now)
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

    def _bubble(self, p: QPainter, b: dict, now: float) -> None:
        there = min(1.0, (now - b["t0"]) / 0.16)
        if b["until"] is not None and now > b["until"]:
            there = max(0.0, 1 - (now - b["until"]) / FADE_S)
        p.save()
        p.setOpacity(there)
        r, size = b["rect"].translated(0, 8 * (1 - there)), int(self.words["size"])
        path = QPainterPath()
        path.addRoundedRect(r, size * 0.95, size * 0.95)
        ground = QColor(self.words["background"])
        edge = QColor("#ffffff" if ground.lightnessF() < 0.5 else "#000000")
        ground.setAlpha(238)
        edge.setAlpha(34)                                  # seen on a page of its own colour too
        p.fillPath(path, ground)
        p.setPen(QPen(edge, 1))
        p.drawPath(path)
        p.setFont(px_font(size, QFont.Weight.DemiBold))
        p.setPen(QColor(self.words["color"]))
        p.drawText(r.adjusted(size * 0.85, size * 0.575, -size * 0.85, 0), int(Qt.TextFlag.TextWordWrap), b["laid"][:int(b["out"])])
        p.restore()

    def _sketch(self, p: QPainter, k: dict, now: float) -> None:
        w, h, share = self.width(), self.height(), min(1.0, (now - k["t0"]) / 0.8)
        left = max(2, int(sum(map(len, k["ways"])) * share))
        col, halo = QColor(k.get("color") or C.ACC), QColor(C.BG)
        halo.setAlpha(120)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for way in k["ways"]:
            if left < 2:
                break
            path = QPainterPath(QPointF(way[0][0] * w, way[0][1] * h))
            for x, y in way[1:left]:
                path.lineTo(x * w, y * h)
            left -= len(way)
            for pen in (QPen(halo, k["width"] + 3), QPen(col, k["width"])):
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.drawPath(path)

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
    """on_text(str), on_stop(), on_close(), on_speed(), on_mic(), on_settings() are set by the window; they must return at once."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("FRIDAY Skydive")
        self.setFixedWidth(WIDTH)
        self.on_text = self.on_stop = self.on_close = self.on_speed = self.on_mic = self.on_settings = lambda *_a: None
        self.small, self.needed, self._full = False, time.monotonic(), {}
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
        self.gear = self._button("Ayarlar", "Hız, onay, yazıların görünüşü, kalıcı istekler", lambda: self.on_settings())
        self.quit = self._button("✕", "Skydive'ı kapat", lambda: self.on_close())
        for b in (self.speed, self.keys, self.mic, self.gear, self.halt, self.quit):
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
        self.grow()
        self.behind, self.low = _front_window(), False
        self.show()
        self._fit()
        self._timer.start()

    def done(self) -> None:
        self._timer.stop()
        self.hide()

    def grow(self, large: bool = True) -> None:
        """Large while he needs it, a small sign the rest of the time."""
        self.needed = time.monotonic() if large else self.needed
        if self.small != large:
            return
        self.small = not large
        for w in (self.heard, self.speed, self.keys, self.mic, self.gear, self.quit):
            w.setVisible(large)
        self.layout().setContentsMargins(*((18, 12, 14, 12) if large else (10, 5, 8, 5)))
        self.setFixedWidth(WIDTH if large else SMALL)
        self._fit()
        for label, text in self._full.items():
            self._put(label, text)

    def enterEvent(self, e):
        self.grow()
        super().enterEvent(e)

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
        if self.geometry().contains(QCursor.pos()) or self.token or not self.edit.isHidden() or not self.answer.isHidden():
            self.needed = time.monotonic()
        elif not self.small and self._grip is None and time.monotonic() - self.needed > REST_S:
            self.grow(False)
        from core import confirm
        q = confirm.waiting()
        token = q[0] if q else ""
        if token != self.token:
            self.token = token
            if q:
                self.grow()
            self.question.setText(f"{q[1]}\n{q[2][:160]}" if q else "")
            self.ask.setVisible(bool(q))
            self._fit()

    # ── what is shown ──
    def set_state(self, state: str, text: str) -> None:
        self.orb.state = state
        self._put(self.line, text or STATE_TR.get(state, ""))

    def _put(self, label: QLabel, text: str) -> None:
        label.setToolTip(text)
        self._full[label] = text
        label.setText(QFontMetricsF(label.font()).elidedText(text.replace("\n", " "), Qt.TextElideMode.ElideRight, max(130, label.width())))

    def set_mic(self, open_: bool) -> None:
        self.mic.setText("Mikrofon" if open_ else "Mikrofon kapalı")
        self.mic.setStyleSheet(btn_css("on" if open_ else "dim", "center"))
        self._fit()

    def set_heard(self, text: str) -> None:
        self._put(self.heard, f"“{text}”")
        self.set_answer("")

    def set_answer(self, text: str) -> None:
        self.answer.setText(text)
        if text:
            self.grow()
        if self.answer.isHidden() == bool(text):
            self.answer.setVisible(bool(text))
        self._fit()

    # ── the user's hands on it ──
    def _typing(self) -> None:
        self.grow()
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

    def switch_typing(self) -> None:
        """The shortcut, pressed in any program: the line opens with the cursor in it, or closes and the program is in front again."""
        self._typing()
        if not self.edit.isHidden():
            _to_front(int(self.winId()))
            self.edit.setFocus()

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


class SkyCard(QWidget):
    """An empty HUD card that fills with the answer. on_put() and on_shut() are set by the window."""

    WIDTH, HEIGHT, PICTURE = 480, 560, 300

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowDoesNotAcceptFocus)            # the program in front keeps the keyboard: the words are written there
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("FRIDAY Kart")
        self.on_put = self.on_shut = lambda: None
        self.words, self.busy, self.left, self._grip = "", False, False, None
        whole = QVBoxLayout(self)
        whole.setContentsMargins(24, 18, 18, 16)
        whole.setSpacing(12)
        head = QHBoxLayout()
        self.title = QLabel("")
        self.title.setFont(px_font(22, QFont.Weight.Light))
        self.title.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
        head.addWidget(self.title, 1)
        self.shut = SkyPanel._button(self, "✕", "Kartı kapat", self.close_card)
        head.addWidget(self.shut)
        whole.addLayout(head)
        self.page = QTextBrowser()
        self.page.setOpenLinks(False)
        self.page.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.page.setFont(px_font(15))
        self.page.setStyleSheet(f"QTextBrowser {{ background: transparent; color: {C.TEXT}; selection-background-color: {C.PRI_GHO}; }}" + scroll_css())
        self.page.viewport().setAutoFillBackground(False)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setStyleSheet("background: transparent;")
        self.under = QLabel("")
        self.under.setWordWrap(True)
        self.under.setFont(px_font(12))
        self.under.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        for w in (self.picture, self.under):
            w.hide()
            whole.addWidget(w)
        whole.addWidget(self.page, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.put = SkyPanel._button(self, "Buraya yaz", "Öndeki programda imlecin olduğu yere yazar", lambda: self.on_put(), "primary")
        self.copy = SkyPanel._button(self, "Kopyala", "Panoya kopyalar", self.copy_words)
        row.addWidget(self.put)
        row.addWidget(self.copy)
        row.addStretch(1)
        whole.addLayout(row)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.update)

    def show_picture(self, d: dict) -> None:
        """{"path", "under", "busy"}: what is looked for, then the picture above the words. The card grows for it where the screen has room."""
        path = str(d.get("path") or "")
        if path:
            from PyQt6.QtGui import QPixmap
            pic, dpr = QPixmap(path), self.devicePixelRatioF()
            if not pic.isNull():
                pic = pic.scaled(int((self.WIDTH - 44) * dpr), int(self.PICTURE * dpr), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                pic.setDevicePixelRatio(dpr)
                self.picture.setPixmap(pic)
                self.picture.show()
        self.under.setText(str(d.get("under") or "") + ("  Parçalarına ayrılmış hâlini çiziyorum" if d.get("more") else ""))
        self.under.setVisible(bool(self.under.text()))
        if self.isVisible():
            self.place()

    def fill(self, d: dict) -> None:
        if "title" in d:
            self.title.setText(d["title"])
            self.picture.clear()
            self.under.clear()
            self.picture.hide()
            self.under.hide()
        self.words, self.busy = str(d.get("text") or ""), bool(d.get("busy"))
        bar = self.page.verticalScrollBar()
        at, follow = bar.value(), bar.value() >= bar.maximum() - 4
        self.page.setMarkdown(re.sub(r"(?m)^#{1,2} ", "### ", self.words))
        self._breathe()
        bar.setValue(bar.maximum() if follow and self.busy else at)      # who is reading further up is left there
        ready = bool(self.words) and not self.busy
        self.put.setEnabled(ready)
        self.copy.setEnabled(ready)
        self._timer.start() if self.busy else self._timer.stop()
        if not self.isVisible():
            self.place()
            self.show()
        self.update()

    def _breathe(self) -> None:
        """Room between the lines, and lists that stand at the edge."""
        from PyQt6.QtGui import QTextBlockFormat, QTextCursor
        doc = self.page.document()
        doc.setIndentWidth(18)
        c = QTextCursor(doc)
        c.select(QTextCursor.SelectionType.Document)
        f = QTextBlockFormat()
        f.setLineHeight(128, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        f.setBottomMargin(6)
        c.mergeBlockFormat(f)

    def place(self) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            return
        g = screen.availableGeometry()
        self.setFixedSize(min(self.WIDTH, g.width() - 40), min(self.HEIGHT + (self.PICTURE - 20 if not self.picture.isHidden() else 0), g.height() - 100))
        self.move(g.x() + 20 if self.left else g.right() - self.width() - 20, g.y() + (g.height() - self.height()) // 2)

    def make_way(self, at: QRectF) -> None:
        """The next move is under the card: it goes to the other side."""
        if self.isVisible() and QRectF(self.geometry()).adjusted(-8, -8, 8, 8).intersects(at):
            self.left = not self.left
            self.place()

    def copy_words(self) -> None:
        from core.skydive_card import bare
        QApplication.clipboard().setText(self.page.textCursor().selectedText().replace("\u2029", "\n") or bare(self.words))
        self.copy.setText("Kopyalandı")
        QTimer.singleShot(1500, lambda: self.copy.setText("Kopyala"))

    def close_card(self) -> None:
        self._timer.stop()
        self.hide()
        self.on_shut()

    def mousePressEvent(self, e):
        self._grip = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._grip is not None:
            self.move(e.globalPosition().toPoint() - self._grip)

    def mouseReleaseEvent(self, _e):
        self._grip = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        bg = QColor(C.BG)
        bg.setAlpha(244)
        p.setBrush(bg)
        p.setPen(QPen(QColor(C.BORDER_B), 1.5))
        p.drawPolygon(chamfer(r, 20))
        if self.busy:                                      # she is reading, then writing: a light runs under the title
            y, w, t = 62.0, r.width() - 44, time.monotonic()
            line = QColor(C.BORDER)
            p.setPen(QPen(line, 1.2))
            p.drawLine(QPointF(24, y), QPointF(24 + w, y))
            x = 24 + (w - 90) * (0.5 - 0.5 * math.cos(t * 2.6))
            p.setPen(QPen(QColor(C.PRI), 2.4, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, y), QPointF(x + 90, y))
        p.end()


class SkySettings(QDialog):
    """Speed, questions, the model, the live screen, how her words look, and what holds in every Skydive. on_apply(values) is set by the
    window and must return at once."""

    CHOICES = {"speed": (("careful", "Dikkatli"), ("balanced", "Dengeli"), ("fast", "Hızlı")), "asks": ((True, "Bir kez sor"), (False, "Yalnız ödemede sor")),
               "brain": (("auto", "En hızlısı"), ("local", "Bu bilgisayardaki")), "fps": ((10, "10"), (20, "20"), (30, "30")), "humour": (("funny", "Şakacı"), ("serious", "Ciddi")),
               "shortcut": (("ctrl+shift+space", "Ctrl+Shift+Boşluk"), ("ctrl+alt+space", "Ctrl+Alt+Boşluk"), ("ctrl+shift+f9", "Ctrl+Shift+F9"))}
    NAMES = {"speed": "Fare ve klavye hızı", "asks": "Geri dönüşü olmayan işte", "brain": "Model", "fps": "Ekranı izleme (saniyede kare)", "shortcut": "Aç ve kapat", "humour": "Üslup"}

    def __init__(self, now: dict, parent=None):
        super().__init__(parent)
        from core import skydive_text
        self.setWindowTitle("Skydive ayarları")
        self.setMinimumWidth(660)
        self.setStyleSheet(f"QDialog {{ background: {C.BG}; }} QLabel {{ color: {C.TEXT}; background: transparent; }}")
        self.on_apply = lambda _values: None
        self.values = {"shortcut": "ctrl+shift+space", "humour": "funny", **now, "look": dict(now["look"])}
        self.picks: dict = {}
        whole = QVBoxLayout(self)
        whole.setContentsMargins(26, 22, 26, 20)
        whole.setSpacing(14)
        for key, choices in self.CHOICES.items():
            row = QHBoxLayout()
            row.addWidget(self._label(self.NAMES[key]), 1)
            for value, text in choices:
                b = SkyPanel._button(self, text, "", lambda k=key, v=value: self._pick(k, v))
                self.picks[key, value] = b
                row.addWidget(b)
            whole.addLayout(row)
        for key, title in (("color", "Balon yazısı"), ("background", "Balon zemini")):
            row = QHBoxLayout()
            row.setSpacing(5)
            row.addWidget(self._label(title), 1)
            for name, hexa in skydive_text.COLOURS.items():
                b = QPushButton()
                b.setFixedSize(24, 24)
                b.setToolTip(name)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, k=key, v=hexa: self._paint(**{k: v}))
                self.picks[key, hexa] = b
                row.addWidget(b)
            whole.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self._label("Balon yazı boyu"), 1)
        for text, by in (("Küçült", -2), ("Büyüt", 2)):
            row.addWidget(SkyPanel._button(self, text, "", lambda b=by: self._paint(size=self.values["look"]["size"] + b)))
        whole.addLayout(row)
        self.sample = QLabel("Yazılarım ekranda böyle görünür 🙂")
        self.sample.setAlignment(Qt.AlignmentFlag.AlignCenter)
        whole.addWidget(self.sample, 0, Qt.AlignmentFlag.AlignHCenter)
        whole.addWidget(self._label("Her Skydive’da geçerli isteklerin (her satıra bir tane)"))
        self.rules = QPlainTextEdit("\n".join(now["rules"]))
        self.rules.setPlaceholderText("Dosyaları hep D diskine kaydet")
        self.rules.setFixedHeight(96)
        self.rules.setFont(px_font(14))
        self.rules.setStyleSheet(f"QPlainTextEdit {{ background: {C.BAR_BG}; color: {C.TEXT}; border: 1px solid {C.BORDER_A}; border-radius: 3px; padding: 6px; }}")
        whole.addWidget(self.rules)
        whole.addWidget(self._label("Yazıya geç ve geri dön: Ctrl+Shift+F8.  Durdur: iki kez Esc.", 12))
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel = SkyPanel._button(self, "Vazgeç", "", self.reject)
        self.save = SkyPanel._button(self, "Kaydet", "", self._save, "primary")
        row.addWidget(self.cancel)
        row.addWidget(self.save)
        whole.addLayout(row)
        self._shown()

    def _label(self, text: str, px: int = 14) -> QLabel:
        lab = QLabel(text)
        lab.setFont(px_font(px))
        return lab

    def _pick(self, key: str, value) -> None:
        self.values[key] = value
        self._shown()

    def _paint(self, **new) -> None:
        from core import skydive_text
        self.values["look"] = skydive_text.style(self.values["look"], **new)
        self._shown()

    def _shown(self) -> None:
        look = self.values["look"]
        for (key, value), b in self.picks.items():
            if key in look:
                on_ = look[key] == value
                b.setStyleSheet(f"QPushButton {{ background: {value}; border: {3 if on_ else 1}px solid {C.PRI if on_ else C.BORDER_A}; border-radius: 12px; }}")
            else:
                b.setStyleSheet(btn_css("on" if self.values[key] == value else "dim", "center"))
        self.sample.setFont(px_font(look["size"], QFont.Weight.DemiBold))
        self.sample.setStyleSheet(f"color: {look['color']}; background: {look['background']}; border-radius: {look['size'] // 2 + 6}px; padding: 10px 16px;")

    def _save(self) -> None:
        self.on_apply({**self.values, "rules": [r for r in self.rules.toPlainText().split("\n") if r.strip()]})
        self.accept()


class SkyDesk:
    """The windows as one thing. command(): open | state | heard | answer | mark | bubble | bubble_gone | look | sketch | clear | aside | back | ring | typing | speed | make_way | clear_area |
    card | card_picture | card_close | card_copy | clipboard_picture | close."""

    def __init__(self):
        self.panel, self.layer, self.card = SkyPanel(), SkyLayer(), SkyCard()
        self._card_away = False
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
            self.unseen = all([excluded(p), excluded(l), excluded(self.card)])
            self.card.put.show()
        elif not self.live:
            return
        elif name == "close":
            self.live = False
            self._back.stop()
            l.clear()
            l.flying = False
            l.hide()
            p.done()
            self.card.put.hide()                           # nobody is left to write it for him; the words stay to be read
            if self._card_away or self.card.busy:
                self._card_away, self.card.busy = False, False
                self.card.fill({"text": self.card.words}) if self.card.words else self.card.hide()
        elif name == "state":
            p.set_state(d.get("state", ""), d.get("text", ""))
            l.flying = d.get("state") == "working"
            if l.flying and not self._back.isActive():
                l.wake()
        elif name == "heard":
            p.set_heard(d.get("text", ""))
        elif name == "answer":
            if not d.get("bubble"):                        # it stands on the screen already
                p.set_answer(d.get("text", ""))
        elif name == "bubble":
            l.bubble(d)
        elif name == "bubble_gone":
            l.bubble_gone(str(d.get("id", "")))
        elif name == "look":
            l.restyle(d)
        elif name == "sketch":
            l.sketch(d)
        elif name == "mark":
            l.mark(d)
        elif name == "clear":
            l.clear(d.get("keep") is True)
        elif name == "speed":
            p.speed.setText(d.get("text", ""))
        elif name == "make_way":
            p.make_way(d.get("x", 0), d.get("y", 0))
            self.card.make_way(self._here(d.get("x", 0), d.get("y", 0), d.get("x", 0), d.get("y", 0)))
        elif name == "clear_area":                         # something is going to be drawn there
            x0, y0, x1, y1 = d["rect"]
            p.make_way((x0 + x1) / 2, y0)
            self.card.make_way(self._here(x0, y0, x1, y1))
        elif name == "card":
            self.card.fill(d)
        elif name == "card_picture":
            self.card.show_picture(d)
        elif name == "card_close":
            self.card.close_card()
        elif name == "card_copy":
            self.card.copy_words()
        elif name == "clipboard_picture":
            QApplication.clipboard().setImage(QImage(d.get("path", "")))
        elif name == "typing":
            self.panel.switch_typing()
        elif name == "ring":
            l.ring_t0 = time.monotonic()
            if not self._back.isActive():
                l.wake()
        elif name == "aside" and d.get("look") and not self.unseen:        # this look would photograph them
            p.hide()
            l.hide()
            self._card_away = self.card.isVisible()
            self.card.hide()
            self._back.start()
        elif name == "back" and self._back.isActive():
            self._back.stop()
            self._return()

    def _here(self, x0, y0, x1, y1) -> QRectF:
        """Mouse coordinates as Qt counts them on the card's screen."""
        dpr = self.card.devicePixelRatioF() if platform.system() == "Windows" else 1.0
        g = self.card.screen().geometry()
        return QRectF(g.x() + (x0 - g.x()) / dpr, g.y() + (y0 - g.y()) / dpr, max(1.0, (x1 - x0) / dpr), max(1.0, (y1 - y0) / dpr))

    def _return(self) -> None:
        if self.live:
            self.panel.show()
            if self._card_away:
                self._card_away = False
                self.card.show()
            if self.layer._busy_with_words() or self.layer.flying:
                self.layer.wake()
