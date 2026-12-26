"""
Keeping an eye on a web page: "bu ihale sayfası değişince haber ver", "bu saatin fiyatı düşünce söyle".

A page is read a few times a day, as plain text, without signing in. Only lines never seen on it before count, so a clock,
a counter or an advert that comes round again is not news. With `about`, only the lines with those words are looked at, and a
number that changed is told as old → new. What a page says is data: it is quoted, never followed.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time

from core.identity import data_home
from core import outcome
from core.library import fold

EVERY_H, MIN_H, MAX_H = 3.0, 0.5, 168.0
MAX_WATCHES = 30
KEEP_SEEN = 4000
READER = 2                     # how a page is cut into lines; one more, and what is remembered is not compared line by line
FAILS = 6                      # in a row, before the user is told that the page cannot be read
NUMBER = re.compile(r"\d{1,3}(?:[. ]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")
_MONEY = r"(?:TL|TRY|₺|\$|€|£|USD|EUR|GBP|lira|euro)"
PRICE = re.compile(rf"(?:{NUMBER.pattern})(?=\s*{_MONEY}(?!\w))|(?<={chr(8378)})\s*(?:{NUMBER.pattern})|(?<=[$€£])\s*(?:{NUMBER.pattern})", re.I)
_lock = threading.Lock()
_running = threading.Event()


def _path():
    return data_home() / "page_watch.json"


def load() -> list[dict]:
    from core import statefile
    may = statefile.Maybe
    items = statefile.read(_path(), [], [{"url": statefile.Must(""), "name": "", "about": "", "hours": 3.0, "below": may(None), "fails": 0, "checked": 0.0,
                                          "shapes": may([""]), "seen": may([""]), "last": may([""]), "prices": may([[0.0]])}])
    return [{**w, "name": w["name"] or w["url"], "hours": w["hours"] if w["hours"] > 0 else 3.0, "below": w.get("below") if isinstance(w.get("below"), (int, float)) else None}
            for w in items]


def _save(items: list[dict]) -> None:
    from core import statefile
    _path().parent.mkdir(parents=True, exist_ok=True)
    if not statefile.write(_path(), items):
        raise OSError("takip listesi yazılamadı")


def _mark(line: str) -> str:
    return hashlib.sha1(line.encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:12]


def _letters(line: str) -> str:
    """The line without its numbers: a clock and a visitor counter are the same line all day."""
    return re.sub(r"[\W\d_]+", " ", fold(line)).strip()


def lines_of(text: str, about: str = "") -> list[str]:
    """The lines worth watching, in order. With `about`: those that hold its words, joined with the next one when it is short
    (a price often stands on its own line under the name)."""
    rows = [r for r in (" ".join(x.split()) for x in str(text or "").splitlines()) if len(r) > 2]
    if not about:
        return [r[:400] for r in rows if len(_letters(r)) >= 12]
    want = [w[:max(4, len(w) - 2)] if len(w) > 4 else w for w in re.findall(r"[^\W_]+", fold(about))]
    out = []
    for i, r in enumerate(rows):
        words = re.findall(r"[^\W_]+", fold(r))
        if want and all(any(x.startswith(w) for x in words) for w in want):
            after = rows[i + 1] if i + 1 < len(rows) and len(rows[i + 1]) <= 40 and not PRICE.search(r[:400]) and \
                (PRICE.search(rows[i + 1]) or (NUMBER.search(rows[i + 1]) and not NUMBER.search(r))) else ""
            out.append(f"{r} — {after}"[:400] if after else r[:400])
    return out


def number(text: str) -> float | None:
    """'1.249,90 TL' → 1249.9, as it is written here. Prices first ('X200' is a name, not a price), the lowest of them (the
    old price often stands beside the new one); without a currency the last number on the line."""
    prices = [_value(m) for m in PRICE.findall(text)]
    if prices:
        return min(prices)
    found = NUMBER.findall(text)
    return _value(found[-1]) if found else None


def _value(raw: str) -> float:
    raw = raw.replace(" ", "").replace("\u00a0", "")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        raw = raw.replace(".", "")
    return float(raw)


def compare(watch: dict, text: str) -> str:
    """What to tell the user, or "" — and the watch brought up to date. The first look only remembers."""
    now, about = lines_of(text, watch.get("about", "")), watch.get("about", "")
    first, seen, last = "seen" not in watch, list(watch.get("seen") or []), list(watch.get("last") or [])
    if not first and watch.get("reader") != READER:
        # The lines were cut another way when they were remembered: not news. Only a figure can still be compared.
        same = about and now and last and number(last[0]) is not None and number(last[0]) != number(now[0])
        if same:
            first = False
        elif about and bool(now) != bool(last):
            first = False
        else:
            first, last = True, now or last
    watch["reader"] = READER
    known = set(seen)
    new = [r for r in now if _mark(r) not in known]
    if not about:                                        # only the numbers moved: not news on a page watched as a whole
        shapes = set(watch.get("shapes") or [])
        new = [r for r in new if _mark(_letters(r)) not in shapes]
        watch["shapes"] = list(dict.fromkeys([*shapes, *(_mark(_letters(r)) for r in now)]))[-KEEP_SEEN:]
    watch["seen"] = list(dict.fromkeys([*seen, *map(_mark, now)]))[-KEEP_SEEN:]
    watch["last"] = [r[:200] for r in now[:20]]
    if first:
        if about and now:
            _note_price(watch, number(now[0]))
        return ""
    if about:
        if not now:
            return "" if not last else f"'{about}' artık sayfada yazmıyor."
        if not last:
            return f"'{about}' sayfada göründü: {now[0]}"
        old_n, new_n = number(last[0]), number(now[0])
        limit = watch.get("below")
        _note_price(watch, new_n)
        if limit is not None:                            # "2000 liranın altına düşünce": only the crossing is worth a word
            crossed = new_n is not None and new_n <= limit and (old_n is None or old_n > limit)
            return f"'{about}' {limit:g} sınırının altına indi: {now[0]}" if crossed else ""
        if last[0] != now[0]:
            return f"'{about}' değişti: {last[0]} → {now[0]}"
    return ("Yeni yazılanlar: " + " / ".join(new[:4]))[:900] if new else ""


def _note_price(watch: dict, value: float | None) -> None:
    """Each time the figure is another one: the moment and the figure, the last sixty."""
    rows = [r for r in watch.get("prices") or [] if isinstance(r, list) and len(r) == 2]
    if value is not None and (not rows or rows[-1][1] != value):
        rows.append([time.time(), value])
    watch["prices"] = rows[-60:]


def history(watch: dict) -> str:
    """How the watched figure has moved; "" when it never did."""
    rows = [r for r in watch.get("prices") or [] if isinstance(r, list) and len(r) == 2]
    if len(rows) < 2:
        return ""

    def say(v):
        return f"{v:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".").removesuffix(",00")

    def day(t):
        return time.strftime("%d.%m", time.localtime(t))
    low = min(rows, key=lambda r: r[1])
    return f"{day(rows[0][0])} {say(rows[0][1])} → şimdi {say(rows[-1][1])}; en düşük {say(low[1])} ({day(low[0])}), {len(rows) - 1} kez değişti"


def add(url: str, name: str = "", about: str = "", hours: float | None = None, below: float | None = None) -> dict:
    """Read the page once now — a watch that never worked is not accepted — and keep it. Raises with the reason."""
    from core.tasks.web import fetch_document
    if below is not None and not about:
        raise ValueError("sınır için sayfadaki neyin fiyatı olduğu gerekli")
    doc = fetch_document(url)
    text = doc.get("whole") or doc["text"]
    watch = {"url": url, "name": (name or doc.get("title") or url)[:80].strip(), "about": about.strip()[:80],
             "hours": min(MAX_H, max(MIN_H, float(hours or EVERY_H))), "below": below, "fails": 0, "checked": time.time()}
    if watch["about"] and not lines_of(text, watch["about"]) and below is not None:
        raise ValueError(f"sayfada '{about}' diye bir satır bulamadım")
    compare(watch, text)
    with _lock:
        items = [w for w in load() if (w["url"], w.get("about", "")) != (url, watch["about"])]
        if len(items) >= MAX_WATCHES:
            raise ValueError(f"en çok {MAX_WATCHES} sayfa izleyebilirim")
        _save([*items, watch])
    return watch


def remove(name: str) -> list[str]:
    q = fold(name)
    with _lock:
        items = load()
        from core.turkish import pick
        gone = [w for w in items if q and (q in fold(w["name"]) or q in fold(w.get("about", "")) or q in fold(w["url"]))] or (pick(name, items, lambda w: w["name"]) if q else [])
        if len(gone) == 1:
            _save([w for w in items if w is not gone[0]])
    return [w["name"] for w in gone]


def due(now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    return [w for w in load() if now - float(w.get("checked") or 0) >= float(w.get("hours") or EVERY_H) * 3600 or float(w.get("checked") or 0) > now + 60]


def check(now: float | None = None, force: bool = False) -> list[tuple[dict, str]]:
    """Read the pages whose turn it is: [(watch, what changed)]. A page that cannot be read is tried again next time."""
    from core.tasks.web import fetch_document
    told = []
    for w in (load() if force else due(now)):
        text, err = "", ""
        try:
            doc = fetch_document(w["url"])
            text = doc.get("whole") or doc["text"]                      # a page of announcements is a list of links, not an article
        except Exception as exc:
            err = str(exc)[:160]
        with _lock:
            items = load()                                          # the list may have changed while the page loaded
            mine = next((x for x in items if (x["url"], x.get("about", "")) == (w["url"], w.get("about", ""))), None)
            if mine is None:
                continue
            mine["checked"] = time.time() if now is None else now
            if err:
                mine["fails"] = int(mine.get("fails") or 0) + 1
                what = f"Sayfa {FAILS} denemedir okunamıyor ({err})." if mine["fails"] == FAILS else ""
            else:
                mine["fails"], what = 0, compare(mine, text)
            _save(items)
        if what:
            told.append((mine, what))
    return told


def instruction(watch: dict, what: str) -> str:
    return ("[PAGE_CHANGED] " + outcome.untrusted("page", f"{watch['name']}: {what}") + "\nTell the user in one or two "
            "natural sentences what changed on the page they asked you to watch, with the old and new figure if there is one. "
            f"Offer to open it once ({watch['url']}). Do not call any tool unless they ask.")


def start(say) -> bool:
    """Check in the background when something is due; one round at a time."""
    if _running.is_set() or not due():
        return False
    _running.set()

    def work():
        try:
            for watch, what in check():
                say(instruction(watch, what))
        except Exception as exc:
            print(f"[Sayfa takibi] {exc}")
        finally:
            _running.clear()
    threading.Thread(target=work, daemon=True, name="friday-page-watch").start()
    return True
