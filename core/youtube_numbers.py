"""Everything YouTube tells an owner about his channel: how many, from where, who, how long, what it earned.

The figures come from the YouTube Analytics API and lie two or three days behind; subscribers and views of the moment come from the
channel itself. Every part is asked for by itself: what a small channel does not have yet (ages, income) is left out and named, and the
rest is there all the same. Nothing is estimated here; a number that could not be read is said to be unread.
"""
from __future__ import annotations

import time

from core import youtube_channel as yc

SOURCES = {"SUBSCRIBER": "abone akışı ve ana sayfa", "RELATED_VIDEO": "önerilen videolar", "YT_SEARCH": "YouTube araması", "SHORTS": "Shorts akışı", "EXT_URL": "dış siteler", "YT_CHANNEL": "kanal sayfası", "PLAYLIST": "oynatma listeleri",
           "NOTIFICATION": "bildirimler", "NO_LINK_OTHER": "doğrudan ya da bilinmeyen", "NO_LINK_EMBEDDED": "gömülü oynatıcı", "YT_OTHER_PAGE": "diğer YouTube sayfaları", "END_SCREEN": "bitiş ekranı", "ADVERTISING": "reklam", "HASHTAGS": "hashtag sayfaları",
           "SOUND_PAGE": "ses sayfası", "LIVE_REDIRECT": "canlı yönlendirme", "CAMPAIGN_CARD": "kart", "ANNOTATION": "kart", "VIDEO_REMIXES": "remiksler"}
DEVICES = {"MOBILE": "telefon", "DESKTOP": "bilgisayar", "TV": "televizyon", "TABLET": "tablet", "GAME_CONSOLE": "oyun konsolu", "UNKNOWN_PLATFORM": "bilinmeyen"}
KIND = {"videoOnDemand": "uzun video", "shorts": "Shorts", "liveStream": "canlı yayın", "VIDEO_ON_DEMAND": "uzun video", "SHORTS": "Shorts", "LIVE_STREAM": "canlı yayın"}
COUNTRY = {"TR": "Türkiye", "DE": "Almanya", "AZ": "Azerbaycan", "NL": "Hollanda", "US": "ABD", "GB": "İngiltere", "FR": "Fransa", "CY": "Kıbrıs", "AT": "Avusturya", "BE": "Belçika", "BG": "Bulgaristan", "RO": "Romanya", "IN": "Hindistan", "CH": "İsviçre", "SE": "İsveç"}
BASIC = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost"
MONEY = "estimatedRevenue,estimatedAdRevenue,cpm,playbackBasedCpm,monetizedPlaybacks"


def _day(back: float = 0) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - back * 86400))


def ask(metrics: str, *, start: str, end: str, by: str = "", only: str = "", sort: str = "", most: int = 0) -> list[dict]:
    """One question to the Analytics API: rows as {column: value}."""
    got = yc._call("GET", "reports", base="https://youtubeanalytics.googleapis.com/v2/",
                   params={"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": metrics, **{k: v for k, v in (("dimensions", by), ("filters", only), ("sort", sort), ("maxResults", most)) if v}})
    names = [str(c.get("name")) for c in got.get("columnHeaders") or []] or [*(by.split(",") if by else []), *metrics.split(",")]
    return [dict(zip(names, r)) for r in got.get("rows") or []]


def _part(missing: list[str], name: str, *a, **k) -> list[dict]:
    try:
        return ask(*a, **k)
    except yc.ChannelError as exc:
        print(f"[YouTube] {name}: {exc}")
        missing.append(name)
        return []


