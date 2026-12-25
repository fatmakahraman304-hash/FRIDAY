"""
The bibliography of a paper or a thesis, in APA 7: from a DOI, an ISBN, a web page, or what the user says.

Every field comes from the publisher's own record (Crossref), the library's (Open Library), the page itself or the user. What none
of them gives is left out and named, never filled in. Kept on this computer, one list for each piece of work.
"""
from __future__ import annotations

import re
import threading
import unicodedata
import uuid
from datetime import date
from urllib.parse import quote, urlencode, urlsplit

from core.deadlines import MONTHS
from core.library import fold

MOST = 500
DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.I)
_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "dos", "du", "la", "le", "el", "al", "bin", "ten", "ter"}
_ABC = {c: i for i, c in enumerate("0123456789abcçdefgğhıijklmnoöpqrsştuüvwxyz")}
_lock = threading.RLock()


class SourceError(ValueError):
    """Said to the user as it is."""


def _path():
    from core.identity import data_home
    return data_home() / "sources.json"


def load() -> dict[str, list[dict]]:
    from core import statefile
    who = [{"family": statefile.Must(""), "given": ""}]
    return statefile.read(_path(), {}, {"*": [{"title": statefile.Must(""), "kind": "book", "authors": who, "editors": who, "year": statefile.Maybe(None),
                                               **dict.fromkeys(("journal", "volume", "issue", "pages", "publisher", "doi", "isbn", "url"), "")}]})


def _save(data: dict) -> None:
    from core import statefile
    if not statefile.write(_path(), data):
        raise SourceError("kaynak listesi yazılamadı")


def clean(value, most=400) -> str:
    text = re.sub(r"<[^>]{1,40}>", "", str(value or "") if not isinstance(value, (dict, list)) else "")
    return " ".join("".join(c for c in text if unicodedata.category(c)[0] != "C" or c in "\n\t").split())[:most]


# ── where the fields come from ────────────────────────────────────────────────
def split_name(name: str) -> dict:
    """'Peter Zumthor' and 'Zumthor, Peter' → the same; 'Le Corbusier' and an office stay whole when written with quotes or without a first name."""
    name = clean(name, 120)
    if "," in name:
        family, _, given = name.partition(",")
        return {"family": family.strip(), "given": given.strip()}
    words = name.split()
    if len(words) < 2 or name.casefold() in ("le corbusier",) or re.search(r"(?i)\b(bakanlığı|üniversitesi|enstitüsü|odası|belediyesi|birliği|kurumu|derneği|vakfı|şirketi|office|university|institute|ministry|association|group|architects)\b", name):
        return {"family": name, "given": "", "whole": True}
    k = len(words) - 1
    while k > 1 and words[k - 1].casefold() in _PARTICLES:
        k -= 1
    return {"family": " ".join(words[k:]), "given": " ".join(words[:k])}


def from_crossref(m: dict) -> dict:
    def first(key):
        v = m.get(key)
        return clean(v[0] if isinstance(v, list) and v else v if isinstance(v, str) else "")

    def people(key):
        out = []
        for a in m.get(key) or []:
            if isinstance(a, dict) and clean(a.get("family")):
                out.append({"family": clean(a["family"], 80), "given": clean(a.get("given"), 80)})
            elif isinstance(a, dict) and clean(a.get("name")):
                out.append({"family": clean(a["name"], 120), "given": "", "whole": True})
        return out
    try:
        year = int(m["issued"]["date-parts"][0][0])
    except (KeyError, IndexError, TypeError, ValueError):
        year = None
    kind = str(m.get("type") or "")
    title, sub = first("title"), first("subtitle")
    return {"kind": "book" if kind in ("book", "monograph", "edited-book", "reference-book") else "chapter" if kind == "book-chapter" else "article",
            "title": f"{title}: {sub}" if sub and fold(sub) not in fold(title) else title, "authors": people("author") or people("editor"), "editors": people("editor") if people("author") else [],
            "year": year, "journal": first("container-title"), "volume": clean(m.get("volume"), 20), "issue": clean(m.get("issue"), 20),
            "pages": clean(m.get("page") or m.get("article-number"), 30), "publisher": clean(m.get("publisher"), 120), "doi": clean(m.get("DOI"), 200)}


