"""The architect's drawings in the user's own office standard (core/office_style.py): the same building as core/arch_drawings.py
and the 3D model, drawn the way the office's permit drawings are drawn.

    drawing_set(plan) → [Drawing]     plans, sections, elevations, roof, site, pool, interiors, area table — the titles FRIDAY
                                      shows them by stay the same ("ZEMİN KAT PLANI", "A-A KESİTİ" …)
    problems(plan, drawings)          the office's own checks before a set is handed over
    assumptions(plan)                 what was decided here and must be confirmed (columns, planning area …)

Metres inside; core/office_sheets.py puts them on sheets in centimetres. Openings, walls, stairs and roof come from Building,
so nothing here moves anything.
"""
from __future__ import annotations

import math
import re

from core import arch_drawings as ad
from core import arch_seen as seen_
from core import office_style as st
from core.turkish import upper
from plugins._arch_layout import Building, area2, inside, inset, net_area, scan

WET = re.compile(r"wc|banyo|duş|dus|tuvalet|lavabo|bath", re.I)
EPS = 1e-6
WIDE = 0.93                                          # an Arial capital's width against its height
PATTERN = {                                         # AutoCAD's own hatch patterns in cm: (angle, base, offset, dashes)
    "ANGLE": ((0.0, (0.0, 0.0), (0.0, 6.985), (5.08, -1.905)), (90.0, (0.0, 0.0), (0.0, 6.985), (5.08, -1.905))),
    "ANSI33": ((45.0, (0.0, 0.0), (0.0, 6.35), ()), (45.0, (4.490128, 0.0), (0.0, 6.35), (3.175, -1.5875))),
}
LINETYPE = {"Hidden": (9.525, -4.7625), "ACAD_ISO04W100": (48.0, -6.0, 0.0, -6.0), "DIVIDEX2": (25.4, -12.7, 0.0, -12.7, 0.0, -12.7)}


class Drawing(ad.Drawing):
    """The plain drawing's items, and three the office needs: a line with its linetype, a real dimension, a hatch."""
    number = ""
    finishes = ()                                    # the rooms of the title block's MAHAL LİSTESİ
    areas = ("--", "--")                             # İnşaat Alanı, İmar Alanı

    def ltline(self, a, b, layer="OLÇÜ", lt="Hidden"):
        if math.dist(a, b) > EPS:
            self.items.append(("ltline", layer, (tuple(a), tuple(b), lt)))

    def text(self, p, s, h=0.2, layer="kap-penc", align="center", rot=0.0, font="Standard"):
        self.items.append(("text", layer, (tuple(p), str(s), h, align, rot, font)))

    def hatch(self, pts, layer="HATCH", pattern="ANGLE", scale=4.0):
        if len(pts) > 2 and abs(area2(pts)) > 1e-3:
            self.items.append(("hatch", layer, ([tuple(p) for p in pts], pattern, scale)))

    def dim(self, a, b, at, style="DIS ÖLCU", layer=None):
        """A straight dimension from a to b with its line at y = at (across) or x = at (upright)."""
        flat = abs(a[1] - b[1]) <= abs(a[0] - b[0])
        if abs((b[0] - a[0]) if flat else (b[1] - a[1])) < 0.004:
            return
        self.items.append(("dim", layer or ("022" if style == "ICOLCU" else "MERDİVEN"), (tuple(a), tuple(b), at, flat, style)))

    def chain(self, marks, face, at, flat, style="DIS ÖLCU"):
        marks = sorted({round(m, 3) for m in marks})
        for p, q in zip(marks, marks[1:]):
            self.dim((p, face) if flat else (face, p), (q, face) if flat else (face, q), at, style)

    def rect(self, box, layer="duvar"):
        x0, y0, x1, y1 = box
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer)

    def bounds(self):
        plain = ad.Drawing("")
        for kind, layer, d in self.items:
            if kind == "ltline":
                plain.items.append(("line", layer, (d[0], d[1], 1)))
            elif kind == "hatch":
                plain.items.append(("poly", layer, (d[0], True, False, 1)))
            elif kind == "dim":
                a, b, at, flat, _s = d
                plain.items.append(("line", layer, ((a[0], at), (b[0], at), 1) if flat else ((at, a[1]), (at, b[1]), 1)))
            elif kind == "image":
                plain.items.append(("line", layer, (d[0], (d[0][0] + d[1], d[0][1] + d[2]), 1)))
            else:
                plain.items.append((kind, layer, d))
        x0, y0, x1, y1 = plain.bounds()
        for kind, _layer, d in self.items:                       # capitals are wider than the plain drawing reckons
            if kind == "text" and abs(d[4]) < 1:
                w = len(d[1]) * d[2] * WIDE
                left = d[0][0] - {"left": 0, "center": w / 2, "right": w}[d[3]]
                x0, x1 = min(x0, left), max(x1, left + w)
        return x0, y0, x1, y1


def dim_parts(d):
    """A dimension as lines, marks and its number: [(kind, data)] — what its DXF block holds and what a picture shows."""
    a, b, at, flat, style = d
    h, mark, past, gap, shape = st.DIMS[style]
    lo, hi = sorted((a, b), key=lambda p: p[0] if flat else p[1])
    P = (lambda u, v: (u, v)) if flat else (lambda u, v: (v, u))
    u0, u1 = (lo[0], hi[0]) if flat else (lo[1], hi[1])
    out = [("line", (P(u0, at), P(u1, at)))]
    for u, v in ((u0, lo[1] if flat else lo[0]), (u1, hi[1] if flat else hi[0])):
        way = 1 if at >= v else -1
        start = max(gap, abs(at - v) - 0.30)                    # a short tail, not a line across the building
        if abs(at - v) > gap + 0.01:
            out.append(("line", (P(u, v + way * start), P(u, at + way * past))))
        if shape == "dot":
            out.append(("dot", (P(u, at), mark / 2)))
        else:
            out.append(("line", (P(u - mark / 2, at - mark / 2), P(u + mark / 2, at + mark / 2))))
    s = st.cm(u1 - u0)
    mid = P((u0 + u1) / 2, at + h * 0.72) if flat else (at - h * 0.72, (u0 + u1) / 2)
    out.append(("text", (mid, s, h, 0.0 if flat else 90.0)))
    return out


def dashes(a, b, pattern):
    """A line cut by a linetype given in cm."""
    L = math.dist(a, b)
    if L < EPS:
        return []
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    out, t, k = [], 0.0, 0
    while t < L and len(out) < 4000:
        step = pattern[k % len(pattern)] / 100
        e = min(L, t + abs(step))
        if step >= 0:
            e = max(e, min(L, t + 0.01))
            out.append(((a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e)))
        t, k = e, k + 1
    return out


def hatch_lines(pts, pattern, scale):
    """The lines of a hatch inside its outline."""
    out = []
    for ang, base, off, dash in PATTERN[pattern]:
        r = math.radians(ang)
        c, s = math.cos(r), math.sin(r)
        step = off[1] * scale / 100
        turned = [(x * c + y * s, -x * s + y * c) for x, y in pts]
        v0 = (-base[0] * s + base[1] * c) * scale / 100
        lo, hi = min(p[1] for p in turned), max(p[1] for p in turned)
        k = math.ceil((lo - v0) / step)
        while v0 + k * step < hi:
            v = v0 + k * step
            for u0, u1 in scan(turned, v + 1e-7):
                run = [(u0, u1)]
                if dash:
                    on, whole = dash[0] * scale / 100, (dash[0] - dash[1]) * scale / 100
                    n = math.floor(u0 / whole)
                    run = []
                    while n * whole < u1:
                        p, q = max(u0, n * whole), min(u1, n * whole + on)
                        if q > p:
                            run.append((p, q))
                        n += 1
                out += [((p * c - v * s, p * s + v * c), (q * c - v * s, q * s + v * c)) for p, q in run]
            k += 1
    return out


def flat_items(d):
    """The drawing in the plain kinds only (line, poly, arc, circle, text) — for pictures and for drawing live in AutoCAD."""
    out = []
    for kind, layer, data in d.items:
        if kind == "ltline":
            out += [("line", layer, (p, q, 1)) for p, q in dashes(data[0], data[1], LINETYPE[data[2]])]
        elif kind == "hatch":
            out += [("line", layer, (p, q, 1)) for p, q in hatch_lines(*data)]
        elif kind == "dim":
            for k, v in dim_parts(data):
                if k == "line":
                    out.append(("line", layer, (*v, 1)))
                elif k == "dot":
                    out.append(("circle", layer, (v[0], v[1], True)))
                else:
                    out.append(("text", layer, (v[0], v[1], v[2], "center", v[3])))
        elif kind == "text":
            out.append((kind, layer, data[:5]))
        else:
            out.append((kind, layer, data))
    return out


# ── the building's grid: axes and columns ────────────────────────────────────
def upright(w):
    return abs(w.dir[0]) < 1e-3


def level_wall(w):
    return abs(w.dir[1]) < 1e-3


def box_of(w, u0, u1, extra=0.0):
    pts = [w.point(u, s * (w.t / 2 + extra)) for u in (u0, u1) for s in (-1, 1)]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def meets(a, b, gap=0.0):
    return min(a[2], b[2]) - max(a[0], b[0]) > gap and min(a[3], b[3]) - max(a[1], b[1]) > gap


class Grid:
    """Axes where the walls carry on through the floors, and a 25 × 50 column where two of them meet on a wall, never in an opening."""

    def __init__(self, b: Building):
        given = b.plan.get("axes") if isinstance(b.plan.get("axes"), dict) else {}
        self.xs = sorted(float(v) for v in given.get("x") or []) or self._lines(b, True)
        self.ys = sorted(float(v) for v in given.get("y") or []) or self._lines(b, False)
        self.long_x = b.W >= b.D
        nx, ny = len(self.xs), len(self.ys)
        letters = [chr(65 + k) if k < 26 else f"A{k - 25}" for k in range(max(nx, ny))]
        if self.long_x:                                              # numbers along the long side, letters down the short one
            self.nx, self.ny = [str(k + 1) for k in range(nx)], letters[:ny][::-1]
        else:
            self.nx, self.ny = letters[:nx], [str(k + 1) for k in range(ny)][::-1]
        self.columns = [] if b.plan.get("columns") is False else self._columns(b)

    @staticmethod
    def _lines(b, x):
        lo, hi = (b.x0, b.x1) if x else (b.y0, b.y1)
        weight = {}
        for f in b.levels:
            for w in f.walls:
                if (upright(w) if x else level_wall(w)):
                    v = round(w.a[0] if x else w.a[1], 2)
                    weight[v] = weight.get(v, 0.0) + w.length * (2.0 if w.side else 1.0)
        out = [lo + 0.10, hi - 0.10]
        for v, total in sorted(weight.items(), key=lambda kv: (-kv[1], kv[0])):
            if total >= 2.0 and all(abs(v - o) >= 2.4 for o in out):
                out.append(v)
        return sorted(out)

    def _columns(self, b):
        shut = []
        for f in b.levels:
            shut += [box_of(w, o.u - o.width / 2, o.u + o.width / 2, 0.02) for w in f.walls for o in w.openings]
        if b.stairs:
            x0, y0, x1, y1 = (float(v) for v in b.stairs)
            shut.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
        short, long_ = st.COLUMN
        out = []
        for x in self.xs:
            for y in self.ys:
                floors = [f for f in b.levels if inside(inset(f.poly, 0.02), (x, y))]
                if not floors or not all(any(self._on(w, x, y) for w in f.walls) for f in floors):
                    continue
                best = None
                for w, h in ((short, long_), (long_, short)):
                    for slide in (0.0, 0.15, -0.15, 0.3, -0.3):
                        cx, cy = x + (slide if w > h else 0), y + (slide if h > w else 0)
                        cx = min(max(cx, b.x0 + w / 2), b.x1 - w / 2)                    # flush with the outer face
                        cy = min(max(cy, b.y0 + h / 2), b.y1 - h / 2)
                        box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                        if any(meets(box, s) for s in shut) or not all(inside(inset(floors[0].poly, 0.001), p) for p in
                                                                       ((box[0] + .01, box[1] + .01), (box[2] - .01, box[1] + .01), (box[2] - .01, box[3] - .01), (box[0] + .01, box[3] - .01))):
                            continue
                        cost = abs(slide) + (0.05 if w > h else 0)
                        if best is None or cost < best[0]:
                            best = (cost, box)
                if best:
                    out.append((best[1], len(floors)))
        return out

    @staticmethod
    def _on(w, x, y):
        u = w.u_of((x, y))
        p = w.point(min(max(u, 0.0), w.length))
        return math.dist(p, (x, y)) < 0.2

    def within(self, b):
        """The same axes and columns, those that go down into a smaller basement."""
        out = object.__new__(Grid)
        out.long_x = self.long_x
        out.xs, out.nx = zip(*[(v, s) for v, s in zip(self.xs, self.nx) if b.x0 - EPS <= v <= b.x1 + EPS] or [(self.xs[0], self.nx[0])])
        out.ys, out.ny = zip(*[(v, s) for v, s in zip(self.ys, self.ny) if b.y0 - EPS <= v <= b.y1 + EPS] or [(self.ys[0], self.ny[0])])
        out.columns = [(box, floors) for box, floors in self.columns if inside(inset(b.polys[0], 0.02), ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))]
        return out

    def on(self, level):
        return [box for box, floors in self.columns if level < floors]


