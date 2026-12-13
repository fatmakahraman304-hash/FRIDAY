"""Headlines for the AR news view: Google News RSS, no key, no account.

    headlines()                -> Türkiye's top stories
    headlines("yapay zekâ")    -> stories about a topic

Each item: {"title", "source", "published" (HH:MM or date), "link"}. Network or
parse failure raises NewsError with a Turkish sentence a person can act on;
nothing here invents a headline.
"""
from __future__ import annotations

import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FEED = "https://news.google.com/rss?hl=tr&gl=TR&ceid=TR:tr"
SEARCH = "https://news.google.com/rss/search?{q}&hl=tr&gl=TR&ceid=TR:tr"
TIMEOUT = 12


class NewsError(RuntimeError):
    pass


def _fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 FRIDAY"})
    ctx = None
    try:
        from core import tls
        ctx = tls.context()
    except Exception:
        ctx = None
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
        return r.read(2_000_000)


def _when(text: str) -> str:
    try:
        dt = parsedate_to_datetime(text).astimezone()
    except Exception:
        return ""
    from datetime import datetime
    now = datetime.now(dt.tzinfo)
    return dt.strftime("%H:%M") if dt.date() == now.date() else dt.strftime("%d.%m %H:%M")


def parse(xml_bytes: bytes, limit: int = 15) -> list[dict]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise NewsError("Haber akışı okunamadı.") from exc
    out, seen = [], set()
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        source = html.unescape((item.findtext("source") or "").strip())
        # Google appends " - Source" to the title; show it once, as the source.
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].rstrip()
        elif not source and " - " in title:
            title, _, source = title.rpartition(" - ")
        title = re.sub(r"\s+", " ", title)
        key = title.casefold()
        if not title or key in seen:
            continue
        seen.add(key)
        out.append({"title": title, "source": source, "published": _when(item.findtext("pubDate") or ""),
                    "link": (item.findtext("link") or "").strip()})
        if len(out) >= limit:
            break
    return out


def headlines(topic: str = "", limit: int = 15) -> list[dict]:
    topic = " ".join(str(topic or "").split())
    url = SEARCH.format(q=urllib.parse.urlencode({"q": topic})) if topic else FEED
    try:
        data = _fetch(url)
    except Exception as exc:
        raise NewsError("Haberlere ulaşılamadı — internet bağlantısını kontrol et.") from exc
    items = parse(data, limit)
    if not items:
        raise NewsError(f"'{topic}' hakkında haber bulunamadı." if topic else "Şu an haber bulunamadı.")
    return items
