"""What a client is shown: coloured plans and facades, a presentation board, and design options side by side.

    plan_picture(b, level, px)       the floor in colour: rooms by what they are, walls black, furniture, names and areas
    facade_picture(b, side, px)      the elevation in its materials, with sky, ground, shade under what stands out
    board(plan, path, renders, …)    an A1 sheet (PNG + PDF): picture, plans, facades, areas, the design in a few lines
    options_sheet(options, path)     two to four schemes of one brief beside each other, with their figures

Drawn from the same Building as the technical sheets, so nothing here can say something else than they do.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from core.arch_drawings import SHAFT
from core.turkish import upper
from plugins import _arch_parts as pt
from plugins._arch_layout import Building, area2, net_area

PAPER, INK, SOFT, RULE = (250, 249, 246), (28, 30, 34), (112, 116, 122), (214, 211, 204)
FILL = (("wet", r"wc|banyo|duş|dus|tuvalet|çamaşır|camasir|hamam|sauna", (205, 224, 230)), ("sleep", r"yatak|ebeveyn|çocuk|cocuk|misafir|bakıcı", (226, 218, 233)),
        ("live", r"salon|oturma|yaşam|yasam|yemek|kış bahçesi", (244, 228, 201)), ("cook", r"mutfak", (240, 214, 190)), ("void", r"galeri bo[sş]", (250, 249, 246)), ("move", r"asansör|asansor|hol|koridor|antre|giriş|giris|merdiven", (236, 234, 229)),
        ("car", r"garaj|depo|kiler|teknik", (216, 217, 218)), ("work", r"", (217, 228, 211)))
SAID = {"wet": "Islak hacim", "sleep": "Yatak", "live": "Yaşama", "cook": "Mutfak", "move": "Dolaşım", "void": "Galeri boşluğu", "car": "Garaj / depo", "work": "Çalışma / diğer"}
MATERIAL = {"white": (238, 236, 231), "wood": (168, 116, 72), "metal": (62, 64, 68), "stone": (176, 166, 150), "concrete": (160, 160, 156), "solar": (28, 38, 66), "glass": (150, 182, 196), "water": (92, 170, 190)}
FACADE = {"modern": (238, 236, 231), "plaster": (232, 224, 208), "brick": (164, 92, 68), "stone": (190, 182, 166), "concrete": (160, 160, 156), "wood": (150, 104, 66)}


def _font(px, bold=False):
    from PIL import ImageFont
    for name in (("arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "C:/Windows/Fonts/arial.ttf")) + ("DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        try:
            return ImageFont.truetype(name, max(7, int(px)))
        except OSError:
            continue
    return ImageFont.load_default(size=max(7, int(px)))


def _use(name):
    low = str(name or "").replace("İ", "i").replace("I", "ı").lower()
    return next((k, c) for k, rx, c in FILL if re.search(rx, low))


def _fit_text(g, text, room, px, bold=False):
    f = _font(px, bold)
    while g.textlength(text, font=f) > room and px > 8:
        px *= 0.92
        f = _font(px, bold)
    return f


def plan_picture(b, level=0, px=40.0, ground=True):
    from PIL import Image, ImageDraw

    from core import arch_drawings as ad
    from core import arch_interior as ai
    f = b.levels[level]
    x0, y0, x1, y1 = b.x0, b.y0, b.x1, b.y1
    outside = [p for p in pt.parts(b, outdoor=True) if p.kind in ("pergola", "carport", "havuz", "teras")] if level == 0 and ground else []
    for p in outside:
        x0, y0, x1, y1 = min(x0, *(q[0] for q in p.poly)), min(y0, *(q[1] for q in p.poly)), max(x1, *(q[0] for q in p.poly)), max(y1, *(q[1] for q in p.poly))
    m = 0.6
    img = Image.new("RGB", (int((x1 - x0 + 2 * m) * px), int((y1 - y0 + 2 * m) * px)), PAPER)
    g = ImageDraw.Draw(img)
    P = lambda p: ((p[0] - x0 + m) * px, (y1 + m - p[1]) * px)                       # noqa: E731
    pen = max(1, round(px / 40))
    for p in outside:
        if p.kind in ("havuz", "teras") and p.mat in ("water", "stone", "wood") and not (p.kind == "havuz" and p.mat != "water"):
            g.polygon([P(q) for q in p.poly], fill=MATERIAL["water"] if p.mat == "water" else (228, 224, 215), outline=RULE)
    for k, below, _here in b.terraces():
        if k == level:
            g.polygon([P(q) for q in below], fill=(228, 224, 215), outline=SOFT)
    g.polygon([P(q) for q in f.poly], fill=(250, 250, 250))
    for r in f.rooms:
        rx0, ry0, rx1, ry1 = (float(v) for v in r["rect"])
        g.rectangle([P((min(rx0, rx1), max(ry0, ry1))), P((max(rx0, rx1), min(ry0, ry1)))], fill=_use(r.get("name"))[1])
    st = b.stair_here(level)
    if st:
        for start, way, l0, l1, _z, count, going in st["flights"]:
            for i in range(count + 1):
                v = start + way * i * going
                a, e = ((l0, v), (l1, v)) if st["along_y"] else ((v, l0), (v, l1))
                g.line([P(a), P(e)], fill=SOFT, width=pen)
    if b.plan.get("furniture", True) is not False:
        for p in ai.furniture(b, level):
            q = p.rect
            g.rectangle([P((q[0], q[3])), P((q[2], q[1]))], fill=(253, 252, 250), outline=(150, 150, 150), width=pen)
            if p.kind == "bed":
                w, h = q[2] - q[0], q[3] - q[1]
                g.line([P((q[0], q[1] + h * 0.3)), P((q[2], q[1] + h * 0.3))] if h > w else [P((q[0] + w * 0.3, q[1])), P((q[0] + w * 0.3, q[3]))], fill=(170, 170, 170), width=pen)
    for w in f.walls:
        for u0, u1 in ad._solid_spans(w):
            g.polygon([P(w.point(u, s * w.t / 2)) for u, s in ((u0 - (w.t / 2 if not w.side and u0 < 0.01 else 0), -1), (u1 + (w.t / 2 if not w.side and u1 > w.length - 0.01 else 0), -1),
                                                               (u1 + (w.t / 2 if not w.side and u1 > w.length - 0.01 else 0), 1), (u0 - (w.t / 2 if not w.side and u0 < 0.01 else 0), 1))], fill=INK)
        for o in w.openings:
            u0, u1 = o.u - o.width / 2, o.u + o.width / 2
            if o.kind in ("window", "balcony", "garage"):
                g.polygon([P(w.point(u, s * w.t / 2)) for u, s in ((u0, -1), (u1, -1), (u1, 1), (u0, 1))], fill=(255, 255, 255))
                for s in (-0.3, 0.3):
                    g.line([P(w.point(u0, s * w.t)), P(w.point(u1, s * w.t))], fill=(70, 120, 150) if o.kind != "garage" else SOFT, width=pen)
            elif o.leaf in ("swing", "double"):
                way = -ad._out_sign(w) if w.side else (o.side or 1)
                hinge, tip = (u1, u0) if o.flip else (u0, u1)
                a = w.point(hinge, way * w.t / 2)
                e = w.point(hinge, way * (w.t / 2 + o.width))
                c = w.point(tip, way * w.t / 2)
                g.line([P(a), P(e)], fill=SOFT, width=pen + 1)
                arc = [(a[0] + (e[0] - a[0]) * math.cos(k) + (c[0] - a[0]) * math.sin(k), a[1] + (e[1] - a[1]) * math.cos(k) + (c[1] - a[1]) * math.sin(k)) for k in (i * math.pi / 24 for i in range(13))]
                g.line([P(q) for q in arc], fill=(170, 170, 170), width=pen)
    for spec_key, name in (("pergola", "Pergola"), ("carport", "Sundurma")):
        if level or not ground:
            break
        for spec in pt._specs(b.plan.get(spec_key)):
            if spec.get("rect"):
                q = pt._rect(spec["rect"])
                n = max(2, round((q[2] - q[0]) / 0.35))
                for i in range(n + 1):
                    x = q[0] + (q[2] - q[0]) * i / n
                    g.line([P((x, q[1])), P((x, q[3]))], fill=(190, 150, 110), width=pen)
                g.rectangle([P((q[0], q[3])), P((q[2], q[1]))], outline=(150, 104, 66), width=pen + 1)
                f_ = _font(px * 0.3)
                c = P(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2))
                tw = g.textlength(name, font=f_)
                g.rectangle([c[0] - tw / 2 - 4, c[1] - px * 0.22, c[0] + tw / 2 + 4, c[1] + px * 0.22], fill=PAPER)
                g.text(c, name, font=f_, fill=INK, anchor="mm")
    for r in f.rooms:
        rx0, ry0, rx1, ry1 = (float(v) for v in r["rect"])
        w, h = abs(rx1 - rx0) * px, abs(ry1 - ry0) * px
        c = P(((rx0 + rx1) / 2, (ry0 + ry1) / 2))
        words = str(r.get("name", "")).split()
        name = " ".join(words)
        lines = [name] if len(words) < 2 or g.textlength(name, font=_font(px * 0.32, True)) < w * 0.86 else [" ".join(words[:-1]), words[-1]] if len(words) > 1 else [name]
        size = min(px * 0.32, h / (len(lines) + 1.6))
        fonts = [_fit_text(g, s, w * 0.88, size, True) for s in lines]
        area = "" if SHAFT.search(name) else f"{net_area(r, b, level):.1f} m²"
        small = _fit_text(g, area, w * 0.88, size * 0.85)
        step = size * 1.12
        top = c[1] - step * len(lines) / 2
        tw = max([g.textlength(s, font=ft) for s, ft in zip(lines, fonts)] + [g.textlength(area, font=small)])
        g.rectangle([c[0] - tw / 2 - 3, top - step * 0.55, c[0] + tw / 2 + 3, top + step * (len(lines) + 0.5)], fill=_use(name)[1])
        for i, (s, ft) in enumerate(zip(lines, fonts)):
            g.text((c[0], top + step * i), s, font=ft, fill=INK, anchor="mm")
        g.text((c[0], top + step * len(lines)), area, font=small, fill=SOFT, anchor="mm")
    return img


def _shade(c, k):
    return tuple(max(0, min(255, round(v * k))) for v in c)


def facade_picture(b, side="front", px=40.0):
    """The facade in its materials, nearest things last."""
    from PIL import Image, ImageDraw

    from core import arch_drawings as ad
    from core.arch_seen import _runs
    H = {"front": lambda x, y: x, "back": lambda x, y: -x, "left": lambda x, y: -y, "right": lambda x, y: y}[side]
    view = ad.VIEW[side]
    ps = pt.parts(b)
    hs = [H(*q) for poly in b.polys for q in poly] + [H(*q) for p in ps for q in p.poly]
    lo, hi = min(hs) - 1.6, max(hs) + 1.6
    top = max([b.ridge_height()] + [p.z1 for p in ps]) + 1.4
    base = 0.55
    W, T = int((hi - lo) * px), int((top + base) * px)
    img = Image.new("RGB", (W, T), PAPER)
    g = ImageDraw.Draw(img)
    for i in range(T):                                                  # a quiet sky
        k = i / T
        g.line([(0, i), (W, i)], fill=(round(214 + 32 * k), round(226 + 20 * k), round(236 + 8 * k)))
    P = lambda h, z: ((h - lo) * px, (top - z) * px)                    # noqa: E731
    box = lambda h0, z0, h1, z1: [P(min(h0, h1), max(z0, z1)), P(max(h0, h1), min(z0, z1))]          # noqa: E731
    dressed = {(k, s): m for k, s, m in pt.cladding(b)}
    style = b.plan.get("style") or {}
    wall = FACADE.get(str(style.get("facade") or "plaster"), FACADE["plaster"])
    if style.get("facade_color"):
        wall = tuple(round(255 * min(1.0, float(v)) ** (1 / 2.2)) for v in style["facade_color"][:3])
    depth = lambda q: q[0] * view[0] + q[1] * view[1]                   # noqa: E731
    jobs = []
    if b.roof_type != "flat":
        colour = tuple(round(255 * float(v) ** (1 / 2.2)) for v in style["roof_color"][:3]) if style.get("roof_color") else (150, 82, 62)
        jobs.append((-1e6, "roof", colour))
    for f in b.levels:
        for w in f.walls:
            if w.side and w.outward and w.outward[0] * view[0] + w.outward[1] * view[1] > 0.3:
                jobs.append((depth(w.point(w.length / 2)), "wall", (f, w)))
    for p in ps:
        jobs.append((max(depth(q) for q in p.poly), "part", p))
    for k, p, q in b.terrace_edges():
        jobs.append(((depth(p) + depth(q)) / 2 - 0.01, "rail", (k, p, q)))
    for d_, kind, data in sorted(jobs, key=lambda j: j[0]):
        if kind == "roof":
            e = [H(*q) for q in b.eave]
            pts = []
            n = 120
            for i in range(n + 1):
                h = min(e) + (max(e) - min(e)) * i / n
                best = b.top
                for j in range(41):
                    v = -60 + 120 * j / 40
                    xs, ys = [q[0] for q in b.eave], [q[1] for q in b.eave]
                    v = (min(ys) + (max(ys) - min(ys)) * j / 40) if side in ("front", "back") else (min(xs) + (max(xs) - min(xs)) * j / 40)
                    x, y = {"front": (h, v), "back": (-h, v), "left": (v, -h), "right": (v, h)}[side]
                    best = max(best, b.roof_z(x, y) or b.top)
                pts.append(P(h, best))
            g.polygon([P(min(e), b.top - 0.05), *pts, P(max(e), b.top - 0.05)], fill=data)
            if b.roof_type == "gable" and b.roof_along and (side in ("left", "right")) == bool(b.roof_along[0]):      # the gable end is a wall
                half = [(x, y + 0.22 * px) for x, y in pts]
                g.polygon([P(min(e) + b.overhang, b.top), *half[8:-8], P(max(e) - b.overhang, b.top)], fill=wall)
        elif kind == "wall":
            f, w = data
            a, e = sorted((H(*w.point(0)), H(*w.point(w.length))))
            z0 = 0.0 if f.level == 0 else f.level * b.fh
            z1 = (f.level + 1) * b.fh + (b.ts if f.level == b.floors - 1 else 0.0)
            mat = dressed.get((f.level, w.side))
            c = MATERIAL[mat] if mat else wall
            g.rectangle(box(a, z0, e, z1), fill=c)
            if (mat or style.get("facade")) == "wood":
                n = max(1, round((e - a) / 0.15))
                for i in range(1, n):
                    x = a + (e - a) * i / n
                    g.line([P(x, z0), P(x, z1)], fill=_shade(c, 0.88), width=1)
            elif (mat or style.get("facade")) in ("stone", "brick"):
                rows = max(1, round((z1 - z0) / 0.3))
                for j in range(1, rows):
                    g.line([P(a, z0 + (z1 - z0) * j / rows), P(e, z0 + (z1 - z0) * j / rows)], fill=_shade(c, 0.9), width=1)
            if f.level == b.floors - 1 and b.roof_type == "flat":
                g.rectangle(box(a, z1, e, b.top + 1.02), fill=wall)
            under = next((p for p in ps if p.kind == "sacak" and p.name == f"Saçak {f.level + 1}" and any(depth(q) > d_ + 0.1 for q in p.poly)), None)
            if under:                                                   # the shade the slab edge throws
                g.rectangle(box(a, under.z0 - 0.45, e, under.z0), fill=_shade(c, 0.8))
            for o in w.openings:
                h0, h1 = sorted((H(*w.point(o.u - o.width / 2)), H(*w.point(o.u + o.width / 2))))
                q0, q1 = f.z + o.bottom, f.z + o.bottom + o.height
                if o.kind in ("window", "balcony"):
                    g.rectangle(box(h0, q0, h1, q1), fill=(58, 60, 64))
                    n = max(1, round((h1 - h0) / 1.3))
                    for i in range(n):
                        s0, s1 = h0 + (h1 - h0) * i / n + 0.04, h0 + (h1 - h0) * (i + 1) / n - 0.04
                        g.rectangle(box(s0, q0 + 0.05, s1, q1 - 0.05), fill=(126, 156, 172))
                        g.polygon([P(s0, q1 - 0.05), P(s0 + (s1 - s0) * 0.55, q1 - 0.05), P(s0, q0 + (q1 - q0) * 0.45)], fill=(158, 184, 196))
                elif o.kind == "garage":
                    g.rectangle(box(h0, q0, h1, q1), fill=(74, 76, 80))
                    for i in range(1, 5):
                        g.line([P(h0, q0 + (q1 - q0) * i / 5), P(h1, q0 + (q1 - q0) * i / 5)], fill=(52, 54, 58), width=max(1, round(px / 40)))
                else:
                    g.rectangle(box(h0, q0, h1, q1), fill=(120, 82, 52))
                    if b.ent.get("canopy", True):
                        g.rectangle(box(h0 - 0.5, q1 + 0.06, h1 + 0.5, q1 + 0.18), fill=(210, 208, 202))
        elif kind == "part":
            if data.kind == "cati_duvari":
                a, e = min(H(*q) for q in data.poly), max(H(*q) for q in data.poly)
                left = max(z for q, z in zip(data.poly, data.high) if abs(H(*q) - a) < 0.05)
                right = max(z for q, z in zip(data.poly, data.high) if abs(H(*q) - e) < 0.05)
                g.polygon([P(a, data.z0), P(a, left), P(e, right), P(e, data.z0)], fill=wall)
                continue
            for a, e, over in _runs(b, data, H, view):
                z0 = max(data.z0, over)
                if data.z1 - z0 > 0.01:
                    c = MATERIAL[data.mat]
                    g.rectangle(box(a, z0, e, data.z1), fill=_shade(c, 0.94 if data.kind == "bahce_duvari" else 1.0), outline=_shade(c, 0.8) if data.kind != "jaluzi" else None)
        else:
            k, p, q = data
            z = k * b.fh + b.ts
            h0, h1 = sorted((H(*p), H(*q)))
            if h1 - h0 > 0.1:
                if b.glass_rail:
                    glass = Image.new("RGB", (max(1, int((h1 - h0) * px)), int(px)), (188, 212, 222))
                    at = tuple(int(v) for v in P(h0, z + 1.0))
                    under_ = img.crop((at[0], at[1], at[0] + glass.width, at[1] + glass.height))
                    img.paste(Image.blend(under_, glass, 0.35), at)
                    g.line([P(h0, z + 1.0), P(h1, z + 1.0)], fill=(74, 76, 80), width=max(1, round(px / 22)))
                else:
                    g.rectangle(box(h0, z, h1, z + 1.0), fill=wall, outline=_shade(wall, 0.85))
    g.rectangle([0, P(0, 0)[1], W, T], fill=(170, 184, 150))
    g.line([(0, P(0, 0)[1]), (W, P(0, 0)[1])], fill=_shade((170, 184, 150), 0.7), width=max(1, round(px / 25)))
    return img


# ── figures and words ────────────────────────────────────────────────────────
def figures(plan) -> dict:
    b = Building(plan)
    gross = sum(bb.gross(f.level) for bb, f in b.all_levels())
    net, move, beds = 0.0, 0.0, 0
    wall = 0.0
    glass = 0.0
    whole = b
    for b, f in whole.all_levels():
        for r in f.rooms:
            if SHAFT.search(str(r.get("name"))):
                continue
            a = net_area(r, b, f.level)
            net += a
            kind = _use(r.get("name"))[0]
            move += a if kind == "move" else 0.0
            beds += kind == "sleep" and not re.search(r"banyo", str(r.get("name")), re.I)
        for w in f.walls:
            if w.side and not b.below:
                wall += w.length * b.fh
                glass += sum(o.width * o.height for o in w.openings if o.kind in ("window", "balcony"))
    b = whole
    return {"cellar": b.cellar.gross(0) if b.cellar else 0.0, "base": abs(area2(b.polys[0])) / 2, "gross": gross, "net": net, "move": move / net if net else 0.0, "beds": beds, "floors": b.floors, "size": (b.W, b.D), "wall": wall, "glass": glass / wall if wall else 0.0,
            "compact": wall / gross if gross else 0.0, "height": b.ridge_height() - b.ts}


def told(plan) -> list[str]:
    """The design in a few plain sentences, from what is in the plan — no praise."""
    n = figures(plan)
    b = Building(plan)
    out = [f"{'Bodrum + ' if n['cellar'] else ''}{n['floors']} katlı, {n['size'][0]:.2f} × {n['size'][1]:.2f} m; toplam {n['gross']:.0f} m² inşaat, {n['net']:.0f} m² net alan, {n['beds']} yatak odası."]
    from plugins._arch_modern import why
    if why(plan):
        out.append(why(plan))
    has = [name for key, name in (("pool", "havuz"), ("pergola", "pergola"), ("carport", "araç sundurması"), ("solar", "güneş panelleri"), ("skylights", "çatı ışıklığı"), ("garden_wall", "bahçe duvarı")) if plan.get(key)]
    if any("garaj" in str(r.get("name")).lower() for r in b.rooms_of(0)):
        has.insert(0, "garaj")
    if lift := b.lift():
        has.insert(0, f"{lift['stops']} duraklı asansör")
    if any(b.rooms_like(k, "void") for k in range(1, b.floors)):
        has.insert(0, "salonun üstünde galeri boşluğu")
    if has:
        out.append("Projede " + ", ".join(has) + " var.")
    mats = sorted({{"wood": "ahşap", "stone": "doğal taş", "metal": "antrasit panel", "concrete": "brüt beton", "white": "beyaz sıva"}[m] for _k, _s, m in pt.cladding(b)})
    if mats:
        out.append("Cephede " + ", ".join(mats) + f" kaplama; dış duvarın %{n['glass'] * 100:.0f}'i cam.")
    return out


def _wrap(g, text, font, room):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if g.textlength(trial, font=font) > room and line:
            lines.append(line)
            line = word
        else:
            line = trial
    return [*lines, line] if line else lines


def _paste(img, pic, box):
    """The picture as large as the box allows, centred in it; returns where it went."""
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / pic.width, (y1 - y0) / pic.height)
    pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))))
    at = (round((x0 + x1 - pic.width) / 2), round((y0 + y1 - pic.height) / 2))
    img.paste(pic, at)
    return (*at, at[0] + pic.width, at[1] + pic.height)


def _cover(pic, w, h):
    k = max(w / pic.width, h / pic.height)
    pic = pic.resize((max(w, round(pic.width * k)), max(h, round(pic.height * k))))
    x, y = (pic.width - w) // 2, (pic.height - h) // 2
    return pic.crop((x, y, x + w, y + h))


A1 = (4967, 3508)                                             # A1 landscape at 150 dots an inch


def board(plan: dict, path: Path, renders=(), architect: str = "") -> list[Path]:
    """The presentation sheet; renders: picture files, the first one large. Returns [png, pdf]."""
    from PIL import Image, ImageDraw
    W, Hh = A1
    b = Building(plan)
    img = Image.new("RGB", A1, PAPER)
    g = ImageDraw.Draw(img)
    m, gap = 130, 60
    pics = []
    for r in renders:
        try:
            with Image.open(r) as im:
                pics.append(im.convert("RGB"))
        except OSError as exc:
            print(f"[Mimari] sunuma konamayan resim: {r} ({exc})")
    left = round(W * 0.62)
    hero = _cover(pics[0], left - m, 1500) if pics else None
    if hero is None:                                          # without a render the front facade leads
        f = facade_picture(b, "front", 90)
        hero = Image.new("RGB", (left - m, 1500), f.getpixel((2, 2)))
        k = min(hero.width / f.width, 1500 / f.height)
        f = f.resize((round(f.width * k), round(f.height * k)))
        ImageDraw.Draw(hero).rectangle([0, 1500 - round(f.height * 0.02) - 2, hero.width, 1500], fill=f.getpixel((2, f.height - 2)))
        hero.paste(f, ((hero.width - f.width) // 2, 1500 - f.height))
    img.paste(hero, (m, m))
    # the title and the words, top right
    x, y = left + gap, m
    room = W - m - x
    g.text((x, y), upper(str(plan.get("name") or "Proje")), font=_fit_text(g, upper(str(plan.get("name") or "Proje")), room, 120, True), fill=INK)
    y += 165
    small = _font(44)
    for line in told(plan):
        for s in _wrap(g, line, small, room):
            g.text((x, y), s, font=small, fill=INK)
            y += 62
        y += 22
    y += 20
    n = figures(plan)
    rows = [("Taban alanı", f"{n['base']:.1f} m²"), ("Toplam inşaat", f"{n['gross']:.1f} m²"), ("Net alan", f"{n['net']:.1f} m²"), ("Dolaşım payı", f"%{n['move'] * 100:.0f}"), ("Bina yüksekliği", f"{n['height']:.2f} m")]
    rows += [(t.split(" ")[0] if t.startswith(("TAKS", "KAKS")) else t, "") for ok, t in b.site_report() if t.startswith(("Parsel", "TAKS", "KAKS"))] if b.site else []
    for name, value in rows:
        g.line([(x, y), (W - m, y)], fill=RULE, width=3)
        g.text((x, y + 38), name, font=small, fill=SOFT, anchor="lm")
        g.text((W - m, y + 38), value, font=_font(44, True), fill=INK, anchor="rm")
        y += 76
    g.line([(x, y), (W - m, y)], fill=RULE, width=3)
    y += 40
    kinds = list(dict.fromkeys(_use(r.get("name"))[0] for _bb, f in b.all_levels() for r in f.rooms))
    cx, cy = x, y
    for k in kinds:
        w = 70 + g.textlength(SAID[k], font=_font(36)) + 40
        if cx + w > W - m:
            cx, cy = x, cy + 60
        g.rectangle([cx, cy, cx + 44, cy + 44], fill=next(c for kk, _r, c in FILL if kk == k), outline=RULE)
        g.text((cx + 58, cy + 22), SAID[k], font=_font(36), fill=INK, anchor="lm")
        cx += w
    y = cy + 90
    # more pictures under the words
    more = pics[1:4]
    bottom = m + 1500
    if more and bottom - y > 260:
        w = min((room - gap // 2 * (len(more) - 1)) // len(more), round((bottom - y) * 1.78))
        for i, p in enumerate(more):
            img.paste(_cover(p, w, bottom - y), (x + i * (w + gap // 2), y))
    # the plans, and the facades beside them
    from core.arch_office import drawn_floors, floor_name
    top, low = m + 1500 + gap + 60, Hh - m - 60
    floors = ([(b.cellar, 0)] if b.cellar else []) + [(b, k) for k in drawn_floors(b)[:3]]
    share = left - m
    each = (share - gap * (len(floors) - 1)) / len(floors)
    size = [plan_picture(bb, k, 20) for bb, k in floors]
    scale = min(min(each / p.width, (low - top) / p.height) for p in size) * 20
    for i, (bb, k) in enumerate(floors):
        p = plan_picture(bb, k, scale)
        x0 = m + i * (each + gap)
        at = _paste(img, p, (x0, top, x0 + each, low)) if p.width > each or p.height > low - top else None
        if at is None:
            spot = (round(x0 + (each - p.width) / 2), round(top + (low - top - p.height) / 2))
            img.paste(p, spot)
        g.text((x0, top - 34), upper(floor_name(bb, k)) + " PLANI", font=_font(40, True), fill=INK, anchor="lm")
    x = left + gap
    h = (low - top - gap) / 2
    w = (W - m - x - gap) / 2
    for i, (side, name) in enumerate((("front", "ÖN GÖRÜNÜŞ"), ("back", "ARKA GÖRÜNÜŞ"), ("left", "SOL GÖRÜNÜŞ"), ("right", "SAĞ GÖRÜNÜŞ"))):
        x0, y0 = x + i % 2 * (w + gap), top + i // 2 * (h + gap)
        at = _paste(img, facade_picture(b, side, 60), (x0, y0 + 30, x0 + w, y0 + h))
        g.text((x0, min(at[1], y0 + h) - 26), name, font=_font(34, True), fill=INK, anchor="lm")
    g.line([(m, Hh - m), (W - m, Hh - m)], fill=RULE, width=3)
    north = "" if not (b.site or {}).get("north") else f"   Kuzey: planın üstünden saat yönünde {b.site['north']:g}°"
    g.text((m, Hh - m + 40), f"{architect or ''}".strip() or "Mimari sunum paftası", font=_font(36), fill=SOFT, anchor="lm")
    g.text((W - m, Hh - m + 40), f"Ölçeksiz sunum; ölçüler proje paftalarındadır{north}", font=_font(36), fill=SOFT, anchor="rm")
    path = Path(path)
    img.save(path)
    pdf = path.with_suffix(".pdf")
    img.save(pdf, "PDF", resolution=150)
    return [path, pdf]


def options_sheet(options: list[dict], path: Path, brief: str = "") -> Path:
    """Two to four schemes beside each other: facade, ground floor, figures, what each is good and bad at."""
    from PIL import Image, ImageDraw
    n = max(1, len(options))
    w, m, gap = 1150, 70, 50
    W = 2 * m + n * w + (n - 1) * gap
    img = Image.new("RGB", (W, 2250), PAPER)
    g = ImageDraw.Draw(img)
    g.text((m, 62), "TASARIM SEÇENEKLERİ", font=_font(52, True), fill=INK, anchor="lm")
    if brief:
        g.text((m, 122), _wrap(g, f"İstek: {brief}", _font(30), W - 2 * m)[0], font=_font(30), fill=SOFT, anchor="lm")
    bs = [Building(o["plan"]) for o in options]
    k = min(min((w - 10) / plan_picture(b, 0, 10).width, 860 / plan_picture(b, 0, 10).height) for b in bs) * 10          # one scale for all, so sizes compare
    low = 0
    for i, (o, b) in enumerate(zip(options, bs)):
        x = m + i * (w + gap)
        y = 175
        g.rectangle([x, y, x + 70, y + 70], fill=INK)
        g.text((x + 35, y + 35), str(i + 1), font=_font(44, True), fill=PAPER, anchor="mm")
        g.text((x + 90, y + 35), o["title"], font=_fit_text(g, o["title"], w - 100, 40, True), fill=INK, anchor="lm")
        y += 95
        side = "back" if str((o["plan"].get("render") or {}).get("yaw", 0)) in ("-140", "152") else "front"
        _paste(img, facade_picture(b, side, 60), (x, y, x + w, y + 420))
        y += 450
        p = plan_picture(b, 0, k)
        img.paste(p, (round(x + (w - p.width) / 2), round(y + (860 - p.height) / 2)))
        y += 890
        q = figures(o["plan"])
        for name, value in (("Toplam inşaat", f"{q['gross']:.0f} m²"), ("Taban", f"{q['base']:.0f} m²  ({q['size'][0]:.1f} × {q['size'][1]:.1f} m)"), ("Kat / yatak odası", f"{q['floors']} / {q['beds']}"), ("Dolaşım payı", f"%{q['move'] * 100:.0f}"),
                            ("Dış duvar / inşaat (az = ekonomik)", f"{q['compact']:.2f}")):
            g.line([(x, y), (x + w, y)], fill=RULE, width=2)
            g.text((x, y + 27), name, font=_font(30), fill=SOFT, anchor="lm")
            g.text((x + w, y + 27), value, font=_font(30, True), fill=INK, anchor="rm")
            y += 54
        g.line([(x, y), (x + w, y)], fill=RULE, width=2)
        y += 34
        for s in _wrap(g, o["why"], _font(30), w):
            g.text((x, y), s, font=_font(30), fill=INK, anchor="lm")
            y += 42
        low = max(low, y)
    img = img.crop((0, 0, W, min(2250, low + 40)))
    img.save(path)
    return Path(path)
