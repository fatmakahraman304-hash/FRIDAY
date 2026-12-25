"""Calendar files (.ics): the invitation that came by mail read, and days written so that a phone, Google or Outlook takes them. No account needed.

    read(path)                 -> [Event(title, start, end, where, note, people, host, repeat, state)]      a day without an hour is a date
    report(events, today)      -> in Turkish, what is still to come first
    write(events, path)        -> the file, one alarm before each event that asks for one

After RFC 5545. CalendarError carries a sentence for the user.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import NamedTuple

from core.swallowed import note as _swallowed

MOST_BYTES, MOST_EVENTS = 30_000_000, 20_000
DAYS = {"MO": "pazartesi", "TU": "salı", "WE": "çarşamba", "TH": "perşembe", "FR": "cuma", "SA": "cumartesi", "SU": "pazar"}
# Outlook writes its own names for the zones; the ones an invitation to here is likely to carry
_ZONES = {"turkey standard time": "Europe/Istanbul", "gtb standard time": "Europe/Bucharest", "e. europe standard time": "Europe/Chisinau", "fle standard time": "Europe/Kiev", "w. europe standard time": "Europe/Berlin",
          "romance standard time": "Europe/Paris", "central europe standard time": "Europe/Budapest", "central european standard time": "Europe/Warsaw", "gmt standard time": "Europe/London", "greenwich standard time": "Atlantic/Reykjavik",
          "russian standard time": "Europe/Moscow", "arabian standard time": "Asia/Dubai", "arab standard time": "Asia/Riyadh", "azerbaijan standard time": "Asia/Baku", "eastern standard time": "America/New_York",
          "central standard time": "America/Chicago", "mountain standard time": "America/Denver", "pacific standard time": "America/Los_Angeles", "western/central europe": "Europe/Paris", "utc": "UTC", "coordinated universal time": "UTC", "india standard time": "Asia/Kolkata", "china standard time": "Asia/Shanghai",
          "tokyo standard time": "Asia/Tokyo", "israel standard time": "Asia/Jerusalem", "egypt standard time": "Africa/Cairo", "middle east standard time": "Asia/Beirut"}


class CalendarError(ValueError):
    pass


class Event(NamedTuple):
    title: str
    start: date | datetime
    end: date | datetime | None = None              # of a whole day: the last day, not the one after it
    where: str = ""
    note: str = ""
    people: tuple[str, ...] = ()
    host: str = ""
    repeat: str = ""                                # the rule as it is written (FREQ=WEEKLY;…)
    state: str = ""                                 # "iptal", "kesin değil"
    alarm: int | None = None                        # minutes before
    without: tuple[date, ...] = ()                  # days on which a repeated one does not take place


# ── reading ───────────────────────────────────────────────────────────────────
def _lines(text: str) -> list[tuple[str, dict, str]]:
    """[(name, {parameter: value}, value)] with folded lines put together."""
    out = []
    for line in re.sub(r"\r?\n[ \t]", "", text.replace("\r\r\n", "\r\n")).splitlines():
        m = re.match(r'([A-Za-z0-9-]+)((?:;[^:;="]+=(?:"[^"]*"|[^;:"])*)*):(.*)$', line)
        if m:
            about = {k.upper(): v.strip('"') for k, v in re.findall(r';([^:;="]+)=((?:"[^"]*"|[^;:"])*)', m[2])}
            out.append((m[1].upper(), about, m[3]))
    return out


def _text(value: str) -> str:
    return re.sub(r"\\([nN,;\\:\"])", lambda m: "\n" if m[1] in "nN" else m[1], value).strip()


def _zone(name: str, own: dict):
    if name in own:
        return own[name]
    from zoneinfo import ZoneInfo
    ends = name.strip("/").split("/")
    for said in (name, _ZONES.get(name.lower().strip(), ""), *("/".join(ends[-k:]) for k in (3, 2) if len(ends) > k)):       # "/citadel.org/2021/America/New_York"
        try:
            if said:
                return ZoneInfo(said)
        except Exception as exc:                                       # noqa: BLE001 — no such zone, or no list of zones on this computer
            _swallowed(exc)
    return None


def _moment(value: str, about: dict, own: dict) -> date | datetime | None:
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)?(Z)?)?", value.strip())
    if not m:
        return None
    try:
        day = date(int(m[1]), int(m[2]), int(m[3]))
        if m[4] is None:
            return day
        t = datetime(day.year, day.month, day.day, int(m[4]), int(m[5]), min(59, int(m[6] or 0)))
    except ValueError:
        return None
    if m[7]:
        return t.replace(tzinfo=timezone.utc)
    zone = _zone(about["TZID"], own) if about.get("TZID") else None
    return t.replace(tzinfo=zone) if zone else t


def _lasting(value: str) -> timedelta | None:
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip())
    if not m:
        return None
    w, d, h, mi, s = (int((x or "0")[:9]) for x in m.groups()[1:])
    try:
        return (-1 if m[1] == "-" else 1) * timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)
    except OverflowError:
        return None


def _offset(value: str) -> timedelta | None:
    m = re.fullmatch(r"([+-]?)(\d\d)(\d\d)(?:\d\d)?", value.strip())
    got = (-1 if m[1] == "-" else 1) * timedelta(hours=int(m[2]), minutes=int(m[3])) if m else None
    return got if got is not None and abs(got) < timedelta(hours=24) else None


class _Own(tzinfo):
    """A zone as the file tells it: from which moment on which offset holds, on the clock of the place."""

    def __init__(self, changes: list):
        self._changes, self._years = changes, {}

    def _turns(self, year: int) -> list:
        if year not in self._years:
            rows = []
            for first, rule, to, before in self._changes:
                if first.year > year + 1:
                    continue
                last = first
                if rule:
                    try:
                        for t in comes(rule, first, since=datetime(max(first.year, year - 1, 2), 1, 1)):
                            if t.year > year + 1:
                                break
                            rows.append((t, to, before))
                            last = t
                    except ValueError as exc:
                        _swallowed(exc)
                rows.append((last, to, before))
            self._years[year] = sorted(set(rows), key=lambda r: r[0])
        return self._years[year]

    def utcoffset(self, t):
        rows, bare = self._turns(t.year), t.replace(tzinfo=None)
        now = next((to for at, to, _b in reversed(rows) if at <= bare), None)
        return now if now is not None else rows[0][2] if rows else self._changes[0][3]

    def dst(self, _t):
        return timedelta(0)

    def tzname(self, _t):
        return None


def comes(rule: str, start: datetime, most: int = 5000, since: datetime | None = None):
    """The times a rule gives, in order, from `since` on. What it cannot read ends it: ValueError."""
    r = {k.strip().upper(): v.strip().upper() for k, _, v in (p.partition("=") for p in rule.split(";")) if v}
    freq, every = r.get("FREQ", ""), max(1, int(r.get("INTERVAL", "1")))
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") or set(r) & {"BYYEARDAY", "BYWEEKNO"} or any("," in r.get(k, "") for k in ("BYHOUR", "BYMINUTE", "BYSECOND")):
        raise ValueError(f"okuyamadığım bir yineleme: {rule[:60]}")
    start = start.replace(**{unit: int(r[k]) for k, unit in (("BYHOUR", "hour"), ("BYMINUTE", "minute"), ("BYSECOND", "second")) if k in r})
    order = list(DAYS)
    days = [(int(m[1] or 0), order.index(m[2])) for m in (re.fullmatch(r"([+-]?\d+)?(MO|TU|WE|TH|FR|SA|SU)", d) for d in r.get("BYDAY", "").split(",") if d) if m]
    dates, months, places = ([int(x) for x in r.get(k, "").split(",") if x] for k in ("BYMONTHDAY", "BYMONTH", "BYSETPOS"))
    left = int(r["COUNT"]) if "COUNT" in r else None
    until = _moment(r["UNTIL"], {}, {}) if "UNTIL" in r else None
    until = datetime(until.year, until.month, until.day, 23, 59, 59) if until is not None and (not isinstance(until, datetime) or until.tzinfo) else until
    one, first = timedelta(days=1), start.date()
    length = lambda y, m: (date(y + m // 12, m % 12 + 1, 1) - date(y, m, 1)).days                          # noqa: E731

    def within(a: date, n: int) -> list[date]:
        """The days of the n from a that the rule names, as places among them ("2TU": the second Tuesday)."""
        whole = [a + i * one for i in range(n)]
        if not days:
            return whole
        out = set()
        for k, d in days:
            hits = [x for x in whole if x.weekday() == d]
            out.update(hits if k == 0 else [hits[k - 1 if k > 0 else k]] if abs(k) <= len(hits) else [])
        return sorted(out)

    def period(i: int) -> list[date]:
        if freq == "DAILY":
            d = first + i * every * one
            return [d] if (not days or d.weekday() in [x for _k, x in days]) and (not months or d.month in months) and (not dates or d.day in dates or d.day - length(d.year, d.month) - 1 in dates) else []
        if freq == "WEEKLY":
            back = (first.weekday() - order.index(r.get("WKST", "MO"))) % 7
            week = first - back * one + i * every * 7 * one
            return [d for d in (week + k * one for k in range(7)) if d.weekday() in ([x for _k, x in days] or [first.weekday()]) and (not months or d.month in months)]
        if freq == "MONTHLY":
            k = first.year * 12 + first.month - 1 + i * every
            spans = [(k // 12, k % 12 + 1)]
        else:
            y = first.year + i * every
            if days and not months:
                return [d for d in within(date(y, 1, 1), (date(y + 1, 1, 1) - date(y, 1, 1)).days) if not dates or d.day in dates or d.day - length(d.year, d.month) - 1 in dates]
            spans = [(y, m) for m in sorted(months or ([first.month] if not dates else range(1, 13)))]
        out = []
        for y, m in spans:
            if months and m not in months:
                continue
            n = length(y, m)
            hits = within(date(y, m, 1), n) if days else [date(y, m, 1) + j * one for j in range(n)]
            wanted = dates or ([first.day] if not days else [])
            out += [d for d in hits if not wanted or d.day in wanted or d.day - n - 1 in wanted]
        return out
    jump = 0
    if since is not None and left is None and since.date() > first:                       # a rule of 1601: the years between are not walked through
        gone = (since.date() - first).days
        jump = max(0, {"DAILY": gone, "WEEKLY": gone // 7, "MONTHLY": gone // 31, "YEARLY": gone // 366}[freq] // every - 1)
    empty = given = 0
    for i in range(jump, jump + 100_000):
        try:
            hits = period(i)
        except (OverflowError, ValueError):
            return
        if places:
            hits = sorted({hits[p - 1 if p > 0 else p] for p in places if p and abs(p) <= len(hits)})
        empty = empty + 1 if not hits else 0
        if empty > 5000:
            return
        for d in hits:
            t = datetime.combine(d, start.time())
            if t < start:
                continue
            if until is not None and t > until or left is not None and left <= 0:
                return
            left = left - 1 if left is not None else None
            if since is None or t >= since:
                yield t
                given += 1
                if given >= most:
                    return


def _own_zones(text: str) -> dict:
    """Zones the file describes itself, for names that are known nowhere else."""
    out = {}
    for block in re.findall(r"(?ims)^BEGIN:VTIMEZONE\r?$.*?^END:VTIMEZONE\r?$", text)[:200]:
        m = re.search(r"(?im)^TZID[^:\r\n]*:(.*?)\s*$", block)
        name = _text(m[1]) if m else ""
        if not name or name in out or _zone(name, {}):
            continue
        changes = []
        for part in re.findall(r"(?is)BEGIN:(?:STANDARD|DAYLIGHT)\b.*?END:(?:STANDARD|DAYLIGHT)", re.sub(r"\r?\n[ \t]", "", block)):
            said = {k: v for k, _a, v in _lines(part)}
            first, to, before = _moment(said.get("DTSTART", ""), {}, {}), _offset(said.get("TZOFFSETTO", "")), _offset(said.get("TZOFFSETFROM", ""))
            if isinstance(first, datetime) and to is not None:
                changes.append((first.replace(tzinfo=None), said.get("RRULE", ""), to, before if before is not None else to))
        if changes:
            out[name] = _Own(changes)
    return out


def read(path) -> list[Event]:
    path = Path(path)
    if path.stat().st_size > MOST_BYTES:
        raise CalendarError(f"{path.name} okunamayacak kadar büyük")
    from core.table import decode
    return parse(decode(path.read_bytes()), path.name)


def parse(text: str, name: str = "takvim") -> list[Event]:
    lines = _lines(text)
    if not any(k == "BEGIN" and v.strip().upper() in ("VCALENDAR", "VEVENT", "VTODO") for k, _a, v in lines):
        raise CalendarError(f"{name} bir takvim dosyası değil")
    own, out, now, deep, cancelled = _own_zones(text), [], None, [], any(k == "METHOD" and v.strip().upper() == "CANCEL" for k, _a, v in lines)
    for key, about, value in lines:
        if key == "BEGIN":
            deep.append(value.strip().upper())
            if deep[-1] in ("VEVENT", "VTODO"):
                now = {"people": []}
        elif key == "END":
            if deep and deep[-1] in ("VEVENT", "VTODO") and now is not None:
                try:
                    e = _event(now, own, cancelled)
                except (OverflowError, ValueError) as exc:             # the year 9999, or a day that is none
                    _swallowed(exc)
                    e = None
                if e:
                    out.append(e)
                now = None
                if len(out) >= MOST_EVENTS:
                    break
            deep = deep[:-1]
        elif now is not None and deep and deep[-1] == "VALARM":
            if key == "TRIGGER" and (t := _lasting(value)) is not None:
                now["alarm"] = max(0, int(-t.total_seconds() // 60))
        elif now is not None and deep and deep[-1] in ("VEVENT", "VTODO"):
            if key == "ATTENDEE":
                now["people"].append(_person(about, value))
            elif key == "EXDATE":
                now.setdefault("without", []).extend(_day(here(t)) for t in (_moment(v, about, own) for v in value.split(",")) if t is not None)
            elif key not in now:
                now[key] = (about, value)
    return out


def _person(about: dict, value: str) -> str:
    where = re.sub(r"(?i)^mailto:", "", value).strip()
    name = _text(about.get("CN", ""))
    return f"{name} <{where}>" if name and where and name.lower() != where.lower() else where or name


def _event(e: dict, own: dict, cancelled: bool) -> Event | None:
    start = _moment(e["DTSTART"][1], e["DTSTART"][0], own) if "DTSTART" in e else _moment(e["DUE"][1], e["DUE"][0], own) if "DUE" in e else None
    if start is None:
        return None
    end = _moment(e["DTEND"][1], e["DTEND"][0], own) if "DTEND" in e else None
    if end is None and "DURATION" in e and (long := _lasting(e["DURATION"][1])) is not None:
        try:
            end = start + long
        except OverflowError:
            end = None
    whole = not isinstance(start, datetime)
    if whole and end is not None:
        end = end.date() if isinstance(end, datetime) else end
        end = end - timedelta(days=1) if end > start else None          # the file names the day after the last one
        end = None if end == start else end
    elif not whole and end is not None and not isinstance(end, datetime):
        end = None
    state = e.get("STATUS", ({}, ""))[1].strip().upper()
    say = lambda k: _text(e[k][1]) if k in e else ""                                                      # noqa: E731
    return Event(" ".join(say("SUMMARY").split()) or "(adsız)", start, end, " ".join(say("LOCATION").split()), say("DESCRIPTION")[:4000], tuple(p for p in e["people"] if p),
                 _person(*e["ORGANIZER"]) if "ORGANIZER" in e else "", e.get("RRULE", ({}, ""))[1].strip(), "iptal" if cancelled or state == "CANCELLED" else "kesin değil" if state == "TENTATIVE" else "", e.get("alarm"), tuple(e.get("without", ())))


# ── said ──────────────────────────────────────────────────────────────────────
def here(t: date | datetime) -> date | datetime:
    """On this computer's clock."""
    if isinstance(t, datetime) and t.tzinfo:
        try:
            return t.astimezone().replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            return t.replace(tzinfo=None)
    return t