def by_doi(doi: str) -> dict:
    import urllib.error

    from core import open_data
    m = DOI.search(doi)
    if not m:
        raise SourceError("bu bir DOI değil; 10. ile başlar")
    try:
        data = open_data._get("https://api.crossref.org/works/" + quote(m[0].rstrip(".,;)"), safe="/"))
    except urllib.error.HTTPError as exc:
        raise SourceError("bu DOI kayıtlarda yok" if exc.code == 404 else f"kaynak kaydı alınamadı ({exc.code})") from None
    except Exception as exc:
        raise SourceError(f"kaynak kaydına ulaşılamadı ({type(exc).__name__})") from None
    got = from_crossref(data.get("message") if isinstance(data.get("message"), dict) else {})
    if not got["title"]:
        raise SourceError("kayıtta başlık yok")
    return got


def isbn(text: str) -> str:
    """The thirteen or ten figures when they add up; ''."""
    s = re.sub(r"[\s-]", "", str(text or "")).upper()
    if re.fullmatch(r"\d{13}", s):
        return s if sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(s)) % 10 == 0 else ""
    if re.fullmatch(r"\d{9}[\dX]", s):
        return s if sum((10 if c == "X" else int(c)) * (10 - i) for i, c in enumerate(s)) % 11 == 0 else ""
    return ""


def by_isbn(text: str) -> dict:
    from core import open_data
    code = isbn(text)
    if not code:
        raise SourceError("ISBN tutmuyor; bir rakam yanlış okunmuş olabilir")
    try:
        data = open_data._get("https://openlibrary.org/api/books?" + urlencode({"bibkeys": f"ISBN:{code}", "jscmd": "data", "format": "json"}))
    except Exception as exc:
        raise SourceError(f"kitap kaydına ulaşılamadı ({type(exc).__name__})") from None
    b = data.get(f"ISBN:{code}") if isinstance(data, dict) else None
    if not isinstance(b, dict) or not clean(b.get("title")):
        raise SourceError("bu ISBN kayıtlarda yok; başlığı, yazarı, yılı ve yayınevini sen söyle")
    year = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(b.get("publish_date") or ""))
    title, sub = clean(b["title"]), clean(b.get("subtitle"))
    return {"kind": "book", "title": f"{title}: {sub}" if sub else title, "authors": [split_name(a["name"]) for a in b.get("authors") or [] if isinstance(a, dict) and clean(a.get("name"))],
            "year": int(year[0]) if year else None, "publisher": clean(next((x.get("name") for x in b.get("publishers") or [] if isinstance(x, dict)), ""), 120), "isbn": code}


def by_url(url: str) -> dict:
    from core.tasks.web import fetch_document
    url = url if "://" in url else "https://" + url
    try:
        doc = fetch_document(url)
    except Exception as exc:
        raise SourceError(f"sayfa okunamadı: {str(exc)[:120]}") from None
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    title = clean(doc.get("title"), 300)
    if not title:
        raise SourceError("sayfanın başlığı yok; başlığı sen söyle")
    who, year = clean(doc.get("author"), 80), re.search(r"\b(?:19|20)\d\d\b", str(doc.get("published") or ""))
    # Only a person's name as the page itself gives it: "Haber Merkezi", an address or the site's own name is no author.
    person = re.fullmatch(r"[^\W\d_][\w.'’-]*(?: [^\W\d_][\w.'’-]*){1,3}", who) and not re.search(r"(?i)merkez|editör|editor|redaksiyon|staff|admin|haber|ajans|team|news|desk", who) and who.casefold().replace(" ", "") not in host
    return {"kind": "web", "title": title, "authors": [split_name(who)] if person else [], "year": int(year[0]) if year else None, "site": host, "url": url, "seen": date.today().isoformat()}


def search(words: str) -> list[dict]:
    from core import open_data
    try:
        data = open_data._get("https://api.crossref.org/works?" + urlencode({"query.bibliographic": words[:300], "rows": 5}))
        items = data["message"]["items"]
    except Exception as exc:
        raise SourceError(f"kaynak aramasına ulaşılamadı ({type(exc).__name__})") from None
    return [s for s in (from_crossref(i) for i in items if isinstance(i, dict)) if s["title"]]


# ── APA 7 ─────────────────────────────────────────────────────────────────────
def initials(given: str) -> str:
    out = []
    for word in re.sub(r"(?<=\w)\.(?=[^\W\d_])", ". ", given).split():       # "J.R." are two names
        bits = [b for b in re.split(r"[-‐]", word) if b]
        out.append("-".join(("İ" if b[0] == "i" else b[0].upper()) + "." for b in bits))
    return " ".join(x for x in out if x)