def codes(b: Building) -> dict:
    """{(kind letter, width, height) in cm: code} — GK entrance, K inner door, P window and glazed door; the same on every sheet."""
    kinds = {"GK": set(), "K": set(), "P": set(), "G": set()}
    for _b, f in b.all_levels():
        for w in f.walls:
            for o in w.openings:
                if o.leaf != "none":
                    kinds[_letter(o)].add((round(o.width * 100), round(o.height * 100)))
    return {(k, *size): f"{k}{n}" for k, sizes in kinds.items() for n, size in enumerate(sorted(sizes), 1)}


def _letter(o):
    return {"entrance": "GK", "door": "K", "garage": "G"}.get(o.kind, "P")


def code_of(table, o):
    return table.get((_letter(o), round(o.width * 100), round(o.height * 100)), "")


# ── parts of a plan ──────────────────────────────────────────────────────────
def outline(boxes, minus=()):
    """The outer lines of rectangles joined into one shape: where walls meet there is no line between them."""
    if not boxes:
        return []
    xs = sorted({round(v, 4) for q in [*boxes, *minus] for v in (q[0], q[2])})
    ys = sorted({round(v, 4) for q in [*boxes, *minus] for v in (q[1], q[3])})
    ix, iy = {v: k for k, v in enumerate(xs)}, {v: k for k, v in enumerate(ys)}
    solid = {}
    for mark, group in ((1, boxes), (2, minus)):
        for q in group:
            for i in range(ix[round(q[0], 4)], ix[round(q[2], 4)]):
                for j in range(iy[round(q[1], 4)], iy[round(q[3], 4)]):
                    solid[i, j] = mark
    runs = {}
    for (i, j), mark in solid.items():
        if mark != 1:
            continue
        for di, dj, key, lo, hi in ((-1, 0, ("v", i), ys[j], ys[j + 1]), (1, 0, ("v", i + 1), ys[j], ys[j + 1]),
                                    (0, -1, ("h", j), xs[i], xs[i + 1]), (0, 1, ("h", j + 1), xs[i], xs[i + 1])):
            if solid.get((i + di, j + dj), 0) == 0:
                runs.setdefault(key, []).append((lo, hi))
    out = []
    for (way, k), spans in runs.items():
        spans.sort()
        merged = [list(spans[0])]
        for lo, hi in spans[1:]:
            if lo <= merged[-1][1] + 1e-6:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        v = xs[k] if way == "v" else ys[k]
        out += [((v, lo), (v, hi)) if way == "v" else ((lo, v), (hi, v)) for lo, hi in merged]
    return out


