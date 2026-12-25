"""The words of a web page that a person came to read: the article, the regulation, the table — without the menu, the cookie notice and the
"related" boxes around it.

    read(bytes, charset="")   ->  Page(title, text, published, author)
    whole(bytes, charset="")  ->  every line of the page

Where the page keeps its words is decided by where the long, link-free text lies, not by the first <article> on it: a page of the state may be one
big <form>, a news page may hold ten little <article>s. Headings, lists, tables and line ends come out as text. Tried on the 130 pages of
Mozilla's Readability project (docs/nihai/EVRIM.md).
"""
from __future__ import annotations

import json
import re
from typing import NamedTuple

from core.swallowed import note as _swallowed


class Page(NamedTuple):
    title: str
    text: str
    published: str                    # as the page says it, "" when it does not
    author: str


_AWAY = {"script", "style", "noscript", "template", "svg", "iframe", "object", "embed", "canvas", "button", "input", "select", "textarea", "dialog", "nav", "head", "link", "meta", "audio",
         "video", "datalist", "map", "footer", "aside"}
_ROLES = {"navigation", "banner", "contentinfo", "complementary", "search", "dialog", "alertdialog", "menu", "menubar", "toolbar", "alert"}
_BLOCKS = {"address", "article", "blockquote", "body", "center", "dd", "details", "div", "dl", "dt", "fieldset", "figcaption", "figure", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr",
           "li", "main", "ol", "p", "pre", "section", "summary", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul", "caption", "html", "legend"}
_NOISE = re.compile(r"(?:^|[\s_-])(?:sidebar|side-?bar|share\w*|sharing|social\w*|relate[ds]?\w*|recommend\w*|promo\w*|cookies?\w*|consent|gdpr|newsletter\w*|subscri\w*|"
                    r"advert\w*|ads?|adbox|breadcrumbs?|pagination|pager|popup|modal|menu|navbar|nav|toolbar|footer|masthead|skip|sponsor\w*|outbrain\w*|taboola\w*|login|signup|paywall|printonly|"
                    r"reklam\w*|benzer\w*|paylas\w*|cerez\w*|bulten\w*)(?=[\s_-]|$)", re.I)
_TALK = re.compile(r"(?:^|[\s_-])(?:comments?|comment-?list|commentarea|disqus\w*|respond|replies|yorum\w*)(?=[\s_-]|$)", re.I)
_KEEP = re.compile(r"article|body|content|column|main|entry|story|post|icerik|haber|metin", re.I)
_RAISED = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def letters(raw: bytes, charset: str = "") -> str:
    """The page as text. What the server or the page says of its letters is believed only when it fits: Turkish pages without a word about
    them are UTF-8 or Windows-1254, never the Latin-1 a library assumes."""
    said = [charset]
    m = re.search(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w.:-]+)", raw[:4096], re.I) or re.search(rb"^\s*<\?xml[^>]+encoding=[\"']([\w.:-]+)", raw[:200])
    if m:
        said.append(m[1].decode("ascii", "replace"))
    if raw[:3] == b"\xef\xbb\xbf":
        return raw.decode("utf-8-sig", "replace")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        broken = exc.start
    for name in said:
        name = {"iso-8859-9": "cp1254", "latin-5": "cp1254", "latin5": "cp1254", "iso-8859-1": "cp1252", "latin-1": "cp1252", "latin1": "cp1252", "us-ascii": "cp1252"}.get(str(name or "").strip().lower(), name)
        try:
            if name and str(name).lower().replace("-", "") not in ("utf8", "utf16"):
                return raw.decode(name, "replace")
        except LookupError:
            continue
    if any(str(n or "").lower().replace("-", "") == "utf8" for n in said) or raw.count(b"\xc4") + raw.count(b"\xc5") + raw.count(b"\xc3") > 3 and broken > len(raw) // 2:
        return raw.decode("utf-8", "replace")                          # said to be UTF-8, with a broken spot
    return raw.decode("cp1254", "replace")


def _squeeze(text: str) -> str:
    return re.sub(r"[ \t\r\n\f\v\u00a0\u200b]+", " ", text)


