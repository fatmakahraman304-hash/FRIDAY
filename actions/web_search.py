"""Searching the web, in six ways: a plain search, the news, a research over several pages, prices, a comparison, and one page read from end to end.

Free search engines come first and their pages are opened. Google's own grounded answer is asked only when they give nothing, Wikipedia last.
Whatever is found was written by strangers: it goes to the model marked as data (core/outcome.untrusted), and when nothing is found that is said, never guessed.
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta, timezone

from core import outcome, web_find

# ── Google's grounded answer ─────────────────────────────────────────────────
GOOGLE_RESTS = 900                               # its quota is small and apart from the rest: once spent, it is not asked for a quarter of an hour
_google_from = [0.0]


def _gemini_search(question: str) -> str:
    from core import gemini
    if time.monotonic() < _google_from[0]:
        return ""
    try:
        answer = gemini.call(question, tier=gemini.SEARCH, config={"tools": [{"google_search": {}}]}, timeout_ms=30_000)
    except Exception as exc:
        if re.search("429|RESOURCE_EXHAUSTED", str(exc)):
            _google_from[0] = time.monotonic() + GOOGLE_RESTS
            print(f"[Arama] Google'ın arama hakkı doldu; {GOOGLE_RESTS // 60} dakika sorulmayacak")
        raise
    if answer is None:
        raise RuntimeError("no model could be reached")
    said = "".join(getattr(piece, "text", None) or "" for piece in answer.candidates[0].content.parts).strip()
    return said + _grounds(answer) if said else ""


def _from_google(question: str, what: str) -> str:
    """The grounded answer under a line that names it, "" when there is none."""
    try:
        said = _gemini_search(f"{question} Look on the live web, give the links and the dates of what you find, and never guess: say so when it cannot be checked.")
    except Exception as exc:                     # noqa: BLE001
        print(f"[Arama] Google cevap vermedi: {exc}")
        return ""
    return f"Grounded live {what}:\n{said}" if said else ""


def _grounds(response) -> str:
    """Where Google's grounded answer comes from, as it says itself."""
    out = []
    try:
        for c in getattr(response.candidates[0].grounding_metadata, "grounding_chunks", None) or ():
            web = getattr(c, "web", None)
            if web is not None and isinstance(getattr(web, "uri", None), str):
                line = f"   Source: {getattr(web, 'title', None) or ''} {web.uri}".replace("  ", " ").rstrip()
                if line not in out:
                    out.append(line)
    except (AttributeError, IndexError, TypeError) as exc:
        from core.swallowed import note
        note(exc)
    return "\n" + "\n".join(out[:6]) if out else ""


# ── the search engines ───────────────────────────────────────────────────────
def _get_ddgs():
    from ddgs import DDGS
    return DDGS


# Asked at the same moment, each on its own; the first proper answer wins. ddgs' own "auto" waits for whichever engine it
# drew, and measured on 27.12.2026 that was 8.6 s for what one of these gives in 0.4 s: one engine that hangs held every search.
FIRST_ENGINES = ("yahoo", "duckduckgo", "brave", "startpage")
LAST_ENGINES = ("auto", "mojeek")
ENOUGH, GRACE_S = 4, 0.5                         # so many real links end the race; how long the others may still add theirs
_resting: dict[str, float] = {}                   # engine -> when it is asked again


SPAN = {"day": "d", "week": "w", "month": "m", "year": "y"}


def _engine(name: str, query: str, most: int, want: dict) -> list[dict]:
    """One engine's answer; links that lead nowhere outside it are left out."""
    DDGS = _get_ddgs()
    try:
        asker = DDGS(timeout=6)
    except TypeError:
        asker = DDGS()
    with asker as ddgs:
        try:
            rows = ddgs.text(query, max_results=most, backend=name, **want)
        except TypeError:                                 # an older package knows neither engines nor places
            rows = ddgs.text(query, max_results=most)
    got = [{"title": r.get("title", ""), "snippet": r.get("body", ""), "url": r.get("href", ""), "date": r.get("date", "")}
           for r in rows or [] if str(r.get("href") or "").startswith(("http://", "https://"))]
    # An engine that takes us for a robot answers with anything ("merdiven genişliği" → a restaurant in Istanbul): such an answer is none.
    return got if sum(web_find.about(r, query) for r in got) * 2 >= len(got) else []


