"""The building's parts (plugins/_arch_parts.py) on the office's sheets: slab edges, louvers, pergola, chimney, panels, garden walls.

    plan(d, b, level)               over / beside a floor: what hangs above dashed, what stands on the ground in full
    roof(d, b)                      seen from above
    section(d, b, c, along_x, Z)    cut parts filled, the ones behind as lines
    elevation(d, b, H, view, Z)     each part where it is seen: what stands in front hides what is behind it
    dress(d, b, …)                  timber boards, stone courses … on the facades they cover

Lines only, as a CAD drawing is; a part in front takes away the lines under it instead of painting over them.
"""
from __future__ import annotations

import math

from core import office_style as st
from plugins import _arch_parts as pt
from plugins._arch_layout import inside, inset, scan

LAYER = {"sacak": "03", "cerceve": "03", "jaluzi": "002", "pergola": "002", "carport": "03", "baca": "030", "solar": "0.20", "isiklik": "0.20", "bahce_duvari": "duvar", "korkuluk": "030", "kule": "030"}
SAID = {"wood": "ahşap kaplama", "stone": "doğal taş kaplama", "metal": "antrasit kompozit panel", "concrete": "brüt beton", "brick": "tuğla kaplama"}
QUIET = ("cati_duvari", "galeri", "kuranglez", "asansor")          # inside the house or under the ground: the plans and sections draw them


def _parts(b):
    return [p for p in pt.parts(b) if p.kind not in QUIET]


# ── hiding ───────────────────────────────────────────────────────────────────
def _outside(p, q, box):
    """The pieces of the line p–q that are not under the box."""
    x0, y0, x1, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for d, lo, hi, s in ((dx, x0, x1, p[0]), (dy, y0, y1, p[1])):
        if abs(d) < 1e-9:
            if s <= lo + 1e-6 or s >= hi - 1e-6:                   # beside it, or on its edge: seen
                return [(p, q)]
            continue
        a, e = sorted(((lo - s) / d, (hi - s) / d))
        t0, t1 = max(t0, a), min(t1, e)
    if t1 - t0 < 1e-6:
        return [(p, q)]
    at = lambda t: (p[0] + dx * t, p[1] + dy * t)                  # noqa: E731
    n = math.hypot(dx, dy)
    return [(a, e) for a, e, long_ in ((p, at(t0), t0 * n), (at(t1), q, (1 - t1) * n)) if long_ > 0.004]


def hide(items, box):
    """The drawing's items with everything under the box taken away (letters, dimensions and hatches stay)."""
    out = []
    for item in items:
        kind, layer, data = item
        if kind == "line":
            got = _outside(data[0], data[1], box)
            out += [item] if got == [(data[0], data[1])] else [("line", layer, (a, e, *data[2:])) for a, e in got]
        elif kind == "ltline":
            got = _outside(data[0], data[1], box)
            out += [item] if got == [(data[0], data[1])] else [("ltline", layer, (a, e, data[2])) for a, e in got]
        elif kind == "poly" and not data[2]:
            pts = data[0]
            sides = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if data[1] else [])
            cut = [(s, _outside(*s, box)) for s in sides]
            if all(got == [s] for s, got in cut):
                out.append(item)
            else:
                out += [("line", layer, (a, e, data[3] if len(data) > 3 else 1)) for _s, got in cut for a, e in got]
        else:
            out.append(item)
    return out


# ── plans ────────────────────────────────────────────────────────────────────
def _cross(d, x0, y0, x1, y1, layer):
    d.ltline((x0, y0), (x1, y1), layer)
    d.ltline((x0, y1), (x1, y0), layer)


def _outline(d, poly, layer, dashed=False):
    if dashed:
        for p, q in zip(poly, poly[1:] + poly[:1]):
            d.ltline(p, q, layer)
    else:
        d.poly(poly, layer)


def _slab_edge(d, items, layer, dashed):
    """Slab edges on neighbouring sides are one piece: no line where two of them meet."""
    lines = []
    for p in items:
        lines += [tuple(sorted((tuple(round(v, 3) for v in a), tuple(round(v, 3) for v in e)))) for a, e in zip(p.poly, p.poly[1:] + p.poly[:1])]
    for a, e in {ln for ln in lines if lines.count(ln) == 1}:
        d.ltline(a, e, layer) if dashed else d.line(a, e, layer)


def _big(d, b, spec_key, name, small):
    """The frame, the X and the name of a pergola or a carport."""
    for spec in pt._specs(b.plan.get(spec_key)):
        try:
            x0, y0, x1, y1 = pt._rect(spec["rect"])
        except (KeyError, TypeError, ValueError):
            continue
        _outline(d, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "002", dashed=not small)
        _cross(d, x0, y0, x1, y1, "TARAMA")
        h = min(st.ROOM, (x1 - x0 - 0.3) / len(name) / 0.95)
        if h > 0.07:
            d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 0.16), name, h, "kap-penc")
            d.text(((x0 + x1) / 2, (y0 + y1) / 2 - 0.16), st.area((x1 - x0) * (y1 - y0)), st.AREA, "kap-penc")


