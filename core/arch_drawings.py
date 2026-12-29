"""FRIDAY's architectural drawings: one building plan → the whole drawing set.

The same plan dict FRIDAY's Blender architecture engine builds from
(plugins/_blender_arch.py, documented in plugins/_blender_brain.PLAN_DOC) is
drawn here as an architect would hand it over:

    kat planları   every distinct floor: walls (poche), windows, doors with their
                   swing, balconies, stairs with the up arrow, room names with net
                   areas, dimension chains, north arrow, section cut marks
    kesitler       A-A (parallel to the front) and B-B (parallel to the side): cut
                   walls and slabs, openings, stairs, the roof cut, level marks
    görünüşler     front, back, left, right: windows, doors, balconies, floor
                   lines, the roof silhouette, ground line, level marks
    çatı planı     eaves, ridge, hips, or parapet and falls
    alan tablosu   net room areas per floor, gross floor areas, total

Outputs: one AutoCAD DXF with every drawing laid out (layers DUVAR, PENCERE,
KAPI, MERDIVEN, OLCU, YAZI, KESIT, CATI, AKS, DOSEME, BALKON, ZEMIN), a 3D
DXF of the building (walls with real openings, slabs, roof) for AutoCAD's 3D
views, one PDF with an A3 sheet per drawing and a title block, and a PNG per
drawing for FRIDAY's screen. Metres, drawing unit = 1 m.

The opening layout repeats the Blender engine's rules exactly (Wall.add,
_interior_segments, entrance/balcony/window order) so the drawings and the 3D
model show the same building. Pure Python: no Blender, no AutoCAD needed.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from core.turkish import upper        # "Koridor" → "KORİDOR"; str.upper() writes "KORIDOR" on the sheet

# ── layers: name → AutoCAD colour index ──────────────────────────────────────
LAYERS = {"DUVAR": 7, "PENCERE": 4, "KAPI": 3, "MERDIVEN": 6, "OLCU": 1, "YAZI": 7, "KESIT": 1, "CATI": 30,
          "AKS": 8, "DOSEME": 7, "BALKON": 5, "ZEMIN": 8, "GORUNUS": 7, "CERCEVE": 7,
          "MOBILYA": 8, "TAVAN": 9, "AYDINLATMA": 2, "ELEKTRIK": 1, "LINYE": 6, "PARSEL": 3, "CEKME": 1, "YOL": 8}
SIDES = ("front", "back", "left", "right")
ROOF_TR = {"hip": "KIRMA", "gable": "BEŞİK", "shed": "TEK EĞİMLİ"}
SIDE_TR = {"front": "ÖN", "back": "ARKA", "left": "SOL", "right": "SAĞ"}


# ── the building: one geometry for drawings, AutoCAD and Blender ─────────────
from plugins._arch_layout import (Building, Floor, Opening, WallLine, area2, inset, inside, interior_segments,  # noqa: F401
                                  net_area as _net_area, scan, triangulate, rect_cells)


def net_area(room, b: Building, level: int = 0) -> float:
    return _net_area(room, b, level)


# ── drawing primitives ───────────────────────────────────────────────────────
class Drawing:
    """Entities in metres; renderers turn them into DXF, PNG and PDF."""

    def __init__(self, title: str, scale: int = 100):
        self.title, self.scale = title, scale
        self.items = []               # (kind, layer, data)

    def line(self, a, b, layer="DUVAR", weight=1):
        self.items.append(("line", layer, (tuple(a), tuple(b), weight)))

    def poly(self, pts, layer="DUVAR", closed=True, fill=False, weight=1):
        self.items.append(("poly", layer, ([tuple(p) for p in pts], closed, fill, weight)))

    def arc(self, c, r, a0, a1, layer="KAPI"):
        self.items.append(("arc", layer, (tuple(c), r, a0, a1)))

    def circle(self, c, r, layer="YAZI", fill=False):
        self.items.append(("circle", layer, (tuple(c), r, fill)))

    def text(self, p, s, h=0.25, layer="YAZI", align="center", rot=0.0):
        self.items.append(("text", layer, (tuple(p), str(s), h, align, rot)))

    def dim(self, a, b, off, layer="OLCU", h=0.18, text=None):
        """An architect's dimension: extension lines, tick marks, the value in cm above the line."""
        (ax, ay), (bx, by) = a, b
        L = math.dist(a, b)
        if L < 1e-6:
            return
        dx, dy = (bx - ax) / L, (by - ay) / L
        nx, ny = -dy, dx
        pa, pb = (ax + nx * off, ay + ny * off), (bx + nx * off, by + ny * off)
        sgn = 1 if off >= 0 else -1
        self.line((ax + nx * 0.1 * sgn, ay + ny * 0.1 * sgn), (pa[0] + nx * 0.15 * sgn, pa[1] + ny * 0.15 * sgn), layer)
        self.line((bx + nx * 0.1 * sgn, by + ny * 0.1 * sgn), (pb[0] + nx * 0.15 * sgn, pb[1] + ny * 0.15 * sgn), layer)
        self.line(pa, pb, layer)
        k = 0.12
        for p in (pa, pb):
            self.line((p[0] - (dx + nx) * k, p[1] - (dy + ny) * k), (p[0] + (dx + nx) * k, p[1] + (dy + ny) * k), layer, 2)
        mid = ((pa[0] + pb[0]) / 2 + nx * 0.14, (pa[1] + pb[1]) / 2 + ny * 0.14)
        ang = math.degrees(math.atan2(dy, dx))
        if ang > 90.01 or ang < -89.99:
            ang += 180
        self.text(mid, text if text is not None else f"{L * 100:.0f}", h, layer, "center", ang)

    def bounds(self):
        xs, ys = [], []
        for kind, _layer, d in self.items:
            if kind == "line":
                for p in d[:2]:
                    xs.append(p[0]); ys.append(p[1])
            elif kind == "poly":
                for p in d[0]:
                    xs.append(p[0]); ys.append(p[1])
            elif kind in ("arc", "circle"):
                (cx, cy), r = d[0], d[1]
                xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
            elif kind == "text":
                (x, y), s, h = d[0], d[1], d[2]
                w = len(s) * h * 0.7
                align = d[3] if len(d) > 3 else "center"
                x_lo = x if align == "left" else (x - w if align == "right" else x - w / 2)
                xs += [x_lo, x_lo + w]; ys += [y - h, y + h]
        if not xs:
            return (0, 0, 1, 1)
        return (min(xs), min(ys), max(xs), max(ys))


def _wall_strip(w: WallLine, u0, u1):
    a, b = w.point(u0, -w.t / 2), w.point(u1, -w.t / 2)
    c, d = w.point(u1, w.t / 2), w.point(u0, w.t / 2)
    return [a, b, c, d]


def _solid_spans(w: WallLine, z=None):
    """Parts of a wall's length with no opening (at height z, or at all heights when z is None)."""
    cuts = sorted((o.u - o.width / 2, o.u + o.width / 2) for o in w.openings
                  if z is None or o.bottom <= z <= o.bottom + o.height)
    spans, cur = [], 0.0
    for a, b in cuts:
        if a > cur + 1e-6:
            spans.append((cur, a))
        cur = max(cur, b)
    if cur < w.length - 1e-6:
        spans.append((cur, w.length))
    return spans


# ── plan ─────────────────────────────────────────────────────────────────────
CUT_HEIGHT = 1.2          # a plan is a horizontal cut 1.20 m above the floor


def floor_plan(b: Building, level: int, cuts=None) -> Drawing:
    f = b.levels[level]
    name = "ZEMİN KAT PLANI" if level == 0 else f"{level}. KAT PLANI"
    if b.floors > 2 and level > 0 and all(_same_floor(b, level, k) for k in range(1, b.floors)):
        name = "NORMAL KAT PLANI" if level == 1 else name
    d = Drawing(name)
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    plan_shell(b, level, d)
    taken = _in_the_way(b, level, cuts)
    for r in f.rooms:
        _room_label(d, b, r, upper(r.get("name", "")), f"{net_area(r, b, level):.2f} m²", taken)
    if level == 0:
        door_ = [(w, o) for w in f.walls for o in w.openings if o.kind == "entrance"]
        if door_:
            w, o = door_[0]
            pt = w.point(o.u, 0)
            at = (pt[0] + w.outward[0] * 0.9, pt[1] + w.outward[1] * 0.9)
            d.text(at, "GİRİŞ", 0.3, "YAZI")
    _plan_dims(b, f, d)
    _north(d, (b.x1 + 2.4, b.y1 + 1.2))
    for label, (p, q) in (cuts or {}).items():
        _cut_mark(d, label, p, q)
    d.text((cx, b.y0 - _dims_off(b, "front")[1] - 2.1), f"{name}   ÖLÇEK 1/{d.scale}   " + ("±0.00" if level == 0 else f"+{f.z - b.ts:.2f}"),
           0.4, "YAZI")
    return d


LETTER = 0.72                    # an upper-case letter's width against its height, as the sheets are lettered


