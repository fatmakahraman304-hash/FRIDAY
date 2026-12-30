"""The one way a spoken name becomes a YouTube video."""
from __future__ import annotations

import re

from core.swallowed import note as _swallowed

_ID = re.compile(r"(?:[?&]v=|/v/|youtu\.be/|/embed/|/shorts/|/live/)([A-Za-z0-9_-]{11})")


def id_in(url: str) -> str:
    m = _ID.search(str(url or ""))
    return m.group(1) if m else ""


def link(video: str) -> str:
    return f"https://www.youtube.com/watch?v={video}"


def first(query: str) -> tuple[str, str]:
    """(video id, title) of a link, an id or a search phrase; ("", "") when nothing was found. A Short is not what is meant."""
    q = str(query or "").strip()
    if not q or id_in(q):
        return id_in(q), ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", q) and re.search(r"[A-Z0-9_-]", q[1:]):      # an id, not a word of eleven letters
        return q, ""
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": True, "noplaylist": True}) as ydl:
            found = (ydl.extract_info(f"ytsearch5:{q}", download=False) or {}).get("entries") or []
        for e in found:
            if e and len(str(e.get("id") or "")) == 11 and "/shorts/" not in str(e.get("url") or ""):
                return str(e["id"]), str(e.get("title") or "")
    except Exception as exc:                            # noqa: BLE001 - no net, or YouTube changed its pages
        _swallowed(exc)
    return "", ""
