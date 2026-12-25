"""The user's work programmes ("villa kaba inşaat"): the tasks as they were said, kept on this computer; the days are reckoned anew each time (core/workdays.py)."""
from __future__ import annotations

import threading
from datetime import date, timedelta
from pathlib import Path

from core import workdays as wd

MOST = 40
_lock = threading.RLock()


def _path() -> Path:
    from core.identity import data_home
    return data_home() / "is_programlari.json"


def load() -> dict[str, dict]:
    from core import statefile
    must = statefile.Must
    data = statefile.read(_path(), {}, {"plans": [{"name": must(""), "start": must(""), "week": 6, "land": "tr",
                                                   "tasks": [{"name": must(""), "days": must(1), "after": [""], "wait": 0, "start": "", "done": False}]}]})
    out = {}
    for p in data["plans"]:
        try:
            date.fromisoformat(p["start"])
            out[p["name"]] = {**p, "tasks": wd.tidy([{**t, "after": [a for a in t["after"] if a], "start": t["start"] or p["start"]} for t in p["tasks"]]), "week": p["week"] if p["week"] in (5, 6, 7) else 6,
                              "land": p["land"] if p["land"] in wd.LANDS else "tr"}
        except ValueError:
            continue
    return out


def save(plans: dict[str, dict]) -> None:
    from core import statefile
    if len(plans) > MOST:
        raise wd.PlanError(f"en çok {MOST} iş programı")
    if not statefile.write(_path(), {"plans": list(plans.values())}):
        raise OSError("iş programı yazılamadı")


def days_of(plan: dict) -> list[dict]:
    return wd.programme(plan["tasks"], date.fromisoformat(plan["start"]), plan["land"], plan["week"])


def write_xlsx(plan: dict, folder: Path) -> Path:
    """A bar chart of cells: a column a day (a week when it is long), grey on days off, red where a delay moves the end."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from core.deadlines import MONTHS
    from core.office_text import printable
    from core.survey import _free
    rows = printable(days_of(plan))
    first, last = min(r["begin"] for r in rows), max(r["end"] for r in rows)
    step = 1 if (last - first).days < 190 else 7
    first -= timedelta(days=first.weekday() if step == 7 else 0)
    cols = [first + timedelta(days=i * step) for i in range((last - first).days // step + 1)]
    book = Workbook()
    ws = book.active
    ws.title = "İş programı"
    fill = {k: PatternFill("solid", fgColor=c) for k, c in (("off", "E3E6EA"), ("critical", "E4572E"), ("usual", "3B82C4"), ("done", "6BAF6B"), ("head", "D6F3FF"))}
    head = ["İş", "Gün", "Başlangıç", "Bitiş", "Pay (iş günü)", "Önce bitmesi gereken"]
    fixed = len(head)
    ws.append([printable(plan["name"]), None, None, None, None, None, *(f"{MONTHS[d.month - 1]} {d.year}" if i == 0 or d.month != cols[i - 1].month else None for i, d in enumerate(cols))])
    ws.append([*head, *(d.day for d in cols)])
    for r in rows:
        ws.append([r["name"], r["days"], r["begin"], r["end"], r["slack"], ", ".join(r["after"]), *([None] * len(cols))])
        n = ws.max_row
        for c in (1, 6):
            ws.cell(n, c).data_type = "s"
        for c in (3, 4):
            ws.cell(n, c).number_format = "DD.MM.YYYY"
        kind = "done" if r["done"] else "critical" if r["critical"] else "usual"
        for i, d in enumerate(cols):
            week = [d + timedelta(days=k) for k in range(step)]
            free = [x for x in week if wd.off(x, plan["land"], plan["week"])]
            if any(r["begin"] <= x <= r["end"] and x not in free for x in week):
                ws.cell(n, fixed + 1 + i).fill = fill[kind]
            elif len(free) == step:
                ws.cell(n, fixed + 1 + i).fill = fill["off"]
    for c in range(1, fixed + len(cols) + 1):
        ws.cell(2, c).font, ws.cell(2, c).fill = Font(bold=True, size=8 if c > fixed else 11), fill["head"]
        ws.cell(2, c).alignment = Alignment(horizontal="center" if c > fixed else "left")
        ws.column_dimensions[get_column_letter(c)].width = 3.2 if c > fixed else (34, 6, 12, 12, 13, 30)[c - 1]
    ws.cell(1, 1).font = Font(bold=True, size=14)
    for c in range(fixed + 1, fixed + len(cols) + 1):
        ws.cell(1, c).font = Font(bold=True, size=9)
    n = ws.max_row + 2
    for text, key in (("Kırmızı: gecikirse bitiş kayar", "critical"), ("Mavi: payı var", "usual"), ("Yeşil: bitti", "done"), ("Gri: çalışılmayan gün", "off")):
        ws.cell(n, 1, text)
        ws.cell(n, 2).fill = fill[key]
        n += 1
    if note := wd.doubt(first, last):
        ws.cell(n, 1, note)
    ws.freeze_panes = ws.cell(3, 2)
    ws.page_setup.orientation, ws.page_setup.paperSize, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 8, 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    import re
    stem = re.sub(r'[\\/:*?"<>|]+', " ", printable(plan["name"])).strip(" .")[:60] or "İş programı"
    path = _free(folder, stem, ".xlsx")
    book.save(path)
    return path
