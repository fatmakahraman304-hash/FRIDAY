"""What stands on, over and around the building besides walls, slabs and roof — one list of solids for every output.

Slab edges, fins and louvers of a modern house, a pergola, a carport, chimneys, solar panels, roof lights, garden walls. The plans,
sections and elevations, the DXF / IFC / OBJ / SketchUp models and Blender all read this list, so what is seen in 3D is what is drawn.

    parts(b)            → [Part]     every part of a Building, in metres, ground at z = 0
    problems(b)         → [str]      a pergola standing in the house, a chimney off the roof …
    cladding(b)         → [(floor, side, material)]   the facades dressed in timber, stone or dark panel

The plan's own fields (rects are [x0, y0, x1, y1]; each may be one object or a list):
    "pergola":     {"rect", "height": 2.6, "material": "wood"|"metal", "beams": "x"|"y"}      open slats on posts
    "carport":     {"rect", "height": 2.6}                                                    a flat roof on posts
    "chimney":     {"at": [x, y], "size": [0.6, 0.6], "above": 1.0, "material": "plaster"|"stone"|"metal"}
    "solar":       {"count": 8, "tilt": 15, "faces": "front"} or {"rect", …}                  panels on the roof
    "skylights":   {"rect"}                                                                   a roof light on a flat roof
    "garden_wall": {"path": [[x, y], …], "height": 1.2, "thickness": 0.2, "material": "plaster"|"stone"|"wood"|"metal", "gate": rect}

Pure Python (no bpy, no Qt); Blender loads it as the module `_arch_parts`.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass


def _layout():
    mod = sys.modules.get("_arch_layout")                          # inside Blender
    if mod is None:
        from plugins import _arch_layout as mod
    return mod


@dataclass
class Part:
    kind: str                # sacak | cerceve | jaluzi | pergola | carport | baca | solar | isiklik | bahce_duvari
    name: str
    poly: list               # seen from above, counter-clockwise
    low: list                # height of the underside at each corner
    high: list               # height of the top at each corner
    mat: str                 # white | wood | metal | glass | solar | stone | concrete | water
    built: bool = False      # Blender's modern layer makes this one itself

    @property
    def z0(self):
        return min(self.low)

    @property
    def z1(self):
        return max(self.high)

    @property
    def level(self):
        return self.z1 - min(self.high) < 1e-6 and max(self.low) - self.z0 < 1e-6

    def faces(self):
        """Its outside as polygons of (x, y, z)."""
        lo = [(x, y, z) for (x, y), z in zip(self.poly, self.low)]
        hi = [(x, y, z) for (x, y), z in zip(self.poly, self.high)]
        n = len(lo)
        return [lo[::-1], hi] + [[lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]] for i in range(n)]


NAMES = {"sacak": "Saçak", "cerceve": "Cephe çerçevesi", "jaluzi": "Ahşap jaluzi", "pergola": "Pergola", "carport": "Araç sundurması",
         "baca": "Baca", "solar": "Güneş paneli", "isiklik": "Çatı ışıklığı", "havuz": "Havuz", "teras": "Dış teras", "bahce_duvari": "Bahçe duvarı",
         "galeri": "Galeri korkuluğu", "kuranglez": "Işıklık (kuranglez)", "asansor": "Asansör kabini", "kule": "Asansör kulesi"}
MATERIAL = {"wood": "wood", "ahşap": "wood", "ahsap": "wood", "timber": "wood", "metal": "metal", "alüminyum": "metal", "çelik": "metal", "dark": "metal",
            "stone": "stone", "taş": "stone", "tas": "stone", "traverten": "stone", "concrete": "concrete", "beton": "concrete"}


def _specs(v):
    return [v] if isinstance(v, dict) else [s for s in v if isinstance(s, dict)] if isinstance(v, (list, tuple)) else []


def _rect(r):
    x0, y0, x1, y1 = (float(v) for v in r[:4])
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _num(spec, key, value, lo, hi):
    try:
        return min(hi, max(lo, float(spec.get(key, value))))
    except (TypeError, ValueError):
        return value


def _mat(spec, default="white"):
    return MATERIAL.get(str(spec.get("material") or "").lower(), default)


def _box(kind, x0, y0, x1, y1, z0, z1, mat, name="", built=False):
    return Part(kind, name or NAMES[kind], [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [z0] * 4, [z1] * 4, mat, built)


def _flat(kind, poly, z0, z1, mat, name="", built=False):
    poly = [(float(x), float(y)) for x, y in poly]
    if _layout().area2(poly) < 0:
        poly = poly[::-1]
    return Part(kind, name or NAMES[kind], poly, [z0] * len(poly), [z1] * len(poly), mat, built)


def band(edges, t):
    """Mitred outlines of a strip of width t standing inside connected edges (parapets, slab edges)."""
    def off(p, q):
        L = math.dist(p, q)
        dx, dy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        return (p[0] - dy * t, p[1] + dx * t), (dx, dy)

    def meet(a, b):
        (p0, d0), (p1, d1) = a, b
        det = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(det) < 1e-9:
            return None
        k = ((p1[0] - p0[0]) * d1[1] - (p1[1] - p0[1]) * d1[0]) / det
        return (p0[0] + d0[0] * k, p0[1] + d0[1] * k)
    out = []
    for p, q in edges:
        li = off(p, q)
        prev = next((e for e in edges if math.dist(e[1], p) < 1e-6), None)
        nxt = next((e for e in edges if math.dist(e[0], q) < 1e-6), None)
        a = (meet(off(*prev), li) if prev else None) or li[0]
        b = (meet(li, off(*nxt)) if nxt else None) or (li[0][0] + q[0] - p[0], li[0][1] + q[1] - p[1])
        quad = [(float(x), float(y)) for x, y in (p, q, b, a)]
        out.append(quad if _layout().area2(quad) > 0 else quad[::-1])
    return out


# ── the modern facade: the same sizes as _blender_modern.py ──────────────────
def _sides(v, default):
    return set(default) if v is None or v is True else {str(s) for s in (v if isinstance(v, (list, tuple)) else [v])}


def _floors(v, b):
    return set(range(b.floors)) if v is None else {int(k) for k in (v if isinstance(v, (list, tuple)) else [v])}


def _facades(b, sides, floors):
    return [(f, w) for f in b.levels if f.level in floors for w in f.walls if w.side in sides and w.side in _layout().SIDES]


def _along(w, u0, u1, off0, off1):
    """A rectangle beside a facade: from u0 to u1 along it (from its start), off0 to off1 metres out of its outer face."""
    (ax, ay), (dx, dy), (nx, ny) = w.a, w.dir, w.outward
    a, b = w.t / 2 + off0, w.t / 2 + off1
    return [(ax + dx * u + nx * o, ay + dy * u + ny * o) for u, o in ((u0, a), (u1, a), (u1, b), (u0, b))]


def slab_edges(poly, ov, sides):
    """The outer edges of a slab that stands out by ov on some sides: it ends flush with the walls on the others."""
    L, n = _layout(), len(poly)
    out = []
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        k = math.dist(p, q) or 1.0
        out.append(L.side_of(((q[1] - p[1]) / k, -(q[0] - p[0]) / k)) in sides)
    ext = L.inset_edges(poly, [-ov if on else 0.0 for on in out])
    return [(ext[i], ext[(i + 1) % n]) for i in range(n) if out[i]]


def _modern(b):
    m, L, out = b.modern, _layout(), []
    if not m:
        return out
    ov = _num(m, "overhang", 0.0, 0.0, 3.0)
    if ov > 0.01:
        sides, thick = _sides(m.get("overhang_sides"), L.SIDES), _num(m, "fascia", 0.35, 0.1, 1.0)
        for level in range(1, b.floors + 1):
            edges = slab_edges(b.polys[level - 1], ov, sides)
            z = level * b.fh + b.ts
            out += [_flat("sacak", quad, z - thick, z + (0.12 if level == b.floors else 0.0), "white", f"Saçak {level}", True) for quad in band(edges, ov)]
    if m.get("frames"):
        reach, fin = max(ov, 0.3), _num(m, "fin", 0.3, 0.05, 1.0)
        for f, w in _facades(b, _sides(m["frames"], L.SIDES), _floors(m.get("frame_floors"), b)):
            for u in (-w.t / 2, w.length + w.t / 2 - fin):
                out.append(_flat("cerceve", _along(w, u, u + fin, 0.0, reach), f.level * b.fh + b.ts, (f.level + 1) * b.fh, "white", built=True))
    for spec in _specs(m.get("louvers")):
        gap, deep, wide, off = (_num(spec, k, v, *lim) for k, v, lim in (("spacing", 0.16, (0.06, 1.0)), ("depth", 0.18, (0.02, 1.0)), ("width", 0.045, (0.01, 0.5)), ("offset", 0.25, (0.0, 2.0))))
        lo, hi = (spec.get("span") or [0.0, 1.0])[:2]
        for f, w in _facades(b, _sides(spec.get("sides"), ("front",)), _floors(spec.get("floors"), b)):
            u, end = float(lo) * w.length + 0.05, float(hi) * w.length - 0.05
            while u <= end:
                out.append(_flat("jaluzi", _along(w, u - wide / 2, u + wide / 2, off, off + deep), f.z, f.z + b.wall_h, _mat(spec, "wood"), built=True))
                u += gap
    return out


def cladding(b):
    """[(floor, side, "wood" | "stone" | "metal" | "white" | "concrete")] — the later one wins, as it does in Blender."""
    got = {}
    for spec in _specs(b.modern.get("cladding") if b.modern else None):
        for k in _floors(spec.get("floors"), b):
            for s in _sides(spec.get("sides"), _layout().SIDES):
                got[k, s] = MATERIAL.get(str(spec.get("material") or "wood").lower(), "white")
    return [(k, s, m) for (k, s), m in sorted(got.items())]


# ── what the architect adds ──────────────────────────────────────────────────
def _touches(b, rect, gap=0.35):
    """The sides of rect that lean on the ground floor's walls: no posts there."""
    x0, y0, x1, y1 = rect
    L, out = _layout(), set()
    poly = b.polys[0]
    for side, pts in (("left", [(x0 - gap, y) for y in (y0 + .2, (y0 + y1) / 2, y1 - .2)]), ("right", [(x1 + gap, y) for y in (y0 + .2, (y0 + y1) / 2, y1 - .2)]),
                      ("front", [(x, y0 - gap) for x in (x0 + .2, (x0 + x1) / 2, x1 - .2)]), ("back", [(x, y1 + gap) for x in (x0 + .2, (x0 + x1) / 2, x1 - .2)])):
        if sum(L.inside(poly, p) for p in pts) >= 2:
            out.add(side)
    return out


