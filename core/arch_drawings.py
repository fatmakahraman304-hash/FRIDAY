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
from dataclasses import dataclass, field
from pathlib import Path

# ── layers: name → AutoCAD colour index ──────────────────────────────────────
LAYERS = {"DUVAR": 7, "PENCERE": 4, "KAPI": 3, "MERDIVEN": 6, "OLCU": 1, "YAZI": 7, "KESIT": 1, "CATI": 30,
          "AKS": 8, "DOSEME": 7, "BALKON": 5, "ZEMIN": 8, "GORUNUS": 7, "CERCEVE": 7}
SIDES = ("front", "back", "left", "right")
SIDE_TR = {"front": "ÖN", "back": "ARKA", "left": "SOL", "right": "SAĞ"}


# ── the building, as the 3D engine builds it ─────────────────────────────────
@dataclass
class Opening:
    u: float
    width: float
    bottom: float
    height: float
    kind: str               # window | entrance | balcony | door


@dataclass
class WallLine:
    a: tuple
    b: tuple
    t: float
    side: str = ""           # front/back/left/right for the facade, "" inside
    openings: list = field(default_factory=list)

    @property
    def length(self):
        return math.dist(self.a, self.b)

    @property
    def dir(self):
        L = self.length or 1.0
        return ((self.b[0] - self.a[0]) / L, (self.b[1] - self.a[1]) / L)

    def point(self, u, off=0.0):
        d = self.dir
        n = (d[1], -d[0])
        return (self.a[0] + d[0] * u + n[0] * off, self.a[1] + d[1] * u + n[1] * off)

    def add(self, u, width, bottom, height, kind, wall_h):
        """The Blender engine's Wall.add, rule for rule."""
        u = min(max(u, width / 2 + 0.15), self.length - width / 2 - 0.15)
        if width + 0.3 > self.length or bottom + height > wall_h - 0.05:
            return None
        for o in self.openings:
            if abs(o.u - u) < (o.width + width) / 2 + 0.2:
                return None
        self.openings.append(Opening(u, width, bottom, height, kind))
        return u


@dataclass
class Floor:
    level: int
    z: float                 # top of the slab below (finished floor)
    walls: list
    rooms: list
    stairs_up: bool


