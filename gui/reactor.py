"""FRIDAY's core, in the three looks the user chose: Kor, Fırtına and Kristal (core/look.py).

- **Kor**: a burning ball woven from light inside three metal rings that turn in space.
- **Fırtına**: the field lines of a magnet with light running along them, and a disc of dust.
- **Kristal**: a glass crystal turning inside another one, lit from its heart.

Real 3D points, projected here with numpy and painted with QPainter: no GPU and no assets, so it is
the same on every computer. `web/reactor.js` is the same drawing for the phone and the other
screens; tests/test_same_core.py compares the pictures. What moves on it means something:

- the ring of bars round it and the brightness of the heart follow the real voice level;
- the two long arcs outside are the processor and memory load (`set_load`);
- a light runs round the outside while FRIDAY thinks;
- muted or asleep it dims and slows.

`step()` advances by elapsed time, `paint()` draws one frame at (cx, cy) with radius r, `TOP` /
`BOTTOM` give the vertical extent, `collapse()` drains it when FRIDAY closes.
"""
from __future__ import annotations

import math
import time

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient

from core import look


N_TICKS, N_BARS, N_WEAVE, N_DUST = 240, 150, 46, 620
SCALE = .262                       # the unit radius, as a share of the picture's width
FRAME = 1.18                       # half the picture, in units of the radius given to paint()
MOST = 760                         # the picture is drawn no larger than this and scaled up
_Plus = QPainter.CompositionMode.CompositionMode_Plus
_Over = QPainter.CompositionMode.CompositionMode_SourceOver
TAU = 2 * math.pi


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def land(x: float) -> float:
    return 1 - (1 - max(0.0, min(1.0, x))) ** 4


def wob(a, b, c):
    return np.sin(a * 1.7 + c) * .5 + np.sin(b * 2.3 - c * 1.3) * .3 + np.sin((a + b) * 3.1 + c * .7) * .2


def motion_targets(speaking: bool, thinking: bool, muted: bool, state: str, amp: float) -> tuple[float, float]:
    """(flow rate, energy) the core eases towards in each state."""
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


def _rgba(c, a: float) -> QColor:
    return QColor(int(c[0]), int(c[1]), int(c[2]), round(255 * max(0.0, min(1.0, a))))


def _poly(xy) -> QPolygonF:
    """A polygon from an (n, 2) array without making n points one by one."""
    n = len(xy)
    poly = QPolygonF([QPointF()] * n)
    view = poly.data() if hasattr(poly, "data") else None
    try:
        view.setsize(n * 16)
        np.frombuffer(view, dtype=np.float64)[:] = np.asarray(xy, dtype=np.float64).ravel()
    except (AttributeError, TypeError, ValueError):          # an older PyQt without the buffer
        poly = QPolygonF([QPointF(float(x), float(y)) for x, y in xy])
    return poly


def _sphere(n: int):
    i = np.arange(n)
    y = 1 - 2 * (i + .5) / n
    r = np.sqrt(1 - y * y)
    p = i * 2.39996
    return np.stack([np.cos(p) * r, y, np.sin(p) * r], 1)


def _turn(p, ax: float, ay: float, az: float):
    """Turn points (…, 3): round z, then x, then y."""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    c, s = math.cos(az), math.sin(az)
    x, y = x * c - y * s, x * s + y * c
    c, s = math.cos(ax), math.sin(ax)
    y, z = y * c - z * s, y * s + z * c
    c, s = math.cos(ay), math.sin(ay)
    return np.stack([x * c + z * s, y, z * c - x * s], -1)


