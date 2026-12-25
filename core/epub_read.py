"""An e-book (.epub) as its chapters: read(path) -> Book(title, author, [(chapter, text), …]). BookError carries a sentence for the user."""
from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from core.swallowed import note as _swallowed

MOST_BYTES = 40_000_000                 # of one chapter, unpacked


class BookError(ValueError):
    pass


class Book(NamedTuple):
    title: str
    author: str
    chapters: list[tuple[str, str]]


def _xml(data: bytes):
    from lxml import etree
    return etree.fromstring(data.lstrip(), etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=True))


def _all(root, name: str) -> list:
    return [x for x in root.iter() if isinstance(x.tag, str) and x.tag.rsplit("}", 1)[-1] == name] if root is not None else []


def read(path) -> Book:
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as z:
            return _read(z)
    except BookError as exc:
        raise BookError(f"{path.name} {exc}") from None
    except (zipfile.BadZipFile, KeyError, ValueError, OSError, RuntimeError, NotImplementedError) as exc:
        _swallowed(exc)
        raise BookError(f"{path.name} açılamadı; bozuk ya da yarım inmiş olabilir") from None


def _read(z: zipfile.ZipFile) -> Book:
    from core import page_text
    names = {i.filename.lower(): i for i in z.infolist()}

    def take(name: str) -> bytes:
        info = names.get(posixpath.normpath(unquote(name)).lower())
        if info is None or info.file_size > MOST_BYTES:
            raise KeyError(name)
        return z.read(info)
    if "meta-inf/container.xml" not in names:
        raise BookError("bir e-kitap değil")
    where = next((r.get("full-path") for r in _all(_xml(take("META-INF/container.xml")), "rootfile") if r.get("full-path")), "")
    root = _xml(take(where))
    base = posixpath.dirname(where)
    say = lambda name: next((" ".join("".join(x.itertext()).split()) for x in _all(root, name) if "".join(x.itertext()).strip()), "")            # noqa: E731
    files = {i.get("id"): (i.get("href") or "", i.get("media-type") or "", i.get("properties") or "") for i in _all(root, "item")}
    locked = set()
    if "meta-inf/encryption.xml" in names:                             # fonts are often scrambled, that is no lock; a locked chapter is
        locked = {unquote(r.get("URI") or "").lower() for r in _all(_xml(take("META-INF/encryption.xml")), "CipherReference")}
    order = [files[r.get("idref")] for r in _all(root, "itemref") if r.get("idref") in files]
    pages = [posixpath.normpath(posixpath.join(base, unquote(h))) for h, kind, _p in order if "html" in kind or h.lower().endswith((".xhtml", ".html", ".htm"))]
    if pages and sum(p.lower() in locked for p in pages) > len(pages) / 2:
        raise BookError("satın alındığı uygulamaya kilitli (DRM); yalnız o uygulamada açılır")
    named = _contents(files, base, take)
    out: list[tuple[str, str]] = []
    for page in pages:
        try:
            raw = take(page)
        except KeyError as exc:
            _swallowed(exc)
            continue
        text = page_text.whole(raw, "").strip()
        if not text:
            continue
        head = named.get(page.lower()) or (m[1] if (m := re.search(rb"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>", raw)) else b"")
        head = " ".join(re.sub(r"<[^>]*>", " ", head.decode("utf-8", "replace") if isinstance(head, bytes) else head).split())[:120]
        out.append((head or f"bölüm {len(out) + 1}", text))
    if not out:
        raise BookError("içinde yazı yok; sayfaları resim olabilir")
    return Book(say("title"), ", ".join(dict.fromkeys(" ".join("".join(x.itertext()).split()) for x in _all(root, "creator")))[:200], out)


def _contents(files: dict, base: str, take) -> dict[str, str]:
    """{page: its name in the table of contents}"""
    out: dict[str, str] = {}
    for href, kind, about in files.values():
        if "ncx" not in kind and "nav" not in about.split():
            continue
        at = posixpath.normpath(posixpath.join(base, unquote(href)))
        try:
            root = _xml(take(at))
        except KeyError as exc:
            _swallowed(exc)
            continue
        rows = [(next((c.get("src") for c in _all(p, "content")), ""), next(("".join(t.itertext()) for t in _all(p, "text")), "")) for p in _all(root, "navPoint")] or \
               [(a.get("href") or "", "".join(a.itertext())) for a in _all(root, "a")]
        for link, name in rows:
            page = posixpath.normpath(posixpath.join(posixpath.dirname(at), unquote((link or "").split("#")[0]))).lower()
            if name.strip():
                out.setdefault(page, " ".join(name.split()))
    return out
