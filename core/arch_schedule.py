"""What a drawn building is made of, counted from the plan itself: the room list with its surfaces, the door and window lists by type, and the
quantities (walls, plaster, paint, floors, slab, roof) as an Excel whose totals are formulas.

Everything comes from the same walls and openings the sheets are drawn from (plugins/_arch_layout.py), so the list and the drawing agree.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

WET = re.compile(r"banyo|wc|tuvalet|duş|dus|lavabo|mutfak|çamaşır|camasir|hamam|teras|balkon", re.I)
LEAF = {"swing": "açılır, tek kanat", "double": "açılır, çift kanat", "slide": "sürgülü", "none": "kapısız geçiş"}
BRICKS = 34            # 19 × 13,5 cm face with joints, for one square metre


def _net_rect(room, b, level: int):
    """The room inside its walls, as net_area measures it."""
    from plugins._arch_layout import _intersect, inset, scan
    x0, y0, x1, y1 = (float(v) for v in room["rect"])
    (x0, x1), (y0, y1) = sorted((x0, x1)), sorted((y0, y1))
    inner, h = inset(b.polys[min(level, len(b.polys) - 1)], b.t), b.ti / 2

    def goes_on(v, flat):
        return bool(_intersect(scan(inner, v - 0.31, flat), scan(inner, v + 0.31, flat)))
    return (x0 + (h if goes_on(x0, False) else 0), y0 + (h if goes_on(y0, True) else 0), x1 - (h if goes_on(x1, False) else 0), y1 - (h if goes_on(y1, True) else 0))


def read(plan: dict) -> dict:
    from core import arch_drawings as ad
    from plugins._arch_layout import Building, area2
    b = Building(dict(plan))
    rooms, kinds, walls = [], {}, {"out": 0.0, "in": 0.0, "out_m3": 0.0, "in_m3": 0.0, "facade": 0.0}
    whole = b
    for b, f in whole.all_levels():
        mine, _label = [], b.label
        for r in f.rooms:
            if ad.SHAFT.search(str(r.get("name") or "")):
                continue
            x0, y0, x1, y1 = _net_rect(r, b, f.level)
            area = ad.net_area(r, b, f.level)
            mine.append({"floor": _label(f.level), "name": str(r.get("name") or "Oda"), "area": area, "perimeter": 2 * (x1 - x0 + y1 - y0), "openings": 0.0, "skirting_off": 0.0, "height": b.wall_h,
                         "clipped": area < (x1 - x0) * (y1 - y0) * .98, "box": (x0, y0, x1, y1), "wet": bool(WET.search(str(r.get("name") or "")))})
        for w in f.walls:
            holes = 0.0
            for o in w.openings:
                holes += o.width * o.height
                if o.leaf != "none":
                    door = o.kind != "window"
                    key = ("K" if door else "P", o.kind, round(o.width, 2), round(o.height, 2), round(o.bottom, 2), o.leaf if o.kind == "door" else "")
                    row = kinds.setdefault(key, {"count": 0, "where": {}})
                    row["count"] += 1
                    row["where"][_label(f.level)] = row["where"].get(_label(f.level), 0) + 1
                for off in (w.t / 2 + .15, -w.t / 2 - .15):
                    x, y = w.point(o.u, off)
                    room = next((r for r in mine if r["box"][0] - .1 <= x <= r["box"][2] + .1 and r["box"][1] - .1 <= y <= r["box"][3] + .1), None)
                    if room:
                        room["openings"] += o.width * o.height
                        room["skirting_off"] += o.width if o.bottom < .1 else 0.0
            net = max(0.0, w.length * b.wall_h - holes)
            side = "out" if w.side else "in"
            walls[side] += net
            walls[side + "_m3"] += net * w.t
            walls["facade"] += max(0.0, (w.length + w.t) * b.fh - holes) if w.side and not b.below else 0.0
        rooms += mine
    b = whole
    for r in rooms:
        r["walls"] = max(0.0, r["perimeter"] * r["height"] - r["openings"])
        r["skirting"] = 0.0 if r["wet"] else max(0.0, r["perimeter"] - r["skirting_off"])
    openings = []
    for prefix in ("K", "P"):
        rows = sorted(((k, v) for k, v in kinds.items() if k[0] == prefix), key=lambda t: (t[0][1] != "entrance", t[0][1], -t[1]["count"], t[0][2:5]))
        for i, ((_p, kind, wide, high, sill, leaf), v) in enumerate(rows, 1):
            name = {"entrance": "Giriş kapısı", "balcony": "Teras / balkon kapısı", "garage": "Garaj kapısı", "door": "İç kapı", "window": "Pencere"}.get(kind, kind)
            openings.append({"code": f"{prefix}{i}", "name": name, "width": wide, "height": high, "sill": sill, "leaf": LEAF.get(leaf, ""), "count": v["count"], "where": ", ".join(f"{f}: {n}" for f, n in v["where"].items())})
    gross = sum(bb.gross(f.level) for bb, f in b.all_levels())
    top = abs(area2(b.eave)) / 2
    return {"name": b.name, "rooms": rooms, "openings": openings, "walls": walls, "gross": gross, "slab": gross * b.ts, "roof": top / (math.cos(math.radians(b.pitch)) if b.roof_type != "flat" else 1), "flat": b.roof_type == "flat",
            "t": b.t, "ti": b.ti, "ts": b.ts}


def told(s: dict) -> str:
    from core.survey import tr
    doors, windows = ([o for o in s["openings"] if o["code"][0] == k] for k in "KP")
    lines = [f"{s['name']}: {len(s['rooms'])} mahal, net {tr(sum(r['area'] for r in s['rooms']))} m²; {sum(o['count'] for o in doors)} kapı ({len(doors)} tip), {sum(o['count'] for o in windows)} pencere ({len(windows)} tip).",
             "Kapı ve pencereler: " + "; ".join(f"{o['code']} {o['name']} {o['width'] * 100:.0f}×{o['height'] * 100:.0f} — {o['count']} adet" for o in s["openings"]) + ".",
             f"Dış duvar {tr(s['walls']['out'])} m², iç duvar {tr(s['walls']['in'])} m² (boşluklar düşüldü); iç sıva ve boya {tr(sum(r['walls'] + r['area'] for r in s['rooms']))} m²; dış cephe {tr(s['walls']['facade'])} m²; "
             f"döşeme betonu {tr(s['slab'])} m³; çatı {tr(s['roof'])} m²."]
    if any(r["clipped"] for r in s["rooms"]):
        lines.append("Eğri ya da kırık köşeli mahallerde çevre yaklaşıktır.")
    return "\n".join(lines)


def write_xlsx(s: dict, folder: Path, version: int = 1) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from core.office_text import printable
    from core.office_text import sheet as finish
    from core.survey import _free
    book = Workbook()

    def put(ws, rows, first, formats, widths, total=()):
        ws.append(first)
        for row in printable(rows):
            ws.append(row)
        last = len(rows) + 1
        for col in range(1, len(first) + 1):
            for row in range(2, last + 1):
                c = ws.cell(row, col)
                if isinstance(c.value, str) and not c.value.startswith("=") or col in (1, 2):
                    c.data_type = "s" if isinstance(c.value, str) else c.data_type
                if formats.get(col):
                    c.number_format = formats[col]
        if total and rows:
            ws.append([("Toplam" if col == 1 else f"=SUM({chr(64 + col)}2:{chr(64 + col)}{last})" if col in total else None) for col in range(1, len(first) + 1)])
            for c in ws[last + 1]:
                c.font = Font(bold=True)
                c.number_format = formats.get(c.column) or "General"
        finish(ws, widths)
        return last
    a = book.active
    a.title = "Mahal listesi"
    rooms = [[r["floor"], r["name"], round(r["area"], 2), round(r["perimeter"], 2), round(r["height"], 2), round(r["openings"], 2), f"=MAX(0,D{i}*E{i}-F{i})", f"=C{i}", round(r["skirting"], 2), "Seramik" if r["wet"] else "Parke / karo"]
             for i, r in enumerate(s["rooms"], 2)]
    n = put(a, rooms, ["Kat", "Mahal", "Alan (m²)", "Çevre (m)", "Yükseklik (m)", "Boşluk (m²)", "Duvar yüzeyi (m²)", "Tavan (m²)", "Süpürgelik (m)", "Döşeme (öneri)"], dict.fromkeys(range(3, 10), "0.00"),
            [13, 24, 11, 11, 13, 12, 17, 12, 15, 18], (3, 6, 7, 8, 9))
    k = book.create_sheet("Kapı ve pencere")
    put(k, [[o["code"], o["name"], round(o["width"] * 100), round(o["height"] * 100), round(o["sill"] * 100), o["leaf"], o["count"], f"=C{i}*D{i}*G{i}/10000", o["where"]] for i, o in enumerate(s["openings"], 2)],
        ["Poz", "Tür", "En (cm)", "Boy (cm)", "Parapet (cm)", "Açılış", "Adet", "Toplam (m²)", "Nerede"], {8: "0.00"}, [8, 18, 10, 10, 13, 22, 8, 13, 34], (7, 8))
    m = book.create_sheet("Metraj")
    total, w, first = n + 1, s["walls"], f"'{a.title}'!"
    wet = round(sum(r["area"] for r in s["rooms"] if r["wet"]), 2)
    rows = [["Dış duvar", "m²", round(w["out"], 2), f"{s['t'] * 100:.0f} cm, boşluklar düşülmüş"], ["İç duvar", "m²", round(w["in"], 2), f"{s['ti'] * 100:.0f} cm, boşluklar düşülmüş"],
            ["Tuğla (19 × 13,5 yüz)", "adet", f"=ROUNDUP((C2+C3)*{BRICKS}*1.05,0)", f"m²'ye {BRICKS} adet, %5 zayiat; ürüne göre değiştir"], ["İç sıva ve boya: duvar", "m²", f"={first}G{total}", ""], ["İç sıva ve boya: tavan", "m²", f"={first}H{total}", ""],
            ["Dış sıva / mantolama / boya", "m²", round(w["facade"], 2), "kat döşemesi alnı dahil"], ["Islak hacim zemini (seramik)", "m²", wet, "duvar seramiği ayrıca"], ["Kuru hacim zemini", "m²", f"={first}C{total}-C8", ""], ["Süpürgelik", "m", f"={first}I{total}", "kuru hacimler, kapı boşlukları düşülmüş"],
            ["Döşeme betonu", "m³", round(s["slab"], 2), f"{s['ts'] * 100:.0f} cm; kiriş, kolon ve temel yok"], ["Çatı yüzeyi" if not s["flat"] else "Teras çatı", "m²", round(s["roof"], 2), "saçak dahil, eğim hesaplanmış" if not s["flat"] else "yalıtım dönüşü yok"]]
    put(m, rows, ["Kalem", "Birim", "Miktar", "Not"], {3: "#,##0.00"}, [32, 9, 14, 48])
    m.append([])
    m.append(["Çizimden sayılmış ön metrajdır; ihale ve hakediş için uygulama projesinden yeniden hesapla."])
    path = _free(folder, f"Cizelgeler_v{version}", ".xlsx")
    book.save(path)
    return path
