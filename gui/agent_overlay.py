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

from gui.style import chamfer, px_font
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
        self.card: dict | None = None        # "page opened" card (core/front.py)
        self.card_t0 = 0.0
        self.card_until = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._beat)
        self._drawn = QRectF()               # where something stood last time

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

    def show_card(self, card: dict) -> None:
        """A holographic card that unfolds at the top right like a page, then fades."""
        self.card = dict(card or {})
        self.card_t0 = time.monotonic()
        self.card_until = self.card_t0 + float(self.card.get("seconds") or 5.0)
        self._fit_and_show()

    def _beat(self) -> None:
        """The layer is as large as the screen, and Windows carries over all of it that was painted: only what moves is.
        A line that only stands there blinks ten times a second."""
        now, w = QRectF(), float(self.width())
        if self.text:
            now = now.united(QRectF(0, 0, w, 100))
        if self.ring_at is not None:
            now = now.united(QRectF(self.ring_at.x() - 50, self.ring_at.y() - 50, 100, 100))
        if self.card is not None:
            now = now.united(QRectF(w - 460, 14, 446, 180))
        moves = self.ring_at is not None or self.card is not None
        self._timer.setInterval(33 if moves else 100)
        area, self._drawn = now.united(self._drawn), now
        if area.isEmpty():
            self.conceal()                   # nothing left to show
        else:
            self.update(area.toAlignedRect())

    def conceal(self) -> None:
        self._timer.stop()
        self.hide()

    def _fit_and_show(self) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self.update()
        self._timer.start(33)

    # ── drawing ──
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        now = time.monotonic()
        if self.card is not None:
            if now >= self.card_until:
                self.card = None
            else:
                self._paint_card(p, w, now)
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
            p.drawPolygon(chamfer(r, 12))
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
        if self.card is None and self.ring_at is None and not self.text:
            self.conceal()                           # nothing left to show: get out of the way

    def _paint_card(self, p: QPainter, w: int, now: float) -> None:
        c = self.card
        t_in = min(1.0, (now - self.card_t0) / 0.35)
        t_out = min(1.0, max(0.0, (self.card_until - now) / 0.4))
        alpha = min(t_in, t_out)
        ease = 1 - (1 - t_in) ** 3
        cw, full_h = 420.0, 150.0
        h = 18 + (full_h - 18) * ease                      # unfolds like a page
        r = QRectF(w - cw - 28, 28, cw, h)
        p.setOpacity(alpha)
        bg = QColor(C.BG)
        bg.setAlpha(225)
        p.setPen(QPen(QColor(C.PRI), 1.4))
        p.setBrush(bg)
        p.drawRoundedRect(r, 6, 6)
        p.setBrush(Qt.BrushStyle.NoBrush)
        glow = QColor(C.PRI)
        glow.setAlpha(70)
        p.setPen(QPen(glow, 6))
        p.drawRoundedRect(r, 6, 6)
        p.fillRect(QRectF(r.left() + 14, r.top() + 8, 46, 3), QColor(C.ACC))
        if ease < 1:                                       # scan line while it opens
            scan = QColor(C.PRI)
            scan.setAlpha(160)
            p.setPen(QPen(scan, 2))
            p.drawLine(QPointF(r.left() + 4, r.bottom() - 2), QPointF(r.right() - 4, r.bottom() - 2))
        if ease > 0.6:
            p.setClipRect(r)
            p.setFont(px_font(11, QFont.Weight.Bold, spacing=2.0))
            p.setPen(QColor(C.GREEN))
            p.drawText(QRectF(r.left() + 16, r.top() + 18, r.width() - 32, 18), Qt.AlignmentFlag.AlignVCenter,
                       "✓ " + str(c.get("head") or "AÇILDI"))
            p.setFont(px_font(22, QFont.Weight.DemiBold))
            p.setPen(QColor(C.TEXT))
            fm = QFontMetricsF(p.font())
            p.drawText(QRectF(r.left() + 16, r.top() + 40, r.width() - 32, 32), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(str(c.get("app") or ""), Qt.TextElideMode.ElideRight, r.width() - 32))
            p.setFont(px_font(12))
            p.setPen(QColor(C.TEXT_MED))
            fm = QFontMetricsF(p.font())
            for i, line in enumerate(x for x in (c.get("window"), c.get("detail")) if x):
                if i > 1:
                    break
                p.drawText(QRectF(r.left() + 16, r.top() + 78 + i * 22, r.width() - 32, 20),
                           Qt.AlignmentFlag.AlignVCenter,
                           fm.elidedText(str(line), Qt.TextElideMode.ElideRight, r.width() - 32))
            # a thin bar that runs out with the card's time
            left = max(0.0, (self.card_until - now) / max(0.1, self.card_until - self.card_t0))
            p.fillRect(QRectF(r.left() + 16, r.bottom() - 10, (r.width() - 32) * left, 2), QColor(C.PRI))
            p.setClipping(False)
        p.setOpacity(1.0)
