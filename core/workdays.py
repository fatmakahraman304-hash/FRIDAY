"""Public holidays, working days, and a work programme laid on the calendar: "kaç iş günü var", "bayram ne zaman", "kazı 5 gün, sonra temel 10 gün".

    holidays(2027, "tr")            {date: (name, share of the day that is off)}
    next_ones(today, "ramazan")     [(name, first day, last day)]
    count(a, b)   add(a, n)         working days between two dates, and the day n working days on
    programme(tasks, start)         every task with its days, how much it may slip, and which ones move the end

The feasts follow the moon and are published year by year; FEASTS holds what is known and says for each year how sure it is.
tests/test_workdays.py holds the programme against a plain try-out: a task is moved by its slack and by one day more, and the end is looked at.
"""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

# first day of Ramazan Bayramı (3 days) and of Kurban Bayramı (4 days)
FEASTS = {2024: ((4, 10), (6, 16)), 2025: ((3, 30), (6, 6)), 2026: ((3, 20), (5, 27)), 2027: ((3, 9), (5, 16)), 2028: ((2, 26), (5, 5)), 2029: ((2, 14), (4, 24)), 2030: ((2, 4), (4, 13)), 2031: ((1, 24), (4, 2)), 2032: ((1, 14), (3, 22))}
ANNOUNCED = 2027                                        # the last year whose calendar the Diyanet has published; later ones are reckoned beforehand
FIXED = {"tr": {(1, 1): "Yılbaşı", (4, 23): "Ulusal Egemenlik ve Çocuk Bayramı", (5, 1): "Emek ve Dayanışma Günü", (5, 19): "Atatürk'ü Anma, Gençlik ve Spor Bayramı", (7, 15): "Demokrasi ve Millî Birlik Günü",
                (8, 30): "Zafer Bayramı", (10, 29): "Cumhuriyet Bayramı"},
         "kktc": {(1, 1): "Yılbaşı", (4, 23): "Ulusal Egemenlik ve Çocuk Bayramı", (5, 1): "Emek ve Dayanışma Günü", (5, 19): "Gençlik ve Spor Bayramı", (7, 20): "Barış ve Özgürlük Bayramı", (8, 1): "Toplumsal Direniş Bayramı",
                  (8, 30): "Zafer Bayramı", (10, 29): "Türkiye Cumhuriyeti'nin kuruluşu", (11, 15): "KKTC Cumhuriyet Bayramı"}}
MEVLID = {2027: (8, 14)}                                # a holiday in the north of Cyprus; other years are not known here
LANDS = {"tr": "Türkiye", "kktc": "KKTC"}
MOST_DAYS = 366 * 12


def land() -> str:
    """Where the user lives: "kktc" for a town there, else "tr"."""
    from core.open_data import home_city
    from core.turkish import fold
    return "kktc" if any(t in fold(home_city()) for t in ("lefkosa", "girne", "magusa", "guzelyurt", "iskele", "lefke", "kktc", "kibris")) and "iskelesi" not in fold(home_city()) else "tr"


@lru_cache(maxsize=64)
def holidays(year: int, where: str = "tr") -> dict[date, tuple[str, float]]:
    out = {date(year, m, d): (name, 1.0) for (m, d), name in FIXED[where].items()}
    if where == "tr":
        out[date(year, 10, 28)] = ("Cumhuriyet Bayramı arifesi", 0.5)
    elif year in MEVLID:
        out[date(year, *MEVLID[year])] = ("Mevlid Kandili", 1.0)
    for name, first, length in zip(("Ramazan Bayramı", "Kurban Bayramı"), FEASTS.get(year, ()), (3, 4)):
        day = date(year, *first)
        eve = day - timedelta(days=1)
        if where == "tr" and out.get(eve, ("", 0))[1] < 1:
            out[eve] = (f"{name} arifesi", 0.5)
        for i in range(length):
            d = day + timedelta(days=i)
            out[d] = (f"{name} {i + 1}. gün" + (f" · {out[d][0]}" if d in out and out[d][1] == 1 else ""), 1.0)
    return out