def _posts(kind, b, rect, z, mat, size, name):
    x0, y0, x1, y1 = rect
    lean = _touches(b, rect)
    nx, ny = max(2, math.ceil((x1 - x0) / 4.5) + 1), max(2, math.ceil((y1 - y0) / 4.5) + 1)
    out = []
    for i in range(nx):
        for j in range(ny):
            if 0 < i < nx - 1 and 0 < j < ny - 1:
                continue
            if (i == 0 and "left" in lean) or (i == nx - 1 and "right" in lean) or (j == 0 and "front" in lean) or (j == ny - 1 and "back" in lean):
                continue
            x, y = x0 + (x1 - x0 - size) * i / (nx - 1), y0 + (y1 - y0 - size) * j / (ny - 1)
            out.append(_box(kind, x, y, x + size, y + size, 0.0, z, mat, name + " ayağı"))
    return out


def _pergola(b, spec):
    x0, y0, x1, y1 = rect = _rect(spec["rect"])
    mat, h = _mat(spec, "wood"), _num(spec, "height", 2.6, 2.1, 6.0) + b.ts
    s = 0.12
    out = _posts("pergola", b, rect, h - 0.2, mat, s, "Pergola")
    for q in ((x0, y0, x1, y0 + s), (x0, y1 - s, x1, y1), (x0, y0 + s, x0 + s, y1 - s), (x1 - s, y0 + s, x1, y1 - s)):
        out.append(_box("pergola", *q, h - 0.2, h, mat, "Pergola kirişi"))
    across = str(spec.get("beams") or ("y" if x1 - x0 >= y1 - y0 else "x")) == "y"          # the slats run the short way
    lo, hi = (x0, x1) if across else (y0, y1)
    n = max(1, round((hi - lo - 2 * s) / 0.35))
    for i in range(1, n):
        v = lo + s + (hi - lo - 2 * s) * i / n - 0.025
        out.append(_box("pergola", *((v, y0 + s, v + 0.05, y1 - s) if across else (x0 + s, v, x1 - s, v + 0.05)), h - 0.16, h - 0.02, mat, "Pergola latası"))
    return out


