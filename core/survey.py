"""
Room measurements ("rölöve"): taken on the phone in the building, worked with on the laptop.

A room is a note "ölçü: <project> / <room>" in the shared memory; its value is "width | length | height | openings | note", in metres
(openings: square metres of doors and windows). From it come floor, wall and skirting quantities, an Excel file, a DXF with the
rooms at true size and a brief for the architect tool. web/plan.js does the same sums; tests/test_survey.py compares them.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

PREFIX = "ölçü: "
COLUMNS = ("Mekân", "En (m)", "Boy (m)", "Yükseklik (m)", "Alan (m²)", "Süpürgelik (m)", "Boşluk (m²)", "Net duvar (m²)", "Hacim (m³)", "Not")


def number(value, low: float, high: float) -> float | None:
    """A length as it is said or typed ("4,20"), within sane limits; None when it is not one."""
    try:
        n = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return round(n, 3) if math.isfinite(n) and low <= n <= high else None


def length(value, low: float, high: float) -> float | None:
    """A length in metres, also when it was given in centimetres: 320 for a room is 3,20 m, for a room is never 320 m."""
    n = number(value, low, high)
    if n is None:
        cm = number(value, high, 100 * high)
        n = number(cm / 100, low, high) if cm and cm >= 100 else None
    return n


def clean(text, size: int) -> str:
    return re.sub(r"\s*[|/]\s*", " ", " ".join(str(text or "").split()))[:size].strip()


def key_for(project: str, room: str) -> str:
    return f"{PREFIX}{clean(project, 50) or 'Rölöve'} / {clean(room, 40)}"


def value_for(width: float, length: float, height: float, openings: float = 0, note: str = "") -> str:
    return " | ".join([*(f"{n:g}" for n in (width, length, height, openings)), clean(note, 120)])


def rooms(memory: dict | None, project: str = "") -> list[dict]:
    """The measured rooms with their quantities, in name order; an entry that cannot be read is left out."""
    out = []
    for key, entry in ((memory or {}).get("notes") or {}).items():
        head, sep, room = str(key)[len(PREFIX):].partition(" / ")
        if not str(key).startswith(PREFIX) or not sep or (project and project.casefold() not in head.casefold()):
            continue
        parts = (str(entry.get("value", "") if isinstance(entry, dict) else entry).split("|", 4) + [""] * 5)[:5]
        w, le, h, gap = number(parts[0], .2, 100), number(parts[1], .2, 100), number(parts[2], 1, 20), number(parts[3], 0, 500)
        if None in (w, le, h, gap):
            continue
        around = 2 * (w + le)
        out.append({"project": head, "room": room, "width": w, "length": le, "height": h, "openings": gap, "note": parts[4].strip(),
                    "area": round(w * le, 2), "around": round(around, 2), "walls": round(max(0.0, around * h - gap), 2),
                    "volume": round(w * le * h, 2)})
    return sorted(out, key=lambda r: (r["project"], r["room"]))


def tr(n: float) -> str:
    return f"{n:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def as_text(rows: list[dict]) -> str:
    lines, project = [], None
    for r in rows:
        if r["project"] != project:
            project = r["project"]
            lines.append(("\n" if lines else "") + project)
        lines.append(f"{r['room']}: {tr(r['width'])} × {tr(r['length'])} m, h {tr(r['height'])} — {tr(r['area'])} m², duvar {tr(r['walls'])} m²"
                     + (f" ({r['note']})" if r["note"] else ""))
    lines.append(f"\nToplam {len(rows)} mekân: {tr(sum(r['area'] for r in rows))} m² alan, {tr(sum(r['walls'] for r in rows))} m² net duvar, "
                 f"{tr(sum(r['around'] for r in rows))} m süpürgelik.")
    return "\n".join(lines)


def brief(rows: list[dict]) -> str:
    """The rooms as a request for architect(action=design): only what was measured, nothing invented."""
    return ("Rölövesi alınmış mevcut mekânlar; iç ölçüler kesin, değiştirme: "
            + "; ".join(f"{r['room']} {tr(r['width'])} × {tr(r['length'])} m, tavan {tr(r['height'])} m" + (f" ({r['note']})" if r["note"] else "") for r in rows)
            + f". Toplam {tr(sum(r['area'] for r in rows))} m². Mekânların birbirine göre yeri ölçülmedi.")


COVER, COATS, TILE_WASTE, SKIRT_WASTE = 10.0, 2, 10.0, 5.0            # m² of one coat from a litre; coats; per cent


def materials(rows: list[dict], cover: float = COVER, coats: int = COATS, waste: float = TILE_WASTE) -> dict:
    """What the measured rooms need: paint for the net walls and the ceilings, floor covering and skirting with waste."""
    area, walls, around = (sum(r[k] for r in rows) for k in ("area", "walls", "around"))
    return {"walls": round(walls, 2), "ceilings": round(area, 2), "wall_paint": math.ceil(walls * coats / cover * 2 - 1e-9) / 2, "ceiling_paint": math.ceil(area * coats / cover * 2 - 1e-9) / 2,
            "floor": math.ceil(area * (1 + waste / 100) * 10 - 1e-6) / 10, "skirting": math.ceil(around * (1 + SKIRT_WASTE / 100) - 1e-6)}


def _free(folder: Path, stem: str, ext: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path, n = folder / f"{stem}{ext}", 2
    while path.exists():
        path, n = folder / f"{stem}-{n}{ext}", n + 1
    return path


def _stem(rows: list[dict]) -> str:
    return "Rolove-" + (re.sub(r"[^\w-]+", "-", rows[0]["project"]).strip("-") or "olculer")


def write_xlsx(rows: list[dict], folder: Path) -> Path:
    """Quantities as formulas, so a corrected measurement corrects the rest."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from core.office_text import printable
    from core.office_text import sheet as finish
    rows = printable(rows)
    book = Workbook()
    sheet = book.active
    sheet.title = "Metraj"
    sheet.append(COLUMNS)
    for i, r in enumerate(rows, 2):
        sheet.append([r["room"], r["width"], r["length"], r["height"], f"=B{i}*C{i}", f"=2*(B{i}+C{i})", r["openings"],
                      f"=MAX(0,F{i}*D{i}-G{i})", f"=E{i}*D{i}", r["note"]])
        for col in (1, 10):                                      # a name that begins with "=" is text, not a formula
            sheet.cell(i, col).data_type = "s"
    last = len(rows) + 1
    sheet.append(["Toplam", None, None, None, *(f"=SUM({c}2:{c}{last})" for c in "EFGHI")])
    for cell in sheet[last + 1]:
        cell.font = Font(bold=True)
    for i in range(1, 11):
        for row in range(2, last + 2):
            if 1 < i < 10:
                sheet.cell(row, i).number_format = "0.00"
    sheet.freeze_panes = "B2"
    finish(sheet, [24 if i in (0, 9) else 15 for i in range(10)])
    path = _free(folder, _stem(rows), ".xlsx")
    book.save(path)
    return path