def known(year: int) -> bool:
    return year in FEASTS


def doubt(first: date, last: date) -> str:
    """What is not certain about the feasts of these years, in a sentence; ''."""
    years = range(first.year, last.year + 1)
    if none := [y for y in years if not known(y)]:
        return f"{none[0]}{'' if len(none) == 1 else f'–{none[-1]}'} yılının dinî bayramlarını bilmiyorum; hesaba katılmadı."
    if any(y > ANNOUNCED for y in years):
        return f"{ANNOUNCED} sonrasının dinî bayram günleri önceden hesaplanmış tarihlerdir; o yılın takvimi yayımlanınca bir gün oynayabilir."
    return ""


def off(day: date, where: str = "tr", week: int = 5) -> str:
    """Why this is no working day; '' when it is one. A half day counts as a working day."""
    name, share = holidays(day.year, where).get(day, ("", 0.0))
    if share == 1:
        return name
    return "" if day.weekday() < week else ("Cumartesi", "Pazar")[day.weekday() - 5]


def halves(a: date, b: date, where: str, week: int) -> list[tuple[date, str]]:
    return [(d, n) for y in range(a.year, b.year + 1) for d, (n, share) in sorted(holidays(y, where).items()) if share == 0.5 and a <= d <= b and d.weekday() < week]


def count(a: date, b: date, where: str = "tr", week: int = 5) -> int:
    """Working days from a to b, both counted."""
    if a > b:
        a, b = b, a
    if (b - a).days > MOST_DAYS:
        raise ValueError("en çok 12 yıllık bir ara sayabilirim")
    return sum(not off(a + timedelta(days=i), where, week) for i in range((b - a).days + 1))


def add(a: date, n: int, where: str = "tr", week: int = 5) -> date:
    """The day n working days after a (before it, when n is negative); 0 = a itself or the first working day after it."""
    if abs(n) > 3000:
        raise ValueError("en çok 3.000 iş günü ileri gidebilirim")
    step, day = timedelta(days=1 if n >= 0 else -1), a
    if n == 0:
        while off(day, where, week):
            day += step
        return day
    left = abs(n)
    while left:
        day += step
        left -= not off(day, where, week)
    return day


def spans(year: int, where: str = "tr") -> list[tuple[str, date, date]]:
    """The holidays of a year, days that belong together as one: ("Ramazan Bayramı", 9 March, 11 March)."""
    out: list[tuple[str, date, date]] = []
    for d, (name, share) in sorted(holidays(year, where).items()):
        if share < 1:
            continue
        for part in name.split(" · "):
            stem = part.split(" ")
            title = " ".join(stem[:-2]) if part.endswith(". gün") else part
            old = next((i for i, (n, _a, b) in enumerate(out) if n == title and (d - b).days <= 1), None)
            if old is None:
                out.append((title, d, d))
            else:
                out[old] = (title, out[old][1], d)
    return sorted(out, key=lambda r: r[1])


def next_ones(today: date, name: str = "", where: str = "tr", most: int = 3) -> list[tuple[str, date, date]]:
    from core.turkish import fold
    words = [w for w in fold(name).split() if not w.startswith(("bayram", "tatil", "resmi", "gun", "ne", "zaman", "siradaki", "sonraki"))]
    out = []
    for y in range(today.year, today.year + 4):
        for row in spans(y, where):
            if row[2] >= today and all(any(t.startswith(w[:5]) for t in fold(row[0]).split()) or w in (f"{row[1].day}", fold(_month(row[1].month))) for w in words):
                out.append(row)
    return out[:most]


def _month(m: int) -> str:
    from core.deadlines import MONTHS
    return MONTHS[m - 1]


# ── a programme of work ───────────────────────────────────────────────────────
class PlanError(ValueError):
    pass


