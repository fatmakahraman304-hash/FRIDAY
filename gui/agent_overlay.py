"""What the screen agent is doing, drawn over the whole desktop while FRIDAY's
own window is minimised: a status pill at the top of the screen (step, plan,
"move the mouse to stop") and an expanding ring where it just clicked.

The overlay never takes input (Qt.WindowTransparentForInput — clicks go
straight through) and is hidden before every look and every action, so it is
never in a screenshot the model reads and never under a click FRIDAY makes.
Qt thread only; the agent's worker reaches it through MainWindow signals.
"""
from __future__ import annotations

import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from gui.style import px_font
from gui.theme import C

RING_S = 0.6


class AgentOverlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text = ""
        self.sub = ""
        self.plan: list = []
        self.progress = 0
        self.ring_at: QPointF | None = None
        self.ring_t0 = 0.0
        self.ring_kind = "click"
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)

    # ── commands (Qt thread) ──
    def status(self, text: str, sub: str = "", plan=None, progress: int = 0) -> None:
        self.text, self.sub = str(text or ""), str(sub or "")
        if plan is not None:
            self.plan = list(plan)
        self.progress = int(progress or 0)
        self._fit_and_show()

    def ring(self, kind: str = "click") -> None:
        self.ring_at = QPointF(self.mapFromGlobal(QCursor.pos()))
        self.ring_t0 = time.monotonic()
        self.ring_kind = kind
        self._fit_and_show()

    def conceal(self) -> None:
        self._timer.stop()
        self.hide()

    def _fit_and_show(self) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self._timer.start()

    # ── drawing ──
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        if self.text:
            p.setFont(px_font(14, QFont.Weight.DemiBold))
            fm = QFontMetricsF(p.font())
            line = self.text
            sub = self.sub or "Fareyi oynatırsan ya da 'dur' dersen bırakırım"
            sw = max(fm.horizontalAdvance(line), QFontMetricsF(px_font(11)).horizontalAdvance(sub)) + 70
            sw = min(sw, w - 40)
            r = QRectF((w - sw) / 2, 14, sw, 58)
            bg = QColor(C.BG)
            bg.setAlpha(215)
            p.setPen(QPen(QColor(C.PRI), 1.4))
            p.setBrush(bg)
            p.drawRoundedRect(r, 14, 14)
            p.setBrush(Qt.BrushStyle.NoBrush)
            pulse = 0.5 + 0.5 * abs(((time.monotonic() * 1.6) % 2) - 1)
            dot = QColor(C.ACC)
            dot.setAlphaF(0.4 + 0.6 * pulse)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(dot)
            p.drawEllipse(QPointF(r.left() + 22, r.top() + 22), 6, 6)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(C.TEXT))
            p.drawText(QRectF(r.left() + 38, r.top() + 8, r.width() - 50, 26), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(line, Qt.TextElideMode.ElideRight, r.width() - 50))
            p.setFont(px_font(11))
            p.setPen(QColor(C.TEXT_MED))
            p.drawText(QRectF(r.left() + 38, r.top() + 32, r.width() - 50, 18), Qt.AlignmentFlag.AlignVCenter, sub)
            if self.plan:                                    # plan progress ticks under the pill
                n = len(self.plan)
                tw = 18.0
                x0 = (w - n * tw) / 2
                for i in range(n):
                    c = QColor(C.ACC if i + 1 == self.progress else C.PRI if i + 1 < self.progress else C.PRI_GHO)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(c)
                    p.drawRoundedRect(QRectF(x0 + i * tw, r.bottom() + 7, 12, 4), 2, 2)
                p.setBrush(Qt.BrushStyle.NoBrush)
        if self.ring_at is not None:
            k = (time.monotonic() - self.ring_t0) / RING_S
            if k < 1:
                col = QColor(C.ACC if self.ring_kind == "click" else C.PRI)
                col.setAlphaF(max(0.0, 1 - k))
                p.setPen(QPen(col, 3))
                rad = 10 + 34 * k
                p.drawEllipse(self.ring_at, rad, rad)
                p.setPen(QPen(col, 1.5))
                p.drawEllipse(self.ring_at, rad * 0.55, rad * 0.55)
            else:
                self.ring_at = None
        p.end()