def _carport(b, spec):
    rect = _rect(spec["rect"])
    h = _num(spec, "height", 2.6, 2.1, 5.0) + b.ts
    return _posts("carport", b, rect, h, "metal", 0.14, NAMES["carport"]) + [_box("carport", *rect, h, h + 0.22, _mat(spec, "white"), "Sundurma tavanı")]


def _roof_at(b, x, y):
    z = b.roof_z(x, y)
    return z if z is not None else next((k * b.fh + b.ts for k in range(b.floors - 1, -1, -1) if _layout().inside(b.polys[k], (x, y))), 0.0)


def _chimney(b, spec):
    x, y = (float(v) for v in spec["at"][:2])
    w, d = ((float(v) for v in spec["size"][:2]) if isinstance(spec.get("size"), (list, tuple)) else (0.6, 0.6))
    top = b.ridge_height() if b.roof_type != "flat" else b.top + 1.02
    top += _num(spec, "above", 0.8, 0.3, 4.0)
    base = min(_roof_at(b, x + i * w / 2, y + j * d / 2) for i in (-1, 1) for j in (-1, 1)) - 0.1
    e = 0.06
    return [_box("baca", x - w / 2, y - d / 2, x + w / 2, y + d / 2, base, top, _mat(spec)),
            _box("baca", x - w / 2 - e, y - d / 2 - e, x + w / 2 + e, y + d / 2 + e, top, top + 0.08, "concrete", "Baca şapkası")]