def _in_the_way(b, level, cuts=None):
    """[(box, how much a label on it hurts)]: door swings, the steps, the section lines."""
    out = []
    for w in b.levels[level].walls:
        for o in w.openings:
            if o.kind == "window" or o.leaf in ("none", "slide", "lift") or o.given:
                continue
            side = -1 if w.side else o.side or 1
            leaf = o.width / 2 if o.leaf == "double" or (o.kind == "entrance" and o.width > 1.2) else o.width
            pts = [w.point(o.u + s * o.width / 2, side * off) for s in (-1, 1) for off in (w.t / 2, w.t / 2 + leaf)]
            out.append(((min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)), 3.0))
    if b.stair_here(level):
        st = b.stair_here(level)
        for start, way, l0, l1, _z, count, going in st["flights"]:
            r0, r1 = sorted((start - way * 0.42, start + way * count * going))              # with what is written before the first step
            out.append(((l0, r0, l1, r1) if st["along_y"] else (r0, l0, r1, l1), 2.0))
    for p, q in (cuts or {}).values():
        out.append(((min(p[0], q[0]) - 0.06, min(p[1], q[1]) - 0.06, max(p[0], q[0]) + 0.06, max(p[1], q[1]) + 0.06), 1.5))
    return out


def _room_label(d, b, r, name, area, taken):
    """The room's name and area where nothing is drawn: as near its middle as that allows, smaller or on two lines in a narrow room."""
    x0, y0, x1, y1 = (float(v) for v in r["rect"][:4])
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    gap = b.ti / 2 + 0.08
    wide, tall = x1 - x0 - 2 * gap, y1 - y0 - 2 * gap
    words = name.split()
    halves = min((max(len(" ".join(words[:k])), len(" ".join(words[k:]))), -k, k) for k in range(1, len(words)))[2] if len(words) > 1 else 0
    best = None
    for h in ((0.28, 0.24, 0.2, 0.17, 0.14) if min(x1 - x0, y1 - y0) > 2.2 else (0.2, 0.17, 0.14)):
        for lines in ([name], [" ".join(words[:halves]), " ".join(words[halves:])] if halves else None):
            if not lines:
                continue
            w = max([len(s) for s in lines] + [len(area) * 0.8]) * h * LETTER
            rows = [h * 1.45] * len(lines) + [h * 1.25]
            t = sum(rows)
            if (w > wide or t > tall) and h > 0.14:
                continue
            for i in range(-8, 9):
                for j in range(-8, 9):
                    cx = (x0 + x1) / 2 + i / 8 * max(0.0, (wide - w) / 2)
                    cy = (y0 + y1) / 2 + j / 8 * max(0.0, (tall - t) / 2)
                    box = (cx - w / 2, cy - t / 2, cx + w / 2, cy + t / 2)
                    cost = 0.05 * math.hypot(cx - (x0 + x1) / 2, cy - (y0 + y1) / 2) + (0.28 - h) * 4 + 0.15 * (len(lines) - 1)
                    for z, weight in taken:
                        over = (min(box[2], z[2]) - max(box[0], z[0]), min(box[3], z[3]) - max(box[1], z[1]))
                        if over[0] > 0 and over[1] > 0:
                            cost += weight * (0.4 + over[0] * over[1])
                    if best is None or cost < best[0] - 1e-9:
                        best = (cost, cx, cy + t / 2, h, lines, rows)
        if best and best[0] < 0.6:                                    # room enough at this size: no need to write smaller
            break
    _cost, cx, top, h, lines, rows = best
    for s, size, row in zip(lines + [area], [h] * len(lines) + [h * 0.8], rows):
        d.text((cx, top - row / 2), s, size, "YAZI")
        top -= row


def plan_shell(b: Building, level: int, d: "Drawing", doors=True, stairs=True):
    """The cut walls, openings, terraces, balconies and stairs of a floor — the base of every plan."""
    f = b.levels[level]
    t = b.t
    for w in f.walls:
        for u0, u1 in _solid_spans(w, CUT_HEIGHT):
            d.poly(_wall_strip(w, u0, u1), "DUVAR", fill=True)
        for o in w.openings:
            u0, u1 = o.u - o.width / 2, o.u + o.width / 2
            if o.kind == "window" and not (o.bottom <= CUT_HEIGHT <= o.bottom + o.height):
                d.poly(_wall_strip(w, u0, u1), "DUVAR", fill=True)
                for off in (-w.t / 2, w.t / 2):                      # over the cut: dashed
                    _dash(d, w.point(u0, off), w.point(u1, off), "PENCERE", 0.12, 0.08)
                continue
            for u in (u0, u1):                                       # jambs
                d.line(w.point(u, -w.t / 2), w.point(u, w.t / 2), "DUVAR")
            if o.kind == "window":
                for off in (-w.t / 2, -0.03, 0.03, w.t / 2):
                    d.line(w.point(u0, off), w.point(u1, off), "PENCERE")
            elif doors:
                _door(d, w, o, inward=-1 if w.side else o.side or 1)
    # outer and inner faces of the facade close the corners
    d.poly(f.poly, "DUVAR")
    d.poly(inset(f.poly, t), "DUVAR")
    for k, below, here in b.terraces():
        if k == level:
            d.poly(below, "BALKON")
            c = _open_middle(below, here)
            if c:
                d.text(c, "TERAS", 0.25, "YAZI")
    _balconies_plan(b, level, d)
    if stairs and b.stair_here(level):
        _stairs_plan(b, d, up=f.stairs_up, st=b.stair_here(level))
    return d


def _open_middle(below, here):
    """The point of a terrace farthest from its edges and from the floor standing on it."""
    xs, ys = [p[0] for p in below], [p[1] for p in below]
    edges = [(poly[i], poly[(i + 1) % len(poly)]) for poly in (below, here) for i in range(len(poly))]

    def clear(p):
        out = 1e9
        for a, b in edges:
            L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1e-9
            t = min(1.0, max(0.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
            out = min(out, math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))))
        return out
    n = 24
    spots = [(min(xs) + (max(xs) - min(xs)) * (i + 0.5) / n, min(ys) + (max(ys) - min(ys)) * (j + 0.5) / n) for i in range(n) for j in range(n)]
    spots = [p for p in spots if inside(below, p) and not inside(here, p)]
    return max(spots, key=lambda p: (round(clear(p), 2), -abs(p[0] - sum(xs) / len(xs)) - abs(p[1] - sum(ys) / len(ys)))) if spots else None


def _same_floor(b, l1, l2):
    return b.rooms_of(l1) == b.rooms_of(l2)


def _door(d, w: WallLine, o: Opening, inward=-1):
    """Leaf and swing: hinged at one jamb, opening into the room. A passage has no leaf; a sliding one stands beside its opening."""
    u0, u1 = o.u - o.width / 2, o.u + o.width / 2
    side = inward * w.t / 2
    if o.leaf == "none":                                               # the lintel over an open passage
        for off in (-w.t / 2, w.t / 2):
            _dash(d, w.point(u0, off), w.point(u1, off), "KAPI", 0.12, 0.08)
        return
    if o.leaf == "slide":                                              # the leaf along the wall, half drawn over the opening
        far = side + inward * 0.05
        low, high = (u0 + o.width * 0.5, u1 + o.width * 0.5) if not o.flip else (u0 - o.width * 0.5, u1 - o.width * 0.5)
        d.poly([w.point(low, side), w.point(high, side), w.point(high, far), w.point(low, far)], "KAPI")
        _dash(d, w.point(u0, 0), w.point(u1, 0), "KAPI", 0.12, 0.08)
        return
    if o.leaf == "lift" or o.kind == "balcony" and o.given and o.width >= 1.4:           # sliding panels, one behind the other
        for p, q, off in ((u0, o.u + 0.04, 0.03), (o.u - 0.04, u1, -0.03)):
            d.poly([w.point(p, off - 0.02), w.point(q, off - 0.02), w.point(q, off + 0.02), w.point(p, off + 0.02)], "KAPI" if o.leaf == "lift" else "PENCERE")
        return
    dirx, diry = w.dir
    nx, ny = (diry, -dirx)
    if o.flip:                                                         # a mirrored building: the other jamb
        u0, u1, dirx, diry = u1, u0, -dirx, -diry
    hinge = w.point(u0, side)
    nx, ny = nx * inward, ny * inward
    double = o.leaf == "double" or (o.kind == "entrance" and o.width > 1.2)
    leaf = o.width / 2 if double else o.width
    tip = (hinge[0] + nx * leaf, hinge[1] + ny * leaf)
    d.line(hinge, tip, "KAPI", 2)
    a0 = math.degrees(math.atan2(ny, nx))
    a1 = math.degrees(math.atan2(diry, dirx))
    lo, hi = sorted((a0, a1))
    if hi - lo > 180:
        lo, hi = hi, lo + 360
    d.arc(hinge, leaf, lo, hi, "KAPI")
    if double:
        hinge2 = w.point(u1, side)
        tip2 = (hinge2[0] + nx * leaf, hinge2[1] + ny * leaf)
        d.line(hinge2, tip2, "KAPI", 2)
        b0 = math.degrees(math.atan2(ny, nx))
        b1 = math.degrees(math.atan2(-diry, -dirx))
        lo2, hi2 = sorted((b0, b1))
        if hi2 - lo2 > 180:
            lo2, hi2 = hi2, lo2 + 360
        d.arc(hinge2, leaf, lo2, hi2, "KAPI")
    if o.kind == "balcony":
        d.line(w.point(u0, 0), w.point(u1, 0), "PENCERE")