def draw_walls(d, b, level, grid):
    f = b.levels[level]
    straight, slanted = [], []
    for w in f.walls:
        (straight if upright(w) or level_wall(w) else slanted).append(w)
    boxes = []
    for w in straight:
        for u0, u1 in ad._solid_spans(w):
            if not w.side:                                      # an inner wall runs into the one it meets: the corner closes
                u0 -= w.t / 2 if u0 < EPS and _joins(w, w.a, straight) else 0
                u1 += w.t / 2 if u1 > w.length - EPS and _joins(w, w.b, straight) else 0
            boxes.append(box_of(w, u0, u1))
    cols = grid.on(level)
    for p, q in outline(boxes, cols):
        d.line(p, q, "duvar")
    for w in slanted:
        for u0, u1 in ad._solid_spans(w):
            for s in (-1, 1):
                d.line(w.point(u0, s * w.t / 2), w.point(u1, s * w.t / 2), "duvar")
            for u in (u0, u1):
                if EPS < u < w.length - EPS:
                    d.line(w.point(u, -w.t / 2), w.point(u, w.t / 2), "duvar")
    for box in cols:
        x0, y0, x1, y1 = box
        d.rect(box, "COLUMN4")
        d.hatch([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "020", "ANSI33", 2.0)


def _joins(w, end, walls):
    return any(o is not w and not o.side and upright(o) != upright(w) and
               math.dist(o.point(min(max(o.u_of(end), 0.0), o.length)), end) < 0.06 for o in walls)


def draw_opening(d, w, o, table, tag=True):
    """The frame, the leaf with its swing, and the code with width over height."""
    u0, u1, t = o.u - o.width / 2, o.u + o.width / 2, w.t
    L = "0.20"
    if o.kind == "garage":                                       # an overhead door: its panel, and where it lies when open
        s = ad._out_sign(w)
        for off in (-0.03, 0.03):
            d.line(w.point(u0, off), w.point(u1, off), L)
        for u in (u0, u1):
            d.line(w.point(u, -t / 2), w.point(u, t / 2), L)
            d.ltline(w.point(u, -s * t / 2), w.point(u, -s * (t / 2 + o.height - 0.2)))
        d.ltline(w.point(u0, -s * (t / 2 + o.height - 0.2)), w.point(u1, -s * (t / 2 + o.height - 0.2)))
    elif o.leaf == "lift":                                        # the shaft's two panels, one behind the other
        s = o.side or 1
        for p, q, off in ((u0, o.u + 0.03, s * (t / 2 - 0.03)), (o.u - 0.03, u1, s * (t / 2 - 0.07))):
            d.poly([w.point(p, off - 0.015), w.point(q, off - 0.015), w.point(q, off + 0.015), w.point(p, off + 0.015)], L)
        for u in (u0, u1):
            d.line(w.point(u, -t / 2), w.point(u, t / 2), L)
    elif o.kind in ("window", "balcony") or o.leaf == "slide" and o.width > 1.4:
        s = ad._out_sign(w) if w.outward else 1
        face, back = s * t / 2, s * (t / 2 - 0.13)               # the frame stands 13 cm deep behind the outer face
        for off in (face, back):
            d.line(w.point(u0, off), w.point(u1, off), L)
        a, z = s * (t / 2 - 0.02), s * (t / 2 - 0.11)
        for u in (u0, u1):
            k = 0.05 if u == u0 else -0.05
            d.poly([w.point(u, a), w.point(u + k, a), w.point(u + k, z), w.point(u, z)], L)
        if o.width >= 1.2:                                        # two sliding panels, one behind the other
            m = (u0 + u1) / 2
            for p, q, v in ((u0 + 0.05, m + 0.04, (a + z) / 2 + s * 0.022), (m - 0.04, u1 - 0.05, (a + z) / 2 - s * 0.022)):
                d.poly([w.point(p, v - 0.017), w.point(q, v - 0.017), w.point(q, v + 0.017), w.point(p, v + 0.017)], L)
        else:
            v = (a + z) / 2
            d.poly([w.point(u0 + .05, v - 0.015), w.point(u1 - .05, v - 0.015), w.point(u1 - .05, v + 0.015), w.point(u0 + .05, v + 0.015)], L)
    else:
        old = ad.Drawing("")
        way = -1 if w.side else o.side or 1
        ad._door(old, w, o, inward=way)
        for kind, _layer, data in old.items:
            if kind == "line" and o.leaf not in ("none", "slide") and len(data) > 2 and data[2] == 2:    # the leaf is 4 cm thick
                (hx, hy), (tx, ty) = data[0], data[1]
                mid = w.point(o.u, 0)
                n = ((ty - hy), -(tx - hx))
                k = 0.04 / (math.hypot(*n) or 1)
                k = k if (mid[0] - hx) * n[0] + (mid[1] - hy) * n[1] > 0 else -k
                d.poly([(hx, hy), (tx, ty), (tx + n[0] * k, ty + n[1] * k), (hx + n[0] * k, hy + n[1] * k)], L)
            else:
                d.items.append((kind, L, data))
        if o.leaf != "none":
            for u, k in ((u0, 0.05), (u1, -0.05)):                 # the frame in the wall
                d.poly([w.point(u, -t / 2), w.point(u + k, -t / 2), w.point(u + k, t / 2), w.point(u, t / 2)], L)
    if tag and o.leaf != "none":
        return _tag(d, w, o, code_of(table, o))
    return None


def tag_way(w, o):
    """The side of the wall the code stands on: windows outside, doors where they do not open to."""
    if w.side:
        return ad._out_sign(w) if o.kind != "entrance" else -ad._out_sign(w)
    return -(o.side or 1)


def _tag(d, w, o, code):
    if not code:
        return None
    way = tag_way(w, o)
    n = (w.dir[1] * way, -w.dir[0] * way)
    base = w.point(o.u, way * w.t / 2)
    p = (base[0] + n[0] * 0.06, base[1] + n[1] * 0.06)
    q = (base[0] + n[0] * 0.44, base[1] + n[1] * 0.44)
    c = (q[0] + n[0] * st.TAG_R, q[1] + n[1] * st.TAG_R)
    d.line(p, q, "0.20")
    d.circle(c, st.TAG_R, "0.20")
    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    turn = abs(n[1]) > abs(n[0])                                 # a wall across: the code reads upwards
    rot = 90.0 if turn else 0.0
    d.text(c, code, 0.10 if len(code) < 3 else 0.085, "0.20", rot=rot, font="style1")
    side = (-0.075, 0.0) if turn else (0.0, 0.075)
    d.text((mid[0] + side[0], mid[1] + side[1]), st.cm(o.width), st.TAG, "yazı", rot=rot, font="style1")
    d.text((mid[0] - side[0], mid[1] - side[1]), st.cm(o.height), st.TAG, "yazı", rot=rot, font="style1")
    r = 0.15
    return (min(p[0], c[0]) - r, min(p[1], c[1]) - r, max(p[0], c[0]) + r, max(p[1], c[1]) + r)


def level_mark(d, p, z, h=st.LEVEL):
    """A plan's level: a circle with two opposite quarters filled, a line and the figure."""
    x, y = p
    r = st.LEVEL_R
    d.circle(p, r, "kap-penc")
    for a in (90, 270):
        arc = [(x + r * math.cos(math.radians(a + k * 15)), y + r * math.sin(math.radians(a + k * 15))) for k in range(7)]
        d.poly([(x, y)] + arc, "kap-penc", fill=True)
    d.line((x, y - 1.7 * r), (x, y + 1.7 * r), "kap-penc")
    d.line((x - 1.7 * r, y), (x + 0.62, y), "kap-penc")
    d.text((x + 0.14, y + h * 0.75), st.level(z), h, "kap-penc", "left")


def kot(d, x, z, text, right=False, line=0.3):
    """A section's or elevation's level: an open triangle standing on its line, the figure above."""
    s = 1 if right else -1
    d.line((x, z), (x + s * line, z), "02")
    tip = x + s * line
    d.poly([(tip, z), (tip - 0.09, z + 0.16), (tip + 0.09, z + 0.16)], "02")
    a, e = (tip - 0.09, tip + 0.75) if right else (tip - 0.75, tip + 0.09)
    d.line((a, z + 0.16), (e, z + 0.16), "02")
    d.text((tip + s * 0.40, z + 0.16 + st.LEVEL * 0.72), text, st.LEVEL, "02")


def kots(d, x, marks, right=False):
    """A column of levels; one closer than its neighbour's figure steps outwards, so no figure lies on another."""
    lanes, seen = [], set()
    for z in sorted(marks):
        if round(z, 3) in seen:
            continue
        seen.add(round(z, 3))
        k = next((k for k, last in enumerate(lanes) if z - last >= 0.36), len(lanes))
        if k == len(lanes):
            lanes.append(z)
        lanes[k] = z
        kot(d, x, z, st.level(z), right, 0.35 + k * 0.95)


def title(d, cx, y, text, scale=100, under=()):
    d.text((cx, y), f"{text} ÖLÇEK : 1/{scale}", st.TITLE * scale / 100, "OLCU")
    for k, line in enumerate(under, 1):
        d.text((cx, y - 0.55 * k * scale / 100), line, st.UNDER_TITLE * scale / 100, "yazı")


def balloon(d, c, s):
    d.circle(c, st.AXIS_R, "0002")
    d.text(c, s, st.AXIS_LETTER if len(s) < 2 else 0.32, "0002")


# ── the floor plan ───────────────────────────────────────────────────────────
def _boxes_across(f, v, flat):
    """[(from, to)]: the thickness of every wall a chain at v runs through."""
    out = []
    for w in f.walls:
        if level_wall(w) if flat else upright(w):
            continue
        strip = [w.point(u, s * w.t / 2) for u, s in ((0, -1), (w.length, -1), (w.length, 1), (0, 1))]
        out += scan(strip, v, flat)
    return out


def _room_box(r):
    x0, y0, x1, y1 = (float(v) for v in r["rect"][:4])
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _stabs(f, flat):
    """Where the inner chains run: as few lines as cross every room, away from the walls that lie along them."""
    i, j = (1, 3) if flat else (0, 2)
    rooms = [_room_box(r) for r in f.rooms]
    left = []
    for r in rooms:
        lo, hi = r[i], r[j]
        m = min(0.55, (hi - lo) * 0.3)
        left.append((lo + m, hi - m))
    left.sort(key=lambda s: s[1])
    along = [w for w in f.walls if (level_wall(w) if flat else upright(w))]
    out = []
    while left:
        cut = left[0][1]
        group = [s for s in left if s[0] <= cut + EPS]
        lo, hi = max(s[0] for s in group), cut

        def bad(v):
            near = sum(1 for w in along if abs((w.a[1] if flat else w.a[0]) - v) < w.t / 2 + 0.36)
            beside = min((abs(v - o) for o in out), default=9)
            return near * 3 + (2 if beside < 0.7 else 0) + abs(v - (lo + (hi - lo) * 0.3))
        out.append(min((lo + (hi - lo) * k / 12 for k in range(13)), key=bad))
        left = [s for s in left if s[0] > cut + EPS]
    return out


def inner_chains(d, f, busy):
    for flat in (True, False):
        axis = 0 if flat else 1
        for v in _stabs(f, flat):
            for p, q in scan(f.poly, v, flat):
                marks = {p, q}
                for a, b_ in _boxes_across(f, v, flat):
                    if b_ > p - 0.01 and a < q + 0.01:
                        marks |= {max(p, a), min(q, b_)}
                fine = set(marks)
                for r in map(_room_box, f.rooms):                  # the doors and windows of the rooms it crosses
                    if not (r[1 - axis] < v < r[3 - axis]):
                        continue
                    lines = [w for w in f.walls if (level_wall(w) if flat else upright(w)) and any(o.kind == "door" and o.leaf != "none" for o in w.openings)
                             and min(abs(w.a[1 - axis] - r[1 - axis]), abs(w.a[1 - axis] - r[3 - axis])) < 0.2]
                    if not lines:
                        continue
                    w = min(lines, key=lambda w: abs(w.a[1 - axis] - v))
                    for o in w.openings:
                        ends = sorted(w.point(o.u + s * o.width / 2)[axis] for s in (-1, 1))
                        if o.kind == "door" and ends[0] > r[axis] and ends[1] < r[axis + 2]:
                            fine |= set(ends)
                rows = [(v, marks)] + ([(v + st.INNER_GAP, fine)] if len(fine) > len(marks) else [])
                for at, row in rows:
                    d.chain(row, at, at, flat, "ICOLCU")
                    box = (p, at - 0.04, q, at + 0.2) if flat else (at - 0.2, p, at + 0.04, q)
                    busy.append((box, 1.2))


def _off(b, side):
    """How far a facade's own things reach: a balcony, a terrace of the floor below."""
    out = 0.0
    for level in range(b.floors):
        for rect in ad._balcony_rects(b, level):
            xs, ys = [p[0] for p in rect], [p[1] for p in rect]
            out = max(out, {"front": b.y0 - min(ys), "back": max(ys) - b.y1, "left": b.x0 - min(xs), "right": max(xs) - b.x1}[side])
    return max(out, seen_.reach(b, side))


def outer_chains(d, b, f, grid, openings=True):
    """Four sides: openings, walls, axes, whole — and the axis lines with their balloons past them. Returns the reach of each side."""
    reach = {}
    for side in ad.SIDES:
        flat = side in ("front", "back")
        k = 0 if flat else 1
        lo, hi = (b.x0, b.x1) if flat else (b.y0, b.y1)
        sign = -1 if side in ("front", "left") else 1
        face = {"front": b.y0, "back": b.y1, "left": b.x0, "right": b.x1}[side]
        off = _off(b, side) + st.FIRST_CHAIN
        walls = [w for w in f.walls if w.side == side]
        rows = []
        if openings and walls:
            marks = {lo, hi}
            for w in walls:
                marks |= {round(min(w.a[k], w.b[k]), 3), round(max(w.a[k], w.b[k]), 3)}
                for o in w.openings:
                    marks |= {round(w.point(o.u + s * o.width / 2)[k], 3) for s in (-1, 1)}
            rows.append({m for m in marks if lo - EPS <= m <= hi + EPS})
        cross = {lo, hi}                                         # the walls that stand on this facade
        inner_line = face - sign * (b.t + 0.05)
        for a, e in _boxes_across(f, inner_line, flat):
            cross |= {max(lo, a), min(hi, e)}
        rows.append(cross)
        rows.append({lo, hi, *(grid.xs if flat else grid.ys)})
        rows.append({lo, hi})
        for row in rows:
            d.chain(row, face, face + sign * off, flat)
            off += st.CHAIN_GAP
        reach[side] = off + 0.35
    axes(d, b, grid, reach)
    return reach


def axes(d, b, grid, reach):
    for x, s in zip(grid.xs, grid.nx):
        y0, y1 = b.y0 - reach["front"], b.y1 + reach["back"]
        d.ltline((x, y0), (x, y1), "AXIS2", "ACAD_ISO04W100")
        balloon(d, (x, y0 - st.AXIS_R), s)
        balloon(d, (x, y1 + st.AXIS_R), s)
    for y, s in zip(grid.ys, grid.ny):
        x0, x1 = b.x0 - reach["left"], b.x1 + reach["right"]
        d.ltline((x0, y), (x1, y), "AXIS2", "ACAD_ISO04W100")
        balloon(d, (x0 - st.AXIS_R, y), s)
        balloon(d, (x1 + st.AXIS_R, y), s)


def cut_lines(d, b, reach):
    """The section lines: magenta, an open triangle at each end pointing where the section looks, and its letter."""
    for label, (p, q) in ad.section_lines(b).items():
        if label == "A":
            p, q = (b.x0 - reach["left"] - 1.15, p[1]), (b.x1 + reach["right"] + 1.15, q[1])
        else:
            p, q = (p[0], b.y0 - reach["front"] - 1.15), (q[0], b.y1 + reach["back"] + 1.15)
        d.ltline(p, q, "KESİT", "DIVIDEX2")
        for e in (p, q):
            if label == "A":                                      # looks to the back (up)
                d.poly([(e[0] - 0.27, e[1]), (e[0] + 0.27, e[1]), (e[0], e[1] + 0.27)], "OLCU")
                d.text((e[0], e[1] - 0.32), label, st.CUT_LETTER, "OLCU")
            else:                                                 # looks to the left
                d.poly([(e[0], e[1] - 0.27), (e[0], e[1] + 0.27), (e[0] - 0.27, e[1])], "OLCU")
                d.text((e[0] + 0.32, e[1]), label, st.CUT_LETTER, "OLCU")


def shafts(d, b, level, busy):
    """The lift: its cabin crossed out, its name; the gallery: an open floor, crossed dashed, with its railing; the light wells beside the basement."""
    for x0, y0, x1, y1 in b.rooms_like(level, "lift"):
        c = (x0 + 0.26, y0 + 0.26, x1 - 0.26, y1 - 0.26)
        d.rect(c, "0.20")
        d.line((c[0], c[1]), (c[2], c[3]), "0.20")
        d.line((c[0], c[3]), (c[2], c[1]), "0.20")
        d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 0.22), "ASANSÖR", 0.12, "kap-penc")
        d.text(((x0 + x1) / 2, (y0 + y1) / 2 - 0.22), f"kabin {st.cm(c[2] - c[0])}/{st.cm(c[3] - c[1])}", 0.09, "kap-penc", font="style1")
        busy.append(((x0, y0, x1, y1), 3.0))
    for x0, y0, x1, y1 in b.rooms_like(level, "void") if level else ():
        d.ltline((x0, y0), (x1, y1))
        d.ltline((x0, y1), (x1, y0))
        busy.append(((x0, y0, x1, y1), 1.0))
        h = min(st.ROOM, (x1 - x0 - 0.3) / 14 / WIDE)
        d.text(((x0 + x1) / 2, (y0 + y1) / 2 + h * 0.9), "GALERİ BOŞLUĞU", h, "kap-penc")
        d.text(((x0 + x1) / 2, (y0 + y1) / 2 - h * 0.5), st.area((x1 - x0) * (y1 - y0)), st.AREA, "kap-penc")
    for k, p, q in b.rails:
        if k == level:
            flat = abs(p[1] - q[1]) < 1e-6
            for off in (-0.025, 0.025):
                d.line((p[0] + (0 if flat else off), p[1] + (off if flat else 0)), (q[0] + (0 if flat else off), q[1] + (off if flat else 0)), "030")
            m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            d.text((m[0] + (0 if flat else 0.13), m[1] + (0.13 if flat else 0)), "cam korkuluk", 0.10, "15", rot=0 if flat else 90)
    for p, q in b.guards(level):
        flat = abs(p[1] - q[1]) < 1e-6
        for off in (-0.025, 0.025):
            d.line((p[0] + (0 if flat else off), p[1] + (off if flat else 0)), (q[0] + (0 if flat else off), q[1] + (off if flat else 0)), "030")
    for (x0, y0, x1, y1), w, _o in b.wells() if level == 0 else ():
        t = 0.15
        over = not b.below                                           # from above one sees its grating
        d.rect((x0, y0, x1, y1), "0.20" if over else "duvar")
        n = w.outward
        d.rect((x0 - (0 if n[0] > 0.5 else t), y0 - (0 if n[1] > 0.5 else t), x1 + (0 if n[0] < -0.5 else t), y1 + (0 if n[1] < -0.5 else t)), "0.20" if over else "duvar")
        if over:
            along = abs(n[1]) > 0.5
            a, e = (x0, x1) if along else (y0, y1)
            for i in range(1, int((e - a) / 0.12)):
                v = a + i * 0.12
                d.line((v, y0) if along else (x0, v), (v, y1) if along else (x1, v), "TARAMA")
        d.text(((x0 + x1) / 2, (y0 + y1) / 2), "kuranglez", 0.10, "15", rot=0 if x1 - x0 > y1 - y0 else 90)


def fixtures(d, b, level, busy):
    """Only what is built in: sanitary ware, the worktop with its sink and hob, X-marked cupboards. No sofa, no bed."""
    from core import arch_interior as ai
    if b.plan.get("furniture") is False:
        return
    for p in ai.furniture(b, level):
        x0, y0, x1, y1 = p.rect
        if p.kind == "wardrobe":
            d.rect(p.rect, "0.20")
            d.line((x0, y0), (x1, y1), "0.20")
            d.line((x0, y1), (x1, y0), "0.20")
        elif p.kind in ("wc", "basin"):
            _ware(d, p)
        elif p.kind == "shower":
            d.rect(p.rect, "furniture")
            d.line((x0, y0), (x1, y1), "furniture")
            d.circle((x1 - 0.08, y1 - 0.08), 0.035, "furniture")
        elif p.kind in ("bath", "washer", "counter", "fridge"):
            old = ad.Drawing("")
            ai.draw_piece(old, p)
            layer = "furniture" if p.kind == "bath" else "0.20"
            for kind, _l, data in old.items:
                if kind == "text":
                    d.text(data[0], data[1], 0.12, "15")
                else:
                    d.items.append((kind, layer, data))
        else:
            continue
        busy.append((p.rect, 1.5))


