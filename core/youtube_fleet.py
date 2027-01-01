"""Many Google accounts, a channel in each, two Shorts a day on every one: who has what, what comes next, and what a failure means.

    table     every Gmail with the channels in it and how each of them stands; what the screen and "kanallarım ne durumda" show
    slots     when a channel's films of the day open; neighbours are some minutes apart
    opens_at  the moment one film opens: its slot, or later when that has passed
    reach     how far a failure goes: everybody today, this channel today, this film, or only this moment
"""
from __future__ import annotations

import time

FIRST, LAST = "17:00", "20:00"          # the owner: "akşama doğru daha iyi olur" (31.12.2026)
APART = 10                                   # minutes between two channels
MOST = 3                                     # films a day on one channel
SOON = 20 * 60                               # YouTube needs a while to work a film up before it opens by itself

# what YouTube or Google says → how far it goes. The words are the owner's in core/youtube_channel.py.
REACH = {
    "quotaExceeded": "all", "dailyLimitExceeded": "all", "accessNotConfigured": "all", "invalid_client": "all", "deleted_client": "all", "locked": "all", "proving": "all",
    "uploadLimitExceeded": "channel", "authenticatedUserAccountClosed": "channel", "authenticatedUserAccountSuspended": "channel", "accountClosed": "channel", "accountDelegationForbidden": "channel",
    "channelClosed": "channel", "channelSuspended": "channel", "channelForbidden": "channel", "invalid_grant": "channel", "insufficientPermissions": "channel", "ACCESS_TOKEN_SCOPE_INSUFFICIENT": "channel", "youtubeSignupRequired": "channel", "forbidden": "channel",
    "invalidTitle": "film", "invalidDescription": "film", "invalidTags": "film", "invalidCategoryId": "film", "invalidFilename": "film", "invalidPublishAt": "film", "invalidVideoMetadata": "film", "defaultLanguageNotSet": "film", "mediaBodyRequired": "film",
}


def reach(exc: BaseException) -> str:
    """"all" | "channel" | "film" | "moment"."""
    return REACH.get(str(getattr(exc, "reason", "") or ""), "moment")


def _minutes(at: str) -> int:
    h, m = map(int, str(at).split(":"))
    return h * 60 + m


def _clock(minutes: int) -> str:
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def slots(place: int, count: int = 2, first: str = FIRST, last: str = LAST) -> list[str]:
    """The opening times of channel number `place` (from 0), evenly between first and last."""
    count = max(1, min(MOST, int(count)))
    a, b = _minutes(first), max(_minutes(first), _minutes(last))
    shift = place % 12 * APART
    return [_clock(min(23 * 60 + 50, a + round((b - a) * (i / (count - 1) if count > 1 else 0)) + shift)) for i in range(count)]


def hours(said, before=()) -> tuple[str, str]:
    """The first and the last opening time out of what he said ("17:00, 20:00", one time alone, nothing); ValueError with words for him."""
    import re
    got = re.findall(r"(?<!\d)([01]?\d|2[0-3])[:.]([0-5]\d)(?!\d)", str(said or ""))
    if not got:
        if str(said or "").strip():
            raise ValueError("Saati anlayamadım; '17:00 ve 20:00' gibi söyle.")
        return tuple(before) if len(before or ()) == 2 else (FIRST, LAST)
    times = sorted(f"{int(h):02d}:{m}" for h, m in got[:MOST])
    if len(times) == 1:
        times.append(_clock(min(22 * 60, _minutes(times[0]) + 180)))
    if _minutes(times[0]) < 9 * 60 or _minutes(times[-1]) > 22 * 60 or _minutes(times[-1]) - _minutes(times[0]) < 60:
        raise ValueError("Saatler 09:00 ile 22:00 arasında ve aralarında en az bir saat olsun; videolar sabah 8'den sonra yapılıyor.")
    return times[0], times[-1]


def due(times: list[str], number: int, lead: float, now: float | None = None) -> bool:
    """Is it time to begin film `number` (from 0)? `lead` seconds before its slot, so that it is ready and sent when the slot comes."""
    now = time.time() if now is None else now
    if number >= len(times):
        return True
    day = time.localtime(now)
    return now >= time.mktime((day.tm_year, day.tm_mon, day.tm_mday, *map(int, times[number].split(":")), 0, 0, 0, -1)) - lead


