"""What happens around a web search: which results are worth it, what their pages really say, and which prices stand there.

actions/web_search.py asks the engines; here the answers are put in order (nothing twice, the user's language and official places first),
the best pages are opened at the same time and the passages that speak of the question are taken out of them. A search engine's two
lines are not an answer: "emsal kaçtır" stands in the page, not in its description.

Nothing here calls a model. Page text is somebody else's words: the caller wraps it (outcome.untrusted).
"""
from __future__ import annotations

import math
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import parse_qsl, urlencode, urlsplit

from core.swallowed import note as _swallowed
from core.turkish import fold

KEEP_S = 600                                             # an answer is asked again within minutes, not days
_cache: OrderedDict = OrderedDict()
_lock = threading.Lock()

_TURKISH = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
_TR_WORDS = {"ve", "ile", "icin", "nedir", "nasil", "kac", "ne", "hangi", "fiyat", "fiyati", "fiyatlari", "haber", "haberleri", "bugun", "yonetmelik", "yonetmeligi", "kanun",
             "kibris", "turkiye", "kktc", "en", "son", "var", "mi", "mu", "kim", "nerede", "olcu", "olculeri", "hava", "dolar", "malzeme", "yapi", "imar"}
_EMPTY = {"ve", "ile", "icin", "nedir", "nasil", "kac", "ne", "hangi", "bir", "bu", "en", "son", "var", "mi", "mu", "the", "of", "and", "for", "what", "is", "how", "to", "in", "a", "da", "de"}
_OFFICIAL = re.compile(r"(?:^|\.)(?:gov|edu|bel|k12|tsk|pol|mil)\.(?:tr|ct\.tr)$|(?:^|\.)gov\.ct\.tr$|(?:^|\.)(?:gov|edu|europa\.eu|int)$|(?:^|\.)(?:tse\.org\.tr|mimarlarodasi\.org\.tr|ktmmob\.org|who\.int|iso\.org)$")
_THIN = re.compile(r"(?:^|\.)(?:pinterest\.[a-z.]+|quora\.com|facebook\.com|instagram\.com|tiktok\.com|x\.com|twitter\.com|linkedin\.com|scribd\.com|slideshare\.net)$")
_TRACK = re.compile(r"^(?:utm_.*|fbclid|gclid|yclid|msclkid|ref|ref_src|igshid|mc_[ce]id|srsltid)$", re.I)


def turkish(query: str) -> bool:
    """Is the question itself Turkish? Its sources should be looked for in Turkey and Cyprus first."""
    return bool(_TURKISH.search(query)) or any(w in _TR_WORDS for w in re.findall(r"\w+", fold(query)))


def same(url: str) -> str:
    """One name for one page, however it was linked."""
    try:
        u = urlsplit(url)
    except ValueError:
        return url
    host = re.sub(r"^(?:www|m|amp)\.", "", (u.hostname or "").lower())
    query = urlencode([(k, v) for k, v in parse_qsl(u.query) if not _TRACK.match(k)])
    return f"{host}{re.sub(r'/(?:amp/?)?$', '', u.path)}" + (f"?{query}" if query else "")


def host_of(url: str) -> str:
    try:
        return re.sub(r"^www\.", "", (urlsplit(url).hostname or "").lower())
    except ValueError:
        return ""


def stems(query: str) -> list[str]:
    """What to look for in a page: "merdivenin genişliği" is also "merdiven genişlikleri"."""
    out = []
    for w in re.findall(r"[^\W_]+", fold(query)):
        if w in _EMPTY or len(w) < 2:
            continue
        out.append(w if len(w) <= 4 or w.isdigit() else w[:max(4, len(w) - (3 if len(w) > 7 else 2))])
    return list(dict.fromkeys(out))


def _cover(text: str, wanted: list[str]) -> float:
    if not wanted:
        return 0.0
    words = set(re.findall(r"[^\W_]+", fold(text)))
    return sum(any(w.startswith(s) for w in words) for s in wanted) / len(wanted)