class _Shapes:
    """What never changes: computed once, shared by every core."""

    def __init__(self):
        i = np.arange(N_DUST)
        self.dust = _sphere(N_DUST)
        self.a, self.b = (i * .7548) % 1, (i * .5698) % 1
        n = _sphere(N_WEAVE)
        up = np.where(np.abs(n[:, 1:2]) > .9, [[1., 0, 0]], [[0, 1., 0]])
        e = np.cross(n, up)
        self.e = e / np.linalg.norm(e, axis=1, keepdims=True)
        self.f = np.cross(n, self.e)
        f = (1 + math.sqrt(5)) / 2
        v = np.array([[-1, f, 0], [1, f, 0], [-1, -f, 0], [1, -f, 0], [0, -1, f], [0, 1, f], [0, -1, -f], [0, 1, -f],
                      [f, 0, -1], [f, 0, 1], [-f, 0, -1], [-f, 0, 1]]) / math.hypot(1, f)
        faces = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6],
                 [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
        self.ico = v[faces]
        a, b, c = self.ico[:, 0], self.ico[:, 1], self.ico[:, 2]
        def mid(p, q):
            m = p + q
            return m / np.linalg.norm(m, axis=1, keepdims=True)
        x, y, z = mid(a, b), mid(b, c), mid(c, a)
        self.gem = np.stack([np.stack(t, 1) for t in ((a, x, z), (x, b, y), (z, y, c), (x, y, z))], 1).reshape(-1, 3, 3)


class ArcReactor:
    """State + renderer of the core."""

    TOP = 1.18
    BOTTOM = 1.18
    _shapes: _Shapes | None = None

    def __init__(self, kind: str = look.DEFAULT):
        self.kind = look.known(kind)
        self.flow = 0.0
        self.t = 5.0
        self._rate = .26
        self._energy = .62
        self._amp = 0.0
        self._listen = 0.0
        self._think = 0.0
        self.cpu = 0.0              # shown, eased
        self.ram = 0.0
        self._cpu_t = 0.0           # target from set_load
        self._ram_t = 0.0
        self.born = 0.0             # 0 … 1: it gathers itself on start and drains on close
        self.birth = 1.6            # seconds the gathering takes; the opening makes it last as long as itself
        self.dying = False
        self.progress: float | None = None      # the opening's own arc, 0 … 1
        self._sprites: dict = {}
        self._img: QImage | None = None
        self.most = MOST            # smaller on a computer that cannot keep up (`_pace`)
        self.cost = 0.0             # what a picture costs lately, in seconds
        self.limit = .015           # and what it may cost
        self._low: list[QImage] = []
        if ArcReactor._shapes is None:
            ArcReactor._shapes = _Shapes()

    def set_kind(self, kind: str) -> None:
        self.kind = look.known(kind)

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
        self.t += dt * (.45 if muted or state == "SLEEPING" else 1.0 + .35 * self._think)
        self.born = max(0.0, self.born - dt / .55) if self.dying else min(1.0, self.born + dt / max(.1, self.birth))

    def grown(self) -> float:
        return self.born * self.born if self.dying else self.born

    # ── pieces ───────────────────────────────────────────────────────────────
    def _sprite(self, c) -> QPixmap:
        pm = self._sprites.get(c)
        if pm is None:
            pm = QPixmap(64, 64)
            pm.fill(Qt.GlobalColor.transparent)
            g = QRadialGradient(32, 32, 32)
            for at, a in ((0, 1), (.08, .82), (.2, .4), (.42, .12), (.7, .03), (1, 0)):
                g.setColorAt(at, _rgba(c, a))
            q = QPainter(pm)
            q.fillRect(0, 0, 64, 64, g)
            q.end()
            self._sprites[c] = pm
        return pm

    def _glow(self, c, x, y, r, a) -> None:
        if a <= .004 or r <= 0:
            return
        self._p.setOpacity(min(1.0, a))
        self._p.drawPixmap(QRectF(x - r, y - r, r * 2, r * 2), self._sprite(c), QRectF(0, 0, 64, 64))
        self._p.setOpacity(1.0)

    def _dots(self, c, xy, r, a) -> None:
        """Many small lights at once."""
        keep = a > .02
        if not keep.any():
            return
        make, src = QPainter.PixmapFragment.create, QRectF(0, 0, 64, 64)
        frag = [make(QPointF(x, y), src, k, k, 0.0, o) for x, y, k, o in
                zip(xy[keep, 0].tolist(), xy[keep, 1].tolist(), (r[keep] / 32).tolist(), np.minimum(1.0, a[keep]).tolist())]
        self._p.drawPixmapFragments(frag, self._sprite(c))

    def _see(self, p):
        """Points in space → (x, y) on the picture, depth and size."""
        s = 4.2 / (4.2 - p[..., 2])
        return np.stack([self._cx + p[..., 0] * s * self._R, self._cx - p[..., 1] * s * self._R], -1), p[..., 2], s

    def _line(self, xy, c, width, a) -> None:
        self._p.setPen(QPen(_rgba(c, a), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        self._p.drawPolyline(_poly(xy))

    def _band(self, front: bool, r, w, d, tx, ty, spin, seg, gap, col, k=1.0, ph=0.0, skip=-1, lamp=0) -> None:
        """One side (near or far) of a turning metal ring made of plates."""
        st, light, m = TAU / seg, self.t * .5 + ph, self._c["metal"]
        n = max(2, math.ceil(st * (1 - gap) / .09))
        a = np.arange(seg)[:, None] * st + spin + st * (1 - gap) * np.arange(n + 1)[None] / n
        ring = np.stack([np.cos(a), np.zeros_like(a), np.sin(a)], -1)
        lower = ring * (r + w)
        lower = lower + np.array([0, -d, 0])
        outer, z, _ = self._see(_turn(ring * (r + w), tx, ty, 0))
        inner = self._see(_turn(ring * r, tx, ty, 0))[0]
        under = self._see(_turn(lower, tx, ty, 0))[0]
        z, p, u, hot = z.mean(1), self._p, self._u, self._c["hot"]
        for i in np.flatnonzero((z >= 0) == front).tolist():
            if skip >= 0 and i % 11 == skip:
                continue
            hi = max(0.0, math.cos((a[i, 0] + a[i, -1]) / 2 - light)) ** 10
            dep = .35 + .65 * (z[i] / (r + w) + 1) / 2
            p.setCompositionMode(_Over)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_rgba([v * .55 for v in m], .92 * k))
            p.drawPolygon(_poly(np.concatenate([outer[i], under[i][::-1]])))
            p.setBrush(_rgba([min(255, v * (.35 + dep * .5) + col[q] * (.02 + dep * .05 + hi * .6)) for q, v in enumerate(m)], .94 * k))
            p.drawPolygon(_poly(np.concatenate([outer[i], inner[i][::-1]])))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setCompositionMode(_Plus)
            s = k * dep
            self._line(inner[i], col, 1.6 * u, s * (.75 + hi * .25))
            self._line(outer[i], col, u, s * (.35 + hi * .6))
            self._line((outer[i] + inner[i]) / 2, col, .8 * u, s * .22)
            if hi > .05:
                self._line(inner[i], hot, 2.6 * u, s * hi)
            if lamp and i % lamp == 0:
                q = (outer[i][n // 2] + inner[i][n // 2]) / 2
                self._glow(hot, q[0], q[1], 9 * u, s)

    def _heart(self, r, b, lv) -> None:
        """The burning ball: threads of light woven round a white-hot middle."""
        c, t, x, R, u, sh = self._c, self.t, self._cx, self._R, self._u, self._shapes
        self._p.setCompositionMode(_Plus)
        self._glow(c["c"], x, x, R * 1.88, .36 * b)
        self._glow(c["b"], x, x, R * r * 3.2, (.52 + lv * .3) * b)
        i = np.arange(N_WEAVE)[:, None]
        a = t * (.5 + (i % 7) * .12) * np.where(i % 2, 1, -1) + (2.2 + (i % 5) * .6) * np.arange(33)[None] / 32
        k = r * (1 + .10 * wob(a * 2, i, t * 1.6) * (1 + lv * 2.2))
        pts = (sh.e[:, None] * np.cos(a)[..., None] + sh.f[:, None] * np.sin(a)[..., None]) * k[..., None]
        xy, z, _ = self._see(_turn(pts, t * .13, t * .21, 0))
        paths = {}
        near = z > 0
        cut = np.diff(near.astype(np.int8), axis=1) != 0
        for n in range(N_WEAVE):
            start = 0
            for stop in [*(np.flatnonzero(cut[n]) + 1).tolist(), 33]:
                if stop - start > 1:
                    key = (bool(near[n, start]), n % 3 == 0)
                    paths.setdefault(key, QPainterPath()).addPolygon(_poly(xy[n, start:min(33, stop + 1)]))
                start = stop
        self._p.setBrush(Qt.BrushStyle.NoBrush)
        for (front, bright), path in paths.items():
            col, w, al = ((c["hot"], 1.4, .62) if bright else (c["a"], 1.5, .72) if front else (c["b"], 1.0, .34))
            self._p.setPen(QPen(_rgba(col, al * b), w * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            self._p.drawPath(path)
        self._glow(c["a"], x, x, R * r * (1.35 + lv * .5), .5 * b)
        self._glow(c["hot"], x, x, R * r * (.62 + lv * .35 + math.sin(t * 2.2) * .03), .95 * b)

    def _paint_kor(self, b, lv, gather) -> None:
        t, c = self.t, self._c
        born = 9 if self.born >= 1 else self.born
        rings = (dict(r=.80, w=.085, d=.05, tx=.95 + math.sin(t * .23) * .22, ty=t * .22, seg=14, gap=.10, spin=t * .55, col=c["a"], lamp=7),
                 dict(r=1.0, w=.06, d=.06, tx=-1.05 + math.sin(t * .19 + 1) * .2, ty=.5 - t * .16, seg=36, gap=.24, spin=-t * .4, col=c["b"], ph=2),
                 dict(r=1.18, w=.13, d=.05, tx=1.22 + math.sin(t * .15 + 2) * .14, ty=-.5 + math.sin(t * .12) * .5, seg=22, gap=.07,
                      spin=t * .2, col=c["a"], ph=4, skip=4, lamp=11))
        def go(front):
            for i, g in enumerate(rings):
                e = land((born - .30 - i * .11) / .22)
                if e > 0:
                    self._band(front, **{**g, "r": g["r"] * (1 + (1 - e) * .9), "spin": g["spin"] + (1 - e) * 3}, k=e * (.4 + .6 * b))
        go(False)
        self._heart(.40, b, lv)
        sh, n = self._shapes, np.arange(N_DUST)
        q = sh.dust
        k = .62 * (1 + wob(q[:, 0] * 2.5, q[:, 1] * 2.5, t * .8 + q[:, 2]) * (.07 + lv * .22)) + (1 - gather) * (1.2 + sh.a * 2.6)
        xy, z, s = self._see(_turn(q * k[:, None], .25, t * .16 + (1 - gather) * 2.4, .1))
        d = np.clip((z / .62 + 1) / 2, 0, 1.4)
        al = (.12 + .88 * d * d) * b * (.55 + .45 * np.sin(t * 1.6 + sh.b * 40))
        rad = 4.6 * (.7 + sh.a) * s * self._u
        for c_, m in ((c["hot"], n % 9 == 0), (c["b"], (n % 9 != 0) & (n % 4 == 0)), (c["a"], (n % 9 != 0) & (n % 4 != 0))):
            self._dots(c_, xy[m], rad[m], al[m])
        go(True)

    def _paint_buz(self, b, lv, gather) -> None:
        t, c, u, ax, az = self.t, self._c, self._u, .42 + math.sin(self.t * .21) * .1, .32
        self._p.setCompositionMode(_Plus)
        self._glow(c["c"], self._cx, self._cx, self._R * 1.88, .6 * b)
        th = .16 + (math.pi - .32) * np.arange(37) / 36
        lines = []
        for li, (size, n, al) in enumerate(((.62, 18, 1), (1.02, 26, .75), (1.5, 30, .5))):
            i = np.arange(n)
            ph = i / n * TAU + t * (.12 + li * .05) * (-1 if li % 2 else 1)
            m = size * (1 + .05 * wob(ph * 2, li, t) * (1 + lv * 3)) * (1 + (1 - gather) * 1.4)
            r = m[:, None] * np.sin(th)[None] ** 2
            pts = np.stack([r * np.sin(th) * np.cos(ph)[:, None], r * np.cos(th), r * np.sin(th) * np.sin(ph)[:, None]], -1)
            xy, z, _ = self._see(_turn(pts, ax, 0, az))
            lines.append((li, al, xy, z[:, 18] / m))
        def field(front):
            for li, al, xy, z in lines:
                pick = np.flatnonzero((z > 0) == front)
                d = (z + 1) / 2
                for i in pick.tolist():
                    self._line(xy[i], c["abc"[li]], (1 + d[i]) * u, al * (.12 + .42 * d[i]) * b * (1 if li else .7))
                k = ((t * (.35 + li * .1) + pick[:, None] * .377 + np.array([0, .5])) % 1 * 36).astype(int).ravel()
                w = np.repeat(pick, 2)
                hot = w % 5 == 0
                for col, sel in ((c["a"], ~hot), (c["hot"], hot)):
                    self._dots(col, xy[w[sel], k[sel]], (6 + 7 * d[w[sel]]) * u, (.3 + .7 * d[w[sel]]) * b)
        sh = self._shapes
        r = .42 + sh.a * sh.a * 1.25 + (1 - gather) * 2
        a = sh.b * TAU + t * .9 / r ** 1.5
        xy, z, s = self._see(_turn(np.stack([np.cos(a) * r, sh.dust[:, 1] * .035 * r, np.sin(a) * r], -1), ax, 0, az))
        cool = np.arange(N_DUST) % 7 == 0
        def disc(front):
            for col, m in ((c["a"], ~cool), (c["cool"], cool)):
                m = m & ((z > 0) == front)
                self._dots(col, xy[m], ((3.0 + sh.a * 2.6) * s * u)[m], ((.75 - sh.a * .5) * b)[m])
        field(False)
        disc(False)
        self._heart(.3, b * .8, lv)
        disc(True)
        field(True)

    def _shell(self, faces, r, ax, ay, front, k, c1, c2, push, gather) -> None:
        p, i = self._p, np.arange(len(faces))
        m = faces.mean(1)
        ex = push * (1 + .5 * wob(i, i * 2, self.t * .8)) + (1 - gather) * (1 + (i % 5) * .5)
        xy = self._see(_turn(faces * r * .93 + (m * ex[:, None])[:, None], ax, ay, 0))[0]
        n = _turn(m, ax, ay, 0)
        light = np.maximum(0, n @ np.array([-.45, .7, .55]))
        edge = (1 - np.abs(n[:, 2])) ** 2
        order = np.argsort(n[:, 2])
        p.setCompositionMode(_Plus)
        for j in order[(n[order, 2] > 0) == front].tolist():
            fill = .5 * (.03 + edge[j] * .22 + light[j] ** 9 * .8) + .5 * (.05 + edge[j] * .16 + light[j] * .08)
            p.setBrush(_rgba([(a + b) / 2 for a, b in zip(c1, c2)], fill * k))
            p.setPen(QPen(_rgba(c1 if front else c2, (.75 if front else .25) * k), (1.4 if front else .8) * self._u,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolygon(_poly(xy[j]))
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_mor(self, b, lv, gather) -> None:
        t, c, sh = self.t, self._c, self._shapes
        self._p.setCompositionMode(_Plus)
        self._glow(c["c"], self._cx, self._cx, self._R * 1.88, .65 * b)
        push, k = .05 + lv * .28, b * .72
        outer = (sh.gem, 1.12, t * .14, t * .2)
        inner = (sh.ico, .66, -t * .3, -t * .24)
        self._shell(*outer, False, .8 * k, c["a"], c["c"], push, gather)
        self._shell(*inner, False, .9 * k, c["a"], c["b"], push * .5, gather)
        self._heart(.34, k, lv)
        self._shell(*inner, True, .9 * k, c["hot"], c["b"], push * .5, gather)
        self._shell(*outer, True, .8 * k, c["a"], c["b"], push, gather)
        i = np.arange(0, N_DUST, 3)
        r, a = 1.3 + sh.a[i] * .25, sh.b[i] * TAU + t * .3
        xy = self._see(_turn(np.stack([np.cos(a) * r, sh.dust[i, 1] * .05, np.sin(a) * r], -1), 1.15, 0, .3))[0]
        rad, al = (3.4 + sh.a[i] * 4) * self._u, np.full(len(i), .7 * b * gather)
        cool = np.arange(len(i)) % 6 == 0
        self._dots(c["a"], xy[~cool], rad[~cool], al[~cool])
        self._dots(c["cool"], xy[cool], rad[cool], al[cool])

    def _instrument(self, b, lv) -> None:
        """The ring round it: scale, voice, processor and memory, thinking, the opening."""
        if b <= 0:
            return
        p, c, t, R, x, u = self._p, self._c, self.t, self._R, self._cx, self._u
        p.setCompositionMode(_Plus)
        p.setBrush(Qt.BrushStyle.NoBrush)
        ticks = getattr(self, "_ticks", None)
        if ticks is None or ticks[0] != (x, R):
            path = QPainterPath()
            for i in range(N_TICKS):
                a, n = i / N_TICKS * TAU, .055 if i % 20 == 0 else .03 if i % 5 == 0 else .014
                path.moveTo(x + math.cos(a) * R * 1.62, x + math.sin(a) * R * 1.62)
                path.lineTo(x + math.cos(a) * R * (1.62 + n), x + math.sin(a) * R * (1.62 + n))
            ticks = self._ticks = ((x, R), path)
        p.setPen(QPen(_rgba(c["a"], .38 * b), u))
        p.drawPath(ticks[1])
        def arc(r, a0, a1, w, col, al):
            p.setPen(QPen(_rgba(col, al * b), w * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(x - R * r, x - R * r, 2 * R * r, 2 * R * r), round(-math.degrees(a0) * 16), round(-math.degrees(a1 - a0) * 16))
        s = t * .12
        for q, w in ((1.25, 1.6), (4.4, 4.7), (5.1, 5.9)):
            arc(1.75, q + s, w + s, 2, c["a"], .55)
        arc(1.83, 5.2 - s * 1.7, 5.5 - s * 1.7, 1, c["cool"], .5)
        # the long arcs are real: how busy the processor and the memory are
        arc(1.75, 2.0 + s, 2.0 + s + .25 + 2.0 * self.cpu, 2, c["a"], .8)
        arc(1.83, .4 - s * 1.7, .4 - s * 1.7 + .25 + 3.6 * self.ram, 1.2, c["cool"], .6)
        i = np.arange(N_BARS)
        a = i / N_BARS * TAU - math.pi / 2
        m = np.abs(i / N_BARS * 2 - 1)
        h = .012 + lv * .2 * np.abs(np.sin(m * 21 + t * 7) * np.sin(m * 8 - t * 3.1)) * (1 - m * .35)
        cos, sin = np.cos(a), np.sin(a)
        path = QPainterPath()
        for x0, y0, x1, y1 in np.stack([x + cos * R * 1.5, x + sin * R * 1.5, x + cos * R * (1.5 + h), x + sin * R * (1.5 + h)], 1).tolist():
            path.moveTo(x0, y0)
            path.lineTo(x1, y1)
        p.setPen(QPen(_rgba(c["hot"] if lv > .1 else c["a"], (.35 + lv * .5) * b), 2 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(path)
        if self.progress is not None:
            arc(1.68, -math.pi / 2, -math.pi / 2 + TAU * max(0.0, min(1.0, self.progress)), 3.5, c["hot"], .95)
        if self._think > .02:
            a = t * 3.4
            for i in range(26):
                arc(1.68, a - i * .05, a - i * .05 + .055, 4, c["hot"], (1 - i / 26) * self._think)

    SAID = ("kind", "t", "_rate", "_energy", "_amp", "_listen", "_think", "cpu", "ram", "born", "dying", "progress")

    def said(self) -> dict:
        """All that its picture depends on, for the drawing process (gui/draw_page.py)."""
        return {name: getattr(self, name) for name in self.SAID}

    # ── frame ────────────────────────────────────────────────────────────────
    def _canvas(self, w: int) -> QImage:
        if self._img is None or self._img.width() != w:
            fmt = QImage.Format.Format_ARGB32_Premultiplied
            self._img = QImage(w, w, fmt)
            self._low = [QImage(max(2, w // d), max(2, w // d), fmt) for d in (4, 10, 24)]
        self._img.fill(Qt.GlobalColor.transparent)
        return self._img

    def _bloom(self) -> None:
        """Light spills over: three smaller, softer copies of the picture are added to it."""
        src = self._img
        for low in self._low:
            q = QPainter(low)
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            q.drawImage(QRectF(low.rect()), src.scaled(low.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
            q.end()
            src = low
        near = self._low[0]
        q = QPainter(near)
        q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        q.setCompositionMode(_Plus)
        for low in self._low[1:]:
            q.drawImage(QRectF(near.rect()), low)
        q.end()
        q = QPainter(self._img)
        q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        q.setCompositionMode(_Plus)
        q.setOpacity(.35)
        q.drawImage(QRectF(self._img.rect()), near)
        q.end()

    def picture(self, w: int, draw=None) -> QImage:
        """One frame, w × w. `draw(self, level)` paints something else in the core's place (the face)."""
        began = time.perf_counter()
        w = max(48, min(self.most, int(w)))
        img = self._canvas(w)
        self._c = look.LIGHT[self.kind]
        self._cx, self._R = w / 2, w * SCALE
        self._u = self._R / 230
        born = self.grown()
        full = 9 if born >= 1 else born
        gather = land((full - .04) / .42)
        b = ease(full / .16) * (1 if full >= .75 else .55 + .45 * ease((full - .3) / .4))
        lv = min(1.0, self._amp + .10 * self._listen)
        b *= .55 + .45 * min(1.0, self._energy / .62)
        self._p = p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        try:
            if draw is not None:
                draw(self, lv)
            else:
                getattr(self, "_paint_" + self.kind)(b, lv, gather)
            self._instrument(ease((full - .45) / .3), lv)
            if .8 < full < 1:
                self._glow(self._c["hot"], w / 2, w / 2, self._R * 1.88 * land((full - .8) / .2), .7 * (1 - (full - .8) / .2))
        finally:
            p.end()
            self._p = None
        self._bloom()
        self._pace(time.perf_counter() - began)
        return img

    def _pace(self, took: float) -> None:
        """A frame that keeps costing more than 15 ms is drawn smaller: at 30 a second she then leaves half of the window's
        time to clicks, writing and the voice."""
        self.cost += (took - self.cost) * .06
        if self.cost > self.limit and self.most > 420:
            self.most, self.cost = self.most - 110, .010

    def paint(self, p: QPainter, cx: float, cy: float, r: float, main: QColor | None = None, acc: QColor | None = None,
              white: QColor | None = None, amp: float = 0.0, live: bool = False, name: str = "", muted: bool = False,
              amber: QColor | None = None, draw=None, ready: QImage | None = None) -> None:
        """Draw it centred on (cx, cy). The core has its own light, so the colours in the signature are not used.
        `ready` is this frame drawn already, by the drawing process."""
        if self.grown() <= .01 or r < 4:
            return
        half = r * FRAME
        dpr = p.device().devicePixelRatioF() if p.device() is not None else 1.0
        img = ready if ready is not None else self.picture(round(half * 2 * dpr), draw)
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, abs(img.width() - half * 2 * dpr) > 1.5)      # as large as its place: only laid down
        p.setOpacity((.42 if muted else 1.0) * min(1.0, self.grown() * 8))
        p.drawImage(QRectF(cx - half, cy - half, half * 2, half * 2), img)
        p.restore()
