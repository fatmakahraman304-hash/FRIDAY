"""
Days that come round every year: birthdays, anniversaries, the day a permit has to be renewed.

A note "önemli gün: <name>" in the shared memory, as MM-DD or, when the year is known, YYYY-MM-DD; told a week before, the day before
and on the day, once each, on whichever device speaks first.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from core.deadlines import left, say_day

PREFIX, SAID, WARN_DAYS = "önemli gün: ", "önemli gün haberi: ", (7, 1, 0)


def parse(text: str) -> tuple[int | None, int, int] | None:
    """(year or None, month, day) from MM-DD, YYYY-MM-DD, DD.MM or DD.MM.YYYY."""
    t = str(text or "").strip()
    if m := re.fullmatch(r"(?:(\d{4})-)?(\d{1,2})-(\d{1,2})", t):
        y, mo, d = m.groups()
    elif m := re.fullmatch(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?", t):
        d, mo, y = m.groups()
    else:
        return None
    try:
        date(int(y) if y else 2024, int(mo), int(d))              # 2024: 29 February is a day one can be born on
    except ValueError:
        return None
    return int(y) if y else None, int(mo), int(d)


def text_of(when: tuple[int | None, int, int]) -> str:
    y, m, d = when
    return (f"{y:04d}-" if y else "") + f"{m:02d}-{d:02d}"


def next_day(when: tuple[int | None, int, int], today: date) -> date:
    for year in (today.year, today.year + 1):
        try:
            day = date(year, when[1], when[2])
        except ValueError:
            day = date(year, 2, 28)
        if day >= today:
            return day
    raise AssertionError("unreachable")


def _value(entry) -> str:
    return str(entry.get("value", "") if isinstance(entry, dict) else entry)


def entries(memory: dict | None, today: date) -> list[tuple[str, date, int | None]]:
    """[(name, the next time, which year of it that is)] in the order they come."""
    out = []
    for key, entry in ((memory or {}).get("notes") or {}).items():
        when = parse(_value(entry)) if str(key).startswith(PREFIX) else None
        if when:
            day = next_day(when, today)
            out.append((str(key)[len(PREFIX):], day, day.year - when[0] if when[0] and day.year > when[0] else None))
    return sorted(out, key=lambda e: (e[1], e[0]))


def told(memory: dict | None) -> dict[str, int]:
    return {str(k)[len(SAID):]: int(_value(v)) for k, v in ((memory or {}).get("notes") or {}).items() if str(k).startswith(SAID) and _value(v).isdigit()}


def warning(memory: dict | None, now: datetime, said: dict) -> tuple[str, str, date, int | None] | None:
    for name, day, nth in entries(memory, now.date()):
        n = (day - now.date()).days
        mark = next((w for w in reversed(WARN_DAYS) if 0 <= n <= w), None)
        if mark is not None and mark < said.get(f"{name}|{day.isoformat()}", 99):
            return f"{name}|{day.isoformat()}", name, day, nth
    return None


def instruction(name: str, day: date, nth: int | None, today: date) -> str:
    return (f"[YEARLY_NOTE] \"{name}\" is {say_day(day)} ({left(day, today)}){f'; it is number {nth}' if nth else ''}. Say it once, warmly and in one natural "
            "sentence, as someone who remembers such things for them; offer at most one concrete help (a message to write, something to prepare). No tools unless they ask.")