def plan(d, b, level):
    ps = _parts(b)
    over = f"Saçak {level + 1}"
    _slab_edge(d, [p for p in ps if p.kind == "sacak" and p.name == over], "OLÇÜ", True)
    z0 = level * b.fh + b.ts
    for p in ps:
        if p.kind in ("jaluzi", "cerceve") and p.z0 <= z0 + 1.2 <= p.z1:           # cut at 1.20 m
            d.poly(p.poly, LAYER[p.kind])
    if level == 0:
        _big(d, b, "pergola", "PERGOLA", False)
        _big(d, b, "carport", "ARAÇ SUNDURMASI", False)
        for p in ps:
            if p.name.endswith("ayağı"):
                d.poly(p.poly, "duvar")


def reach(b, side):
    """How far pergola and carport stand out on a side: the dimensions go outside them."""
    out = 0.0
    for key in ("pergola", "carport"):
        for spec in pt._specs(b.plan.get(key)):
            try:
                x0, y0, x1, y1 = pt._rect(spec["rect"])
            except (KeyError, TypeError, ValueError):
                continue
            if {"front": y1, "back": -y0, "left": x1, "right": -x0}[side] <= {"front": b.y0, "back": -b.y1, "left": b.x0, "right": -b.x1}[side] + 0.8:
                out = max(out, {"front": b.y0 - y0, "back": y1 - b.y1, "left": b.x0 - x0, "right": x1 - b.x1}[side])
    return out


def roof(d, b):
    ps = _parts(b)
    levels = {p.name for p in ps if p.kind == "sacak"}
    for name in levels:
        _slab_edge(d, [p for p in ps if p.name == name], "03" if name.endswith(str(b.floors)) else "TARAMA", False)
    solar = [p for p in ps if p.kind == "solar"]
    for p in solar:
        d.poly(p.poly, "0.20")
        (x0, y0), (x1, y1) = p.poly[0], p.poly[2]
        for i in (1, 2):
            d.line((x0 + (x1 - x0) * i / 3, y0), (x0 + (x1 - x0) * i / 3, y1), "TARAMA")
    if solar:
        x = sum(q[0] for p in solar for q in p.poly) / 4 / len(solar)
        y = min(q[1] for p in solar for q in p.poly) - 0.22
        d.text((x, y), f"{len(solar)} adet güneş paneli", st.NOTE, "15")
    for p in ps:
        if p.kind == "baca" and p.mat != "concrete":
            d.poly(p.poly, "030")
            (x0, y0), (x1, y1) = p.poly[0], p.poly[2]
            d.line((x0, y0), (x1, y1), "030")
            d.line((x0, y1), (x1, y0), "030")
            d.text(((x0 + x1) / 2, y0 - 0.16), "baca", 0.10, "02")
        elif p.kind == "kule":
            d.poly(p.poly, "030")
            d.text((sum(q[0] for q in p.poly) / 4, sum(q[1] for q in p.poly) / 4), "asansör kulesi", 0.10, "02")
        elif p.kind == "isiklik":
            d.poly(p.poly, "0.20")
            if p.mat == "glass":
                (x0, y0), (x1, y1) = p.poly[0], p.poly[2]
                d.text(((x0 + x1) / 2, (y0 + y1) / 2), "ışıklık", 0.10, "02")
    _big(d, b, "pergola", "PERGOLA", True)
    _big(d, b, "carport", "ARAÇ SUNDURMASI", True)


def site(d, b):
    for p in _parts(b):
        if p.kind == "bahce_duvari":
            d.poly(p.poly, "duvar")
    for key, name in (("pergola", "PERGOLA"), ("carport", "ARAÇ SUNDURMASI")):
        for spec in pt._specs(b.plan.get(key)):
            try:
                x0, y0, x1, y1 = pt._rect(spec["rect"])
            except (KeyError, TypeError, ValueError):
                continue
            d.rect((x0, y0, x1, y1), "002")
            _cross(d, x0, y0, x1, y1, "TARAMA")
            d.text(((x0 + x1) / 2, (y0 + y1) / 2), name, min(0.4, (x1 - x0) / len(name)), "kap-penc")