def _balcony_rects(b: Building, level):
    bal = b.bal
    if not bal or level < int(bal.get("from_floor", 1)):
        return []
    depth, width = float(bal.get("depth", 1.4)), float(bal.get("width", 3.4))
    out = []
    for wall in b.levels[level].walls:
        if not wall.side or wall.outward is None:
            continue
        for o in wall.openings:
            if o.kind != "balcony" or o.given:
                continue
            s = _out_sign(wall)
            p0 = wall.point(o.u - width / 2, wall.t / 2 * s)
            p1 = wall.point(o.u + width / 2, wall.t / 2 * s)
            n = wall.outward
            out.append([p0, p1, (p1[0] + n[0] * depth, p1[1] + n[1] * depth), (p0[0] + n[0] * depth, p0[1] + n[1] * depth)])
    return out


def _out_sign(w: WallLine):
    d = w.dir
    n = (d[1], -d[0])
    o = w.outward or n
    return 1 if n[0] * o[0] + n[1] * o[1] > 0 else -1


def _balconies_plan(b, level, d):
    for rect in _balcony_rects(b, level):
        d.poly(rect, "BALKON")
        inner = _shrink(rect, 0.05)
        d.poly(inner, "BALKON")
        c = (sum(p[0] for p in rect) / 4, sum(p[1] for p in rect) / 4)
        d.text(c, "BALKON", 0.18, "YAZI")


def _shrink(pts, k):
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return [(cx + (x - cx) * (1 - k), cy + (y - cy) * (1 - k)) for x, y in pts]


def _stairs_plan(b, d, up=True, st=None):
    """Every tread line, the landing, the flight split and the walking line with its arrow (from the flights)."""
    st = st or b.stair()
    x0, y0, x1, y1 = (float(v) for v in b.stairs)
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    d.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "MERDIVEN")
    ay = st["along_y"]

    def P(run, lane):
        return (lane, run) if ay else (run, lane)
    walk = []
    for start, dr, l0, l1, _z, count, going in st["flights"]:
        for k in range(count + 1):
            r = start + dr * k * going
            d.line(P(r, l0), P(r, l1), "MERDIVEN")
        mid = (l0 + l1) / 2
        walk += [P(start + dr * 0.15, mid), P(start + dr * (count * going - 0.1), mid)]
    for r0, r1, l0, l1, _z in st["landings"]:
        d.poly([P(r0, l0), P(r1, l0), P(r1, l1), P(r0, l1)], "MERDIVEN")
    if len(st["flights"]) == 2:                              # the wall/rail between the two flights
        (s0, _d, _a, m0, _z, c0, g0), (_s1, _d1, m1, _b, _z1, _c1, _g1) = st["flights"]
        d.line(P(s0, (m0 + m1) / 2), P(s0 + c0 * g0, (m0 + m1) / 2), "MERDIVEN")
        if len(walk) == 4:                                  # the walking line turns over the landing
            r_land = (st["landings"][0][0] + st["landings"][0][1]) / 2
            walk = walk[:2] + [P(r_land, walk[1][0] if ay else walk[1][1]),
                               P(r_land, walk[2][0] if ay else walk[2][1])] + walk[2:]
    for p, q in zip(walk, walk[1:]):
        d.line(p, q, "MERDIVEN")
    a, bb = walk[-2], walk[-1]
    ang = math.atan2(bb[1] - a[1], bb[0] - a[0])
    for s_ in (2.6, -2.6):
        d.line(bb, (bb[0] - 0.25 * math.cos(ang + s_ / 4), bb[1] - 0.25 * math.sin(ang + s_ / 4)), "MERDIVEN")
    start, way, l0, l1, *_ = st["flights"][0]
    before = P(start - way * 0.26, (l0 + l1) / 2)                                             # in front of the first step, where there is floor
    free = any(min(r["rect"][0], r["rect"][2]) + 0.2 < before[0] < max(r["rect"][0], r["rect"][2]) - 0.2 and
               min(r["rect"][1], r["rect"][3]) + 0.2 < before[1] < max(r["rect"][1], r["rect"][3]) - 0.2 for r in b.levels[0 if up else -1].rooms)
    d.text(before if free else walk[0], ("YUKARI " if up else "AŞAĞI ") + f"{st['steps']}×{st['riser'] * 100:.1f}", 0.12, "YAZI", rot=0.0 if ay or not free else 90.0)


def _dims_off(b, side):
    """How far from the facade the two dimension chains run: past a balcony that stands there."""
    out = 0.0
    for level in range(b.floors):
        for rect in _balcony_rects(b, level):
            out = max(out, b.y0 - min(p[1] for p in rect) if side == "front" else b.x0 - min(p[0] for p in rect))
    first = max(1.3, out + 0.45)
    return first, first + 0.9


def _plan_dims(b, f, d):
    (front, all_front), (left, all_left) = _dims_off(b, "front"), _dims_off(b, "left")
    d.dim((b.x0, b.y0), (b.x1, b.y0), -all_front)
    d.dim((b.x0, b.y0), (b.x0, b.y1), all_left)
    for w in f.walls:                        # every front and left facade: its openings in a chain
        if w.side not in ("front", "left"):
            continue
        axis = 0 if w.side == "front" else 1
        ends = sorted((w.a[axis], w.b[axis]))
        face = w.a[1 - axis] - w.t / 2
        marks = {round(ends[0] + w.margin - w.t / 2, 3), round(ends[1] - w.margin + w.t / 2, 3)}
        for o in w.openings:
            for u in (o.u - o.width / 2, o.u + o.width / 2):
                marks.add(round(w.point(u)[axis], 3))
        marks = sorted(marks)
        for p, q in zip(marks, marks[1:]):
            if q - p > 0.05:
                if axis == 0:
                    d.dim((p, face), (q, face), -(face - b.y0) - front, h=0.15)
                else:
                    d.dim((face, p), (face, q), (face - b.x0) + left, h=0.15)


def _north(d, c):
    x, y = c
    d.circle((x, y), 0.6, "YAZI")
    d.poly([(x, y + 0.6), (x - 0.25, y - 0.4), (x, y - 0.15), (x + 0.25, y - 0.4)], "YAZI", fill=True)
    d.text((x, y + 0.95), "K", 0.3, "YAZI")


def _cut_mark(d, label, p, q):
    """A section line: thin dash-dot over the plan, heavy at its ends, the letter outside the dimensions, and an arrow to the side
    the section looks at (A-A to the back, B-B to the left — as section() draws them)."""
    L = math.dist(p, q)
    ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    look = (-uy, ux)
    _dash(d, p, q, "KESIT", 0.5, 0.14, dot=True)
    for s, k in ((p, 1), (q, -1)):
        d.line(s, (s[0] + ux * 0.8 * k, s[1] + uy * 0.8 * k), "KESIT", 3)
        base, tip = (s[0] + ux * 0.1 * k, s[1] + uy * 0.1 * k), (s[0] + ux * 0.1 * k + look[0] * 0.6, s[1] + uy * 0.1 * k + look[1] * 0.6)
        d.line(base, tip, "KESIT", 2)
        d.poly([tip, (tip[0] - look[0] * 0.28 + ux * 0.13, tip[1] - look[1] * 0.28 + uy * 0.13),
                (tip[0] - look[0] * 0.28 - ux * 0.13, tip[1] - look[1] * 0.28 - uy * 0.13)], "KESIT", fill=True)
        c = (s[0] - ux * 0.35 * k, s[1] - uy * 0.35 * k)
        d.circle(c, 0.32, "KESIT")
        d.text(c, label, 0.3, "KESIT")


def section_lines(b: Building):
    """A-A parallel to the front (plane y = c), B-B parallel to the sides (plane x = c): through the stairs when there are."""
    if b.stairs:
        x0, y0, x1, y1 = (float(v) for v in b.stairs)
        cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
        st = b.stair()
        if len(st["flights"]) == 2:                                    # through the nearer flight, not down the gap between the two
            lanes = [(f[2] + f[3]) / 2 for f in st["flights"]]
            if st["along_y"]:
                cx = max(lanes)
            else:
                cy = min(lanes)
    else:
        cy, cx = (b.y0 + b.y1) / 2, (b.x0 + b.x1) / 2
    front, left = _dims_off(b, "front")[1] + 0.5, _dims_off(b, "left")[1] + 0.5       # past the dimension chains
    return {"A": ((b.x0 - left, cy), (b.x1 + 1.2, cy)), "B": ((cx, b.y0 - front), (cx, b.y1 + 1.2))}


# ── sections ─────────────────────────────────────────────────────────────────
def _opening_span(w: WallLine, o: Opening):
    """The opening's extent along x (front/back walls) or y (left/right / vertical walls)."""
    p0, p1 = w.point(o.u - o.width / 2), w.point(o.u + o.width / 2)
    return p0, p1


