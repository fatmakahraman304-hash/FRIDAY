"""FRIDAY's core: a liquid orb of violet and pink light (Gece Moru).

Painted with QPainter only — no GPU, no assets. Everything on it means something:
- the outline flows slowly at rest and swells with the real voice level;
- listening sends soft ripples outward, speaking makes the light inside churn;
- thinking sets a ring of sparks orbiting it;
- muted / asleep it dims to a slow, almost still glow.

`step()` advances the motion by elapsed time (never by wall clock, so a state change
never makes it jump); `paint()` draws one frame at (cx, cy) with radius r.
"""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QConicalGradient, QImage, QPainter, QPainterPath, QPen,
                         QRadialGradient)

N_EDGE = 120           # points on the outline
N_SPARKS = 14          # thinking sparks


def _a(col: QColor, a: float) -> QColor:
    c = QColor(col)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _mix(a: QColor, b: QColor, k: float) -> QColor:
    k = max(0.0, min(1.0, k))
    return QColor.fromRgbF(*(x + (y - x) * k for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))


def motion_targets(speaking: bool, thinking: bool, muted: bool, state: str, amp: float) -> tuple[float, float]:
    """(flow rate, energy) the orb eases towards in each state."""
    if muted:
        return .08, .30
    if state == "SLEEPING":
        return .10, .34
    if thinking:
        return 1.40, .95
    if speaking:
        return .70 + .55 * amp, .85 + .15 * amp
    if state == "LISTENING":
        return .45 + .30 * amp, .78 + .22 * amp
    return .26, .62


