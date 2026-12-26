"""Shapes into the ways a hand would draw them: what Skydive's "draw" does with the mouse in Paint, Photoshop, a whiteboard.

The model gives simple shapes in the picture's own pixels; here each becomes one or more strokes, a list of points the pressed
mouse goes through. "fill" paints the inside to and fro with strokes a brush's width apart, for programs without a paint bucket.
"""
from __future__ import annotations

import math

STEP = 6.0                                                # points this far apart: smooth for the eye, quick for the hand
MOST_STROKES = 400


def _numbers(*values) -> list[float]:
    out = [float(v) for v in values]
    if not all(map(math.isfinite, out)):
        raise ValueError("sayı değil")
    return out


def _points(raw) -> list[tuple[float, float]]:
    return [tuple(_numbers(p["x"], p["y"]) if isinstance(p, dict) else _numbers(p[0], p[1])) for p in list(raw or [])[:2000]]


def _line(points) -> list[tuple[float, float]]:
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        n = max(1, round(math.dist(a, b) / STEP))
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
    return out


def _curve(p) -> list[tuple[float, float]]:
    """Through every point, without corners (Catmull-Rom)."""
    if len(p) < 3:
        return _line(p)
    closed = p[0] == p[-1]
    out = [p[0]]
    for i in range(len(p) - 1):
        a = p[i - 1] if i else (p[-2] if closed else p[0])
        b, c = p[i], p[i + 1]
        d = p[i + 2] if i + 2 < len(p) else (p[1] if closed else p[-1])
        n = max(2, round(math.dist(b, c) / STEP))
        for k in range(1, n + 1):
            t = k / n
            out.append(tuple(.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in (0, 1)))
    return out


def _round(x, y, rx, ry, begin=0.0, end=360.0) -> list[tuple[float, float]]:
    n = max(8, round(math.pi * (rx + ry) / STEP * abs(end - begin) / 360))
    return [(x + rx * math.cos(math.radians(begin + (end - begin) * i / n)), y + ry * math.sin(math.radians(begin + (end - begin) * i / n))) for i in range(n + 1)]


def _inside(outline, gap: float) -> list[list[tuple[float, float]]]:
    """To and fro through a closed outline; each unbroken run is one stroke."""
    top, bottom = min(p[1] for p in outline), max(p[1] for p in outline)
    gap = max(2.0, gap)
    ring = outline if outline[0] == outline[-1] else [*outline, outline[0]]
    strokes, y, right, last = [], top + gap / 2, True, None
    while y < bottom and len(strokes) < MOST_STROKES:
        cuts = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:]) if (a[1] <= y) != (b[1] <= y))
        spans = [(l + gap / 2, r - gap / 2) for l, r in zip(cuts[::2], cuts[1::2]) if r - l > gap]
        for l, r in spans if right else spans[::-1]:
            run = _line([(l, y), (r, y)] if right else [(r, y), (l, y)])
            if len(spans) == 1 and last is not None and math.dist(last[-1], run[0]) < gap * 3:
                last.extend(run)                          # the hand need not be lifted
            else:
                strokes.append(run)
                last = run if len(spans) == 1 else None
        y, right = y + gap, not right
    return strokes


def strokes(shapes, box=None) -> list[list[tuple[float, float]]]:
    """Every shape as strokes, kept inside `box` (left, top, right, bottom) when it is given. A shape that makes no sense is left out."""
    out: list[list[tuple[float, float]]] = []
    for s in shapes if isinstance(shapes, list) else [shapes]:
        try:
            if isinstance(s, list):
                s = {"kind": "line", "points": s}
            kind = str(s.get("kind") or s.get("type") or "line").lower()
            closed = True
            if kind in ("circle", "ellipse", "arc", "dot"):
                x, y = _numbers(s.get("x", s.get("cx")), s.get("y", s.get("cy")))
                r = s.get("r", 2 if kind == "dot" else None)
                rx, ry = _numbers(s.get("rx", r), s.get("ry", r))
                begin, end = _numbers(s.get("from", 0), s.get("to", 360))
                way, closed = _round(x, y, abs(rx), abs(ry), begin, end), kind != "arc"
            elif kind in ("rect", "square", "box"):
                x, y, w = _numbers(s["x"], s["y"], s["w"])
                h, = _numbers(s.get("h", w))
                way = _line([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
            else:
                p = _points(s.get("points"))
                if not p:
                    continue
                closed = kind == "polygon" or bool(s.get("fill"))
                if closed and p[0] != p[-1]:
                    p.append(p[0])
                way = _curve(p) if kind in ("curve", "path", "spline") else _line(p)
            if s.get("fill") and closed and len(way) > 3:
                out += _inside(way, float(s.get("gap") or 8))
            out.append(way)
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            continue
    if box:
        l, t, r, b = box
        out = [[(min(max(x, l + 2), r - 2), min(max(y, t + 2), b - 2)) for x, y in way] for way in out]
    return out[:MOST_STROKES]
