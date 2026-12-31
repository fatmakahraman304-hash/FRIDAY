"""The building as geometry — one source for every drawing and every 3D model.

Pure Python (no bpy, no Qt): FRIDAY's Blender engine (_blender_arch.py, which
runs this file first inside Blender), the drawing engine (core/arch_drawings.py)
and AutoCAD's solids (plugins/autocad_live.py) all build from Building(plan),
so a plan, a section, the AutoCAD model and the Blender model can never show
two different buildings.

Footprints. A plan may give
    "footprint": [[x, y], ...]                    any simple polygon, metres, centred near the origin:
                                                  L, U, T, courtyard-free stepped shapes, angled walls;
                 an item {"arc": {"center": [x, y], "radius": r, "from": deg, "to": deg}} is a curved
                 wall, turned into straight facets (counter-clockwise from → to)
    "floor_footprints": {"2": [[x, y], ...]}      another footprint for a floor: setbacks, a smaller top
                                                  floor; the part of the floor below it leaves becomes a
                                                  terrace with a parapet
Without them the footprint is the width × depth rectangle, as before.
Rooms stay rectangles [x0, y0, x1, y1] inside the outer walls.

Walls run on the centre line of the outer wall (the footprint inset by half
the wall), lengthened by half a wall at both ends so corners close. Facade
sides are named by the direction a wall faces: front (−y), back (+y), left
(−x), right (+x); windows, the entrance and balconies use those names.

Roofs. flat on any footprint; gable and hip on rectilinear footprints: the
roof over every maximal rectangle of the eave outline, the highest surface
wins, which gives the valleys and hips of L, T and U roofs with one pitch.
A non-rectilinear top floor gets a flat roof (noted in Building.notes).
"""
from __future__ import annotations

import copy
import heapq
import math
import re
from dataclasses import dataclass, field

EPS = 1e-6


# ── polygons ─────────────────────────────────────────────────────────────────
def area2(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly)))


def expand_footprint(items, max_facet=1.9):
    pts = []
    for it in items or []:
        if isinstance(it, dict) and "arc" in it:
            a = it["arc"]
            cx, cy = (float(v) for v in a["center"])
            r = float(a["radius"])
            a0, a1 = math.radians(float(a["from"])), math.radians(float(a["to"]))
            if a1 <= a0:
                a1 += 2 * math.pi
            n = max(3, math.ceil(r * (a1 - a0) / max_facet))
            pts += [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n))
                    for k in range(n + 1)]
        else:
            pts.append((float(it[0]), float(it[1])))
    return pts


def clean(poly):
    """Counter-clockwise, no repeated or collinear points, snapped to the millimetre."""
    pts = [(round(x, 3), round(y, 3)) for x, y in poly]
    out = []
    for p in pts:
        if not out or math.dist(p, out[-1]) > 1e-3:
            out.append(p)
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-3:
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) < 1e-6:
                out.pop(i)
                changed = True
                break
    if len(out) < 3:
        raise ValueError("Taban çokgeni en az üç köşe ister.")
    if area2(out) < 0:
        out.reverse()
    return out


def rectilinear(poly):
    return all(abs(poly[i][0] - poly[(i + 1) % len(poly)][0]) < EPS or abs(poly[i][1] - poly[(i + 1) % len(poly)][1]) < EPS
               for i in range(len(poly)))


def _line_meet(p1, d1, p2, d2):
    det = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(det) < 1e-12:
        return None
    t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / det
    return (p1[0] + d1[0] * t, p1[1] + d1[1] * t)


def inset(poly, d):
    """The polygon moved inwards by d (outwards when d < 0); a counter-clockwise polygon."""
    n = len(poly)
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.dist(a, b) or 1.0
        dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, ny = -dy, dx                                    # inward for counter-clockwise
        lines.append(((a[0] + nx * d, a[1] + ny * d), (dx, dy)))
    out = []
    for i in range(n):
        p = _line_meet(*lines[i - 1], *lines[i])
        out.append(p if p is not None else lines[i][0])
    return out


def inset_edges(poly, ds):
    """The polygon with each edge moved inwards by its own distance (setbacks: front 5 m, sides 3 m …)."""
    n = len(poly)
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.dist(a, b) or 1.0
        dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        d = ds[i]
        lines.append(((a[0] - dy * d, a[1] + dx * d), (dx, dy)))
    out = []
    for i in range(n):
        p = _line_meet(*lines[i - 1], *lines[i])
        out.append(p if p is not None else lines[i][0])
    return out


def inside(poly, p):
    x, y = p
    hit = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                hit = not hit
    return hit


def scan(poly, value, horizontal=True):
    """Intervals of the line y = value (horizontal) or x = value inside the polygon."""
    cuts = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        u1, v1, u2, v2 = (a[0], a[1], b[0], b[1]) if horizontal else (a[1], a[0], b[1], b[0])
        if (v1 > value) != (v2 > value):
            cuts.append(u1 + (value - v1) * (u2 - u1) / (v2 - v1))
    cuts.sort()
    return [(cuts[k], cuts[k + 1]) for k in range(0, len(cuts) - 1, 2)]


def _intersect(a, b):
    out = []
    for x0, x1 in a:
        for y0, y1 in b:
            lo, hi = max(x0, y0), min(x1, y1)
            if hi - lo > EPS:
                out.append((lo, hi))
    return out