PANEL = (1.13, 1.72)                      # one panel, metres


def _panel(b, x, y, faces, tilt, on_slope):
    """One panel centred on (x, y): on a slope it lies on the roof, on a flat roof it stands on a frame and leans towards `faces`."""
    w, d = PANEL
    c = 1.0 if on_slope else math.cos(math.radians(tilt))
    hx, hy = (w / 2, d * c / 2) if faces in ("front", "back") else (d * c / 2, w / 2)
    poly = [(x - hx, y - hy), (x + hx, y - hy), (x + hx, y + hy), (x - hx, y + hy)]
    if on_slope:
        zs = [b.roof_z(*p) for p in poly]
        if None in zs:
            return None
        zs = [z + 0.2 for z in zs]
    else:
        run = {"front": lambda p: p[1] - y + hy, "back": lambda p: y + hy - p[1], "left": lambda p: p[0] - x + hx, "right": lambda p: x + hx - p[0]}[faces]
        zs = [b.top + 0.27 + run(p) * math.tan(math.radians(tilt)) for p in poly]
    return Part("solar", NAMES["solar"], poly, zs, [z + 0.04 for z in zs], "solar")


def _solar(b, spec):
    L = _layout()
    faces = str(spec.get("faces") or _sunny(b))
    faces = faces if faces in L.SIDES else "front"
    tilt = _num(spec, "tilt", 15.0, 0.0, 45.0)
    slope = b.roof_type != "flat"
    roof = b.polys[-1] if not slope else b.eave
    keep = L.inset(roof, 0.55 if not slope else 0.3)
    x0, y0, x1, y1 = _rect(spec["rect"]) if spec.get("rect") else (min(p[0] for p in keep), min(p[1] for p in keep), max(p[0] for p in keep), max(p[1] for p in keep))
    want = int(_num(spec, "count", 999 if spec.get("rect") else 8, 1, 400))
    if slope and faces not in (sides := _slopes(b)) and sides:
        faces = sides[0]
    others = [p.poly for s in (_specs(b.plan.get("chimney")), _specs(b.plan.get("skylights"))) for one in s
              for p in ((_chimney(b, one) if one.get("at") else _skylight(b, one)) if one.get("at") or one.get("rect") else [])]
    turn = faces in ("left", "right")
    w, d = PANEL
    pitch_w, pitch_d = w + 0.03, (d + 0.03) if slope else d * (math.cos(math.radians(tilt)) + 1.6 * math.sin(math.radians(tilt))) + 0.25       # rows far enough apart not to shade each other
    lo_w, hi_w, lo_d, hi_d = (y0, y1, x0, x1) if turn else (x0, x1, y0, y1)
    nw = int((hi_w - lo_w + 0.03) / pitch_w)
    v = lo_d + d / 2
    rows = []
    while v + d / 2 <= hi_d + 1e-6:
        rows.append(v)
        v += pitch_d
    if faces in ("back", "right"):
        rows.reverse()
    first = lo_w + (hi_w - lo_w - nw * pitch_w) / 2 + pitch_w / 2
    # a compact field: a few to a row, not one long line
    per = nw if want >= nw * len(rows) else min(nw, max(1, math.ceil(want / max(1, min(len(rows), round(math.sqrt(want / 2)) or 1)))))
    best = []
    for per in range(per, nw + 1):                                 # wider rows when a chimney or a hip takes places away
        got = _field(b, rows, first + (nw - per) // 2 * pitch_w, per, pitch_w, want, turn, keep, others, slope, faces, tilt)
        if len(got) > len(best):
            best = got
        if len(best) >= want:
            break
    return best


def _field(b, rows, first, per, pitch_w, want, turn, keep, others, slope, faces, tilt):
    """Rows of panels from `first`, `per` to a row, without those that would hang over or stand on something."""
    L, out = _layout(), []
    w, d = PANEL
    for v in rows:
        for i in range(per):
            if len(out) >= want:
                return out
            u = first + i * pitch_w
            x, y = (v, u) if turn else (u, v)
            hx, hy = (d / 2, w / 2) if turn else (w / 2, d / 2)
            box = [(x - hx, y - hy), (x + hx, y - hy), (x + hx, y + hy), (x - hx, y + hy)]
            if not all(L.inside(keep, (px * 0.999 + x * 0.001, py * 0.999 + y * 0.001)) for px, py in box):
                continue
            if any(x - hx < max(p[0] for p in o) + .2 and x + hx > min(p[0] for p in o) - .2 and y - hy < max(p[1] for p in o) + .2 and y + hy > min(p[1] for p in o) - .2 for o in others):
                continue
            if slope:                                             # the whole panel on one plane that falls towards `faces`
                g = {"front": (0, 1), "back": (0, -1), "left": (1, 0), "right": (-1, 0)}[faces]
                a, c = b.roof_z(x, y), b.roof_z(x + g[0] * 0.05, y + g[1] * 0.05)
                corners = [b.roof_z(*p) for p in box]
                if a is None or c is None or c <= a + 1e-6 or None in corners:
                    continue
                t = (c - a) / 0.05
                if any(abs(z - (a + t * ((p[0] - x) * g[0] + (p[1] - y) * g[1]))) > 0.02 for z, p in zip(corners, box)):
                    continue
            got = _panel(b, x, y, faces, tilt, slope)
            if got:
                out.append(got)
    return out


def _slopes(b):
    if b.roof_type == "hip":
        return list(_layout().SIDES)
    if b.roof_type == "shed":
        return [b.roof_low]
    return ["front", "back"] if b.roof_along and b.roof_along[0] else ["left", "right"]


def _sunny(b):
    """The side of the building nearest to south, by the site's north."""
    site = b.plan.get("site") if isinstance(b.plan.get("site"), dict) else {}
    a = math.radians(float(site.get("north") or 0.0) + 180.0)
    v = (math.sin(a), math.cos(a))
    return max(_layout().SIDES, key=lambda s: {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}[s][0] * v[0] + {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}[s][1] * v[1])


def _skylight(b, spec):
    if b.roof_type != "flat":
        return []
    x0, y0, x1, y1 = _rect(spec["rect"])
    z, t = b.top + 0.12, 0.12
    return [_box("isiklik", *q, z, z + 0.35, "metal", "Işıklık kasası") for q in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0 + t, x0 + t, y1 - t), (x1 - t, y0 + t, x1, y1 - t))] + \
        [_box("isiklik", x0 + t, y0 + t, x1 - t, y1 - t, z + 0.28, z + 0.34, "glass", "Işıklık camı")]