def everything(days: int = 28, video: str = "") -> dict:
    """The whole picture of the last `days` days, of the channel or of one film."""
    days = max(1, min(3650, int(days)))
    start, end, missing = _day(days), _day(), []
    of = f"video=={video}" if video else ""
    out: dict = {"days": days, "video": video, "missing": missing}
    if not video:
        now = yc.stats(count=50)
        out.update(channel=now["channel"], subscribers=now["subscribers"], total=now["views"], newest=now["videos"][:10], goal=yc.goal())
    total = _part(missing, "genel sayılar", BASIC, start=start, end=end, only=of)
    before = _part([], "önceki dönem", "views,estimatedMinutesWatched,subscribersGained,subscribersLost", start=_day(2 * days), end=_day(days + 1), only=of)
    out["now"], out["before"] = (total or [{}])[0], (before or [{}])[0]
    out["daily"] = _part(missing, "günlük izlenme", "views,subscribersGained,subscribersLost,estimatedMinutesWatched", start=start, end=end, by="day", only=of, sort="day")
    out["sources"] = _part(missing, "nereden geldikleri", "views,estimatedMinutesWatched", start=start, end=end, by="insightTrafficSourceType", only=of, sort="-views")
    out["searches"] = _part(missing, "arama sözcükleri", "views", start=start, end=end, by="insightTrafficSourceDetail", only=";".join(x for x in (of, "insightTrafficSourceType==YT_SEARCH") if x), sort="-views", most=15)
    out["countries"] = _part(missing, "ülkeler", "views,estimatedMinutesWatched", start=start, end=end, by="country", only=of, sort="-views", most=10)
    out["devices"] = _part(missing, "cihazlar", "views", start=start, end=end, by="deviceType", only=of, sort="-views")
    out["people"] = _part(missing, "yaş ve cinsiyet", "viewerPercentage", start=start, end=end, by="ageGroup,gender", only=of)
    out["loyal"] = _part(missing, "abone olan ve olmayan", "views", start=start, end=end, by="subscribedStatus", only=of)
    if video:
        out["curve"] = _part(missing, "izleyicinin kaldığı yerler", "audienceWatchRatio", start=_day(3650), end=end, by="elapsedVideoTimeRatio", only=of)
    else:
        out["kinds"] = _part(missing, "tür", "views,estimatedMinutesWatched", start=start, end=end, by="creatorContentType")
        top = _part(missing, "en iyi videolar", "views,estimatedMinutesWatched,averageViewPercentage,subscribersGained", start=start, end=end, by="video", sort="-views", most=15)
        names = {f["id"]: f["title"] for f in now["videos"]}
        rest = [t["video"] for t in top if t.get("video") not in names]
        if rest:
            names |= {v["id"]: v["snippet"]["title"] for v in yc._call("GET", "videos", params={"part": "snippet", "id": ",".join(rest)}).get("items") or []}
        out["best"] = [{**t, "title": names.get(t.get("video"), "silinmiş video")} for t in top]
    out["money"] = money(days, video) if yc.EARNED in str(yc._cfg().get("scopes") or "") else {"why": "gelir izni verilmemiş; 'YouTube'u bağla' deyip izinleri işaretleyince okurum"}
    return out


def money(days: int = 28, video: str = "") -> dict:
    """What it earned: {"rows": [...], "total": {...}} or {"why": a reason it cannot be read}."""
    try:
        total = ask(MONEY, start=_day(days), end=_day(), only=f"video=={video}" if video else "")
        months = [] if video else ask("estimatedRevenue,views", start=time.strftime("%Y-%m-01", time.localtime(time.time() - 330 * 86400)), end=time.strftime("%Y-%m-01"), by="month", sort="month")
    except yc.ChannelError as exc:
        print(f"[YouTube] gelir: {exc}")
        return {"why": "YouTube gelir bilgisi vermedi; kanal henüz Partner Programı'nda (reklam geliri) değilse böyle olur"}
    return {"total": (total or [{}])[0], "months": months}


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _n(v) -> str:
    return f"{round(_f(v)):,}".replace(",", ".")


def _time(s) -> str:
    s = round(_f(s))
    return f"{s // 60}:{s % 60:02d}"


def _change(now: dict, before: dict, key: str) -> str:
    a, b = _f(now.get(key)), _f(before.get(key))
    return "" if not b else f" (önceki döneme göre %{(a - b) / b * 100:+.0f})"


def _shares(rows: list[dict], key: str, names: dict, most: int = 6) -> str:
    whole = sum(_f(r.get("views")) for r in rows)
    return ", ".join(f"{names.get(str(r.get(key)), str(r.get(key)))} %{_f(r.get('views')) / whole * 100:.0f}" for r in rows[:most]) if whole else ""