def _ware(d, p):
    """A toilet with its cistern and an oval bowl; a round basin in its counter."""
    x0, y0, x1, y1 = p.rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    nx, ny = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}.get(p.side, (0, 1))
    back = {"S": y0, "N": y1, "W": x0, "E": x1}.get(p.side, y0)

    def at(along, out):
        return (cx + along, back + ny * out) if ny else (back + nx * out, cy + along)

    def oval(c, a, b_):
        return [at(a * math.cos(t), c + b_ * math.sin(t)) for t in (k * math.pi / 10 for k in range(20))]
    if p.kind == "wc":
        d.poly([at(-0.18, 0), at(0.18, 0), at(0.18, 0.17), at(-0.18, 0.17)], "furniture")
        d.poly(oval(0.43, 0.18, 0.26), "furniture")
        d.poly(oval(0.44, 0.12, 0.18), "furniture")
    else:
        half, deep = (abs(x1 - x0) / 2, abs(y1 - y0)) if ny else (abs(y1 - y0) / 2, abs(x1 - x0))
        d.rect(p.rect, "furniture")
        d.poly(oval(deep * 0.52, half * 0.72, deep * 0.36), "furniture")
        d.circle(at(0, deep * 0.45), 0.02, "furniture")


def stairs_plan(d, b, level, busy):
    """Numbered steps, the way up, and M1 (17X17.29/30). On the lowest floor only the first steps are cut solid, the rest is above: dashed."""
    s = b.stair_here(level)
    if not s:
        return
    x0, y0, x1, y1 = _room_box({"rect": b.stairs})
    P = (lambda r, l: (l, r)) if s["along_y"] else (lambda r, l: (r, l))
    first = not b.goes_down(level)
    n, walk = 0, []
    CUT = 5
    for start, way, l0, l1, _z, count, going in s["flights"]:
        for k in range(count):
            n += 1
            r = start + way * k * going
            solid = not first or n <= CUT
            if solid:
                d.line(P(r, l0), P(r, l1), "MERDİVEN")
                d.ltline(P(r + way * 0.03, l0), P(r + way * 0.03, l1))
            else:
                d.ltline(P(r, l0), P(r, l1))
            if going > 0.2:
                d.text(P(r + way * going * 0.5, l0 + (l1 - l0) * 0.16), n, min(st.STEP, going * 0.55), "02", font="style1")
        end = start + way * count * going
        (d.line if not first else d.ltline)(P(end, l0), P(end, l1), "MERDİVEN" if not first else "OLÇÜ")
        for l in (l0, l1):
            near = start + way * min(count, CUT) * going if first and n - count < CUT else start
            if first:
                d.line(P(start, l), P(near, l), "MERDİVEN")
                d.ltline(P(near, l), P(end, l))
            else:
                d.line(P(start, l), P(end, l), "MERDİVEN")
        mid = (l0 + l1) / 2
        walk += [(start + way * 0.1, mid), (end - way * 0.05, mid)]
    start, way, l0, l1, _z, count, going = s["flights"][0]
    if first and count > CUT:                                    # the break line
        r = start + way * (CUT - 0.4) * going
        for k in (0.0, 0.07):
            d.line(P(r - way * 0.25 + way * k, l0), P(r + way * 0.3 + way * k, l1), "MERDİVEN")
    if len(walk) == 4:
        r = sum(s["landings"][0][:2]) / 2
        walk = walk[:2] + [(r, walk[1][1]), (r, walk[2][1])] + walk[2:]
    pts = [P(*w) for w in walk]
    for p, q in zip(pts, pts[1:]):
        (d.ltline if first else d.line)(p, q, "OLÇÜ" if first else "0.20")
    p, q = pts[-2], pts[-1]
    a = math.atan2(q[1] - p[1], q[0] - p[0])
    for t in (2.7, -2.7):
        d.line(q, (q[0] + 0.16 * math.cos(a + t), q[1] + 0.16 * math.sin(a + t)), "0.20")
    d.circle(pts[0], 0.04, "0.20")
    busy.append(((x0, y0, x1, y1), 2.5))
    words = stair_formula(b, s)
    rot = 90.0 if s["along_y"] else 0.0
    l0, l1, r0, r1 = (x0, x1, y0, y1) if s["along_y"] else (y0, y1, x0, x1)
    half = len(words) * 0.12 * 0.62 / 2
    spots = [((r0 + r1) / 2, l0 - 0.13), ((r0 + r1) / 2, l1 + 0.13), ((r0 + r1) / 2, (l0 + l1) / 2)]
    rooms = [_room_box(r) for r in b.levels[level].rooms]
    for r, l in spots:
        c = P(r, l)
        ends = [P(r - half, l), P(r + half, l)]
        if any(q[0] + 0.2 < p_[0] < q[2] - 0.2 and q[1] + 0.2 < p_[1] < q[3] - 0.2 for q in rooms for p_ in [c]) and \
                all(any(q[0] < e[0] < q[2] and q[1] < e[1] < q[3] for q in rooms) for e in ends):
            break
    d.text(c, words, 0.12, "yazı", rot=rot, font="style1")
    if not first and s["landings"]:
        r0, r1, l0, l1, z = s["landings"][0]
        level_mark(d, P(*((r0 + r1) / 2, (l0 + l1) / 2)), b.levels[level].z - b.ts - s["steps"] * s["riser"] + z)


def stair_formula(b, s=None):
    s = s or b.stair()
    going = s["flights"][0][6]
    riser = f"{s['riser'] * 100:.2f}".rstrip("0").rstrip(".")
    return f"M1 ({s['steps']}X{riser}/{st.cm(going)})"


def label(d, box, name, m2, z, busy, small=False):
    """Name, area and level where nothing else is written, as near the middle as that allows."""
    x0, y0, x1, y1 = box
    words = name.split()
    best = None
    for h in (0.20, 0.17, 0.14, 0.11):
        ways = [[name]]
        if len(words) > 1:
            k = min(range(1, len(words)), key=lambda k: max(len(" ".join(words[:k])), len(" ".join(words[k:]))))
            ways.append([" ".join(words[:k]), " ".join(words[k:])])
        for lines in ways:
            for with_level in ((True, False) if z is not None else (False,)):
                w = max(max(len(s) for s in lines) * h * WIDE, 0.95 if with_level else 0.8)
                t = len(lines) * h * 1.35 + 0.2 + (0.42 if with_level else 0)
                if (w > x1 - x0 - 0.1 or t > y1 - y0 - 0.1) and h > 0.11:
                    continue
                for i in range(-8, 9):
                    for j in range(-8, 9):
                        cx = (x0 + x1) / 2 + i / 8 * max(0.0, (x1 - x0 - w) / 2 - 0.05)
                        cy = (y0 + y1) / 2 + j / 8 * max(0.0, (y1 - y0 - t) / 2 - 0.05)
                        me = (cx - w / 2, cy - t / 2, cx + w / 2, cy + t / 2)
                        cost = 0.04 * math.hypot(i, j) + (0.20 - h) * 5 + 0.1 * (len(lines) - 1) + (0 if with_level or z is None else 0.5)
                        for o, weight in busy:
                            ox, oy = min(me[2], o[2]) - max(me[0], o[0]), min(me[3], o[3]) - max(me[1], o[1])
                            if ox > 0 and oy > 0:
                                cost += weight * (0.5 + 2 * ox * oy)
                        if best is None or cost < best[0] - 1e-9:
                            best = (cost, cx, cy + t / 2, h, lines, with_level, me)
        if best and best[0] < 0.7:
            break
    _c, cx, top, h, lines, with_level, me = best
    for s in lines:
        d.text((cx, top - h * 0.6), s, h, "002" if small else "kap-penc")
        top -= h * 1.35
    d.text((cx, top - 0.09), st.area(m2), min(st.AREA, h), "kap-penc")
    if with_level:
        level_mark(d, (cx - 0.28, top - 0.43), z)
    busy.append((me, 3.0))


def _open_floors(d, b, level, busy):
    """Balconies and terraces of this floor: tiles, name, area, level."""
    z = b.levels[level].z - b.ts
    for rect in ad._balcony_rects(b, level):
        x0, y0 = min(p[0] for p in rect), min(p[1] for p in rect)
        x1, y1 = max(p[0] for p in rect), max(p[1] for p in rect)
        d.poly(rect, "0.20")
        d.poly(ad._shrink(rect, 0.05), "0.20")
        d.hatch(rect)
        covered = level + 1 < b.floors and any(_same_place(rect, r) for r in ad._balcony_rects(b, level + 1))
        label(d, (x0, y0, x1, y1), "ÜSTÜ KAPALI BALKON" if covered else "BALKON", abs(area2(rect)) / 2, z, busy, small=True)
    for k, below, here in b.terraces():
        if k != level:
            continue
        for lv, p, q in b.terrace_edges():                         # the parapet, on the open edges only
            if lv == k:
                n = (p[1] - q[1], q[0] - p[0])
                m = (0.05 if b.glass_rail else st.PARAPET_T) / (math.hypot(*n) or 1)
                mid = ((p[0] + q[0]) / 2 + n[0] * m, (p[1] + q[1]) / 2 + n[1] * m)
                m = m if inside(below, mid) else -m
                d.line(p, q, "030")
                d.line((p[0] + n[0] * m, p[1] + n[1] * m), (q[0] + n[0] * m, q[1] + n[1] * m), "030")
        c = ad._open_middle(below, here)
        if c:
            label(d, (c[0] - 0.9, c[1] - 0.6, c[0] + 0.9, c[1] + 0.6), "TERAS", b.terrace_area(k), z, busy, small=True)


def _same_place(a, b_):
    return all(math.dist(p, q) < 0.3 for p, q in zip(a, b_))


def floor_name(b, level):
    if b.below:
        return "BODRUM KAT"
    if level == 0:
        return "ZEMİN KAT"
    if b.floors > 2 and level == 1 and all(ad._same_floor(b, 1, k) for k in range(1, b.floors)):
        return "NORMAL KAT"
    return f"{level}. KAT"


def floor_plan(b, level, grid=None, table=None):
    grid, table = grid or Grid(b), table or codes(b)
    if b.below:
        grid = grid.within(b)
    f = b.levels[level]
    name = floor_name(b, level) + " PLANI"
    d = Drawing(name)
    z = f.z - b.ts
    inner = inset(f.poly, b.t)
    for r in f.rooms:                                             # tiles first: everything else is drawn over them
        if WET.search(str(r.get("name", ""))):
            x0, y0, x1, y1 = _room_box(r)
            g = b.ti / 2
            box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            box = [(min(max(x, x0 + g), x1 - g), min(max(y, y0 + g), y1 - g)) for x, y in box]
            if all(inside(inset(f.poly, b.t - 0.08), p) for p in box):
                d.hatch(box)
    busy = [(q, 2.5) for q in grid.on(level)]
    fixtures(d, b, level, busy)
    if b.stairs:
        stairs_plan(d, b, level, busy)
    shafts(d, b, level, busy)
    draw_walls(d, b, level, grid)
    for w in f.walls:
        for o in w.openings:
            spot = draw_opening(d, w, o, table)
            if spot:
                busy.append((spot, 2.0))
    busy += [(box, 1.6) for box, _w in ad._in_the_way(b, level)]
    for p, q in ad.section_lines(b).values():
        busy.append(((min(p[0], q[0]) - 0.05, min(p[1], q[1]) - 0.05, max(p[0], q[0]) + 0.05, max(p[1], q[1]) + 0.05), 0.8))
    inner_chains(d, f, busy)
    for r in f.rooms:
        x0, y0, x1, y1 = _room_box(r)
        if ad.SHAFT.search(str(r.get("name", ""))):
            continue
        label(d, (x0 + b.ti / 2, y0 + b.ti / 2, x1 - b.ti / 2, y1 - b.ti / 2), upper(r.get("name", "")), net_area(r, b, level), z, busy)
    _open_floors(d, b, level, busy)
    seen_.plan(d, b, level)
    if level:                                                      # what is seen of the floor below, thin, with its own level
        for rect in ad._balcony_rects(b, level - 1):
            if not any(_same_place(rect, r) for r in ad._balcony_rects(b, level)):
                d.poly(rect, "TARAMA")
    else:
        door = next(((w, o) for w in f.walls for o in w.openings if o.kind == "entrance"), None)
        if door:
            w, o = door
            p = w.point(o.u + o.width / 2 + 0.75, ad._out_sign(w) * (w.t / 2 + 0.45))
            level_mark(d, p, st.GROUND)
    reach = outer_chains(d, b, f, grid)
    cut_lines(d, b, reach)
    gross = b.gross(level)
    counts = "--" if b.below else f"{gross:.2f} M2"                  # whether a basement counts is the plan note's to say
    title(d, (b.x0 + b.x1) / 2, b.y0 - reach["front"] - 2.4, name, under=(f"İNŞAAT ALAN: {gross:.2f} M2", f"İMAR ALAN: {counts}"))
    d.areas = (f"{gross:.2f}m²", "--" if b.below else f"{gross:.2f}m²")
    d.finishes = _finish_rows(b, level)
    return d