def _race(names, query: str, most: int, want: dict, seconds: float) -> list[list[dict]]:
    """The answers there are when the first good one has come (and a moment later), in the order they came."""
    import queue
    box: queue.Queue = queue.Queue()

    def ask(name):
        try:
            box.put((name, _engine(name, query, most, want), ""))
        except Exception as e:
            box.put((name, [], f"{type(e).__name__}: {str(e)[:100]}"))
    for name in names:
        threading.Thread(target=ask, args=(name,), daemon=True, name=f"friday-ara-{name}").start()
    got, left, end = [], set(names), time.monotonic() + seconds
    while left and (wait := end - time.monotonic()) > 0:
        try:
            name, rows, why = box.get(timeout=wait)
        except queue.Empty:
            break
        left.discard(name)
        if rows:
            _resting.pop(name, None)
            got.append(rows)
            if len(rows) >= ENOUGH:
                end = min(end, time.monotonic() + GRACE_S)
        else:
            if why and "No results" not in why:
                print(f"[Arama] {name}: {why}")
            _resting[name] = time.monotonic() + (300 if re.search(r"(?i)rate ?limit|\b(?:202|403|429)\b", why) else 60)
    if not got:                                           # hung engines rest too; after a good answer nobody knows whether the others were slow or a moment late
        for name in left:
            _resting[name] = time.monotonic() + 120
    return got


def _ddg_search(query: str, max_results: int = 6, recent: str = "") -> list[dict]:
    """Pages from the search engines: Turkey's for a Turkish question, and only new ones when `recent` (day | week | month | year) says so."""
    key = ("text", query, max_results, recent)
    kept = web_find.kept(key)
    if kept is not None:
        return [dict(r) for r in kept]
    want = {"region": "tr-tr" if web_find.turkish(query) else "us-en", **({"timelimit": SPAN[recent]} if recent in SPAN else {})}
    now = time.monotonic()
    first = [n for n in FIRST_ENGINES if _resting.get(n, 0) <= now]
    got = _race(first, query, max_results, want, 5.0) if first else []
    if not got:
        got = _race((*LAST_ENGINES, *(n for n in FIRST_ENGINES if n not in first)), query, max_results, want, 10.0)
    results = web_find.merge(got, query, max_results)
    if results:
        web_find.keep(key, [dict(r) for r in results])
    return results


def _wiki_search(query: str, max_results: int = 5) -> list[dict]:
    """The last free source: Wikipedia's own search, in Turkish and, when that knows nothing, in English."""
    import requests
    for lang in ("tr", "en"):
        site = f"https://{lang}.wikipedia.org"
        try:
            answer = requests.get(f"{site}/w/api.php", headers={"User-Agent": "FRIDAY-assistant/1.0"}, timeout=8,
                                  params={"action": "query", "list": "search", "format": "json", "utf8": 1, "srlimit": max_results, "srsearch": query})
            answer.raise_for_status()
            rows = (answer.json().get("query") or {}).get("search") or []
        except (requests.RequestException, ValueError) as exc:
            print(f"[Arama] Wikipedia ({lang}): {exc}")
            continue
        if rows:
            return [{"title": f"{row.get('title', '')} — Wikipedia", "url": f"{site}/wiki/{str(row.get('title', '')).replace(' ', '_')}",
                     "snippet": re.sub(r"<[^>]+>", "", row.get("snippet") or ""), "date": str(row.get("timestamp") or "")[:10]} for row in rows]
    return []


