"""FRIDAY's face: the artwork, and how a frame of it is put together.

The face was modelled and lit once, offline (tools/friday_face/), and is shipped
as eleven sheets in `core/friday_face_art/`, one for each small turn of the head.
A sheet holds the head, nine mouths (three openings, each rounded, neutral and
spread) and three stages of a blink. A frame is a weighted mix of neighbouring
pictures, so the head, lips and lids move continuously between them. The eyeballs
are drawn separately, behind the openings of the eyes, which is what lets her look
around.

Reading the sheets takes a moment, so it happens on a worker thread the first time
the face is shown. Only QImage is used there, which Qt allows off the main thread.
"""
from __future__ import annotations

import json
import math
import random
import threading
from pathlib import Path

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter

from core.swallowed import note as _swallowed

ART = Path(__file__).resolve().parent / "friday_face_art"
_ARGB = QImage.Format.Format_ARGB32_Premultiplied
_Mode = QPainter.CompositionMode
# Steps between two head pictures. She turns slowly, so the full-size mix is
# only redone when the turn has moved by one of these.
_TURN_STEPS = 8


class Art:
    """The sheets in memory, shared by every canvas."""

    _lock = threading.Lock()
    _art = None
    _error = ""
    _thread = None

    def __init__(self) -> None:
        self.meta = json.loads((ART / "face.json").read_text(encoding="utf8"))
        self.sheets = [self._read(f"turn{i:02d}.webp") for i in range(len(self.meta["eyes"]))]
        self.sclera, self.iris, self.glint = (
            self._read(n) for n in ("sclera.webp", "iris.webp", "glint.webp"))
        x, y, w, h = self.meta["frame"]
        self.frame = QRect(x, y, w, h)
        need = self.frame.united(QRect(*self.meta["sheet"]))
        if any(not s.rect().contains(need) for s in self.sheets):
            raise ValueError("yüz görsellerinden biri eksik ya da bozuk")

    @staticmethod
    def _read(name: str) -> QImage:
        image = QImage(str(ART / name))
        if image.isNull():
            raise ValueError(f"{name} okunamadı")
        return image.convertToFormat(_ARGB)

    @classmethod
    def get(cls, wait: bool = False):
        """The artwork, or None while it is still being read (or unreadable)."""
        if cls._art is not None:
            return cls._art
        with cls._lock:
            if cls._thread is None:
                cls._thread = threading.Thread(target=cls._load, name="friday-face", daemon=True)
                cls._thread.start()
        if wait:
            cls._thread.join()
        return cls._art

    @classmethod
    def _load(cls) -> None:
        try:
            cls._art = cls()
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

    Opening 0 is the closed mouth of the head picture; 1 to 3 are the rows of
    mouths on the sheet and shape 0 to 2 (rounded, neutral, spread) its columns.
    """
    out = []
    for row, a in _between(max(0.0, min(1.0, mouth)) * 3.0, 3):
        if row == 0:
            out.append((0, 1, a))
        else:
            out += [(row, col, a * b) for col, b in _between(max(-1.0, min(1.0, wide)) + 1.0, 2)]
    return out


class Face:
    """Paints the face on one canvas. Qt thread only."""

    def __init__(self) -> None:
        self._head = self._work = None
        self._head_key = None
        self._shown_at = None
        rng = random.Random(7)
        # Specks of light leaving her shoulders: side, phase, speed, start x/y, drift, size
        self._specks = [(1 if i % 5 < 3 else -1, rng.random(), rng.uniform(0.035, 0.09),
                         rng.uniform(0.27, 0.42), rng.uniform(0.80, 0.98),
                         rng.uniform(0.05, 0.42), rng.uniform(-0.16, 0.05),
                         rng.choice((0.0011, 0.0016, 0.0016, 0.0026))) for i in range(110)]

    @property
    def broken(self) -> bool:
        return bool(Art._error)

    # ── putting a frame together ────────────────────────────────────────────

    def _mix_head(self, art: Art, turns) -> None:
        key = tuple(turns)
        if self._head_key == key:
            return
        if self._head is None:
            self._head = QImage(art.frame.size(), _ARGB)
            self._work = QImage(art.frame.size(), _ARGB)
        q = QPainter(self._head)
        f = art.frame
        self._blend(q, art, (0, 0), (f.width(), f.height()), [(i, f.x(), f.y(), a) for i, a in turns])
        q.end()
        self._head_key = key

    @staticmethod
    def _blend(q: QPainter, art: Art, at, size, pictures) -> None:
        """Fill a rectangle with the weighted average of (sheet, x, y, weight) pictures.

        Source mode at an opacity is a plain interpolation towards the new picture,
        so averaging one after another is exact. Adding them up (Plus) is not: Qt
        clips each sum before it applies the opacity, and the face turns see-through.
        """
        q.setCompositionMode(_Mode.CompositionMode_Source)
        total = 0.0
        for i, x, y, a in pictures:
            total += a
            q.setOpacity(a / total)
            q.drawImage(at[0], at[1], art.sheets[i], x, y, size[0], size[1])

    @classmethod
    def _replace(cls, q: QPainter, art: Art, turns, region, pictures) -> None:
        """Swap `region` of the head for a mix of pictures of it."""
        x, y, w, h = region
        # Compression bleeds a little across the border between two pictures on a sheet.
        e = 4
        cls._blend(q, art, (x + e, y + e), (w - 2 * e, h - 2 * e),
                   [(i, sx + e, sy + e, a * b) for i, a in turns for sx, sy, b in pictures])

    def _compose(self, art: Art, turns, mouth: float, wide: float, open_: float) -> QImage:
        self._mix_head(art, turns)
        m = art.meta
        lips = mouth_mix(mouth, wide)
        lids = _between((1.0 - max(0.0, min(1.0, open_))) * 3.0, 3)
        still = lips == [(0, 1, 1.0)]
        awake = lids == [(0, 1.0)]
        if still and awake:
            return self._head
        q = QPainter(self._work)
        q.setCompositionMode(_Mode.CompositionMode_Source)
        q.drawImage(0, 0, self._head)
        if not still:
            x, y, w, h = m["mouth"]
            ox, oy = m["mouths_at"]
            self._replace(q, art, turns, m["mouth"], [
                (x, y, a) if row == 0 else (ox + col * w, oy + (row - 1) * h, a)
                for row, col, a in lips])
        if not awake:
            x, y, w, h = m["lids"]
            ox, oy = m["lids_at"]
            self._replace(q, art, turns, m["lids"], [
                (x, y, a) if k == 0 else (ox + (k - 1) * w, oy, a) for k, a in lids])
        q.end()
        return self._work

    def _eyeballs(self, p: QPainter, art: Art, turns, gaze) -> None:
        for side in (0, 1):
            ix, iy, rad, cx, cy = (
                sum(art.meta["eyes"][i][side][k] * a for i, a in turns) for k in range(5))
            p.drawImage(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), art.sclera)
            gx = ix + gaze[0] * rad * 0.26
            gy = iy - gaze[1] * rad * 0.18
            for picture, dx, dy in ((art.iris, 0.0, 0.0),
                                    (art.glint, -gaze[0] * rad * 0.10, gaze[1] * rad * 0.06)):
                p.drawImage(QRectF(gx + dx - rad, gy + dy - rad, rad * 2, rad * 2), picture)

    def _dust(self, p: QPainter, cx: float, top: float, height: float, t: float,
              glow: float, alpha: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        for side, phase, speed, x0, y0, dx, dy, size in self._specks:
            u = (phase + t * speed) % 1.0
            a = math.sin(math.pi * u) * (0.42 + 0.4 * glow) * alpha
            colour = QColor(255, 158, 88) if side > 0 else QColor(150, 216, 255)
            colour.setAlphaF(max(0.0, min(1.0, a)))
            p.setBrush(colour)
            rad = max(0.7, size * height)
            p.drawEllipse(QPointF(cx + side * (x0 + dx * u) * height,
                                  top + (y0 + dy * u) * height), rad, rad)

    def paint(self, p: QPainter, cx: float, top: float, height: float, *,
              turn: float = 0.0, nod: float = 0.0, mouth: float = 0.0, wide: float = 0.0,
              open_: float = 1.0, gaze=(0.0, 0.0), t: float = 0.0,
              glow: float = 0.0, muted: bool = False) -> None:
        """One frame, `height` tall from `top`. `turn` is -1..1; the rest is as in HoloAvatar."""
        art = Art.get()
        if art is None or height < 8:
            return
        if self._shown_at is None or t < self._shown_at:
            self._shown_at = t
        alpha = min(1.0, 0.05 + (t - self._shown_at) / 0.45) * (0.5 if muted else 1.0)

        last = len(art.sheets) - 1
        at = (max(-1.0, min(1.0, turn)) + 1.0) * 0.5 * last
        turns = _between(round(at * _TURN_STEPS) / _TURN_STEPS, last)
        picture = self._compose(art, turns, mouth, wide, open_)

        m = art.meta
        scale = height / m["height"]
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._dust(p, cx, top, height, t, glow, alpha)
        # She sways from the shoulders: a slight lean with the turn, a dip with the nod.
        p.translate(cx + turn * height * 0.010, top + height - nod * height * 0.11)
        p.rotate(turn * 0.9)
        p.scale(scale, scale)
        p.translate(-m["centre"], -m["height"] - m["top"])
        p.setOpacity(alpha)
        self._eyeballs(p, art, turns, gaze)
        p.drawImage(0, 0, picture)
        p.restore()