def _finish_rows(b, level):
    """[(room, wet)] once per name, the stair and the balcony with them."""
    names = {}
    for r in b.levels[level].rooms:
        if ad.SHAFT.search(str(r.get("name", ""))):
            continue
        n = re.sub(r"\s*\d+$", "", upper(r.get("name", ""))).strip()
        names.setdefault(n, bool(WET.search(n)))
    if b.stair_here(level):
        names.setdefault("MERDİVEN", False)
    if ad._balcony_rects(b, level):
        names.setdefault("BALKON", False)
    return tuple(names.items())


# ── roof plan ────────────────────────────────────────────────────────────────
def roof_plan(b, grid=None):
    grid = grid or Grid(b)
    d = Drawing("ÇATI PLANI")
    top = b.polys[-1]
    f = b.levels[-1]
    z = b.top - b.ts
    xs, ys = [p[0] for p in top], [p[1] for p in top]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    if b.roof_type == "flat":
        d.poly(top, "030")
        roof = inset(top, st.PARAPET_T)
        d.poly(roof, "030")
        rx, ry = [p[0] for p in roof], [p[1] for p in roof]
        c = ad._open_middle(roof, [(9e5, 9e5), (9e5 + 1, 9e5), (9e5, 9e5 + 1)]) or (cx, cy)
        busy = []
        label(d, (c[0] - 1.2, c[1] - 0.8, c[0] + 1.2, c[1] + 0.8), "TERAS", abs(area2(roof)) / 2, z, busy)
        wide = b.W >= b.D
        for s in (-1, 1):                                          # two falls, each to its own outlet
            a = (cx + s * b.W * 0.22, cy + b.D * 0.2) if wide else (cx + b.W * 0.2, cy + s * b.D * 0.22)
            e = (a[0] + s * 0.95, a[1]) if wide else (a[0], a[1] + s * 0.95)
            if inside(roof, a) and inside(roof, e):
                d.line(a, e, "yazı")
                t = math.atan2(e[1] - a[1], e[0] - a[0])
                for k in (2.75, -2.75):
                    d.line(e, (e[0] + 0.2 * math.cos(t + k), e[1] + 0.2 * math.sin(t + k)), "yazı")
                d.text(((a[0] + e[0]) / 2 + (0 if wide else 0.35), (a[1] + e[1]) / 2 + (0.25 if wide else 0)), "meyil 1%", 0.30, "yazı", rot=0 if wide else 90)
        corners = sorted(roof, key=lambda p: (-abs(p[0] - cx) - abs(p[1] - cy)))
        for x, y in corners[:2]:
            q = (x + (0.35 if x < cx else -0.35), y + (0.35 if y < cy else -0.35))
            d.rect((q[0] - 0.08, q[1] - 0.08, q[0] + 0.08, q[1] + 0.08), "SOZGEÇ")
            d.circle(q, 0.06, "SOZGEÇ")
            d.text((q[0], q[1] - 0.17), "süzgeç", 0.09, "02")
            d.text((q[0], q[1] - 0.31), "3'' ysb", 0.10, "02", font="style1")
        level_mark(d, (min(xs) + 0.12, cy + 0.6), z + 1.02)
        level_mark(d, (cx + 0.6, max(ys) - 0.12), z + 1.02)
        inner = [(min(rx), max(rx)), (min(ry), max(ry))]
        for flat, (lo, hi), a, e in ((True, inner[0], min(xs), max(xs)), (False, inner[1], min(ys), max(ys))):
            v = (min(ys) + (max(ys) - min(ys)) * 0.3) if flat else (min(xs) + (max(xs) - min(xs)) * 0.3)
            for at, row in ((v, {a, lo, hi, e}), (v + st.INNER_GAP, {a, e})):
                d.chain(row, at, at, flat, "ICOLCU")
    else:
        for p, q in zip(top, top[1:] + top[:1]):
            d.ltline(p, q)
        d.poly(b.eave, "030")
        for a, e, kind in b.roof_lines():
            d.line(a, e, "030" if kind == "ridge" else "03")
        slope = math.tan(math.radians(b.pitch)) * 100
        d.text((cx, cy + 0.35), f"{ad.ROOF_TR.get(b.roof_type, 'BEŞİK')} ÇATI", 0.20, "kap-penc")
        d.text((cx, cy - 0.35), f"meyil {slope:.0f}%", 0.30, "yazı")
        level_mark(d, (cx - 1.6, cy + 0.3), b.ridge_height() - b.ts)
        level_mark(d, (min(p[0] for p in b.eave) + 0.35, min(p[1] for p in b.eave) + 0.35), z)
    for _k, below, _here in b.terraces():
        d.poly(below, "TARAMA")
    seen_.roof(d, b)
    reach = outer_chains(d, b, f, grid, openings=False)
    cut_lines(d, b, reach)
    title(d, (b.x0 + b.x1) / 2, b.y0 - reach["front"] - 2.4, "ÇATI PLANI")
    d.areas = ("-", "-")
    d.finishes = (("TERAS", False),) if b.roof_type == "flat" else (("ÇATI", False),)
    return d


# ── sections ─────────────────────────────────────────────────────────────────
def build_up(d, x, z, rows, layer="002"):
    """What a floor is made of, written one under the other on a line that leaves the slab."""
    step = 0.2
    low = z - 0.12 - step * len(rows)
    d.line((x, z + 0.05), (x, low + 0.06), layer)
    for k, s in enumerate(rows, 1):
        y = z - 0.06 - step * k
        d.line((x, y), (x + 0.18, y), layer)
        d.text((x + 0.22, y), s, st.NOTE * 0.92, layer, "left")


def _top_axes(d, marks, top, low=-0.75):
    for h, s in marks:
        d.ltline((h, low), (h, top), "AXIS2", "ACAD_ISO04W100")
        balloon(d, (h, top + st.AXIS_R), s)


def _joinery(d, h0, z0, h1, z1, op, layer="002", handle=True):
    """A window or a door seen from the front: casing, leaves, how it opens."""
    c = 0.05
    d.rect((h0, z0, h1, z1), layer)
    if op.leaf == "lift":
        d.rect((h0 + c, z0, h1 - c, z1 - c), layer)
        d.line(((h0 + h1) / 2, z0), ((h0 + h1) / 2, z1 - c), layer)
        return
    if op.kind == "garage":
        n = max(3, round((z1 - z0) / 0.48))
        for i in range(1, n):
            d.line((h0 + c, z0 + (z1 - z0 - c) * i / n), (h1 - c, z0 + (z1 - z0 - c) * i / n), layer)
        d.poly([(h0 + c, z0), (h0 + c, z1 - c), (h1 - c, z1 - c), (h1 - c, z0)], layer, closed=False)
        return
    low = z0 if op.kind != "window" or op.bottom < 0.05 else z0 + c
    d.poly([(h0 + c, low), (h0 + c, z1 - c), (h1 - c, z1 - c), (h1 - c, low)], layer, closed=low > z0)
    w, h = h1 - h0, z1 - z0
    if w < 0.25:
        return
    if op.kind == "window" or op.kind == "balcony" and w >= 1.2:
        if w >= 1.2:
            m = (h0 + h1) / 2
            for a, e, s in ((h0 + c, m, 1), (m, h1 - c, -1)):
                d.rect((a + 0.03, low + 0.03, e - 0.03, z1 - c - 0.03), layer)
                y, x = (low + z1) / 2, (a + e) / 2                  # which way it slides
                d.line((x - 0.12, y), (x + 0.12, y), layer)
                d.line((x + s * 0.12, y), (x + s * 0.04, y + 0.04), layer)
                glass = (a + (e - a) * 0.35, low + (z1 - low) * 0.72)
                for k in (0.0, 0.05):
                    d.line((glass[0] + k, glass[1]), (glass[0] + 0.14 + k, glass[1] + 0.14), "0.20")
        else:
            d.rect((h0 + 2 * c, low + c, h1 - 2 * c, z1 - 2 * c), layer)
            top = ((h0 + h1) / 2, z1 - c)                          # hinged at the bottom, opens at the top
            for x in (h0 + c, h1 - c):
                d.ltline((x, low), top)
        if op.kind == "window" and op.bottom > 0.05:
            d.rect((h0 - 0.05, z0 - 0.05, h1 + 0.05, z0), layer)
    else:
        leaves = [(h0 + c, h1 - c)] if w < 1.3 else [(h0 + c, (h0 + h1) / 2), ((h0 + h1) / 2, h1 - c)]
        for k, (a, e) in enumerate(leaves):
            d.rect((a, z0, e, z1 - c), layer)
            hinge, free = (a, e) if k == 0 else (e, a)
            mid = z0 + min(1.0, h / 2)
            d.ltline((hinge, z1 - c), (free, mid))
            d.ltline((free, mid), (hinge, z0))
            if handle:
                d.circle((free + (0.09 if free < hinge else -0.09), mid), 0.03, layer)


def _cut_rooms(b, f, c, along_x):
    k = 1 if along_x else 0
    out = []
    for r in f.rooms:
        q = _room_box(r)
        if q[k] < c < q[k + 2]:
            out.append((r, q[1 - k], q[3 - k], q[k + 2] if along_x else q[k]))          # name, from, to, the wall looked at
    return sorted(out, key=lambda t: t[1])