def write_dxf(rows: list[dict], folder: Path) -> Path:
    """Every room as a closed rectangle at true size (metres), side by side, with its name and area written inside."""
    out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "6", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    plain = str.maketrans({c: f"\\U+{ord(c):04X}" for c in "çğıöşüÇĞİÖŞÜ²×"})        # R12 text is ASCII; AutoCAD reads this form
    x = 0.0
    for r in rows:
        out += ["0", "POLYLINE", "8", "MEKAN", "66", "1", "70", "1", "10", "0", "20", "0", "30", "0"]
        for px, py in ((x, 0), (x + r["width"], 0), (x + r["width"], r["length"]), (x, r["length"])):
            out += ["0", "VERTEX", "8", "MEKAN", "10", f"{px:.3f}", "20", f"{py:.3f}", "30", "0"]
        out += ["0", "SEQEND"]
        size = min(.2, r["width"] / 12)
        for k, text in enumerate((r["room"], f"{tr(r['width'])} × {tr(r['length'])} m = {tr(r['area'])} m²", f"h {tr(r['height'])} m")):
            text = text.translate(plain).encode("ascii", "replace").decode()
            out += ["0", "TEXT", "8", "YAZI", "10", f"{x + size:.3f}", "20", f"{r['length'] / 2 - k * size * 1.6:.3f}", "30", "0", "40", f"{size:.3f}", "1", text]
        x += r["width"] + 1.0
    path = _free(folder, _stem(rows), ".dxf")
    path.write_text("\n".join([*out, "0", "ENDSEC", "0", "EOF", ""]), encoding="ascii")
    return path