class _Weights:
    """For every element: letters of its text, how many of them in links, and how many in real sentences."""

    def __init__(self, root):
        self.all: dict = {}
        self.links: dict = {}
        self.good: dict = {}
        self.of(root, False)

    def of(self, root, _x) -> None:
        # Bottom up without recursion: a page may be nested thousands deep.
        order, stack = [], [root]
        while stack:
            el = stack.pop()
            order.append(el)
            stack.extend(c for c in el if isinstance(c.tag, str))
        flow: dict = {}                                                # text of an inline run, handed up to the block it stands in
        for el in reversed(order):
            words, linked, good = len(_squeeze(el.text or "").strip()), 0, 0
            run, run_links = words, 0
            for c in el:
                tail = len(_squeeze(c.tail or "").strip())
                if isinstance(c.tag, str):
                    words, linked, good = words + self.all[c], linked + self.links[c], good + self.good[c]
                    if c.tag not in _BLOCKS:
                        run, run_links = run + flow[c][0], run_links + flow[c][1]
                words, run = words + tail, run + tail
            if el.tag == "a":
                linked, run_links = words, run
            if el.tag in _BLOCKS and run >= 40 and run_links < 0.4 * run:
                good += run if el.tag in ("p", "pre", "blockquote", "td", "li", "dd") else 0.8 * run
            self.all[el], self.links[el], self.good[el] = words, linked, good
            flow[el] = (run, run_links)


def _hidden(el) -> bool:
    style = (el.get("style") or "").replace(" ", "").lower()
    return el.get("hidden") is not None or "display:none" in style or "visibility:hidden" in style or el.get("aria-hidden") == "true" and "fallback-image" not in (el.get("class") or "")


def _drop(el) -> None:
    """Out of the tree; the text behind it stays."""
    parent = el.getparent()
    if parent is None:
        return
    if el.tail:
        before = el.getprevious()
        if before is not None:
            before.tail = (before.tail or "") + " " + el.tail
        else:
            parent.text = (parent.text or "") + " " + el.tail
    parent.remove(el)


def _named(el) -> str:
    """"talk" for what readers wrote under the page, "noise" for a box whose name says it is not the text."""
    if el.tag in ("article", "main", "a", "p", "pre", "code", "h1"):
        return ""
    names, own = el.get("class") or "", el.get("id") or ""
    # An id is often the heading itself ("sharing-changes"): it counts only when it is nothing but such a word.
    if len(re.split(r"[\s_-]+", own)) <= 2:
        names += " " + own
    if _TALK.search(names):
        return "talk"
    return "noise" if _NOISE.search(names) and not _KEEP.search(names) else ""


def _clean(body) -> None:
    from lxml import etree
    for el in list(body.iter()):
        if not isinstance(el.tag, str):
            if el.getparent() is not None:
                _drop(el)
        elif el.tag in _AWAY and el is not body:
            _drop(el)
    etree.strip_tags(body, "font", "center")
    weigh = _Weights(body)
    whole = max(1, weigh.good[body])
    for el in list(body.iter()):
        if el is body or el.getparent() is None or el not in weigh.good:
            continue
        good = weigh.good[el]
        share, name = good / whole, _named(el)
        if (_hidden(el) and share < 0.6 or name == "talk" and whole - good > 500 or name == "noise" and share < 0.15 or (el.get("role") or "").lower() in _ROLES and share < 0.3
                or el.tag == "form" and share < 0.1 or el.tag == "header" and share < 0.1 and not any(a.tag in ("article", "main") for a in el.iterancestors())):
            _drop(el)


def _teasers(body) -> None:
    """Cards that lead to other pages: a heading that is a link, with a line or two under it. On a front page they are the page."""
    weigh = _Weights(body)
    cards, taken = [], 0
    for h in list(body.iter("h1", "h2", "h3", "h4", "h5")):
        if h not in weigh.all or not weigh.all[h] or weigh.links[h] < 0.9 * weigh.all[h] and not any(a.tag == "a" for a in h.iterancestors()):
            continue
        card = h
        while (up := card.getparent()) is not None and up is not body and weigh.all[up] < weigh.all[h] + 500 and sum(1 for x in up.iter("h1", "h2", "h3", "h4", "h5")) < 2:
            card = up
        if card is not h:
            cards.append(card)
            taken += weigh.good[card]
    if len(cards) > 1 and weigh.good[body] - taken > max(800, taken):
        for card in cards:
            if card.getparent() is not None:
                _drop(card)