def _people(authors: list[dict], last: str) -> str:
    names = [a["family"] + (f", {initials(a['given'])}" if a.get("given") else "") for a in authors]
    if len(names) > 20:
        return ", ".join(names[:19]) + ", … " + names[-1]
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + ("," if last == "&" else "") + f" {last} {names[-1]}"


def _stop(text: str) -> str:
    return text if text.endswith((".", "?", "!")) else text + "."


def _titled(title: str, slanted: bool) -> list[tuple[str, bool]]:
    """The title and its full stop, which does not lean with it."""
    return [(title, slanted), (_stop(title)[len(title):], False)]


def _year(s: dict, english: bool, letter: str = "") -> str:
    return f"{s['year']}{letter}" if s.get("year") else ("n.d." if english else "t.y.") + (f"-{letter}" if letter else "")


def entry(s: dict, english: bool = False, letter: str = "") -> list[tuple[str, bool]]:
    """[(text, italic)]"""
    last, year = "&" if english else "ve", _year(s, english, letter)
    kind, out = s.get("kind"), []
    who = _people(s.get("authors") or [], last)
    title = s["title"].rstrip(".") if not s["title"].endswith("...") else s["title"]
    slanted = kind in ("book", "web")
    if who:
        out += [(f"{_stop(who)} ({year}). ", False), *_titled(title, slanted)]
    else:                                                      # without an author the title takes its place
        out += [*_titled(title, slanted), (f" ({year}).", False)]
    if kind == "article" and s.get("journal"):
        out += [(" ", False), (s["journal"], True)]
        if s.get("volume"):
            out += [(", ", False), (s["volume"], True)]
        out.append((((f"({s['issue']})" if s.get("volume") else f", ({s['issue']})") if s.get("issue") else "") + (f", {s['pages'].replace('-', '–')}" if s.get("pages") else "") + ".", False))
    elif kind == "chapter":
        eds = s.get("editors") or []
        names = [f"{initials(e['given'])} {e['family']}".strip() for e in eds]
        both = names[0] if len(names) == 1 else (", ".join(names[:-1]) + ("," if english and len(names) > 2 else "") + f" {last} {names[-1]}") if names else ""
        named = "" if not eds else (both + ((" (Eds.), " if len(eds) > 1 else " (Ed.), ") if english else " (Ed.), "))
        out += [(" In " if english else " ", False), (named, False), (s.get("journal") or "", True)]
        out.append((("" if english else " içinde") + (f" ({'pp.' if english else 'ss.'} {s['pages'].replace('-', '–')})" if s.get("pages") else "") + "." + (f" {s['publisher']}." if s.get("publisher") else ""), False))
    elif kind == "web":
        if s.get("site") and fold(s["site"]) != fold(who.rstrip(".")):   # an office writing on its own page is not named twice
            out.append((f" {s['site']}.", False))
        d = date.fromisoformat(s["seen"]) if s.get("seen") else None
        if d and not s.get("year"):
            out.append((f" Retrieved {d:%B} {d.day}, {d.year}, from {s['url']}" if english else f" {d.day} {MONTHS[d.month - 1]} {d.year} tarihinde {s['url']} adresinden erişildi.", False))
        elif s.get("url"):
            out.append((f" {s['url']}", False))
    elif s.get("publisher"):
        out.append((f" {_stop(s['publisher'])}", False))
    if s.get("doi"):
        out.append((f" https://doi.org/{s['doi']}", False))
    return [(t, i) for t, i in out if t]


def plain(parts: list[tuple[str, bool]]) -> str:
    return re.sub(r"\s+", " ", "".join(t for t, _ in parts)).strip()


_SMALL = {"a", "an", "the", "and", "or", "but", "nor", "for", "of", "in", "on", "at", "to", "by", "as", "up", "off", "per", "via"}


def _short(s: dict, english: bool) -> str:
    """The title standing for a missing author: its first words; that of an article, a chapter or a page part in quotation marks."""
    words = re.split(r"[:?!.]\s", s["title"].rstrip("."))[0].split()
    if english and words[1:] and words[0].lower() in ("the", "a", "an"):
        words = words[1:]
    text = " ".join(w if not english or i and w.lower() in _SMALL else w[:1].upper() + w[1:] for i, w in enumerate(words[:4]))
    return text if s.get("kind") in ("book", "web") else f"“{text},”" if english else f"“{text}”"


