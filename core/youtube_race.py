"""Several channels, each with a field of its own, side by side: which one do people want to see?

Counted is only what each channel published since the race began: views per film (the middle one, so that one lucky film does not decide),
new subscribers, likes. Too few films or views is said as such; a winner is named only when it is clearly ahead. Nothing is promised:
the numbers say what did better so far, not what will earn.
"""
from __future__ import annotations

import statistics
import time

FILMS, VIEWS, AHEAD = 5, 300, 1.5          # films a channel needs, views the leader needs, how far ahead he has to be
DAYS = 14


def look(lanes: dict[str, dict], began: float, *, read=None) -> list[dict]:
    """The numbers of every channel in the race, best first; one that cannot be read says why."""
    from core import youtube_channel as yc
    names = {c["id"]: c["name"] for c in yc.channels()}
    since, out = time.strftime("%Y-%m-%d", time.gmtime(began)), []
    for cid, lane in lanes.items():
        row = {"id": cid, "name": names.get(cid, lane.get("name") or cid), "topic": lane["topic"], "format": lane["format"], "films": 0, "views": 0, "middle": 0, "likes": 0, "grown": None, "best": "", "why": ""}
        out.append(row)
        if cid not in names:
            row["why"] = "artık bağlı değil"
            continue
        try:
            with yc.on(cid):
                now = (read or yc.stats)(count=50)
        except yc.ChannelError as exc:
            row["why"] = str(exc)
            continue
        films = [v for v in now["videos"] if v["at"] >= since and v["privacy"] == "public"]
        if films:
            top = max(films, key=lambda v: v["views"])
            row.update(films=len(films), views=sum(v["views"] for v in films), middle=round(statistics.median(v["views"] for v in films)), likes=sum(v["likes"] for v in films), best=top["title"])
        if now["subscribers"] is not None and lane.get("subscribers") is not None:
            row["grown"] = now["subscribers"] - lane["subscribers"]
    return sorted(out, key=lambda r: (bool(r["why"]), -r["middle"], -r["views"]))


def verdict(rows: list[dict], began: float, days: int = DAYS, now: float | None = None) -> dict:
    """{"winner": id or "", "text": one or two sentences, "over": are the days over}"""
    now = now or time.time()
    gone = int((now - began) / 86400)
    over, good = gone >= days, [r for r in rows if not r["why"]]
    if len(good) < 2:
        return {"winner": "", "over": over, "text": "Karşılaştırmak için en az iki kanalın sayısı okunmalı."}
    a, b = good[0], good[1]
    few = [r["name"] for r in good if r["films"] < FILMS]
    if few or a["views"] < VIEWS:
        why = f"{', '.join(few)} için en az {FILMS} yayınlanmış video gerekli" if few else f"en öndeki kanal bile henüz {a['views']} izlenmede"
        return {"winner": "", "over": over, "text": f"Karar için erken: {why}." + (f" {max(1, days - gone)} gün daha bekleyelim." if not over else " Birkaç gün uzatmak iyi olur.")}
    if a["middle"] >= AHEAD * max(1, b["middle"]):
        times = a["middle"] / max(1, b["middle"])
        return {"winner": a["id"], "over": over, "text": f"'{a['name']}' açık önde: videoları ortada {a['middle']} izlenme alıyor, ikinci '{b['name']}' {b['middle']} ({times:.1f} kat). Bununla devam etmeni öneririm."}
    return {"winner": "", "over": over, "text": f"'{a['name']}' ({a['middle']}) ile '{b['name']}' ({b['middle']}) birbirine yakın; henüz tutan belli değil."}


def as_text(rows: list[dict], said: dict, began: float, days: int, formats: dict) -> str:
    n = lambda v: f"{v:,}".replace(",", ".")                                                                          # noqa: E731
    out = [f"KANAL YARIŞI, {int((time.time() - began) / 86400) + 1}. gün / {days}", ""]
    for i, r in enumerate(rows):
        out.append(f"{i + 1}. {r['name']}: {r['topic'][:80]} ({formats.get(r['format'], {}).get('name', r['format'])})")
        out.append("    " + (r["why"] if r["why"] else f"{r['films']} video, video başına {n(r['middle'])} izlenme (ortanca), toplam {n(r['views'])}, {n(r['likes'])} beğeni" + (f", {r['grown']:+d} abone" if r["grown"] is not None else "") + (f". En iyisi: {r['best']}" if r["best"] else "")))
    return "\n".join([*out, "", said["text"]])