def tidy(tasks) -> list[dict]:
    """[{name, days, after:[…], wait, done}] as they were said; without any "after" each one follows the one before it."""
    from core.turkish import fold, number
    if not isinstance(tasks, list) or not tasks:
        raise PlanError("hangi işler ve kaçar gün?")
    if len(tasks) > 200:
        raise PlanError("en çok 200 iş")
    rows, seen = [], {}
    chained = not any(isinstance(t, dict) and (t.get("after") or t.get("start")) for t in tasks)
    for t in tasks:
        name = " ".join(str((t or {}).get("name") or "").split())[:80] if isinstance(t, dict) else ""
        if not name:
            raise PlanError("adı olmayan bir iş var")
        if fold(name) in seen:
            raise PlanError(f"“{name}” iki kez yazılmış")
        days, wait = (t.get(k) if isinstance(t.get(k), (int, float)) and not isinstance(t.get(k), bool) else number(str(t.get(k) or "")) for k in ("days", "wait"))
        if days is None or not 0 < days <= 1500:
            raise PlanError(f"“{name}” kaç gün sürer?")
        after = t.get("after") or []
        seen[fold(name)] = name
        rows.append({"name": name, "days": max(1, int(days + 0.999)), "after": [after] if isinstance(after, str) else [str(a) for a in after if str(a).strip()], "wait": max(0, min(365, int(wait or 0))),
                     "start": str(t.get("start") or "")[:10], "done": bool(t.get("done"))})
        if chained and len(rows) > 1:
            rows[-1]["after"] = [rows[-2]["name"]]
    for r in rows:
        found = []
        for a in r["after"]:
            hit = seen.get(fold(a)) or next((n for f, n in seen.items() if f.startswith(fold(a)) or fold(a).startswith(f)), None)
            if hit is None:
                raise PlanError(f"“{r['name']}” işi “{a}” işinden sonra denmiş ama öyle bir iş yok")
            if hit == r["name"]:
                raise PlanError(f"“{hit}” kendisinden sonra başlayamaz")
            if hit not in found:
                found.append(hit)
        r["after"] = found
    return rows


def programme(rows: list[dict], start: date, where: str = "tr", week: int = 6) -> list[dict]:
    """Each task with begin, end (both worked), last (the latest day it may begin), slack in working days and critical. In the order given."""
    free = lru_cache(maxsize=None)(lambda d: not off(d, where, week))                                  # noqa: E731
    one = timedelta(days=1)

    def forward(d: date) -> date:
        while not free(d):
            d += one
        return d

    def back(d: date) -> date:
        while not free(d):
            d -= one
        return d

    def run(d: date, n: int, step: timedelta) -> date:
        """n working days, the first of them d."""
        while n > 1:
            d += step
            n -= free(d)
        return d
    by, order, left = {r["name"]: dict(r) for r in rows}, [], [r["name"] for r in rows]
    while left:
        ready = [n for n in left if all(a in order for a in by[n]["after"])]
        if not ready:
            raise PlanError("işler birbirini bekliyor (döngü): " + ", ".join(left[:6]))
        order += ready
        left = [n for n in left if n not in ready]
    total = 0
    for n in order:
        r = by[n]
        total += r["days"]
        if total > 20_000:
            raise PlanError("bu kadar uzun bir programı kuramam")
        first = max([start, *(by[a]["end"] + timedelta(days=1 + by[a]["wait"]) for a in r["after"])])
        if r["start"]:
            try:
                first = max(first, date.fromisoformat(r["start"]))
            except ValueError:
                raise PlanError(f"“{n}” işinin başlangıç günü anlaşılmadı: {r['start']}") from None
        r["begin"] = forward(first)
        r["end"] = run(r["begin"], r["days"], one)
    finish = max(by[n]["end"] for n in order)
    children = {n: [c for c in order if n in by[c]["after"]] for n in order}
    for n in reversed(order):
        r = by[n]
        end = min([finish, *(by[c]["last"] - timedelta(days=1 + r["wait"]) for c in children[n])])
        r["last"] = run(back(end), r["days"], -one)
        r["slack"] = sum(free(r["begin"] + timedelta(days=i)) for i in range(max(0, (r["last"] - r["begin"]).days)))
        r["critical"] = r["slack"] == 0
    return [by[r["name"]] for r in rows]