def _wall(spec):
    h, t, mat = _num(spec, "height", 1.2, 0.3, 4.0), _num(spec, "thickness", 0.2, 0.03, 0.6), _mat(spec)
    gate = _rect(spec["gate"]) if isinstance(spec.get("gate"), (list, tuple)) and len(spec["gate"]) == 4 else None
    path = [(float(p[0]), float(p[1])) for p in spec.get("path") or []]
    out = []
    for p, q in zip(path, path[1:]):
        L = math.dist(p, q)
        if L < 0.1:
            continue
        d, holes = ((q[0] - p[0]) / L, (q[1] - p[1]) / L), []
        if gate:                                                   # the gate's rectangle cuts the wall
            us = [i / 200 * L for i in range(201) if gate[0] <= p[0] + d[0] * i / 200 * L <= gate[2] and gate[1] <= p[1] + d[1] * i / 200 * L <= gate[3]]
            if us:
                holes = [(min(us), max(us))]
        runs = [(0.0, L)] if not holes else [(0.0, holes[0][0]), (holes[0][1], L)]
        for a, e in runs:
            if e - a > 0.05:
                n = (-d[1] * t / 2, d[0] * t / 2)
                a2, e2 = a - (t / 2 if a == 0.0 else 0.0), e + (t / 2 if e == L else 0.0)
                c = [(p[0] + d[0] * u + s * n[0], p[1] + d[1] * u + s * n[1]) for u, s in ((a2, -1), (e2, -1), (e2, 1), (a2, 1))]
                out.append(_flat("bahce_duvari", c, 0.0, h, mat))
    return out