def _feed_news(query: str, max_results: int = 8) -> list[dict]:
    """Google News' own public feed: no key, and it knows the Turkish and Cypriot papers."""
    from email.utils import parsedate_to_datetime

    import requests
    from lxml import etree
    tr = web_find.turkish(query) or not query
    where = {"hl": "tr", "gl": "TR", "ceid": "TR:tr"} if tr else {"hl": "en-US", "gl": "US", "ceid": "US:en"}
    r = requests.get("https://news.google.com/rss" + ("/search" if query else ""), params={**({"q": query} if query else {}), **where}, headers={"User-Agent": "FRIDAY-assistant/1.0"}, timeout=6)
    r.raise_for_status()
    out = []
    for item in etree.fromstring(r.content[:3_000_000], etree.XMLParser(resolve_entities=False, no_network=True, recover=True)).iter("item"):
        source = (item.findtext("source") or "").strip()
        title = (item.findtext("title") or "").strip().removesuffix(f" - {source}")
        try:
            date = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
        except (TypeError, ValueError):
            date = ""
        if title:
            out.append({"title": title, "snippet": "", "url": (item.findtext("link") or "").strip(), "source": source, "date": date})
        if len(out) >= 40:
            break
    out.sort(key=lambda r: r["date"], reverse=True)
    return out[:max_results]


def _ddg_news(query: str, max_results: int = 8, recent: str = "") -> list[dict]:
    """News articles, not website homepages: two sources at once, the same story once, the newest first."""
    key = ("news", query, max_results, recent)
    kept = web_find.kept(key)
    if kept is not None:
        return [dict(r) for r in kept]

    def engine():
        DDGS = _get_ddgs()
        want = {"region": "tr-tr" if web_find.turkish(query) else "us-en", **({"timelimit": SPAN[recent]} if recent in ("day", "week", "month") else {})}
        with DDGS() as ddgs:
            try:
                rows = ddgs.news(query, max_results=max_results, **want)
            except TypeError:
                rows = ddgs.news(query, max_results=max_results)
            return [{"title": r.get("title", ""), "snippet": r.get("body", ""), "url": r.get("url", ""), "source": r.get("source", ""), "date": str(r.get("date") or "")} for r in rows or []]
    found = _together({"engine": engine, "feed": lambda: _feed_news(query, max_results)}, 4.0)
    rows, seen = [], []
    for r in found.get("engine", []) + found.get("feed", []):
        words = set(web_find.stems(r["title"]))
        if not words or any(len(words & s) >= 0.7 * min(len(words), len(s)) for s in seen):
            continue                                      # the same story from another paper
        seen.append(words)
        rows.append(r)
    rows = _fresh(rows, recent)
    rows.sort(key=lambda r: _day(r["date"]) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    if not rows:
        return _ddg_search(query, max_results=max_results)
    web_find.keep(key, [dict(r) for r in rows[:max_results]])
    return rows[:max_results]


def _day(text: str):
    try:
        d = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _fresh(rows: list[dict], recent: str) -> list[dict]:
    """What is certainly older than asked for goes; what has no date stays and says so."""
    days = {"day": 1.5, "week": 7.5, "month": 31, "year": 366}.get(recent)
    if not days:
        return rows
    edge = datetime.now(timezone.utc) - timedelta(days=days)
    return [r for r in rows if (d := _day(r.get("date", ""))) is None or d >= edge]


def _together(jobs: dict, seconds: float) -> dict:
    """Every job at the same time; what is ready in `seconds`, by name. One that fails says why and is left out."""
    from concurrent.futures import ThreadPoolExecutor, wait
    if not jobs:
        return {}
    pool = ThreadPoolExecutor(len(jobs), thread_name_prefix="friday-search")
    asked = {pool.submit(fn): name for name, fn in jobs.items()}
    done, _late = wait(asked, timeout=seconds)
    pool.shutdown(wait=False, cancel_futures=True)
    out = {}
    for f in done:
        try:
            out[asked[f]] = f.result() or []
        except Exception as e:
            print(f"[Arama] {asked[f]}: {type(e).__name__}: {str(e)[:120]}")
    return out


# ── how it is handed over ────────────────────────────────────────────────────
def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="minutes")