def _day(t) -> date:
    return t.date() if isinstance(t, datetime) else t


def _say(d: date) -> str:
    from core.deadlines import say_day
    n, month, name = say_day(d).split()
    return f"{n} {month} {d.year} {name}"


def when(e: Event) -> str:
    a, b = here(e.start), here(e.end) if e.end else None
    if not isinstance(a, datetime):
        return f"{_say(a)}, bütün gün" if b is None else f"{_say(a)} – {_say(_day(b))}, bütün gün"
    if not isinstance(b, datetime) or b <= a:
        return f"{_say(a.date())}, {a:%H:%M}"
    return f"{_say(a.date())}, {a:%H:%M}–{b:%H:%M}" if a.date() == b.date() else f"{_say(a.date())} {a:%H:%M} – {_say(b.date())} {b:%H:%M}"


def repeats(rule: str) -> str:
    """"FREQ=WEEKLY;BYDAY=MO,WE" → "her hafta pazartesi ve çarşamba"."""
    r = {k.upper(): v.upper() for k, _, v in (p.partition("=") for p in rule.split(";")) if v}
    unit = {"DAILY": "gün", "WEEKLY": "hafta", "MONTHLY": "ay", "YEARLY": "yıl"}.get(r.get("FREQ", ""))
    if not unit:
        return "yineleniyor" if rule else ""
    n = int(r["INTERVAL"]) if r.get("INTERVAL", "").isdigit() else 1
    out = f"her {unit}" if n <= 1 else f"{n} {unit}da bir" if unit in ("hafta", "ay") else f"{n} {'günde' if unit == 'gün' else 'yılda'} bir"
    named = [re.fullmatch(r"([+-]?\d+)?([A-Z]{2})", d) for d in r.get("BYDAY", "").split(",") if d]
    if named and all(named):
        said = [("" if not m[1] else "son " if m[1] == "-1" else f"{int(m[1])}. ") + DAYS.get(m[2], m[2]) for m in named]
        out += " " + (", ".join(said[:-1]) + " ve " + said[-1] if len(said) > 1 else said[0])
    elif r.get("BYMONTHDAY", "").lstrip("-").isdigit():
        out += f" ayın {r['BYMONTHDAY']}. günü" if not r["BYMONTHDAY"].startswith("-") else " ayın sonunda"
    if r.get("COUNT", "").isdigit():
        out += f", {r['COUNT']} kez"
    elif isinstance(last := _moment(r.get("UNTIL", ""), {}, {}), date):
        out += f", {_say(_day(last))} gününe kadar"
    return out