# ── section ──────────────────────────────────────────────────────────────────
def section(d, b, c, along_x, Z):
    """Slab edges and roofs the line cuts, filled; their heights go to the level column. Returns (heights, how far it reaches)."""
    marks, wide = set(), []
    for p in _parts(b):
        if p.kind in ("jaluzi", "bahce_duvari", "cerceve"):
            continue
        for a, e in scan(p.poly, c, along_x):
            if e - a < 0.01:
                continue
            wide += [a, e]
            if not p.level:
                run = [(a, _height(p, (a, c) if along_x else (c, a), p.low)), (e, _height(p, (e, c) if along_x else (c, e), p.low)),
                       (e, _height(p, (e, c) if along_x else (c, e), p.high)), (a, _height(p, (a, c) if along_x else (c, a), p.high))]
                d.poly([(h, Z(z)) for h, z in run], LAYER[p.kind])
                continue
            z0, z1 = max(Z(p.z0), st.GROUND), Z(p.z1)
            d.rect((a, z0, e, z1), "duvar" if p.kind in ("sacak", "carport") else LAYER[p.kind])
            if p.kind == "sacak" or p.kind == "carport" and p.z1 - p.z0 < 0.5:
                d.hatch([(a, z0), (e, z0), (e, z1), (a, z1)], "020", "ANSI33", 2.0)
            if p.kind == "kule" or p.kind == "baca" and p.mat != "concrete":
                marks.add(z1)
    return marks, wide


def _height(p, at, zs):
    """The plane through a sloping part's corners, at a point."""
    (x0, y0), (x1, y1), (x2, y2) = p.poly[:3]
    det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if abs(det) < 1e-9:
        return zs[0]
    a = ((zs[1] - zs[0]) * (y2 - y0) - (zs[2] - zs[0]) * (y1 - y0)) / det
    e = ((x1 - x0) * (zs[2] - zs[0]) - (x2 - x0) * (zs[1] - zs[0])) / det
    return zs[0] + a * (at[0] - x0) + e * (at[1] - y0)


# ── elevation ────────────────────────────────────────────────────────────────
def _building_top(b, x, y):
    """How high the building stands over a point (0 outside it), parapets with it."""
    for k in range(b.floors - 1, -1, -1):
        if inside(b.polys[k], (x, y)):
            if k < b.floors - 1:
                edge = not inside(inset(b.polys[k], 0.25), (x, y))
                return (k + 1) * b.fh + b.ts + (1.0 if edge and not b.glass_rail else 0.0)
            if b.roof_type == "flat":
                return b.top + (1.02 if not inside(inset(b.polys[k], 0.25), (x, y)) else 0.12)
            return b.roof_z(x, y) or b.top
    if b.roof_type != "flat" and inside(b.eave, (x, y)):
        return b.roof_z(x, y) or 0.0
    return 0.0


def _runs(b, p, H, view):
    """[(from, to, hidden up to)]: how much of a part the building hides, along its width."""
    hs = [H(*q) for q in p.poly]
    lo, hi = min(hs), max(hs)
    near = max(q[0] * view[0] + q[1] * view[1] for q in p.poly)
    far = max(q[0] * view[0] + q[1] * view[1] for poly in b.polys for q in poly) + 1.0
    n = min(80, max(1, round((hi - lo) / 0.1)))
    tops = []
    for i in range(n):
        h = lo + (hi - lo) * (i + 0.5) / n
        base = {(0, -1): (h, 0), (0, 1): (-h, 0), (-1, 0): (0, -h), (1, 0): (0, h)}[view]
        z, t = 0.0, near + 0.03
        while t < far:
            q = (base[0] + view[0] * t, base[1] + view[1] * t)
            z = max(z, _building_top(b, *q))
            t += 0.12
        tops.append(max(z, p.z0))
    out = []
    for i, z in enumerate(tops):
        a, e = lo + (hi - lo) * i / n, lo + (hi - lo) * (i + 1) / n
        if out and abs(out[-1][2] - z) < 0.12:
            out[-1] = (out[-1][0], e, max(out[-1][2], z))
        else:
            out.append((a, e, z))
    return out