def triangulate(poly):
    """Ear clipping: triangles of a simple counter-clockwise polygon."""
    pts = list(poly)
    idx = list(range(len(pts)))
    tris = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def in_tri(p, a, b, c):
        return cross(a, b, p) >= -1e-9 and cross(b, c, p) >= -1e-9 and cross(c, a, p) >= -1e-9
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-12:
                continue
            if any(in_tri(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((a, b, c))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        tris.append(tuple(pts[i] for i in idx))
    return tris


def union(polys):
    """The outline of right-angled polygons put together (they touch or overlap); None when they are apart or leave a hole."""
    xs = sorted({round(x, 4) for p in polys for x, _y in p})
    ys = sorted({round(y, 4) for p in polys for _x, y in p})
    full = {(i, j) for i in range(len(xs) - 1) for j in range(len(ys) - 1)
            if any(inside(p, ((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)) for p in polys)}
    way = {}
    for i, j in full:                                        # the open edges, counter-clockwise: the shape stays on the left
        for (di, dj), a, b in (((0, -1), (i, j), (i + 1, j)), ((1, 0), (i + 1, j), (i + 1, j + 1)),
                               ((0, 1), (i + 1, j + 1), (i, j + 1)), ((-1, 0), (i, j + 1), (i, j))):
            if (i + di, j + dj) not in full:
                if a in way:
                    return None                              # two corners touch: not one simple outline
                way[a] = b
    if not way:
        return None
    start = at = min(way)
    ring = []
    while True:
        ring.append((xs[at[0]], ys[at[1]]))
        at = way.pop(at)
        if at == start:
            break
    return None if way else clean(ring)                      # edges left over: a second part, or a hole


def outside_by(poly, points):
    """How far the farthest of the points lies outside the polygon."""
    out = 0.0
    n = len(poly)
    for p in points:
        if inside(poly, p):
            continue
        near = math.inf
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1.0
            t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
            near = min(near, math.dist(p, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))
        out = max(out, near)
    return out


def max_rectangles(poly):
    """Maximal axis-aligned rectangles inside a rectilinear polygon: (x0, y0, x1, y1)."""
    xs = sorted({round(p[0], 4) for p in poly})
    ys = sorted({round(p[1], 4) for p in poly})
    cell = {(i, j): inside(poly, ((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2))
            for i in range(len(xs) - 1) for j in range(len(ys) - 1)}
    rects = []
    for i0 in range(len(xs) - 1):
        for i1 in range(i0, len(xs) - 1):
            for j0 in range(len(ys) - 1):
                for j1 in range(j0, len(ys) - 1):
                    if all(cell[(i, j)] for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)):
                        rects.append((i0, j0, i1, j1))
    maximal = [r for r in rects if not any(o != r and o[0] <= r[0] and o[1] <= r[1] and o[2] >= r[2] and o[3] >= r[3]
                                           for o in rects)]
    return [(xs[a], ys[b], xs[c + 1], ys[d + 1]) for a, b, c, d in maximal]


def wing_rects(rects, along):
    """Gable wings: a narrower wing that runs into a wider one ends at the wider one's ridge."""
    order = sorted(range(len(rects)), key=lambda i: (-min(rects[i][2] - rects[i][0], rects[i][3] - rects[i][1]),
                                                     -(rects[i][2] - rects[i][0]) * (rects[i][3] - rects[i][1])))
    out, out_along = [], []
    for i in order:
        x0, y0, x1, y1 = rects[i]
        ax = along[i]
        for (m0x, m0y, m1x, m1y), m_ax in zip(out, out_along):
            if m_ax == ax:
                continue
            if min(x1, m1x) - max(x0, m0x) < 1e-6 or min(y1, m1y) - max(y0, m0y) < 1e-6:
                continue
            lo, hi, mlo, mhi = (x0, x1, m0x, m1x) if ax else (y0, y1, m0y, m1y)
            ridge = (mlo + mhi) / 2
            if lo < mlo - 1e-6 and hi > mhi + 1e-6:
                continue                                    # crosses right through: a cross gable
            if hi > mhi + 1e-6:
                lo = max(lo, ridge)
            elif lo < mlo - 1e-6:
                hi = min(hi, ridge)
            if ax:
                x0, x1 = lo, hi
            else:
                y0, y1 = lo, hi
        if x1 - x0 > 1e-6 and y1 - y0 > 1e-6:
            out.append((x0, y0, x1, y1))
            out_along.append(ax)
    return out, out_along


# ── walls and openings ───────────────────────────────────────────────────────
# ── the whole plan turned by quarter turns or mirrored ───────────────────────
CANTILEVER = 2.5                       # metres an upper floor may stand out over the one below
SIDES = ("front", "right", "back", "left")            # counter-clockwise seen from above, as a quarter turn goes
_WALLS = {"S": "front", "E": "right", "N": "back", "W": "left"}
_BACK = {v: k for k, v in _WALLS.items()}


def tidy(v):
    v = round(v, 4)
    return 0.0 if v == 0 else v


def plan_centre(plan):
    """The middle of the ground floor: what a building turns about."""
    W, D = float(plan.get("width", 12)), float(plan.get("depth", 9))
    poly = clean(expand_footprint(plan["footprint"])) if plan.get("footprint") else [(-W / 2, -D / 2), (W / 2, D / 2)]
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


class PlanMap:
    """Points, directions, rectangles and side names under one exact move (a quarter turn or a mirror)."""

    def __init__(self, kind, centre, q=0):
        self.cx, self.cy = centre
        self.mirror = kind != "turn"
        self.q = 0 if self.mirror else int(q) % 4
        self.m = {"mirror_x": (-1, 0, 0, 1), "mirror_y": (1, 0, 0, -1)}.get(
            kind, ((1, 0, 0, 1), (0, -1, 1, 0), (-1, 0, 0, -1), (0, 1, -1, 0))[self.q])
        self.kind = kind

    def p(self, x, y):
        a, b, c, d = self.m
        x, y = float(x) - self.cx, float(y) - self.cy
        return tidy(a * x + b * y + self.cx), tidy(c * x + d * y + self.cy)

    def rect(self, r):
        (x0, y0), (x1, y1) = self.p(r[0], r[1]), self.p(r[2], r[3])
        return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)] + list(r[4:])

    def side(self, s):
        if s not in SIDES:
            return s
        if self.kind == "mirror_x":
            return {"left": "right", "right": "left"}.get(s, s)
        if self.kind == "mirror_y":
            return {"front": "back", "back": "front"}.get(s, s)
        return SIDES[(SIDES.index(s) + self.q) % 4]

    def along(self, s, v):
        """A coordinate given along a side (x on front/back, y on left/right) in the new place."""
        x, y = self.p(v, self.cy) if s in ("front", "back") else self.p(self.cx, v)
        return x if self.side(s) in ("front", "back") else y

    def outline(self, items):
        out = []
        for it in items or []:
            if isinstance(it, dict) and "arc" in it:
                a = dict(it["arc"])
                a["center"] = list(self.p(*a["center"]))
                lo, hi = float(a["from"]), float(a["to"])
                if self.kind == "mirror_x":
                    lo, hi = 180 - hi, 180 - lo
                elif self.kind == "mirror_y":
                    lo, hi = -hi, -lo
                else:
                    lo, hi = lo + 90 * self.q, hi + 90 * self.q
                a["from"], a["to"] = tidy(lo), tidy(hi)
                out.append({**it, "arc": a})
            else:
                out.append(list(self.p(it[0], it[1])))
        return out[::-1] if self.mirror else out


    def wall(self, s):
        return _BACK[self.side(_WALLS[s])] if s in _WALLS else s


def move_plan(plan, kind, q=0, remember=True):
    """The plan turned `q` quarter turns ("turn") or mirrored ("mirror_x" / "mirror_y") about its middle. How it was
    first drawn is remembered in "turned", so doors keep their hinges and the furniture FRIDAY placed keeps its places."""
    m = PlanMap(kind, plan_centre(plan), q)
    new = copy.deepcopy(plan)
    if remember:
        t = plan.get("turned") or {}
        n, mir = int(t.get("q", 0)), bool(t.get("mirror"))
        # any sequence is "mirrored left-right or not, then turned n times"
        n, mir = {"turn": (n + m.q, mir), "mirror_x": (-n, not mir), "mirror_y": (2 - n, not mir)}[kind]
        new["turned"] = {"q": n % 4, "mirror": mir}
        if not n % 4 and not mir:
            new.pop("turned")
    swap = m.q % 2 == 1
    if new.get("footprint"):
        new["footprint"] = m.outline(new["footprint"])
        if swap and ("width" in new or "depth" in new):
            new["width"], new["depth"] = plan.get("depth", 9), plan.get("width", 12)
    elif swap:
        new["width"], new["depth"] = plan.get("depth", 9), plan.get("width", 12)
    if isinstance(new.get("floor_footprints"), dict):
        new["floor_footprints"] = {k: m.outline(v) for k, v in new["floor_footprints"].items()}

    def rects(items):
        return [{**r, "rect": m.rect(r["rect"])} if isinstance(r, dict) and r.get("rect") else r for r in items or []]
    if isinstance(new.get("rooms"), list):
        new["rooms"] = rects(new["rooms"])
    if isinstance(new.get("floor_rooms"), dict):
        new["floor_rooms"] = {k: rects(v) for k, v in new["floor_rooms"].items()}

    if isinstance(new.get("basement"), dict):
        low = new["basement"]
        if isinstance(low.get("rooms"), list):
            low["rooms"] = rects(low["rooms"])
        if low.get("footprint"):
            low["footprint"] = m.outline(low["footprint"])

    st = new.get("stairs")
    if isinstance(st, dict) and st.get("rect"):
        x0, y0, x1, y1 = (float(v) for v in st["rect"][:4])
        square = abs(abs(y1 - y0) - abs(x1 - x0)) < 1e-3
        along_y = str(st.get("axis", "y")) != "x" if square else abs(y1 - y0) > abs(x1 - x0)
        if square and swap:                               # a square stair has no longer side: say which way it runs
            st["axis"] = "x" if along_y else "y"
        st["rect"] = m.rect(st["rect"])
        # which end the stair starts from, and which lane goes up first, follow the building
        a, b, c, d = m.m
        run, lane = ((b, d), (a, c)) if along_y else ((a, c), (b, d))
        if sum(run) < 0:
            st["reverse"] = not st.get("reverse", False)
        if sum(lane) < 0:
            st["swap_lanes"] = not st.get("swap_lanes", False)

    ent = {"side": "front", "x": 0.0, **(new.get("entrance") or {})}
    new["entrance"] = {**ent, "side": m.side(ent["side"]), "x": m.along(ent["side"], float(ent["x"]))}
    bal = new.get("balconies")
    if isinstance(bal, dict) and bal:
        s = bal.get("side", "front")
        bal["side"] = m.side(s)
        if bal.get("positions"):
            bal["positions"] = [m.along(s, v) for v in bal["positions"]]
    if isinstance(new.get("windows"), dict) and new["windows"].get("sides"):
        new["windows"]["sides"] = [m.side(s) for s in new["windows"]["sides"]]

    # a square roof rectangle has no longer side to follow: remember which way its ridge runs
    roof = new.get("roof")
    if isinstance(roof, dict) and roof.get("low") in SIDES:
        roof["low"] = m.side(roof["low"])
    if isinstance(roof, dict) and swap:
        roof["square_ridge"] = "y" if roof.get("square_ridge", "x") == "x" else "x"

    mod = new.get("modern")
    if isinstance(mod, dict):
        for key in ("overhang_sides", "frames"):
            if isinstance(mod.get(key), list):
                mod[key] = [m.side(s) for s in mod[key]]
            elif isinstance(mod.get(key), str):
                mod[key] = m.side(mod[key])
        for key in ("cladding", "louvers"):
            one = isinstance(mod.get(key), dict)
            for spec in ([mod[key]] if one else mod.get(key) or []):
                if not isinstance(spec, dict):
                    continue
                default = ["front"] if key == "louvers" else None
                sides = spec.get("sides") or default
                if sides:
                    spec["sides"] = [m.side(s) for s in ([sides] if isinstance(sides, str) else sides)]
                if m.mirror and spec.get("span"):
                    lo, hi = (float(v) for v in spec["span"][:2])
                    spec["span"] = [tidy(1 - hi), tidy(1 - lo)]
    for o in new.get("openings") or []:
        if isinstance(o, dict):
            s = str(o.get("side") or "front")
            if o.get("at") is not None:
                o["at"] = m.along(s, float(o["at"]))
            o["side"] = m.side(s)
    for key in ("pergola", "carport", "solar", "skylights", "chimney", "garden_wall"):
        one = isinstance(new.get(key), dict)
        for spec in ([new[key]] if one else new.get(key) or []):
            if not isinstance(spec, dict):
                continue
            for k in ("rect", "gate"):
                if isinstance(spec.get(k), (list, tuple)) and len(spec[k]) == 4:
                    spec[k] = m.rect(spec[k])
            if isinstance(spec.get("at"), (list, tuple)):
                spec["at"] = list(m.p(*(float(v) for v in spec["at"][:2])))
            if isinstance(spec.get("path"), list):
                spec["path"] = [list(m.p(float(q[0]), float(q[1]))) for q in spec["path"]]
            if spec.get("faces") in SIDES:
                spec["faces"] = m.side(spec["faces"])
            if isinstance(spec.get("size"), (list, tuple)) and swap:
                spec["size"] = list(spec["size"][:2])[::-1]
    ter = new.get("terrace")
    if isinstance(ter, dict) and ter.get("rect"):
        ter["rect"] = m.rect(ter["rect"])
    pool = new.get("pool")
    if isinstance(pool, dict) and pool.get("rect"):
        x0, y0, x1, y1 = (float(v) for v in pool["rect"][:4])
        beds = pool.get("loungers_side") or ("back" if abs(x1 - x0) >= abs(y1 - y0) else "right")
        pool["rect"] = m.rect(pool["rect"])
        if pool.get("loungers"):
            pool["loungers_side"] = m.side(beds)
        if pool.get("infinity") in SIDES:
            pool["infinity"] = m.side(pool["infinity"])
    land = new.get("landscape")
    if isinstance(land, dict):
        if land.get("trees"):
            land["trees"] = [list(m.p(t[0], t[1])) + list(t[2:]) for t in land["trees"]]
        for key in ("hedges", "planters"):
            if land.get(key):
                land[key] = [m.rect(r) for r in land[key]]
    fur = new.get("furniture")
    if isinstance(fur, dict):
        new["furniture"] = {k: rects(v) if isinstance(v, list) else v for k, v in fur.items()}
    for ex in new.get("extras") or []:
        if isinstance(ex, dict) and ex.get("code"):       # its script stays as it was; what it builds is moved
            a, b, c, d = m.m
            tx, ty = m.cx - a * m.cx - b * m.cy, m.cy - c * m.cx - d * m.cy
            now = [[a, b, tx], [c, d, ty]]
            was = ex.get("placed")
            ex["placed"] = [[tidy(v) for v in row] for row in (_compose(now, was) if was else now)]
    return new


def as_drawn(plan):
    """(the plan as it was before it was turned / mirrored, [maps that bring it back]) or (None, [])."""
    t = plan.get("turned")
    if not isinstance(t, dict) or not (int(t.get("q", 0)) % 4 or t.get("mirror")):
        return None, []
    q, maps = int(t.get("q", 0)) % 4, []
    was = {k: v for k, v in plan.items() if k not in ("turned", "extras", "site")}
    if q:
        was = move_plan(was, "turn", 4 - q, remember=False)
    if t.get("mirror"):
        was = move_plan(was, "mirror_x", remember=False)
        maps.append(PlanMap("mirror_x", plan_centre(was)))
    if q:
        maps.append(PlanMap("turn", plan_centre(plan), q))
    return was, maps


def _compose(m, n):
    """m after n (2 × 3 matrices)."""
    return [[m[i][0] * n[0][j] + m[i][1] * n[1][j] + (m[i][2] if j == 2 else 0) for j in range(3)] for i in range(2)]


@dataclass
class Opening:
    u: float
    width: float
    bottom: float
    height: float
    kind: str               # window | entrance | balcony | garage | door
    flip: bool = False       # hinged at the other jamb (a mirrored building)
    side: int = 0            # the side the leaf opens to: +1 right of the wall's direction, -1 left, 0 as the kind has it
    leaf: str = "swing"      # swing | double | slide | none (an open passage)
    rooms: tuple = ()        # the names of the two rooms a planned door joins
    given: bool = False      # asked for by itself (plan["openings"]): nothing moves or resizes it


@dataclass
class WallLine:
    a: tuple
    b: tuple
    t: float
    side: str = ""           # front/back/left/right/angled for the facade, "" inside
    openings: list = field(default_factory=list)
    margin: float = 0.0      # clear length kept free at both ends (the corner and the wall that meets it)
    outward: tuple = None
    quad: tuple = None       # facade walls: the mitred outline (outer a, outer b, inner b, inner a) — exact corners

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

    def u_of(self, p):
        d = self.dir
        return (p[0] - self.a[0]) * d[0] + (p[1] - self.a[1]) * d[1]

    def add(self, u, width, bottom, height, kind, wall_h):
        m = self.margin
        u = min(max(u, m + width / 2 + 0.15), self.length - m - width / 2 - 0.15)
        if width + 0.3 + 2 * m > self.length or bottom + height > wall_h - 0.05:
            return None
        for o in self.openings:
            if abs(o.u - u) < (o.width + width) / 2 + 0.2:
                return None
        self.openings.append(Opening(u, width, bottom, height, kind))
        return u


def side_of(normal):
    nx, ny = normal
    for name, (ax, ay) in (("front", (0, -1)), ("back", (0, 1)), ("left", (-1, 0)), ("right", (1, 0))):
        if nx * ax + ny * ay > 0.92:
            return name
    return "angled"


@dataclass
class Floor:
    level: int
    z: float                 # top of the slab below (finished floor)
    poly: list               # footprint of this floor
    walls: list
    rooms: list
    stairs_up: bool


class Building:
    def __init__(self, plan: dict):
        p = dict(plan or {})
        self.plan = p
        self.notes = []
        self.door_notes = []     # rooms reached only through another one, doors with no room for them
        self.name = str(p.get("name") or "Bina")
        self.floors = max(1, int(p.get("floors", 2)))
        self.fh = float(p.get("floor_height", 3.0))
        self.t, self.ti, self.ts = float(p.get("wall", 0.25)), float(p.get("inner_wall", 0.12)), float(p.get("slab", 0.2))
        self.wall_h = self.fh - self.ts
        self.below = bool(p.get("below"))                        # this is the basement of another building
        self.base = -self.fh if self.below else 0.0              # its top slab is that building's ground slab
        self.cellar, self.rails = None, []
        self.has_cellar = not self.below and bool(basement_of(p))
        W, D = float(p.get("width", 12)), float(p.get("depth", 9))
        base = clean(expand_footprint(p["footprint"])) if p.get("footprint") else \
            [(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)]
        self.polys = []
        own_floors = p.get("floor_footprints") or {}
        for k in range(self.floors):
            own = own_floors.get(str(k))
            # a floor without its own footprint repeats the one below (a setback stays for the floors above it)
            self.polys.append(clean(expand_footprint(own)) if own else (self.polys[-1] if self.polys else base))
        xs = [x for poly in self.polys for x, _y in poly]
        ys = [y for poly in self.polys for _x, y in poly]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        self.W, self.D = self.x1 - self.x0, self.y1 - self.y0
        self.win = {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 3.2, "sides": ["front", "back", "left", "right"]}
        self.modern = p.get("modern") if isinstance(p.get("modern"), dict) else {}
        if str(self.modern.get("glazing", "")).lower() in ("full", "floor", "tam"):
            # modern architecture: floor-to-ceiling glass panels (a head of 30 cm under the slab above)
            self.win.update({"width": 2.6, "height": round(self.wall_h - 0.3, 3), "sill": 0.0, "spacing": 3.0})
        self.win.update(p.get("windows") or {})
        self.ent = {"side": "front", "x": 0.0, "width": 1.6, "height": 2.5, "canopy": True}
        self.ent.update(p.get("entrance") or {})
        self.bal = p.get("balconies") or {}
        self.stairs = (p.get("stairs") or {}).get("rect")
        self.stair_spec = dict(p.get("stairs") or {})
        roof = p.get("roof") or {}
        self.roof_type = str(roof.get("type", "gable"))
        self.pitch = float(roof.get("pitch", 30))
        self.overhang = float(roof.get("overhang", 0.5))
        self.top = self.floors * self.fh + self.ts
        top_poly = self.polys[-1]
        self.roof_low = str(roof.get("low") or "front")              # a single slope: the side its low eave stands on
        if self.roof_type == "shed" and "pitch" not in roof:
            self.pitch = 10.0
        if self.roof_type != "flat" and not rectilinear(top_poly):
            self.notes.append("Üst katın tabanı dik açılı değil; çatı teras (düz) yapıldı.")
            self.roof_type = "flat"
        self.eave = inset(top_poly, -self.overhang) if self.roof_type != "flat" else list(top_poly)
        self.roof_rects = max_rectangles(self.eave) if self.roof_type != "flat" else []
        # a rectangle's ridge runs along its longer side; a gable wing stops at the ridge of the wider wing it
        # runs into (an L's arm dies into the main roof instead of poking a gable out of its far slope)
        square = str(roof.get("square_ridge", "x")) != "y"          # only decides a square, which has no longer side
        self.roof_along = [square if abs((x1 - x0) - (y1 - y0)) < 1e-3 else (x1 - x0) > (y1 - y0)
                           for x0, y0, x1, y1 in self.roof_rects]
        if self.roof_type == "gable":
            self.roof_rects, self.roof_along = wing_rects(self.roof_rects, self.roof_along)
        self.levels = [self._floor(k) for k in range(self.floors)]
        was, self.maps = as_drawn(p)
        self.first = Building(was) if was else None             # the building before it was turned / mirrored
        if self.first:
            self._doors_as_first()
        if self.has_cellar:
            self._dig(p)
        self.site = self._site(p.get("site"))
        for k in range(1, self.floors):
            if any(not inside(inset(self.polys[k - 1], -0.05), q) for q in self.polys[k]):
                far = outside_by(self.polys[k - 1], self.polys[k])
                if far <= CANTILEVER + 1e-6 and union([self.polys[k - 1], self.polys[k]]) and rectilinear(self.polys[k]) and rectilinear(self.polys[k - 1]):
                    self.notes.append(f"{k}. kat {far:.2f} m konsol çıkıyor: konsol kirişleri statik projede çözülmeli.")
                else:
                    self.notes.append(f"{k}. kat alttaki katın dışına {far:.2f} m taşıyor: konsol için çok uzun (en çok {CANTILEVER:g} m), altına kolon ya da duvar gerekir.")

    # ── under the ground ──
    def _dig(self, p):
        """The basement: a floor of its own under the ground slab, with its own rooms, doors and light wells."""
        spec = basement_of(p)
        height = min(4.5, max(2.3, _number(spec.get("height"), 2.8)))
        poly = clean(expand_footprint(spec["footprint"])) if spec.get("footprint") else self.polys[0]
        self.cellar = c = Building({
            "below": True, "name": self.name, "floors": 1, "floor_height": height, "wall": self.t, "inner_wall": self.ti, "slab": self.ts, "footprint": [list(q) for q in poly],
            "rooms": spec["rooms"], "door_rule": 2, "windows": {"sides": []}, "roof": {"type": "flat"}, "doors": spec.get("doors") or [], "furniture": p.get("furniture", True), "furnish": p.get("furnish"),
            **({"stairs": p["stairs"]} if p.get("stairs") else {})})
        if self.first and self.first.cellar:
            c.first, c.maps = self.first.cellar, self.maps
            c._doors_as_first()
        elif spec.get("lightwells", True) is not False:
            c._light_wells(self, spec.get("lightwells"))
        self.door_notes += c.door_notes
        self.notes += c.notes
        if not self.stairs:
            self.notes.append("Bodruma inen merdiven yok.")
        if any(outside_by(self.polys[0], [q]) > 0.05 for q in poly):
            self.notes.append("Bodrum zemin katın dışına taşıyor: üstü toprak altında kalan döşeme ve su yalıtımı ayrıca çözülmeli.")

    def _light_wells(self, above, names):
        """A high window with a well before it for every basement room one stays in (or the rooms named), clear of the doors above it."""
        asked = [_plain(n) for n in names] if isinstance(names, (list, tuple)) else None
        for r in (_Room(r) for r in self.rooms_of(0) if isinstance(r, dict) and r.get("rect")):
            if _plain(r.name) not in asked if asked is not None else r.kind not in ("room", "living", "bed", "office", "kitchen", "dining"):
                continue
            best = None
            for w in self.levels[0].walls:
                if w.side not in SIDES:
                    continue
                k = 0 if w.side in ("front", "back") else 1
                edge = {"front": r.box[1], "back": r.box[3], "left": r.box[0], "right": r.box[2]}[w.side]
                if abs(edge - w.a[1 - k]) > 0.3:
                    continue
                lo, hi = max(r.box[k], min(w.a[k], w.b[k]) + self.t) + 0.35, min(r.box[k + 2], max(w.a[k], w.b[k]) - self.t) - 0.35
                width = min(1.6, hi - lo)
                if width < 0.8:
                    continue
                doors = [(q.point(o.u)[k], o.width / 2) for q in above.levels[0].walls if q.side == w.side and abs(q.a[1 - k] - w.a[1 - k]) < 0.3 for o in q.openings if o.bottom < 0.2 and o.kind != "window"]
                for i in range(13):
                    at = lo + width / 2 + (hi - lo - width) * i / 12
                    u = w.u_of((at, w.a[1]) if k == 0 else (w.a[0], at))
                    out = [(w.point(u + s * width / 2)[0] + w.outward[0] * 0.7, w.point(u + s * width / 2)[1] + w.outward[1] * 0.7) for s in (-1, 1)]
                    if any(inside(above.polys[0], q) for q in out) or any(abs(at - d) < half + width / 2 + 0.35 for d, half in doors):
                        continue
                    cost = abs(at - (lo + hi) / 2) - 0.2 * (hi - lo)
                    if best is None or cost < best[0] - 1e-9:
                        best = (cost, w, u, width)
            if best is None:
                self.notes.append(f"Bodrum kat: {r.name} odasına ışıklık (kuranglez) sığmadı; mekanik havalandırma ve yapay ışık gerekir.")
                continue
            _c, w, u, width = best
            high = 0.7
            if w.add(u, width, round(self.wall_h - 0.2 - high, 3), high, "window", self.wall_h) is not None:
                w.openings[-1].given = True

    def wells(self):
        """[(box of the well inside its walls, its wall, its window)] — the light wells of the basement."""
        out = []
        low = self if self.below else self.cellar
        for w in low.levels[0].walls if low else ():
            for o in w.openings:
                if w.side and o.kind == "window":
                    pts = [w.point(o.u + s * (o.width / 2 + 0.1)) for s in (-1, 1)]
                    n = w.outward
                    pts = [(x + n[0] * d, y + n[1] * d) for x, y in pts for d in (w.t / 2, w.t / 2 + 0.8)]
                    out.append(((min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)), w, o))
        return out

    def all_levels(self):
        """[(building, floor)] from the lowest up: the basement is a building of its own."""
        return ([(self.cellar, self.cellar.levels[0])] if self.cellar else []) + [(self, f) for f in self.levels]

    def goes_up(self, level):
        return bool(self.stairs) and (level < self.floors - 1 or self.below)

    def goes_down(self, level):
        return bool(self.stairs) and (level > 0 or self.has_cellar)

    def label(self, level):
        return "Bodrum kat" if self.below else "Zemin kat" if level == 0 else f"{level}. kat"

    def rooms_like(self, level, kind):
        """The boxes of the lift shafts ("lift") or the galleries ("void") of a floor."""
        return [r.box for r in (_Room(q) for q in self.rooms_of(level) if isinstance(q, dict) and q.get("rect")) if r.kind == kind]

    def slab_holes(self, level):
        """[(x0, y0, x1, y1, what)]: where slab `level` is open — the stair, the lift, the gallery. One answer for every model and sheet."""
        out = []
        if not (0 < level < self.floors or level == 0 and self.has_cellar):
            return out
        if self.stairs:
            x0, y0, x1, y1 = (float(v) for v in self.stairs)
            out.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), "Merdiven boşluğu"))
        h = self.ti / 2
        under = _boxes(basement_of(self.plan)["rooms"], "lift") if level == 0 else self.rooms_like(level - 1, "lift")
        for q in self.rooms_like(level, "lift"):
            if any(min(q[2], u[2]) - max(q[0], u[0]) > 0.6 and min(q[3], u[3]) - max(q[1], u[1]) > 0.6 for u in under):
                out.append((q[0] + h, q[1] + h, q[2] - h, q[3] - h, "Asansör kuyusu"))
        for q in self.rooms_like(level, "void") if level else ():
            out.append((q[0] + h, q[1] + h, q[2] - h, q[3] - h, "Galeri boşluğu"))
        return out

    def slab_pieces(self, level):
        """Slab `level` as outlines that leave its holes open, for the models that cannot cut one solid out of another. A slab with
        a curved or slanted edge stays whole (its IFC and Blender models have the real holes)."""
        poly, holes = self.slab_poly(level), [h[:4] for h in self.slab_holes(level)]
        return [[(a, c), (e, c), (e, d), (a, d)] for a, c, e, d in split_rects(poly, holes)] if holes and rectilinear(poly) else [poly]

    def guards(self, level):
        """[(p, q)]: the open edges of the stair's hole in this floor — not where a wall stands, not where one steps on or off the flights."""
        if not self.goes_down(level):
            return []
        x0, x1 = sorted((float(self.stairs[0]), float(self.stairs[2])))
        y0, y1 = sorted((float(self.stairs[1]), float(self.stairs[3])))
        st = self.stair(down=level == 0)
        flat = not st["along_y"]
        s, way, l0, l1, _z, count, going = st["flights"][-1]
        gates = [(s + way * count * going, l0, l1)]
        if self.goes_up(level):
            s, _way, l0, l1, *_ = self.stair()["flights"][0]
            gates.append((s, l0, l1))
        out = []
        for p, q in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1))):
            k = 0 if abs(p[1] - q[1]) < 1e-9 else 1               # the axis it runs along
            spans = [(p[k], q[k])]
            if (k == 0) != flat:                                    # across the flights: one end of the stair
                end = p[1 - k]
                for at, lo, hi in gates:
                    if abs(at - end) < abs(at - (x0 + x1 - end if flat else y0 + y1 - end)):
                        spans = [g for a, e in spans for g in ((a, min(e, lo)), (max(a, hi), e)) if g[1] - g[0] > 0.3]
            for a, e in spans:
                m = ((a + e) / 2, p[1]) if k == 0 else (p[0], (a + e) / 2)
                if any(math.dist(w.point(min(max(w.u_of(m), 0.0), w.length)), m) < w.t / 2 + 0.25 for w in self.levels[level].walls):
                    continue
                out.append(((a, p[1]), (e, p[1])) if k == 0 else ((p[0], a), (p[0], e)))
        return out

    def void_area(self, level):
        return sum((q[2] - q[0]) * (q[3] - q[1]) for q in self.rooms_like(level, "void")) if level else 0.0

    def gross(self, level):
        """The built area of a floor: its outline without the galleries."""
        return abs(area2(self.polys[level])) / 2 - self.void_area(level)

    def lift(self):
        """{"box", "low", "high", "pit", "head"}: the shaft inside its walls, the lowest and the highest floor it stops at (z), the pit under
        and the headroom over them; None without one. The sizes are a home lift's to three floors, a passenger lift's above."""
        stops = [(f, q) for b, f in self.all_levels() for q in b.rooms_like(f.level, "lift")]
        if not stops:
            return None
        h, big = self.ti / 2, len(stops) > 3
        q = stops[0][1]
        return {"box": (q[0] + h, q[1] + h, q[2] - h, q[3] - h), "low": stops[0][0].z, "high": stops[-1][0].z, "pit": 1.4 if big else 0.3, "head": 3.6 if big else 2.6, "stops": len(stops), "home": not big}

    def back(self, x, y):
        """A point of the building as first drawn, where it stands now."""
        for m in self.maps:
            x, y = m.p(x, y)
        return x, y

    def _doors_as_first(self):
        """Walls run the way they first did, so every door keeps its hinge and swing."""
        mirror = any(m.mirror for m in self.maps)
        self.door_notes = list(self.first.door_notes)
        for lv, old in zip(self.levels, self.first.levels):
            lines = [(self.back(*w.a), self.back(*w.b)) for w in old.walls if not w.side]
            if self.plan.get("door_rule") == 2:
                self._doors_moved(lv, old)
                continue
            for w in lv.walls:
                for o in w.openings:
                    o.flip = mirror
                if w.side:
                    continue
                for a, b in lines:
                    here = (a, b) if not mirror else (b, a)
                    if math.dist(here[0], w.b) < 0.02 and math.dist(here[1], w.a) < 0.02:
                        L = w.length
                        w.a, w.b = w.b, w.a
                        for o in w.openings:
                            o.u = L - o.u
                        break

    def _doors_moved(self, lv, old):
        """Every inner door of the first drawing, carried to where its wall stands now: same room, same hinge, same way it opens."""
        mirror = any(m.mirror for m in self.maps)
        inner = [w for w in lv.walls if not w.side]
        for w in lv.walls:
            if w.side:
                for o in w.openings:
                    o.flip = mirror
                w.openings = [o for o in w.openings if o.kind != "window"]
        for was in (w for w in old.walls if w.side):             # the windows too: which way one gave way to a wall depends on where it is counted from
            for o in (o for o in was.openings if o.kind == "window"):
                c = self.back(*was.point(o.u))
                w = min((w for w in lv.walls if w.side), key=lambda w, c=c: math.dist(w.point(min(max(w.u_of(c), 0.0), w.length)), c))
                w.openings.append(Opening(w.u_of(c), o.width, o.bottom, o.height, "window"))
        for w in inner:
            w.openings = []
        for was in (w for w in old.walls if not w.side):
            for o in was.openings:
                c, lo = self.back(*was.point(o.u)), self.back(*was.point(o.u - 0.1))
                tip = self.back(*was.point(o.u, 0.1 * (o.side or 1)))
                for w in inner:
                    u = w.u_of(c)
                    if math.dist(w.point(u), c) < 0.02 and -0.01 <= u <= w.length + 0.01:
                        same = w.u_of(lo) < u                  # does the wall run the way it did?
                        n = (w.dir[1], -w.dir[0])
                        side = 1 if (tip[0] - c[0]) * n[0] + (tip[1] - c[1]) * n[1] > 0 else -1
                        w.openings.append(Opening(u, o.width, o.bottom, o.height, o.kind, o.flip if same else not o.flip, side, o.leaf, o.rooms))
                        break

    # ── the site: parcel, setbacks, coverage ──
    def _site(self, site):
        """{boundary, setbacks per edge, buildable, road edges, north, limits} or None without a parcel."""
        if not isinstance(site, dict) or not site.get("boundary"):
            return None
        boundary = clean(expand_footprint(site["boundary"]))
        sb = site.get("setbacks") or {}
        per_edge = site.get("edge_setbacks")
        n = len(boundary)
        road, ds = [], []
        for i in range(n):
            a, b = boundary[i], boundary[(i + 1) % n]
            L = math.dist(a, b) or 1.0
            outward = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
            side = side_of(outward)
            front = str(site.get("road", "front"))
            is_road = side == front or (isinstance(site.get("road_edges"), list) and i in site["road_edges"])
            if is_road:
                road.append(i)
            if isinstance(per_edge, list) and i < len(per_edge):
                ds.append(float(per_edge[i]))
            elif is_road:
                ds.append(float(sb.get("front", 5.0)))
            elif side == {"front": "back", "back": "front", "left": "right", "right": "left"}.get(front, "back"):
                ds.append(float(sb.get("back", 3.0)))
            else:
                ds.append(float(sb.get("side", 3.0)))
        return {"boundary": boundary, "setbacks": ds, "buildable": inset_edges(boundary, ds), "road": road,
                "north": float(site.get("north", 0.0)), "taks": site.get("taks"), "kaks": site.get("kaks"),
                "max_height": site.get("max_height"), "max_floors": site.get("max_floors"),
                "name": str(site.get("name") or site.get("parcel") or "")}

    def site_report(self):
        """[(ok, text)] — coverage and floor-area ratios and setbacks against the parcel's limits."""
        st = self.site
        if not st:
            return []
        parcel = abs(area2(st["boundary"])) / 2
        base = abs(area2(self.polys[0])) / 2
        gross = sum(self.gross(k) for k in range(self.floors))
        out = [(True, f"Parsel alanı {parcel:.2f} m²")]
        taks, kaks = base / parcel if parcel else 0, gross / parcel if parcel else 0
        lim = st.get("taks")
        out.append((lim is None or taks <= float(lim) + 1e-6,
                    f"TAKS {taks:.2f} (taban {base:.2f} m²)" + (f" — sınır {float(lim):.2f}" if lim is not None else "")))
        lim = st.get("kaks")
        out.append((lim is None or kaks <= float(lim) + 1e-6,
                    f"KAKS / emsal {kaks:.2f} (toplam inşaat {gross:.2f} m²{', bodrum hariç' if self.cellar else ''})" + (f" — sınır {float(lim):.2f}" if lim is not None else "")))
        height = self.ridge_height()
        lim = st.get("max_height")
        out.append((lim is None or height <= float(lim) + 1e-6,
                    f"Bina yüksekliği {height:.2f} m" + (f" — sınır {float(lim):.2f} m" if lim is not None else "")))
        lim = st.get("max_floors")
        if lim is not None:
            out.append((self.floors <= int(lim), f"Kat adedi {self.floors} — sınır {int(lim)}"))
        outside = [q for poly in self.polys for q in poly if not inside(inset(st["buildable"], -0.02), q)]
        out.append((not outside, "Bina çekme mesafeleri içinde" if not outside else
                    f"Bina çekme mesafelerinin dışına taşıyor ({len(outside)} köşe, ör. {tuple(round(v, 2) for v in outside[0])})"))
        return out

    # ── floors ──
    def rooms_of(self, level):
        return (self.plan.get("floor_rooms") or {}).get(str(level)) or self.plan.get("rooms") or []

    def facade_walls(self, poly):
        centre = inset(poly, self.t / 2)
        inner = inset(poly, self.t)
        n = len(centre)
        out = []
        for i in range(n):
            a, b = centre[i], centre[(i + 1) % n]
            L = math.dist(a, b)
            if L < EPS:
                continue
            dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            e = self.t / 2
            a2, b2 = (a[0] - dx * e, a[1] - dy * e), (b[0] + dx * e, b[1] + dy * e)
            outward = (dy, -dx)
            w = WallLine(a2, b2, self.t, side_of(outward), margin=self.t, outward=outward,
                         quad=(tuple(poly[i]), tuple(poly[(i + 1) % n]), tuple(inner[(i + 1) % n]), tuple(inner[i])))
            out.append(w)
        return out

    def _place(self, walls, side, coord):
        """The facade wall of a side that runs past coord (x on front/back, y on left/right), and u along it."""
        cands = [w for w in walls if w.side == side]
        if not cands:
            return None, 0.0
        axis = 0 if side in ("front", "back") else 1

        def score(w):
            lo, hi = sorted((w.a[axis], w.b[axis]))
            gap = 0.0 if lo <= coord <= hi else min(abs(coord - lo), abs(coord - hi))
            depth = -w.a[1 - axis] if side in ("front", "left") else w.a[1 - axis]   # outermost first
            return (gap, -depth)
        w = min(cands, key=score)
        p = (coord, w.a[1]) if axis == 0 else (w.a[0], coord)
        return w, w.u_of(p)

    def _floor(self, level):
        poly = self.polys[level]
        walls = self.facade_walls(poly)
        ent, bal, win = self.ent, self.bal, self.win
        if level == 0 and not self.below:
            w, u = self._place(walls, ent.get("side", "front"), float(ent.get("x", 0.0)))
            if w is not None:
                w.add(u, float(ent["width"]), 0.0, min(float(ent["height"]), self.wall_h - 0.3), "entrance", self.wall_h)
        if bal and level >= int(bal.get("from_floor", 1)):
            for x in (float(v) for v in (bal.get("positions") or [])):
                w, u = self._place(walls, bal.get("side", "front"), x)
                if w is not None:
                    w.add(u, 0.95, 0.0, 2.2, "balcony", self.wall_h)
        blanks = self._asked_openings(level, walls)
        sides = set(win.get("sides") or [])
        for w in walls:
            if w.side in sides or (w.side == "angled" and len(sides) >= 4):
                clear = w.length - 2 * w.margin
                if clear < float(win["width"]) + 0.3:
                    continue
                n = max(1, int((clear - 0.8) // float(win["spacing"])))
                step = clear / n
                for k in range(n):
                    w.add(w.margin + step * (k + 0.5), float(win["width"]), float(win["sill"]), float(win["height"]),
                          "window", self.wall_h)
        for w in walls:
            w.openings = [o for o in w.openings if o not in blanks]
        rooms = self.rooms_of(level)
        for q in self.rooms_like(level, "lift"):               # a shaft has no window
            for w in walls:
                w.openings = [o for o in w.openings if o.kind != "window" or o.given or all(math.dist((min(max(x, q[0]), q[2]), min(max(y, q[1]), q[3])), (x, y)) > w.t for x, y in (w.point(o.u + s * o.width / 2) for s in (-1, -0.5, 0, 0.5, 1)))]
        planned, inner = self.plan.get("door_rule") == 2, []
        for a, b, _names in self._with_rails(level, rooms, interior_segments(rooms, inset(poly, self.t))):
            w = WallLine(a, b, self.ti, "")
            if w.length > 1.4 and not planned:                # drawn before doors were planned: they stay where the user saw them
                w.add(w.length / 2, 0.9, 0.0, 2.1, "door", self.wall_h)
            inner.append(w)
        walls += inner
        if planned:
            self._windows_clear(walls, inner)
        if self.plan.get("module"):
            self._on_module(walls, inner, float(self.plan["module"]))
        if self.plan.get("window_rule") in (2, 3):
            self._windows_by_room(walls, rooms)
        if self.plan.get("window_rule") == 3:                 # a rule of its own: a project drawn before it keeps its windows
            self._windows_for_all(walls, inner, rooms, blanks)
        if planned:
            self.door_notes += [f"{self.label(level)} · {n}" for n in DoorPlan(self, level, walls, inner, rooms).place()]
        return Floor(level, self.base + level * self.fh + self.ts, poly, walls, rooms, self.goes_up(level))

    def _with_rails(self, level, rooms, segments):
        """Between a gallery and the hall or the living room beside it stands a railing, not a wall."""
        kinds = [_Room(r) for r in rooms if isinstance(r, dict) and r.get("rect")]
        voids = [r for r in kinds if r.kind == "void"]
        if not voids or not level:
            return segments
        cuts = []
        for v in voids:
            for r in kinds:
                if r.kind not in ("hub", "living", "stair", "void") or r is v:
                    continue
                for k in (0, 1):                              # k: the axis across the shared edge
                    for at, other in ((v.box[k], r.box[k + 2]), (v.box[k + 2], r.box[k])):
                        lo, hi = max(v.box[1 - k], r.box[1 - k]), min(v.box[3 - k], r.box[3 - k])
                        if abs(at - other) < 0.05 and hi - lo > 0.3:
                            cuts.append((k, at, lo, hi))
                            if r.kind != "void":
                                self.rails.append((level, *(((at, lo), (at, hi)) if k == 0 else ((lo, at), (hi, at)))))
        out = []
        for a, b, names in segments:
            k = 0 if abs(a[0] - b[0]) < 1e-6 else 1
            spans = [tuple(sorted((a[1 - k], b[1 - k])))]
            for c, at, lo, hi in cuts:
                if c == k and abs(at - a[k]) < 0.05:
                    spans = [q for s, e in spans for q in ((s, min(e, lo)), (max(s, hi), e)) if q[1] - q[0] > 0.05]
            out += [((a[0], s), (a[0], e), names) if k == 0 else ((s, a[1]), (e, a[1]), names) for s, e in spans]
        return out

    def _asked_openings(self, level, walls):
        """plan["openings"]: a window, a glazed door or a garage door exactly where it was asked for, before FRIDAY spaces out its own.
        Returns the places that were asked to stay blank ("kind": "none")."""
        blanks = []
        for spec in self.plan.get("openings") or []:
            if not isinstance(spec, dict):
                continue
            on = spec.get("floors") if isinstance(spec.get("floors"), (list, tuple)) else [spec.get("floor", 0)]
            if str(level) not in {str(v) for v in on}:
                continue
            side = str(spec.get("side") or "front")
            kind = {"door": "balcony", "terrace": "balcony", "none": "none", "garage": "garage"}.get(str(spec.get("kind") or "window").lower(), "window")
            room = next((r for r in self.rooms_of(level) if spec.get("room") and _plain(r.get("name")) == _plain(spec["room"])), None)
            k = 0 if side in ("front", "back") else 1
            try:
                if spec.get("at") is not None:
                    at = float(spec["at"])
                elif room:
                    at = (float(room["rect"][k]) + float(room["rect"][k + 2])) / 2
                else:
                    continue
                size = {"garage": (2.6, 2.2), "balcony": (1.8, 2.2)}.get(kind, (1.4, 1.5))
                width, height = float(spec.get("width") or size[0]), float(spec.get("height") or size[1])
                sill = 0.0 if kind in ("garage", "balcony") else float(spec.get("sill", 0.9))
            except (TypeError, ValueError):
                continue
            cands = [w for w in walls if w.side == side and min(w.a[k], w.b[k]) - 0.3 <= at <= max(w.a[k], w.b[k]) + 0.3]
            if room and cands:                                     # the wall this room itself stands on
                edge = float(room["rect"][{"front": 1, "back": 3, "left": 0, "right": 2}[side]]) if side in SIDES else 0.0
                w = min(cands, key=lambda w: abs(w.a[1 - k] - edge))
                u = w.u_of((at, w.a[1]) if k == 0 else (w.a[0], at))
            else:
                w, u = self._place(walls, side, at)
            what = {"garage": "garaj kapısı", "balcony": "teras kapısı", "none": "boş yer"}.get(kind, "pencere")
            height = min(height, self.wall_h - 0.06 - sill)
            wide = abs(float(room["rect"][k + 2]) - float(room["rect"][k])) if room else math.inf
            if w is None or height < 0.3 or width > wide - 0.1 or w.add(u, width, sill, height, kind, self.wall_h) is None:
                self.notes.append(f"{'Zemin kat' if level == 0 else f'{level}. kat'}: istenen {what} ({width:g}×{height:.2f} m, {side}) duvara sığmadı.")
                continue
            w.openings[-1].given = True
            if kind == "none":
                blanks.append(w.openings[-1])
        return blanks

    def _windows_by_room(self, walls, rooms):
        """A bathroom, a WC or a garage does not get the living room's glass wall: a small window high in the wall."""
        kinds = [_Room(r) for r in rooms if isinstance(r, dict) and r.get("rect")]
        for w in walls:
            if not w.side:
                continue
            had = {}
            for o in list(w.openings):
                if o.kind != "window" or o.given:
                    continue
                s = -1 if w.outward and (w.dir[1] * w.outward[0] - w.dir[0] * w.outward[1]) > 0 else 1
                r = next((r for r in kinds if r.holds(w.point(o.u, s * (w.t / 2 + 0.3)), 0.05)), None)
                if r is None:
                    continue
                plain = _plain(r.name)
                small = (0.6, 0.6) if re.search(r"\bwc\b|tuvalet|hela|kiler|depo|teknik", plain) else (1.0, 0.6) if r.kind == "bath" else \
                    (1.2, 0.5) if "garaj" in plain else (0.8, 0.9) if "camasir" in plain else None
                if small is None:
                    continue
                if had.get(id(r)):                              # one is enough
                    w.openings.remove(o)
                    continue
                had[id(r)] = True
                head = min(self.wall_h - 0.3, 2.3)
                o.width, o.height = min(o.width, small[0]), min(small[1], head - 0.4)
                o.bottom = round(head - o.height, 3)

    def _windows_for_all(self, walls, inner, rooms, blanks):
        """No bedroom, living room or kitchen on an outer wall without a window: evenly spaced ones can all miss a room between two others.
        A bathroom or a WC gets its small high one."""
        sides = set(self.win.get("sides") or [])
        for r in (_Room(r) for r in rooms if isinstance(r, dict) and r.get("rect")):
            plain, size = _plain(r.name), (float(self.win["width"]), float(self.win["sill"]), float(self.win["height"]))
            if r.kind == "bath":
                wide, head = 0.6 if re.search(r"\bwc\b|tuvalet|hela", plain) else 1.0, min(self.wall_h - 0.3, 2.3)
                size = (wide, round(head - 0.6, 3), 0.6)
            elif r.kind in ("hub", "stair", "void") or not re.search(r"yatak|cocuk|misafir|ebeveyn|salon|oturma|mutfak|yemek|calisma|ofis|toplanti", plain):
                continue
            best = None
            for w in walls:
                if not w.side or w.side == "angled":
                    continue
                k = 0 if w.side in ("front", "back") else 1
                edge = {"front": r.box[1], "back": r.box[3], "left": r.box[0], "right": r.box[2]}[w.side]
                lo, hi = max(r.box[k], min(w.a[k], w.b[k])), min(r.box[k + 2], max(w.a[k], w.b[k]))
                if abs(w.a[1 - k] - edge) > w.t + 0.05 or hi - lo < 0.9:
                    continue
                own = lambda u: lo - 0.05 <= w.point(u)[k] <= hi + 0.05                                                     # noqa: B023, E731 - used at once
                if any(own(o.u) and o.kind in ("window", "balcony") for o in w.openings):
                    best = None
                    break
                if w.side not in sides:
                    continue
                spans, need = [(lo + 0.25, hi - 0.25)], 0.2
                for o in [*w.openings, *blanks]:              # where a blank was asked for it stays blank
                    at, half = w.point(o.u)[k], o.width / 2 + need
                    spans = [s for a, b in spans for s in ((a, min(b, at - half)), (max(a, at + half), b)) if s[1] - s[0] > 0.6]
                if spans:
                    a, b = max(spans, key=lambda s: s[1] - s[0])
                    if best is None or b - a > best[0]:
                        best = (b - a, w, (a + b) / 2, k)
            else:
                if best:
                    free, w, at, k = best
                    step = float(self.plan.get("module") or 0.05)
                    width = max(0.6, math.floor(min(size[0], free) / step + 1e-6) * step)
                    p = (at, w.a[1]) if k == 0 else (w.a[0], at)
                    u = round((w.u_of(p) - width / 2) / step) * step + width / 2
                    w.add(u, width, size[1], size[2], "window", self.wall_h)

    def _on_module(self, walls, inner, step):
        """The windows FRIDAY spaced out itself stand on whole steps from the corner (123.8 → 125), so a chain reads like an
        architect's; doors and balconies, which the user places, stay to the millimetre."""
        for w in walls:
            if not w.side or w.side == "angled":
                continue
            ends = [u for i in inner for p in (i.a, i.b) for u in [w.u_of(p)] if 0 < u < w.length and math.dist(w.point(u), p) <= w.t / 2 + 0.2]
            for o in w.openings:
                if o.kind != "window" or o.given:
                    continue
                left, right = (o.u - o.width / 2) / step, (o.u + o.width / 2) / step
                whole = abs(o.width / step - round(o.width / step)) < 1e-6
                a = [round(left), math.floor(left), math.ceil(left)] if whole else [math.ceil(left - 1e-6)]
                for lo in a:
                    width = o.width if whole else (math.floor(right + 1e-6) - lo) * step
                    u = lo * step + width / 2
                    if width >= 0.5 and w.margin <= lo * step and lo * step + width <= w.length - w.margin and \
                            all(abs(e - u) >= width / 2 + self.ti / 2 + 0.02 for e in ends) and \
                            all(q is o or abs(q.u - u) >= (q.width + width) / 2 + 0.09 for q in w.openings):
                        o.u, o.width = round(u, 4), round(width, 4)
                        break

    def _windows_clear(self, walls, inner):
        """No window stands across the end of an inner wall: it moves to the side with less way to go, or is parted by the wall."""
        need = self.ti / 2 + 0.06
        for w in walls:
            if not w.side:
                continue
            ends = []
            for i in inner:
                for p in (i.a, i.b):
                    u = w.u_of(p)
                    if 0 < u < w.length and math.dist(w.point(u), p) <= w.t / 2 + 0.2:
                        ends.append(u)
            for o in [o for o in w.openings if o.kind == "window" and not o.given]:
                hit = sorted(e for e in ends if abs(e - o.u) < o.width / 2 + need - 1e-9)
                if not hit:
                    continue
                others = [q for q in w.openings if q is not o]

                def free(u, width, others=others):
                    return w.margin + 0.1 <= u - width / 2 and u + width / 2 <= w.length - w.margin - 0.1 and \
                        all(abs(e - u) >= width / 2 + need - 1e-6 for e in ends) and all(abs(q.u - u) >= (q.width + width) / 2 + 0.15 for q in others)
                moved = min(((abs(u - o.u), u) for e in hit for u in (e - o.width / 2 - need, e + o.width / 2 + need) if free(u, o.width)), default=None)
                if moved and moved[0] <= 0.9:
                    o.u = moved[1]
                    continue
                marks = [o.u - o.width / 2] + [v for e in hit for v in (e - need, e + need)] + [o.u + o.width / 2]
                parts = [(a, b) for a, b in zip(marks[::2], marks[1::2]) if b - a >= 0.6]
                if parts:
                    k = w.openings.index(o)
                    w.openings[k:k + 1] = [Opening((a + b) / 2, b - a, o.bottom, o.height, "window") for a, b in parts]

    def stair(self, down=False):
        """The flights from a floor to the next one up; `down`: the ones that come up from the basement."""
        if self.cellar and (down or self.floors == 1):
            return self.cellar.stair()
        return stair_flights(self.stairs, self.fh, self.stair_spec) if self.stairs else None

    def stair_here(self, level):
        """The stair one sees on this floor's plan: the one going up, or on the last floor the one that arrives; None without one."""
        return self.stair() if self.goes_up(level) else self.stair(down=level == 0) if self.goes_down(level) else None

    # ── slabs and terraces ──
    def slab_poly(self, level):
        """Slab `level` (0 … floors): under floor `level`, over floor `level - 1`."""
        if level == 0:
            return self.polys[0]
        below = self.polys[level - 1]
        here = self.polys[level] if level < self.floors else below
        if here is not below and any(not inside(inset(below, -0.05), q) for q in here):     # the floor above stands out: its slab goes with it
            return union([below, here]) or below
        return below

    def terraces(self):
        """[(level, polygon of the slab, polygon of the floor on it)] where a floor is smaller than the one below."""
        out = []
        for k in range(1, self.floors):
            below, here = self.polys[k - 1], self.polys[k]
            if here is not below and any(outside_by(here, [q]) > 0.05 for q in below):       # a corner of the floor below lies open
                out.append((k, below, here))
        return out

    def terrace_area(self, level):
        """The open part of the slab under floor `level`, in m² (the floor itself may stand out over another edge)."""
        below, here = self.polys[level - 1], self.polys[level]
        both = union([below, here]) if rectilinear(below) and rectilinear(here) else None
        return abs(area2(both or below)) / 2 - abs(area2(here)) / 2

    @property
    def glass_rail(self):
        """Terraces with a glass railing instead of a solid parapet."""
        return str(self.plan.get("terrace_rail") or "").lower() in ("glass", "cam")

    def terrace_edges(self, step=0.05):
        """[(level, p, q)]: the open edges of every terrace — where the parapet stands — split exactly where the
        floor above starts (an edge half under the upper floor gets a parapet on its open half only)."""
        out = []
        for k, below, here in self.terraces():
            grow = inset(here, -0.05)
            n = len(below)
            for i in range(n):
                p, q = below[i], below[(i + 1) % n]
                L = math.dist(p, q)
                m = max(1, int(L / step))
                run = None
                for j in range(m + 1):
                    f = j / m
                    pt = (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
                    # the sample just inside the slab edge, so a shared facade line counts as covered
                    open_ = not inside(grow, pt)
                    if open_ and run is None:
                        run = f
                    if (not open_ or j == m) and run is not None:
                        end = f if open_ else (j - 1) / m
                        if (end - run) * L > 0.15:
                            a = self._to_wall((p[0] + (q[0] - p[0]) * run, p[1] + (q[1] - p[1]) * run), p, q, here)
                            b = self._to_wall((p[0] + (q[0] - p[0]) * end, p[1] + (q[1] - p[1]) * end), p, q, here)
                            out.append((k, a, b))
                        run = None
        return out

    @staticmethod
    def _to_wall(e, p, q, here):
        """An end of a parapet run moved onto the upper floor's outer face (where the run really stops)."""
        if math.dist(e, p) < 1e-6 or math.dist(e, q) < 1e-6:
            return e
        d = ((q[0] - p[0]), (q[1] - p[1]))
        best = e
        for i in range(len(here)):
            a, b = here[i], here[(i + 1) % len(here)]
            m = _line_meet(p, d, a, (b[0] - a[0], b[1] - a[1]))
            if m is not None and math.dist(m, e) < 0.15 and math.dist(m, e) < math.dist(best, e) + 0.15:
                if best is e or math.dist(m, e) < math.dist(best, e):
                    best = m
        return (round(best[0], 4), round(best[1], 4))

    # ── roof ──
    def _rect_roof(self, r, x, y, along_x=None):
        x0, y0, x1, y1 = r
        if not (x0 - EPS <= x <= x1 + EPS and y0 - EPS <= y <= y1 + EPS):
            return None
        tp = math.tan(math.radians(self.pitch))
        dx, dy = min(x - x0, x1 - x), min(y - y0, y1 - y)
        if along_x is None:
            along_x = (x1 - x0) >= (y1 - y0)
        if self.roof_type == "hip":
            return self.top + tp * min(dx, dy)
        return self.top + tp * (dy if along_x else dx)

    def roof_z(self, x, y):
        if self.roof_type == "flat":
            return self.top + 0.12 if inside(self.polys[-1], (x, y)) else None
        if self.roof_type == "shed":
            return self.shed_z(x, y) if inside(inset(self.eave, -0.001), (x, y)) else None
        best = None
        for r, along in zip(self.roof_rects, self.roof_along):
            z = self._rect_roof(r, x, y, along)
            if z is not None and (best is None or z > best):
                best = z
        return best

    def shed_z(self, x, y):
        """The single slope: from the low eave up to the other side, one plane over the whole building."""
        xs, ys = [p[0] for p in self.eave], [p[1] for p in self.eave]
        run = {"front": y - min(ys), "back": max(ys) - y, "left": x - min(xs), "right": max(xs) - x}.get(self.roof_low, y - min(ys))
        return self.top + math.tan(math.radians(self.pitch)) * run

    def ridge_height(self):
        if self.roof_type == "flat":
            return self.top + 0.12 + 0.9
        if self.roof_type == "shed":
            return max(self.shed_z(x, y) for x, y in self.eave)
        tp = math.tan(math.radians(self.pitch))
        return self.top + max(((y1 - y0) if along else (x1 - x0)) / 2 * tp
                              for (x0, y0, x1, y1), along in zip(self.roof_rects, self.roof_along))

    def _planes(self, r, x, y, along_x=None):
        """(height, plane key) of rectangle r's roof over (x, y); plane key (a, b, c): z = top + tan·(a·x + b·y + c)."""
        x0, y0, x1, y1 = r
        if not (x0 - EPS <= x <= x1 + EPS and y0 - EPS <= y <= y1 + EPS):
            return None
        if along_x is None:
            along_x = (x1 - x0) >= (y1 - y0)
        cand = []
        if self.roof_type == "hip" or along_x:
            cand += [((0, 1, round(-y0, 3)), y - y0), ((0, -1, round(y1, 3)), y1 - y)]
        if self.roof_type == "hip" or not along_x:
            cand += [((1, 0, round(-x0, 3)), x - x0), ((-1, 0, round(x1, 3)), x1 - x)]
        key, dist = min(cand, key=lambda kv: kv[1])
        return self.top + math.tan(math.radians(self.pitch)) * dist, key

    def roof_lines(self, step=0.1):
        """Every crease of the roof seen from above — ridges, hips and valleys — as exact straight lines."""
        if self.roof_type in ("flat", "shed") or not self.roof_rects:
            return []
        ex0, ey0 = min(p[0] for p in self.eave), min(p[1] for p in self.eave)
        nx = int((max(p[0] for p in self.eave) - ex0) / step) + 2
        ny = int((max(p[1] for p in self.eave) - ey0) / step) + 2
        owner = {}
        for i in range(nx):
            for j in range(ny):
                # a tiny irrational offset keeps samples off the lines where two planes tie exactly
                x, y = ex0 + (i + 0.5) * step + 0.0137, ey0 + (j + 0.5) * step + 0.0071
                best = None
                for r, along in zip(self.roof_rects, self.roof_along):
                    got = self._planes(r, x, y, along)
                    if got and (best is None or got[0] > best[0] + 1e-9):
                        best = got
                if best:
                    owner[(i, j)] = best
        pts = {}
        for (i, j), (z, k) in owner.items():
            for di, dj in ((1, 0), (0, 1)):
                o = owner.get((i + di, j + dj))
                if o and o[1] != k and abs(o[0] - z) < step * 2:
                    pair = tuple(sorted((k, o[1])))
                    pts.setdefault(pair, []).append((ex0 + (i + 0.5 + di / 2) * step, ey0 + (j + 0.5 + dj / 2) * step))
        out = []
        corners = list(self.eave)
        for (k1, k2), ps in pts.items():
            if len(ps) < 3:
                continue
            (a1, b1, c1), (a2, b2, c2) = k1, k2
            A, B, C = a1 - a2, b1 - b2, c1 - c2           # the planes meet on A·x + B·y + C = 0
            n = math.hypot(A, B)
            if n < EPS:
                continue
            d = (-B / n, A / n)
            p0 = (-A * C / n / n, -B * C / n / n)
            ts = [(p[0] - p0[0]) * d[0] + (p[1] - p0[1]) * d[1] for p in ps]
            a = (p0[0] + d[0] * min(ts), p0[1] + d[1] * min(ts))
            b = (p0[0] + d[0] * max(ts), p0[1] + d[1] * max(ts))
            def snap(q):
                c = min(corners, key=lambda c: math.dist(c, q))
                return c if math.dist(c, q) < 0.2 else q
            a, b = snap(a), snap(b)
            if math.dist(a, b) > 0.2:
                kind = "ridge" if A == 0 or B == 0 else "hip"
                out.append([a, b, kind])
        # ends that meet another crease end exactly where the two lines cross
        for i, li in enumerate(out):
            for end in (0, 1):
                e = li[end]
                if any(math.dist(e, c) < 1e-6 for c in corners):
                    continue
                best = None
                for j, lj in enumerate(out):
                    if i == j or min(math.dist(e, lj[0]), math.dist(e, lj[1])) > 0.35:
                        continue
                    di = (li[1][0] - li[0][0], li[1][1] - li[0][1])
                    dj = (lj[1][0] - lj[0][0], lj[1][1] - lj[0][1])
                    q = _line_meet(li[0], di, lj[0], dj)
                    if q is not None and math.dist(q, e) < 0.35 and (best is None or math.dist(q, e) < math.dist(best, e)):
                        best = q
                if best is not None:
                    li[end] = (round(best[0], 4), round(best[1], 4))
        return [(a, b, k) for a, b, k in out]


# ── doors ────────────────────────────────────────────────────────────────────
def _plain(name):
    return str(name or "").replace("İ", "i").replace("I", "ı").lower().translate(str.maketrans("çğıöşüâî", "cgiosuai")).strip()


_ROOM_KINDS = (("void", r"galeri bos|asma kat bos|\batrium\b|\bvoid\b"), ("lift", r"^asansor(?: kuyusu)?(?: \d+)?$|\blift\b|\belevator\b"), ("stair", r"^(?:ic )?merdiven(?:ler)?(?: \d+)?$|^merdiven (?:evi|kovasi|boslugu)$"), ("hub", r"\bhol\b|\bholu\b|koridor|antre|\bgiris\b|sirkulasyon|lobi|fuaye|sofa\b|gecis|\bcekirdek|corridor|hall\b"),
               ("bath", r"banyo|\bwc\b|tuvalet|dus\b|lavabo|hela|bath|toilet"), ("dress", r"giyinme|dressing"), ("store", r"depo|kiler|camasir|teknik|garaj|vestiyer|arsiv|store|laundry|tesisat|siginak|komurluk"),
               ("living", r"salon|oturma|yasam|living|\baile\b|\bstudyo|satis|kafe\b|dukkan|magaza|sergi|acik ofis"), ("dining", r"yemek|dining"),
               ("kitchen", r"mutfak|mutfag|kitchen|\bbar\b"),
               ("office", r"ofis|calisma|toplanti|kutuphane|mudur|office|study|atolye|derslik|sinif"), ("bed", r"yatak|cocuk|ebeveyn|misafir|bebek|bed|\boda(?:si)?\b"))
_UNIT = re.compile(r"\b(?:daire|konut|blok|no)\s*:?\s*([a-z]?\d+|[a-z])\b|\b([a-z]|\d+)\s*(?:nolu|numarali)?\s*(?:daire|blok)\b")
_THROUGH = {"hub": 0.0, "stair": 0.2, "living": 0.8, "dining": 1.0, "kitchen": 3.0, "office": 5.0, "dress": 5.0, "bed": 7.0, "store": 15.0, "bath": 25.0, "room": 3.0, "lift": 90.0, "void": 90.0}
_BETWEEN = {("hub", "hub"): 0.5, ("hub", "stair"): 0.5, ("dining", "kitchen"): 1.1, ("dining", "living"): 1.0, ("kitchen", "living"): 1.3, ("living", "stair"): 1.5, ("bed", "dress"): 1.2, ("bath", "dress"): 2.4,
            ("bath", "bed"): 3.5, ("bed", "living"): 3.0, ("bath", "living"): 4.0, ("kitchen", "store"): 1.2, ("bed", "bed"): 9.0, ("bed", "kitchen"): 9.0, ("bath", "kitchen"): 9.0, ("bath", "bath"): 9.0,
            ("bed", "stair"): 2.0, ("bath", "stair"): 2.0, ("kitchen", "stair"): 2.5, ("living", "living"): 1.2, ("office", "office"): 4.0}
_PRIVATE = {"bed", "bath", "dress", "store"}


class _Room:
    def __init__(self, r):
        x0, y0, x1, y1 = (float(v) for v in r["rect"][:4])
        self.name = str(r.get("name") or "Oda")
        self.box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        plain = _plain(self.name)
        m = _UNIT.search(plain)
        self.unit = (m[1] or m[2]) if m else ""
        self.kind = next((k for k, rx in _ROOM_KINDS if re.search(rx, plain)), "room")
        self.master = bool(re.search(r"ebeveyn|master|suit", plain))

    def holds(self, p, slack=0.0):
        return self.box[0] - slack <= p[0] <= self.box[2] + slack and self.box[1] - slack <= p[1] <= self.box[3] + slack


class DoorPlan:
    """Which rooms open into each other and where in the wall. A door in the middle of every wall — what stood here before —
    opened onto the steps of the stair, fell on the corner where another wall meets, and led to a bedroom through a kitchen.

    The rooms are joined from the entrance inwards along the way that disturbs least (hall before living room, living room
    before kitchen, never through a bedroom while there is another way); each room is entered once. Then each door goes
    near a corner of the wall the two rooms share, opens into the room it serves, against the wall, clear of the stair and of other
    doors. plan["doors"] holds the user's own wishes: {"rooms": ["Salon", "Hol"], "kind": "door" | "double" | "sliding" |
    "opening" | "none", "width": 0.9, "into": "Salon", "floor": 0, "at": 0…1 along the shared wall}."""

    def __init__(self, b, level, walls, inner, rooms):
        self.b, self.level, self.inner = b, level, inner
        self.rooms = [_Room(r) for r in rooms if isinstance(r, dict) and r.get("rect")]
        self.entrance = next((w.point(o.u, -0.6) for w in walls for o in w.openings if o.kind == "entrance"), None)
        self.notes, self.swings = [], []
        for w in walls:                                       # what the entrance and the balcony doors need for themselves
            for o in w.openings:
                if o.kind in ("entrance", "balcony"):
                    self.swings.append(self._zone(w, o.u, o.width, -1, min(o.width, 1.0)))
        self.stair_box, self.steps_at = None, []
        up, down = b.goes_up(level), b.goes_down(level)
        if up or down:
            x0, y0, x1, y1 = (float(v) for v in b.stairs)
            self.stair_box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            st = b.stair()
            under = st if level else stair_flights(b.stairs, min(4.5, max(2.3, _number(basement_of(b.plan).get("height"), 2.8))), b.stair_spec) if down else None
            ends = ([(st["flights"][0], 0)] if up else []) + ([(under["flights"][-1], 1)] if down else [])
            for (start, way, l0, l1, _z, count, going), last in ends:      # where one stands before the first step, or after the last
                run, lane = (start + way * (count * going + 0.45), (l0 + l1) / 2) if last else (start - way * 0.45, (l0 + l1) / 2)
                self.steps_at.append((lane, run) if st["along_y"] else (run, lane))

    # ── geometry ──
    @staticmethod
    def _zone(w, u, width, side, depth):
        """The rectangle in front of an opening on one side of its wall."""
        pts = [w.point(u - width / 2, side * w.t / 2), w.point(u + width / 2, side * w.t / 2),
               w.point(u - width / 2, side * (w.t / 2 + depth)), w.point(u + width / 2, side * (w.t / 2 + depth))]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    @staticmethod
    def _hit(a, b, by=0.02):
        return a[0] < b[2] - by and b[0] < a[2] - by and a[1] < b[3] - by and b[1] < a[3] - by

    def shared(self, p, q):
        """[(wall, u from, u to)]: the pieces of inner wall with p on one side and q on the other, without the corners."""
        out = []
        for w in self.inner:
            flat = abs(w.dir[0]) > abs(w.dir[1])
            k = 1 if flat else 0                               # the axis across the wall
            at = w.a[k]
            for lo, hi in ((p, q), (q, p)):
                if abs(lo.box[k + 2] - at) <= 0.2 and abs(hi.box[k] - at) <= 0.2:
                    s = max(lo.box[1 - k], hi.box[1 - k], min(w.a[1 - k], w.b[1 - k]))
                    e = min(lo.box[3 - k], hi.box[3 - k], max(w.a[1 - k], w.b[1 - k]))
                    if e - s > 0.75:
                        ends = sorted(w.u_of((s, at) if flat else (at, s)) if v == s else w.u_of((e, at) if flat else (at, e)) for v in (s, e))
                        out.append((w, ends[0] + self.b.ti / 2, ends[1] - self.b.ti / 2))
        return out

    def _on_steps(self, zone):
        """Would one step out of this door onto the side of the stair? Free where the stair begins or ends."""
        if self.stair_box is None or not self._hit(zone, self.stair_box, 0.05):
            return False
        grown = (zone[0] - 0.35, zone[1] - 0.35, zone[2] + 0.35, zone[3] + 0.35)
        return not any(grown[0] <= x <= grown[2] and grown[1] <= y <= grown[3] for x, y in self.steps_at)

    def best(self, p, q, wish=None, anchor=None):
        """(cost, wall, opening, swing zone) for the best place of a door between p and q, or None."""
        wish = wish or {}
        into = q if _plain(wish.get("into")) == _plain(q.name) and wish.get("into") else p if wish.get("into") else self.into(p, q)
        leaf, width = self.leaf(p, q, wish)
        found = None
        for w, u0, u1 in self.shared(p, q):
            here = min(width, u1 - u0 - 0.12) if leaf == "none" else width
            if here < 0.7 or u1 - u0 < here + 0.12 - 1e-6:
                here = 0.8 if u1 - u0 >= 0.92 and leaf != "none" else 0
                if not here:
                    continue
            n = (w.dir[1], -w.dir[0])
            mid = ((into.box[0] + into.box[2]) / 2 - w.a[0], (into.box[1] + into.box[3]) / 2 - w.a[1])
            side = 1 if mid[0] * n[0] + mid[1] * n[1] > 0 else -1
            lo, hi = u0 + 0.06 + here / 2, u1 - 0.06 - here / 2
            steps = max(1, int((hi - lo) / 0.05))
            for i in range(steps + 1):
                u = lo + (hi - lo) * i / steps
                if any(abs(o.u - u) < (o.width + here) / 2 + 0.15 for o in w.openings):
                    continue
                corner = min(u - here / 2 - u0, u1 - u - here / 2)
                cost = abs(corner - 0.1) * 0.6 if leaf != "none" else abs(u - (u0 + u1) / 2) * 0.3
                if wish.get("at") is not None:
                    cost = abs(u - (u0 + (u1 - u0) * min(1.0, max(0.0, float(wish["at"]))))) * 20
                swing = self._zone(w, u, here, side, here if leaf in ("swing", "double") else 0.6)
                other = self._zone(w, u, here, -side, 0.7)
                for z, weight in ((swing, 40), (other, 40)):
                    if self._on_steps(z):
                        cost += weight
                if self.stair_box and leaf == "swing" and self._hit(swing, self.stair_box, 0.05):
                    cost += 25                                 # a leaf over the steps, even where they begin
                cost += sum(6 for z in self.swings if self._hit(swing, z)) + sum(2 for z in self.swings if self._hit(other, z))
                near = [s for s in self.steps_at if any(r.kind == "stair" or (r.kind == "hub" and r.holds(s)) for r in (p, q))]
                if near and leaf != "none" or "stair" in (p.kind, q.kind) and self.steps_at:       # the way from the stair is short
                    cost += (0.4 if "stair" in (p.kind, q.kind) else 0.12 if bool(p.unit) != bool(q.unit) else 0.05) * min(math.dist(w.point(u), s) for s in near or self.steps_at)
                beside = (u - here / 2 - u0, u1 - u - here / 2)       # wall left on either side of the opening
                if leaf == "slide":                            # the leaf needs its own width of wall to go to
                    cost += 8 * max(0.0, here - max(beside)) + (0.6 * corner if max(beside) >= here else 0)
                if anchor is not None:                         # and the way through the room to it
                    cost += 0.06 * math.dist(w.point(u), anchor)
                if found is None or cost < found[0] - 1e-9:
                    low = beside[0] <= beside[1]                # hinged at the jamb by the corner, so it opens against that wall
                    found = (cost, w, Opening(u, here, 0.0, min(2.1, self.b.wall_h - 0.1), "door", not low, side, leaf, (p.name, q.name)), swing)
        return found

    # ── which rooms, which door ──
    @staticmethod
    def into(p, q):
        """The room a leaf opens into: the one that is entered, never the hall."""
        order = {"hub": 0, "stair": 0, "living": 1, "dining": 2, "kitchen": 3, "office": 4, "room": 4, "bed": 5, "store": 6, "dress": 6, "bath": 7, "lift": 8, "void": 9}
        if bool(p.unit) != bool(q.unit):
            return p if p.unit else q
        return p if order[p.kind] > order[q.kind] else q

    @staticmethod
    def leaf(p, q, wish):
        kind = {"opening": "none", "open": "none", "sliding": "slide", "slide": "slide", "double": "double", "door": "swing"}.get(str(wish.get("kind", "")).lower())
        pair = {p.kind, q.kind}
        if "lift" in pair:
            return "lift", 0.9
        if kind is None:
            open_ = bool(p.unit) == bool(q.unit) and (pair <= {"hub", "stair"} or pair in ({"living", "stair"}, {"dining", "living"}, {"dining", "kitchen"}))
            kind = "none" if open_ else "swing"
        width = {"none": 1.4, "double": 1.6, "slide": 0.9}.get(kind) or (1.0 if bool(p.unit) != bool(q.unit) else 0.8 if pair & {"bath", "store", "dress"} else 0.9)
        said = str(wish.get("width") or "").replace(",", ".")
        if re.fullmatch(r"\d+(?:\.\d+)?", said):
            width = min(4.0, max(0.7, float(said)))
        return kind, width

    @staticmethod
    def price(p, q):
        """How much it disturbs to go from one of these rooms to the other."""
        if "void" in (p.kind, q.kind):
            return None                                       # one looks into a gallery, one does not walk into it
        if "lift" in (p.kind, q.kind):
            r = q if p.kind == "lift" else p
            return {"hub": 1.0, "stair": 1.5, "living": 4.0}.get(r.kind) if not r.unit else None
        if p.unit and q.unit and p.unit != q.unit:
            return None                                       # two flats
        if bool(p.unit) != bool(q.unit):                      # the door of a flat: into its hall, else its living room
            home = p if p.unit else q
            return {"hub": 1.0, "living": 2.5, "dining": 4.0, "kitchen": 5.0}.get(home.kind, 14.0)
        pair = tuple(sorted((p.kind, q.kind)))
        if pair == ("bath", "bed") and (p.master or q.master):
            return 0.9
        if "hub" in pair and pair not in _BETWEEN:
            return 1.0
        return _BETWEEN.get(pair, 5.0)

    def wishes(self):
        out = []
        for d in self.b.plan.get("doors") or []:
            if not isinstance(d, dict) or not isinstance(d.get("rooms"), (list, tuple)) or len(d["rooms"]) != 2:
                continue
            if d.get("floor") is not None and str(d["floor"]) != str(self.level):
                continue
            two = [next((r for r in self.rooms if _plain(r.name) == _plain(n)), None) or
                   next((r for r in self.rooms if _plain(n) and _plain(r.name).startswith(_plain(n))), None) for n in d["rooms"]]
            if all(two) and two[0] is not two[1]:
                out.append((two[0], two[1], d))
        return out

    def place(self):
        rooms, notes = self.rooms, self.notes
        if len(rooms) < 2:
            return notes
        wishes = self.wishes()
        closed = {frozenset((id(p), id(q))) for p, q, d in wishes if str(d.get("kind", "")).lower() == "none"}
        asked = [(p, q, d) for p, q, d in wishes if frozenset((id(p), id(q))) not in closed]
        edges = {}
        for i, p in enumerate(rooms):
            for q in rooms[i + 1:]:
                price = self.price(p, q)
                if price is None:
                    continue
                spot = self.best(p, q)
                if spot is not None:
                    edges[(i, rooms.index(q, i + 1))] = price + (30 if spot[0] >= 25 else 0)
        for unit in {r.unit for r in rooms if r.unit} if any(not r.unit for r in rooms) else ():       # one front door for a flat
            doors = sorted((c, e) for e, c in edges.items() if {rooms[e[0]].unit, rooms[e[1]].unit} == {unit, ""})
            for _c, e in doors[1:]:
                del edges[e]
        for p, q, d in asked:                                  # the user's doors come on top of the others; they take none away
            if self.best(p, q, d) is not None:
                edges.setdefault(tuple(sorted((rooms.index(p), rooms.index(q)))), 20.0)
        root = self.root()
        cost, came, heap = {root: 0.0}, {}, [(0.0, root)]
        while heap:
            c, i = heapq.heappop(heap)
            if c > cost.get(i, math.inf):
                continue
            for (a, z), price in edges.items():
                if i not in (a, z):
                    continue
                j = z if i == a else a
                new = c + price + (_THROUGH[rooms[i].kind] if i != root else 0.0)
                if new < cost.get(j, math.inf) - 1e-9:
                    cost[j], came[j] = new, i
                    heapq.heappush(heap, (new, j))
        joined = {tuple(sorted((i, j))): {} for j, i in came.items()}
        for p, q, d in asked:
            joined[tuple(sorted((rooms.index(p), rooms.index(q))))] = d
        for i, p in enumerate(rooms):                          # a dining place is open to the kitchen and to the living room
            for j in range(i + 1, len(rooms)):
                q = rooms[j]
                if {p.kind, q.kind} in ({"dining", "kitchen"}, {"dining", "living"}) and p.unit == q.unit and (i, j) in edges:
                    joined.setdefault((i, j), {})
        def way_in(i, j):
            """Where one enters the room the door is reached through: the middle of its wall to the room before it."""
            near = i if came.get(j) == i else j if came.get(i) == j else None
            if near is None:
                return None
            if near == root:
                return self.entrance if self.level == 0 else None
            walls = self.shared(rooms[near], rooms[came[near]])
            return walls[0][0].point((walls[0][1] + walls[0][2]) / 2) if walls else None
        joined = {k: d for k, d in joined.items() if frozenset((id(rooms[k[0]]), id(rooms[k[1]]))) not in closed}
        # the tight walls first, so that a wide one gives way
        for (i, j), wish in sorted(joined.items(), key=lambda kv: (not kv[1], sum(u1 - u0 for _w, u0, u1 in self.shared(rooms[kv[0][0]], rooms[kv[0][1]])))):
            spot = self.best(rooms[i], rooms[j], wish, way_in(i, j))
            if spot is None:
                notes.append(f"{rooms[i].name} ile {rooms[j].name} arasına kapı sığmadı.")
                continue
            _cost, w, o, swing = spot
            w.openings.append(o)
            self.swings.append(swing)
            if _cost >= 25 and not wish:
                notes.append(f"{rooms[i].name} ile {rooms[j].name} arasındaki geçiş basamakların yanına açılıyor; merdivenin önünde boş yer yok.")
        reached, todo = {root}, [root]
        while todo:
            i = todo.pop()
            more = {a + z - i for a, z in joined if i in (a, z)} - reached
            reached |= more
            todo += more
        for j, r in enumerate(rooms):
            if r.kind == "void":
                continue
            if j not in reached and not any(j in k for k in joined):
                notes.append(f"{r.name}: kapısız kaldı" + ("." if j in came else "; girilebilecek bir odaya komşu değil ya da arasına kapı sığmıyor."))
            elif j not in reached:
                notes.append(f"{r.name}: girişten buraya kapılarla ulaşılamıyor.")
            elif j in came and r.kind == "bath" and rooms[came[j]].kind in ("bed", "dress") and not r.master and sum(q.kind == "bed" and q.unit == r.unit for q in rooms) > 1 and \
                    not any(q.kind == "bath" and q.unit == r.unit and came.get(k) is not None and rooms[came[k]].kind not in _PRIVATE for k, q in enumerate(rooms)):
                notes.append(f"{r.name}: katın tek banyosu ama ancak {rooms[came[j]].name} içinden girilebiliyor.")
            elif j in came and r.kind != "stair" and rooms[came[j]].kind in _PRIVATE and not (r.kind in ("bath", "dress") and rooms[came[j]].kind in ("bed", "dress")):
                notes.append(f"{r.name}: ancak {rooms[came[j]].name} içinden girilebiliyor.")
            elif j in came and r.kind in ("bed", "bath") and rooms[came[j]].kind == "kitchen":
                notes.append(f"{r.name}: ancak {rooms[came[j]].name} içinden girilebiliyor.")
        return notes

    def root(self):
        """Where one comes in: the room behind the entrance, upstairs the room where the stair arrives."""
        rooms = self.rooms
        at = self.entrance if self.level == 0 and self.entrance else self.steps_at[-1] if self.steps_at else None
        order = ("hub", "stair", "living")
        if at is not None:
            here = sorted((r for r in rooms if r.holds(at, 0.35)), key=lambda r: order.index(r.kind) if r.kind in order else 9)
            if here and (self.level == 0 or here[0].kind in order):
                return rooms.index(here[0])
        for kind in ("stair", "hub", "living"):
            got = [r for r in rooms if r.kind == kind]
            if got:
                return rooms.index(max(got, key=lambda r: (r.box[2] - r.box[0]) * (r.box[3] - r.box[1])))
        return 0


def _number(v, default):
    try:
        return float(str(v).replace(",", ".")) if v is not None else default
    except ValueError:
        return default


def basement_of(plan) -> dict:
    """plan["basement"] when it has rooms: {"rooms", "height", "footprint", "lightwells": true | false | [room names]}, else {}."""
    spec = (plan or {}).get("basement")
    return spec if isinstance(spec, dict) and isinstance(spec.get("rooms"), list) and any(isinstance(r, dict) and r.get("rect") for r in spec["rooms"]) else {}


def _boxes(rooms, kind):
    return [r.box for r in (_Room(q) for q in rooms if isinstance(q, dict) and q.get("rect")) if r.kind == kind]


def stair_flights(rect, rise, spec=None):
    """The stair as flights — one answer for the 3D models, the plan, the section and the checks.
    {"along_y", "flights": [(start on the run axis, direction ±1, lane0, lane1, z above the floor, steps, going)],
     "landings": [(run0, run1, lane0, lane1, z)], "riser", "steps"}; the run axis is y when along_y, else x.
    spec: {"type": "auto" | "straight" | "u", "riser": 0.15–0.19}; auto = one flight if it fits, else a U
    (two flights side by side and a landing at the far end)."""
    spec = spec or {}
    x0, y0, x1, y1 = rect
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    riser = min(max(float(spec.get("riser", 0.175)), 0.15), 0.19)
    n = max(2, math.ceil(rise / riser))
    h = rise / n
    along_y = str(spec.get("axis", "y")) != "x" if abs((y1 - y0) - (x1 - x0)) < 1e-3 else (y1 - y0) > (x1 - x0)
    Ln, Wd = ((y1 - y0), (x1 - x0)) if along_y else ((x1 - x0), (y1 - y0))
    a0, a1 = (y0, y1) if along_y else (x0, x1)
    l0, l1 = (x0, x1) if along_y else (y0, y1)
    kind = str(spec.get("type", "auto"))
    flights, landings = [], []
    if kind == "straight" or (kind == "auto" and n * 0.26 <= Ln):
        going = min(0.3, Ln / n)
        flights.append((a0, 1, l0, l1, 0.0, n, going))
    else:
        half = n // 2
        landing = min(max(Wd / 2, 1.0), Ln * 0.35)
        going = min(0.3, (Ln - landing) / max(half, n - half))
        mid = (l0 + l1) / 2
        flights.append((a0, 1, l0, mid - 0.02, 0.0, half, going))
        landings.append((a1 - landing, a1, l0, l1, half * h))
        flights.append((a1 - landing, -1, mid + 0.02, l1, half * h, n - half, going))
    if spec.get("reverse"):                               # starts from the far end (a turned or mirrored building)
        flights = [(a0 + a1 - s, -d, p, q, z, c, g) for s, d, p, q, z, c, g in flights]
        landings = [(a0 + a1 - hi, a0 + a1 - lo, p, q, z) for lo, hi, p, q, z in landings]
    if spec.get("swap_lanes"):                            # goes up on the other side first
        flights = [(s, d, l0 + l1 - q, l0 + l1 - p, z, c, g) for s, d, p, q, z, c, g in flights]
    return {"along_y": along_y, "flights": flights, "landings": landings, "riser": h, "steps": n}


def split_rects(poly, holes=()):
    """A right-angled outline without its holes as rectangles that touch and do not overlap."""
    xs = sorted({round(v, 4) for v in [p[0] for p in poly] + [h[i] for h in holes for i in (0, 2)]})
    ys = sorted({round(v, 4) for v in [p[1] for p in poly] + [h[i] for h in holes for i in (1, 3)]})
    out = []
    for y0, y1 in zip(ys, ys[1:]):
        row, y = [], (y0 + y1) / 2
        if y1 - y0 < 1e-3:
            continue
        for x0, x1 in zip(xs, xs[1:]):
            x = (x0 + x1) / 2
            if x1 - x0 > 1e-3 and inside(poly, (x, y)) and not any(h[0] < x < h[2] and h[1] < y < h[3] for h in holes):
                if row and abs(row[-1][1] - x0) < 2e-3:
                    row[-1] = (row[-1][0], x1)
                else:
                    row.append((x0, x1))
        for a, e in row:
            same = next((q for q in out if q[0] == a and q[2] == e and abs(q[3] - y0) < 2e-3), None)
            if same:
                same[3] = y1
            else:
                out.append([a, y0, e, y1])
    return [tuple(q) for q in out]


def interior_segments(rooms, inner):
    """Room edges that have the building on both sides (the facade is excluded), merged where rooms share them.
    `inner` is the inside face of the outer walls."""
    TOL = 0.31
    horiz, vert = {}, {}
    for r in rooms:
        x0, y0, x1, y1 = (float(v) for v in r["rect"])
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        for y in (y0, y1):
            ok = _intersect(scan(inner, y - TOL, True), scan(inner, y + TOL, True))
            for a, b in _intersect([(x0, x1)], ok):
                horiz.setdefault(round(y, 2), []).append((a, b, r["name"]))
        for x in (x0, x1):
            ok = _intersect(scan(inner, x - TOL, False), scan(inner, x + TOL, False))
            for a, b in _intersect([(y0, y1)], ok):
                vert.setdefault(round(x, 2), []).append((a, b, r["name"]))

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


def net_area(room, b: Building, level: int = 0) -> float:
    """Room area inside its walls: the room clipped to the floor, half an inner wall off every inside edge."""
    x0, y0, x1, y1 = (float(v) for v in room["rect"])
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    inner = inset(b.polys[min(level, len(b.polys) - 1)], b.t)
    h = b.ti / 2

    def edge_inside(y=None, x=None):
        if y is not None:
            return bool(_intersect(scan(inner, y - 0.31), scan(inner, y + 0.31)))
        return bool(_intersect(scan(inner, x - 0.31, False), scan(inner, x + 0.31, False)))
    cx0 = x0 + (h if edge_inside(x=x0) else 0)
    cx1 = x1 - (h if edge_inside(x=x1) else 0)
    cy0 = y0 + (h if edge_inside(y=y0) else 0)
    cy1 = y1 - (h if edge_inside(y=y1) else 0)
    # clip to the inside of the walls by sampling (rooms are rectangles, the floor may not be)
    n = 24
    hits = sum(inside(inner, (cx0 + (cx1 - cx0) * (i + 0.5) / n, cy0 + (cy1 - cy0) * (j + 0.5) / n))
               for i in range(n) for j in range(n))
    return max(0.0, (cx1 - cx0) * (cy1 - cy0) * hits / (n * n))


def doors_of(plan) -> dict:
    """{(floor, the two rooms' names): (leaf, width)} of the inner doors as they are drawn."""
    b = Building(dict(plan, door_rule=2))
    return {(f.level, frozenset(o.rooms)): (o.leaf, round(o.width, 2)) for f in b.levels for w in f.walls for o in w.openings if o.rooms}