def _format_ddg(query: str, results: list[dict]) -> str:
    """Each result with what its page says, for the model."""
    if not results:
        return "No results found for: " + query
    out = [f"Live web search performed at {_now()}: {query}", "Found now does not mean written today: go by each source's own date, and make up nothing that is missing or contradicts itself.", ""]
    for n, row in enumerate(results, 1):
        said = "From the page itself:\n   " + row["said"].replace("\n", "\n   ") if row.get("said") else row.get("snippet")
        lines = [said, row.get("prices") and f"Prices shown there: {', '.join(row['prices'])}", row.get("date") and f"Published: {row['date']}", row.get("url") and f"Source: {row['url']}"]
        out += [f"{n}. {row.get('title') or '-'}", *(f"   {line}" for line in lines if line), ""]
    return "\n".join(out).strip()


def _format_news(query: str, results: list[dict]) -> str:
    rows = [row for row in results if row.get("title")]
    if not rows:
        return f"No news found for: {query}"
    out = [f"Live news results retrieved at {_now()}: {query}", "Go by each story's own date: some may be old.", ""]
    for n, row in enumerate(rows, 1):
        lines = [(row.get("snippet") or "")[:140], row.get("date") and f"Published: {row['date']}", row.get("url")]
        out += [f"{n}. {row['title']}" + (f"  [{row['source']}]" if row.get("source") else ""), *(f"   {line}" for line in lines if line), ""]
    return "\n".join(out).strip()


# ── the six ways ─────────────────────────────────────────────────────────────
READ_S, READ_DEEP_S = 3.0, 9.0                    # how long the user waits for pages: in talk, and when he asked for research


def _read_pages(rows: list[dict], query: str, pages: int, seconds: float, most: int = 1100) -> int:
    return web_find.read(rows, query, pages, seconds, most)


def _asked(query: str, n: int, recent: str = "") -> list[dict]:
    return _ddg_search(query, max_results=n, **({"recent": recent} if recent else {}))


def _search(query: str, recent: str = "") -> str:
    """The first pages are opened too, not only their two lines."""
    results = web_find.merge([_asked(query, 8, recent)], query, 6)
    if not results and recent:                   # nothing that new: say what there is, with its dates
        results = web_find.merge([_asked(query, 8)], query, 6)
    if results:
        _read_pages(results, query, 2, READ_S, 900)
        return _format_ddg(query, results)
    if said := _from_google(f"Answer from a live web search: {query}.", "web lookup"):
        return said
    known = _wiki_search(query)
    return _format_ddg(query, known) if known else f"No verified current search results available for: {query}"


def _page(url: str, query: str = "") -> str:
    """One page or PDF the user named, read from the site now."""
    from core.tasks import web as pages
    try:
        doc = pages.fetch_document(url if "://" in url else f"https://{url}")
    except (pages.Refused, pages.FetchError) as e:
        raise LookupError(str(e)) from None
    text = doc["text"]
    cut = len(text) > 9000
    if cut:
        text = web_find.passages(text, query, 8000) if query else text[:9000]
    head = [f"Page read now: {doc['url']}", f"Title: {doc.get('title') or '-'}"] + [f"{k}: {doc[v]}" for k, v in (("Published", "published"), ("Author", "author")) if doc.get(v)]
    return "\n".join(head) + "\n\n" + text + (f"\n\n[Only a part: the page has {len(doc['text'])} letters. Say so if the answer may be in the rest.]" if cut else "")