def elevation(d, b, H, view, Z):
    """Draws the parts from the farthest to the nearest over what stands in d. Returns (levels, boxes in front of the facade)."""
    marks, boxes, tall = set(), [], {}
    rails = []
    for k, _below, _here in b.terraces():
        z = k * b.fh + b.ts
        edges = [(p, q) for lv, p, q in b.terrace_edges() if lv == k]
        rails += [pt._flat("korkuluk", quad, z, z + 1.0, "glass" if b.glass_rail else "white", "Teras korkuluğu") for quad in pt.band(edges, 0.05 if b.glass_rail else 0.2)]
    depth = lambda p: max(q[0] * view[0] + q[1] * view[1] for q in p.poly)          # noqa: E731
    for p in sorted(_parts(b) + rails, key=depth):
        if p.kind == "solar" and not p.level:                        # a leaning panel is one slanted strip from its side, its face from the front
            if max(p.z1 - over for _a, _e, over in _runs(b, p, H, view)) > 0.05:
                hs = [H(*q) for q in p.poly]
                ends = [[z for h, z in [*zip(hs, p.low), *zip(hs, p.high)] if abs(h - x) < 0.01] for x in (min(hs), max(hs))]
                d.poly([(min(hs), Z(min(ends[0]))), (max(hs), Z(min(ends[1]))), (max(hs), Z(max(ends[1]))), (min(hs), Z(max(ends[0])))], LAYER["solar"])
            continue
        for a, e, over in _runs(b, p, H, view):
            z0, z1 = max(p.z0, over, b.ts + st.GROUND), p.z1        # what stands on the ground ends at its line
            if z1 - z0 < 0.01 or e - a < 0.008:
                continue
            box = (a, Z(z0), e, Z(z1))
            if p.kind == "korkuluk" and p.mat == "glass":           # glass hides nothing
                d.rect(box, "0.20")
                d.line((a, Z(z1) - 0.05), (e, Z(z1) - 0.05), "0.20")
                if e - a > 1.9:
                    d.text(((a + e) / 2, Z(z0) + 0.35), "cam korkuluk", 0.12, "15")
                continue
            d.items = hide(d.items, box)
            d.rect(box, LAYER[p.kind])
            if p.kind in ("sacak", "cerceve", "carport") and (e - a) > 0.5 or p.kind in ("jaluzi", "pergola", "baca", "kule"):
                boxes.append(box)
            tall.setdefault(p.kind, []).append(box)
    for kind, name in (("pergola", "ahşap pergola"), ("baca", ""), ("jaluzi", "ahşap güneş kırıcı"), ("bahce_duvari", "")):
        got = tall.get(kind)
        if not got:
            continue
        top = max(q[3] for q in got)
        if kind in ("pergola", "baca"):
            marks.add(round(top, 3))
        if name and max(q[2] for q in got) - min(q[0] for q in got) > 1.8:
            if kind == "pergola":
                name = {"metal": "metal pergola"}.get(next(p.mat for p in _parts(b) if p.kind == kind), name)
            x = (min(q[0] for q in got) + max(q[2] for q in got)) / 2
            d.text((x, top + 0.14), name, 0.125, "OLCU", font="style1")
            boxes.append((x - 0.9, top, x + 0.9, top + 0.3))
    return marks, boxes


def dress(d, b, notes, side, holes):
    """Boards or courses on the dressed floors of a facade, clear of its openings, with the material's name on it.
    notes: [(from, to, z0, z1, …)] a row per floor; returns the floors that no longer say "sıva"."""
    done = {k: m for k, s, m in pt.cladding(b) if s == side}
    style = str((b.plan.get("style") or {}).get("facade") or "")
    base = {"stone": "stone", "wood": "wood", "concrete": "concrete", "brick": "brick"}.get(style)
    floors = {}
    for k, row in enumerate(notes[:b.floors]):
        mat = done.get(k) or base
        if not mat or mat == "white":
            continue
        a, e, z0, z1 = row[:4]
        floors[k] = SAID[mat]
        first = len(d.items)
        lines = []
        if mat == "wood":
            n = max(1, round((e - a) / 0.15))
            lines = [((a + (e - a) * i / n, z0), (a + (e - a) * i / n, z1)) for i in range(1, n)]
        elif mat == "brick":
            rows = max(1, round((z1 - z0) / 0.15))
            lines = [((a, z0 + (z1 - z0) * j / rows), (e, z0 + (z1 - z0) * j / rows)) for j in range(1, rows)]
        elif mat == "stone":
            rows = max(1, round((z1 - z0) / 0.3))
            for j in range(rows):
                y0, y1 = z0 + (z1 - z0) * j / rows, z0 + (z1 - z0) * (j + 1) / rows
                if j:
                    lines.append(((a, y0), (e, y0)))
                x = a + (0.35 if j % 2 else 0.7)
                while x < e:
                    lines.append(((x, y0), (x, y1)))
                    x += 0.7
        elif mat == "metal":
            n = max(1, round((e - a) / 1.2))
            lines = [((a + (e - a) * i / n, z0), (a + (e - a) * i / n, z1)) for i in range(1, n)]
        elif mat == "concrete":                                    # the formwork's joints and tie holes
            n = max(1, round((e - a) / 1.25))
            lines = [((a + (e - a) * i / n, z0), (a + (e - a) * i / n, z1)) for i in range(1, n)] + [((a, (z0 + z1) / 2), (e, (z0 + z1) / 2))]
        for p, q in lines:
            d.line(p, q, "TARAMA")
        fresh = d.items[first:]
        for box in holes:
            if box[1] < z1 and box[3] > z0:
                fresh = hide(fresh, box)
        d.items[first:] = fresh
    return floors
