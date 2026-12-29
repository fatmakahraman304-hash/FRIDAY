"""The office's sheets: a frame, the title block down the right side, the drawings in it; as an AutoCAD drawing and a PDF.

    sheets(plan, drawings, info) → [Sheet]     MO1, M:2, M:3 … in the office's order
    write_dxf(sheets, path)                    AutoCAD 2000 format, 1 unit = 1 cm: layers with pens, real dimensions in the office's two
                                               styles, real hatches — everything can be edited
    write_pdf(sheets, path)                    each sheet on paper of its own size, true to scale
    write_png(drawing, path)                   one drawing for FRIDAY's screen
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from core import arch_drawings as ad
from plugins import _arch_campus as campus
from core import arch_office as ao
from core import office_style as st
from core.turkish import upper


@dataclass
class Sheet:
    number: str
    name: str
    scale: int
    drawing: ao.Drawing                              # frame, title block and drawings together, in metres of the building
    titles: list = field(default_factory=list)


# ── putting drawings on a sheet ──────────────────────────────────────────────
def place(target, d, ox, oy, k=1.0):
    P = lambda p: (p[0] * k + ox, p[1] * k + oy)
    for kind, layer, v in d.items:
        if kind == "line":
            v = (P(v[0]), P(v[1]), v[2])
        elif kind == "ltline":
            v = (P(v[0]), P(v[1]), v[2])
        elif kind == "poly":
            v = ([P(p) for p in v[0]], *v[1:])
        elif kind == "hatch":
            v = ([P(p) for p in v[0]], *v[1:])
        elif kind in ("arc", "circle"):
            v = (P(v[0]), v[1] * k, *v[2:])
        elif kind == "text":
            v = (P(v[0]), v[1], v[2] * k, *v[3:])
        elif kind == "image":
            v = (P(v[0]), v[1] * k, v[2] * k, v[3])
        elif kind == "dim":
            v = (P(v[0]), P(v[1]), v[2] + (oy if v[3] else ox), v[3], v[4])
        target.items.append((kind, layer, v))


PAIRS = {"A-A KESİTİ": ("A-A + B-B KESİTLERİ", ["B-B KESİTİ", "A-A KESİTİ"]),
         "ÖN GÖRÜNÜŞ": ("ÖN + ARKA GÖRÜNÜŞ", ["ARKA GÖRÜNÜŞ", "ÖN GÖRÜNÜŞ"]),
         "SAĞ GÖRÜNÜŞ": ("SAĞ + SOL YAN GÖRÜNÜŞ", ["SOL GÖRÜNÜŞ", "SAĞ GÖRÜNÜŞ"]),
         "ÖN PERSPEKTİF": ("ÖN + ARKA PERSPEKTİF", ["ÖN PERSPEKTİF", "ARKA PERSPEKTİF"]),
         "KUŞBAKIŞI PERSPEKTİF": ("KUŞBAKIŞI + İZOMETRİK", ["KUŞBAKIŞI PERSPEKTİF", "İZOMETRİK GÖRÜNÜŞ"]),
         "SİTE KUŞBAKIŞI": ("SİTE KUŞBAKIŞI + İZOMETRİ", ["SİTE KUŞBAKIŞI", "SİTE İZOMETRİĞİ"])}


def _group(drawings):
    """[(sheet's name, scale, drawings on it)] in the office's order; the site plan and the tables make MO1. On a site with different
    blocks each block's own sheets follow one another."""
    out, blocks = [], list(dict.fromkeys(getattr(d, "block", "") for d in drawings))
    for block in blocks:
        mine = [d for d in drawings if getattr(d, "block", "") == block]
        short = lambda d: d.title.split(" · ", 1)[-1] if block else d.title            # noqa: E731
        by, used = {short(d): d for d in mine}, set()

        def take(name, titles):
            got = [by[t] for t in titles if t in by]
            if got:
                used.update(t for t in titles if t in by)
                out.append((f"{block} {name}" if block else name, got[0].scale, got))
        if not block:
            lead = [t for t in ("VAZİYET PLANI", "SİTE TABLOSU", "ALAN TABLOSU") if t in by]
            if lead:
                take("VAZİYET PLANI + TABLOLAR" if "VAZİYET PLANI" in by else "TABLOLAR", lead)
        for d in mine:
            t = short(d)
            if t in used:
                continue
            if t in PAIRS:
                take(*PAIRS[t])
            elif t.startswith("+") and "HAVUZ" in t:
                take(t.replace("PLANI", "PLANI + KESİTLER"), [t, "C-C KESİTİ", "D-D KESİTİ"])
            else:
                take(t, [t])
    return out


def sheets(plan: dict, drawings, info: dict | None = None) -> list[Sheet]:
    info = {**st.firm(), **(info or {})}
    b = ad.Building(plan)
    out = []
    for k, (name, scale, group) in enumerate(_group(drawings), 1):
        q = scale / 100
        first = k == 1 and group[-1].title in ("ALAN TABLOSU", "SİTE TABLOSU")
        number = "MO1" if first else f"M:{k}"
        boxes = [d.bounds() for d in group]
        gap, edge, block = 1.2 * q, st.EDGE / 100 * q, st.TITLE_W / 100 * q
        sizes = [((x1 - x0) * (q if d.scale != scale else 1), (y1 - y0) * (q if d.scale != scale else 1)) for d, (x0, y0, x1, y1) in zip(group, boxes)]
        beside = first and len(group) > 1                              # the tables stand beside the site plan, not under it
        wide = sum(w for w, _h in sizes) + gap * (len(group) - 1) if beside else max(w for w, _h in sizes)
        tall = max(h for _w, h in sizes) if beside else sum(h for _w, h in sizes) + gap * (len(group) - 1)
        rows = max((len(d.finishes) for d in group), default=0)
        need = max(tall + 3 * edge + gap, (15.8 + 1.2 * max(0, rows)) * q if rows > 8 else 0, 38.51 * q if first else 0)
        H = next((h for h in (st.SHEET_H / 100 * q, st.SHEET_TALL / 100 * q) if need <= h), math.ceil(need))
        W = max(wide + 4 * edge + gap + block, block + 20 * q)
        s = ao.Drawing(name, scale)
        s.rect((0, 0, W, H), "çerçeve")
        s.rect((edge, edge, W - edge, H - edge), "çerçeve")
        x_block = W - edge - 0.2 * q - block
        s.line((x_block - 0.2 * q, edge), (x_block - 0.2 * q, H - edge), "çerçeve")
        field_w = x_block - 0.2 * q - edge
        if beside:
            x = edge + (field_w - wide) / 2
            for d, (x0, y0, _x1, y1), (w, h) in zip(group, boxes, sizes):
                f = q if d.scale != scale else 1
                place(s, d, x - x0 * f, H - edge - gap - y1 * f, f)
                x += w + gap
        else:
            y = H / 2 + tall / 2
            for d, (x0, y0, x1, y1), (w, h) in zip(group, boxes, sizes):
                f = q if d.scale != scale else 1
                place(s, d, edge + field_w / 2 - (x0 + x1) / 2 * f, y - y1 * f, f)
                y -= h + gap
        t = ao.Drawing("")
        if first:
            _first_block(t, H / q - 1.4, b, plan, info, scale)
        else:
            _title_block(t, H / q - 1.4, name, scale, number, plan, info, group)
        place(s, t, x_block, edge + 0.2 * q, q)
        out.append(Sheet(number, name, scale, s, [d.title for d in group]))
    return out


def _cell(t, x, y, s, h, font="Standard"):
    if s:
        t.text((x, y), s, h, "LEJANT", "left", 0.0, font)


def _fit(s, room, h):
    return min(h, room / max(1, len(s)) / 0.80)


def _title_block(t, H, name, scale, number, plan, info, group):
    """The office's title block; measures (m at 1/100) are those of its own sheets, from the bottom up."""
    L, W = "LEJANT", st.TITLE_W / 100
    t.rect((0, 0, W, H), L)
    a, c, e = 2.07, 9.09, 11.30
    for y0, y1, cols in ((0, 1.74, (a, c, e)), (1.91, 2.78, (a,)), (2.96, 5.34, (a, c, e)), (5.52, 6.39, (a, c, e)), (6.56, 7.43, (a, c, e)), (7.60, 10.59, (a,))):
        t.rect((0, y0, W, y1), L)
        for x in cols:
            t.line((x, y0), (x, y1), L)
    for y0 in (10.82, 11.94, 13.05):
        t.rect((0, y0, W, y0 + 0.93), L)
        t.rect((0.07, y0 + 0.08, W - 0.07, y0 + 0.85), L)
    areas = next((d.areas for d in group if d.areas != ("--", "--")), ("--", "--"))
    _cell(t, 0.30, 14.35, name, _fit(name, 13.5, 0.36))
    _cell(t, 0.34, 13.52, f"İnşaat Alanı: {areas[0]}", 0.36)
    _cell(t, 0.34, 12.40, f"İmar Alanı: {areas[1]}", 0.36)
    _cell(t, 0.25, 9.21, "Proje", 0.31)
    _cell(t, 0.25, 8.75, "İsmi:", 0.31)
    project = str(plan.get("name") or "")
    _cell(t, 2.30, 9.05, project, _fit(project, 12.2, 0.40))
    _cell(t, 0.25, 7.00, "Mimar:", 0.31)
    _cell(t, 2.22, 7.00, info.get("office_architect") or info.get("architect") or "", 0.34)
    _cell(t, 9.15, 7.00, "Sicil No:", 0.26)
    _cell(t, 11.6, 7.00, info.get("office_architect_no"), 0.34)
    _cell(t, 0.25, 5.95, "İnş.Müh:", 0.31)
    _cell(t, 2.22, 5.95, info.get("office_engineer"), 0.34)
    _cell(t, 9.15, 5.95, "Sicil No:", 0.26)
    _cell(t, 11.6, 5.95, info.get("office_engineer_no"), 0.34)
    _cell(t, 0.25, 4.35, "Mimar", 0.31)
    _cell(t, 0.25, 3.90, "Kaşesi:", 0.31)
    _cell(t, 9.20, 4.30, "İmza:", 0.26)
    _cell(t, 0.25, 2.35, "Çizen:", 0.31)
    _cell(t, 2.22, 2.35, info.get("office_drawn_by") or "FRIDAY", 0.31)
    _cell(t, 0.05, 0.87, "Pafta İsmi:", 0.28)
    words, line, lines = name.split(), "", []
    for w in words:                                                    # the sheet's name on as many lines as its cell needs
        if line and len(line) + len(w) + 1 > 20:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    lines = (lines + [line])[:3]
    for k, s in enumerate(lines):
        _cell(t, 2.20, 0.87 + ((len(lines) - 1) / 2 - k) * 0.48, s, _fit(s, 6.7, 0.32))
    _cell(t, 9.25, 1.25, "Ölçek:", 0.30)
    _cell(t, 9.25, 0.62, "Ölçeksiz" if all(getattr(d, "free", False) for d in group) else f"1/{scale}", 0.34)
    _cell(t, 11.75, 0.87, number, 0.70)
    # MAHAL LİSTESİ, from the top down
    rows = next((d.finishes for d in group if d.finishes), ())
    if not rows:
        return
    x0, x1, cols = 0.23, W - 0.23, (4.62, 7.61, 11.19)
    t.rect((x0, H - 1.43, x1, H - 0.24), L)
    t.text((W / 2, H - 0.83), "MAHAL LİSTESİ", 0.43, L)
    t.rect((x0, H - 2.86, x1, H - 1.66), L)
    for x in cols:
        t.line((x, H - 2.86), (x, H - 1.66), L)
    for x, s in ((2.42, "HACİM"), (6.12, "DÖŞEME"), (9.40, "DUVAR"), (12.98, "TAVAN")):
        t.text((x, H - 2.26), s, 0.40, L)
    y = H - 3.09
    for room, wet in rows:
        floor, wall, ceiling = st.FINISH["wet" if wet else "dry"]
        t.rect((x0, y - 1.19, x1, y), L)
        for x in cols:
            t.line((x, y - 1.19), (x, y), L)
        t.text((2.42, y - 0.6), room, _fit(room, 3.9, 0.43), L)
        t.text((6.12, y - 0.6), floor, 0.30, L)
        for x, words in ((9.40, wall), (12.98, ceiling)):
            for k, s in enumerate(words):
                t.text((x, y - 0.6 + ((len(words) - 1) / 2 - k) * 0.37), s, 0.26, L)
        y -= 1.19


def _first_block(t, H, b, plan, info, scale):
    """MO1's own block: the authors, the chamber's stamp, the building, the parcel, the cost table. Unknown cells stay open."""
    L, W = "LEJANT", st.TITLE_W / 100
    site = plan.get("site") if isinstance(plan.get("site"), dict) else {}
    legal = plan.get("permit") if isinstance(plan.get("permit"), dict) else {}
    t.rect((0, 0, W, H), L)

    def table(y, rows, cols, h=0.8, size=0.24):
        """Rows of cells downwards from y; cols are the cells' right edges."""
        for r in rows:
            t.rect((0, y - h, W, y), L)
            x0 = 0.0
            for x1, s in zip(cols, r):
                if x1 < W:
                    t.line((x1, y - h), (x1, y), L)
                lines = str(s or "").split("|")
                for k, line in enumerate(lines):
                    t.text(((x0 + x1) / 2, y - h / 2 + ((len(lines) - 1) / 2 - k) * size * 1.35), line, _fit(line, x1 - x0 - 0.12, size), L)
                x0 = x1
            y -= h
        return y
    y = table(H, [("PROJE|MÜELLİFİNİN", "ADI SOYADI", "ÜNVANI", "ODA|SİCİL NO", "BELEDİYE|SİCİL NO", "SORUMLULUK|İMZASI"),
                  ("MİMARİ", info.get("office_architect") or info.get("architect"), "MİMAR", info.get("office_architect_no"), "", ""),
                  ("STATİK", info.get("office_engineer"), "İNŞ. MÜH.", info.get("office_engineer_no"), "", "")], (2.4, 6.0, 8.0, 10.0, 12.0, W))
    y = table(y - 0.2, [("ODA VİZESİ",)], (W,), 0.7, 0.30)
    t.rect((0, y - 5.0, W, y), L)
    y = table(y - 5.2, [("YAPININ|PROJE İSMİ", str(plan.get("name") or ""))], (3.2, W), 1.2, 0.32)
    y = table(y - 0.2, [("ARSANIN",)], (W,), 0.7, 0.30)
    y = table(y, [("KAZASI", "BELEDİYESİ", "KÖYÜ", "ADA NO", "PAFTA NO", "PARSEL NO"),
                  [site.get(k) or legal.get(k) or "" for k in ("district", "municipality", "village", "block", "map", "parcel")]], (2.5, 5.0, 7.5, 10.0, 12.5, W))
    y = table(y - 0.2, [("YAPININ",)], (W,), 0.7, 0.30)
    _r, totals, gross, _bal = ad.area_rows(b)
    whole = campus.figures(plan) if campus.is_campus(plan) else None                 # a site: every block together
    foot = whole["foot"] if whole else abs(ad.area2(b.polys[0])) / 2
    gross = whole["gross"] if whole else gross
    unit = legal.get("unit_cost")
    try:
        unit = float(unit) if unit else None
    except (TypeError, ValueError):
        unit = None
    storeys = "ZEMİN" + (f"+{b.floors - 1}" if b.floors > 1 else "")
    if whole:
        storeys = f"{whole['blocks']} BLOK|Z+" + "/".join(str(n) for n in sorted({r["floors"] - 1 for r in whole["rows"]}))
    y = table(y, [("YAPI|SINIFI", "İNŞAAT|SİSTEMİ", "BİRİM|MALİYET", "İNŞAAT|ALANI", "YAKLAŞIK|MALİYET", "KAT ADEDİ", "KULLANIM|AMACI", "SÜRE"),
                  (legal.get("class") or "", "B/A", f"{unit:,.0f}" if unit else "", f"{gross:.2f} m2", f"{unit * gross:,.2f}" if unit else "", storeys,
                   upper(str(legal.get("use") or "KONUT")), legal.get("duration") or "")], (1.7, 3.4, 5.3, 7.4, 9.7, 11.4, 13.6, W), 1.0, 0.23)
    t.rect((0, 0, W, 1.7), L)
    t.line((3.0, 0), (3.0, 1.7), L)
    t.line((10.5, 0), (10.5, 1.7), L)
    t.text((1.5, 0.85), "ÖLÇEK", 0.30, L)
    t.text((6.75, 1.2), f"VAZİYET 1/{scale}" if b.site or whole else "TABLOLAR", 0.28, L)
    t.text((6.75, 0.5), "MİMARİ PROJE 1/100", 0.28, L)
    t.text((12.75, 0.85), "MO1", 0.75, L)
    if b.site or whole:
        parcel = whole["parcel"] if whole else abs(ad.area2(b.site["boundary"])) / 2
        rows = [("TOPLAM ARSA ALANI", f"{parcel:.2f} M2")]
        road = float(legal.get("road_area") or 0)
        if road:
            rows += [("YOL ALANI", f"{road:.2f} M2"), ("KALAN ARAZİ ALANI", f"{parcel - road:.2f} M2")]
        green = legal.get("green_percent")
        if green:
            rows += [(f"% {float(green):g} YEŞİL ALAN", f"{(parcel - road) * float(green) / 100:.2f} M2")]
        rows += [("TABAN ALANI", f"{foot:.2f} M2"), ("TOPLAM İNŞAAT ALANI", f"{gross:.2f} M2")]
        table(min(y - 0.3, 1.9 + 0.55 * len(rows)), rows, (8.5, W), 0.55, 0.25)


# ── pictures and paper ───────────────────────────────────────────────────────
def _font(px, serif=False):
    from PIL import ImageFont
    names = ("times.ttf", "C:/Windows/Fonts/times.ttf", "LiberationSerif-Regular.ttf", "DejaVuSerif.ttf") if serif else ()
    for name in names:
        try:
            return ImageFont.truetype(name, max(6, int(px)))
        except OSError:
            continue
    return ad._font(px)


def render(d, px=60.0, margin=40, pen=1.0):
    """White paper; every layer in its own ink and pen. px = pixels to a metre of the building."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = d.bounds()
    img = Image.new("RGB", (max(200, int((x1 - x0) * px) + 2 * margin), max(200, int((y1 - y0) * px) + 2 * margin)), (255, 255, 255))
    g = ImageDraw.Draw(img)
    P = lambda p: (margin + (p[0] - x0) * px, margin + (y1 - p[1]) * px)
    ink, wide = {}, {}
    for name, (_c, weight, rgb) in st.LAYERS.items():
        ink[name], wide[name] = rgb, max(1, round((25 if weight < 0 else weight) / 100 * pen))
    fonts = {}
    late = []
    for kind, _layer, data in d.items:                                 # a shaded view lies under its own lines
        if kind == "image":
            (ax, ay), w, h, shot = data
            img.paste(shot.resize((max(1, int(w * px)), max(1, int(h * px))), Image.LANCZOS), tuple(int(v) for v in P((ax, ay + h))))
    for kind, layer, data in d.items:                                  # hatches lie under everything
        if kind == "hatch":
            for p, q in ao.hatch_lines(*data):
                g.line([P(p), P(q)], fill=ink.get(layer, (120, 120, 120)), width=1)
    rest = ao.Drawing("")
    rest.items = [i for i in d.items if i[0] not in ("hatch", "image")]
    fancy = {id(i[2]): True for i in rest.items if i[0] == "text" and len(i[2]) > 5 and i[2][5] != "Standard"}
    for item in rest.items:
        one = ao.Drawing("")
        one.items = [item]
        black = item[0] == "dim" and item[2][4] == "DIS ÖLCU"
        for kind, layer, data in ao.flat_items(one):
            c, w = (20, 20, 20) if black else ink.get(layer, (0, 0, 0)), wide.get(layer, 1)
            if kind == "line":
                g.line([P(data[0]), P(data[1])], fill=c, width=w)
            elif kind == "poly":
                pts, closed, fill, _w = data
                q = [P(p) for p in pts]
                if fill and len(q) > 2:
                    g.polygon(q, fill=c)
                g.line(q + q[:1] if closed else q, fill=c, width=w)
            elif kind == "arc":
                (cx, cy), r, a0, a1 = data
                g.arc([P((cx - r, cy + r)), P((cx + r, cy - r))], -a1, -a0, fill=c, width=w)
            elif kind == "circle":
                (cx, cy), r, fill = data
                g.ellipse([P((cx - r, cy + r)), P((cx + r, cy - r))], outline=c, fill=c if fill else None, width=w)
            elif kind == "text":
                late.append((data, c, id(item[2]) in fancy))
    for (p, s, h, align, rot), c, serif in late:                       # letters last, so no line runs over them
        size = max(6, int(h * px * 1.38))
        f = fonts.setdefault((size, serif), None) or _font(size, serif)
        fonts[size, serif] = f
        x, y = P(p)
        anchor = {"left": "lm", "center": "mm", "right": "rm"}[align]
        if abs(rot) < 0.5:
            g.text((x, y), s, font=f, fill=c, anchor=anchor)
            continue
        tw, th = int(g.textlength(s, font=f)) + 4, int(size * 1.5) + 4
        tile = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(tile).text((tw / 2, th / 2), s, font=f, fill=255, anchor="mm")
        tile = tile.rotate(rot, expand=True, resample=Image.BICUBIC)
        img.paste(c, (int(x - tile.width / 2), int(y - tile.height / 2)), tile)
    return img


def write_png(d, path: Path, px: float = 100.0) -> Path:
    x0, y0, x1, y1 = d.bounds()
    px = min(px, 4200 / max(x1 - x0, y1 - y0, 1))
    render(d, px, pen=px / 20).save(path)
    return Path(path)


DPI = 254                                             # 100 dots to a centimetre of paper


def write_pdf(pages, path: Path, info: dict | None = None) -> Path:
    """Each sheet on paper of its own size: at 1/100 a centimetre on the ruler is a metre of the building."""
    path = Path(path)
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    for k, s in enumerate(pages):
        img = render(s.drawing, 100 * 100 / s.scale, margin=0, pen=DPI / 25.4)
        img.save(part, "PDF", resolution=DPI, append=k > 0)        # one sheet in memory at a time
        img.close()
    part.replace(path)
    return path


# ── AutoCAD ──────────────────────────────────────────────────────────────────
class _Dxf:
    """AutoCAD 2000 text format, written by hand (no library): handles, tables, a block for every dimension."""

    def __init__(self):
        self.n = 0x100
        self.blocks, self.records, self.body = [], [], []
        self.dims = 0

    def handle(self):
        self.n += 1
        return f"{self.n:X}"

    @staticmethod
    def g(*pairs):
        return "".join(f"{code}\n{round(v, 5) if isinstance(v, float) else v}\n" for code, v in pairs)

    def ent(self, kind, layer, sub, *pairs, owner="1F", extra=()):
        return self.g((0, kind), (5, self.handle()), (330, owner), (100, "AcDbEntity"), (8, layer), *extra, (100, sub), *pairs)

    def line(self, layer, a, b, owner="1F", lt=None):
        extra = ((6, lt),) if lt else ()
        return self.ent("LINE", layer, "AcDbLine", (10, a[0]), (20, a[1]), (30, 0.0), (11, b[0]), (21, b[1]), (31, 0.0), owner=owner, extra=extra)

    def text(self, layer, p, s, h, align="center", rot=0.0, font="Standard", owner="1F"):
        j = {"left": 0, "center": 1, "right": 2}[align]
        s = str(s).replace("\n", " ")
        return self.ent("TEXT", layer, "AcDbText", (10, p[0]), (20, p[1]), (30, 0.0), (40, h), (1, s), (50, float(rot)), (7, font), (72, j),
                        (11, p[0]), (21, p[1]), (31, 0.0), (100, "AcDbText"), (73, 2), owner=owner)

    def hatch(self, layer, pts, pattern=None, scale=1.0):
        rows = [(10, 0.0), (20, 0.0), (30, 0.0), (210, 0.0), (220, 0.0), (230, 1.0), (2, pattern or "SOLID"), (70, 0 if pattern else 1), (71, 0),
                (91, 1), (92, 3), (72, 0), (73, 1), (93, len(pts))]
        for x, y in pts:
            rows += [(10, x), (20, y)]
        rows += [(97, 0), (75, 0), (76, 1)]
        if pattern:
            lines = ao.PATTERN[pattern]
            rows += [(52, 0.0), (41, float(scale)), (77, 0), (78, len(lines))]
            for ang, base, off, dash in lines:
                r = math.radians(ang)
                rows += [(53, ang), (43, base[0] * scale), (44, base[1] * scale), (45, -math.sin(r) * off[1] * scale), (46, math.cos(r) * off[1] * scale), (79, len(dash))]
                rows += [(49, v * scale) for v in dash]
        cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        rows += [(98, 1), (10, cx), (20, cy)]
        return self.ent("HATCH", layer, "AcDbHatch", *rows)

    def poly(self, layer, pts, closed):
        rows = [(90, len(pts)), (70, 1 if closed else 0), (43, 0.0)]
        for x, y in pts:
            rows += [(10, x), (20, y)]
        return self.ent("LWPOLYLINE", layer, "AcDbPolyline", *rows)

    def circle(self, layer, c, r, owner="1F"):
        return self.ent("CIRCLE", layer, "AcDbCircle", (10, c[0]), (20, c[1]), (30, 0.0), (40, r), owner=owner)

    def arc(self, layer, c, r, a0, a1):
        return self.ent("ARC", layer, "AcDbCircle", (10, c[0]), (20, c[1]), (30, 0.0), (40, r), (100, "AcDbArc"), (50, a0 % 360), (51, a1 % 360))

    def block(self, name, make, flag=0):
        rec = self.handle()
        self.records.append((name, rec))
        body = self.g((0, "BLOCK"), (5, self.handle()), (330, rec), (100, "AcDbEntity"), (8, "0"), (100, "AcDbBlockBegin"), (2, name), (70, flag),
                      (10, 0.0), (20, 0.0), (30, 0.0), (3, name), (1, ""))
        body += make(rec)
        body += self.g((0, "ENDBLK"), (5, self.handle()), (330, rec), (100, "AcDbEntity"), (8, "0"), (100, "AcDbBlockEnd"))
        self.blocks.append(body)
        return rec

    def dim(self, layer, data, P):
        a, b, at, flat, style = data
        parts = ao.dim_parts(data)
        self.dims += 1
        name = f"*D{self.dims}"

        def make(rec):
            out = ""
            for kind, v in parts:
                if kind == "line":
                    out += self.line("0", P(v[0]), P(v[1]), owner=rec)
                elif kind == "dot":
                    (x, y), r = P(v[0]), v[1] * 100
                    out += self.g((0, "LWPOLYLINE"), (5, self.handle()), (330, rec), (100, "AcDbEntity"), (8, "0"), (100, "AcDbPolyline"), (90, 2), (70, 1), (43, r),
                                  (10, x - r / 2), (20, y), (42, 1.0), (10, x + r / 2), (20, y), (42, 1.0))
                else:
                    out += self.text("0", P(v[0]), v[1], v[2] * 100, "center", v[3], owner=rec)
            return out
        self.block(name, make, 1)
        mid = P(next(v[0] for k, v in parts if k == "text"))
        p1, p2 = P(a), P(b)
        on = P((b[0], at) if flat else (at, b[1]))
        size = abs(p2[0] - p1[0]) if flat else abs(p2[1] - p1[1])
        return self.g((0, "DIMENSION"), (5, self.handle()), (330, "1F"), (100, "AcDbEntity"), (8, layer), (100, "AcDbDimension"), (2, name),
                      (10, on[0]), (20, on[1]), (30, 0.0), (11, mid[0]), (21, mid[1]), (31, 0.0), (70, 32), (71, 5), (42, size), (3, style),
                      (100, "AcDbAlignedDimension"), (13, p1[0]), (23, p1[1]), (33, 0.0), (14, p2[0]), (24, p2[1]), (34, 0.0), (50, 0.0 if flat else 90.0),
                      (100, "AcDbRotatedDimension"))

    def add(self, d, ox, oy):
        P = lambda p: ((p[0] + ox) * 100, (p[1] + oy) * 100)
        for kind, layer, v in d.items:
            if kind == "line":
                self.body.append(self.line(layer, P(v[0]), P(v[1])))
            elif kind == "ltline":
                self.body.append(self.line(layer, P(v[0]), P(v[1]), lt=v[2]))
            elif kind == "poly":
                pts, closed, fill, _w = v
                pts = [P(p) for p in pts]
                if fill and len(pts) > 2:
                    self.body.append(self.hatch(layer, pts))
                if len(pts) > 1:
                    self.body.append(self.poly(layer, pts, closed))
            elif kind == "hatch":
                self.body.append(self.hatch(layer, [P(p) for p in v[0]], v[1], v[2]))
            elif kind == "arc":
                self.body.append(self.arc(layer, P(v[0]), v[1] * 100, v[2], v[3]))
            elif kind == "circle":
                self.body.append(self.circle(layer, P(v[0]), v[1] * 100))
            elif kind == "text":
                self.body.append(self.text(layer, P(v[0]), v[1], v[2] * 100, v[3], v[4], v[5] if len(v) > 5 else "Standard"))
            elif kind == "dim":
                self.body.append(self.dim(layer, v, P))

    def file(self, box):
        g = self.g
        x0, y0, x1, y1 = box
        dot = self.block("_Dot", lambda rec: g((0, "LWPOLYLINE"), (5, self.handle()), (330, rec), (100, "AcDbEntity"), (8, "0"), (100, "AcDbPolyline"), (90, 2), (70, 1), (43, 0.5),
                                               (10, -0.25), (20, 0.0), (42, 1.0), (10, 0.25), (20, 0.0), (42, 1.0)) + self.line("0", (-0.5, 0.0), (-1.0, 0.0), owner=rec))
        tick = self.block("_Oblique", lambda rec: self.line("0", (-0.5, -0.5), (0.5, 0.5), owner=rec))

        def table(name, handle, rows):
            return g((0, "TABLE"), (2, name), (5, handle), (330, 0), (100, "AcDbSymbolTable"), (70, len(rows))) + "".join(rows) + g((0, "ENDTAB"))

        def record(kind, handle, owner, sub, *pairs, code=5):
            return g((0, kind), (code, handle), (330, owner), (100, "AcDbSymbolTableRecord"), (100, sub), *pairs)
        ltypes = [record("LTYPE", h, "5", "AcDbLinetypeTableRecord", (2, n), (70, 0), (3, ""), (72, 65), (73, 0), (40, 0.0))
                  for n, h in (("ByBlock", "14"), ("ByLayer", "15"), ("Continuous", "16"))]
        for name, dash in ao.LINETYPE.items():
            ltypes.append(record("LTYPE", self.handle(), "5", "AcDbLinetypeTableRecord", (2, name), (70, 0), (3, ""), (72, 65), (73, len(dash)), (40, float(sum(map(abs, dash)))),
                                 *[q for v in dash for q in ((49, float(v)), (74, 0))]))
        layers = [record("LAYER", "10", "2", "AcDbLayerTableRecord", (2, "0"), (70, 0), (62, 7), (6, "Continuous"), (370, -3), (390, "F"))]
        for name, (color, weight, _ink) in st.LAYERS.items():
            layers.append(record("LAYER", self.handle(), "2", "AcDbLayerTableRecord", (2, name), (70, 0), (62, color), (6, "Continuous"), (370, weight), (390, "F")))
        arial = "11"
        styles = [record("STYLE", arial, "3", "AcDbTextStyleTableRecord", (2, "Standard"), (70, 0), (40, 0.0), (41, 1.0), (50, 0.0), (71, 0), (42, 12.5), (3, "arial.ttf"), (4, "")),
                  record("STYLE", self.handle(), "3", "AcDbTextStyleTableRecord", (2, "style1"), (70, 0), (40, 0.0), (41, 1.0), (50, 0.0), (71, 0), (42, 10.0), (3, "times.ttf"), (4, ""))]
        dimstyles = []
        for name, (h, mark, past, gap, shape) in st.DIMS.items():
            dimstyles.append(record("DIMSTYLE", self.handle(), "A", "AcDbDimStyleTableRecord", (2, name), (70, 0), (41, mark * 100), (42, gap * 100), (44, past * 100), (73, 0), (74, 0), (77, 1), (78, 8),
                                    (140, h * 100), (147, 0.625), (176, 42 if shape == "dot" else 0), (177, 42 if shape == "dot" else 0), (178, 256 if shape == "dot" else 0), (271, 1), (278, 46),
                                    (340, arial), (341, dot if shape == "dot" else tick), (342, dot if shape == "dot" else tick), code=105))
        tables = [
            table("VPORT", "8", [record("VPORT", "94", "8", "AcDbViewportTableRecord", (2, "*Active"), (70, 0), (10, 0.0), (20, 0.0), (11, 1.0), (21, 1.0), (12, (x0 + x1) * 50), (22, (y0 + y1) * 50),
                                        (13, 0.0), (23, 0.0), (14, 10.0), (24, 10.0), (15, 10.0), (25, 10.0), (16, 0.0), (26, 0.0), (36, 1.0), (17, 0.0), (27, 0.0), (37, 0.0),
                                        (40, (y1 - y0) * 105), (41, 1.8), (42, 50.0), (43, 0.0), (44, 0.0), (50, 0.0), (51, 0.0), (71, 0), (72, 100), (73, 1), (74, 3), (75, 0), (76, 0), (77, 0), (78, 0))]),
            table("LTYPE", "5", ltypes), table("LAYER", "2", layers), table("STYLE", "3", styles), table("VIEW", "6", []), table("UCS", "7", []),
            table("APPID", "9", [record("APPID", "12", "9", "AcDbRegAppTableRecord", (2, "ACAD"), (70, 0))]),
            g((0, "TABLE"), (2, "DIMSTYLE"), (5, "A"), (330, 0), (100, "AcDbSymbolTable"), (70, len(dimstyles)), (100, "AcDbDimStyleTable")) + "".join(dimstyles) + g((0, "ENDTAB")),
            table("BLOCK_RECORD", "1", [record("BLOCK_RECORD", h, "1", "AcDbBlockTableRecord", (2, n)) for n, h in [("*Model_Space", "1F"), ("*Paper_Space", "1B"), *self.records]])]
        space = "".join(g((0, "BLOCK"), (5, h1), (330, rec), (100, "AcDbEntity"), *([(67, 1)] if paper else []), (8, "0"), (100, "AcDbBlockBegin"), (2, name), (70, 0), (10, 0.0), (20, 0.0), (30, 0.0), (3, name), (1, ""))
                        + g((0, "ENDBLK"), (5, h2), (330, rec), (100, "AcDbEntity"), *([(67, 1)] if paper else []), (8, "0"), (100, "AcDbBlockEnd"))
                        for name, rec, h1, h2, paper in (("*Model_Space", "1F", "20", "21", False), ("*Paper_Space", "1B", "1C", "1D", True)))
        objects = (g((0, "DICTIONARY"), (5, "C"), (330, 0), (100, "AcDbDictionary"), (281, 1), (3, "ACAD_GROUP"), (350, "D"), (3, "ACAD_PLOTSTYLENAME"), (350, "E"))
                   + g((0, "DICTIONARY"), (5, "D"), (330, "C"), (100, "AcDbDictionary"), (281, 1))
                   + g((0, "ACDBDICTIONARYWDFLT"), (5, "E"), (330, "C"), (100, "AcDbDictionary"), (281, 1), (3, "Normal"), (350, "F"), (100, "AcDbDictionaryWithDefault"), (340, "F"))
                   + g((0, "ACDBPLACEHOLDER"), (5, "F"), (330, "E")))
        head = g((0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1015"), (9, "$DWGCODEPAGE"), (3, "ANSI_1254"), (9, "$INSBASE"), (10, 0.0), (20, 0.0), (30, 0.0),
                 (9, "$EXTMIN"), (10, x0 * 100), (20, y0 * 100), (30, 0.0), (9, "$EXTMAX"), (10, x1 * 100), (20, y1 * 100), (30, 0.0),
                 (9, "$LTSCALE"), (40, 1.0), (9, "$TEXTSTYLE"), (7, "Standard"), (9, "$CLAYER"), (8, "0"), (9, "$DIMSTYLE"), (2, "ICOLCU"),
                 (9, "$LUNITS"), (70, 2), (9, "$LUPREC"), (70, 2), (9, "$HANDSEED"), (5, f"{self.n + 0x100:X}"), (9, "$INSUNITS"), (70, 5), (9, "$MEASUREMENT"), (70, 1), (0, "ENDSEC"))
        return "".join([head, g((0, "SECTION"), (2, "CLASSES"), *[q for name, cls in (("ACDBDICTIONARYWDFLT", "AcDbDictionaryWithDefault"), ("ACDBPLACEHOLDER", "AcDbPlaceHolder"))
                                                       for q in ((0, "CLASS"), (1, name), (2, cls), (3, "ObjectDBX Classes"), (90, 0), (280, 0), (281, 0))], (0, "ENDSEC")), g((0, "SECTION"), (2, "TABLES")), *tables, g((0, "ENDSEC")),
                        g((0, "SECTION"), (2, "BLOCKS")), space, *self.blocks, g((0, "ENDSEC")),
                        g((0, "SECTION"), (2, "ENTITIES")), *self.body, g((0, "ENDSEC")), g((0, "SECTION"), (2, "OBJECTS")), objects, g((0, "ENDSEC")), g((0, "EOF"))])


def write_dxf(pages, path: Path) -> Path:
    """Every sheet side by side in model space, five to a row, as the office keeps them."""
    path = Path(path)
    out = _Dxf()
    x = y = row = 0.0
    box = [0.0, 0.0, 1.0, 1.0]
    for k, s in enumerate(pages):
        w, h = (s.drawing.bounds()[i] for i in (2, 3))
        if k and k % 5 == 0:
            x, y, row = 0.0, y - row - 4.0, 0.0
        out.add(s.drawing, x, y - h)
        box = [min(box[0], x), min(box[1], y - h), max(box[2], x + w), max(box[3], y)]
        x += w + 4.0
        row = max(row, h)
    path.write_bytes(ad._ansi(out.file(box)))
    return path