def inline(s: dict, english: bool = False, letter: str = "", among: list[dict] | tuple = ()) -> str:
    """The one inside the text: (Zumthor, 2006), (Yılmaz ve Kaya, 2020), (Yılmaz vd., 2020). Two first authors of one surname `among` the list are told
    apart by their initials: (A. Yılmaz, 2020)."""
    names = [a["family"] for a in s.get("authors") or []]
    if names and s["authors"][0].get("given"):
        mine = s["authors"][0]
        for x in among:
            other = (x.get("authors") or [{}])[0]
            if other.get("given") and fold(other["family"]) == fold(mine["family"]) and fold(initials(other["given"])) != fold(initials(mine["given"])):
                names[0] = f"{initials(mine['given'])} {names[0]}"
                break
    who = names[0] if len(names) == 1 else f"{names[0]} {'&' if english else 've'} {names[1]}" if len(names) == 2 else f"{names[0]} {'et al.' if english else 'vd.'}" if names else \
        _short(s, english)
    return f"({who}{'' if who.endswith(',”') else ','} {_year(s, english, letter)})"


def _order(text: str):
    low = text.replace("I", "ı").replace("İ", "i").lower()
    low = "".join(c if c in _ABC else unicodedata.normalize("NFKD", c)[0] for c in low)
    return [_ABC.get(c, -1) for c in low]


def ordered(items: list[dict]) -> list[tuple[dict, str]]:
    """[(source, 'a' / 'b' / '')] in Turkish alphabetical order; the same authors in the same year are told apart by a letter."""
    def key(s):
        who = " ".join(f"{a['family']} {a.get('given', '')}" for a in s.get("authors") or []) or s["title"]
        return _order(who), s.get("year") or 0, _order(s["title"])
    rows, out = sorted(items, key=key), []

    def same(s):
        names = [(fold(a["family"]), fold(initials(a.get("given", "")))) for a in s.get("authors") or []]
        return (tuple(names), s.get("year")) if names else None
    for i, s in enumerate(rows):
        twins = [j for j, x in enumerate(rows) if same(s) is not None and same(x) == same(s)]
        out.append((s, "abcdefghijklmnopqrstuvwxyz"[twins.index(i) % 26] if len(twins) > 1 else ""))
    return out


def missing(s: dict) -> list[str]:
    need = [("yazar", s.get("authors")), ("yıl", s.get("year"))]
    need += {"article": [("dergi", s.get("journal"))], "book": [("yayınevi", s.get("publisher"))]}.get(s.get("kind"), [])
    return [n for n, v in need if not v]


def add(work: str, source: dict) -> tuple[str, bool]:
    """(the list's name, was it new). The same DOI, ISBN, page or title is not written twice."""
    with _lock:
        data = load()
        name = next((k for k in data if fold(k) == fold(work)), " ".join(work.split())[:80])
        rows = data.get(name, [])
        for x in rows:
            if any(source.get(k) and fold(str(source[k])) == fold(str(x.get(k) or "")) for k in ("doi", "isbn", "url")) or \
                    (fold(x["title"]), x.get("year")) == (fold(source["title"]), source.get("year")):
                return name, False
        if len(rows) >= MOST:
            raise SourceError(f"bir listede en çok {MOST} kaynak")
        data[name] = [*rows, {**source, "id": uuid.uuid4().hex[:10]}]
        _save(data)
        return name, True


def write_docx(name: str, items: list[dict], folder, english: bool = False):
    """A page with hanging lines, ready to be put at the end of the paper."""
    from docx.shared import Cm, Pt

    from core.office_text import printable, word
    from core.survey import _free
    name, items = printable(name), printable(items)
    doc = word(english)
    doc.core_properties.title, doc.core_properties.author = name, ""
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Times New Roman", Pt(12)
    doc.add_heading("References" if english else "Kaynakça", 1)
    for s, letter in ordered(items):
        par = doc.add_paragraph()
        par.paragraph_format.left_indent, par.paragraph_format.first_line_indent = Cm(1.27), Cm(-1.27)
        par.paragraph_format.line_spacing = 2
        for text, italic in entry(s, english, letter):
            par.add_run(text).italic = italic
    safe = re.sub(r'[\\/:*?"<>|]+', " ", name).strip(" .")[:60] or "Kaynakça"
    out = _free(folder, f"{safe} kaynakça", ".docx")
    doc.save(str(out))
    return out