def section(b, letter, grid=None):
    grid = grid or Grid(b)
    along_x = letter == "A"
    line = ad.section_lines(b)[letter]
    c = line[0][1] if along_x else line[0][0]
    d = Drawing(f"{letter}-{letter} KESİTİ")
    Z = lambda z: z - b.ts                                         # ±0.00 is the ground floor's finished floor
    k = 0 if along_x else 1
    spans = [iv for level in range(b.floors + 1) for iv in scan(b.slab_poly(level), c, along_x)]
    lo, hi = (min(a for a, _ in spans), max(e for _, e in spans)) if spans else ((b.x0, b.x1) if along_x else (b.y0, b.y1))
    s = b.stair()
    well = None
    if s and (b.floors > 1 or b.cellar):
        q = _room_box({"rect": b.stairs})
        if q[1 - k] <= c <= q[3 - k]:
            well = (q[k], q[k + 2])
    top_z = Z(b.top) + 1.02 if b.roof_type == "flat" else b.ridge_height() - b.ts
    # the ground: line, hardcore and compacted earth
    d.line((lo - 3.4, st.GROUND), (lo, st.GROUND), "06")
    d.line((hi, st.GROUND), (hi + 3.4, st.GROUND), "06")
    walls, slabs, concrete, heads = [], [], [], set()
    deep = Z(b.cellar.base + b.ts) if b.cellar else 0.0              # the lowest floor one stands on
    if b.cellar:
        for a, e in scan(b.cellar.polys[0], c, along_x):
            d.rect((a - 0.10, deep - 0.55, e + 0.10, deep - 0.45), "duvar")                # lean concrete under the raft
            slabs.append((a, deep - 0.45, e, deep - 0.05))
            d.line((a, deep), (e, deep), "duvar")
            for i in range(max(2, int((e - a) / 0.22))):
                d.circle((a + 0.11 + i * 0.22, deep - 0.63), 0.06, "TARAMA")
    lift = b.lift()
    pit = lift and lift["box"][1 - k] < c < lift["box"][3 - k] and (lift["box"][k], lift["box"][k + 2])
    for level in range(b.floors + 1):
        z1 = Z(level * b.fh + b.ts)
        for a, e in scan(b.slab_poly(level), c, along_x):
            pieces = [(a, e)]
            for hole in b.slab_holes(level):
                if hole[1 - k] < c < hole[3 - k]:
                    pieces = [q for p_, q_ in pieces for q in ((p_, min(q_, hole[k])), (max(p_, hole[k + 2]), q_)) if q[1] - q[0] > 1e-3]
            if level == 0 and b.cellar:                            # a real slab over the basement, on the ground beside it
                over = scan(b.cellar.polys[0], c, along_x)
                slabs += [(max(p, g), z1 - b.ts, min(q, h), z1) for p, q in pieces for g, h in over if min(q, h) - max(p, g) > 1e-3]
                for g, h in over:
                    pieces = [q for p_, q_ in pieces for q in ((p_, min(q_, g)), (max(p_, h), q_)) if q[1] - q[0] > 1e-3]
            for p, q in pieces:
                if level == 0:                                     # 10 cm lean concrete, 15 cm hardcore
                    d.line((p, 0.0), (q, 0.0), "duvar")
                    d.line((p, -0.10), (q, -0.10), "duvar")
                    d.line((p, -0.25), (q, -0.25), "TARAMA")
                    n = max(2, int((q - p) / 0.22))
                    for i in range(n):
                        x = p + (q - p) * (i + 0.5) / n
                        d.circle((x, -0.175), 0.06, "TARAMA")
                    for i in range(int((q - p) / 0.9)):
                        x = p + 0.5 + i * 0.9
                        for g in range(3):
                            d.line((x + g * 0.08, -0.29), (x + g * 0.08 - 0.14, -0.43), "TARAMA")
                else:
                    slabs.append((p, z1 - b.ts, q, z1))
    for bb, f in b.all_levels():
        z0, z1 = Z(f.z), Z(f.z + bb.wall_h)
        for w in f.walls:
            va, vb = (w.a[1], w.b[1]) if along_x else (w.a[0], w.b[0])
            if (va - c) * (vb - c) > 0 or abs(va - vb) < 1e-6:
                continue
            t = (c - va) / (vb - va)
            pos = (w.a[0] + (w.b[0] - w.a[0]) * t) if along_x else (w.a[1] + (w.b[1] - w.a[1]) * t)
            half = w.t / 2 / (abs(w.dir[1] if along_x else w.dir[0]) or 1e-6)
            h0, h1 = pos - half, pos + half
            u = w.u_of((w.a[0] + (w.b[0] - w.a[0]) * t, w.a[1] + (w.b[1] - w.a[1]) * t))
            hole = next((o for o in w.openings if abs(o.u - u) <= o.width / 2), None)
            head = z1
            if hole:
                hb, head = z0 + hole.bottom, min(z1, z0 + hole.bottom + hole.height)
                if hb > z0 + EPS:
                    walls.append((h0, z0, h1, hb))
                if hole.leaf != "none":
                    mid = h0 + (h1 - h0) * (0.35 if h0 - lo < 0.3 else 0.65)
                    for x in (mid - 0.03, mid + 0.03):
                        d.line((x, hb), (x, head), "0.20")
                    d.line((h0, hb), (h1, hb), "0.20")
                    d.line((h0, head), (h1, head), "0.20")
                if w.side and not bb.below:
                    heads |= {hb, head}
                if head < z1 - EPS:
                    walls.append((h0, head, h1, z1))
            else:
                walls.append((h0, z0, h1, z1))
            if bb.below:                                            # a retaining wall is concrete all the way
                if w.side:
                    concrete += [(h0, p, h1, q) for p, q in (((z0, z0 + hole.bottom), (head, z1)) if hole else ((z0, z1),)) if q - p > EPS]
                continue
            if w.t >= 0.2:                                          # the beam under the slab, 50 cm with it
                low = max(head, z1 - max(0.5 - b.ts, 0.2)) if hole else z1 - max(0.5 - b.ts, 0.2)
                if z1 - low > 0.05:
                    concrete.append((h0, low, h1, z1))
            if f.level == 0 and not (b.cellar and inside(inset(b.cellar.polys[0], -0.05), (pos, c) if along_x else (c, pos))):                                        # its foundation, down to the sheet's break
                walls.append((h0, -0.75, h1, z0))
                concrete.append((h0, -0.75, h1, z0))
    if b.roof_type == "flat":
        for a, e in scan(b.polys[-1], c, along_x):
            for p in (a, e - st.PARAPET_T):
                walls.append((p, Z(b.top), p + st.PARAPET_T, Z(b.top) + 1.02))
            d.line((a + st.PARAPET_T, Z(b.top) + 0.05), (e - st.PARAPET_T, Z(b.top) + 0.05), "002")
            d.text(((a + e) / 2, Z(b.top) + 0.35), "meyil 1%", 0.2, "yazı")
    else:
        run, N, o = [], 200, b.overhang
        for i in range(N + 2):
            h = lo - o - 0.2 + (hi - lo + 2 * o + 0.4) * i / N
            z = b.roof_z(h, c) if along_x else b.roof_z(c, h)
            if z is not None:
                run.append((h, Z(z)))
            elif len(run) > 1:
                d.poly(run + [(x, y - 0.15) for x, y in reversed(run)], "030")
                run = []
    more, spread = seen_.section(d, b, c, along_x, Z)
    for (x0, y0, x1, y1), w, op in b.wells():                       # a light well the line cuts, or one it looks at
        a, e = (x0, x1) if along_x else (y0, y1)
        if not (y0 < c < y1 if along_x else x0 < c < x1):
            continue
        if abs(w.outward[k]) < 0.5:
            continue
        s_ = 1 if w.outward[k] > 0 else -1
        near, far = (a, e) if s_ > 0 else (e, a)
        bottom = deep + op.bottom - 0.3
        d.items = seen_.hide(d.items, (min(near, far), st.GROUND - 0.1, max(near, far), st.GROUND + 0.1))
        wall = (min(far, far + s_ * 0.15), bottom - 0.12, max(far, far + s_ * 0.15), 0.12 - b.ts + 0.05)
        floor = (min(near, far), bottom - 0.12, max(near, far), bottom)
        walls += [wall, floor]
        concrete += [wall, floor]
        d.line((min(near, far), 0.0), (max(near, far), 0.0), "0.20")
        d.text(((near + far) / 2, 0.14), "kuranglez, ızgaralı", 0.09, "15")
        spread = [*spread, near, far + s_ * 0.15]
    if pit:
        a, e, z = *pit, Z(lift["low"]) - lift["pit"]
        d.items = seen_.hide(d.items, (a, z, e, Z(lift["low"]) + 0.02))
        slabs = [q for x0, y0, x1, y1 in slabs for q in (((x0, y0, a, y1), (e, y0, x1, y1)) if x0 < a and x1 > e and y1 <= Z(lift["low"]) + 0.01 else ((x0, y0, x1, y1),))]
        cup = [(a - 0.2, z - 0.3, e + 0.2, z), (a - 0.2, z, a, Z(lift["low"])), (e, z, e + 0.2, Z(lift["low"]))]
        walls += cup
        concrete += cup
        car = (a + 0.2, Z(lift["low"]) + 0.02, e - 0.2, Z(lift["low"]) + 2.2)
        d.rect(car, "0.20")
        d.line((car[0], car[1]), (car[2], car[3]), "0.20")
        d.line((car[0], car[3]), (car[2], car[1]), "0.20")
        d.text(((a + e) / 2, z + lift["pit"] / 2 if lift["pit"] > 0.5 else z - 0.45), f"kuyu dibi {st.cm(lift['pit'])} cm", 0.10, "02")
    for level, p, q in b.rails:                                      # the gallery's railing, cut or seen
        z = Z(level * b.fh + b.ts)
        flat = abs(p[1] - q[1]) < 1e-6
        if flat == along_x:
            if (p[1] if along_x else p[0]) * (1 if along_x else -1) > c * (1 if along_x else -1) - 1e-6:
                a, e = sorted((p[0], q[0]) if along_x else (p[1], q[1]))
                d.rect((a, z, e, z + 1.0), "0.20")
                d.line((a, z + 0.95), (e, z + 0.95), "0.20")
                d.text(((a + e) / 2, z + 0.6), "cam korkuluk", 0.10, "15")
        elif min(p[1 - k], q[1 - k]) < c < max(p[1 - k], q[1 - k]):
            d.rect((p[k] - 0.02, z, p[k] + 0.02, z + 1.0), "0.20")
    for level, below, here in b.terraces():
        z = Z(level * b.fh + b.ts)
        for a, e in scan(below, c, along_x):
            for p in (a, e - st.PARAPET_T):
                m = p + st.PARAPET_T / 2
                if not inside(here, (m, c) if along_x else (c, m)):
                    if b.glass_rail:
                        x = p + 0.03 if p == a else p + st.PARAPET_T - 0.05
                        d.rect((x, z, x + 0.02, z + 1.0), "0.20")
                        continue
                    walls.append((p, z, p + st.PARAPET_T, z + 1.0))
    for p, q in outline(walls + slabs):
        d.line(p, q, "duvar")
    for x0, y0, x1, y1 in slabs + concrete:
        d.hatch([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "020", "ANSI33", 2.0)
    for x0, y0, x1, y1 in concrete:
        d.line((x0, y0), (x1, y0), "020")
    # the far wall of each room: its doors and windows, tiles in the wet ones, the name
    named = []
    for bb, f in b.all_levels():
        z0, z1 = Z(f.z), Z(f.z + bb.wall_h)
        for r, a, e, far in _cut_rooms(b, f, c, along_x):
            seen = []
            for w in f.walls:
                if (level_wall(w) if along_x else upright(w)) and abs((w.a[1] if along_x else w.a[0]) - far) < 0.2:
                    for op in w.openings:
                        h0, h1 = sorted(w.point(op.u + i * op.width / 2)[k] for i in (-1, 1))
                        if h0 >= a - 0.05 and h1 <= e + 0.05 and op.leaf != "none":
                            seen.append((h0, h1, op))
            in_well = ad.SHAFT.search(str(r.get("name", ""))) or well and meets((a, 0, e, 1), (well[0], 0, well[1], 1))
            if not in_well:
                for h0, h1, op in seen:
                    _joinery(d, h0, z0 + op.bottom, h1, z0 + op.bottom + op.height, op, "0.20")
            if WET.search(str(r.get("name", ""))):
                cuts = sorted((h0 - 0.02, h1 + 0.02) for h0, h1, _o in seen)
                g, cur = b.ti / 2, a + b.ti / 2
                for p, q in cuts + [(e - g, e)]:
                    if p - cur > 0.15:
                        d.hatch([(cur, z0), (p, z0), (p, min(z1, z0 + 2.30)), (cur, min(z1, z0 + 2.30))])
                    cur = max(cur, q)
            named.append((f, r, a, e, seen, in_well, bb.wall_h))
    if well:
        _stairs_cut(d, b, s, c, along_x, Z)
    # heights inside: storeys, and door / window heights, beside each other
    free = [n for n in named if not n[5] and n[3] - n[2] > 1.4]
    columns = [free[0], free[-1]] if free else []
    placed = []
    for f, _r, a, e, seen, _w, _h in columns:
        x = a + min(0.55, (e - a) * 0.2)
        if any(abs(x - p) < 1.0 for p in placed):
            continue
        placed.append(x)
        rough, fine = {0.0}, {0.0}
        for bb, g in b.all_levels():
            rough |= {Z(g.z), Z(g.z + bb.wall_h)}
            row = next((n for n in named if n[0] is g and n[2] < x < n[3]), None)
            fine |= {Z(g.z), Z(g.z + bb.wall_h)}
            if row and row[4]:
                op = min(row[4], key=lambda t: abs((t[0] + t[1]) / 2 - x))[2]
                fine |= {Z(g.z) + op.bottom, Z(g.z) + op.bottom + op.height}
        rough.add(Z(b.top))
        fine.add(Z(b.top))
        d.chain(rough, x, x, False, "ICOLCU")
        d.chain(fine, x + st.INNER_GAP, x + st.INNER_GAP, False, "ICOLCU")
    for f, r, a, e, seen, in_well, wh in named:
        name = upper(r.get("name", ""))
        h = min(st.ROOM, max(0.1, (e - a - 0.2) / max(1, len(name)) / WIDE))
        x = (a + e) / 2 + (0.35 if any(a < p < e for p in placed) and e - a > 2.5 else 0)
        d.text((x, Z(f.z) + wh * (0.88 if in_well else 0.62)), name, h, "002")
    wide = [n for n in named if not n[5] and n[3] - n[2] > 2.2] or named[:1]
    said = set()
    for f, _r, a, e, _s, _w, wh in wide:
        x = a + (e - a) * 0.62
        if e - x < 1.4:
            x = max(a + 0.9, e - 1.6)
        low = b.cellar is not None and f is b.cellar.levels[0]
        if "ground" not in said and (low or not b.cellar):
            build_up(d, x, deep - (0.75 if b.cellar else 0.0), st.BUILD_CELLAR if b.cellar else st.BUILD_GROUND, "002")
            said.add("ground")
        if id(f) not in said:                                       # the slab over this floor
            roof = f.level == b.floors - 1 and not low
            rows = st.BUILD_ROOF if roof else st.BUILD_FLOOR
            build_up(d, x, Z(f.z + wh), [t.format(ts=st.cm(b.ts)) for t in rows], "002")
            said.add(id(f))
    marks = {st.GROUND, 0.0, Z(b.top), top_z} | heads | more
    for bb, f in b.all_levels():
        marks |= {Z(f.z), Z(f.z + bb.wall_h)}
    kots(d, min([lo, *spread]) - 0.35, marks)
    kots(d, max([hi, *spread]) + 0.35, marks, right=True)
    names = list(zip(grid.xs, grid.nx)) if along_x else list(zip(grid.ys, grid.ny))
    _top_axes(d, names, top_z + 0.9, deep - (0.95 if b.cellar else 0.75))
    title(d, (lo + hi) / 2, deep - (3.1 if b.cellar else 1.75) - (lift["pit"] if pit else 0), f"{letter}-{letter} KESİTİ")
    return d


def _stairs_cut(d, b, s, c, along_x, Z):
    """The flight the section cuts hatched, the one behind it as a line; numbers, handrail 90 cm, the landing's level."""
    side_on = s["along_y"] != along_x
    runs = [(s, Z(level * b.fh + b.ts)) for level in range(b.floors - 1)]
    if b.cellar:
        runs.insert(0, (b.cellar.stair(), Z(b.cellar.levels[0].z)))
    for s, zb in runs:
        n = 0
        for start, way, l0, l1, zf, count, going in s["flights"]:
            z0 = zb + zf
            if not side_on:                                        # across the flight: its risers one above the other
                a, e = sorted((l0, l1))
                for k in range(count + 1):
                    d.line((a, z0 + k * s["riser"]), (e, z0 + k * s["riser"]), "MERDİVEN")
                d.line((a, z0), (a, z0 + count * s["riser"]), "MERDİVEN")
                d.line((e, z0), (e, z0 + count * s["riser"]), "MERDİVEN")
                continue
            cut = l0 - 1e-6 <= c <= l1 + 1e-6
            top = [(start, z0)]
            for k in range(count):
                n += 1
                r0, r1, z = start + way * k * going, start + way * (k + 1) * going, z0 + (k + 1) * s["riser"]
                top += [(r0, z), (r1, z)]
                d.text(((r0 + r1) / 2, z + 0.08), n, 0.10, "02", font="style1")
            end = (start + way * count * going, z0 + count * s["riser"])
            under = [(end[0], end[1] - 0.2 - s["riser"] * 0.2), (start + way * 0.25, z0 - 0.02), (start, z0 - 0.02)]
            shape = top + under
            d.poly(shape, "duvar" if cut else "MERDİVEN")
            if cut:
                d.hatch(shape, "020", "ANSI33", 2.0)
            h = st.RAIL
            for up in (h, h - 0.05):
                d.line((start + way * going / 2, z0 + s["riser"] + up), (end[0] - way * going / 2, end[1] + up), "002")
            for k in range(0, count, 2):
                x, z = start + way * (k + 0.5) * going, z0 + (k + 1) * s["riser"]
                d.line((x, z), (x, z + h - 0.05), "002")
            m = (start + way * count * going * 0.5, z0 + count * s["riser"] * 0.5 + s["riser"] + h + 0.16)
            a = math.degrees(math.atan2(count * s["riser"], way * count * going))
            d.text(m, "Alüminyum korkuluk", 0.12, "02", rot=a - 180 if a > 90 else a)
        for r0, r1, l0, l1, zl in s["landings"]:
            a, e = (r0, r1) if side_on else (l0, l1)
            z = zb + zl
            d.rect((a, z - b.ts, e, z), "duvar")
            d.hatch([(a, z - b.ts), (e, z - b.ts), (e, z), (a, z)], "020", "ANSI33", 2.0)
            kot(d, (a + e) / 2, z, st.level(z), line=0.0)


# ── elevations ───────────────────────────────────────────────────────────────
def elevation(b, side, grid=None):
    grid = grid or Grid(b)
    name = {"front": "ÖN", "back": "ARKA", "left": "SOL YAN", "right": "SAĞ YAN"}[side]
    d = Drawing(f"{ad.SIDE_TR[side]} GÖRÜNÜŞ")
    H = {"front": lambda x, y: x, "back": lambda x, y: -x, "left": lambda x, y: -y, "right": lambda x, y: y}[side]
    view = ad.VIEW[side]
    Z = lambda z: z - b.ts
    hs = [H(x, y) for poly in b.polys for x, y in poly]
    lo, hi = min(hs), max(hs)
    flat = b.roof_type == "flat"
    top_z = Z(b.top) + 1.02 if flat else b.ridge_height() - b.ts
    d.line((lo - 3.4, st.GROUND), (hi + 3.4, st.GROUND), "06")
    marks, notes, holes = {st.GROUND, 0.0, top_z, Z(b.top)}, [], []
    for f in b.levels:
        hh = [H(x, y) for x, y in f.poly]
        a, e = min(hh), max(hh)
        z0 = st.GROUND if f.level == 0 else Z(f.level * b.fh)
        z1 = Z((f.level + 1) * b.fh) if f.level < b.floors - 1 else Z(b.top)
        wider = f.level + 1 < b.floors and [H(x, y) for x, y in b.polys[f.level + 1]]
        d.line((a, z0), (a, z1), "duvar")
        d.line((e, z0), (e, z1), "duvar")
        if wider and (abs(min(wider) - a) > 0.05 or abs(max(wider) - e) > 0.05):
            d.line((a, z1 + b.ts), (e, z1 + b.ts), "duvar")
        if f.level:                                                # the slab's place on the facade
            for z in (Z(f.z), Z(f.z - b.ts)):
                for p, q in ((a, a + 0.9), (e - 0.9, e)):
                    d.ltline((p, z), (q, z))
            marks |= {Z(f.z), Z(f.z - b.ts)}
        found = []
        for w in f.walls:
            if not w.side or w.outward is None or w.outward[0] * view[0] + w.outward[1] * view[1] < 0.3:
                continue
            for op in w.openings:
                h0, h1 = sorted(H(*w.point(op.u + i * op.width / 2)) for i in (-1, 1))
                p, q = Z(f.z) + op.bottom, Z(f.z) + op.bottom + op.height
                _joinery(d, h0, p, h1, q, op)
                marks |= {p, q}
                found.append((h0, h1))
                holes.append((h0 - 0.1, p - 0.1, h1 + 0.1, q + 0.1))
                if op.kind == "entrance" and b.ent.get("canopy", True):
                    d.rect((h0 - 0.5, q + 0.06, h1 + 0.5, q + 0.18), "03")
        for rect in ad._balcony_rects(b, f.level):
            out = (rect[2][0] - rect[1][0], rect[2][1] - rect[1][1])
            if out[0] * view[0] + out[1] * view[1] < -0.3 * math.hypot(*out):
                continue
            bh = sorted(H(*p) for p in rect)
            if bh[-1] - bh[0] < 0.2:
                continue
            z = Z(f.z)
            d.rect((bh[0], z - b.ts, bh[-1], z), "03")
            d.rect((bh[0], z, bh[-1], z + 1.0), "002")
            d.line((bh[0], z + 0.95), (bh[-1], z + 0.95), "002")
            if bh[-1] - bh[0] > 1.9:
                d.text(((bh[0] + bh[-1]) / 2, z + 0.62), "Sabit cam", 0.12, "15")
                d.text(((bh[0] + bh[-1]) / 2, z + 1.13), "40x60 alüminyum korkuluk", 0.12, "02", font="style1")
            marks.add(z + 1.0)
            holes.append((bh[0], z - b.ts - 0.05, bh[-1], z + 1.3))
        notes.append((a, e, z0, z1, found))
    marks |= {Z(level * b.fh + b.ts) + 1.0 for level, _below, _here in b.terraces()}        # the railings are drawn with the parts
    if flat:
        hh = [H(x, y) for x, y in b.polys[-1]]
        a, e = min(hh), max(hh)
        d.poly([(a, Z(b.top)), (a, top_z), (e, top_z), (e, Z(b.top))], "030", closed=False)
        for z in (Z(b.top), Z(b.top) - b.ts):
            for p, q in ((a, a + 0.9), (e - 0.9, e)):
                d.ltline((p, z), (q, z))
        marks.add(Z(b.top) - b.ts)
        for x in (a + 0.12, e - 0.12):                              # rainwater pipes
            for k in (-0.04, 0.04):
                d.line((x + k, st.GROUND), (x + k, Z(b.top) - b.ts), "SOZGEÇ")
        d.text((a + 0.5, Z(b.top) - b.ts - 0.25), "3'' ysb", 0.10, "02", font="style1")
        notes.append((a, e, Z(b.top), top_z, []))
    else:
        old = ad.elevation(b, side)
        for kind, layer, data in old.items:
            if layer == "CATI":
                if kind == "poly":
                    pts, closed, fill, wt = data
                    d.poly([(x, Z(y)) for x, y in pts], "030", closed, False, wt)
                elif kind == "line":
                    d.line((data[0][0], Z(data[0][1])), (data[1][0], Z(data[1][1])), "03")
    dressed = seen_.dress(d, b, notes, side, holes)
    more, boxes = seen_.elevation(d, b, H, view, Z)
    marks |= more
    holes += boxes
    outs = [q for q in boxes if q[2] > hi or q[0] < lo]             # what stands beside the building moves the levels out
    lo, hi = min([lo] + [q[0] for q in outs]), max([hi] + [q[2] for q in outs])
    for k, (a, e, z0, z1, _found) in enumerate(notes):              # the facade's material where the wall is free
        text = dressed.get(k, "3 el sıva+dış cephe boyası")
        wide = len(text) * 0.12 * 0.55
        best = None
        for i in range(12):
            for j in (0.5, 0.88, 0.12, 0.7, 0.3):
                x, y = a + wide / 2 + 0.3 + (e - a - wide - 0.6) * i / 11, z0 + (z1 - z0) * j
                box = (x - wide / 2, y - 0.1, x + wide / 2, y + 0.1)
                if e - a > wide + 0.6 and not any(meets(box, h) for h in holes):
                    cost = abs(x - (a + e) / 2)
                    if best is None or cost < best[0]:
                        best = (cost, x, y)
        if best:
            d.text((best[1], best[2]), text, 0.125, "OLCU", font="style1")
    kots(d, lo - 0.35, marks)
    kots(d, hi + 0.35, marks, right=True)
    names = zip(grid.xs, grid.nx) if side in ("front", "back") else zip(grid.ys, grid.ny)
    top_z = max([top_z] + [q[3] for q in boxes])
    _top_axes(d, [(H(v, 0) if side in ("front", "back") else H(0, v), s) for v, s in names], top_z + 0.9)
    if b.cellar:                                                    # under the ground, dashed
        hh = [H(x, y) for x, y in b.cellar.polys[0]]
        z = Z(b.cellar.base + b.ts)
        for p, q in (((min(hh), st.GROUND), (min(hh), z)), ((min(hh), z), (max(hh), z)), ((max(hh), z), (max(hh), st.GROUND))):
            d.ltline(p, q)
        d.text(((min(hh) + max(hh)) / 2, z + 0.25), "BODRUM KAT", 0.14, "yazı")
    title(d, (lo + hi) / 2, -1.55 + (Z(b.cellar.base + b.ts) if b.cellar else 0.0), f"{name} GÖRÜNÜŞ")
    return d


# ── pool ─────────────────────────────────────────────────────────────────────
def pool_box(b):
    pool = b.plan.get("pool")
    if not isinstance(pool, dict) or not pool.get("rect"):
        return None
    try:
        q = _room_box(pool)
        return q, float(pool.get("depth") or 1.4), float(pool.get("deck") or 1.5)
    except (TypeError, ValueError):
        return None


def pool_plans(b):
    """The pool's floor and its terrace with the two sections. No machine room is invented: it is asked for."""
    got = pool_box(b)
    if not got:
        return []
    (x0, y0, x1, y1), depth, deck = got
    t = 0.25
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bottom = 0.20 - depth
    out = []
    for z in (bottom, 0.20):
        up = z > 0
        d = Drawing(f"{st.level(z)} KOTU HAVUZ PLANI")
        d.rect((x0 - t, y0 - t, x1 + t, y1 + t), "duvar")
        d.rect((x0, y0, x1, y1), "duvar")
        terrace = (x0 - t - deck, y0 - t - deck, x1 + t + deck, y1 + t + deck)
        if up:
            for a in ((terrace[0], terrace[1], terrace[2], y0 - t), (terrace[0], y1 + t, terrace[2], terrace[3]),
                      (terrace[0], y0 - t, x0 - t, y1 + t), (x1 + t, y0 - t, terrace[2], y1 + t)):
                d.hatch([(a[0], a[1]), (a[2], a[1]), (a[2], a[3]), (a[0], a[3])])
            d.rect(terrace, "0.20")
            d.rect((x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2), "0.20")       # the overflow channel
            level_mark(d, (terrace[0] + 0.5, terrace[1] + 0.5), 0.20)
        else:
            for a in ((x0 - t, y0 - t, x1 + t, y0), (x0 - t, y1, x1 + t, y1 + t), (x0 - t, y0, x0, y1), (x1, y0, x1 + t, y1)):
                d.hatch([(a[0], a[1]), (a[2], a[1]), (a[2], a[3]), (a[0], a[3])], "020", "ANSI33", 2.0)
            c = [(terrace[0], terrace[1]), (terrace[2], terrace[1]), (terrace[2], terrace[3]), (terrace[0], terrace[3])]
            for p, q in zip(c, c[1:] + c[:1]):
                d.ltline(p, q)
        label(d, (cx - 1.5, cy - 0.7, cx + 1.5, cy + 0.7), "HAVUZ", (x1 - x0) * (y1 - y0), bottom, [])
        for flat, face, row in ((True, terrace[1], (terrace[0], x0 - t, x0, x1, x1 + t, terrace[2])), (False, terrace[0], (terrace[1], y0 - t, y0, y1, y1 + t, terrace[3]))):
            d.chain(row, face, face - 0.7, flat)
            d.chain((row[0], row[-1]), face, face - 0.7 - st.CHAIN_GAP, flat)
        for s, p, q in (("C", (cx + 0.9, terrace[1] - 1.7), (cx + 0.9, terrace[3] + 0.8)), ("D", (terrace[0] - 1.7, cy - 0.9), (terrace[2] + 0.8, cy - 0.9))):
            d.ltline(p, q, "KESİT", "DIVIDEX2")
            for e in (p, q):
                shape = [(e[0], e[1] - .27), (e[0], e[1] + .27), (e[0] - .27, e[1])] if s == "C" else [(e[0] - .27, e[1]), (e[0] + .27, e[1]), (e[0], e[1] + .27)]
                d.poly(shape, "OLCU")
                d.text((e[0] + 0.32, e[1]) if s == "C" else (e[0], e[1] - 0.32), s, st.CUT_LETTER, "OLCU")
        title(d, cx, terrace[1] - 2.7, d.title)
        d.areas = (f"{(x1 - x0) * (y1 - y0):.2f}m²", "--")
        out.append(d)
    for s, lo, hi in (("C", y0, y1), ("D", x0, x1)):
        d = Drawing(f"{s}-{s} KESİTİ")
        shell = [(lo - t, 0.20), (lo - t, bottom - t), (hi + t, bottom - t), (hi + t, 0.20), (hi, 0.20), (hi, bottom), (lo, bottom), (lo, 0.20)]
        d.poly(shell, "duvar")
        d.hatch(shell, "020", "ANSI33", 2.0)
        d.line((lo, 0.10), (hi, 0.10), "0.20")
        for a, e, w in ((lo - t - deck, lo - t, -1), (hi + t, hi + t + deck, 1)):
            d.rect((a, 0.10, e, 0.20), "duvar")
            far = a if w < 0 else e
            d.line((far, st.GROUND), (far + w * 1.6, st.GROUND), "06")
        m = lo + (hi - lo) * 0.25
        d.chain((bottom - t, bottom, 0.20), m, m, False, "ICOLCU")
        build_up(d, lo + (hi - lo) * 0.6, bottom, ("Seramik", "Su yalıtımı", "B/A perde 25 cm", "Grobeton 10 cm", "S. toprak"))
        kots(d, lo - t - deck - 0.2, {0.20, st.GROUND, bottom})
        kots(d, hi + t + deck + 0.2, {0.20, st.GROUND, bottom}, right=True)
        title(d, (lo + hi) / 2, bottom - 2.1, d.title)
        out.append(d)
    return out


# ── site, areas, interiors ───────────────────────────────────────────────────
def adopt(old, keep=lambda kind, layer, data: True):
    """A drawing of FRIDAY's own in the office's layers and its title in the office's words."""
    d = Drawing(old.title, old.scale)
    for kind, layer, data in old.items:
        if not keep(kind, layer, data):
            continue
        new = st.FROM_FRIDAY.get(layer, layer)
        if kind == "text":
            if "ÖLÇEK 1/" in data[1]:
                continue
            d.text(data[0], data[1].replace(" m²", "m2") if re.fullmatch(r"[\d.]+ m²", data[1]) else data[1], *data[2:3], new, *data[3:])
        else:
            d.items.append((kind, new, data))
    return d


def site_plan(b, grid=None):
    old = ad.site_plan(b)
    d = adopt(old)
    grid = grid or Grid(b)
    s = b.site
    bd = s["boundary"]
    cx, cy = sum(p[0] for p in bd) / len(bd), sum(p[1] for p in bd) / len(bd)
    neighbours = b.plan["site"].get("neighbours") if isinstance((b.plan.get("site") or {}).get("neighbours"), (list, tuple)) else []
    for i, p in enumerate(bd):
        q = bd[(i + 1) % len(bd)]
        L = math.dist(p, q) or 1
        n = ((q[1] - p[1]) / L, -(q[0] - p[0]) / L)
        m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        if n[0] * (m[0] - cx) + n[1] * (m[1] - cy) < 0:
            n = (-n[0], -n[1])
        if i not in s["road"]:
            no = f" {neighbours[i]}" if i < len(neighbours) and neighbours[i] else ""
            rot = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
            rot = rot + 180 if rot < -90.01 else rot - 180 if rot > 90.01 else rot
            d.text((m[0] + n[0] * 3.4, m[1] + n[1] * 3.4), f"KOMŞU PARSEL NO :{no}", 0.6, "OLCU", rot=rot)
        d.text((p[0] + (q[0] - p[0]) * 0.2 + n[0] * 0.5, p[1] + (q[1] - p[1]) * 0.2 + n[1] * 0.5), "ARSA SINIRI", 0.35, "OLCU",
               rot=(lambda r: r + 180 if r < -90.01 else r - 180 if r > 90.01 else r)(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))))
    for x, s_ in ((grid.xs[0], grid.nx[0]), (grid.xs[-1], grid.nx[-1])):
        d.ltline((x, b.y0 - 0.9), (x, b.y1 + 0.9), "AXIS2", "ACAD_ISO04W100")
        d.circle((x, b.y1 + 1.35), 0.45, "0002")
        d.text((x, b.y1 + 1.35), s_, 0.55, "0002")
    for y, s_ in ((grid.ys[0], grid.ny[0]), (grid.ys[-1], grid.ny[-1])):
        d.ltline((b.x0 - 0.9, y), (b.x1 + 0.9, y), "AXIS2", "ACAD_ISO04W100")
        d.circle((b.x0 - 1.35, y), 0.45, "0002")
        d.text((b.x0 - 1.35, y), s_, 0.55, "0002")
    pool = pool_box(b)
    if pool:
        (px0, py0, px1, py1), _depth, deck = pool
        d.rect((px0, py0, px1, py1), "0.20")
        d.rect((px0 - .25 - deck, py0 - .25 - deck, px1 + .25 + deck, py1 + .25 + deck), "0.20")
        d.text(((px0 + px1) / 2, (py0 + py1) / 2), "HAVUZ", 0.5, "kap-penc")
    seen_.site(d, b)
    _x0, y0, _x1, _y1 = d.bounds()
    title(d, (min(p[0] for p in bd) + max(p[0] for p in bd)) / 2, y0 - 1.6, "VAZİYET PLANI", 200)
    return d


