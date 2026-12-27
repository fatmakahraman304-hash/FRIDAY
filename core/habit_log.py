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
    return [{**h, "days": sorted({d for d in h["days"] if _day(d)}), "week": min(7, max(1, h["week"] or 7))}
            for h in statefile.read(_path(), [], [{"name": statefile.Must(""), "week": 7, "days": [""]}])]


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


def best_run(h: dict) -> int:
    """The longest it has ever been kept up: days in a row, or weeks that reached the number."""
    have = sorted(_day(d) for d in h["days"])
    if not have:
        return 0
    if h["week"] == 7:
        best = n = 1
        for a, b in zip(have, have[1:]):
            n = n + 1 if (b - a).days == 1 else 1
            best = max(best, n)
        return best
    best = n = 0
    at = monday(have[0])
    while at <= have[-1]:
        n = n + 1 if sum(at <= d < at + timedelta(days=7) for d in have) >= h["week"] else 0
        best, at = max(best, n), at + timedelta(days=7)
    return best


def month_of(h: dict, today: date) -> str:
    """The last thirty days against what was meant, from the first day it was written down on; "" in its first week."""
    have = [_day(d) for d in h["days"]]
    since = max(today - timedelta(days=29), min(have, default=today))
    days = (today - since).days + 1
    if days < 7:
        return ""
    done = sum(since <= d <= today for d in have)
    return f"son {days} günde {done} kez (%{min(100, round(done / (days * h['week'] / 7) * 100))}), en uzun seri {best_run(h)} {'gün' if h['week'] == 7 else 'hafta'}"


def chart(h: dict, today: date, weeks: int = 6) -> str:
    start = monday(today) - timedelta(days=7 * (weeks - 1))
    rows = ["".join("■" if (start + timedelta(days=7 * w + d)).isoformat() in h["days"] else "·" if start + timedelta(days=7 * w + d) <= today else " " for d in range(7)) for w in range(weeks)]
    return "\n".join(rows)
