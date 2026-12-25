"""core/routines/rules.py — when a time rule next fires.

The same rules the cloud body has used since its reminders shipped
(core/cloud.py), moved here so the desktop and the server read one definition.

Every rule is data and every answer is "the first moment strictly after this
one", so a scheduler that was not running at 08:00 still knows at 08:20 that an
08:00 routine is due, and how late it is.

    {"type": "once",     "at_ts": 1800000000.0}
    {"type": "weekly",   "time": "08:30", "days": [1, 2, 3, 4, 5]}
    {"type": "monthly",  "day": 31, "time": "09:00"}      31 = the month's last day
    {"type": "monthly",  "day": 5, "time": "09:00", "months": 3, "from": "2027-01"}      every third month, counted from January
    {"type": "nth",      "week": 1, "weekday": 1, "time": "09:00"}      the first Monday of every month; week -1 = the last one
    {"type": "every",    "n": 14, "from": "2027-01-05", "time": "09:00"}      every 14 days, counted from that day
    {"type": "yearly",   "month": 5, "day": 4, "time": "09:00"}      29 February is the 28th in the other years
    {"type": "interval", "minutes": 30, "start": "08:00", "end": "23:00", "days": [...]}

Days are ISO numbers, 1 = Monday — numbers, because a day name is a word in
exactly one language.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta

# These come seldom: a reminder missed because the computer was off is said late, not left for next month or next year.
SELDOM = ("monthly", "nth", "every", "yearly")
ALL_DAYS = [1, 2, 3, 4, 5, 6, 7]


def parse_hhmm(value) -> tuple[int, int]:
    from core import turkish
    text = (turkish.clock(value) or str(value or "")).strip().replace(".", ":")          # "sabah 8", "akşam yedi buçuk"
    hour, _, minute = text.partition(":")
    try:
        hour, minute = int(hour), int(minute or 0)
    except ValueError:
        raise ValueError(f"'{value}' is not a time of day (HH:MM)") from None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"'{value}' is not a time of day (HH:MM)")
    return hour, minute


def hhmm(value) -> str:
    return "%02d:%02d" % parse_hhmm(value)


def parse_days(value) -> list[int]:
    if value in (None, "", []):
        return list(ALL_DAYS)
    from core import turkish
    said = turkish.weekdays(value if isinstance(value, str) else ", ".join(map(str, value))) if value else None         # "hafta içi", "salı ve perşembe"
    if said:
        return said
    items = value if isinstance(value, (list, tuple)) else re.split(r"[^\d]+", str(value))
    days = sorted({int(x) for x in items if str(x).strip().isdigit() and 1 <= int(x) <= 7})
    if not days:
        raise ValueError("days are numbers 1-7, where 1 is Monday")
    return days


def _month_no(text: str) -> int:
    year, month = str(text).split("-")[:2]
    return int(year) * 12 + int(month) - 1


def next_fire(rule: dict, after: datetime) -> datetime | None:
    """The first moment strictly after `after` that `rule` fires, or None."""
    kind = rule.get("type")
    if kind == "once":
        at = datetime.fromtimestamp(float(rule["at_ts"]), after.tzinfo)
        return at if at > after else None
    days = set(rule.get("days") or ALL_DAYS)
    if kind == "weekly":
        hour, minute = parse_hhmm(rule["time"])
        for i in range(8):
            cand = (after + timedelta(days=i)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if cand > after and cand.isoweekday() in days:
                return cand
        return None
    if kind == "monthly":
        hour, minute = parse_hhmm(rule["time"])
        want, step = int(rule["day"]), max(1, int(rule.get("months") or 1))
        first = _month_no(rule["from"]) if rule.get("from") else after.year * 12 + after.month - 1
        for no in range(max(first, after.year * 12 + after.month - 1), max(first, after.year * 12 + after.month) + 14 * step):
            if (no - first) % step:
                continue
            year, month = no // 12, no % 12 + 1
            cand = datetime(year, month, min(want, calendar.monthrange(year, month)[1]), hour, minute, tzinfo=after.tzinfo)
            if cand > after:
                return cand
        return None
    if kind == "nth":
        hour, minute = parse_hhmm(rule["time"])
        week, weekday = int(rule["week"]), int(rule["weekday"])
        if not (week == -1 or 1 <= week <= 5) or not 1 <= weekday <= 7:
            raise ValueError("week is 1-5 or -1 (the last), weekday 1-7")
        for no in range(after.year * 12 + after.month - 1, after.year * 12 + after.month + 14):
            year, month = no // 12, no % 12 + 1
            hits = [d for d in range(1, calendar.monthrange(year, month)[1] + 1) if date(year, month, d).isoweekday() == weekday]
            if week <= len(hits):                                  # not every month has a fifth Monday
                cand = datetime(year, month, hits[week - 1 if week > 0 else -1], hour, minute, tzinfo=after.tzinfo)
                if cand > after:
                    return cand
        return None
    if kind == "every":
        hour, minute = parse_hhmm(rule["time"])
        step, first = max(1, int(rule["n"])), date.fromisoformat(rule["from"])
        k = max(0, (after.date() - first).days // step)
        for i in range(k, k + 3):
            d = first + timedelta(days=i * step)
            cand = datetime(d.year, d.month, d.day, hour, minute, tzinfo=after.tzinfo)
            if cand > after:
                return cand
        return None
    if kind == "yearly":
        hour, minute = parse_hhmm(rule["time"])
        month, day = int(rule["month"]), int(rule["day"])
        date(2024, month, day)                                     # raises on the 31st of June
        for year in range(after.year, after.year + 3):
            cand = datetime(year, month, min(day, calendar.monthrange(year, month)[1]), hour, minute, tzinfo=after.tzinfo)
            if cand > after:
                return cand
        return None
    if kind == "interval":
        step = max(5, int(rule["minutes"]))
        sh, sm = parse_hhmm(rule.get("start") or "00:00")
        eh, em = parse_hhmm(rule.get("end") or "23:59")
        night = (eh, em) < (sh, sm)                       # 22:00-02:00 goes on into the next day, which is still that evening
        for i in range(-1 if night else 0, 9):
            base = (after + timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
            if base.isoweekday() not in days:
                continue
            start = base.replace(hour=sh, minute=sm)
            end = (base + timedelta(days=1) if night else base).replace(hour=eh, minute=em)
            cand = start
            if after >= start:
                done = int((after - start).total_seconds() // (step * 60)) + 1
                cand = start + timedelta(minutes=step * done)
            if start <= cand <= end and cand > after:
                return cand
        return None
    return None


def describe_rule(rule: dict, tz=None) -> str:
    """`tz` is the clock a one-off is shown in; None = this machine's."""
    kind = rule.get("type")
    days = list(rule.get("days") or ALL_DAYS)
    on = "" if days == ALL_DAYS else " on days " + ",".join(map(str, days)) + " (1=Mon)"
    if kind == "once":
        return "once at " + datetime.fromtimestamp(float(rule["at_ts"]), tz).strftime("%Y-%m-%d %H:%M")
    if kind == "weekly":
        return f"at {rule['time']}" + (on or " every day")
    if kind == "monthly":
        return f"on day {rule['day']} of every {'month' if int(rule.get('months') or 1) == 1 else str(rule['months']) + ' months'} at {rule['time']}" + (" (31 = the last day)" if int(rule["day"]) > 28 else "")
    if kind == "nth":
        return f"on the {'last' if int(rule['week']) == -1 else ('first', 'second', 'third', 'fourth', 'fifth')[int(rule['week']) - 1]} {calendar.day_name[int(rule['weekday']) - 1]} of every month at {rule['time']}"
    if kind == "every":
        return f"every {rule['n']} days at {rule['time']}, counted from {rule['from']}"
    if kind == "yearly":
        return f"every year on {int(rule['day'])} {calendar.month_name[int(rule['month'])]} at {rule['time']}"
    if kind == "interval":
        return f"every {rule['minutes']} min, {rule.get('start', '00:00')}-{rule.get('end', '23:59')}{on}"
    return str(kind)