def _news(query: str, recent: str = "") -> str:
    """The papers' own feeds and the engines' news; Google only when both are silent, because every start of the app asks for the news."""
    topic = query or "son dakika"
    rows = _together({"haber": lambda: _ddg_news(topic, max_results=8, **({"recent": recent} if recent else {}))}, 7.0).get("haber")
    if rows:
        return _format_news(topic, rows)
    said = _together({"google": lambda: _from_google(f"The latest news about {query}." if query else "The top news of the world today.", "news lookup")}, 6.0).get("google")
    return said or f"No news found for: {query}"


def _angles(query: str) -> list[str]:
    """The question asked in other words too (once in English): one wording finds one half of what there is. The question itself when no model answers in time."""
    def ask():
        from core import gemini
        got = gemini.as_json("Give 3 short web search queries that together answer this question. Different angles, not synonyms; at least one in English, "
                             f"and one that would find an official or primary source. JSON list of strings only.\nQuestion: {query[:400]}", timeout_ms=10_000)
        return [" ".join(str(q).split())[:160] for q in got if isinstance(q, str) and q.strip()][:3] if isinstance(got, list) else []
    more = _together({"angles": ask}, 5.0).get("angles") or []
    return list(dict.fromkeys([query, *more]))


def _research(query: str, recent: str = "") -> str:
    """Several questions at once, the pages behind the answers read, and only what they say handed over."""
    angles = _angles(query)
    found = _together({q: (lambda q=q: _asked(q, 8, recent)) for q in angles}, 9.0)
    results = web_find.merge([found.get(q, []) for q in angles], query, 9)
    if results:
        read = _read_pages(results, " ".join(angles), 6, READ_DEEP_S, 1700)
        note = ("Compare what they say; where two sources differ, say both and which is newer or official. Give the source of each number." if read
                else "No page could be opened: these are only the search engine's own lines, so say that the pages themselves were not read.")
        return _format_ddg(query, results) + f"\n\nAlso searched: {'; '.join(angles[1:]) or '-'}\nPages opened and read: {read} of {len(results)}. {note}"
    if said := _from_google(f"Research this thoroughly: {query}.", "web research"):
        return said
    known = _wiki_search(query, max_results=8)
    if known:
        _read_pages(known, query, 3, READ_DEEP_S, 1700)
    return _format_ddg(query, known) if known else f"No verified current research sources available for: {query}"


def _price(query: str) -> str:
    """Amounts that stand on a page now, each with the page it stands on."""
    in_turkish = web_find.turkish(query) or not re.search(r"(?i)\b(?:price|buy|cost)\b", query)
    ask = f"{query}{' fiyat' if in_turkish else ''} {datetime.now().year}"
    results = web_find.merge([_asked(ask, 9)], query, 8) or web_find.merge([_asked(f"{query} fiyatı", 9)], query, 8)
    if not results:
        return _from_google(f"What {query} is sold for at the moment, with the seller.", "price search") or f"No verified current prices available for: {query}"
    _read_pages(results, f"{query} fiyat", 4, READ_S + 1.5, 700)
    for row in results:
        row["prices"] = web_find.prices(row)
    results.sort(key=lambda row: not row["prices"])
    return _format_ddg(query, results) + "\n\n" + (
        "A price counts only for the size, brand and unit named beside it, and may be an old listing: say the shop and that it should be checked there." if results[0]["prices"]
        else "No source shows an amount: say that no price was found; do not estimate one.")