MAKE = (("pergola", _pergola, "rect"), ("carport", _carport, "rect"), ("chimney", _chimney, "at"), ("solar", _solar, ""), ("skylights", _skylight, "rect"),
        ("garden_wall", lambda b, s: _wall(s), "path"))


def _outdoor(b):
    """The pool and the paved terrace, as the plan's own fields give them (the sheets have a pool drawing of their own)."""
    out = []
    pool = b.plan.get("pool") if isinstance(b.plan.get("pool"), dict) and b.plan["pool"].get("rect") else None
    ter = b.plan.get("terrace") if isinstance(b.plan.get("terrace"), dict) else None
    if not pool and not (ter and ter.get("rect")):
        return out
    top = _num(ter or {}, "height", b.ts, 0.0, 2.0)
    hole = _rect(pool["rect"]) if pool else None
    deck = _num(pool or {}, "deck", 1.6, 0.0, 10.0)
    x0, y0, x1, y1 = _rect(ter["rect"]) if ter and ter.get("rect") else (hole[0] - deck, hole[1] - deck, hole[2] + deck, hole[3] + deck)
    mat = _mat(ter or {}, "stone")
    rest = [(x0, y0, x1, y1)]
    if hole:
        a, c, e, g = max(x0, hole[0]), max(y0, hole[1]), min(x1, hole[2]), min(y1, hole[3])
        if a < e and c < g:
            rest = [(x0, y0, x1, c), (x0, g, x1, y1), (x0, c, a, g), (e, c, x1, g)]
        t, bottom = 0.25, top - _num(pool, "depth", 1.4, 0.3, 4.0)
        hx0, hy0, hx1, hy1 = hole
        for q in ((hx0, hy0, hx1, hy0 + t), (hx0, hy1 - t, hx1, hy1), (hx0, hy0 + t, hx0 + t, hy1 - t), (hx1 - t, hy0 + t, hx1, hy1 - t)):
            out.append(_box("havuz", *q, bottom, top, "stone", "Havuz perdesi", True))
        out.append(_box("havuz", *hole, bottom - 0.2, bottom, "stone", "Havuz tabanı", True))
        out.append(_box("havuz", hx0 + t, hy0 + t, hx1 - t, hy1 - t, bottom, top - 0.08, "water", "Havuz suyu", True))
    return out + [_box("teras", *q, 0.0, top, mat, "Dış teras", True) for q in rest if q[2] - q[0] > 0.02 and q[3] - q[1] > 0.02]