class LiquidOrb:
    """State + renderer of the core."""

    # vertical extent in radii above / below the centre (ripples and halo included)
    TOP = 1.30
    BOTTOM = 1.30

    def __init__(self):
        self.flow = 0.0          # integrated flow phase
        self.t = 0.0             # integrated time
        self._rate = .26
        self._energy = .62
        self._amp = 0.0
        self._listen = 0.0       # 0..1 eased, ripples
        self._think = 0.0        # 0..1 eased, sparks
        self._ripples: list[float] = []
        self._next_ripple = 0.0
        self._halo: QImage | None = None
        self._halo_key = None
        self.born = 0.0          # 0 → 1: the orb gathers from points of light when FRIDAY starts
        self.dying = False       # set by collapse(): it drains back into a point when she closes

    def collapse(self) -> None:
        """Closing: the orb draws itself in and goes out (born eases back to 0)."""
        self.dying = True

    # ── motion ───────────────────────────────────────────────────────────────
    def step(self, dt: float, speaking: bool, thinking: bool, muted: bool, *, state: str = "", amp: float = 0.0) -> None:
        dt = min(0.10, max(0.0, dt))
        amp = 0.0 if muted or state in ("SLEEPING", "TEXT_READY") else max(0.0, min(1.0, amp))
        rate, energy = motion_targets(speaking, thinking, muted, state, amp)
        k = 1.0 - math.exp(-dt / .25)
        self._rate += (rate - self._rate) * k
        self._energy += (energy - self._energy) * (1.0 - math.exp(-dt / .18))
        self._amp += (amp - self._amp) * (1.0 - math.exp(-dt / .07))
        self._listen += ((1.0 if (state == "LISTENING" and not muted) else 0.0) - self._listen) * k
        self._think += ((1.0 if thinking and not muted else 0.0) - self._think) * k
        self.flow += dt * self._rate
        self.t += dt
        self.born = max(0.0, self.born - dt / .55) if self.dying else min(1.0, self.born + dt / 1.6)
        # ripples: born while listening or speaking, faster with the voice
        live = (state == "LISTENING" or speaking) and not muted
        self._ripples = [r + dt * (.55 + .5 * self._amp) for r in self._ripples if r < 1.0]
        if live and self.t >= self._next_ripple:
            self._ripples.append(0.0)
            self._next_ripple = self.t + (1.4 - .8 * self._amp)

    # ── shape ────────────────────────────────────────────────────────────────
    def grown(self) -> float:
        """How much of the orb exists: an ease-out with a soft overshoot while it forms."""
        b = self.born
        if self.dying:
            return b * b
        c = 1.4
        return 1 + (c + 1) * (b - 1) ** 3 + c * (b - 1) ** 2 if b < 1 else 1.0

    def radius_at(self, theta: float, r: float) -> float:
        """The outline: a few slow waves, deeper with energy and the voice."""
        r = r * self.grown()
        f, e, a = self.flow, self._energy, self._amp
        wob = (.016 * math.sin(2 * theta + f * 1.3) + .011 * math.sin(3 * theta - f * 1.9 + 1.1)
               + .006 * math.sin(5 * theta + f * 2.7 + 2.3) + .004 * math.sin(7 * theta - f * 3.4))
        return r * (.66 + .02 * e + wob * (0.5 + 1.2 * e) + .07 * a * (0.5 + 0.5 * math.sin(4 * theta + f * 6)))

    def outline(self, cx: float, cy: float, r: float) -> QPainterPath:
        path = QPainterPath()
        for i in range(N_EDGE + 1):
            th = 2 * math.pi * i / N_EDGE
            rr = self.radius_at(th, r)
            pt = QPointF(cx + math.cos(th) * rr, cy + math.sin(th) * rr)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        return path

    # ── frame ────────────────────────────────────────────────────────────────
    def paint(self, p: QPainter, cx: float, cy: float, r: float, main: QColor, acc: QColor,
              white: QColor, amp: float, live: bool, name: str = "", muted: bool = False) -> None:
        main, acc, white = QColor(main), QColor(acc), QColor(white)
        if muted:
            main = acc = _mix(main, QColor("#6a6585"), .7)
        e = self._energy
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g_k = max(0.0, min(1.0, self.grown()))
        if self.born < 1.0:                               # forming / going out: points of light
            p.setPen(Qt.PenStyle.NoPen)
            k = self.born
            for i in range(36):
                th = i * 2.399963 + self.t * .8
                d = r * (.66 + 1.4 * (1 - k) * (0.6 + 0.4 * math.sin(i * 1.7)))
                p.setBrush(QBrush(_a(_mix(main, acc, (i % 5) / 4), (1 - abs(2 * k - 1)) * .9)))
                s = 1.2 + 1.8 * (1 - k)
                p.drawEllipse(QPointF(cx + math.cos(th) * d, cy + math.sin(th) * d), s, s)
            if g_k <= 0.01:
                p.restore()
                return
        p.setOpacity(g_k)
        r0, r = r, r * max(0.05, self.grown())          # the outline scales itself; the light inside follows r

        # 1. halo — a cached, low-resolution glow image (cheap every frame)
        size = max(8, round(r * 2.6))
        key = (size, main.rgb(), acc.rgb())
        if self._halo is None or self._halo_key != key:
            img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            g = QPainter(img)
            rg = QRadialGradient(size / 2, size / 2, size / 2)
            rg.setColorAt(0.0, _a(main, .55))
            rg.setColorAt(0.35, _a(_mix(main, acc, .4), .22))
            rg.setColorAt(1.0, _a(acc, 0.0))
            g.fillRect(img.rect(), QBrush(rg))
            g.end()
            self._halo, self._halo_key = img, key
        p.setOpacity((.55 + .45 * e) * g_k)
        p.drawImage(QRectF(cx - r * 1.3, cy - r * 1.3, r * 2.6, r * 2.6), self._halo)
        p.setOpacity(g_k)

        # 2. ripples (listening / speaking)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in self._ripples:
            rad = r * (.70 + .58 * k)
            p.setPen(QPen(_a(_mix(main, acc, k), max(0.0, 1 - k) ** 1.6 * (.35 + .35 * self._listen)), 1.4 + 1.6 * (1 - k)))
            p.drawEllipse(QPointF(cx, cy), rad, rad)

        # 3. the liquid body
        body = self.outline(cx, cy, r0)
        deep = _mix(main, QColor("#0b0624"), .55)
        fill = QRadialGradient(cx - r * .16, cy - r * .20, r * .98)
        fill.setColorAt(0.0, _mix(main, white, .30))
        fill.setColorAt(0.30, main)
        fill.setColorAt(0.70, _mix(main, deep, .65))
        fill.setColorAt(1.0, _mix(deep, acc, .45))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fill))
        p.drawPath(body)

        # 4. light flowing inside: three soft blobs on slow orbits, added on top
        p.save()
        p.setClipPath(body)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        f = self.flow
        churn = .35 + .65 * max(self._amp, self._think * .6)
        for i, (col, sx, sy, ph, size_k) in enumerate(((acc, .9, 1.3, 0.0, .50), (_mix(main, acc, .5), 1.4, .8, 2.1, .55),
                                                     (_mix(white, main, .6), 1.1, 1.7, 4.2, .30))):
            bx = cx + r * .32 * math.sin(f * sx * (1 + churn) + ph)
            by = cy + r * .28 * math.cos(f * sy * (1 + churn) + ph * .7)
            br = r * size_k * (0.9 + .25 * self._amp)
            g = QRadialGradient(bx, by, br)
            g.setColorAt(0.0, _a(col, .16 + .16 * e))
            g.setColorAt(1.0, _a(col, 0.0))
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(bx, by), br, br)
        # iridescent sheen, turning slowly
        cg = QConicalGradient(cx, cy, (f * 40) % 360)
        cg.setColorAt(0.0, _a(acc, .16))
        cg.setColorAt(0.33, _a(main, 0.0))
        cg.setColorAt(0.66, _a(white, .10))
        cg.setColorAt(1.0, _a(acc, .16))
        p.setBrush(QBrush(cg))
        p.drawPath(body)
        p.restore()

        # 5. rim light: bright where the light comes from, fading round the back
        rim = QConicalGradient(cx, cy, 120 + (f * 18) % 360)
        rim.setColorAt(0.0, _a(white, .85))
        rim.setColorAt(0.25, _a(acc, .55))
        rim.setColorAt(0.55, _a(main, .12))
        rim.setColorAt(0.8, _a(acc, .45))
        rim.setColorAt(1.0, _a(white, .85))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(rim), 1.2 + 1.3 * e))
        p.drawPath(body)

        # 6. specular highlight — what makes it read as glass and liquid
        hl = QRadialGradient(cx - r * .26, cy - r * .30, r * .24)
        hl.setColorAt(0.0, _a(white, .55 * (.5 + .5 * e)))
        hl.setColorAt(1.0, _a(white, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(hl))
        p.drawEllipse(QPointF(cx - r * .26, cy - r * .30), r * .24, r * .16)

        # 7. thinking: sparks orbiting on a tilted ring
        if self._think > .02:
            for i in range(N_SPARKS):
                th = self.t * 1.6 + i * 2 * math.pi / N_SPARKS
                rx, ry = r * .98, r * .34
                tilt = .45
                x = math.cos(th) * rx
                y = math.sin(th) * ry
                px, py = x * math.cos(tilt) - y * math.sin(tilt), x * math.sin(tilt) + y * math.cos(tilt)
                front = math.sin(th) > 0
                s = (3.4 if front else 2.0) * (0.65 + 0.35 * math.sin(self.t * 5 + i))
                p.setBrush(QBrush(_a(_mix(acc, white, .5), self._think * (.95 if front else .35))))
                p.drawEllipse(QPointF(cx + px, cy + py), s, s)
        p.restore()
