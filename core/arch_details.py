"""The 1/20 sheets a permit set is followed by: the wall from its foundation to the parapet, the stair, each bathroom with its four walls.

    details(plan) → [Drawing]        titles "SİSTEM KESİTİ", "MERDİVEN DETAYI", "BANYO DETAYI (ZEMİN KAT)" …

Sizes come from the building (wall, slab, storey, risers, the bathroom's own fittings and tiles to 230 cm); the layers are the office's
build-ups (core/office_style.py). What those do not fix — insulation, waterproofing — is written as a proposal to be confirmed.
"""
from __future__ import annotations

import math

from core import arch_drawings as ad
from core import arch_office as ao
from core import office_style as st
from core.turkish import upper
from plugins._arch_layout import Building, net_area

SCALE = 20
K = SCALE / 100                                              # letters and marks keep their size on paper
NOTE, DIM = st.NOTE * K * 1.15, 0.45


def _drawing(name):
    return ao.Drawing(name, SCALE)


def _measure(d, marks, face, at, flat):
    """A chain with its own small letters: the office's dimension styles are sized for 1/100."""
    marks = sorted({round(m, 4) for m in marks})
    for a, e in zip(marks, marks[1:]):
        P = (lambda v, w: (v, w)) if flat else (lambda v, w: (w, v))
        d.line(P(a, at), P(e, at), "MERDİVEN")
        for v in (a, e):
            d.line(P(v - 0.015, at - 0.015), P(v + 0.015, at + 0.015), "MERDİVEN")
            d.line(P(v, face), P(v, at + (0.03 if at > face else -0.03)), "MERDİVEN")
        s, h = st.cm(e - a), 0.028
        if e - a < len(s) * h * 0.8:
            h = max(0.012, (e - a) / len(s) / 0.8)
        d.text(P((a + e) / 2, at + (0.026 if flat else -0.026)), s, h, "MERDİVEN", rot=0.0 if flat else 90.0)


def _notes(d, y, at, rows):
    """Lines from each layer to its note in a column."""
    step = NOTE * 1.9
    for i, (p, s) in enumerate(rows):
        yy = y - i * step
        d.line(p, (at, yy), "002")
        d.text((at + 0.02, yy), s, NOTE, "002", "left")