def _inside(b):
    """The gallery's railing, the light wells of the basement, the lift with its pit."""
    out = []
    rails = [(k, p, q, "Galeri") for k, p, q in b.rails] + [(k, p, q, "Merdiven boşluğu") for k in range(b.floors) for p, q in b.guards(k)]
    for level, p, q, what in rails:
        z = level * b.fh + b.ts
        (x0, x1), (y0, y1) = sorted((p[0], q[0])), sorted((p[1], q[1]))
        flat = y1 - y0 < 1e-6
        for t, za, zb, mat, name in ((0.02, 0.0, 1.0, "glass", f"{what} korkuluğu"), (0.05, 1.0, 1.04, "metal", f"{what} küpeştesi")):
            out.append(_box("galeri", x0 - (0 if flat else t / 2), y0 - (t / 2 if flat else 0), x1 + (0 if flat else t / 2), y1 + (t / 2 if flat else 0), z + za, z + zb, mat, name))
    for (x0, y0, x1, y1), w, o in b.wells():
        z0, z1, t = b.cellar.levels[0].z + o.bottom - 0.3, 0.12, 0.15
        n = w.outward
        for box in ((x0 - t, y0 - t, x0, y1 + t), (x1, y0 - t, x1 + t, y1 + t), (x0, y0 - t, x1, y0), (x0, y1, x1, y1 + t)):
            m = ((box[0] + box[2]) / 2 - (x0 + x1) / 2, (box[1] + box[3]) / 2 - (y0 + y1) / 2)
            if m[0] * n[0] + m[1] * n[1] < -0.2:                   # the house's own wall closes this side
                continue
            q = (max(box[0], x0) if n[0] > 0.5 else box[0], max(box[1], y0) if n[1] > 0.5 else box[1], min(box[2], x1) if n[0] < -0.5 else box[2], min(box[3], y1) if n[1] < -0.5 else box[3])
            out.append(_box("kuranglez", *q, z0, z1, "concrete"))
        out.append(_box("kuranglez", x0, y0, x1, y1, z0 - 0.12, z0, "concrete", "Işıklık tabanı"))
    lift = b.lift()
    if lift:
        x0, y0, x1, y1 = lift["box"]
        out.append(_box("asansor", x0 + 0.2, y0 + 0.2, x1 - 0.2, y1 - 0.2, lift["low"] + 0.02, lift["low"] + 2.2, "metal"))
        up = lift["high"] + lift["head"] + 0.15
        if b.roof_type == "flat" and up > b.top + 0.3:             # a passenger lift needs more room over its last stop than a storey has
            out.append(_box("kule", x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2, b.top + 0.12, up, "concrete"))
    return out


def parts(b, outdoor=False) -> list:
    if b.below:                                                    # the house lists its basement's
        return []
    out = _modern(b) + _inside(b) + (_outdoor(b) if outdoor else [])
    if b.roof_type == "shed":                                      # the walls go up to the slope
        top = b.polys[-1] if _layout().area2(b.polys[-1]) > 0 else b.polys[-1][::-1]
        out.append(Part("cati_duvari", "Çatı altı duvarı", [tuple(p) for p in top], [b.top] * len(top), [b.shed_z(*p) - 0.01 for p in top], "white"))
    for key, make, need in MAKE:
        for spec in _specs(b.plan.get(key)):
            if need and not spec.get(need):
                continue
            try:
                out += make(b, spec)
            except (TypeError, ValueError, IndexError) as exc:
                note = f"'{key}' okunamadı, çizilmedi ({exc})."
                if note not in b.notes:
                    b.notes.append(note)
    return out