def interior_plans(b, level, grid):
    if b.below:
        grid = grid.within(b)
    from core import arch_interior as ai
    name = floor_name(b, level)
    olds = ([ai.furniture_plan(b, level, name)] if b.plan.get("furniture", True) is not False else []) + \
        [ai.ceiling_plan(b, level, name), ai.electrical_plan(b, level, name)]
    out = []
    for old in olds:
        d = adopt(old, lambda kind, layer, data: layer != "DUVAR")
        draw_walls(d, b, level, grid)
        title(d, (b.x0 + b.x1) / 2, d.bounds()[1] - 0.9, old.title)
        d.finishes = _finish_rows(b, level)
        out.append(d)
    return out


def drawn_floors(b):
    """The floors that get a sheet: equal ones between the lowest and the highest share one."""
    seen, out = [], []
    for level in range(b.floors):
        key = (level == 0, level == b.floors - 1 and b.floors > 1, repr(b.rooms_of(level)))
        if level not in (0, b.floors - 1) and key in seen:
            continue
        seen.append(key)
        out.append(level)
    return out


def area_table(b):
    return adopt(ad.area_table(b))


def drawing_set(plan: dict) -> list:
    b = Building(plan)
    grid, table = Grid(b), codes(b)
    floors = drawn_floors(b)
    out = [site_plan(b, grid)] if b.site else []
    if b.cellar:
        out.append(floor_plan(b.cellar, 0, grid, table))
    out += [floor_plan(b, level, grid, table) for level in floors]
    out += [roof_plan(b, grid), section(b, "A", grid), section(b, "B", grid)]
    out += [elevation(b, s, grid) for s in ("front", "back", "right", "left")]
    out += pool_plans(b)
    if plan.get("services", True) is not False:
        if b.cellar:
            out += interior_plans(b.cellar, 0, grid)
        for level in floors:
            if b.rooms_of(level):
                out += interior_plans(b, level, grid)
    return out + [area_table(b)]