def _root(body):
    """The smallest part that still holds the sentences."""
    weigh = _Weights(body)
    here = body
    while True:
        inside = [c for c in here if isinstance(c.tag, str)]
        best = max(inside, key=lambda c: weigh.good[c], default=None)
        if best is None or best.tag in ("p", "tr", "li", "pre", "tbody", "blockquote", "ul", "ol", "dl") or not weigh.good[best]:
            return here, weigh
        beside = [c for c in inside if c is not best and weigh.good[c] >= 60 and weigh.good[c] > 0.5 * weigh.all[c] and weigh.links[c] < 0.3 * weigh.all[c]]
        if weigh.good[best] < 0.5 * weigh.good[here] or beside and weigh.good[best] < 0.95 * weigh.good[here]:
            return here, weigh
        here = best


def _prune(root, weigh) -> None:
    """Lists of links and boxes without a sentence between the paragraphs."""
    for el in list(root.iter()):
        if el is root or el.getparent() is None or not isinstance(el.tag, str) or el not in weigh.all:
            continue
        words, linked, good = weigh.all[el], weigh.links[el], weigh.good[el]
        if el.tag in ("ul", "ol", "div", "section", "table", "dl", "article") and words > 20 and linked > 0.6 * words and good < 0.2 * words:
            _drop(el)


class _Lines:
    def __init__(self):
        self.out: list[str] = []
        self.run: list[str] = []
        self.sign = ""

    def say(self, text: str) -> None:
        if text:
            self.run.append(text)

    def end(self) -> None:
        text = "\n".join(re.sub(r" +", " ", s).strip() for s in "".join(self.run).split("\n"))
        self.run = []
        text = re.sub(r"\n{2,}", "\n", text).strip()
        if text:
            self.out.append(self.sign + text)
            self.sign = ""


def _is_data(table) -> bool:
    """A table of figures, not one that holds the page together."""
    if table.get("role") == "presentation" or next(table.iterdescendants("table"), None) is not None:
        return False
    rows = [[c for c in r if c.tag in ("td", "th")] for r in table.iter("tr")]
    rows = [r for r in rows if r]
    return len(rows) > 1 and max(len(r) for r in rows) > 1 and sum(len(c.text_content()) for r in rows for c in r) < 400 * sum(map(len, rows))


def _render(root) -> str:
    lines = _Lines()
    # (element, what to do): walked with a list of its own, however deep the page is
    stack: list[tuple] = [(root, "open")]
    while stack:
        el, do = stack.pop()
        tag = el.tag
        if do == "tail":
            lines.say(_squeeze(el.tail or ""))
            continue
        if do == "close":
            lines.end()
            continue
        block = tag in _BLOCKS
        if el is not root:
            stack.append((el, "tail"))
        if tag == "br":
            lines.say("\n")
            continue
        if block:
            lines.end()
        if tag == "pre":
            lines.out.append(re.sub(r"\n{3,}", "\n\n", el.text_content().replace("\r", "")).strip("\n"))
            continue
        if tag == "table" and _is_data(el):
            for row in el.iter("tr", "caption"):
                cells = [" ".join(_cell(c).split()) for c in row if c.tag in ("td", "th")] if row.tag == "tr" else [" ".join(row.text_content().split())]
                if any(cells):
                    lines.out.append(re.sub(r"(?: \| )+$", "", " | ".join(cells[:60])))
            continue
        if re.fullmatch(r"h[1-6]", tag):
            text = " ".join(_cell(el).split())
            if text:
                lines.out.append(f"\n## {text}")
            continue
        if tag in ("sup", "sub") and not len(el) and re.fullmatch(r"\s*\d{1,2}\s*", el.text or ""):
            lines.say(el.text.strip().translate(_RAISED) if tag == "sup" else el.text.strip())
            continue
        if tag == "li":
            lines.sign = "- "
        if block:
            stack.append((el, "close"))
        lines.say(_squeeze(el.text or ""))
        stack.extend((c, "open") for c in reversed(el) if isinstance(c.tag, str))
    lines.end()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines.out)).strip()