def _floors_agree(b):
    """The lift stands over itself on every floor; a gallery looks down into a room."""
    out, last = [], None
    levels = b.all_levels()
    for i, (bb, f) in enumerate(levels):
        here = bb.rooms_like(f.level, "lift")
        for q in here:
            if min(q[2] - q[0], q[3] - q[1]) < 1.4:
                out.append(f"{bb.label(f.level)}: asansör kuyusu {q[2] - q[0]:.2f}×{q[3] - q[1]:.2f} m; en az 1,40×1,40 m olmalı.")
        if last is not None and len(here) != len(last[1]) and i > last[0]:
            out.append(f"Asansör her katta yok ({bb.label(f.level)}); kuyu bütün katlarda aynı yerde olmalı.")
        elif last is not None and any(all(max(abs(a - c) for a, c in zip(q, u)) > 0.05 for u in last[1]) for q in here):
            out.append(f"{bb.label(f.level)}: asansör kuyusu alttaki katla aynı yerde değil.")
        last = (i, here)
    if last and len(levels) < 2 and last[1]:
        out.append("Tek katlı, bodrumsuz evde asansörün çıkacağı kat yok.")
    for f in b.levels:
        for q in b.rooms_like(f.level, "void"):
            if not f.level:
                out.append("Galeri boşluğu zemin katta olmaz; üst katta, salonun üstünde olmalı.")
            elif b.stairs and min(q[2], max(b.stairs[0], b.stairs[2])) - max(q[0], min(b.stairs[0], b.stairs[2])) > 0.1 and min(q[3], max(b.stairs[1], b.stairs[3])) - max(q[1], min(b.stairs[1], b.stairs[3])) > 0.1:
                out.append(f"{f.level}. kat: galeri boşluğu merdivenin üstüne geliyor.")
    if b.cellar:
        inner = b.cellar.levels[0].poly
        for r in b.cellar.rooms_of(0):
            x0, y0, x1, y1 = _rect(r["rect"])
            if any(_layout().outside_by(inner, [p]) > 0.05 for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
                out.append(f"Bodrum: {r.get('name')} bodrumun dışına taşıyor.")
    return out


def problems(b) -> list[str]:
    """What stands where it cannot."""
    L, out = _layout(), _floors_agree(b)
    foot = L.inset(b.polys[0], 0.05)
    for key, name in (("pergola", "Pergola"), ("carport", "Araç sundurması")):
        for spec in _specs(b.plan.get(key)):
            try:
                x0, y0, x1, y1 = _rect(spec.get("rect") or [])
            except (TypeError, ValueError):
                out.append(f"{name}: rect [x0,y0,x1,y1] olmalı.")
                continue
            if min(x1 - x0, y1 - y0) < 1.2 or max(x1 - x0, y1 - y0) > 30:
                out.append(f"{name} ölçüsü gerçekçi değil ({x1 - x0:.1f}×{y1 - y0:.1f} m).")
            if any(L.inside(foot, (x0 + (x1 - x0) * i / 6, y0 + (y1 - y0) * j / 6)) for i in range(7) for j in range(7)):
                out.append(f"{name} binanın içine düşüyor; binanın dışına, duvarına bitişik koy.")
    roof = b.polys[-1]
    for spec in _specs(b.plan.get("chimney")):
        try:
            at = tuple(float(v) for v in spec["at"][:2])
        except (KeyError, TypeError, ValueError):
            out.append("Baca: at [x, y] olmalı.")
            continue
        if not L.inside(roof, at):
            out.append(f"Baca ({at[0]:g}, {at[1]:g}) çatının dışında.")
    for spec in _specs(b.plan.get("skylights")):
        try:
            x0, y0, x1, y1 = _rect(spec.get("rect") or [])
        except (TypeError, ValueError):
            out.append("Çatı ışıklığı: rect [x0,y0,x1,y1] olmalı.")
            continue
        if b.roof_type != "flat":
            out.append("Çatı ışıklığı yalnız düz (teras) çatıda çiziliyor.")
        elif not all(L.inside(L.inset(roof, 0.3), p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
            out.append("Çatı ışıklığı çatının dışına taşıyor.")
    for spec in _specs(b.plan.get("solar")):
        try:
            want = int(spec.get("count") or 0)
        except (TypeError, ValueError):
            want = 0
        got = len(_solar(b, spec))
        if want and got < want:
            out.append(f"Çatıya {want} güneş paneli sığmıyor, en çok {got} tane sığıyor.")
    return out
