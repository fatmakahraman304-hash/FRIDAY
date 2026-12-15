"""FRIDAY's core: an arc reactor of cyan light (ARC MAVİ).

The design the user chose: a ring of ticks, three dashed rings turning at
different speeds, the processor load as a cyan arc and the memory load as an
amber arc, ten reactor segments and a glowing core with a voice spectrum
round it. Painted with QPainter only — no GPU, no assets — and everything on
it means something:

- the arcs are the real processor and memory load (`set_load`, from psutil);
- the rings turn at a rate the state sets; thinking speeds them up and sends
  sparks round the outside;
- the spectrum round the core and the core's brightness follow the real
  voice level; listening sends soft ripples outward;
- muted / asleep it dims to a slow, almost still glow.

Same interface as the older LiquidOrb (gui/orb.py): `step()` advances by
elapsed time, `paint()` draws one frame at (cx, cy) with radius r, `TOP` /
`BOTTOM` give the vertical extent, `collapse()` drains it when FRIDAY closes.
"""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPen, QRadialGradient

from gui.orb import _a, _mix, motion_targets

N_TICKS = 72
N_SEGMENTS = 10
N_BARS = 64
N_SPARKS = 12


class ArcReactor:
    """State + renderer of the core."""

    TOP = 1.18
    BOTTOM = 1.18

    def __init__(self):
        self.flow = 0.0
        self.t = 0.0
        self._rate = .26
        self._energy = .62
        self._amp = 0.0
        self._listen = 0.0
        self._think = 0.0
        self._ripples: list[float] = []
        self._next_ripple = 0.0
        self._glow: QImage | None = None
        self._glow_key = None
        self.cpu = 0.0              # shown, eased
        self.ram = 0.0
        self._cpu_t = 0.0           # target from set_load
        self._ram_t = 0.0
        self.born = 0.0
        self.dying = False
        self.labels = True          # İŞLEMCİ / BELLEK beside the core

    def collapse(self) -> None:
        self.dying = True

    def set_load(self, cpu: float, ram: float) -> None:
        """Processor and memory use, 0..1 (or 0..100)."""
        def norm(v):
            try:
                v = float(v)
            except (TypeError, ValueError):
                return 0.0
            if v > 1.0:
                v /= 100.0
            return max(0.0, min(1.0, v))
        self._cpu_t, self._ram_t = norm(cpu), norm(ram)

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
        kl = 1.0 - math.exp(-dt / .6)
        self.cpu += (self._cpu_t - self.cpu) * kl
        self.ram += (self._ram_t - self.ram) * kl
        self.flow += dt * self._rate
        self.t += dt
        self.born = max(0.0, self.born - dt / .55) if self.dying else min(1.0, self.born + dt / 1.6)
        live = (state == "LISTENING" or speaking) and not muted
        self._ripples = [r + dt * (.55 + .5 * self._amp) for r in self._ripples if r < 1.0]
        if live and self.t >= self._next_ripple:
            self._ripples.append(0.0)
            self._next_ripple = self.t + (1.4 - .8 * self._amp)

    def grown(self) -> float:
        b = self.born
        if self.dying:
            return b * b
        c = 1.4
        return 1 + (c + 1) * (b - 1) ** 3 + c * (b - 1) ** 2 if b < 1 else 1.0

    # ── pieces ───────────────────────────────────────────────────────────────
    @staticmethod
    def _arc(p: QPainter, cx: float, cy: float, rad: float, start_deg: float, span_deg: float) -> None:
        """Clockwise arc from 12 o'clock (Qt counts anticlockwise from 3)."""
        rect = QRectF(cx - rad, cy - rad, rad * 2, rad * 2)
        p.drawArc(rect, round((90 - start_deg) * 16), round(-span_deg * 16))

    def _ensure_glow(self, r: float, main: QColor) -> None:
        size = max(8, round(r * 2.4))
        key = (size, main.rgb())
        if self._glow is not None and self._glow_key == key:
            return
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        g = QPainter(img)
        rg = QRadialGradient(size / 2, size / 2, size / 2)
        rg.setColorAt(0.0, _a(main, .42))
        rg.setColorAt(0.30, _a(main, .14))
        rg.setColorAt(1.0, _a(main, 0.0))
        g.fillRect(img.rect(), QBrush(rg))
        g.end()
        self._glow, self._glow_key = img, key

    # ── frame ────────────────────────────────────────────────────────────────
    def paint(self, p: QPainter, cx: float, cy: float, r: float, main: QColor, acc: QColor,
              white: QColor, amp: float, live: bool, name: str = "", muted: bool = False,
              amber: QColor | None = None) -> None:
        main, acc, white = QColor(main), QColor(acc), QColor(white)
        amber = QColor(amber) if amber is not None else QColor("#ffb341")
        if muted:
            main = acc = _mix(main, QColor("#5a6e7c"), .7)
            amber = _mix(amber, QColor("#5a6e7c"), .7)
        e = self._energy
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g_k = max(0.0, min(1.0, self.grown()))
        if self.born < 1.0:                       # forming / going out: points of light
            p.setPen(Qt.PenStyle.NoPen)
            k = self.born
            for i in range(36):
                th = i * 2.399963 + self.t * .8
                d = r * (.9 + 1.2 * (1 - k) * (0.6 + 0.4 * math.sin(i * 1.7)))
                p.setBrush(QBrush(_a(_mix(main, white, (i % 5) / 8), (1 - abs(2 * k - 1)) * .9)))
                s = 1.2 + 1.8 * (1 - k)
                p.drawEllipse(QPointF(cx + math.cos(th) * d, cy + math.sin(th) * d), s, s)
            if g_k <= 0.01:
                p.restore()
                return
        p.setOpacity(g_k)
        r = r * max(0.05, self.grown())
        f = self.flow

        # 1. glow behind everything (cached image)
        self._ensure_glow(r, main)
        p.setOpacity((.6 + .4 * e) * g_k)
        p.drawImage(QRectF(cx - r * 1.2, cy - r * 1.2, r * 2.4, r * 2.4), self._glow)
        p.setOpacity(g_k)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # 2. listening / speaking ripples
        for k in self._ripples:
            rad = r * (.42 + .62 * k)
            p.setPen(QPen(_a(main, max(0.0, 1 - k) ** 1.6 * (.30 + .30 * self._listen)), 1.2 + 1.4 * (1 - k)))
            p.drawEllipse(QPointF(cx, cy), rad, rad)

        # 3. outer tick ring (fixed, the instrument's scale)
        r_t = r * 1.0
        for i in range(N_TICKS):
            th = 2 * math.pi * i / N_TICKS
            major = i % 6 == 0
            l0, l1 = r_t * (0.955 if major else 0.972), r_t
            p.setPen(QPen(_a(main, .85 if major else .38), 2.0 if major else 1.1))
            c, s = math.cos(th), math.sin(th)
            p.drawLine(QPointF(cx + c * l0, cy + s * l0), QPointF(cx + c * l1, cy + s * l1))

        # 4. three dashed rings turning at their own speeds
        for rad_k, speed, dash, alpha, width in ((.93, 22, (3, 6), .55, 1.2), (.62, -34, (10, 8), .42, 1.4),
                                                 (.48, 55, (1, 5), .60, 1.6)):
            pen = QPen(_a(main, alpha), width)
            pen.setDashPattern(list(dash))
            pen.setDashOffset((f * speed) % 400)
            p.setPen(pen)
            p.drawEllipse(QPointF(cx, cy), r * rad_k, r * rad_k)

        # 5. load arcs: processor (cyan), memory (amber), each on a faint track
        for rad_k, val, col in ((.855, self.cpu, main), (.79, self.ram, amber)):
            p.setPen(QPen(_a(col, .14), 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawEllipse(QPointF(cx, cy), r * rad_k, r * rad_k)
            if val > .004:
                p.setPen(QPen(_a(col, .30), 11.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                self._arc(p, cx, cy, r * rad_k, 0, 360 * val)
                p.setPen(QPen(_a(_mix(col, white, .25), .95), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                self._arc(p, cx, cy, r * rad_k, 0, 360 * val)

        # 6. ten reactor segments, turning slowly
        seg_r0, seg_r1 = r * .66, r * .73
        p.setPen(Qt.PenStyle.NoPen)
        rot = (f * 9) % 360
        for i in range(N_SEGMENTS):
            a0 = rot + i * 360 / N_SEGMENTS
            span = 360 / N_SEGMENTS - 7
            lit = .35 + .45 * max(0.0, math.sin(self.t * 1.3 + i * .9)) * (.4 + .6 * e)
            p.setPen(QPen(_a(main, lit), seg_r1 - seg_r0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            self._arc(p, cx, cy, (seg_r0 + seg_r1) / 2, a0, span)

        # 7. voice spectrum round the core
        a_live = max(self._amp, amp if live else 0.0)
        r_b = r * .38
        for i in range(N_BARS):
            th = 2 * math.pi * i / N_BARS - math.pi / 2
            w = (math.sin(i * .7 + self.t * 7) * .5 + .5) * (math.sin(i * .23 - self.t * 3) * .4 + .6)
            h = r * (.012 + .085 * a_live * w)
            c, s = math.cos(th), math.sin(th)
            p.setPen(QPen(_a(_mix(main, white, .3), .35 + .6 * a_live), 1.6, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx + c * r_b, cy + s * r_b), QPointF(cx + c * (r_b + h), cy + s * (r_b + h)))

        # 8. the core: white-hot centre, cyan body, a crisp rim
        r_c = r * (.30 + .025 * a_live)
        core = QRadialGradient(cx, cy, r_c)
        core.setColorAt(0.0, _a(white, .98))
        core.setColorAt(0.28, _a(_mix(white, main, .35), .95))
        core.setColorAt(0.62, _a(main, .55 + .3 * e))
        core.setColorAt(1.0, _a(main, .0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(core))
        p.drawEllipse(QPointF(cx, cy), r_c, r_c)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_a(main, .85), 1.6))
        p.drawEllipse(QPointF(cx, cy), r * .25, r * .25)
        # the three inner bars of an arc reactor
        p.setPen(QPen(_a(white, .55 + .35 * e), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for i in range(3):
            th = math.radians(-90 + i * 120 + (f * 12) % 360)
            c, s = math.cos(th), math.sin(th)
            p.drawLine(QPointF(cx + c * r * .10, cy + s * r * .10), QPointF(cx + c * r * .21, cy + s * r * .21))

        # 9. thinking: sparks orbiting outside the tick ring
        if self._think > .02:
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(N_SPARKS):
                th = self.t * 1.8 + i * 2 * math.pi / N_SPARKS
                d = r * (1.06 + .03 * math.sin(self.t * 4 + i))
                s = 2.6 * (0.6 + 0.4 * math.sin(self.t * 5 + i))
                p.setBrush(QBrush(_a(_mix(acc, white, .4), self._think * .9)))
                p.drawEllipse(QPointF(cx + math.cos(th) * d, cy + math.sin(th) * d), s, s)

        # 10. İŞLEMCİ / BELLEK readouts beside the core
        if self.labels and r > 90:
            try:
                from gui.style import px_font
                small, big = px_font(max(10, round(r * .045)), QFont.Weight.Medium, spacing=1.6), \
                    px_font(max(16, round(r * .11)), QFont.Weight.DemiBold)
            except Exception:
                small, big = QFont(), QFont()
            for side, title, val, col in ((-1, "İŞLEMCİ", self.cpu, main), (1, "BELLEK", self.ram, amber)):
                x = cx + side * r * 1.30
                box = QRectF(x - r * .36, cy - r * .16, r * .72, r * .14)
                align = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if side < 0 else Qt.AlignmentFlag.AlignLeft)
                p.setFont(small)
                p.setPen(QPen(_a(white, .55)))
                p.drawText(box, align, title)
                p.setFont(big)
                p.setPen(QPen(_a(col, .95)))
                p.drawText(QRectF(box.x(), box.bottom(), box.width(), r * .2), align | Qt.AlignmentFlag.AlignTop,
                           f"{round(val * 100)}%")
        p.restore()
