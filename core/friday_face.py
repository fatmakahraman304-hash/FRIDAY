"""FRIDAY's hologram: the artwork, and how a frame of it is put together.

A calm face looking straight at the user, made of upright lines of light, standing in a curtain of
light inside the core's ring (gui/reactor.py draws the ring). It was modelled and lit once, offline
(tools/friday_face/), and is shipped as one sheet without colours in `core/friday_face_art/`: the
face, nine mouths (three openings, each rounded, neutral and spread) and three stages of a blink.
The chosen core gives it its colours (core/look.py). The eyeballs are drawn separately, behind the
openings of the eyes, which is what lets her look around.

Reading and colouring the sheet takes a moment, so it happens on a worker thread the first time a
look is shown. Only QImage is used there, which Qt allows off the main thread.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QPointF, QRect, QRectF
from PyQt6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPen, QRadialGradient

from core import look
from core.swallowed import note as _swallowed

ART = Path(__file__).resolve().parent / "friday_face_art"
_ARGB = QImage.Format.Format_ARGB32_Premultiplied
_Mode = QPainter.CompositionMode


def _rgb(hexa: str) -> np.ndarray:
    return np.array([int(hexa[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


def colour(raw: QImage, kind: str) -> QImage:
    """The colourless sheet in the light of one core: red is brightness, green the light along the edge,
    blue the strength of the lines."""
    kind = look.known(kind)
    raw = raw.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = raw.width(), raw.height()
    a = np.frombuffer(raw.constBits().asarray(raw.sizeInBytes()), np.uint8).reshape(h, raw.bytesPerLine() // 4, 4)[:, :w]
    skin = np.stack([_rgb(c) for c in look.SKIN[kind]])
    at = np.clip(np.arange(256) / 255 * 1.1, 0, 1) ** 1.18
    ramp = np.stack([np.interp(at, look.SKIN_AT, skin[:, i]) for i in range(3)], 1).astype(np.float32)
    edge = _rgb(look.EDGE[kind]) * .55 + skin[4] * .45
    g = a[..., 1:2].astype(np.float32) / 255
    out = (ramp[a[..., 0]] * (1 - g) + edge * g) * (a[..., 2:3].astype(np.float32) * (1.65 / 255))
    alpha = a[..., 3:4].astype(np.float32) / 255
    bgra = np.empty((h, w, 4), np.uint8)
    bgra[..., :3] = (np.clip(out, 0, 255) * alpha + .5)[..., ::-1]
    bgra[..., 3] = a[..., 3]
    return QImage(bgra.tobytes(), w, h, w * 4, _ARGB).copy()


class Art:
    """The sheet in one look, shared by every canvas."""

    _lock = threading.Lock()
    _ready: dict = {}
    _threads: dict = {}
    _error = ""

    def __init__(self, kind: str = look.DEFAULT) -> None:
        self.kind = look.known(kind)
        self.meta = json.loads((ART / "face.json").read_text(encoding="utf8"))
        raw, eye = self._read("face.webp"), self._read("eye.webp")
        x, y, w, h = self.meta["frame"]
        self.frame = QRect(x, y, w, h)
        need = self.frame.united(QRect(*self.meta["sheet"]))
        if not raw.rect().contains(need) or eye.width() < 3 * eye.height():
            raise ValueError("yüz görsellerinden biri eksik ya da bozuk")
        self.sheet = colour(raw, self.kind)
        eyes, n = colour(eye, self.kind), eye.height()
        self.sclera, self.iris, self.glint = (eyes.copy(i * n, 0, n, n) for i in range(3))

    @staticmethod
    def _read(name: str) -> QImage:
        image = QImage(str(ART / name))
        if image.isNull():
            raise ValueError(f"{name} okunamadı")
        return image

    @classmethod
    def get(cls, kind: str = look.DEFAULT, wait: bool = False):
        """The artwork in this look, or None while it is still being read (or unreadable)."""
        kind = look.known(kind)
        art = cls._ready.get(kind)
        if art is not None:
            return art
        with cls._lock:
            thread = cls._threads.get(kind)
            if thread is None:
                thread = cls._threads[kind] = threading.Thread(target=cls._load, args=(kind,), name="friday-face", daemon=True)
                thread.start()
        if wait:
            thread.join()
        return cls._ready.get(kind)

    @classmethod
    def _load(cls, kind: str) -> None:
        try:
            cls._ready[kind] = cls(kind)
        except Exception as exc:
            cls._error = str(exc) or type(exc).__name__
            _swallowed(exc)


def _between(x: float, last: int) -> list[tuple[int, float]]:
    """The one or two whole steps around `x`, with their weights."""
    x = max(0.0, min(float(last), x))
    i = min(last, int(x))
    f = x - i
    if f < 0.02:
        return [(i, 1.0)]
    if f > 0.98:
        return [(i + 1, 1.0)]
    return [(i, 1.0 - f), (i + 1, f)]


def mouth_mix(mouth: float, wide: float) -> list[tuple[int, int, float]]:
    """(opening, shape, weight) of the pictures that make up this mouth.

    Opening 0 is the closed mouth of the face picture; 1 to 3 are the rows of
    mouths on the sheet and shape 0 to 2 (rounded, neutral, spread) its columns.
    """
    out = []
    for row, a in _between(max(0.0, min(1.0, mouth)) * 3.0, 3):
        if row == 0:
            out.append((0, 1, a))
        else:
            out += [(row, col, a * b) for col, b in _between(max(-1.0, min(1.0, wide)) + 1.0, 2)]
    return out


def _tone(c, a: float) -> QColor:
    return QColor(int(c[0]), int(c[1]), int(c[2]), round(255 * max(0.0, min(1.0, a))))


class Face:
    """Paints the hologram on one canvas. Qt thread only."""

    HEIGHT = .87              # of the picture's width, for the whole sheet frame

    def __init__(self) -> None:
        self._work = None
        self._art = None
        self._shown_at = None

    @property
    def broken(self) -> bool:
        return bool(Art._error)

    # ── putting a frame together ────────────────────────────────────────────

    @staticmethod
    def _blend(q: QPainter, sheet: QImage, at, size, pictures) -> None:
        """Fill a rectangle with the weighted average of (x, y, weight) pictures of the sheet.

        Source mode at an opacity is a plain interpolation towards the new picture,
        so averaging one after another is exact. Adding them up (Plus) is not: Qt
        clips each sum before it applies the opacity, and the face turns see-through.
        """
        q.setCompositionMode(_Mode.CompositionMode_Source)
        total = 0.0
        for x, y, a in pictures:
            total += a
            q.setOpacity(a / total)
            q.drawImage(at[0], at[1], sheet, x, y, size[0], size[1])
        q.setOpacity(1.0)

    @classmethod
    def _replace(cls, q: QPainter, art: Art, region, pictures) -> None:
        """Swap `region` of the face for a mix of pictures of it."""
        x, y, w, h = region
        # Compression bleeds a little across the border between two pictures on a sheet.
        e = 4
        cls._blend(q, art.sheet, (x + e, y + e), (w - 2 * e, h - 2 * e), [(sx + e, sy + e, a) for sx, sy, a in pictures])

    def _compose(self, art: Art, mouth: float, wide: float, open_: float) -> QImage:
        m, f = art.meta, art.frame
        if self._work is None:
            self._work = QImage(f.size(), _ARGB)
        q = QPainter(self._work)
        self._blend(q, art.sheet, (0, 0), (f.width(), f.height()), [(f.x(), f.y(), 1.0)])
        lips = mouth_mix(mouth, wide)
        if lips != [(0, 1, 1.0)]:
            x, y, w, h = m["mouth"]
            ox, oy = m["mouths_at"]
            self._replace(q, art, m["mouth"], [(x, y, a) if row == 0 else (ox + col * w, oy + (row - 1) * h, a) for row, col, a in lips])
        lids = _between((1.0 - max(0.0, min(1.0, open_))) * 3.0, 3)
        if lids != [(0, 1.0)]:
            x, y, w, h = m["lids"]
            ox, oy = m["lids_at"]
            self._replace(q, art, m["lids"], [(x, y, a) if k == 0 else (ox + (k - 1) * w, oy, a) for k, a in lids])
        q.end()
        return self._work

    @staticmethod
    def _eyeballs(p: QPainter, art: Art, gaze) -> None:
        for ix, iy, rad, cx, cy in art.meta["eyes"]:
            p.drawImage(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), art.sclera)
            gx, gy = ix + gaze[0] * rad * 0.20, iy - gaze[1] * rad * 0.12
            for picture, dx, dy in ((art.iris, 0.0, 0.0), (art.glint, -gaze[0] * rad * 0.08, gaze[1] * rad * 0.05)):
                p.drawImage(QRectF(gx + dx - rad, gy + dy - rad, rad * 2, rad * 2), picture)

    @staticmethod
    def _curtain(p: QPainter, light, cx: float, cy: float, size: float, t: float, glow: float, alpha: float) -> None:
        """The upright lines she stands in; a bright band sinks slowly through them."""
        reach, u = size * .385, size * .262 / 230
        for c, r, a in ((light["c"], .49, .5 + glow * .2), (light["b"], .36, .14 + glow * .28)):
            g = QRadialGradient(cx, cy, size * r)
            for at, k in ((0, 1), (.2, .55), (.5, .16), (1, 0)):
                g.setColorAt(at, _tone(c, k * a * alpha * .5))
            p.fillRect(QRectF(cx - size * r, cy - size * r, size * r * 2, size * r * 2), QBrush(g))
        step = size * .0108
        n, band = int(reach / step), (t * .13 % 1.4) - .2
        for i in range(-n, n + 1):
            x = i * step
            tall = math.sqrt(max(0.0, reach * reach - x * x)) * (.97 + glow * .05 * math.sin(i * .8 - t * 8))
            shine = .5 + .5 * math.sin(i * .7 + t * .9) * math.sin(i * .23 - t * .5)
            a = (.10 + .26 * shine + glow * .25) * (1 - (abs(x) / reach) ** 3) * alpha
            g = QLinearGradient(0, cy - tall, 0, cy + tall)
            g.setColorAt(0, _tone(light["b"], 0))
            g.setColorAt(.18, _tone(light["b"], a))
            g.setColorAt(max(.2, min(.8, band)), _tone(light["a"], a * 1.5))
            g.setColorAt(.82, _tone(light["b"], a))
            g.setColorAt(1, _tone(light["b"], 0))
            p.setPen(QPen(QBrush(g), 1.2 * u))
            p.drawLine(QPointF(cx + x, cy - tall), QPointF(cx + x, cy + tall))

    def paint(self, p: QPainter, cx: float, cy: float, size: float, *, kind: str = look.DEFAULT, nod: float = 0.0,
              mouth: float = 0.0, wide: float = 0.0, open_: float = 1.0, gaze=(0.0, 0.0), t: float = 0.0,
              glow: float = 0.0, muted: bool = False) -> None:
        """One frame inside a square `size` wide round (cx, cy); the ring takes its outer part."""
        # while a new look is still being coloured she keeps the one she has
        art = self._art = Art.get(kind) or self._art
        if art is None or size < 24:
            return
        if self._shown_at is None or t < self._shown_at:
            self._shown_at = t
        born = min(1.0, 0.05 + (t - self._shown_at) / 0.9)
        dim = 0.5 if muted else 1.0
        picture = self._compose(art, mouth, wide, open_)
        m, scale = art.meta, size * self.HEIGHT / art.frame.height()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setCompositionMode(_Mode.CompositionMode_Plus)
        self._curtain(p, look.LIGHT[art.kind], cx, cy, size, t, glow, born * dim)
        p.setCompositionMode(_Mode.CompositionMode_SourceOver)
        # She looks straight ahead: only a breath and the nod of a stressed word move the head.
        p.translate(cx, cy + size * (.0025 * math.sin(t * .8) - nod * .05))
        p.scale(scale, scale)
        p.translate(-m["centre"], -m["middle"])
        p.setOpacity(born * dim)
        self._eyeballs(p, art, gaze)
        p.drawImage(0, 0, picture)
        p.restore()
