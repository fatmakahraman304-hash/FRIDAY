"""HUD cards: what FRIDAY is doing right now, as small holograms on the HUD.

A column of glass cards down the right side of the centre view. Each slides in,
lives while its task runs (a spinning arc), turns ✓ or ✕ when it ends, and fades
away. Three kinds, described in core/hud_cards.py: action, gauge, info.

Everything here runs on the Qt thread; cards arrive through a MainWindow
signal. Cards are mouse-transparent except for a click, which dismisses one.
"""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from gui.style import px_font
from gui.theme import C

CARD_W, CARD_H, GAP = 300, 74, 10
MAX_CARDS = 4
SLIDE_S, FADE_S = 0.28, 0.45
LIFETIME = {"ok": 3.8, "fail": 7.0, "waiting": 5.0, "info": 7.0, "gauge": 3.2}
RUNNING_MAX_S = 180.0


def _colour(state: str) -> QColor:
    return QColor({"ok": C.GREEN, "fail": C.RED, "waiting": C.ACC}.get(state, C.PRI))


class HudCards(QWidget):
    """Overlay child of the HUD; covers it, draws cards at the right edge."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.cards: list[dict] = []
        self._drawn = QRectF()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        parent.installEventFilter(self)
        self._fit()
        self.hide()

    # ── data ──────────────────────────────────────────────────────────────
    def push(self, card: dict) -> None:
        if not isinstance(card, dict) or not card.get("kind"):
            return
        now = time.monotonic()
        for c in self.cards:
            if c["id"] == card.get("id") and not c.get("leaving"):
                c.update(card)
                c["changed"] = now
                c["until"] = self._until(c, now)
                break
        else:
            c = dict(card)
            c.setdefault("id", f"card:{now}")
            c["born"], c["changed"] = now, now
            c["until"] = self._until(c, now)
            self.cards.append(c)
            live = [x for x in self.cards if not x.get("leaving")]
            for old in live[:-MAX_CARDS]:
                old["leaving"] = now
        self._fit()
        self.show()
        self.raise_()
        self._timer.setInterval(33)
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    @staticmethod
    def _until(card: dict, now: float) -> float:
        state = card.get("state", "ok")
        if card.get("kind") == "action" and state == "running":
            return now + RUNNING_MAX_S
        if card.get("kind") == "timer":
            left = float(card.get("ends_at") or 0) - time.time()
            return now + max(0.0, left) + 4.0
        key = card.get("kind") if card.get("kind") in ("info", "gauge") else state
        return now + LIFETIME.get(key, 4.0)

    def dismiss_at(self, pos: QPointF) -> bool:
        for card, rect in self._layout():
            if rect.contains(pos) and not card.get("leaving"):
                card["leaving"] = time.monotonic()
                return True
        return False

    # ── geometry / time ───────────────────────────────────────────────────
    def eventFilter(self, obj, event):
        if obj is self.parent():
            if event.type() == QEvent.Type.Resize:
                self._fit()
            elif (event.type() == QEvent.Type.MouseButtonPress and self.isVisible()
                  and self.dismiss_at(QPointF(event.position()))):
                return True
        return False

    def _fit(self) -> None:
        p = self.parentWidget()
        if p is not None:
            self.setGeometry(p.rect())

    def _layout(self):
        x = self.width() - CARD_W - 18
        y = 18.0
        now = time.monotonic()
        out = []
        for c in self.cards:
            slide = min(1.0, (now - c["born"]) / SLIDE_S)
            ease = 1 - (1 - slide) ** 3
            dx = (1 - ease) * (CARD_W + 30)
            out.append((c, QRectF(x + dx, y, CARD_W, CARD_H)))
            y += CARD_H + GAP
        return out

    def _tick(self) -> None:
        now = time.monotonic()
        for c in self.cards:
            if not c.get("leaving") and now >= c["until"]:
                c["leaving"] = now
        self.cards = [c for c in self.cards if not c.get("leaving") or now - c["leaving"] < FADE_S]
        if not self.cards:
            self._timer.stop()
            self.hide()
        else:
            # Full frame rate only while something moves (a spinner, a slide,
            # a fade, a flare); a lone countdown repaints once a second.
            moving = any(c.get("leaving") or now - c["born"] < SLIDE_S + 0.1 or now - c["changed"] < 0.7
                         or (c.get("kind") == "action" and c.get("state") == "running") for c in self.cards)
            want = 33 if moving else 1000
            if self._timer.interval() != want:
                self._timer.setInterval(want)
        self._update_cards()

    def _update_cards(self) -> None:
        """Only where cards are and were: under this layer lies the core, and the whole of it was painted again with every spinner."""
        now = QRectF()
        for _card, r in self._layout():
            now = now.united(r)
        self.update(now.united(self._drawn).adjusted(-6, -6, 6, 6).toAlignedRect())
        self._drawn = now

    # ── drawing ───────────────────────────────────────────────────────────
    def paintEvent(self, _):
        if not self.cards:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        title_f = px_font(11, QFont.Weight.Bold, spacing=1.4)
        detail_f = px_font(12)
        big_f = px_font(24, QFont.Weight.DemiBold)
        icon_f = px_font(18, QFont.Weight.Bold)
        for card, r in self._layout():
            alpha = 1.0
            if card.get("leaving"):
                alpha = max(0.0, 1 - (now - card["leaving"]) / FADE_S)
            alpha *= min(1.0, (now - card["born"]) / SLIDE_S + 0.2)
            p.setOpacity(alpha)
            state = card.get("state", "running")
            accent = _colour(state if card.get("kind") == "action" else card.get("state", "ok"))
            if card.get("kind") in ("info", "gauge") and state == "ok":
                accent = QColor(C.PRI)
            self._frame(p, r, accent, now - card["changed"])
            # icon / gauge disc on the left
            disc = QRectF(r.left() + 12, r.top() + (r.height() - 48) / 2, 48, 48)
            if card.get("kind") == "gauge":
                self._gauge(p, disc, card.get("value"), accent)
            elif card.get("kind") == "timer":
                self._timer_ring(p, disc, card, accent)
            else:
                self._disc(p, disc, card, state, accent, now, icon_f)
            # text
            tx = disc.right() + 12
            tw = r.right() - tx - 12
            p.setFont(title_f)
            p.setPen(accent)
            p.drawText(QRectF(tx, r.top() + 10, tw, 16), Qt.AlignmentFlag.AlignVCenter, str(card.get("title", "")))
            if card.get("kind") == "timer":
                left = max(0, int(float(card.get("ends_at") or 0) - time.time()))
                card = dict(card, value=f"{left // 60:02d}:{left % 60:02d}" if left else "SÜRE DOLDU")
            if card.get("kind") in ("info", "timer") and card.get("value"):
                p.setFont(big_f)
                p.setPen(QColor(C.TEXT))
                p.drawText(QRectF(tx, r.top() + 24, tw, 28), Qt.AlignmentFlag.AlignVCenter, str(card["value"]))
                detail_y = r.top() + 50
            else:
                detail_y = r.top() + 30
            p.setFont(detail_f)
            p.setPen(QColor(C.TEXT_MED))
            fm = QFontMetricsF(detail_f)
            detail = str(card.get("detail") or {"running": "çalışıyor…", "ok": "tamam", "fail": "olmadı",
                                                  "waiting": "arka planda sürüyor"}.get(state, ""))
            p.drawText(QRectF(tx, detail_y, tw, 18), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(detail, Qt.TextElideMode.ElideRight, tw))
        p.setOpacity(1.0)
        p.end()

    @staticmethod
    def _frame(p: QPainter, r: QRectF, accent: QColor, since_change: float) -> None:
        cut = 10.0
        path = QPainterPath()
        path.moveTo(r.left() + cut, r.top())
        path.lineTo(r.right(), r.top())
        path.lineTo(r.right(), r.bottom() - cut)
        path.lineTo(r.right() - cut, r.bottom())
        path.lineTo(r.left(), r.bottom())
        path.lineTo(r.left(), r.top() + cut)
        path.closeSubpath()
        bg = QLinearGradient(r.topLeft(), r.bottomRight())
        a, b = QColor(C.PANEL2), QColor(C.BG)
        a.setAlpha(215)
        b.setAlpha(225)
        bg.setColorAt(0, a)
        bg.setColorAt(1, b)
        p.fillPath(path, bg)
        flash = max(0.0, 1 - since_change / 0.6)         # a brief flare when the card changes
        glow = QColor(accent)
        glow.setAlphaF(0.25 + 0.45 * flash)
        p.setPen(QPen(glow, 4))
        p.drawPath(path)
        p.setPen(QPen(accent, 1.2))
        p.drawPath(path)
        # a short bright bar on the left edge, like the coding hologram's header
        p.fillRect(QRectF(r.left(), r.top() + cut + 4, 2.5, r.height() - 2 * cut - 8), accent)

    @staticmethod
    def _disc(p, disc: QRectF, card: dict, state: str, accent: QColor, now: float, font) -> None:
        ring = QColor(accent)
        ring.setAlpha(70)
        p.setPen(QPen(ring, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(disc)
        if state == "running":
            p.setPen(QPen(accent, 2.6, cap=Qt.PenCapStyle.RoundCap))
            start = int((now * 360 * 1.2) % 360 * 16)
            p.drawArc(disc.adjusted(2, 2, -2, -2), -start, 100 * 16)
            p.drawArc(disc.adjusted(8, 8, -8, -8), start, 60 * 16)
            glyph = card.get("icon") or "•"
        else:
            p.setPen(QPen(accent, 2))
            p.drawEllipse(disc.adjusted(2, 2, -2, -2))
            glyph = {"ok": "✓", "fail": "✕", "waiting": "…"}.get(state, card.get("icon") or "•")
            if card.get("kind") == "info":
                glyph = card.get("icon") or "•"
        p.setFont(font)
        p.setPen(QColor(C.TEXT) if state == "running" else accent)
        p.drawText(disc, Qt.AlignmentFlag.AlignCenter, str(glyph))

    @staticmethod
    def _timer_ring(p, disc: QRectF, card: dict, accent: QColor) -> None:
        total = max(1.0, float(card.get("total") or 1))
        left = max(0.0, float(card.get("ends_at") or 0) - time.time())
        track = QColor(C.PRI_GHO)
        arc = disc.adjusted(3, 3, -3, -3)
        p.setPen(QPen(track, 5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(arc)
        p.setPen(QPen(QColor(C.ACC) if left / total < 0.15 else accent, 5, cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(arc, 90 * 16, int(360 * 16 * left / total))
        p.setFont(px_font(16, QFont.Weight.Bold))
        p.setPen(QColor(C.TEXT))
        p.drawText(disc, Qt.AlignmentFlag.AlignCenter, str(card.get("icon") or "◔"))

    @staticmethod
    def _gauge(p, disc: QRectF, value, accent: QColor) -> None:
        track = QColor(C.PRI_GHO)
        p.setPen(QPen(track, 5, cap=Qt.PenCapStyle.RoundCap))
        arc = disc.adjusted(3, 3, -3, -3)
        p.drawArc(arc, 225 * 16, -270 * 16)
        if isinstance(value, (int, float)):
            p.setPen(QPen(accent, 5, cap=Qt.PenCapStyle.RoundCap))
            p.drawArc(arc, 225 * 16, int(-270 * 16 * max(0, min(100, value)) / 100))
            # ticks
            p.setPen(QPen(QColor(C.TEXT_DIM), 1))
            c = disc.center()
            for i in range(0, 11):
                a = math.radians(225 - 27 * i)
                r1, r2 = disc.width() / 2 + 2, disc.width() / 2 + 5
                p.drawLine(QPointF(c.x() + math.cos(a) * r1, c.y() - math.sin(a) * r1),
                           QPointF(c.x() + math.cos(a) * r2, c.y() - math.sin(a) * r2))
            p.setFont(px_font(13, QFont.Weight.Bold))
            p.setPen(QColor(C.TEXT))
            p.drawText(disc, Qt.AlignmentFlag.AlignCenter, f"{int(value)}")