def next_time(e: Event, today: date) -> date | datetime | None:
    """The first time it comes from today on; None when it is over."""
    a, b = here(e.start), here(e.end) if e.end else None
    if _day(b or a) >= today:
        return a
    if not e.repeat:
        return None
    try:
        first = a if isinstance(a, datetime) else datetime(a.year, a.month, a.day)
        hit = next((t for t in comes(e.repeat, first, since=datetime(today.year, today.month, today.day)) if t.date() not in e.without), None)
    except (ValueError, OverflowError) as exc:                         # a rule no one can read
        _swallowed(exc)
        return None
    return hit if hit is None or isinstance(a, datetime) else hit.date()


def report(events: list[Event], today: date | None = None, most: int = 40) -> str:
    today = today or date.today()
    if not events:
        return "Takvimde kayıt yok."
    rows = [(next_time(e, today), e) for e in events]
    ahead = sorted((r for r in rows if r[0] is not None), key=lambda r: (_day(r[0]), r[0].time() if isinstance(r[0], datetime) else datetime.min.time()))
    past = sorted((e for n, e in rows if n is None), key=lambda e: _day(here(e.start)), reverse=True)

    def line(e: Event, at=None) -> str:
        out = f"{e.title}: {when(e)}"
        if e.repeat:
            out += f"; {repeats(e.repeat)}" + (f", sıradaki {_say(_day(at))}" if at is not None and _day(at) != _day(here(e.start)) else "")
        return out + (f"; yer: {e.where[:120]}" if e.where else "") + (f"; çağıran: {e.host}" if e.host else "") + (f" [{e.state}]" if e.state else "")
    if len(events) == 1:
        e = events[0]
        return line(e, rows[0][0]) + (f"\nKatılanlar: {', '.join(e.people[:15])}" + (f" ve {len(e.people) - 15} kişi daha" if len(e.people) > 15 else "") if e.people else "") + (f"\n\n{e.note}" if e.note else "") + ("" if rows[0][0] is not None else "\n(Geçmiş bir tarih.)")
    out = [f"{len(events)} kayıt, {len(ahead)} tanesi bugünden sonra."]
    out += [f"  {line(e, at)}" for at, e in ahead[:most]] + ([f"  … {len(ahead) - most} kayıt daha"] if len(ahead) > most else [])
    if len(ahead) < most and past:
        k = min(10, most - len(ahead))
        out += ["Geçmişten:"] + [f"  {line(e)}" for e in past[:k]] + ([f"  … {len(past) - k} kayıt daha"] if len(past) > k else [])
    return "\n".join(out)