def section(b: Building, label: str) -> Drawing:
    lines = section_lines(b)
    along_x = label == "A"
    c = lines[label][0][1] if along_x else lines[label][0][0]
    d = Drawing(f"{label}-{label} KESİTİ")
    spans_all = [iv for level in range(b.floors + 1) for iv in scan(b.slab_poly(level), c, along_x)]
    lo_, hi_ = (min(a for a, _e in spans_all), max(e for _a, e in spans_all)) if spans_all else \
        ((b.x0, b.x1) if along_x else (b.y0, b.y1))
    H = lambda p: p[0] if along_x else p[1]                 # horizontal coordinate in the section
    o = b.overhang
    d.line((lo_ - 3, 0), (hi_ + 3, 0), "ZEMIN", 2)
    stair = None
    if b.stairs:
        x0, y0, x1, y1 = (float(v) for v in b.stairs)
        if (min(y0, y1) <= c <= max(y0, y1)) if along_x else (min(x0, x1) <= c <= max(x0, x1)):
            stair = sorted((x0, x1)) if along_x else sorted((y0, y1))
    for level in range(b.floors + 1):                         # slabs where the cut crosses them
        z = level * b.fh
        for a, e in scan(b.slab_poly(level), c, along_x):
            pieces = [(a, e)]
            if stair and 0 < level < b.floors:
                pieces = [q for q in ((a, min(e, stair[0])), (max(a, stair[1]), e)) if q[1] - q[0] > 1e-3]
            for p0, p1 in pieces:
                d.poly([(p0, z), (p1, z), (p1, z + b.ts), (p0, z + b.ts)], "DOSEME", fill=True)
    for f in b.levels:
        for w in f.walls:                                      # walls the plane cuts
            (ax, ay), (bx, by) = w.a, w.b
            va, vb = (ay, by) if along_x else (ax, bx)
            if (va - c) * (vb - c) > 0 or abs(va - vb) < 1e-6:
                continue
            k = (c - va) / (vb - va)
            px, py = ax + (bx - ax) * k, ay + (by - ay) * k
            pos = px if along_x else py
            dir_ = w.dir
            across = abs(dir_[1] if along_x else dir_[0]) or 1e-6
            half = w.t / 2 / across
            h0, h1 = pos - half, pos + half
            u = w.u_of((px, py))
            holes = [op for op in w.openings if op.u - op.width / 2 <= u <= op.u + op.width / 2]
            z0, z1 = f.z, f.z + b.wall_h
            spans = [(z0, z1)]
            for op in holes:
                new = []
                hb, ht = z0 + op.bottom, z0 + op.bottom + op.height
                for s0, s1 in spans:
                    if ht <= s0 or hb >= s1:
                        new.append((s0, s1))
                        continue
                    if hb > s0:
                        new.append((s0, hb))
                    if ht < s1:
                        new.append((ht, s1))
                spans = new
                if op.kind == "window":
                    for zz in (hb, ht):
                        d.line((h0, zz), (h1, zz), "PENCERE")
                    d.line((pos, hb), (pos, ht), "PENCERE")
            for s0, s1 in spans:
                d.poly([(h0, s0), (h1, s0), (h1, s1), (h0, s1)], "DUVAR", fill=True)
        for w in f.walls:                                      # facades beyond the plane: their openings
            if not w.side:
                continue
            dir_ = w.dir
            parallel = abs(dir_[1] if along_x else dir_[0]) < 0.3
            # y runs to the right in B-B, so one looks to the left (-x): the facade there, not the one behind one's back
            beyond = (w.a[1] > c and w.b[1] > c) if along_x else (w.a[0] < c and w.b[0] < c)
            if not (parallel and beyond):
                continue
            for op in w.openings:
                p0, p1 = _opening_span(w, op)
                h_a, h_b = sorted((H(p0), H(p1)))
                d.poly([(h_a, f.z + op.bottom), (h_b, f.z + op.bottom), (h_b, f.z + op.bottom + op.height),
                        (h_a, f.z + op.bottom + op.height)], "GORUNUS")
    if stair:
        st = b.stair()
        rise = st["riser"]
        for level in range(b.floors - 1):
            zb = level * b.fh + b.ts
            for start, dr, l0, l1, zf, count, going in st["flights"]:
                if st["along_y"] != along_x:                # the cut runs along the flight: the step profile
                    lane_hit = l0 - 1e-6 <= c <= l1 + 1e-6
                    pts = []
                    for k in range(count):
                        r0, r1 = start + dr * k * going, start + dr * (k + 1) * going
                        z = zb + zf + (k + 1) * rise
                        pts += [(r0, z), (r1, z)]
                    end = start + dr * count * going
                    poly = [(start, zb + zf)] + pts + [(end, zb + zf + count * rise - 0.18), (start, zb + zf - 0.18)]
                    d.poly(poly, "MERDIVEN", closed=True, fill=lane_hit)
                else:                                       # across the flight: its width, risers as lines
                    s0, s1 = sorted((l0, l1))
                    z0_, z1_ = zb + zf, zb + zf + count * rise
                    d.poly([(s0, z0_), (s1, z0_), (s1, z1_), (s0, z1_)], "MERDIVEN")
                    for k in range(1, count):
                        d.line((s0, z0_ + k * rise), (s1, z0_ + k * rise), "MERDIVEN")
            for r0, r1, l0, l1, zl in st["landings"]:
                a_, e_ = (r0, r1) if st["along_y"] != along_x else (l0, l1)
                d.poly([(a_, zb + zl - 0.2), (e_, zb + zl - 0.2), (e_, zb + zl), (a_, zb + zl)], "MERDIVEN", fill=True)
    if b.roof_type == "flat":
        for a, e in scan(b.polys[-1], c, along_x):
            d.poly([(a, b.top), (e, b.top), (e, b.top + 0.12), (a, b.top + 0.12)], "CATI", fill=True)
            for edge in (a, e - 0.2):
                d.poly([(edge, b.top), (edge + 0.2, b.top), (edge + 0.2, b.top + 1.02), (edge, b.top + 1.02)], "DUVAR", fill=True)
    else:
        N, run = 160, []
        lo2, hi2 = lo_ - o - 0.2, hi_ + o + 0.2
        for k in range(N + 1):
            h = lo2 + (hi2 - lo2) * k / N
            z = b.roof_z(h, c) if along_x else b.roof_z(c, h)
            if z is not None:
                run.append((h, z))
            elif run:
                d.poly(run + [(x, z_ - 0.2) for x, z_ in reversed(run)], "CATI", fill=True)
                run = []
        if run:
            d.poly(run + [(x, z_ - 0.2) for x, z_ in reversed(run)], "CATI", fill=True)
    for k, below, here in b.terraces():                       # parapets on terraces the cut crosses
        z = k * b.fh + b.ts
        for a, e in scan(below, c, along_x):
            for edge in (a, e - 0.2):
                mid = edge + 0.1
                pt = (mid, c) if along_x else (c, mid)
                if not inside(here, pt):
                    d.poly([(edge, z), (edge + 0.2, z), (edge + 0.2, z + 1.0), (edge, z + 1.0)], "DUVAR", fill=True)
    _levels(b, d, lo_ - 1.8)
    for f in b.levels:
        d.dim((hi_ + 1.2, f.z - b.ts), (hi_ + 1.2, f.z - b.ts + b.fh), 0.0, h=0.15)
    d.text(((lo_ + hi_) / 2, -1.4), f"{label}-{label} KESİTİ   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


def _levels(b, d, x):
    """Level marks at finished floor levels: ±0.00 is the ground floor's finished floor."""
    base = b.ts
    marks = [(0.0, f"-{base:.2f} TABİİ ZEMİN")] + [(f.z, "±0.00" if f.level == 0 else f"+{f.z - base:.2f}")
                                                   for f in b.levels] + [(b.top, f"+{b.top - base:.2f} SAÇAK")]
    if b.roof_type != "flat":
        marks.append((b.ridge_height(), f"+{b.ridge_height() - base:.2f} MAHYA"))
    else:
        marks.append((b.top + 1.02, f"+{b.top + 1.02 - base:.2f} PARAPET"))
    for k, (z, s) in enumerate(marks):
        up = -1 if k + 1 < len(marks) and marks[k + 1][0] - z < 0.6 else 1            # the next one is close: written under its line
        d.poly([(x, z), (x - 0.18, z + 0.25 * up), (x + 0.18, z + 0.25 * up)], "OLCU", fill=True)
        d.line((x - 0.4, z), (x + 0.6, z), "OLCU")
        d.text((x - 0.1, z + 0.45 * up), s, 0.18, "OLCU", "right")


# ── elevations ───────────────────────────────────────────────────────────────
VIEW = {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}


def elevation(b: Building, side: str) -> Drawing:
    d = Drawing(f"{SIDE_TR[side]} GÖRÜNÜŞ")
    o = b.overhang
    hmap = {"front": lambda x, y: x, "back": lambda x, y: -x, "left": lambda x, y: -y, "right": lambda x, y: y}[side]
    view = VIEW[side]
    hs_all = [hmap(x, y) for poly in b.polys for x, y in poly]
    lo_, hi_ = min(hs_all), max(hs_all)
    d.line((lo_ - 3, 0), (hi_ + 3, 0), "ZEMIN", 2)
    for f in b.levels:                                         # each floor's mass, its own width
        hs = [hmap(x, y) for x, y in f.poly]
        z0 = f.level * b.fh if f.level else 0.0
        z1 = (f.level + 1) * b.fh + (b.ts if f.level == b.floors - 1 else 0)
        d.poly([(min(hs), z0), (max(hs), z0), (max(hs), z1), (min(hs), z1)], "GORUNUS", weight=2)
        if f.level:
            d.line((min(hs), f.z - b.ts), (max(hs), f.z - b.ts), "AKS")
        for wall in f.walls:
            if not wall.side or wall.outward is None:
                continue
            facing = wall.outward[0] * view[0] + wall.outward[1] * view[1]
            if facing < 0.3:
                continue
            for op in wall.openings:
                p0, p1 = _opening_span(wall, op)
                h0, h1 = sorted((hmap(*p0), hmap(*p1)))
                z0_, z1_ = f.z + op.bottom, f.z + op.bottom + op.height
                d.poly([(h0, z0_), (h1, z0_), (h1, z1_), (h0, z1_)], "PENCERE", weight=2)
                if h1 - h0 > 0.2:
                    d.poly([(h0 + 0.06, z0_ + 0.06), (h1 - 0.06, z0_ + 0.06), (h1 - 0.06, z1_ - 0.06), (h0 + 0.06, z1_ - 0.06)], "PENCERE")
                if op.kind == "window":
                    d.line(((h0 + h1) / 2, z0_ + 0.06), ((h0 + h1) / 2, z1_ - 0.06), "PENCERE")
                    d.poly([(h0 - 0.05, z0_ - 0.06), (h1 + 0.05, z0_ - 0.06), (h1 + 0.05, z0_), (h0 - 0.05, z0_)], "PENCERE", fill=True)
                elif op.kind == "entrance" and b.ent.get("canopy", True):
                    d.poly([(h0 - 0.5, z1_ + 0.06), (h1 + 0.5, z1_ + 0.06), (h1 + 0.5, z1_ + 0.18), (h0 - 0.5, z1_ + 0.18)], "GORUNUS", fill=True)
        for rect in _balcony_rects(b, f.level):
            out = (rect[2][0] - rect[1][0], rect[2][1] - rect[1][1])         # from the facade outwards
            if out[0] * view[0] + out[1] * view[1] < -0.3 * math.hypot(*out):
                continue                                                     # it hangs on the other side: the building hides it
            hs = sorted(hmap(*p) for p in rect)
            if hs[-1] - hs[0] < 0.2:
                continue
            zb = f.level * b.fh
            d.poly([(hs[0], zb), (hs[-1], zb), (hs[-1], zb + b.ts), (hs[0], zb + b.ts)], "BALKON", fill=True)
            d.poly([(hs[0], zb + b.ts), (hs[-1], zb + b.ts), (hs[-1], zb + b.ts + 1.05), (hs[0], zb + b.ts + 1.05)], "BALKON")
    for k, below, here in b.terraces():                       # terrace parapets, where the floor above is not
        hb = [hmap(x, y) for x, y in below]
        hh = [hmap(x, y) for x, y in here]
        z = k * b.fh + b.ts
        for a, e in ((min(hb), min(hh)), (max(hh), max(hb))):
            if e - a > 0.05:
                d.poly([(a, z), (e, z), (e, z + 1.0), (a, z + 1.0)], "GORUNUS")
    if b.roof_type == "flat":
        hs = [hmap(x, y) for x, y in b.polys[-1]]
        d.poly([(min(hs), b.top), (max(hs), b.top), (max(hs), b.top + 1.02), (min(hs), b.top + 1.02)], "CATI", weight=2)
    else:
        ex = [hmap(x, y) for x, y in b.eave]
        lo2, hi2 = min(ex), max(ex)
        depth_axis = [(x, y) for x, y in b.eave]
        dl = min((y if side in ("front", "back") else x) for x, y in depth_axis)
        dh = max((y if side in ("front", "back") else x) for x, y in depth_axis)
        pts, N = [], 160
        for k in range(N + 1):
            h = lo2 + (hi2 - lo2) * k / N
            best = None
            for j in range(61):
                dd = dl + (dh - dl) * j / 60
                x, y = {"front": (h, dd), "back": (-h, dd), "left": (dd, -h), "right": (dd, h)}[side]
                z = b.roof_z(x, y)
                if z is not None and (best is None or z > best):
                    best = z
            if best is not None:
                pts.append((h, best))
        if pts:
            d.poly([(pts[0][0], b.top)] + pts + [(pts[-1][0], b.top)], "CATI", weight=2)
            d.line((lo2, b.top - 0.15), (hi2, b.top - 0.15), "CATI")
    _levels(b, d, lo_ - 1.8)
    d.text(((lo_ + hi_) / 2, -1.4), f"{SIDE_TR[side]} GÖRÜNÜŞ   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


# ── roof plan, site and area table ───────────────────────────────────────────
def roof_plan(b: Building) -> Drawing:
    d = Drawing("ÇATI PLANI")
    for poly in b.polys[:1]:
        d.poly(poly, "AKS")
    top = b.polys[-1]
    if b.roof_type == "flat":
        d.poly(top, "CATI", weight=2)
        d.poly(inset(top, 0.2), "CATI")
        cx, cy = sum(p[0] for p in top) / len(top), sum(p[1] for p in top) / len(top)
        d.text((cx, cy - 0.5), "TERAS ÇATI  %2 EĞİM", 0.3, "YAZI")
    else:
        d.poly(b.eave, "CATI", weight=2)
        for a, e, kind in b.roof_lines():
            d.line(a, e, "CATI", 2 if kind == "ridge" else 1)
        cx = (min(p[0] for p in b.eave) + max(p[0] for p in b.eave)) / 2
        cy = (min(p[1] for p in b.eave) + max(p[1] for p in b.eave)) / 2
        d.text((cx, cy + 0.4), f"{ROOF_TR.get(b.roof_type, 'BEŞİK')} ÇATI  %{math.tan(math.radians(b.pitch)) * 100:.0f} EĞİM",
               0.25, "YAZI")
    for k, below, here in b.terraces():
        d.poly(below, "BALKON")
    ex = b.eave if b.roof_type != "flat" else top
    x0, x1 = min(p[0] for p in ex), max(p[0] for p in ex)
    y0, y1 = min(p[1] for p in ex), max(p[1] for p in ex)
    d.dim((x0, y0), (x1, y0), -1.2)
    d.dim((x0, y0), (x0, y1), 1.2)
    _north(d, (x1 + 2.0, y1))
    d.text(((x0 + x1) / 2, y0 - 2.6), f"ÇATI PLANI   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


SHAFT = re.compile(r"^\s*asans[öo]r(?: kuyusu)?(?: \d+)?\s*$|galeri bo[sş]", re.I)


def area_rows(b: Building):
    """[(floor label, room, net m²)], [(floor label, net total, gross)], total gross, balconies."""
    rows, totals = [], []
    whole = b
    for b, f in whole.all_levels():
        label = b.label(f.level)
        net = 0.0
        for r in f.rooms:
            if SHAFT.search(str(r.get("name", ""))):              # a gallery and a lift are no room to stand in
                continue
            a = net_area(r, b, f.level)
            net += a
            rows.append((label, str(r.get("name", "")), a))
        totals.append((label, net, b.gross(f.level)))
    b = whole
    bal = 0.0
    for f in b.levels:
        for rect in _balcony_rects(b, f.level):
            bal += abs(area2(rect)) / 2
    return rows, totals, sum(g for _l, _n, g in totals), bal


def area_text(b: Building) -> str:
    rows, totals, gross, bal = area_rows(b)
    lines = [f"ALAN TABLOSU — {b.name}"]
    for label, net, g in totals:
        lines.append(f"{label}: net {net:.2f} m², brüt {g:.2f} m²")
        lines += [f"   {room}: {a:.2f} m²" for lbl, room, a in rows if lbl == label]
    lines.append(f"Toplam brüt inşaat alanı: {gross:.2f} m²" + (f" (+ balkonlar {bal:.2f} m²)" if bal else ""))
    return "\n".join(lines)


def area_table(b: Building) -> Drawing:
    d = Drawing("ALAN TABLOSU")
    rows, totals, gross, bal = area_rows(b)
    y, x0, x1, x2 = 0.0, 0.0, 6.0, 11.0
    d.text((5.5, 1.0), "ALAN TABLOSU", 0.45, "YAZI")
    d.line((x0 - 0.2, 0.5), (x2 + 0.2, 0.5), "CERCEVE")
    for label, net, g in totals:
        d.text((x0, y), upper(label), 0.25, "YAZI", "left")
        d.text((x2, y), f"BRÜT {g:.2f} m²", 0.25, "YAZI", "right")
        y -= 0.5
        for lbl, room, a in rows:
            if lbl == label:
                d.text((x0 + 0.4, y), room, 0.2, "YAZI", "left")
                d.text((x1 + 2, y), f"{a:.2f} m²", 0.2, "YAZI", "right")
                y -= 0.38
        d.text((x0 + 0.4, y), "NET TOPLAM", 0.2, "YAZI", "left")
        d.text((x1 + 2, y), f"{net:.2f} m²", 0.2, "YAZI", "right")
        y -= 0.5
        d.line((x0 - 0.2, y + 0.25), (x2 + 0.2, y + 0.25), "CERCEVE")
    d.text((x0, y - 0.2), "TOPLAM BRÜT İNŞAAT ALANI", 0.28, "YAZI", "left")
    d.text((x2, y - 0.2), f"{gross:.2f} m²", 0.28, "YAZI", "right")
    if bal:
        d.text((x0, y - 0.7), "BALKONLAR", 0.22, "YAZI", "left")
        d.text((x2, y - 0.7), f"{bal:.2f} m²", 0.22, "YAZI", "right")
    d.poly([(x0 - 0.4, 1.6), (x2 + 0.4, 1.6), (x2 + 0.4, y - 1.2), (x0 - 0.4, y - 1.2)], "CERCEVE")
    return d


# ── site plan ────────────────────────────────────────────────────────────────
def _dash(d, a, b, layer, dash=0.6, gap=0.25, dot=False):
    L = math.dist(a, b)
    if L < 1e-6:
        return
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    t = 0.0
    while t < L:
        e = min(L, t + dash)
        d.line((a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e), layer)
        t = e + gap
        if dot and t < L:                                  # dash-dot: the parcel line convention
            d.line((a[0] + ux * t, a[1] + uy * t), (a[0] + ux * min(L, t + 0.05), a[1] + uy * min(L, t + 0.05)), layer)
            t += 0.05 + gap


def _north_rotated(d, c, angle):
    """North arrow turned by the site's north angle (degrees clockwise from +y)."""
    x, y = c
    a = math.radians(-angle)

    def r(px, py):
        return (x + px * math.cos(a) - py * math.sin(a), y + px * math.sin(a) + py * math.cos(a))
    d.circle((x, y), 1.0, "YAZI")
    d.poly([r(0, 1.0), r(-0.4, -0.65), r(0, -0.25), r(0.4, -0.65)], "YAZI", fill=True)
    d.text(r(0, 1.5), "K", 0.45, "YAZI")


def site_plan(b: Building) -> Drawing:
    """VAZİYET PLANI: parcel (dash-dot), setback line (dashed) with distances, road, the building's roof and
    footprint, entrance, north, and coverage figures against the parcel's limits."""
    st = b.site
    d = Drawing("VAZİYET PLANI", 200)
    bd = st["boundary"]
    n = len(bd)
    for i in range(n):
        p, q = bd[i], bd[(i + 1) % n]
        _dash(d, p, q, "PARSEL", 1.2, 0.3, dot=True)
        L = math.dist(p, q)
        ox, oy = (q[1] - p[1]) / L, -(q[0] - p[0]) / L         # outward
        d.dim(p, q, -1.6 if True else 1.6, h=0.35)
        if i in st["road"]:                                     # the road along the parcel's front
            w = 7.0
            a2 = (p[0] + ox * 0.8, p[1] + oy * 0.8)
            b2 = (q[0] + ox * 0.8, q[1] + oy * 0.8)
            c2 = (q[0] + ox * (0.8 + w), q[1] + oy * (0.8 + w))
            e2 = (p[0] + ox * (0.8 + w), p[1] + oy * (0.8 + w))
            d.line(a2, b2, "YOL")
            d.line(e2, c2, "YOL")
            mid = ((a2[0] + c2[0]) / 2, (a2[1] + c2[1]) / 2)
            _dash(d, ((a2[0] + e2[0]) / 2, (a2[1] + e2[1]) / 2), ((b2[0] + c2[0]) / 2, (b2[1] + c2[1]) / 2), "YOL", 2, 1.5)
            d.text((mid[0], mid[1] + 0.8), "YOL", 0.6, "YOL")
    bu = st["buildable"]
    for i in range(len(bu)):
        _dash(d, bu[i], bu[(i + 1) % len(bu)], "CEKME", 0.5, 0.3)
    # setback distances: from every parcel edge to the nearest corner of the building
    corners = [q for poly in b.polys for q in poly]
    for i in range(n):
        p, q = bd[i], bd[(i + 1) % n]
        L = math.dist(p, q)
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        best = None
        for c in corners:
            t = (c[0] - p[0]) * ux + (c[1] - p[1]) * uy
            if not 0 <= t <= L:
                continue
            dist = abs((c[0] - p[0]) * uy - (c[1] - p[1]) * ux)
            if best is None or dist < best[0]:
                best = (dist, c, (p[0] + ux * t, p[1] + uy * t))
        if best and best[0] > 0.2:
            dist, c, foot = best
            d.line(foot, c, "OLCU")
            mid = ((foot[0] + c[0]) / 2, (foot[1] + c[1]) / 2)
            d.text((mid[0] + 0.3, mid[1] + 0.3), f"{dist:.2f}", 0.35, "OLCU", "left")
    # the building: footprint filled lightly by its outline, upper floors, roof and its lines
    for k, poly in enumerate(b.polys):
        d.poly(poly, "DUVAR", weight=2 if k == 0 else 1)
    if b.roof_type == "flat":
        d.poly(b.polys[-1], "CATI")
    else:
        d.poly(b.eave, "CATI")
        for a2, b2, _k in b.roof_lines():
            d.line(a2, b2, "CATI")
    door = [(w, o) for w in b.levels[0].walls for o in w.openings if o.kind == "entrance"]
    if door:
        w, o = door[0]
        pt = w.point(o.u, 0)
        tip = (pt[0] + w.outward[0] * 0.4, pt[1] + w.outward[1] * 0.4)
        tail = (pt[0] + w.outward[0] * 3.0, pt[1] + w.outward[1] * 3.0)
        d.line(tail, tip, "YAZI", 2)
        ox, oy = w.outward
        px, py = -oy, ox
        d.poly([tip, (tip[0] + ox * 0.6 + px * 0.3, tip[1] + oy * 0.6 + py * 0.3),
                (tip[0] + ox * 0.6 - px * 0.3, tip[1] + oy * 0.6 - py * 0.3)], "YAZI", fill=True)
        d.text((tail[0] + px * 0.2, tail[1] + oy * 0.6), "GİRİŞ", 0.45, "YAZI")
    cx = (b.x0 + b.x1) / 2
    cy = (b.y0 + b.y1) / 2
    d.text((cx, cy), f"{b.floors} KAT", 0.5, "YAZI")
    d.text((cx, cy - 0.8), "±0.00", 0.35, "YAZI")
    xs = [p[0] for p in bd]
    ys = [p[1] for p in bd]
    _north_rotated(d, (max(xs) + 4.5, max(ys) + 1.0), st["north"])
    rows = [("✓ " if ok else "✗ ") + text for ok, text in b.site_report()]
    sb = sorted(set(round(v, 2) for v in st["setbacks"]))
    rows.append("Çekme mesafeleri: " + ", ".join(f"{v:g} m" for v in sb))
    x_t = max(xs) + 2.5
    d.text((x_t, min(ys) + 3.0 + 0.6 * len(rows)), upper(st.get("name") or "PARSEL"), 0.45, "YAZI", "left")
    for k, row in enumerate(rows):
        d.text((x_t, min(ys) + 2.6 + 0.6 * (len(rows) - k - 1)), row, 0.32, "YAZI", "left")
    low = min(ys) - (11.0 if st["road"] else 4.0)            # below the road, never across it
    d.text(((min(xs) + max(xs)) / 2, low), f"VAZİYET PLANI   ÖLÇEK 1/{d.scale}", 0.8, "YAZI")
    return d


def drawing_set(plan: dict) -> list[Drawing]:
    b = Building(plan)
    cuts = section_lines(b)
    out = [site_plan(b)] if b.site else []
    seen = []
    drawn = []
    for level in range(b.floors):
        rooms = b.rooms_of(level)
        key = (level == 0, level == b.floors - 1 and b.floors > 1, repr(rooms))
        if level not in (0, b.floors - 1) and key in seen:
            continue
        seen.append(key)
        fp = floor_plan(b, level, cuts)
        out.append(fp)
        drawn.append((level, fp.title.replace(" PLANI", "")))
    if plan.get("services", True) is not False:            # interiors: furniture, ceiling, electrical/lighting
        from core import arch_interior as ai
        for level, floor_name in drawn:                     # the same floors the plans show (a normal floor once)
            if not b.rooms_of(level):
                continue
            if plan.get("furniture", True) is not False:
                out.append(ai.furniture_plan(b, level, floor_name))
            out.append(ai.ceiling_plan(b, level, floor_name))
            out.append(ai.electrical_plan(b, level, floor_name))
    out += [section(b, "A"), section(b, "B")]
    out += [elevation(b, s) for s in SIDES]
    out += [roof_plan(b), area_table(b)]
    return out


# ── DXF (AutoCAD R12, opens in every AutoCAD and CAD program) ───────────────
def _g(code, value):
    return f"{code}\n{value}\n"


def _dxf_header():
    s = _g(0, "SECTION") + _g(2, "HEADER")
    s += _g(9, "$ACADVER") + _g(1, "AC1009") + _g(9, "$DWGCODEPAGE") + _g(3, "ANSI_1254")
    s += _g(9, "$INSBASE") + _g(10, 0.0) + _g(20, 0.0) + _g(30, 0.0)
    s += _g(9, "$LUNITS") + _g(70, 2) + _g(9, "$LUPREC") + _g(70, 2)
    s += _g(0, "ENDSEC")
    s += _g(0, "SECTION") + _g(2, "TABLES")
    s += _g(0, "TABLE") + _g(2, "LTYPE") + _g(70, 2)
    s += _g(0, "LTYPE") + _g(2, "CONTINUOUS") + _g(70, 0) + _g(3, "Solid line") + _g(72, 65) + _g(73, 0) + _g(40, 0.0)
    s += (_g(0, "LTYPE") + _g(2, "DASHED") + _g(70, 0) + _g(3, "__ __ __") + _g(72, 65) + _g(73, 2) + _g(40, 0.75)
          + _g(49, 0.5) + _g(49, -0.25))
    s += _g(0, "ENDTAB")
    s += _g(0, "TABLE") + _g(2, "LAYER") + _g(70, len(LAYERS) + 1)
    s += _g(0, "LAYER") + _g(2, "0") + _g(70, 0) + _g(62, 7) + _g(6, "CONTINUOUS")
    for name, color in LAYERS.items():
        lt = "DASHED" if name in ("AKS", "KESIT") else "CONTINUOUS"
        s += _g(0, "LAYER") + _g(2, name) + _g(70, 0) + _g(62, color) + _g(6, lt)
    s += _g(0, "ENDTAB")
    s += _g(0, "TABLE") + _g(2, "STYLE") + _g(70, 1)
    s += (_g(0, "STYLE") + _g(2, "STANDARD") + _g(70, 0) + _g(40, 0.0) + _g(41, 1.0) + _g(50, 0.0) + _g(71, 0)
          + _g(42, 0.25) + _g(3, "arial.ttf") + _g(4, ""))
    s += _g(0, "ENDTAB")
    s += _g(0, "ENDSEC")
    return s


def _dxf_entities(d: Drawing, ox=0.0, oy=0.0):
    s = ""
    for kind, layer, data in d.items:
        if kind == "line":
            (a, b, _w) = data
            s += (_g(0, "LINE") + _g(8, layer) + _g(10, a[0] + ox) + _g(20, a[1] + oy) + _g(30, 0.0)
                  + _g(11, b[0] + ox) + _g(21, b[1] + oy) + _g(31, 0.0))
        elif kind == "poly":
            pts, closed, fill, _w = data
            if fill and len(pts) == 4:
                p = pts
                s += _g(0, "SOLID") + _g(8, layer)
                for code, q in ((10, p[0]), (11, p[1]), (12, p[3]), (13, p[2])):
                    s += _g(code, q[0] + ox) + _g(code + 10, q[1] + oy) + _g(code + 20, 0.0)
            elif fill and len(pts) > 4:                       # fan of triangles (stairs, roofs: simple polygons)
                for k in range(1, len(pts) - 1):
                    tri = (pts[0], pts[k], pts[k + 1], pts[k + 1])
                    s += _g(0, "SOLID") + _g(8, layer)
                    for code, q in zip((10, 11, 12, 13), tri):
                        s += _g(code, q[0] + ox) + _g(code + 10, q[1] + oy) + _g(code + 20, 0.0)
            s += _g(0, "POLYLINE") + _g(8, layer) + _g(66, 1) + _g(10, 0.0) + _g(20, 0.0) + _g(30, 0.0) + _g(70, 1 if closed else 0)
            for q in pts:
                s += _g(0, "VERTEX") + _g(8, layer) + _g(10, q[0] + ox) + _g(20, q[1] + oy) + _g(30, 0.0)
            s += _g(0, "SEQEND") + _g(8, layer)
        elif kind == "arc":
            (c, r, a0, a1) = data
            s += (_g(0, "ARC") + _g(8, layer) + _g(10, c[0] + ox) + _g(20, c[1] + oy) + _g(30, 0.0) + _g(40, r)
                  + _g(50, a0 % 360) + _g(51, a1 % 360))
        elif kind == "circle":
            (c, r, _fill) = data
            s += _g(0, "CIRCLE") + _g(8, layer) + _g(10, c[0] + ox) + _g(20, c[1] + oy) + _g(30, 0.0) + _g(40, r)
        elif kind == "text":
            (p, text, h, align, rot) = data
            halign = {"left": 0, "center": 1, "right": 2}[align]
            s += (_g(0, "TEXT") + _g(8, layer) + _g(10, p[0] + ox) + _g(20, p[1] + oy) + _g(30, 0.0) + _g(40, h)
                  + _g(1, text) + _g(50, rot) + _g(7, "STANDARD") + _g(72, halign) + _g(73, 2)
                  + _g(11, p[0] + ox) + _g(21, p[1] + oy) + _g(31, 0.0))
    return s


def layout(drawings, gap=6.0, per_row=4):
    """Where each drawing sits in model space: rows of drawings, like a drawing board."""
    places, x, y, row_h, n = [], 0.0, 0.0, 0.0, 0
    for d in drawings:
        x0, y0, x1, y1 = d.bounds()
        w, h = x1 - x0, y1 - y0
        if n and n % per_row == 0:
            x, y, row_h = 0.0, y - row_h - gap, 0.0
        places.append((x - x0, y - y1))                     # top-left of each drawing at (x, y)
        x += w + gap
        row_h = max(row_h, h)
        n += 1
    return places


def _ansi(body: str) -> bytes:
    """In the letters of Windows Turkish; what they do not have (→, ≤) by its number, as AutoCAD writes it, instead of a "?"."""
    try:
        return body.encode("cp1254")
    except UnicodeEncodeError:
        out = bytearray()
        for c in body:
            try:
                out += c.encode("cp1254")
            except UnicodeEncodeError:
                units = c.encode("utf-16-be")
                out += "".join(f"\\U+{units[i]:02X}{units[i + 1]:02X}" for i in range(0, len(units), 2)).encode("ascii")
        return bytes(out)


def write_dxf(drawings, path: Path) -> Path:
    path = Path(path)
    body = _dxf_header() + _g(0, "SECTION") + _g(2, "ENTITIES")
    for d, (ox, oy) in zip(drawings, layout(drawings)):
        body += _dxf_entities(d, ox, oy)
    body += _g(0, "ENDSEC") + _g(0, "EOF")
    path.write_bytes(_ansi(body))
    return path


# ── 3D DXF: walls with their openings, slabs, roof (3DFACE) ──────────────────


def _wall_boxes(w: WallLine, z0, h):
    """A wall as boxes in its own frame, with holes where the openings are."""
    out = []
    for u0, u1 in _solid_spans(w, None):
        out.append((u0, u1, 0.0, h))
    for o in w.openings:
        u0, u1 = o.u - o.width / 2, o.u + o.width / 2
        if o.bottom > 0:
            out.append((u0, u1, 0.0, o.bottom))
        if o.bottom + o.height < h:
            out.append((u0, u1, o.bottom + o.height, h))
    faces = []
    d = w.dir
    n = (d[1], -d[0])
    for u0, u1, za, zb in out:
        corners = [(w.a[0] + d[0] * u + n[0] * s, w.a[1] + d[1] * u + n[1] * s) for u, s in
                   ((u0, -w.t / 2), (u1, -w.t / 2), (u1, w.t / 2), (u0, w.t / 2))]
        bottom = [(x, y, z0 + za) for x, y in corners]
        top = [(x, y, z0 + zb) for x, y in corners]
        faces += [bottom, top]
        for k in range(4):
            a, b2 = corners[k], corners[(k + 1) % 4]
            faces.append([(a[0], a[1], z0 + za), (b2[0], b2[1], z0 + za), (b2[0], b2[1], z0 + zb), (a[0], a[1], z0 + zb)])
    return faces


def _prism(poly, z0, z1):
    faces = []
    for a, b2, c in triangulate(poly):
        faces.append([(a[0], a[1], z0), (b2[0], b2[1], z0), (c[0], c[1], z0), (c[0], c[1], z0)])
        faces.append([(a[0], a[1], z1), (b2[0], b2[1], z1), (c[0], c[1], z1), (c[0], c[1], z1)])
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        faces.append([(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)])
    return faces


def _rect_roof_faces(b, r, along_x=None):
    x0, y0, x1, y1 = r
    zt = b.top
    tp = math.tan(math.radians(b.pitch))
    hw, hd = (x1 - x0) / 2, (y1 - y0) / 2
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    e = [(x0, y0, zt), (x1, y0, zt), (x1, y1, zt), (x0, y1, zt)]
    if along_x is None:
        along_x = (x1 - x0) >= (y1 - y0)
    if along_x:
        zr = zt + hd * tp
        rr = max(hw - (hd if b.roof_type == "hip" else 0), 0)
        r0, r1 = (cx - rr, cy, zr), (cx + rr, cy, zr)
        return [[e[0], e[1], r1, r0], [e[2], e[3], r0, r1], [e[1], e[2], r1, r1], [e[3], e[0], r0, r0]]
    zr = zt + hw * tp
    rr = max(hd - (hw if b.roof_type == "hip" else 0), 0)
    r0, r1 = (cx, cy - rr, zr), (cx, cy + rr, zr)
    return [[e[1], e[2], r1, r0], [e[3], e[0], r0, r1], [e[0], e[1], r0, r0], [e[2], e[3], r1, r1]]


def _shed_faces(b):
    """The single slope's top; the space under it is one of the building's parts (plugins/_arch_parts.py)."""
    e = b.eave if area2(b.eave) > 0 else b.eave[::-1]
    return [([(x, y, b.shed_z(x, y)) for x, y in [t[0], t[1], t[2], t[2]]], "CATI") for t in triangulate(e)]


def model_faces(b: Building):
    faces = []
    if b.cellar:
        faces += [(f, "DOSEME") for f in _prism(b.cellar.polys[0], b.cellar.base, b.cellar.base + b.ts)]
    for level in range(b.floors + 1):
        z = level * b.fh
        faces += [(f, "DOSEME") for poly in b.slab_pieces(level) for f in _prism(poly, z, z + b.ts)]
    whole = b
    for b, f in whole.all_levels():
        for w in f.walls:
            faces += [(q, "DUVAR") for q in _wall_boxes(w, f.z, b.wall_h)]
        for rect in _balcony_rects(b, f.level):
            faces += [(q, "BALKON") for q in _prism(rect if area2(rect) > 0 else rect[::-1], f.level * b.fh, f.level * b.fh + b.ts)]
    b = whole
    for k, p, q in b.terrace_edges():
        z = k * b.fh + b.ts
        faces.append(([(p[0], p[1], z), (q[0], q[1], z), (q[0], q[1], z + 1.0), (p[0], p[1], z + 1.0)], "DUVAR"))
    if b.roof_type == "flat":
        faces += [(q, "CATI") for q in _prism(b.polys[-1], b.top, b.top + 0.12)]
        for i in range(len(b.polys[-1])):
            p, q = b.polys[-1][i], b.polys[-1][(i + 1) % len(b.polys[-1])]
            faces.append(([(p[0], p[1], b.top), (q[0], q[1], b.top), (q[0], q[1], b.top + 1.02), (p[0], p[1], b.top + 1.02)], "DUVAR"))
    elif b.roof_type == "shed":
        faces += _shed_faces(b)
    else:
        for r, along in zip(b.roof_rects, b.roof_along):
            faces += [(q, "CATI") for q in _rect_roof_faces(b, r, along)]
    return faces


def write_dxf_3d(plan: dict, path: Path) -> Path:
    b = Building(plan)
    body = _dxf_header() + _g(0, "SECTION") + _g(2, "ENTITIES")
    from plugins import _arch_parts as extra
    more = []
    for p in extra.parts(b, outdoor=True):
        layer = "CATI" if p.kind in ("solar", "baca", "isiklik", "sacak") else "BALKON"
        for f in p.faces():                                        # a 3DFACE has four corners: longer outlines go as triangles
            if len(f) <= 4:
                more.append((f + f[-1:] if len(f) == 3 else f, layer))
            else:
                more += [([f[0], f[i], f[i + 1], f[i + 1]], layer) for i in range(1, len(f) - 1)]
    for quad, layer in model_faces(b) + more:
        body += _g(0, "3DFACE") + _g(8, layer)
        for k, p in enumerate(quad):
            body += _g(10 + k, p[0]) + _g(20 + k, p[1]) + _g(30 + k, p[2])
    body += _g(0, "ENDSEC") + _g(0, "EOF")
    Path(path).write_bytes(_ansi(body))
    return Path(path)


# ── PNG / PDF ────────────────────────────────────────────────────────────────
INK = {"DUVAR": (20, 20, 20), "PENCERE": (0, 110, 160), "KAPI": (0, 120, 60), "MERDIVEN": (120, 40, 140),
       "OLCU": (180, 30, 30), "YAZI": (20, 20, 20), "KESIT": (200, 20, 20), "CATI": (150, 80, 20), "AKS": (140, 140, 140),
       "DOSEME": (40, 40, 40), "BALKON": (30, 60, 160), "ZEMIN": (90, 90, 90), "GORUNUS": (30, 30, 30), "CERCEVE": (20, 20, 20),
       "MOBILYA": (110, 110, 110), "TAVAN": (130, 130, 130), "AYDINLATMA": (200, 140, 0), "ELEKTRIK": (200, 30, 30),
       "LINYE": (150, 60, 160), "PARSEL": (0, 120, 60), "CEKME": (200, 40, 40), "YOL": (120, 120, 120)}


def _font(px):
    from PIL import ImageFont
    for name in ("arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        try:
            return ImageFont.truetype(name, max(6, int(px)))
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=max(6, int(px)))
    except TypeError:
        return ImageFont.load_default()


def render(d: Drawing, px_per_m: float = 60, margin: int = 60, title_block: dict | None = None):
    """The drawing as a PIL image (white paper)."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = d.bounds()
    W = int((x1 - x0) * px_per_m) + 2 * margin
    H = int((y1 - y0) * px_per_m) + 2 * margin + (90 if title_block else 0)
    img = Image.new("RGB", (max(W, 200), max(H, 200)), (255, 255, 255))
    g = ImageDraw.Draw(img)
    P = lambda p: (margin + (p[0] - x0) * px_per_m, margin + (y1 - p[1]) * px_per_m)
    for kind, layer, data in d.items:
        ink = INK.get(layer, (0, 0, 0))
        if kind == "line":
            a, b, w = data
            g.line([P(a), P(b)], fill=ink, width=max(1, int(w * px_per_m / 60)))
        elif kind == "poly":
            pts, closed, fill, w = data
            q = [P(p) for p in pts]
            if fill and len(q) >= 3:
                g.polygon(q, fill=tuple(int(c * 0.9) for c in ink) if layer != "DUVAR" else (35, 35, 35))
            if closed and len(q) >= 2:
                q = q + [q[0]]
            if len(q) >= 2:
                g.line(q, fill=ink, width=max(1, int(w * px_per_m / 60)))
        elif kind == "arc":
            c, r, a0, a1 = data
            box = [P((c[0] - r, c[1] + r)), P((c[0] + r, c[1] - r))]
            g.arc(box, start=-a1, end=-a0, fill=ink, width=1)
        elif kind == "circle":
            c, r, fill = data
            box = [P((c[0] - r, c[1] + r)), P((c[0] + r, c[1] - r))]
            g.ellipse(box, outline=ink, fill=ink if fill else None)
        elif kind == "text":
            p, text, h, align, rot = data
            f = _font(h * px_per_m * 1.25)
            pos = P(p)
            if abs(rot) > 1:
                tw = int(g.textlength(text, font=f)) + 4
                th = int(h * px_per_m * 1.6) + 4
                tile = Image.new("RGBA", (tw, th), (255, 255, 255, 0))
                ImageDraw.Draw(tile).text((tw / 2, th / 2), text, font=f, fill=ink, anchor="mm")
                tile = tile.rotate(rot, expand=True)
                img.paste(tile, (int(pos[0] - tile.width / 2), int(pos[1] - tile.height / 2)), tile)
            else:
                anchor = {"left": "lm", "center": "mm", "right": "rm"}[align]
                g.text(pos, text, font=f, fill=ink, anchor=anchor)
    if title_block:
        _title_block(img, title_block)
    return img


def _title_block(img, info):
    from PIL import ImageDraw
    g = ImageDraw.Draw(img)
    w, h = img.size
    top = h - 80
    g.rectangle([10, top, w - 10, h - 10], outline=(0, 0, 0), width=2)
    cols = [("PROJE", info.get("project", "")), ("PAFTA", info.get("sheet", "")), ("ÖLÇEK", info.get("scale", "")),
            ("MİMAR", info.get("architect", "")), ("ÇİZEN", "FRIDAY"), ("TARİH", info.get("date", ""))]
    cw = (w - 20) / len(cols)
    small, big = _font(12), _font(18)
    for k, (head, val) in enumerate(cols):
        x = 10 + k * cw
        if k:
            g.line([(x, top), (x, h - 10)], fill=(0, 0, 0), width=1)
        g.text((x + 8, top + 8), head, font=small, fill=(90, 90, 90))
        g.text((x + 8, top + 30), str(val)[:40], font=big, fill=(0, 0, 0))


def write_png(d: Drawing, path: Path, px_per_m: float = 60) -> Path:
    render(d, px_per_m).save(path)
    return Path(path)


A3 = (4961, 3508)            # A3 landscape at 300 dpi


def write_pdf(drawings, path: Path, info: dict) -> Path:
    """One A3 sheet per drawing at 1/100 (1/200 when it would not fit), with the title block."""
    from PIL import Image
    path = Path(path)
    part = path.with_name(path.name + ".part")               # the finished file appears whole
    part.unlink(missing_ok=True)
    for k, d in enumerate(drawings, 1):
        x0, y0, x1, y1 = d.bounds()
        scale = 100
        for s in (50, 100, 200, 500):
            px = 300 / 25.4 * 1000 / s           # pixels per metre at 300 dpi
            if (x1 - x0) * px + 240 <= A3[0] and (y1 - y0) * px + 480 <= A3[1]:
                scale = s
                break
        px = 300 / 25.4 * 1000 / scale
        said = Drawing(d.title, scale)                    # the sheet says the scale it is printed at
        said.items = [(kind, layer, (data[0], data[1].replace(f"ÖLÇEK 1/{d.scale}", f"ÖLÇEK 1/{scale}"), *data[2:])) if kind == "text" else (kind, layer, data)
                      for kind, layer, data in d.items]
        img = render(said, px, margin=120, title_block={**info, "sheet": f"{k:02d} — {d.title}", "scale": f"1/{scale}"})
        page = Image.new("RGB", A3, (255, 255, 255))
        img.thumbnail(A3)
        page.paste(img, ((A3[0] - img.width) // 2, (A3[1] - img.height) // 2))
        page.save(part, "PDF", resolution=300, append=k > 1)     # one sheet in memory at a time: each is 52 MB
        img.close()
        page.close()
    part.replace(path)
    return path