def _compare(items: list[str], aspect: str) -> str:
    """Each thing looked for by itself, its pages read, and set one under the other."""
    things = [str(item).strip() for item in items if str(item).strip()][:8]
    ask = {thing: thing if aspect.lower() == "general" else f"{thing} {aspect}" for thing in things}
    found = _together({thing: (lambda words=words: _asked(words, 5)) for thing, words in ask.items()}, 9.0)
    best = {thing: rows for thing in things if (rows := web_find.merge([found.get(thing, [])], ask[thing], 3))}
    if not best:
        return _from_google(f"Compare {', '.join(things)} by {aspect}.", "comparison") or "No verified current sources available for this comparison."
    _together({thing: (lambda thing=thing: [_read_pages(best[thing], ask[thing], 2, READ_S + 1, 700)]) for thing in best}, READ_S + 2)
    return f"Live comparison by {aspect}, one thing after the other.\n\n" + "\n\n".join(
        f"▸ {thing}\n" + (_format_ddg(ask[thing], best[thing]) if thing in best else "No source was found for this one: say so.") for thing in things)


_NOTHING = ("No verified current", "No news found", "No results found")


def web_search(parameters: dict, player=None) -> str:
    wish = parameters or {}
    said = {name: str(wish.get(name) or "").strip() for name in ("query", "mode", "aspect", "recent", "url", "site")}
    query, url, items = said["query"], said["url"], [str(i) for i in (wish.get("items") or []) if isinstance(i, (str, int, float)) and str(i).strip()]
    recent = said["recent"].lower() if said["recent"].lower() in SPAN else ""
    mode = "read" if url else "compare" if items else said["mode"].lower() or "search"
    if mode == "read" and not url:
        return "Which page? Give its address in url."
    if not (query or items or url or mode == "news"):
        return "What should be searched for?"
    site = web_find.host_of("https://" + re.sub(r"^https?://", "", said["site"]))
    if query and "." in site:
        query += f" site:{site}"
    about = url or query or ", ".join(map(str, items))
    print(f"[Arama] {mode}: {about}")
    ways = {"read": lambda: _page(url, query), "compare": lambda: _compare(items, said["aspect"] or "general"), "news": lambda: _news(query, recent),
            "research": lambda: _research(query, recent), "price": lambda: _price(query)}
    try:
        found = ways[mode]() if mode in ways and (items or mode != "compare") else _search(query, recent)
    except LookupError as exc:
        return outcome.failed("web_search", f"the page could not be read: {exc}. Say so; do not tell what it might say.", query=about)
    except Exception as exc:                     # noqa: BLE001
        print(f"[Arama] {type(exc).__name__}: {exc}")
        return outcome.failed("web_search", f"the search failed: {exc}", query=about)
    if not found or found.startswith(_NOTHING):   # nothing found is no evidence: no answer may be made up out of it
        return outcome.failed("web_search", "Güncel kaynak bulunamadı; tarih, fiyat veya sonucu tahmin etmeyin.", query=about)
    return outcome.untrusted("web", found)


TOOL = {
    "name": "web_search",
    "description": "Searches the web. Use for ANY question about current facts, events, prices, or topics — always prefer this over guessing. The pages behind the results are opened and what they say comes with them. Write the query in the user's language, with the words a page would use. Modes: 'search' (default), 'news' (latest headlines on a topic; query may be empty for the day's news), 'research' (several searches at once, up to six pages read: 'araştır', 'detaylı bak'), 'price' (product cost lookup), 'compare' (side-by-side comparison of items), 'read' (one page or PDF the user names: url, and query for what to look for in it).",
    "parameters": {"type": "OBJECT", "required": [], "properties": {
        "query": {"type": "STRING", "description": "What to look for"},
        "mode": {"type": "STRING", "description": "search | news | research | price | compare | read"},
        "url": {"type": "STRING", "description": "read: the page's address, as the user or an earlier result gave it"},
        "recent": {"type": "STRING", "description": "Only what is this new: day | week | month | year. Only when the user wants new things ('bugünkü', 'bu haftaki')"},
        "site": {"type": "STRING", "description": "Only this site ('mevzuat.gov.tr'de ara'), e.g. mevzuat.gov.tr"},
        "items": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "compare: the things to compare"},
        "aspect": {"type": "STRING", "description": "compare: by what (price, specs, reviews, features…)"},
    }},
    "handler": web_search,
}