def _cell(el) -> str:
    """Words of a small part; a line break or a block in it is a space, a raised 2 is ²."""
    out = [el.text or ""]
    for c in el:
        if isinstance(c.tag, str):
            inner = _cell(c)
            if c.tag == "sup" and re.fullmatch(r"\s*\d\s*", inner):
                inner = inner.strip().translate(_RAISED)
            out.append(f" {inner} " if c.tag in _BLOCKS or c.tag == "br" else inner)
        out.append(c.tail or "")
    return "".join(out)


def _said_of(doc) -> tuple[str, str, str, str]:
    """(title, date, author, the article where the page carries it as data) out of its head."""
    metas: dict[str, str] = {}
    for m in doc.iter("meta"):
        key = (m.get("property") or m.get("name") or m.get("itemprop") or "").strip().lower()
        if key and m.get("content") and key not in metas:
            metas[key] = " ".join(m.get("content").split())
    article = published = author = ""
    for s in doc.iter("script"):
        if (s.get("type") or "").lower() != "application/ld+json" or not s.text:
            continue
        try:
            found = [json.loads(s.text, strict=False)]
        except ValueError:
            continue
        seen = 0
        while found and seen < 2000:
            x, seen = found.pop(), seen + 1
            if isinstance(x, list):
                found += x
            elif isinstance(x, dict):
                if isinstance(x.get("articleBody"), str) and len(x["articleBody"]) > len(article):
                    article = x["articleBody"]
                    published = str(x.get("datePublished") or published)
                    who = x.get("author")
                    who = who[0] if isinstance(who, list) and who else who
                    author = str(who.get("name") if isinstance(who, dict) else who or author)
                elif not published and isinstance(x.get("datePublished"), str):
                    published = x["datePublished"]
                found += [v for v in x.values() if isinstance(v, (dict, list))]
    title = next((" ".join(t.text_content().split()) for t in doc.iter("title") if t.text_content().strip() and (t.getparent() is None or t.getparent().tag != "svg")), "")
    title = metas.get("og:title") if not title or metas.get("og:title") and metas["og:title"] in title else title
    return (title or "")[:300], (published or metas.get("article:published_time") or metas.get("date") or metas.get("dc.date") or "")[:40], (author or metas.get("author") or metas.get("article:author") or "")[:120], article


def _everything(here) -> str:
    """All that can be seen on the page but its menus."""
    for el in list(here.iter()):
        if el is not here and (not isinstance(el.tag, str) or el.tag in _AWAY - {"footer", "aside"} or _hidden(el) and len(el.text_content()) < 0.6 * len(here.text_content())):
            _drop(el)
    return _render(here)


def _parse(raw: bytes, charset: str):
    from lxml import html
    text = letters(raw, charset).replace("\x00", "")
    if not text.strip():
        return None
    parser = html.HTMLParser(encoding="utf-8", remove_comments=True, remove_pis=True, huge_tree=True)
    try:
        doc = html.document_fromstring(text.encode("utf-8", "replace"), parser=parser)
    except Exception as exc:
        _swallowed(exc)
        return None
    found = doc.find("body")
    return doc, found if found is not None else doc


def whole(raw: bytes, charset: str = "") -> str:
    """Every line of the page, lists of links too: a page of announcements is one, and there a new line is the news."""
    got = _parse(raw, charset)
    return _everything(got[1]) if got else ""


def read(raw: bytes, charset: str = "") -> Page:
    got = _parse(raw, charset)
    if got is None:
        return Page("", "", "", "")
    doc, here = got
    title, published, author, article = _said_of(doc)
    _clean(here)
    _teasers(here)
    root, weigh = _root(here)
    sentences = weigh.good[root]
    _prune(root, weigh)
    text = _render(root)
    if len(text) < 200 or sentences < 300:                             # no article: a front page, a list, a page of a few words
        all_of_it = whole(raw, charset)
        text = all_of_it if len(all_of_it) > 1.2 * len(text) else text
    if len(article) > 2 * len(text):                                   # built by a script: the words came along as data
        from lxml import html
        text = re.sub(r"\n{3,}", "\n\n", html.fromstring(f"<div>{article}</div>").text_content() if "<" in article else article).strip()
    return Page(title, text, published, author)