# ── writing ───────────────────────────────────────────────────────────────────
def _folded(line: str) -> str:
    """No line longer than 75 bytes, and no letter cut in two."""
    out, now, size = [], "", 0
    for c in line:
        n = len(c.encode("utf-8"))
        if size + n > (75 if not out else 74):
            out.append(now)
            now, size = "", 0
        now, size = now + c, size + n
    return "\r\n ".join([*out, now])


def _kept(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")


def hand_out(events: list[Event], name: str) -> str:
    """Into Documents / FRIDAY / Takvim, and what to do with it."""
    from actions.file_controller import _get_documents
    from core.survey import _free
    stem = re.sub(r'[\\/:*?"<>|]+', " ", name).strip(" .")[:60] or "Takvim"
    folder = _get_documents() / "FRIDAY" / "Takvim"
    path = write(events, _free(folder, stem, ".ics"), name)
    return (f"{len(events)} kayıt takvim dosyasına yazıldı: {path}\nTelefonda ya da Outlook'ta açınca ekler; Google Takvim'e bilgisayardan, içe aktarma bölümünden eklenir. "
            "Sonradan değişirse dosyayı yeniden ver; aynı kayıtlar yenilenir.")


def write(events: list[Event], path, name: str = "FRIDAY") -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//FRIDAY//Takvim//TR", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_kept(name)}"]

    def at(key: str, t) -> str:
        if not isinstance(t, datetime):
            return f"{key};VALUE=DATE:{t:%Y%m%d}"
        return f"{key}:{t.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"            # one moment, whatever clock reads it
    seen: dict[str, int] = {}
    for e in events:
        # the same event written again on another day keeps its name, so a calendar that has it already moves it
        seen[e.title] = seen.get(e.title, 0) + 1
        ident = uuid.uuid5(uuid.NAMESPACE_URL, f"friday:{name}:{e.title}:{seen[e.title]}")
        out += ["BEGIN:VEVENT", f"UID:{ident}@friday", f"DTSTAMP:{stamp}", at("DTSTART", e.start)]
        if not isinstance(e.start, datetime):
            out.append(at("DTEND", (e.end or e.start) + timedelta(days=1)))
        elif e.end:
            out.append(at("DTEND", e.end))
        out.append(f"SUMMARY:{_kept(e.title)}")
        for key, value in (("LOCATION", e.where), ("DESCRIPTION", e.note)):
            if value:
                out.append(f"{key}:{_kept(value)}")
        if e.repeat:
            out.append(f"RRULE:{e.repeat}")
        if not isinstance(e.start, datetime):
            out.append("TRANSP:TRANSPARENT")                           # a day marked is not a day taken
        if e.alarm is not None:
            out += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_kept(e.title)}", f"TRIGGER:-PT{max(0, int(e.alarm))}M", "END:VALARM"]
        out.append("END:VEVENT")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\r\n".join(_folded(x) for x in [*out, "END:VCALENDAR"]) + "\r\n").encode("utf-8"))
    return path