class Building:
    def __init__(self, plan: dict):
        p = dict(plan or {})
        self.plan = p
        self.name = str(p.get("name") or "Bina")
        self.W, self.D = float(p.get("width", 12)), float(p.get("depth", 9))
        self.floors = max(1, int(p.get("floors", 2)))
        self.fh = float(p.get("floor_height", 3.0))
        self.t, self.ti, self.ts = float(p.get("wall", 0.25)), float(p.get("inner_wall", 0.12)), float(p.get("slab", 0.2))
        self.wall_h = self.fh - self.ts
        self.win = {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 3.2, "sides": list(SIDES)}
        self.win.update(p.get("windows") or {})
        self.ent = {"side": "front", "x": 0.0, "width": 1.6, "height": 2.5, "canopy": True}
        self.ent.update(p.get("entrance") or {})
        self.bal = p.get("balconies") or {}
        self.stairs = (p.get("stairs") or {}).get("rect")
        roof = p.get("roof") or {}
        self.roof_type = str(roof.get("type", "gable"))
        self.pitch = float(roof.get("pitch", 30))
        self.overhang = float(roof.get("overhang", 0.5))
        self.top = self.floors * self.fh + self.ts      # where the roof sits
        self.levels = [self._floor(k) for k in range(self.floors)]

    def rooms_of(self, level):
        return (self.plan.get("floor_rooms") or {}).get(str(level)) or self.plan.get("rooms") or []

    def _sides(self):
        W, D, t = self.W, self.D, self.t
        return {"front": ((-W / 2, -D / 2 + t / 2), (W / 2, -D / 2 + t / 2)),
                "back": ((W / 2, D / 2 - t / 2), (-W / 2, D / 2 - t / 2)),
                "left": ((-W / 2 + t / 2, D / 2 - t), (-W / 2 + t / 2, -D / 2 + t)),
                "right": ((W / 2 - t / 2, -D / 2 + t), (W / 2 - t / 2, D / 2 - t))}

    def _floor(self, level):
        walls = []
        ent, bal, win = self.ent, self.bal, self.win
        positions = [float(x) for x in (bal.get("positions") or [])] if bal else []
        for side, (a, b) in self._sides().items():
            w = WallLine(a, b, self.t, side)
            if level == 0 and side == ent["side"]:
                x = float(ent["x"])
                u = (x - a[0]) if side == "front" else (a[0] - x) if side == "back" else (x - a[1]) if side == "right" else (a[1] - x)
                w.add(u, float(ent["width"]), 0.0, min(float(ent["height"]), self.wall_h - 0.3), "entrance", self.wall_h)
            if bal and side == bal.get("side", "front") and level >= int(bal.get("from_floor", 1)):
                for x in positions:
                    u = (x - a[0]) if side == "front" else (a[0] - x) if side == "back" else (x - a[1]) if side == "right" else (a[1] - x)
                    w.add(u, 0.95, 0.0, 2.2, "balcony", self.wall_h)
            if side in win["sides"]:
                n = max(1, int((w.length - 0.8) // float(win["spacing"])))
                step = w.length / n
                for k in range(n):
                    w.add(step * (k + 0.5), float(win["width"]), float(win["sill"]), float(win["height"]), "window", self.wall_h)
            walls.append(w)
        rooms = self.rooms_of(level)
        for a, b, _names in interior_segments(rooms, self.W, self.D, self.t):
            w = WallLine(a, b, self.ti, "")
            if w.length > 1.4:
                w.add(w.length / 2, 0.9, 0.0, 2.1, "door", self.wall_h)
            walls.append(w)
        return Floor(level, level * self.fh + self.ts, walls, rooms, bool(self.stairs) and level < self.floors - 1)

    # roof surface height over a point (None outside the roof)
    def roof_z(self, x, y):
        o = self.overhang
        hw, hd = self.W / 2 + o, self.D / 2 + o
        if abs(x) > hw + 1e-9 or abs(y) > hd + 1e-9:
            return None
        if self.roof_type == "flat":
            return self.top + 0.12
        tp = math.tan(math.radians(self.pitch))
        along_x = self.W >= self.D
        if self.roof_type == "hip":
            return self.top + tp * min(hd - abs(y), hw - abs(x))
        return self.top + tp * ((hd - abs(y)) if along_x else (hw - abs(x)))

    def ridge_height(self):
        o = self.overhang
        if self.roof_type == "flat":
            return self.top + 0.12 + 0.9
        span = (self.D / 2 + o) if self.W >= self.D else (self.W / 2 + o)
        return self.top + span * math.tan(math.radians(self.pitch))


def interior_segments(rooms, W, D, t_out):
    """The Blender engine's _interior_segments, unchanged: room edges that are not on the facade, merged."""
    inner_x0, inner_x1, inner_y0, inner_y1 = -W / 2 + t_out, W / 2 - t_out, -D / 2 + t_out, D / 2 - t_out
    horiz, vert = {}, {}
    for r in rooms:
        x0, y0, x1, y1 = (float(v) for v in r["rect"])
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        for y in (y0, y1):
            if abs(y - inner_y0) > 0.3 and abs(y - inner_y1) > 0.3 and abs(y + D / 2) > 0.3 and abs(y - D / 2) > 0.3:
                horiz.setdefault(round(y, 2), []).append((max(x0, inner_x0), min(x1, inner_x1), r["name"]))
        for x in (x0, x1):
            if abs(x - inner_x0) > 0.3 and abs(x - inner_x1) > 0.3 and abs(x + W / 2) > 0.3 and abs(x - W / 2) > 0.3:
                vert.setdefault(round(x, 2), []).append((max(y0, inner_y0), min(y1, inner_y1), r["name"]))

    def merge(spans):
        out = []
        for a, b, n in sorted(spans):
            if b - a < 0.3:
                continue
            if out and a <= out[-1][1] + 0.05:
                out[-1] = (out[-1][0], max(out[-1][1], b), out[-1][2] + [n])
            else:
                out.append((a, b, [n]))
        return out
    segs = []
    for y, spans in horiz.items():
        for a, b, names in merge(spans):
            segs.append(((a, y), (b, y), names))
    for x, spans in vert.items():
        for a, b, names in merge(spans):
            segs.append(((x, a), (x, b), names))
    return segs


def net_area(room, b: Building) -> float:
    """Room area inside its walls: half an inner wall comes off every edge that is not a facade."""
    x0, y0, x1, y1 = (float(v) for v in room["rect"])
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    ix0, ix1, iy0, iy1 = -b.W / 2 + b.t, b.W / 2 - b.t, -b.D / 2 + b.t, b.D / 2 - b.t
    h = b.ti / 2
    x0 = max(x0, ix0) + (0 if abs(x0 - ix0) <= 0.3 or x0 <= ix0 else h)
    x1 = min(x1, ix1) - (0 if abs(x1 - ix1) <= 0.3 or x1 >= ix1 else h)
    y0 = max(y0, iy0) + (0 if abs(y0 - iy0) <= 0.3 or y0 <= iy0 else h)
    y1 = min(y1, iy1) - (0 if abs(y1 - iy1) <= 0.3 or y1 >= iy1 else h)
    return max(0.0, (x1 - x0) * (y1 - y0))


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
                w = len(s) * h * 0.6
                xs += [x - w / 2, x + w / 2]; ys += [y - h, y + h]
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
    W, D, t = b.W, b.D, b.t
    for w in f.walls:
        for u0, u1 in _solid_spans(w, CUT_HEIGHT):
            d.poly(_wall_strip(w, u0, u1), "DUVAR", fill=True)
        for o in w.openings:
            u0, u1 = o.u - o.width / 2, o.u + o.width / 2
            if o.kind == "window" and not (o.bottom <= CUT_HEIGHT <= o.bottom + o.height):
                d.poly(_wall_strip(w, u0, u1), "DUVAR", fill=True)
                continue
            for u in (u0, u1):                                       # jambs
                d.line(w.point(u, -w.t / 2), w.point(u, w.t / 2), "DUVAR")
            if o.kind == "window":
                for off in (-w.t / 2, -0.03, 0.03, w.t / 2):
                    d.line(w.point(u0, off), w.point(u1, off), "PENCERE")
            else:
                _door(d, w, o, inward=-1 if w.side else 1)
    # facade outline closes the corners
    d.poly([(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)], "DUVAR")
    d.poly([(-W / 2 + t, -D / 2 + t), (W / 2 - t, -D / 2 + t), (W / 2 - t, D / 2 - t), (-W / 2 + t, D / 2 - t)], "DUVAR")
    _balconies_plan(b, level, d)
    if b.stairs and (level < b.floors - 1 or level > 0):
        _stairs_plan(b, d, up=f.stairs_up)
    for r in f.rooms:
        x0, y0, x1, y1 = (float(v) for v in r["rect"])
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        h = 0.28 if min(abs(x1 - x0), abs(y1 - y0)) > 2.2 else 0.2
        d.text((c[0], c[1] + h * 0.7), str(r.get("name", "")).upper(), h, "YAZI")
        d.text((c[0], c[1] - h * 0.8), f"{net_area(r, b):.2f} m²", h * 0.8, "YAZI")
    if level == 0:
        ex = float(b.ent.get("x", 0))
        at = {"front": (ex, -D / 2 - 0.9), "back": (ex, D / 2 + 0.9), "left": (-W / 2 - 0.9, ex),
              "right": (W / 2 + 0.9, ex)}.get(b.ent.get("side", "front"), (ex, -D / 2 - 0.9))
        d.text(at, "GİRİŞ", 0.3, "YAZI")
    _plan_dims(b, f, d)
    _north(d, (W / 2 + 2.4, D / 2 + 1.2))
    for label, (p, q) in (cuts or {}).items():
        _cut_mark(d, label, p, q)
    d.text((0, -D / 2 - 3.6), f"{name}   ÖLÇEK 1/{d.scale}   " + ("±0.00" if level == 0 else f"+{f.z - b.ts:.2f}"),
           0.4, "YAZI")
    return d


def _same_floor(b, l1, l2):
    return b.rooms_of(l1) == b.rooms_of(l2)


def _door(d, w: WallLine, o: Opening, inward=-1):
    """Leaf and swing: hinged at one jamb, opening into the room."""
    u0, u1 = o.u - o.width / 2, o.u + o.width / 2
    side = inward * w.t / 2
    hinge = w.point(u0, side)
    dirx, diry = w.dir
    nx, ny = (diry, -dirx)
    nx, ny = nx * inward, ny * inward
    leaf = o.width if o.kind != "entrance" or o.width <= 1.2 else o.width / 2
    tip = (hinge[0] + nx * leaf, hinge[1] + ny * leaf)
    d.line(hinge, tip, "KAPI", 2)
    a0 = math.degrees(math.atan2(ny, nx))
    a1 = math.degrees(math.atan2(diry, dirx))
    lo, hi = sorted((a0, a1))
    if hi - lo > 180:
        lo, hi = hi, lo + 360
    d.arc(hinge, leaf, lo, hi, "KAPI")
    if o.kind == "entrance" and o.width > 1.2:                          # double leaf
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
    side = bal.get("side", "front")
    wall = next(w for w in b.levels[level].walls if w.side == side)
    depth, width = float(bal.get("depth", 1.4)), float(bal.get("width", 3.4))
    out = []
    for o in wall.openings:
        if o.kind != "balcony":
            continue
        p0 = wall.point(o.u - width / 2, wall.t / 2 * _out_sign(wall))
        p1 = wall.point(o.u + width / 2, wall.t / 2 * _out_sign(wall))
        n = _outward(wall)
        out.append([p0, p1, (p1[0] + n[0] * depth, p1[1] + n[1] * depth), (p0[0] + n[0] * depth, p0[1] + n[1] * depth)])
    return out


def _outward(w: WallLine):
    return {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}[w.side]


def _out_sign(w: WallLine):
    d = w.dir
    n = (d[1], -d[0])
    o = _outward(w)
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


def _stairs_plan(b, d, up=True):
    x0, y0, x1, y1 = (float(v) for v in b.stairs)
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    d.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "MERDIVEN")
    n = max(2, math.ceil(b.fh / 0.18))
    along_y = (y1 - y0) >= (x1 - x0)
    L = (y1 - y0) if along_y else (x1 - x0)
    run = min(0.30, L / n) if L / n >= 0.24 else L / max(2, n // 2)
    flights = 1 if run * n <= L else 2
    per = n if flights == 1 else math.ceil(n / 2)
    tread = (L - (1.2 if flights == 2 else 0)) / per
    if flights == 2:
        mid = (x0 + x1) / 2 if along_y else (y0 + y1) / 2
        if along_y:
            d.line((mid, y0), (mid, y1 - 1.2), "MERDIVEN")
        else:
            d.line((x0, mid), (x1 - 1.2, mid), "MERDIVEN")
    for k in range(1, per + 1):
        s = (y0 if along_y else x0) + k * tread
        if along_y:
            d.line((x0, s), (x1, s), "MERDIVEN")
        else:
            d.line((s, y0), (s, y1), "MERDIVEN")
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if along_y:
        a, bb = (cx if flights == 1 else (x0 + cx) / 2, y0 + 0.3), (cx if flights == 1 else (x0 + cx) / 2, y1 - 0.4)
    else:
        a, bb = (x0 + 0.3, cy if flights == 1 else (y0 + cy) / 2), (x1 - 0.4, cy if flights == 1 else (y0 + cy) / 2)
    d.line(a, bb, "MERDIVEN")
    ang = math.atan2(bb[1] - a[1], bb[0] - a[0])
    for s in (2.6, -2.6):
        d.line(bb, (bb[0] - 0.25 * math.cos(ang + s / 4), bb[1] - 0.25 * math.sin(ang + s / 4)), "MERDIVEN")
    d.text((cx, cy), "YUKARI" if up else "AŞAĞI", 0.16, "YAZI")


def _plan_dims(b, f, d):
    W, D = b.W, b.D
    d.dim((-W / 2, -D / 2), (W / 2, -D / 2), -2.2)
    d.dim((-W / 2, -D / 2), (-W / 2, D / 2), 2.2)
    front = next(w for w in f.walls if w.side == "front")
    marks = [0.0] + sorted(x for o in front.openings for x in (o.u - o.width / 2, o.u + o.width / 2)) + [front.length]
    for p, q in zip(marks, marks[1:]):
        if q - p > 0.05:
            d.dim((-W / 2 + p, -D / 2), (-W / 2 + q, -D / 2), -1.3, h=0.15)
    left = next(w for w in f.walls if w.side == "left")
    # left wall runs from the back (a) to the front (b): measure from the front
    marks = sorted([0.0, left.length] + [x for o in left.openings for x in (o.u - o.width / 2, o.u + o.width / 2)])
    y_of = lambda u: left.a[1] - u
    for p, q in zip(marks, marks[1:]):
        if q - p > 0.05:
            d.dim((-W / 2, y_of(q)), (-W / 2, y_of(p)), 1.3, h=0.15)


def _north(d, c):
    x, y = c
    d.circle((x, y), 0.6, "YAZI")
    d.poly([(x, y + 0.6), (x - 0.25, y - 0.4), (x, y - 0.15), (x + 0.25, y - 0.4)], "YAZI", fill=True)
    d.text((x, y + 0.95), "K", 0.3, "YAZI")


def _cut_mark(d, label, p, q):
    d.line(p, q, "KESIT")
    for s in (p, q):
        d.circle(s, 0.35, "KESIT")
        d.text((s[0], s[1] - 0.12), label, 0.3, "KESIT")


def section_lines(b: Building):
    """A-A parallel to the front (plane y = c), B-B parallel to the sides (plane x = c): through the stairs when there are."""
    if b.stairs:
        x0, y0, x1, y1 = (float(v) for v in b.stairs)
        cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    else:
        cy, cx = 0.0, 0.0
    m = 1.8
    return {"A": ((-b.W / 2 - m, cy), (b.W / 2 + m, cy)), "B": ((cx, -b.D / 2 - m), (cx, b.D / 2 + m))}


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
    span = b.W if along_x else b.D
    H = lambda p: p[0] if along_x else p[1]                 # horizontal coordinate in the section
    o = b.overhang
    d.line((-span / 2 - 3, 0), (span / 2 + 3, 0), "ZEMIN", 2)
    # slabs
    stair = None
    if b.stairs:
        x0, y0, x1, y1 = (float(v) for v in b.stairs)
        if (min(y0, y1) <= c <= max(y0, y1)) if along_x else (min(x0, x1) <= c <= max(x0, x1)):
            stair = sorted((x0, x1)) if along_x else sorted((y0, y1))
    for level in range(b.floors + 1):
        z = level * b.fh
        gaps = [stair] if stair and 0 < level < b.floors else []
        a = -span / 2
        for g in gaps + [[span / 2, span / 2]]:
            if g[0] > a:
                d.poly([(a, z), (g[0], z), (g[0], z + b.ts), (a, z + b.ts)], "DOSEME", fill=True)
            a = g[1]
    # cut walls: those crossing the plane
    for f in b.levels:
        for w in f.walls:
            (ax, ay), (bx, by) = w.a, w.b
            crosses_axis = (abs(ax - bx) < 1e-6) if along_x else (abs(ay - by) < 1e-6)
            if not crosses_axis:
                continue
            lo, hi = sorted((ay, by)) if along_x else sorted((ax, bx))
            if not (lo - 1e-6 <= c <= hi + 1e-6):
                continue
            pos = ax if along_x else ay
            h0, h1 = pos - w.t / 2, pos + w.t / 2
            # where along the wall is the plane? u from a
            u = abs(c - (ay if along_x else ax))
            holes = [op for op in w.openings if op.u - op.width / 2 <= u <= op.u + op.width / 2]
            z0, z1 = f.z, f.z + b.wall_h
            spans = [(z0, z1)]
            for op in holes:
                new = []
                for s0, s1 in spans:
                    hb, ht = z0 + op.bottom, z0 + op.bottom + op.height
                    if ht <= s0 or hb >= s1:
                        new.append((s0, s1))
                        continue
                    if hb > s0:
                        new.append((s0, hb))
                    if ht < s1:
                        new.append((ht, s1))
                spans = new
                if op.kind == "window":
                    for zz in (z0 + op.bottom, z0 + op.bottom + op.height):
                        d.line((h0, zz), (h1, zz), "PENCERE")
                    d.line((pos, z0 + op.bottom), (pos, z0 + op.bottom + op.height), "PENCERE")
            for s0, s1 in spans:
                d.poly([(h0, s0), (h1, s0), (h1, s1), (h0, s1)], "DUVAR", fill=True)
        # walls seen beyond the plane: their openings as thin outlines
        for w in f.walls:
            if not w.side:
                continue
            (ax, ay), (bx, by) = w.a, w.b
            parallel = abs(ay - by) < 1e-6 if along_x else abs(ax - bx) < 1e-6
            beyond = (ay > c) if along_x else (ax > c)
            if not (parallel and beyond):
                continue
            for op in w.openings:
                p0, p1 = _opening_span(w, op)
                h_a, h_b = sorted((H(p0), H(p1)))
                d.poly([(h_a, f.z + op.bottom), (h_b, f.z + op.bottom), (h_b, f.z + op.bottom + op.height),
                        (h_a, f.z + op.bottom + op.height)], "GORUNUS")
    # stairs profile
    if stair:
        x0, y0, x1, y1 = (float(v) for v in b.stairs)
        flight_along = (abs(y1 - y0) >= abs(x1 - x0))
        n = max(2, math.ceil(b.fh / 0.18))
        rise = b.fh / n
        for level in range(b.floors - 1):
            zb = level * b.fh + b.ts
            s0, s1 = stair
            if flight_along != along_x:                      # the flight crosses the plane: a stepped block
                d.poly([(s0, zb), (s1, zb), (s1, zb + b.fh), (s0, zb + b.fh)], "MERDIVEN")
                for k in range(1, n):
                    d.line((s0, zb + k * rise), (s1, zb + k * rise), "MERDIVEN")
            else:
                tread = (s1 - s0) / n
                pts = [(s0, zb)]
                for k in range(n):
                    pts += [(s0 + k * tread, zb + (k + 1) * rise), (s0 + (k + 1) * tread, zb + (k + 1) * rise)]
                pts += [(s1, zb)]
                d.poly(pts, "MERDIVEN", closed=True, fill=True)
    # roof cut
    pts = []
    N = 80
    for k in range(N + 1):
        h = -span / 2 - o + (span + 2 * o) * k / N
        z = b.roof_z(h, c) if along_x else b.roof_z(c, h)
        if z is not None:
            pts.append((h, z))
    if b.roof_type == "flat":
        d.poly([(-span / 2, b.top), (span / 2, b.top), (span / 2, b.top + 0.12), (-span / 2, b.top + 0.12)], "CATI", fill=True)
        for e in (-span / 2, span / 2 - 0.2):
            d.poly([(e, b.top), (e + 0.2, b.top), (e + 0.2, b.top + 1.02), (e, b.top + 1.02)], "DUVAR", fill=True)
    elif pts:
        under = [(x, z - 0.2) for x, z in reversed(pts)]
        d.poly(pts + under, "CATI", fill=True)
    _levels(b, d, -span / 2 - 1.8)
    for f in b.levels:
        d.dim((span / 2 + 1.2, f.z - b.ts), (span / 2 + 1.2, f.z - b.ts + b.fh), 0.0, h=0.15)
    d.text((0, -1.4), f"{label}-{label} KESİTİ   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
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
    for z, s in marks:
        d.poly([(x, z), (x - 0.18, z + 0.25), (x + 0.18, z + 0.25)], "OLCU", fill=True)
        d.line((x - 0.4, z), (x + 0.6, z), "OLCU")
        d.text((x - 0.1, z + 0.45), s, 0.18, "OLCU", "right")


# ── elevations ───────────────────────────────────────────────────────────────
def elevation(b: Building, side: str) -> Drawing:
    d = Drawing(f"{SIDE_TR[side]} GÖRÜNÜŞ")
    W, D, o = b.W, b.D, b.overhang
    # horizontal axis as the viewer sees it, left to right
    hmap = {"front": lambda x, y: x, "back": lambda x, y: -x, "left": lambda x, y: -y, "right": lambda x, y: y}[side]
    span = W if side in ("front", "back") else D
    d.line((-span / 2 - 3, 0), (span / 2 + 3, 0), "ZEMIN", 2)
    d.poly([(-span / 2, 0), (span / 2, 0), (span / 2, b.top), (-span / 2, b.top)], "GORUNUS", weight=2)
    for f in b.levels[1:]:
        d.line((-span / 2, f.z - b.ts), (span / 2, f.z - b.ts), "AKS")
    for f in b.levels:
        wall = next(w for w in f.walls if w.side == side)
        for op in wall.openings:
            p0, p1 = _opening_span(wall, op)
            h0, h1 = sorted((hmap(*p0), hmap(*p1)))
            z0, z1 = f.z + op.bottom, f.z + op.bottom + op.height
            d.poly([(h0, z0), (h1, z0), (h1, z1), (h0, z1)], "PENCERE", weight=2)
            d.poly([(h0 + 0.06, z0 + 0.06), (h1 - 0.06, z0 + 0.06), (h1 - 0.06, z1 - 0.06), (h0 + 0.06, z1 - 0.06)], "PENCERE")
            if op.kind == "window":
                d.line(((h0 + h1) / 2, z0 + 0.06), ((h0 + h1) / 2, z1 - 0.06), "PENCERE")
                d.poly([(h0 - 0.05, z0 - 0.06), (h1 + 0.05, z0 - 0.06), (h1 + 0.05, z0), (h0 - 0.05, z0)], "PENCERE", fill=True)
            elif op.kind == "entrance" and b.ent.get("canopy", True):
                d.poly([(h0 - 0.5, z1 + 0.06), (h1 + 0.5, z1 + 0.06), (h1 + 0.5, z1 + 0.18), (h0 - 0.5, z1 + 0.18)], "GORUNUS", fill=True)
        for rect in _balcony_rects(b, f.level):
            hs = sorted(hmap(*p) for p in rect)
            if hs[-1] - hs[0] < 0.2:
                continue
            zb = f.level * b.fh
            if b.bal.get("side", "front") == side:
                d.poly([(hs[0], zb), (hs[-1], zb), (hs[-1], zb + b.ts), (hs[0], zb + b.ts)], "BALKON", fill=True)
                d.poly([(hs[0], zb + b.ts), (hs[-1], zb + b.ts), (hs[-1], zb + b.ts + 1.05), (hs[0], zb + b.ts + 1.05)], "BALKON")
            else:
                d.poly([(hs[0], zb), (hs[-1], zb), (hs[-1], zb + b.ts + 1.05), (hs[0], zb + b.ts + 1.05)], "BALKON")
    # roof silhouette: highest roof point over every horizontal position
    pts = []
    N = 120
    hspan = span / 2 + o
    for k in range(N + 1):
        h = -hspan + 2 * hspan * k / N
        best = None
        for j in range(41):
            depth = -(D if side in ("front", "back") else W) / 2 - o + (D if side in ("front", "back") else W + 0.0) * j / 40 \
                + 2 * o * j / 40
            x, y = {"front": (h, depth), "back": (-h, depth), "left": (depth, -h), "right": (depth, h)}[side]
            z = b.roof_z(x, y)
            if z is not None and (best is None or z > best):
                best = z
        if best is not None:
            pts.append((h, best))
    if b.roof_type == "flat":
        d.poly([(-span / 2, b.top), (span / 2, b.top), (span / 2, b.top + 1.02), (-span / 2, b.top + 1.02)], "CATI", weight=2)
    elif pts:
        d.poly([(pts[0][0], b.top)] + pts + [(pts[-1][0], b.top)], "CATI", weight=2)
        d.line((-hspan, b.top - 0.15), (hspan, b.top - 0.15), "CATI")
    _levels(b, d, -span / 2 - 1.8)
    d.text((0, -1.4), f"{SIDE_TR[side]} GÖRÜNÜŞ   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


# ── roof plan, site and area table ───────────────────────────────────────────
def roof_plan(b: Building) -> Drawing:
    d = Drawing("ÇATI PLANI")
    W, D, o = b.W, b.D, b.overhang
    hw, hd = W / 2 + o, D / 2 + o
    d.poly([(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)], "AKS")
    if b.roof_type == "flat":
        d.poly([(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)], "CATI", weight=2)
        d.poly([(-W / 2 + 0.2, -D / 2 + 0.2), (W / 2 - 0.2, -D / 2 + 0.2), (W / 2 - 0.2, D / 2 - 0.2), (-W / 2 + 0.2, D / 2 - 0.2)], "CATI")
        for s in (-1, 1):
            d.line((0, 0), (s * W / 4, 0), "CATI")
            d.text((s * W / 8, 0.25), "%2", 0.2, "YAZI")
        d.text((0, -0.5), "TERAS ÇATI", 0.3, "YAZI")
    else:
        d.poly([(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)], "CATI", weight=2)
        along_x = W >= D
        if along_x:
            r = max(hw - (hd if b.roof_type == "hip" else 0), 0)
            d.line((-r, 0), (r, 0), "CATI", 2)
            if b.roof_type == "hip":
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        d.line((sx * r, 0), (sx * hw, sy * hd), "CATI")
        else:
            r = max(hd - (hw if b.roof_type == "hip" else 0), 0)
            d.line((0, -r), (0, r), "CATI", 2)
            if b.roof_type == "hip":
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        d.line((0, sy * r), (sx * hw, sy * hd), "CATI")
        d.text((0, 0.4), f"{'KIRMA' if b.roof_type == 'hip' else 'BEŞİK'} ÇATI  %{math.tan(math.radians(b.pitch)) * 100:.0f} EĞİM",
               0.25, "YAZI")
    d.dim((-hw, -hd), (hw, -hd), -1.2)
    d.dim((-hw, -hd), (-hw, hd), 1.2)
    _north(d, (hw + 2.0, hd))
    d.text((0, -hd - 2.6), f"ÇATI PLANI   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


def area_rows(b: Building):
    """[(floor label, room, net m²)], [(floor label, net total, gross)], total gross."""
    rows, totals = [], []
    for f in b.levels:
        label = "Zemin kat" if f.level == 0 else f"{f.level}. kat"
        net = 0.0
        for r in f.rooms:
            a = net_area(r, b)
            net += a
            rows.append((label, str(r.get("name", "")), a))
        gross = b.W * b.D
        totals.append((label, net, gross))
    bal = 0.0
    for f in b.levels:
        for rect in _balcony_rects(b, f.level):
            xs, ys = [p[0] for p in rect], [p[1] for p in rect]
            bal += (max(xs) - min(xs)) * (max(ys) - min(ys))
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
        d.text((x0, y), label.upper(), 0.25, "YAZI", "left")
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


def drawing_set(plan: dict) -> list[Drawing]:
    b = Building(plan)
    cuts = section_lines(b)
    out = []
    seen = []
    for level in range(b.floors):
        rooms = b.rooms_of(level)
        key = (level == 0, level == b.floors - 1 and b.floors > 1, repr(rooms))
        if level not in (0, b.floors - 1) and key in seen:
            continue
        seen.append(key)
        out.append(floor_plan(b, level, cuts))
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


def write_dxf(drawings, path: Path) -> Path:
    path = Path(path)
    body = _dxf_header() + _g(0, "SECTION") + _g(2, "ENTITIES")
    for d, (ox, oy) in zip(drawings, layout(drawings)):
        body += _dxf_entities(d, ox, oy)
    body += _g(0, "ENDSEC") + _g(0, "EOF")
    path.write_bytes(body.encode("cp1254", errors="replace"))
    return path


def write_dxf_single(d: Drawing, path: Path) -> Path:
    path = Path(path)
    body = _dxf_header() + _g(0, "SECTION") + _g(2, "ENTITIES") + _dxf_entities(d) + _g(0, "ENDSEC") + _g(0, "EOF")
    path.write_bytes(body.encode("cp1254", errors="replace"))
    return path


# ── 3D DXF: walls with their openings, slabs, roof (3DFACE) ──────────────────
def _box_faces(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    idx = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return [[v[i] for i in f] for f in idx]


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


def model_faces(b: Building):
    faces = []
    for level in range(b.floors + 1):
        z = level * b.fh
        faces += [(f, "DOSEME") for f in _box_faces(-b.W / 2, -b.D / 2, z, b.W / 2, b.D / 2, z + b.ts)]
    for f in b.levels:
        for w in f.walls:
            faces += [(q, "DUVAR") for q in _wall_boxes(w, f.z, b.wall_h)]
        for rect in _balcony_rects(b, f.level):
            xs, ys = [p[0] for p in rect], [p[1] for p in rect]
            faces += [(q, "BALKON") for q in _box_faces(min(xs), min(ys), f.level * b.fh, max(xs), max(ys), f.level * b.fh + b.ts)]
    o = b.overhang
    hw, hd = b.W / 2 + o, b.D / 2 + o
    if b.roof_type == "flat":
        faces += [(q, "CATI") for q in _box_faces(-b.W / 2, -b.D / 2, b.top, b.W / 2, b.D / 2, b.top + 0.12)]
    else:
        zt, zr = b.top, b.ridge_height()
        if b.W >= b.D:
            r = max(hw - (hd if b.roof_type == "hip" else 0), 0)
            e = [(-hw, -hd, zt), (hw, -hd, zt), (hw, hd, zt), (-hw, hd, zt)]
            r0, r1 = (-r, 0, zr), (r, 0, zr)
            quads = [[e[0], e[1], r1, r0], [e[2], e[3], r0, r1], [e[1], e[2], r1, r1], [e[3], e[0], r0, r0]]
        else:
            r = max(hd - (hw if b.roof_type == "hip" else 0), 0)
            e = [(-hw, -hd, zt), (hw, -hd, zt), (hw, hd, zt), (-hw, hd, zt)]
            r0, r1 = (0, -r, zr), (0, r, zr)
            quads = [[e[1], e[2], r1, r0], [e[3], e[0], r0, r1], [e[0], e[1], r0, r0], [e[2], e[3], r1, r1]]
        faces += [(q, "CATI") for q in quads]
    return faces


def write_dxf_3d(plan: dict, path: Path) -> Path:
    b = Building(plan)
    body = _dxf_header() + _g(0, "SECTION") + _g(2, "ENTITIES")
    for quad, layer in model_faces(b):
        body += _g(0, "3DFACE") + _g(8, layer)
        for k, p in enumerate(quad):
            body += _g(10 + k, p[0]) + _g(20 + k, p[1]) + _g(30 + k, p[2])
    body += _g(0, "ENDSEC") + _g(0, "EOF")
    Path(path).write_bytes(body.encode("cp1254", errors="replace"))
    return Path(path)


# ── PNG / PDF ────────────────────────────────────────────────────────────────
INK = {"DUVAR": (20, 20, 20), "PENCERE": (0, 110, 160), "KAPI": (0, 120, 60), "MERDIVEN": (120, 40, 140),
       "OLCU": (180, 30, 30), "YAZI": (20, 20, 20), "KESIT": (200, 20, 20), "CATI": (150, 80, 20), "AKS": (140, 140, 140),
       "DOSEME": (40, 40, 40), "BALKON": (30, 60, 160), "ZEMIN": (90, 90, 90), "GORUNUS": (30, 30, 30), "CERCEVE": (20, 20, 20)}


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
    pages = []
    for k, d in enumerate(drawings, 1):
        x0, y0, x1, y1 = d.bounds()
        scale = 100
        for s in (50, 100, 200, 500):
            px = 300 / 25.4 * 1000 / s           # pixels per metre at 300 dpi
            if (x1 - x0) * px + 240 <= A3[0] and (y1 - y0) * px + 480 <= A3[1]:
                scale = s
                break
        px = 300 / 25.4 * 1000 / scale
        img = render(d, px, margin=120, title_block={**info, "sheet": f"{k:02d} — {d.title}", "scale": f"1/{scale}"})
        page = Image.new("RGB", A3, (255, 255, 255))
        img.thumbnail(A3)
        page.paste(img, ((A3[0] - img.width) // 2, (A3[1] - img.height) // 2))
        pages.append(page)
    pages[0].save(path, "PDF", resolution=300, save_all=True, append_images=pages[1:])
    return Path(path)