def about(row: dict, query: str) -> bool:
    """Does the result speak of the question at all? An engine that knows nothing sometimes answers with anything."""
    wanted = stems(query)
    return not wanted or _cover(f"{row.get('title', '')} {row.get('snippet', '')} {row.get('url', '')}", wanted) >= min(0.5, 1 / len(wanted) + 0.01 if len(wanted) > 3 else 0.3)


def merge(lists: list[list[dict]], query: str, most: int) -> list[dict]:
    """Several engines' answers as one list. A page that stands high in more than one comes first; the same page is there once, a site twice at most."""
    wanted, rows, score = stems(query), OrderedDict(), {}
    for found in lists:
        for i, r in enumerate(found or ()):
            url = str(r.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue
            key = same(url)
            kept = rows.setdefault(key, dict(r))
            for k in ("snippet", "date", "title", "source"):
                if len(str(r.get(k) or "")) > len(str(kept.get(k) or "")):
                    kept[k] = r[k]
            score[key] = score.get(key, 0.0) + 1 / (4 + i)
    for key, r in rows.items():
        host = host_of(r["url"])
        score[key] += 0.25 * _cover(f"{r.get('title', '')} {r.get('snippet', '')}", wanted)
        score[key] += 0.12 if _OFFICIAL.search(host) else -0.15 if _THIN.search(host) else 0.0
    out, sites = [], {}
    for key in sorted(rows, key=lambda k: -score[k]):
        host = host_of(rows[key]["url"])
        if sites.get(host, 0) >= 2:
            continue
        sites[host] = sites.get(host, 0) + 1
        out.append(rows[key])
    return out[:most]


# ── the pages themselves ─────────────────────────────────────────────────────

def passages(text: str, query: str, most: int = 1100) -> str:
    """The parts of a page that speak of the question, in the page's own order; its beginning when nothing does."""
    wanted = stems(query)
    parts: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if parts and (len(parts[-1]) < 160 or parts[-1].startswith("## ") and len(parts[-1]) < 260 or " | " in line and " | " in parts[-1] and len(parts[-1]) < 700):
            parts[-1] += "\n" + line                     # a heading belongs to what stands under it, a table row to its table
        elif len(line) > 900:
            parts += [p.strip() for p in re.findall(r".{1,700}(?:[.!?](?=\s)|$)|.{700}", line, re.S) if p.strip()]
        else:
            parts.append(line)
    if not parts:
        return ""
    folded = [set(re.findall(r"[^\W_]+", fold(p))) for p in parts]
    rare = {s: math.log(1 + len(parts) / (1 + sum(any(w.startswith(s) for w in f) for f in folded))) for s in wanted}
    marks = []
    for i, f in enumerate(folded):
        got = sum(rare[s] for s in wanted if any(w.startswith(s) for w in f))
        marks.append((got * (1.15 if re.search(r"\d", parts[i]) else 1.0), -i))
    best, used = [], 0
    for mark, i in sorted(marks, reverse=True):
        if mark <= 0 or used >= most:
            break
        best.append(-i)
        used += len(parts[-i])
    if not best:
        return text.strip()[:min(most, 500)]
    out = "\n…\n".join(parts[i] for i in sorted(best))
    return out if len(out) <= most + 300 else out[:most + 300].rsplit(" ", 1)[0] + " …"


def _open(url: str) -> dict:
    from core.tasks.web import fetch_document
    return fetch_document(url)


def read(rows: list[dict], query: str, pages: int, seconds: float, most: int = 1100) -> int:
    """Open the first `pages` results at the same time and add what they say ("said") and when ("date"). Those that are not here in time
    keep the engine's own lines. Returns how many were read."""
    wanted = [r for r in rows if not _THIN.search(host_of(r["url"])) and not re.search(r"\.(?:zip|exe|mp4|jpe?g|png)(?:$|\?)", r["url"], re.I) and "youtube.com" not in r["url"]][:pages]
    if not wanted:
        return 0
    pool = ThreadPoolExecutor(len(wanted), thread_name_prefix="friday-page")
    jobs = {pool.submit(_open, r["url"]): r for r in wanted}
    done, _late = wait(jobs, timeout=seconds)
    pool.shutdown(wait=False, cancel_futures=True)
    n = 0
    for job in done:
        row = jobs[job]
        try:
            doc = job.result()
        except Exception as exc:                         # noqa: BLE001 - closed, needs a login, a robot check: the engine's lines stay
            if type(exc).__name__ not in ("Refused", "FetchError"):
                _swallowed(exc)
            continue
        said = passages(doc.get("text") or "", query, most)
        if len(said) < 80 or _cover(said, stems(query)) == 0 and re.search(r"(?i)captcha|enable javascript|robot|access denied|just a moment", said):
            continue
        row["said"] = said
        row["date"] = doc.get("published") or row.get("date") or ""
        n += 1
    return n


# ── prices ───────────────────────────────────────────────────────────────────

_MONEY = re.compile(r"(?<![\w.,])(?:(?P<a>₺|TL|TRY|€|EUR|\$|USD|£|GBP|STG)\s?(?P<x>\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
                    r"|(?P<y>\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s?(?P<b>₺|TL|TRY|€|EUR|Euro|\$|USD|£|GBP|STG|Sterlin))(?!\w)", re.I)
_SIGN = {"₺": "TL", "tl": "TL", "try": "TL", "€": "€", "eur": "€", "euro": "€", "$": "$", "usd": "$", "£": "£", "gbp": "£", "stg": "£", "sterlin": "£"}


def amount(text: str) -> float:
    """12.450,90 and 12,450.90 are the same number; 1.250 is a thousand."""
    s = re.sub(r"\s", "", text)
    last = max(s.rfind(","), s.rfind("."))
    if last >= 0 and len(s) - last - 1 in (1, 2):
        return float(re.sub(r"[.,]", "", s[:last]) + "." + s[last + 1:])
    return float(re.sub(r"[.,]", "", s))


_RANGE = re.compile(r"(?<![\w.,])(\d[\d.,]*)\s?[-–—]\s?(\d[\d.,]*)\s?(₺|TL|€|EUR|\$|USD|£|GBP|STG)(?!\w)", re.I)


def prices(row: dict, most: int = 4) -> list[str]:
    """The prices a source shows, as they stand there: ["12.450 TL", …]. Not instalments, not what is won or shipped for."""
    out = []
    for text in (row.get("title"), row.get("snippet"), row.get("said")):
        text = str(text or "")
        for m in _RANGE.finditer(text):
            said = f"{m[1]}–{m[2]} {_SIGN.get(m[3].lower(), m[3])}"
            if amount(m[1]) < amount(m[2]) and said not in out:
                out.append(said)
        for m in _MONEY.finditer(_RANGE.sub(" ", text)):
            around = fold(m.string[max(0, m.start() - 13):m.end() + 9])
            if re.search(r"kargo|taksit|kupon|indirim kodu|kazan|puan|shipping|/ ?ay\b|aylik|ustu|uzeri", around):
                continue
            number, sign = m["x"] or m["y"], _SIGN.get((m["a"] or m["b"]).lower(), m["a"] or m["b"])
            if amount(number) <= 0:
                continue
            said = f"{number.strip()} {sign}"
            if said not in out:
                out.append(said)
    return out[:most]


# ── asked a moment ago ───────────────────────────────────────────────────────

def kept(key: tuple):
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < KEEP_S:
            return hit[1]
        _cache.pop(key, None)
    return None


def keep(key: tuple, value) -> None:
    with _lock:
        _cache[key] = (time.monotonic(), value)
        while len(_cache) > 60:
            _cache.popitem(last=False)


def forget() -> None:
    with _lock:
        _cache.clear()
