"""A HUD pulse on every click: two rings and a burst of ticks where the finger landed.

Installed once; it watches every window that comes to the front, so every button
in every window gets it — existing ones and ones written later — without a line
of code in any of them. The pulse is a short-lived, mouse-transparent child of the
clicked window, drawn on top and gone in half a second. Nothing about the
button's own behaviour changes; the filter only looks.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import math

from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPointF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QApplication, QWidget

from gui.theme import C

RADIUS = 44
DURATION_MS = 520
TICKS = 8

_installed: "ClickFx | None" = None


class Pulse(QWidget):
    def __init__(self, host: QWidget, centre: QPoint, colour: str):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        size = RADIUS * 2 + 8
        self.setGeometry(centre.x() - size // 2, centre.y() - size // 2, size, size)
        self.colour = QColor(colour)
        self.t = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(DURATION_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self.close)
        self.show()
        self.raise_()
        self.anim.start()

    def _step(self, value) -> None:
        self.t = float(value)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        fade = 1.0 - self.t
        ring = QColor(self.colour)
        ring.setAlphaF(0.85 * fade)
        p.setPen(QPen(ring, 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r1 = 6 + (RADIUS - 6) * self.t
        p.drawEllipse(c, r1, r1)
        if self.t > 0.18:                       # a second, later ring
            t2 = (self.t - 0.18) / 0.82
            ring2 = QColor(self.colour)
            ring2.setAlphaF(0.5 * (1 - t2))
            p.setPen(QPen(ring2, 1.2, Qt.PenStyle.DashLine))
            r2 = 4 + (RADIUS * 0.7) * t2
            p.drawEllipse(c, r2, r2)
        spark = QColor(C.ACC)
        spark.setAlphaF(0.9 * fade)
        p.setPen(QPen(spark, 1.6))
        inner, outer = r1 * 0.55, r1 * 0.55 + 7 * fade + 2
        for i in range(TICKS):
            a = (2 * math.pi * i / TICKS) + 0.3
            p.drawLine(QPointF(c.x() + math.cos(a) * inner, c.y() + math.sin(a) * inner),
                       QPointF(c.x() + math.cos(a) * outer, c.y() + math.sin(a) * outer))
        glow = QColor(self.colour)
        glow.setAlphaF(0.35 * fade)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, 5 * fade + 1, 5 * fade + 1)
        p.end()


class ClickFx(QObject):
    """Watches the windows, not the widgets: a filter on the whole application was called, in Python, for every event of
    every object, and PyQt sometimes fell over one that was just being built or taken down (a crash without a traceback)."""

    def __init__(self, app: QApplication):
        super().__init__(app)
        self.enabled = True
        self.pulses = 0
        app.focusWindowChanged.connect(self.watch)
        for window in app.topLevelWindows():
            self.watch(window)

    def watch(self, window) -> None:
        if window is not None:
            window.removeEventFilter(self)                 # a window that comes to the front again is watched once
            window.installEventFilter(self)

    def eventFilter(self, window, event):
        if self.enabled and event.type() == QEvent.Type.MouseButtonPress:
            try:
                self._pulse(window, event.position().toPoint())
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)  # an effect must never cost a click
        return False

    def _pulse(self, window, pos: QPoint) -> None:
        host = next((w for w in QApplication.topLevelWidgets() if w.windowHandle() is window), None)
        button = host.childAt(pos) if host is not None else None
        while button is not None and not isinstance(button, QAbstractButton):
            button = button.parentWidget()
        if button is None or button is host or not button.isEnabled():
            return
        Pulse(host, pos, C.ACC if button.property("danger") else C.PRI)
        self.pulses += 1


def install(app: QApplication | None = None) -> ClickFx | None:
    """Install once per process; later calls return the same filter."""
    global _installed
    app = app or QApplication.instance()
    if app is None:
        return None
    if _installed is None:
        _installed = ClickFx(app)
    return _installed


class Reveal(QWidget):
    """A page opening like a hologram: corner brackets spring out from the
    centre and a bright scan line sweeps down over the new view. Laid over the
    widget that changed, mouse-transparent, gone after REVEAL_MS."""

    REVEAL_MS = 460

    def __init__(self, host: QWidget, colour: str | None = None):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setGeometry(host.rect())
        self.colour = QColor(colour or C.PRI)
        self.t = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(self.REVEAL_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self.close)
        self.show()
        self.raise_()
        self.anim.start()

    def _step(self, value) -> None:
        self.t = float(value)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, t = self.width(), self.height(), self.t
        fade = 1.0 - t
        # a dark veil lifting off the new view
        veil = QColor(C.BG)
        veil.setAlphaF(0.55 * fade)
        p.fillRect(self.rect(), veil)
        # corner brackets travelling from the centre to the edges
        cx, cy = w / 2, h / 2
        bw, bh = (w / 2 - 10) * t + 30 * fade, (h / 2 - 10) * t + 20 * fade
        arm = max(14.0, min(w, h) * 0.06)
        pen = QColor(self.colour)
        pen.setAlphaF(0.9 * (1 - t * 0.6))
        p.setPen(QPen(pen, 2.0))
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = cx + sx * bw, cy + sy * bh
                p.drawLine(QPointF(x, y), QPointF(x - sx * arm, y))
                p.drawLine(QPointF(x, y), QPointF(x, y - sy * arm))
        # scan line sweeping down
        y = h * t
        line = QColor(self.colour)
        line.setAlphaF(0.8 * fade)
        p.setPen(QPen(line, 1.5))
        p.drawLine(QPointF(0, y), QPointF(w, y))
        glow = QColor(self.colour)
        glow.setAlphaF(0.12 * fade)
        p.fillRect(int(0), int(max(0, y - 26)), w, 26, glow)
        p.end()


def reveal(widget: QWidget) -> None:
    """Play the opening effect over `widget` (no-op when it is not shown)."""
    try:
        if widget is not None and widget.isVisible() and widget.width() > 40 and widget.height() > 40:
            Reveal(widget)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
