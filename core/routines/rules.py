"""When does a routine's time come? A rule is plain data, and the answer is always the first moment after a given one: a scheduler that was off at
08:00 sees at 08:20 that 08:00 has been, and by how much.

    {"type": "once",     "at_ts": 1800000000.0}
    {"type": "weekly",   "time": "08:30", "days": [1, 2, 3, 4, 5]}                       1 = Monday … 7 = Sunday
    {"type": "monthly",  "day": 31, "time": "09:00"}                                     31 = the month's last day
    {"type": "monthly",  "day": 5, "time": "09:00", "months": 3, "from": "2027-01"}      every third month, counted from January
    {"type": "nth",      "week": 1, "weekday": 1, "time": "09:00"}                       the first Monday of every month; week -1 = the last one
    {"type": "every",    "n": 14, "from": "2027-01-05", "time": "09:00"}                 every 14 days, counted from that day
    {"type": "yearly",   "month": 5, "day": 4, "time": "09:00"}                          29 February is the 28th in the other years
    {"type": "interval", "minutes": 30, "start": "08:00", "end": "23:00", "days": [...]}
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, time, timedelta
from typing import Callable, Optional

from core import turkish

ALL_DAYS = [1, 2, 3, 4, 5, 6, 7]
SELDOM = ("monthly", "nth", "every", "yearly")                 # missed because the computer was off, these are told late and not only next month


# ── reading what was said ────────────────────────────────────────────────────
def parse_hhmm(value) -> tuple[int, int]:
    """(hour, minute) of "08:30", "8.30", "8" or "akşam yedi buçuk"."""
    said = re.fullmatch(r"(\d{1,2})(?:[:.](\d{1,2}))?", (turkish.clock(value) or str(value if value is not None else "")).strip())
    hour, minute = (int(said[1]), int(said[2] or 0)) if said else (24, 0)
    if hour <= 23 and minute <= 59:
        return hour, minute
    raise ValueError(f"'{value}' is not a time of day (HH:MM)")


def hhmm(value) -> str:
    """The same as it is written in a rule: "19:30"."""
    return "{:02d}:{:02d}".format(*parse_hhmm(value))


def parse_days(value) -> list[int]:
    """[1, 3], "1,3", "hafta içi", "salı ve perşembe"; nothing is every day."""
    if not value:
        return list(ALL_DAYS)
    said = value if isinstance(value, str) else ", ".join(map(str, value))
    days = turkish.weekdays(said) or sorted({int(n) for n in re.findall(r"\d+", said) if 1 <= int(n) <= 7})
    if not days:
        raise ValueError("days are written as 1-7, Monday is 1")
    return days


# ── the next time ────────────────────────────────────────────────────────────
def _month_no(text) -> int:
    year, month = str(text).split("-")[:2]
    return 12 * int(year) + int(month) - 1


def _last_day(day: date) -> int:
    return calendar.monthrange(day.year, day.month)[1]


def _is_its_day(rule: dict) -> Callable[[date], bool]:
    """Is this day one of the rule's? For the rules that name days and one time."""
    kind = rule["type"]
    if kind == "weekly":
        days = set(rule.get("days") or ALL_DAYS)
        return lambda d: d.isoweekday() in days
    if kind == "monthly":
        want, step = int(rule["day"]), max(int(rule.get("months") or 1), 1)
        first = _month_no(rule["from"]) if rule.get("from") else 0

        def its_month(d: date) -> bool:
            months = 12 * d.year + d.month - 1 - first
            return months >= 0 and (step == 1 or months % step == 0)
        return lambda d: d.day == min(want, _last_day(d)) and its_month(d)
    if kind == "nth":
        week, weekday = int(rule["week"]), int(rule["weekday"])
        if week not in (-1, 1, 2, 3, 4, 5) or weekday not in ALL_DAYS:
            raise ValueError("week is 1-5 or -1 (the last), weekday 1-7")
        return lambda d: d.isoweekday() == weekday and (d.day + 7 > _last_day(d) if week == -1 else (d.day - 1) // 7 + 1 == week)
    if kind == "every":
        first, n = date.fromisoformat(rule["from"]), max(int(rule["n"]), 1)
        return lambda d: d >= first and (d - first).days % n == 0
    month, day = int(rule["month"]), int(rule["day"])
    date(2024, month, day)                                     # there is no 31st of June: said now, not in summer
    return lambda d: d.month == month and d.day == min(day, _last_day(d))


def next_fire(rule: dict, after: datetime) -> Optional[datetime]:
    """The first moment after `after`, or None when there is none any more."""
    kind = rule.get("type")
    if kind == "once":
        moment = datetime.fromtimestamp(float(rule["at_ts"]), after.tzinfo)
        return None if moment <= after else moment
    if kind == "interval":
        return _next_interval(rule, after)
    if kind not in ("weekly", *SELDOM):
        return None
    clock, its_day = time(*parse_hhmm(rule["time"])), _is_its_day(rule)
    far = 3700 + 32 * int(rule.get("months") or 0) + int(rule.get("n") or 0)      # days: ten years, and a turn of the rule beyond
    for i in range(far):
        day = after.date() + timedelta(days=i)
        if its_day(day) and (at := datetime.combine(day, clock, after.tzinfo)) > after:
            return at
    return None


def _next_interval(rule: dict, after: datetime) -> Optional[datetime]:
    """Every so many minutes between two times. From 22:00 to 02:00 is one evening, counted to the day it began."""
    step, days = timedelta(minutes=max(int(rule["minutes"]), 5)), set(rule.get("days") or ALL_DAYS)
    first, last = (time(*parse_hhmm(rule.get(key) or usual)) for key, usual in (("start", "00:00"), ("end", "23:59")))
    for i in range(-1, 9):
        day = after.date() + timedelta(days=i)
        begin, end = datetime.combine(day, first, after.tzinfo), datetime.combine(day + timedelta(days=last < first), last, after.tzinfo)
        at = begin if after < begin else begin + ((after - begin) // step + 1) * step
        if day.isoweekday() in days and at <= end:
            return at
    return None


# ── saying it ────────────────────────────────────────────────────────────────
def describe_rule(rule: dict) -> str:
    kind, at, days = str(rule.get("type")), f"at {rule.get('time')}", list(rule.get("days") or ALL_DAYS)
    on = "" if days == ALL_DAYS else f" on days {','.join(map(str, days))} (1=Mon)"
    if kind == "once":
        return f"once at {datetime.fromtimestamp(float(rule['at_ts'])):%Y-%m-%d %H:%M}"
    if kind == "weekly":
        return at + (on or " every day")
    if kind == "monthly":
        months = int(rule.get("months") or 1)
        return f"on day {rule['day']} of every {f'{months} months' if months > 1 else 'month'} {at}" + " (31 = the last day)" * (int(rule["day"]) > 28)
    if kind == "nth":
        which = {-1: "last", 1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}[int(rule["week"])]
        return f"on the {which} {calendar.day_name[int(rule['weekday']) - 1]} of every month {at}"
    if kind == "every":
        return f"every {rule['n']} days {at}, counted from {rule['from']}"
    if kind == "yearly":
        return f"every year on {int(rule['day'])} {calendar.month_name[int(rule['month'])]} {at}"
    if kind == "interval":
        return f"every {rule['minutes']} min, {rule.get('start', '00:00')}-{rule.get('end', '23:59')}{on}"
    return kind


# ── making one ───────────────────────────────────────────────────────────────
def rule_from_args(a: dict, tz) -> dict:
    """What a tool was told about the time, as a rule; ValueError is a sentence for the model."""
    at = a.get("time") or a.get("daily")
    if a.get("repeat"):
        return _repeating(a, tz)
    if a.get("every_minutes"):
        minutes, span = int(a["every_minutes"]), turkish.span(a["between"]) if a.get("between") else ("00:00", "23:59")
        if minutes < 5:
            raise ValueError("every_minutes: no less than 5")
        if span is None:
            raise ValueError("between must be 'HH:MM-HH:MM'")
        return {"type": "interval", "minutes": minutes, "start": span[0], "end": span[1], "days": parse_days(a.get("days"))}
    if a.get("monthly_day"):
        if (day := int(a["monthly_day"])) not in range(1, 32):
            raise ValueError("monthly_day is 1-31")
        if not at:
            raise ValueError("a monthly routine needs its hour (HH:MM)")
        return {"type": "monthly", "day": day, "time": hhmm(at)}
    if at:
        return {"type": "weekly", "time": hhmm(at), "days": parse_days(a.get("days"))}
    if not a.get("at"):
        raise ValueError("say when: 'at' for once, 'time' (+ 'days') to repeat, 'monthly_day' + 'time', 'repeat' + 'time', 'every_minutes' (+ 'between'), "
                         "or on = startup | idle")
    said = turkish.moment(a["at"], datetime.now(tz)) or str(a["at"]).strip().replace("T", " ")               # "yarın akşam 8"
    try:
        return {"type": "once", "at_ts": datetime.strptime(said, "%Y-%m-%d %H:%M").replace(tzinfo=tz).timestamp()}
    except ValueError:
        raise ValueError("'at' is written 'YYYY-MM-DD HH:MM'") from None


def _repeating(a: dict, tz) -> dict:
    """`repeat` as it was said ("iki haftada bir salı", "her ayın ilk pazartesi", "her yıl 4 mayıs") + `time`."""
    got = turkish.repeat(a["repeat"])
    if got is None:
        raise ValueError(f"repeat '{a['repeat']}' was not understood; say it like 'iki günde bir', 'iki haftada bir salı', 'her ayın ilk pazartesi', 'üç ayda bir ayın 5', 'her yıl 4 mayıs'")
    if "minutes" in got:
        return rule_from_args({**a, "repeat": "", "every_minutes": got["minutes"]}, tz)
    if not (a.get("time") or a.get("daily")):
        raise ValueError("a repeating routine needs a time (HH:MM); ask the user")
    at, now = hhmm(a.get("time") or a.get("daily")), datetime.now(tz)
    if "days" in got:
        return {"type": "weekly", "time": at, "days": got["days"]}
    if "nth" in got:
        return {"type": "nth", "week": got["nth"][0], "weekday": got["nth"][1], "time": at}
    if "yearly" in got:
        month, day = got["yearly"]
        return {"type": "yearly", "month": month or now.month, "day": day or now.day, "time": at}
    first = now if f"{now:%H:%M}" < at else now + timedelta(days=1)                       # counted from the next time the clock reads it
    if "monthly_day" in got:
        rule = {"type": "monthly", "day": got["monthly_day"] or now.day, "time": at}
        if got.get("months", 1) > 1:
            rule.update(months=got["months"], **{"from": f"{next_fire(rule, now) if got['monthly_day'] else now:%Y-%m}"})          # "üç ayda bir" alone is counted from today
        return rule
    if got.get("weekday"):
        first += timedelta(days=(got["weekday"] - first.isoweekday()) % 7)
    return {"type": "every", "n": got["every_days"], "from": f"{first:%Y-%m-%d}", "time": at}
