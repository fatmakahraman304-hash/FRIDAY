"""Something the user wants to do every day, or so many times a week: what was done, the run of it, no scolding. Kept on this computer."""
from __future__ import annotations

import threading
from datetime import date, timedelta

from core.library import fold

MOST = 30
_lock = threading.RLock()


def _path():
    from core.identity import data_home
    return data_home() / "habit_log.json"


def _day(text) -> date | None:
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        return None


def load() -> list[dict]:
    from core import statefile
    return [{**h, "days": sorted({d for d in h.get("days") or [] if _day(d)}), "week": min(7, max(1, int(h.get("week") or 7)))}
            for h in statefile.read(_path(), []) if isinstance(h, dict) and h.get("name")]


def save(items: list[dict]) -> None:
    from core import statefile
    if not statefile.write(_path(), items):
        raise OSError("alışkanlıklar yazılamadı")


def named(items: list[dict], name: str) -> dict | None:
    q = fold(name).strip()
    exact = [h for h in items if fold(h["name"]) == q]
    near = [h for h in items if q and (q in fold(h["name"]) or fold(h["name"]) in q)]
    if not near:
        from core.turkish import pick
        near = pick(name, items, lambda h: h["name"]) if q else []              # "suyu" for "su iç", "sporu" for "spor yap"
    return exact[0] if exact else near[0] if len(near) == 1 else None


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def run_of(h: dict, today: date) -> int:
    """Days in a row (every day) or weeks in a row that reached the number (so many a week). Today, or this week, not done yet does not break it."""
    have = {_day(d) for d in h["days"]}
    if h["week"] == 7:
        at = today if today in have else today - timedelta(days=1)
        n = 0
        while at in have:
            n, at = n + 1, at - timedelta(days=1)
        return n
    at, n = monday(today), 0
    if week_of(h, today) < h["week"]:
        at -= timedelta(days=7)
    while sum(at <= d < at + timedelta(days=7) for d in have) >= h["week"]:
        n, at = n + 1, at - timedelta(days=7)
    return n


def week_of(h: dict, today: date) -> int:
    return sum(monday(today) <= _day(d) <= today for d in h["days"])


def line(h: dict, today: date) -> str:
    unit, run, done = "gün" if h["week"] == 7 else "hafta", run_of(h, today), today.isoformat() in h["days"]
    aim = "her gün" if h["week"] == 7 else f"haftada {h['week']}"
    return f"{h['name']} ({aim}): bugün {'yapıldı' if done else 'henüz yok'}, bu hafta {week_of(h, today)}/{h['week']}" + (f", üst üste {run} {unit}" if run > 1 else "")


def chart(h: dict, today: date, weeks: int = 6) -> str:
    start = monday(today) - timedelta(days=7 * (weeks - 1))
    rows = ["".join("■" if (start + timedelta(days=7 * w + d)).isoformat() in h["days"] else "·" if start + timedelta(days=7 * w + d) <= today else " " for d in range(7)) for w in range(weeks)]
    return "\n".join(rows)
