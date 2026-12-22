"""
Hand-in dates ("teslim"): kept in the shared memory, so the laptop, the phone and every other device see the same list.

A deadline is a note "teslim: <name>" whose value is the day (YYYY-MM-DD). From it come the days left, a plan counted
backwards from the day itself, and one word of warning seven, three and one day before and on the day. web/plan.js does
the same sums on the phone; tests/test_user_first.py compares the two.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

PREFIX = "teslim: "
SAID = "teslim haberi: "          # "<name>|<day>" → the days left when it was last said, on whichever device
WARN_DAYS = (7, 3, 1, 0)
# an architect's hand-in, as shares of the days left; what remains is slack before the day
STAGES = (("konsept ve kararlar", 0.15), ("plan, kesit, görünüş", 0.35), ("3B model", 0.20), ("render", 0.12), ("pafta ve baskı", 0.10))
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def parse_day(text: str) -> date | None:
    """YYYY-MM-DD, or DD.MM.YYYY the way it is written here."""
    t = str(text or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    parts = m.groups() if m else None
    if parts is None:
        m = re.fullmatch(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", t)
        parts = m.groups()[::-1] if m else None
    try:
        return date(*map(int, parts)) if parts else None
    except ValueError:
        return None


def entries(memory: dict | None) -> list[tuple[str, date]]:
    """[(name, day)] in the order they fall due; unreadable days are left out."""
    out = []
    for key, entry in ((memory or {}).get("notes") or {}).items():
        if not str(key).startswith(PREFIX):
            continue
        day = parse_day(entry.get("value", "") if isinstance(entry, dict) else entry)
        if day:
            out.append((str(key)[len(PREFIX):], day))
    return sorted(out, key=lambda e: (e[1], e[0]))


def left(day: date, today: date) -> str:
    n = (day - today).days
    return "bugün" if n == 0 else "yarın" if n == 1 else f"{n} gün kaldı" if n > 0 else f"{-n} gün geçti"


def say_day(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {DAYS[day.weekday()]}"


def plan(day: date, today: date) -> list[tuple[str, date]]:
    """[(stage, the day it should be finished)], counted over the days left; empty when under three days remain."""
    n = (day - today).days
    if n < 3:
        return []
    out, share = [], 0.0
    for name, part in STAGES:
        share += part
        out.append((name, today + timedelta(days=min(n - 1, max(1, int(n * share + 0.5))))))
    return out


def told(memory: dict | None) -> dict[str, int]:
    """What was already said, by the laptop or by the phone."""
    out = {}
    for key, entry in ((memory or {}).get("notes") or {}).items():
        value = str(entry.get("value", "") if isinstance(entry, dict) else entry)
        if str(key).startswith(SAID) and value.isdigit():
            out[str(key)[len(SAID):]] = int(value)
    return out


def warning(memory: dict | None, now: datetime, told: dict) -> tuple[str, str, date] | None:
    """(key, name, day) of the one deadline worth a word now, or None. `told` = {name|day: smallest number of days said}."""
    for name, day in entries(memory):
        n = (day - now.date()).days
        mark = next((w for w in reversed(WARN_DAYS) if 0 <= n <= w), None)
        key = f"{name}|{day.isoformat()}"
        if mark is not None and mark < told.get(key, 99):
            return key, name, day
    return None


def instruction(name: str, day: date, today: date) -> str:
    return (f"[DEADLINE_NOTE] \"{name}\" is due {say_day(day)} ({left(day, today)}). Mention it once, the way a person who "
            f"runs their day would — one natural sentence with the real day, e.g. 'Patron, {name} teslimine {left(day, today)}; "
            "istersen bugün önce ona bakalım.' Offer at most one concrete help. Do not call any tool unless they ask.")
