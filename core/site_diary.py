"""
The site diary ("şantiye defteri"): what was said on site, on the phone, becomes a dated page on the laptop.

An entry is a note "şantiye: <YYYY-MM-DD HH:MM:SS>" in the shared memory; its value is "kind | project | text". The phone
(web/plan.js) and the laptop write the same shape. `write_report` turns a stretch of days into a Word file.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.deadlines import parse_day, say_day

PREFIX = "şantiye: "
KINDS = ("iş", "sorun", "karar", "ölçü", "teslimat")
TEXT_MAX = 300


def key_for(when: datetime) -> str:
    return PREFIX + when.strftime("%Y-%m-%d %H:%M:%S")


def value_for(text: str, kind: str = "", project: str = "") -> str:
    clean = lambda s, n: re.sub(r"\s*\|\s*", " / ", " ".join(str(s or "").split()))[:n]  # noqa: E731
    k = clean(kind, 12).lower()
    return f"{k if k in KINDS else 'iş'} | {clean(project, 60)} | {clean(text, TEXT_MAX)}"


def entries(memory: dict | None, project: str = "", since: str = "") -> list[dict]:
    """[{when, kind, project, text}] in time order, for one project and from one day on when given."""
    out = []
    for key, entry in ((memory or {}).get("notes") or {}).items():
        m = re.fullmatch(re.escape(PREFIX) + r"(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)", str(key))
        parts = str(entry.get("value", "") if isinstance(entry, dict) else entry).split(" | ", 2)
        if not m or len(parts) != 3 or parse_day(m[1]) is None:
            continue
        kind, proj, text = parts
        if (project and project.casefold() not in proj.casefold()) or (since and m[1] < since):
            continue
        out.append({"when": f"{m[1]} {m[2]}", "kind": kind, "project": proj.strip(), "text": text})
    return sorted(out, key=lambda e: e["when"])


def weather_of(rows: list[dict], city: str) -> dict[str, str]:
    """{day: "9–17°C, yağmurlu, 6 mm, rüzgâr 38 km/s"} for the days of the diary; {} when the place or the internet is missing. Measured days, not forecasts."""
    from datetime import date
    if not rows or not city:
        return {}
    try:
        from urllib.parse import urlencode

        from core import open_data as od
        first, last, today = parse_day(rows[0]["when"][:10]), parse_day(rows[-1]["when"][:10]), date.today()
        back = (today - first).days
        spot = od.geocode(city) if 0 <= back <= 90 and last <= today else None
        if not spot:
            return {}
        d = od._get("https://api.open-meteo.com/v1/forecast?" + urlencode({"latitude": spot["lat"], "longitude": spot["lon"], "timezone": "auto", "past_days": back, "forecast_days": 1,
                                                                            "daily": "temperature_2m_min,temperature_2m_max,weather_code,precipitation_sum,wind_gusts_10m_max"})).get("daily") or {}
        out = {}
        for i, day in enumerate(d.get("time") or []):
            low, high, code, mm, gust = (d[k][i] for k in ("temperature_2m_min", "temperature_2m_max", "weather_code", "precipitation_sum", "wind_gusts_10m_max"))
            if low is not None and high is not None:
                out[day] = f"{round(low)}–{round(high)}°C, {od.WMO.get(code, 'bilinmiyor')}" + (f", {mm:.1f} mm yağış".replace(".", ",") if mm else "") + (f", rüzgâr hamlesi {round(gust)} km/s" if gust and gust >= 40 else "")
        return out
    except Exception as exc:
        print(f"[Şantiye] hava: {type(exc).__name__}")
        return {}


def as_text(rows: list[dict]) -> str:
    """The diary to read: a heading per day, a line per entry."""
    lines, day = [], ""
    for r in rows:
        if r["when"][:10] != day:
            day = r["when"][:10]
            lines.append(("\n" if lines else "") + say_day(parse_day(day)))
        lines.append(f"{r['when'][11:16]} · {r['kind']}{' · ' + r['project'] if r['project'] else ''}: {r['text']}")
    return "\n".join(lines)


def write_report(rows: list[dict], folder: Path, project: str = "", weather: dict | None = None) -> Path:
    """A Word file: a table per day, problems and decisions gathered at the end."""
    from core.office_text import columns, printable, word
    rows, project = printable(rows), printable(project)
    doc = word()
    title = "Şantiye defteri" + (f" — {project}" if project else "")
    doc.core_properties.title, doc.core_properties.author = title, ""
    doc.add_heading(title, 0)
    first, last = parse_day(rows[0]["when"][:10]), parse_day(rows[-1]["when"][:10])
    doc.add_paragraph(say_day(first) + (f" – {say_day(last)}" if last != first else "") + f" · {len(rows)} kayıt")
    for day in dict.fromkeys(r["when"][:10] for r in rows):
        doc.add_heading(say_day(parse_day(day)), 1)
        if (weather or {}).get(day):
            doc.add_paragraph("Hava: " + weather[day])
        table = doc.add_table(rows=1, cols=4, style="Table Grid")
        for cell, head in zip(table.rows[0].cells, ("Saat", "Tür", "Proje", "Not"), strict=True):
            cell.paragraphs[0].add_run(head).bold = True
        for r in (r for r in rows if r["when"].startswith(day)):
            for cell, text in zip(table.add_row().cells, (r["when"][11:16], r["kind"], r["project"], r["text"]), strict=True):
                cell.text = text
        columns(table, (1.6, 1.9, 3.4, 9.5))
    for kind, head in (("sorun", "Sorunlar"), ("karar", "Kararlar")):
        some = [r for r in rows if r["kind"] == kind]
        if some:
            doc.add_heading(head, 1)
            for r in some:
                doc.add_paragraph(f"{r['when'][8:10]}.{r['when'][5:7]} — {r['text']}", style="List Bullet")
    folder.mkdir(parents=True, exist_ok=True)
    stem = "Santiye-" + (re.sub(r"[^\w-]+", "-", project).strip("-") + "-" if project else "") + rows[-1]["when"][:10]
    path, n = folder / f"{stem}.docx", 2
    while path.exists():                          # an earlier report the user may have edited is never written over
        path, n = folder / f"{stem}-{n}.docx", n + 1
    doc.save(str(path))
    return path