def rule_from_args(a: dict, tz) -> dict:
    """A tool call's WHEN fields as a rule. Raises ValueError with a sentence the
    model can pass on."""
    if a.get("repeat"):
        return _repeating(a, tz)
    days = parse_days(a.get("days"))
    time_of_day = a.get("time") or a.get("daily")
    if a.get("every_minutes"):
        minutes = int(a["every_minutes"])
        if minutes < 5:
            raise ValueError("every_minutes must be at least 5")
        start, end = "00:00", "23:59"
        if a.get("between"):
            from core import turkish
            two = turkish.span(a["between"])
            if two is None:
                raise ValueError("between must be 'HH:MM-HH:MM'")
            start, end = two
        return {"type": "interval", "minutes": minutes, "start": start, "end": end, "days": days}
    if a.get("monthly_day"):
        day = int(a["monthly_day"])
        if not 1 <= day <= 31:
            raise ValueError("monthly_day is 1-31")
        if not time_of_day:
            raise ValueError("a monthly routine needs a time (HH:MM)")
        return {"type": "monthly", "day": day, "time": hhmm(time_of_day)}
    if time_of_day:
        return {"type": "weekly", "time": hhmm(time_of_day), "days": days}
    if a.get("at"):
        from core import turkish
        text = turkish.moment(a["at"], datetime.now(tz)) or str(a["at"]).strip().replace("T", " ")          # "yarın akşam 8"
        try:
            when = datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
        except ValueError:
            raise ValueError("'at' must be 'YYYY-MM-DD HH:MM'") from None
        return {"type": "once", "at_ts": when.timestamp()}
    raise ValueError("say when: 'at' for once, 'time' (+ 'days') to repeat, 'monthly_day' + 'time', 'repeat' + 'time', "
                     "'every_minutes' (+ 'between'), or on = startup | idle")


def _repeating(a: dict, tz) -> dict:
    """`repeat` as it was said ("iki haftada bir salı", "her ayın ilk pazartesi", "her yıl 4 mayıs") + `time`."""
    from core import turkish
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
