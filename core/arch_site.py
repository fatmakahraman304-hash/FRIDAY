"""The sheets of a site with several blocks: the site plan with every block, the road, the numbered parking, the distances and the tables."""
import math

from core import arch_drawings as ad
from core import arch_office as ao
from core import office_style as st
from core.turkish import upper
from plugins import _arch_campus as campus
from plugins._arch_layout import Building


def site_plan(plan) -> ao.Drawing:
    d = ao.Drawing("VAZİYET PLANI", 200)
    s = plan["campus"]["site"]
    (x0, y0), _b, (x1, y1), _c = s["boundary"]
    bd = s["boundary"]
    for i, p in enumerate(bd):
        q = bd[(i + 1) % 4]
        d.ltline(p, q, "YENİ_PARSEL_SINIR", "ACAD_ISO04W100")
        m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        flat = i % 2 == 0
        n = (0, -1 if i == 0 else 1) if flat else (1 if i == 1 else -1, 0)
        if i:
            d.text((m[0] + n[0] * 5.0, m[1] + n[1] * 5.0), "KOMŞU PARSEL NO :", 0.6, "OLCU", rot=0 if flat else 90)
        at = (p[1] if flat else p[0]) + (n[1] if flat else n[0]) * (2.6 if i else 11.2)
        d.dim((min(p[0], q[0]), p[1]) if flat else (p[0], min(p[1], q[1])), (max(p[0], q[0]), p[1]) if flat else (p[0], max(p[1], q[1])), at, "VAZIYET ÖLCU")
    d.text((x0 + 6 + 9, y0 - 0.75), "ARSA SINIRI", 0.4, "OLCU")
    in_ = 5.0                                                                 # the setback line
    for p, q in (((x0 + in_, y0 + in_), (x1 - in_, y0 + in_)), ((x1 - in_, y0 + in_), (x1 - in_, y1 - in_)), ((x1 - in_, y1 - in_), (x0 + in_, y1 - in_)), ((x0 + in_, y1 - in_), (x0 + in_, y0 + in_))):
        d.ltline(p, q, "03", "Hidden")
    r = s["street"]
    d.line((r[0], r[1]), (r[2], r[1]), "TARAMA")
    d.line((r[0], r[3]), (r[2], r[3]), "TARAMA")
    d.ltline((r[0], (r[1] + r[3]) / 2), (r[2], (r[1] + r[3]) / 2), "TARAMA", "ACAD_ISO04W100")
    d.text(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 1.4), "YOL", 0.9, "OLCU")
    for k, r in enumerate(s["roads"]):
        d.rect(r, "0.20")
        if k:
            d.text(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), f"SİTE İÇİ YOL ({r[3] - r[1]:g} m)", 0.55, "OLCU")
    g = s["gate"]
    _arrow(d, ((g[0] + g[1]) / 2, y0 - 1.2), 90, 2.6)
    d.text(((g[0] + g[1]) / 2 + 4.6, y0 - 2.4), "SİTE GİRİŞİ", 0.6, "OLCU")
    for r in s["paths"]:
        d.rect(r, "0.20")
        d.hatch([(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], "TARAMA", "ANGLE", 6.0)
    for k, bay in enumerate(s["bays"], 1):
        d.rect(bay[:4], "0.20")
        cx, cy = (bay[0] + bay[2]) / 2, (bay[1] + bay[3]) / 2
        d.text((cx, cy + (0.5 if len(bay) > 4 else 0)), str(k), 0.5, "yazı")
        if len(bay) > 4:
            d.text((cx, cy - 0.5), "ENG.", 0.38, "yazı")
    if p := s.get("play"):
        d.rect(p, "0.20")
        d.text(((p[0] + p[2]) / 2, (p[1] + p[3]) / 2), "ÇOCUK OYUN ALANI", 0.45, "yazı")
    for x, y, _h in s["trees"]:
        d.circle((x, y), 1.4, "HATCH")
        d.circle((x, y), 0.12, "HATCH")
    for b in campus.placed(plan):
        _block(d, plan, b)
    _between(d, plan)
    f = campus.figures(plan)
    free = [t for t in s["trees"]]
    if free:
        d.text(((x0 + x1) / 2 + (9.5 if s.get("play") else 0) + (4 if s.get("play") else 0), y1 - 6.4), f"YEŞİL ALAN a:{f['green']:.2f}m2", 0.5, "yazı")
    ad_n = ad.Drawing("")
    ad._north_rotated(ad_n, (x1 + 7.5, y1 - 2.5), 0)
    d.items += ao.adopt(ad_n).items
    low = d.bounds()[1]
    ao.title(d, (x0 + x1) / 2, low - 1.8, "VAZİYET PLANI", 200)
    return d


def _arrow(d, tip, angle, long):
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    d.line((tip[0] - c * long, tip[1] - s * long), tip, "OLCU")
    d.poly([tip, (tip[0] - c * 0.8 - s * 0.35, tip[1] - s * 0.8 + c * 0.35), (tip[0] - c * 0.8 + s * 0.35, tip[1] - s * 0.8 - c * 0.35)], "OLCU", fill=True)


def _block(d, plan, block):
    b = Building(block["plan"])
    P = lambda x, y: campus.spot(block, x, y)                                 # noqa: E731
    for poly in {id(p): p for p in (b.polys[0], b.polys[-1])}.values():
        d.poly([P(*p) for p in poly], "duvar")
    if b.roof_type == "flat":
        in_ = ad.inset(b.polys[-1], 0.25) if hasattr(ad, "inset") else None
        if in_:
            d.poly([P(*p) for p in in_], "030")
    else:
        d.poly([P(*p) for p in b.eave], "030")
        for p, q, _k in b.roof_lines():
            d.line(P(*p), P(*q), "030")
    for rect in ad._balcony_rects(b, min(b.floors - 1, 1)):
        d.poly([P(*p) for p in rect], "0.20")
    cx, cy = P((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2)
    d.text((cx, cy + 1.7), upper(block["label"]), 1.1, "AXIS2")
    storeys = ("BODRUM + " if b.cellar else "") + "ZEMİN" + (f" + {b.floors - 1} KAT" if b.floors > 1 else "")
    d.text((cx, cy - 1.6), storeys, 0.5, "yazı")
    d.text((cx, cy - 2.6), f"+0.00   ÇATI +{b.top + (1.02 if b.roof_type == 'flat' else 0) if b.roof_type == 'flat' else b.ridge_height():.2f}", 0.4, "02")
    door = next(((w, o) for w in b.levels[0].walls for o in w.openings if o.kind == "entrance"), None)
    if door:
        w, o = door
        p = w.point(o.u, 0)
        tip, tail = P(p[0] + w.outward[0] * 0.4, p[1] + w.outward[1] * 0.4), P(p[0] + w.outward[0] * 2, p[1] + w.outward[1] * 2)
        _arrow(d, tip, math.degrees(math.atan2(tip[1] - tail[1], tip[0] - tail[0])), 1.8)
        side = P(p[0] + w.outward[0] * 1.6 + 3.0, p[1] + w.outward[1] * 1.6)
        d.text(side, "BİNA GİRİŞİ", 0.4, "OLCU")


def _between(d, plan):
    """Sizes of the first block and the free distance between neighbours."""
    boxes = [(b, campus.outline(b)) for b in campus.placed(plan)]
    done = set()
    for b, p in boxes:
        up = p[3] + 1.6 if b["turn"] % 360 < 90 else p[1] - 2.3
        d.dim((p[0], p[3] if up > p[3] else p[1]), (p[2], p[3] if up > p[3] else p[1]), up, "VAZIYET ÖLCU")
        right = [(q, n) for n, q in boxes if n is not b and q[0] >= p[2] - 0.01 and min(p[3], q[3]) - max(p[1], q[1]) > 1]
        if right:
            q, n = min(right, key=lambda t: t[0][0])
            y = (max(p[1], q[1]) + min(p[3], q[3])) / 2 - 0.8
            if (b["name"], n["name"]) not in done:
                done.add((b["name"], n["name"]))
                d.dim((p[2], y), (q[0], y), y, "VAZIYET ÖLCU")
    first = min(boxes, key=lambda t: t[1][0])[1]
    d.dim((first[0], first[1]), (first[0], first[3]), first[0] - 1.4, "VAZIYET ÖLCU")


def table(plan) -> ao.Drawing:
    d = ao.Drawing("SİTE TABLOSU", 100)
    f = campus.figures(plan)
    noun = upper(plan["campus"].get("noun") or "Blok")
    head = [noun, "ADET", "KAT", "KONUT", "TABAN m2", "İNŞAAT m2", "TOPLAM m2"]
    xs = [0, 3.4, 4.8, 6.0, 7.6, 9.8, 12.2, 14.8]
    rows = [head] + [[", ".join(r["names"]), r["n"], r["floors"], r["homes"], f"{r['foot']:.2f}", f"{r['gross']:.2f}", f"{r['gross'] * r['n']:.2f}"] for r in f["rows"]]
    rows.append(["TOPLAM", f["blocks"], "", f["homes"], f"{f['foot']:.2f}", "", f"{f['gross']:.2f}"])
    d.text((xs[-1] / 2, 0.6), "SİTE TABLOSU", 0.45, "OLCU")
    y, h = 0.0, 0.7
    for row in rows:
        d.rect((0, y - h, xs[-1], y), "LEJANT")
        for a, b, v in zip(xs, xs[1:], row):
            d.line((b, y - h), (b, y), "LEJANT")
            d.text(((a + b) / 2, y - h / 2), v, min(0.24, (b - a - 0.2) / max(1, len(str(v))) / 0.75), "LEJANT")
        y -= h
    y -= 0.4
    for name, v in (("TOPLAM ARSA ALANI", f"{f['parcel']:.2f} m2"), ("TOPLAM TABAN ALANI", f"{f['foot']:.2f} m2"), ("TAKS", f"{f['taks']:.2f}"), ("TOPLAM İNŞAAT ALANI", f"{f['gross']:.2f} m2"),
                    ("KAKS (EMSAL)", f"{f['kaks']:.2f}"), ("YEŞİL ALAN", f"{f['green']:.2f} m2  (% {f['green'] / f['parcel'] * 100:.0f})"), ("KONUT ADEDİ", f["homes"]),
                    ("AÇIK OTOPARK", f"{f['bays']} ({f['disabled']} ENGELLİ)"), (f"{noun}LAR ARASI", f"{plan['campus']['gap']:g} m")):
        d.rect((0, y - h, 9.8, y), "LEJANT")
        d.line((5.6, y - h), (5.6, y), "LEJANT")
        d.text((0.2, y - h / 2), name, 0.24, "LEJANT", "left")
        d.text((7.7, y - h / 2), v, 0.24, "LEJANT")
        y -= h
    return d


def full_set(plan: dict, views: bool = True) -> list:
    """Every sheet of the project: the site first, each different block's own set, the perspectives last."""
    out = []
    if campus.is_campus(plan):
        out += [site_plan(plan), table(plan)]
        rows = campus.kinds(plan)
        for own, group in rows:
            ds = ao.drawing_set(own)
            if len(rows) > 1:
                for d in ds:
                    d.block = upper(", ".join(b["name"] for b in group) + " " + (plan["campus"].get("noun") or "Blok"))
                    d.title = f"{d.block} · {d.title}"
            out += ds
    else:
        out = ao.drawing_set(plan)
    if views and plan.get("views", True) is not False:
        from core import arch_perspective
        out += arch_perspective.drawings(plan)
    return out


def problems(plan: dict, drawings) -> list[str]:
    """The office's check of every set in the project."""
    if not campus.is_campus(plan):
        return ao.problems(plan, drawings)
    out = []
    rows = campus.kinds(plan)
    for own, group in rows:
        title = upper(", ".join(b["name"] for b in group) + " " + (plan["campus"].get("noun") or "Blok")) if len(rows) > 1 else ""
        out += ao.problems(own, [d for d in drawings if getattr(d, "block", "") == title and d.title not in ("VAZİYET PLANI", "SİTE TABLOSU")])
    f = campus.figures(plan)
    if abs(sum(r["gross"] * r["n"] for r in f["rows"]) - f["gross"]) > 0.01:
        out.append("Site tablosu blokların toplamını tutmuyor")
    return out