# ── before it is handed over ─────────────────────────────────────────────────
def problems(plan: dict, drawings) -> list[str]:
    """What the office checks before a set leaves: chains against the whole, risers against the storey, areas against the table."""
    b = Building(plan)
    out = []
    for d in drawings:
        rows = {}
        for kind, _l, data in d.items:
            if kind == "dim" and data[4] == "DIS ÖLCU":
                a, e, at, flat, _s = data
                p, q = sorted((a[0], e[0]) if flat else (a[1], e[1]))
                rows.setdefault((flat, round(at, 3)), []).append((p, q))
        for (flat, at), parts in rows.items():
            whole = max(q for _p, q in parts) - min(p for p, _q in parts)
            total = sum(q - p for p, q in parts)
            if abs(total - whole) > 0.005:
                out.append(f"{d.title}: ölçü zinciri {st.cm(total)}, dış ölçü {st.cm(whole)}")
    s = b.stair()
    if s and b.floors > 1 and abs(s["steps"] * s["riser"] - b.fh) > 0.005:
        out.append(f"Merdiven: {s['steps']} rıht x {s['riser'] * 100:.2f} = {s['steps'] * s['riser'] * 100:.0f}, kat yüksekliği {b.fh * 100:.0f}")
    _rows, totals, gross, _bal = ad.area_rows(b)
    if abs(sum(g for _l, _n, g in totals) - gross) > 0.01:
        out.append("Kat alanlarının toplamı tabloyla aynı değil")
    return out


def assumptions(plan: dict) -> list[str]:
    b = Building(plan)
    grid = Grid(b)
    out = []
    if grid.columns:
        out.append(f"Akslar ve {len(grid.columns)} kolon (25x50) duvarlara göre yerleştirildi; statik proje kesinleştirir")
    out.append("İmar alanı, inşaat alanıyla aynı yazıldı; plan notundaki tanıma göre sen onaylamalısın")
    if not b.site:
        out.append("Arsa bilgisi verilmedi: MO1'de vaziyet planı yok, yalnız tablolar var")
    if b.cellar:
        out.append("Bodrum: perde 25 cm, radye 40 cm ve su yalıtımı ön kabuldür; zemin etüdü ve statik proje kesinleştirir. Emsale girip girmediğini plan notundan sen onayla")
    lift = b.lift()
    if lift:
        out.append(f"Asansör: {'ev tipi' if lift['home'] else 'insan asansörü'} kabulüyle kuyu dibi {st.cm(lift['pit'])} cm, son kat yüksekliği en az {st.cm(lift['head'])} cm; kuyu ölçüsünü asansör firması kesinleştirir")
    if any(b.rooms_like(k, "void") for k in range(1, b.floors)):
        out.append("Galeri boşluğu inşaat alanından düşüldü; yerel uygulamayı belediyeden doğrula")
    if pool_box(b):
        out.append("Havuzun makine odası ve su deposu verilmedi, çizilmedi")
    if not st.firm()["office_architect_no"]:
        out.append("Antette mimar sicil no ve inşaat mühendisi boş; Ayarlar → Eklenti ayarları → Mimari stüdyo bölümüne yazarsan dolar")
    return out
