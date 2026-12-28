"""The sheet of light in the debate room (gui/debate_room.py): how it moves, and its picture.

It moves in FRIDAY's own process (`step`: a little arithmetic) and is drawn in the drawing process (gui/draw_page.py), from the
few numbers in `state`. No widgets here."""
from __future__ import annotations

import math

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

JARVIS, ULTRON, USER = "jarvis", "ultron", "siz"            # = core/debate.py
JARVIS_COL, ULTRON_COL, USER_COL = "#58b8ff", "#ff3a4c", "#ffd27a"
NIGHT = "#05060b"
LINES, POINTS, SPARKS = 30, 110, 26
FADE = 0.70                                                  # of the last picture stays after a thirtieth of a second


def mix(a: str, b: str, k: float) -> QColor:
    a, b = QColor(a), QColor(b)
    return QColor(*(int(x + (y - x) * k) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def alpha(color, a: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _saw(z):
    """A wave with corners, -1 to 1."""
    return 2 * np.abs(2 * (z % 1.0) - 1) - 1


class Silk:
    def __init__(self):
        self.t, self.seam = 0.0, 0.5
        self.loud = {JARVIS: 0.0, ULTRON: 0.0, USER: 0.0}
        self.tension, self.stir = 0.6, 0.0
        self.image: QImage | None = None
        self._ready = False
        self._drawn = 0.0                                       # `t` of the last picture

    # ── motion ───────────────────────────────────────────────────────────────
    def step(self, dt: float, who: str, what: str, level: float, user: float, tension: float) -> None:
        self.t += dt
        soft = 1 - math.exp(-dt * 3.2)
        quick = 1 - math.exp(-dt * 11)
        target = {JARVIS: 0.76, ULTRON: 0.24}.get(who, 0.5) if what != "idle" else 0.5 + 0.05 * math.sin(self.t * 0.5)
        if what == "thinking":
            target = 0.5 + (target - 0.5) * 0.45
        self.seam += (target - self.seam) * soft
        for name in self.loud:
            now = level if name == who and what == "speaking" else user if name == USER else 0.0
            self.loud[name] += (now - self.loud[name]) * quick
        self.tension += (tension - self.tension) * soft
        self.stir += ((1.0 if what == "thinking" else 0.0) - self.stir) * soft

    def state(self) -> list:
        return [self.t, self.seam, self.loud[JARVIS], self.loud[ULTRON], self.loud[USER], self.tension, self.stir]

    def take(self, state: list) -> None:
        self.t, self.seam, j, u, me, self.tension, self.stir = state
        self.loud = {JARVIS: j, ULTRON: u, USER: me}

    # ── picture ──────────────────────────────────────────────────────────────
    def _prepare(self) -> None:
        self.x = np.linspace(0.0, 1.0, POINTS)
        self.u = np.linspace(-1.0, 1.0, LINES)[:, None]
        self.hold = np.sin(np.pi * self.x) ** 0.55              # gathered at both ends, open in the middle
        self._poly = QPolygonF([QPointF()] * POINTS)
        view = self._poly.data()
        view.setsize(POINTS * 16)
        self._xy = np.frombuffer(view, dtype=np.float64).reshape(POINTS, 2)
        self._spark = {}
        for name, colour in ((JARVIS, JARVIS_COL), (ULTRON, ULTRON_COL), (USER, USER_COL)):
            dot = QImage(32, 32, QImage.Format.Format_ARGB32_Premultiplied)
            dot.fill(0)
            glow = QRadialGradient(16, 16, 16)
            for at, col, a in ((0, "#ffffff", 1.0), (.18, mix(colour, "#ffffff", .5), .8), (.45, colour, .22), (1, colour, 0)):
                glow.setColorAt(at, alpha(col, a))
            p = QPainter(dot)
            p.fillRect(dot.rect(), glow)
            p.end()
            self._spark[name] = dot
        self._ready = True

    def heights(self) -> np.ndarray:
        """Where every line runs, as a share of the height."""
        if not self._ready:
            self._prepare()
        x, u, t = self.x, self.u, self.t
        side = 1 / (1 + np.exp(-(x - self.seam) / 0.045))                     # 0 is JARVIS's, 1 is ULTRON's
        j, k, me = self.loud[JARVIS], self.loud[ULTRON], self.loud[USER]
        water = np.sin(7.0 * x - 1.1 * t + 1.3 * u) + 0.55 * np.sin(14.5 * x + 1.6 * t - 2.1 * u) + 0.8 * j * np.sin(27 * x - 6 * t + 1.1 * u)
        glass = _saw(2.6 * x + 0.16 * t + 0.21 * u) + 0.6 * _saw(6.4 * x - 0.31 * t + 0.4 * u) + 1.1 * k * _saw(15 * x - 1.4 * t - 0.5 * u)
        wave = (1 - side) * water * (0.055 + 0.13 * j) + side * glass * (0.050 + 0.14 * k)
        near = np.exp(-(((x - self.seam) / 0.07) ** 2))
        wave = wave + near * self.tension * 0.030 * np.sin(95 * x + 17 * t + 9 * u) + self.stir * 0.012 * np.sin(40 * x - 9 * t + 4 * u)
        well = np.exp(-(((x - 0.5) / 0.13) ** 2))
        bend = well * me * (0.27 + 0.05 * np.sin(9 * t + 3 * u))
        return 0.5 + self.hold * (u * (0.17 + 0.05 * max(j, k)) + wave) + bend

    def colours(self, wide: int) -> QBrush:
        s, me = self.seam, min(1.0, self.loud[USER] * 1.6)
        grad = QLinearGradient(0, 0, wide, 0)
        meet = mix(mix(JARVIS_COL, ULTRON_COL, 0.5).name(), "#ffffff", 0.45)
        stops = [(0.0, alpha(JARVIS_COL, 0)), (0.10, alpha(JARVIS_COL, .9)), (s - 0.10, QColor(JARVIS_COL)), (s, meet),
                 (s + 0.10, QColor(ULTRON_COL)), (0.90, alpha(ULTRON_COL, .9)), (1.0, alpha(ULTRON_COL, 0))]
        for at, colour in stops:
            gold = me * math.exp(-(((at - 0.5) / 0.22) ** 2))
            c = mix(colour.name(), USER_COL, gold)
            c.setAlphaF(colour.alphaF())
            grad.setColorAt(max(0.0, min(1.0, at)), c)
        grad.setColorAt(0.5, mix(meet.name() if abs(s - .5) < .1 else (JARVIS_COL if s > .5 else ULTRON_COL), USER_COL, me))
        return QBrush(grad)

    def _sparks(self, p: QPainter, rows: np.ndarray, w: int, h: int) -> None:
        """Lights that run along the threads: from the one who speaks towards the other."""
        j, k = self.loud[JARVIS], self.loud[ULTRON]
        way = -1 if k > j else 1
        i = np.arange(SPARKS)
        x = (i * .6180 + way * self.t * (.035 + .05 * ((i * .37) % 1))) % 1.0
        line = (i * 11) % LINES
        at = x * (POINTS - 1)
        a = at.astype(int).clip(0, POINTS - 2)
        y = rows[line, a] + (rows[line, a + 1] - rows[line, a]) * (at - a)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        size = h * .020
        for n, px, py in zip(i.tolist(), (x * w).tolist(), y.tolist()):
            r = size * (.6 + .8 * ((n * .73) % 1)) * (1 + 1.2 * max(j, k))
            p.setOpacity(math.sin(math.pi * px / w) ** .5 * (.35 + .5 * max(j, k)))
            p.drawImage(QRectF(px - r, py - r, 2 * r, 2 * r), self._spark[JARVIS if px < self.seam * w else ULTRON])

    def draw(self, w: int, h: int) -> QImage:
        rows = self.heights() * h
        if self.image is None or (self.image.width(), self.image.height()) != (w, h):
            self.image = QImage(w, h, QImage.Format.Format_RGB32)
            self.image.fill(0)
        bits = self.image.bits()
        bits.setsize(self.image.sizeInBytes())
        seen = np.frombuffer(bits, dtype=np.uint8)
        left = FADE ** max(.2, min(3.0, (self.t - self._drawn) * 30))
        self._drawn = self.t
        fade = (np.arange(256) * left).astype(np.uint8)                      # rounded down, so that nothing stays behind for ever
        np.take(fade, seen, out=seen, mode="clip")                           # the last moment fades instead of vanishing
        p = QPainter(self.image)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.colours(w), 1.0))                                 # any wider costs five times as much
        self._xy[:, 0] = self.x * w
        for i in range(LINES):
            self._xy[:, 1] = rows[i]
            p.setOpacity(0.20 + 0.55 * (1 - abs(float(self.u[i, 0]))) ** 1.4)
            p.drawPolyline(self._poly)
        self._sparks(p, rows, w, h)
        p.end()
        return self.image

    def onto(self, out: QImage) -> None:
        """The whole sheet on the room's night, as large as `out`. Drawn at half its size: soft, and light work."""
        scale = 0.5 if out.width() * out.height() < 1_600_000 else 0.4
        small = self.draw(max(80, int(out.width() * scale)), max(60, int(out.height() * scale)))
        p = QPainter(out)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(out.rect(), QColor(NIGHT))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(out.rect()), small)
        p.end()