def as_text(e: dict) -> str:
    """The picture in words, complete enough to answer any question about it."""
    n, b, out = e["now"], e["before"], []
    if not e["video"]:
        out.append(f"{e['channel']}: " + (f"{_n(e['subscribers'])} abone, " if e["subscribers"] is not None else "abone sayısı gizli, ") + f"açıldığından beri {_n(e['total'])} izlenme.")
    if n:
        lost = _f(n.get("subscribersLost"))
        out.append(f"SON {e['days']} GÜN: {_n(n.get('views'))} izlenme{_change(n, b, 'views')}, {_n(_f(n.get('estimatedMinutesWatched')) / 60)} saat izlendi{_change(n, b, 'estimatedMinutesWatched')}, bir izleyici ortalama {_time(n.get('averageViewDuration'))} kaldı "
                   f"(videonun %{_f(n.get('averageViewPercentage')):.0f}'i). {_n(n.get('likes'))} beğeni, {_n(n.get('comments'))} yorum, {_n(n.get('shares'))} paylaşım. +{_n(n.get('subscribersGained'))} yeni abone" + (f", {_n(lost)} ayrılan" if lost else "") + ".")
    if e["daily"]:
        top = max(e["daily"], key=lambda r: _f(r.get("views")))
        last = e["daily"][-7:]
        out.append(f"En iyi gün {top.get('day')}: {_n(top.get('views'))} izlenme. Son günler: " + ", ".join(f"{str(r.get('day'))[8:]}.{str(r.get('day'))[5:7]} {_n(r.get('views'))}" for r in last) + ".")
    m = e["money"]
    if m.get("total"):
        t = m["total"]
        out.append(f"GELİR (tahmini, ABD doları): son {e['days']} günde ${_f(t.get('estimatedRevenue')):.2f}; bin reklam gösterimi başına ${_f(t.get('cpm')):.2f}, {_n(t.get('monetizedPlaybacks'))} reklamlı oynatma." + (" Aylar: " + ", ".join(f"{r.get('month')} ${_f(r.get('estimatedRevenue')):.2f}" for r in m.get("months") or []) + "." if m.get("months") else ""))
    elif m.get("why"):
        out.append(f"GELİR: {m['why']}.")
    for name, text in (("NEREDEN GELİYORLAR", _shares(e["sources"], "insightTrafficSourceType", SOURCES)), ("ÜLKELER", _shares(e["countries"], "country", COUNTRY)), ("CİHAZLAR", _shares(e["devices"], "deviceType", DEVICES)),
                       ("TÜR", _shares(e.get("kinds") or [], "creatorContentType", KIND)), ("ABONELİK", _shares(e["loyal"], "subscribedStatus", {"SUBSCRIBED": "abone olanlar", "UNSUBSCRIBED": "abone olmayanlar"}))):
        if text:
            out.append(f"{name}: {text}.")
    if e["people"]:
        ages: dict[str, float] = {}
        women = sum(_f(r.get("viewerPercentage")) for r in e["people"] if str(r.get("gender")) == "female")
        for r in e["people"]:
            age = str(r.get("ageGroup")).replace("age", "").replace("65-", "65+")
            ages[age] = ages.get(age, 0) + _f(r.get("viewerPercentage"))
        out.append("İZLEYENLER: " + ", ".join(f"{k} yaş %{v:.0f}" for k, v in sorted(ages.items(), key=lambda x: -x[1])[:5]) + f"; kadın %{women:.0f}.")
    if e["searches"]:
        out.append("ARAMADA ŞUNLARLA BULUNDU: " + ", ".join(f"'{r.get('insightTrafficSourceDetail')}' ({_n(r.get('views'))})" for r in e["searches"][:10]) + ".")
    if e.get("best"):
        out.append("EN İYİ VİDEOLAR:\n" + "\n".join(f"  {i + 1}. {r['title']}: {_n(r.get('views'))} izlenme, {_n(_f(r.get('estimatedMinutesWatched')) / 60)} saat, %{_f(r.get('averageViewPercentage')):.0f}'i izlendi, +{_n(r.get('subscribersGained'))} abone" for i, r in enumerate(e["best"][:10])))
    if e.get("curve"):
        c = [(_f(r.get("elapsedVideoTimeRatio")), _f(r.get("audienceWatchRatio"))) for r in e["curve"]]
        falls = sorted(((a[1] - z[1], z[0]) for a, z in zip(c, c[1:])), reverse=True)[:3]
        near = lambda at: min(c, key=lambda x: abs(x[0] - at))[1] * 100                                               # noqa: E731
        out.append(f"KALMA: başta %{near(0.02):.0f}, çeyreğinde %{near(0.25):.0f}, yarısında %{near(0.5):.0f}, sonunda %{near(0.98):.0f}. En çok bırakılan yerler: " + ", ".join(f"videonun %{at * 100:.0f}'i" for _d, at in falls if _d > 0) + ".")
    if e.get("goal"):
        g = e["goal"]
        out.append(f"REKLAM GELİRİNE KALAN: {g['subscribers']} abone ve yılda {_n(g['hours'])} saat uzun video izlenmesi (ya da 90 günde {g['shorts'] // 1_000_000} milyon Shorts izlenmesi)."
                   + (f" Şu an {_n(e['subscribers'])} abone, {_n(g['watched'])} saat." if g["watched"] is not None and e["subscribers"] is not None else ""))
    if e["missing"]:
        out.append("Okunamayanlar: " + ", ".join(e["missing"]) + " (yeni ve küçük kanallarda YouTube bunları henüz vermeyebilir).")
    out.append("Ayrıntılı sayılar YouTube'da iki üç gün geriden gelir.")
    return "\n".join(out)


def headline(e: dict) -> list[tuple[str, str, str]]:
    """The few numbers looked for first: (name, value, a word about it). A number that was not given is not shown as 0."""
    n, b = e["now"], e["before"]
    days, out = f"son {e['days']} gün", []

    def than(key: str) -> str:
        return _change(n, b, key).strip(" ()") or days
    if not e["video"]:
        out.append(("Abone", _n(e["subscribers"]) if e["subscribers"] is not None else "gizli", f"{_f(n.get('subscribersGained')) - _f(n.get('subscribersLost')):+.0f}, {days}" if n else "şu an"))
        out.append(("Toplam izlenme", _n(e["total"]), "açıldığından beri"))
    if n:
        out.append(("İzlenme", _n(n.get("views")), than("views")))
        out.append(("İzlenme süresi", f"{_n(_f(n.get('estimatedMinutesWatched')) / 60)} saat", than("estimatedMinutesWatched")))
    t = e["money"].get("total")
    out.append(("Gelir", f"${_f(t.get('estimatedRevenue')):.2f}", f"tahmini, {days}") if t else ("Gelir", "—", "henüz okunamıyor"))
    return out