def _hatched(d, box, layer="020", pattern="ANSI33", scale=0.5, edge="duvar"):
    x0, y0, x1, y1 = box
    d.rect(box, edge)
    d.hatch([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, pattern, scale)


def _insulation(d, x0, y0, x1, y1):
    """The zigzag of an insulation layer."""
    d.rect((x0, y0, x1, y1), "0.20")
    up = y1 - y0 >= x1 - x0
    run, wide = (y1 - y0, x1 - x0) if up else (x1 - x0, y1 - y0)
    n = max(1, round(run / max(wide, 0.03)))
    pts = [((x0 if i % 2 else x1), y0 + run * i / n) if up else (x0 + run * i / n, (y0 if i % 2 else y1)) for i in range(n + 1)]
    d.poly(pts, "TARAMA", closed=False)


def system_section(b) -> ao.Drawing:
    """The outer wall cut from foundation to roof edge, through a window on every floor."""
    d = _drawing("SİSTEM KESİTİ")
    t, ts, iso = b.t, b.ts, 0.05
    Z = lambda z: z - b.ts                                    # noqa: E731
    far = 1.5
    ov = float(b.modern.get("overhang") or 0.0) if b.modern else 0.0
    # foundation, ground slab
    _hatched(d, (-0.35, -1.05, t + 0.35, -0.65))
    _hatched(d, (0.0, -0.65, t, 0.0 - 0.10))
    d.line((-1.2, st.GROUND), (-iso, st.GROUND), "06")
    layers = ((0.0, -0.03, "duvar"), (-0.03, -0.05, "0.20"), (-0.05, -0.15, "duvar"))
    for a, e, layer in layers:
        d.rect((t, e, far, a), layer)
    d.hatch([(t, -0.15), (far, -0.15), (far, -0.05), (t, -0.05)], "020", "ANSI33", 0.5)
    for i in range(int((far - t) / 0.12)):
        d.circle((t + 0.06 + i * 0.12, -0.225), 0.05, "TARAMA")
    d.rect((t, -0.30, far, -0.15), "TARAMA")
    d.ltline((t, -0.15), (far, -0.15), "ELEKTRİK")                       # waterproofing
    _insulation(d, -iso, -0.6, 0.0, st.GROUND)
    first = [((far - 0.25, -0.015), "Karamozaik + harç 3 cm"), ((far - 0.32, -0.04), "Tesviye şapı 2 cm"), ((far - 0.39, -0.1), "Grobeton 10 cm"),
             ((far - 0.46, -0.15), "Su yalıtımı (öneri)"), ((far - 0.53, -0.22), "Blokaj 15 cm"), ((far - 0.60, -0.34), "Sıkıştırılmış toprak")]
    _notes(d, 0.12, far + 0.25, first)
    marks = {-1.05, -0.65, 0.0}
    for f in b.levels:
        z0, z1 = Z(f.z), Z(f.z + b.wall_h)
        win = next((o for side in ("front", "back", "left", "right") for w in f.walls if w.side == side for o in w.openings if o.kind == "window" and o.height > 0.9), None)
        sill, head = (z0 + win.bottom, z0 + win.bottom + win.height) if win else (z0 + 0.9, z0 + 2.4)
        beam = z1 - max(0.5 - ts, 0.2)
        head = min(head, z1)
        for a, e in ((z0, sill), (head, beam)):
            if e - a > 0.02:
                d.rect((0.0, a, t, e), "duvar")
                n = max(1, round((e - a) / 0.2))
                for i in range(1, n):
                    d.line((0.0, a + (e - a) * i / n), (t, a + (e - a) * i / n), "TARAMA")
                for x in (t * 0.33, t * 0.67):
                    d.line((x, a), (x, e), "TARAMA")
        _hatched(d, (0.0, max(head, beam), t, z1))
        for a, e in ((z0 if f.level == 0 else z0 - ts, sill), (head, z1 + ts if f.level == b.floors - 1 else z1)):          # skins: insulation and render outside, plaster inside
            if e - a > 0.02:
                _insulation(d, -iso, a, 0.0, e)
                d.line((-iso - 0.015, a), (-iso - 0.015, e), "0.20")
        for a, e in ((z0, sill), (head, z1)):
            if e - a > 0.02:
                d.line((t + 0.02, a), (t + 0.02, e), "0.20")
        for x in (t * 0.35, t * 0.35 + 0.07):                                    # the joinery and its double glass
            d.line((x, sill), (x, head), "0.20")
        for y in (sill, head - 0.06):
            d.rect((t * 0.35, y, t * 0.35 + 0.07, y + 0.06), "0.20")
        for x in (0.02, 0.05):
            d.line((t * 0.35 + x, sill + 0.06), (t * 0.35 + x, head - 0.06), "0.20")
        if sill - z0 > 0.05:
            d.poly([(-iso - 0.05, sill - 0.03), (t * 0.35, sill - 0.005), (t * 0.35, sill + 0.02), (-iso - 0.05, sill)], "duvar")
            d.line((-iso - 0.035, sill - 0.03), (-iso - 0.035, sill - 0.045), "0.20")
        marks |= {z0, sill, head, z1}
        # the slab over it
        _hatched(d, (0.0, z1, far, z1 + ts))
        if ov:                                                                    # the slab edge that stands out
            _hatched(d, (-ov, z1 + ts - 0.35, 0.0, z1 + ts + (0.12 if f.level == b.floors - 1 else 0.0)))
            d.line((-ov + 0.03, z1 + ts - 0.35), (-ov + 0.03, z1 + ts - 0.335), "0.20")
        roof = f.level == b.floors - 1
        if roof and b.roof_type == "flat":
            y = z1 + ts
            _insulation(d, t, y, far, y + 0.08)
            d.ltline((t, y + 0.085), (far, y + 0.085), "ELEKTRİK")
            d.rect((t, y + 0.09, far, y + 0.14), "duvar")
            d.rect((t, y + 0.14, far, y + 0.17), "duvar")
            _hatched(d, (0.0, y, t, y + 1.02))
            _insulation(d, -iso, y, 0.0, y + 1.02)
            d.poly([(-iso - 0.05, y + 1.03), (t + 0.04, y + 1.02), (t + 0.04, y + 1.06), (-iso - 0.05, y + 1.07)], "duvar")
            d.ltline((t, y + 0.085), (t, y + 0.35), "ELEKTRİK")
            _notes(d, y + 0.55, far + 0.25, [((far - 0.25, y + 0.155), "Kaplama 3 cm, meyil 1%"), ((far - 0.32, y + 0.115), "Koruma / meyil betonu 5 cm"), ((far - 0.39, y + 0.085), "Su yalıtımı, parapete 25 cm döner"),
                                                 ((far - 0.46, y + 0.04), "Isı yalıtımı 8 cm (öneri)"), ((far - 0.53, y - ts / 2), f"B/A plak {st.cm(ts)} cm"), ((far - 0.60, y - ts - 0.01), "Sıva (3 el) + plastik boya")])
            _notes(d, y + 1.25, far + 0.25, [((t + 0.02, y + 1.045), "Harpuşta, damlalıklı")])
            marks |= {y, y + 1.02}
        elif not roof:
            y = z1 + ts
            d.rect((t + 0.02, y - 0.03 + 0.03, far, y + 0.0), "duvar")
            _notes(d, y + 0.06, far + 0.25, [((far - 0.25, y - 0.005), "Karamozaik + harç"), ((far - 0.32, y - ts / 2), f"B/A plak {st.cm(ts)} cm"), ((far - 0.39, y - ts - 0.01), "Sıva (3 el)"), ((far - 0.46, y - ts - 0.015), "Plastik boya (3 el)")])
            marks.add(y)
        else:
            y, o = z1 + ts, b.overhang
            k = math.tan(math.radians(b.pitch))
            _hatched(d, (0.0, y, t, y + o * k))
            for lift, layer in ((0.0, "duvar"), (0.12, "0.20"), (0.14, "duvar"), (0.18, "duvar")):          # rafter, boards and membrane, tiles
                d.line((-o, y + lift), (far, y + (far + o) * k + lift), layer)
            for x in (-o, far):
                d.line((x, y + (x + o) * k), (x, y + (x + o) * k + 0.18), "duvar")
            _insulation(d, t, y, far, y + 0.10)
            up = lambda x, lift: (x, y + (x + o) * k + lift)                      # noqa: E731, B023
            _notes(d, y + (far + o) * k + 0.45, far + 0.25, [(up(far - 0.1, 0.16), "Çatı kaplaması"), (up(far - 0.2, 0.13), "Kaplama tahtası + su yalıtımı"), (up(far - 0.3, 0.06), "Mertek"),
                                                               ((far - 0.45, y + 0.05), "Isı yalıtımı 10 cm (öneri)"), ((far - 0.55, y - ts / 2), f"B/A plak {st.cm(ts)} cm")])
            marks.add(y)
        if f.level == 0:
            m = (z0 + sill) / 2 if sill - z0 > 0.3 else (head + z1) / 2
            _notes(d, max(m + 0.35, sill + 0.25) if sill - z0 > 0.3 else z0 + (z1 - z0) * 0.6, far + 0.25, [((t + 0.02, m), "İç sıva (3 el) + plastik boya"), ((t / 2, m - 0.05), f"Dolgu duvar {st.cm(t)} cm"), ((-iso / 2, m - 0.1), f"Isı yalıtımı {st.cm(iso)} cm (öneri; U değeri hesabıyla kesinleşir)"),
                                                                 ((-iso - 0.015, m - 0.15), "Dış sıva (3 el) + dış cephe boyası"), ((t * 0.35 + 0.035, (sill + head) / 2), "Yalıtımlı alüminyum doğrama, çift cam")])
    ledge = -iso - 0.5 - max(ov, 0.0 if b.roof_type == "flat" else b.overhang)
    _measure(d, marks, ledge + 0.3, ledge, False)
    _measure(d, {min(marks), max(marks)}, ledge, ledge - 0.12, False)
    _measure(d, {-0.35, 0.0, t, t + 0.35}, -1.05, -1.2, True)
    for z in sorted(m for m in marks if m >= 0) + [st.GROUND]:
        d.text((ledge - 0.34, z + (0.03 if z != st.GROUND else -0.03)), st.level(z), NOTE, "02", "right")
        d.line((ledge - 0.32, z), (ledge - 0.2, z), "02")
    ao.title(d, 0.9, -1.62, "SİSTEM KESİTİ", SCALE)
    return d


def stair_detail(b):
    """The first flight, step by step, with its waist, finishes and handrail."""
    if not b.stairs or b.floors < 2 and not b.cellar:
        return None
    rise = b.fh if b.floors > 1 else b.cellar.fh
    s = b.stair(down=b.floors < 2)
    _start, _way, l0, l1, _z, count, going = s["flights"][0]
    r = s["riser"]
    d = _drawing("MERDİVEN DETAYI")
    waist, fin = 0.15, 0.03
    slope = math.hypot(r, going)
    drop = waist * slope / going                                             # the waist, measured upright
    top = [(0.0, 0.0)]
    for i in range(count):
        top += [(i * going, (i + 1) * r), ((i + 1) * going, (i + 1) * r)]
    end = count * going
    land = 0.7 if len(s["flights"]) > 1 else 0.5
    top[-1] = (end + land, count * r)
    under = [(end + land, count * r - b.ts), (end + (b.ts - drop) * going / r if b.ts < drop else end, count * r - b.ts), (0.10, max(-0.12, r - drop) - 0.0), (0.10, -0.12), (0.0, -0.12)]
    body = top + under
    d.poly(body, "duvar")
    d.hatch(body, "020", "ANSI33", 0.5)
    for i in range(count):                                                   # the mosaic step with its nose
        x, z = i * going, (i + 1) * r
        far = x + going if i < count - 1 else end + land
        d.poly([(x - 0.02, z), (far, z), (far, z + fin), (x - 0.02, z + fin)], "0.20")
        d.rect((x - 0.02, z - r + (fin if i else 0), x, z), "0.20")
        d.text((x + going * 0.22, z + fin + 0.035), str(i + 1), 0.035, "02", font="style1")
    d.line((-0.8, 0), (0, 0), "duvar")
    h = st.RAIL
    for k in (0.0, 0.05):
        d.line((going / 2, r + h - k), (end - going / 2, count * r + h - k), "002")
    for i in range(0, count, 2):
        x, z = (i + 0.5) * going, (i + 1) * r + fin
        for k in (-0.01, 0.01):
            d.line((x + k, z), (x + k, (x - going / 2) / going * r + r + h - 0.05), "002")
        d.rect((x - 0.04, z, x + 0.04, z + 0.008), "002")
    _measure(d, {i * going for i in range(count + 1)}, -0.12, -0.35, True)
    _measure(d, {0.0, end}, -0.35, -0.48, True)
    _measure(d, {i * r for i in range(count + 1)}, -0.05, -0.35, False)
    _measure(d, {0.0, count * r}, -0.35, -0.48, False)
    at = end + land + 0.25
    _notes(d, count * r + h * 0.75, at, [((end - going, (count - 1) * r + h + r * 0.5), f"Korkuluk: alüminyum küpeşte 50x50, h: {st.cm(h)} cm"), ((end - going * 0.4, count * r + fin / 2), "Mozaik basamak 3 cm, 2 cm burunlu"),
                                             ((end - going, (count - 1) * r - 0.05), f"B/A plak {st.cm(waist)} cm"), ((end - going * 1.4, (count - 1.4) * r - drop + 0.01), "Sıva (3 el) + plastik boya")])
    d.text((at, count * r * 0.35), f"{s['steps']} rıht x {r * 100:.2f} cm = {rise * 100:.0f} cm", NOTE * 1.2, "yazı", "left")
    d.text((at, count * r * 0.35 - 0.09), f"Basamak {going * 100:.1f} cm; 2r + b = {(2 * r + going) * 100:.1f} cm", NOTE * 1.2, "yazı", "left")
    d.text((at, count * r * 0.35 - 0.18), f"Kol genişliği {abs(l1 - l0) * 100:.0f} cm", NOTE * 1.2, "yazı", "left")
    ao.title(d, (end + land) / 2, -0.8, "MERDİVEN DETAYI", SCALE)
    return d


def lift_detail(b):
    """The shaft from its pit to its head: every stop, the cabin at the lowest, what the lift firm must find."""
    lift = b.lift()
    if not lift:
        return None
    x0, y0, x1, y1 = lift["box"]
    W, D = x1 - x0, y1 - y0
    d = _drawing("ASANSÖR KUYUSU DETAYI")
    t = 0.2
    # the plan
    _hatched(d, (-t, -t, W + t, 0.0))
    _hatched(d, (-t, D, W + t, D + t))
    _hatched(d, (-t, 0.0, 0.0, D))
    for a, e in ((0.0, (D - 0.9) / 2), ((D + 0.9) / 2, D)):
        _hatched(d, (W, a, W + t, e))
    for a, e, off in (((D - 0.9) / 2, D / 2 + 0.03, 0.05), (D / 2 - 0.03, (D + 0.9) / 2, 0.10)):
        d.rect((W + off, a, W + off + 0.03, e), "0.20")
    cabin = (0.2, 0.2, W - 0.2, D - 0.2)
    d.rect(cabin, "0.20")
    d.line((cabin[0], cabin[1]), (cabin[2], cabin[3]), "0.20")
    d.line((cabin[0], cabin[3]), (cabin[2], cabin[1]), "0.20")
    d.text((W / 2, D / 2 + 0.18), "KABİN", NOTE * 1.4, "kap-penc")
    d.text((W / 2, D / 2 - 0.18), f"{st.cm(W - 0.4)}/{st.cm(D - 0.4)}", NOTE * 1.2, "kap-penc")
    _measure(d, {0.0, W}, -t, -t - 0.15, True)
    _measure(d, {0.0, D}, -t, -t - 0.15, False)
    # the shaft
    ox = W + 1.8
    floors = [(bb, f) for bb, f in b.all_levels() if bb.rooms_like(f.level, "lift")]
    low = lift["low"] - b.ts
    top = lift["high"] - b.ts + lift["head"]
    bottom = low - lift["pit"]
    _hatched(d, (ox - t, bottom - 0.3, ox + W + t, bottom))
    _hatched(d, (ox - t, bottom, ox, top))
    _hatched(d, (ox - t, top, ox + W + t, top + b.ts))
    cuts = [bottom]
    for bb, f in floors:
        z = f.z - b.ts
        cuts += [z, z + 2.1]
        d.line((ox + W + t, z), (ox + W + 1.1, z), "duvar")
        d.rect((ox + W + 0.05, z, ox + W + 0.11, z + 2.1), "0.20")
        ao.kot(d, ox + W + 1.1, z, st.level(z), right=True)
        d.text((ox + W + 0.65, z + 1.0), ao.floor_name(bb, f.level), NOTE * 1.6, "kap-penc")
    cuts.append(top)
    for a, e in zip(cuts[::2], cuts[1::2]):
        _hatched(d, (ox + W, a, ox + W + t, e))
    d.rect((ox + 0.2, low, ox + W - 0.2, low + 2.2), "0.20")
    d.text((ox + W / 2, low + 1.1), "KABİN", NOTE * 1.4, "kap-penc")
    _measure(d, {bottom, low, lift["high"] - b.ts, top}, ox - t, ox - t - 0.2, False)
    d.text((0.0, D + 0.75), f"{'Ev tipi asansör' if lift['home'] else 'İnsan asansörü'}, {lift['stops']} durak", NOTE * 1.4, "yazı", "left")
    d.text((0.0, D + 0.6), f"Kuyu dibi en az {st.cm(lift['pit'])} cm, son kat yüksekliği en az {st.cm(lift['head'])} cm (öneri)", NOTE * 1.2, "yazı", "left")
    d.text((0.0, D + 0.47), "Ölçüleri asansör firması, kuyu perdelerini statik proje kesinleştirir", NOTE * 1.2, "yazı", "left")
    ao.title(d, (ox + W) / 2, bottom - 0.9, d.title, SCALE)
    return d


HEIGHT = {"wc": (0.0, 0.42), "basin": (0.72, 0.85), "bath": (0.0, 0.55), "shower": (0.0, 2.0), "washer": (0.0, 0.85)}
FIXTURE = {"wc": "Klozet", "basin": "Lavabo", "bath": "Küvet", "shower": "Duş", "washer": "Çamaşır mak."}


def wet_room(b, level, room) -> ao.Drawing:
    """A bathroom's plan with its tiles and fittings, and its four walls laid out beside each other (A–D)."""
    from core import arch_interior as ai
    name = upper(room.get("name", ""))
    d = _drawing(f"{name} DETAYI ({ao.floor_name(b, level)})")
    f = b.levels[level]
    x0, y0, x1, y1 = ao._room_box(room)
    g = b.ti / 2
    x0, y0, x1, y1 = x0 + g, y0 + g, x1 - g, y1 - g
    poly = f.poly
    face = min(p[0] for p in poly) + b.t, min(p[1] for p in poly) + b.t, max(p[0] for p in poly) - b.t, max(p[1] for p in poly) - b.t
    x0, y0, x1, y1 = max(x0, face[0]), max(y0, face[1]), min(x1, face[2]), min(y1, face[3])
    W, D, H = x1 - x0, y1 - y0, b.wall_h
    pieces = [p for p in ai.furniture(b, level) if p.room == str(room.get("name")) and p.kind in HEIGHT]
    # plan
    d.hatch([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "HATCH", "ANGLE", 4.0)
    for w in f.walls:
        a, e = w.point(0), w.point(w.length)
        if max(a[0], e[0]) < x0 - 0.4 or min(a[0], e[0]) > x1 + 0.4 or max(a[1], e[1]) < y0 - 0.4 or min(a[1], e[1]) > y1 + 0.4:
            continue
        lo, hi = 0.0, w.length                                               # only the piece beside this room
        us = sorted(w.u_of(p) for p in ((x0 - 0.35, y0 - 0.35), (x1 + 0.35, y1 + 0.35)))
        lo, hi = max(lo, us[0]), min(hi, us[1])
        near = min(abs(w.a[0] - x0), abs(w.a[0] - x1)) if ao.upright(w) else min(abs(w.a[1] - y0), abs(w.a[1] - y1))
        if hi - lo < 0.05 or near > w.t / 2 + 0.1:
            continue
        for u0, u1 in ad._solid_spans(w):
            u0, u1 = max(u0, lo), min(u1, hi)
            if u1 - u0 > 0.01:
                d.rect(ao.box_of(w, u0, u1), "duvar")
        for o in w.openings:
            if lo <= o.u <= hi and o.leaf != "none":
                ao.draw_opening(d, w, o, {}, tag=False)
    for p in pieces:
        ao._ware(d, p)
    _measure(d, {x0, x1, *(v for p in pieces if abs(p.rect[1] - y0) < 0.12 or abs(p.rect[3] - y1) < 0.12 for v in (p.rect[0], p.rect[2]) if x0 < v < x1)}, y0 - 0.3, y0 - 0.45, True)
    _measure(d, {x0, x1}, y0 - 0.45, y0 - 0.58, True)
    _measure(d, {y0, y1, *(v for p in pieces if abs(p.rect[0] - x0) < 0.12 or abs(p.rect[2] - x1) < 0.12 for v in (p.rect[1], p.rect[3]) if y0 < v < y1)}, x0 - 0.3, x0 - 0.45, False)
    _measure(d, {y0, y1}, x0 - 0.45, x0 - 0.58, False)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    d.text((cx, cy + 0.06), name, 0.06, "kap-penc")
    d.text((cx, cy - 0.04), st.area(net_area(room, b, level)), 0.045, "kap-penc")
    for s, p in (("A", (cx, y1 - 0.12)), ("B", (x1 - 0.12, cy)), ("C", (cx, y0 + 0.12)), ("D", (x0 + 0.12, cy))):
        d.circle(p, 0.055, "OLCU")
        d.text(p, s, 0.05, "OLCU")
    # the four walls, unfolded to the right of the plan
    at, base = x1 + 1.3, y0
    walls = (("A", W, lambda p: p[0] - x0, "N"), ("B", D, lambda p: y1 - p[1], "E"), ("C", W, lambda p: x1 - p[0], "S"), ("D", D, lambda p: p[1] - y0, "W"))
    for s, long_, H_, side in walls:
        ox = at
        tile = min(2.30, H)
        n, m = max(1, math.ceil(long_ / 0.6)), max(1, math.ceil(tile / 0.3))
        mine = []
        for w in f.walls:
            for o in w.openings:
                c = w.point(o.u)
                on = {"N": abs(c[1] - y1) < 0.3 and x0 < c[0] < x1, "S": abs(c[1] - y0) < 0.3 and x0 < c[0] < x1, "E": abs(c[0] - x1) < 0.3 and y0 < c[1] < y1, "W": abs(c[0] - x0) < 0.3 and y0 < c[1] < y1}[side]
                if on and ao.level_wall(w) == (side in "NS") and o.leaf != "none":
                    h = sorted((H_(w.point(o.u - o.width / 2)), H_(w.point(o.u + o.width / 2))))
                    mine.append((h[0], h[1], o))
        first = len(d.items)
        for i in range(1, n):
            if i * 0.6 < long_:
                d.line((ox + i * 0.6, base), (ox + i * 0.6, base + tile), "TARAMA")
        for j in range(1, m):
            d.line((ox, base + j * 0.3), (ox + long_, base + j * 0.3), "TARAMA")
        things = []
        for p in pieces:
            r = p.rect
            touch = {"N": y1 - r[3], "S": r[1] - y0, "E": x1 - r[2], "W": r[0] - x0}[side]
            if touch < 0.15:
                h = sorted((H_((r[0], r[1])), H_((r[2], r[3]))))
                z0, z1 = HEIGHT[p.kind]
                things.append((ox + h[0], base + z0, ox + h[1], base + z1, p.kind))
        from core.arch_seen import hide
        fresh = d.items[first:]
        for a, e, o in mine:
            fresh = hide(fresh, (ox + a, base + o.bottom, ox + e, base + o.bottom + o.height))
        for q in things:
            if q[4] != "shower":
                fresh = hide(fresh, q[:4])
        d.items[first:] = fresh
        for a, e, o in mine:
            ao._joinery(d, ox + a, base + o.bottom, ox + e, base + o.bottom + o.height, o)
        for q in things:
            d.rect(q[:4], "furniture")
            d.text(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2 if q[3] - q[1] > 0.2 else q[3] + 0.05), FIXTURE[q[4]], 0.035, "furniture")
        d.rect((ox, base, ox + long_, base + H), "duvar")
        d.line((ox, base + tile), (ox + long_, base + tile), "0.20")
        d.text((ox + long_ / 2, base + (tile + H) / 2), "Sıva + plastik boya", NOTE, "OLCU")
        d.circle((ox + long_ / 2, base + H + 0.16), 0.07, "OLCU")
        d.text((ox + long_ / 2, base + H + 0.16), s, 0.06, "OLCU")
        _measure(d, {ox, ox + long_, *(ox + v for a, e, _o in mine for v in (max(a, 0), min(e, long_)))}, base, base - 0.2, True)
        at += long_ + 0.35
    _measure(d, {base, base + tile, base + H}, at - 0.35, at - 0.1, False)
    d.text((x1 + 1.3, base - 0.42), f"Fayans 30x60, h: {tile * 100:.0f} cm; döşeme seramik, eğim süzgece 1%; ıslak duvar ve döşemede su yalıtımı (öneri)", NOTE * 1.1, "yazı", "left")
    ao.title(d, (x0 - 0.6 + at) / 2, base - 0.95, d.title, SCALE)
    return d


def details(plan: dict) -> list:
    b = Building(plan)
    out = [system_section(b)]
    if stair := stair_detail(b):
        out.append(stair)
    if shaft := lift_detail(b):
        out.append(shaft)
    rooms, seen = [], set()
    for bb, f in b.all_levels():
        for r in f.rooms:
            if ao.WET.search(str(r.get("name", ""))):
                key = (str(r.get("name")), tuple(round(float(v), 2) for v in r["rect"]))
                if key not in seen:                                            # the same bathroom over itself is drawn once
                    seen.add(key)
                    rooms.append((bb, f.level, r))
    for bb, level, r in rooms[:6]:
        out.append(wet_room(bb, level, r))
    return out