def lead(films: int, each: float) -> float:
    """Seconds: how long before the hour the work begins, when `films` channels want theirs about the same time and one takes `each`."""
    return max(45 * 60, min(4 * 3600, 15 * 60 + films * max(300.0, each)))


def opens_at(times: list[str], number: int, now: float | None = None) -> float:
    """When today's film `number` (from 0) opens; 0 = at once. One whose slot has passed still keeps two hours from the one before it."""
    now = time.time() if now is None else now
    if number >= len(times):
        return 0.0
    day = time.localtime(now)
    at = time.mktime((day.tm_year, day.tm_mon, day.tm_mday, *map(int, times[number].split(":")), 0, 0, 0, -1))
    if at > now + SOON:
        return at
    later = now + 2 * 3600 * number
    return later if number and time.localtime(later).tm_mday == day.tm_mday else 0.0


def table(book: dict, channels: list[dict], routines: list[dict]) -> list[dict]:
    """[{account, mine, known, channels: [{id, name, opened, connected, daily, today, films, note}]}]; channels whose account is unknown stand last under ""."""
    today = time.strftime("%Y-%m-%d")
    joined = {c["id"]: c["name"] for c in channels}
    plan_of = {str((r.get("options") or {}).get("channel_id") or ""): r for r in routines if r.get("builtin") == "youtube_daily" and r.get("enabled")}
    counts, notes, plans = book.get("counts") or {}, book.get("notes") or {}, book.get("plans") or {}

    def row(cid: str, name: str, opened: bool) -> dict:
        r = plan_of.get(cid)
        n = counts.get(cid) or ["", 0]
        return {"id": cid, "name": name, "opened": opened, "connected": cid in joined, "daily": int((r.get("options") or {}).get("per_day") or 1) if r else 0, "slots": list((r.get("options") or {}).get("slots") or []) if r else [],
                "today": int(n[1]) if n[0] == today else 0, "films": sum(1 for f in book.get("films") or [] if f.get("id") and f.get("channel") == cid), "note": str(notes.get(cid) or "")}
    out, shown = [], set()
    seen = book.get("inside") or {}
    for a in [a for a in book.get("accounts") or [] if a]:
        mine = [row(cid, joined.get(cid) or str(x.get("name") or cid), x.get("opened") is True) for cid, x in plans.items() if str(x.get("account") or "") == a]
        shown |= {c["id"] for c in mine}
        have = {c["name"].casefold() for c in mine}
        for name in seen.get(a) or []:
            if name.casefold() in have:
                continue
            cid = next((k for k, v in joined.items() if v.casefold() == name.casefold() and k not in shown), "")
            shown |= {cid} - {""}
            mine.append(row(cid, name, False))
        out.append({"account": a, "mine": a in (book.get("mine") or []), "known": a in seen, "channels": mine})
    left = [row(cid, name, (plans.get(cid) or {}).get("opened") is True) for cid, name in joined.items() if cid not in shown]
    return out + ([{"account": "", "mine": False, "known": True, "channels": left}] if left else [])


def state(c: dict) -> str:
    """How one channel stands, in a few words."""
    if not c["id"]:
        return "FRIDAY'e bağlı değil"
    if not c["connected"]:
        return "açıldı, izin bekliyor" if c["opened"] else "FRIDAY'e bağlı değil"
    plan = f"günde {c['daily']} Shorts" + (f" ({', '.join(c['slots'])})" if c["slots"] else "") + f", bugün {c['today']}/{c['daily']}" if c["daily"] else "günlük yayın kapalı"
    return plan + (f"; son sorun: {c['note']}" if c["note"] else "")


def as_text(rows: list[dict]) -> str:
    out = []
    for r in rows:
        out.append((r["account"] or "Hesabı bilinmeyen bağlı kanallar") + (" (senin, dokunmam)" if r["mine"] else ""))
        out += [f"   {c['name']}: {state(c)}" for c in r["channels"]] or ["   kanal yok" if r["known"] else "   kanallarına henüz bakılmadı"]
    return "\n".join(out)


def missing(rows: list[dict]) -> list[str]:
    """The accounts that still want a channel: none opened by FRIDAY there yet. The owner's own is left out."""
    return [r["account"] for r in rows if r["account"] and not r["mine"] and not any(c["opened"] for c in r["channels"])]
