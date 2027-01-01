"""A web page or a PDF read in full, as text; a search result is only a line of it.

The address comes from a model that reads what strangers have written, and a page may well say "open http://192.168.1.1/admin". So an address is looked
up first and refused when it leads into the user's own network or computer, and so is every address a page sends on to.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import tempfile
import threading
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from core import outcome
from core.swallowed import note as _swallowed

_MAX_BYTES, _MAX_PDF_BYTES = 6_000_000, 20_000_000
_MAX_REDIRECTS, _TIMEOUT = 4, 20
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Accept-Language": "*"}


class Refused(ValueError):
    """This address is not opened."""


class FetchError(RuntimeError):
    """It was opened, and nothing readable came."""


def check_url(url: str) -> str:
    """The address, if it is one of the public web's."""
    url = str(url or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise Refused("only a web address (http, https) can be read")
    if not parts.hostname:
        raise Refused("the address names no site")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or parts.scheme)
    except socket.gaierror:
        raise Refused(f"'{parts.hostname}' adresi bulunamadı (does not resolve)") from None
    for *_kind, place in found:
        ip = ipaddress.ip_address(place[0].partition("%")[0])
        if ip.is_multicast or not ip.is_global:
            raise Refused(f"'{parts.hostname}' points at a local or private network address")
    return url


def _text_from_pdf(data: bytes) -> str:
    from core import pdf_text
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        file = Path(folder) / "sayfa.pdf"
        file.write_bytes(data)
        return "\n\n".join(pdf_text.pages(file, 40)).strip()


_WHOLE = 60                                         # seconds for the whole body; _TIMEOUT is only for one silence


def _cut(resp, late: list) -> None:
    late.append(True)
    raw = getattr(resp, "raw", None)
    try:
        (getattr(raw, "shutdown", None) or resp.close)()      # shutdown wakes the thread that is reading
    except Exception as exc:
        _swallowed(exc)

def _open(url: str):
    """(where it ended, the answer whose body is still to come). Every step of the way is checked."""
    import requests
    at = check_url(url)
    for _ in range(_MAX_REDIRECTS + 1):
        try:
            answer = requests.get(at, headers=_HEADERS, timeout=_TIMEOUT, allow_redirects=False, stream=True)
        except Exception as exc:                               # noqa: BLE001
            raise FetchError(f"could not load the page ({type(exc).__name__})") from None
        onward = answer.headers.get("Location") if answer.status_code in (301, 302, 303, 307, 308) else ""
        if answer.status_code < 400 and not onward:
            return at, answer
        answer.close()
        if not onward:
            raise FetchError(f"the site answered {answer.status_code}")
        at = check_url(urljoin(at, onward))
    raise FetchError("the address leads on and on")


def _body(answer, most: int) -> bytes:
    got, late = bytearray(), []
    watch = threading.Timer(_WHOLE, _cut, (answer, late))      # a site that sends a letter a second never times out by itself
    watch.daemon = True
    watch.start()
    try:
        for piece in answer.iter_content(65536):
            if len(got) + len(piece) > most:
                break
            got += piece
    except Exception as exc:                                   # noqa: BLE001
        if not late:
            raise FetchError(f"the download broke off ({type(exc).__name__})") from None
    finally:
        watch.cancel()
        answer.close()
    if late:
        raise FetchError(f"the site was too slow; given up after {_WHOLE} seconds")
    return bytes(got)


def fetch_document(url: str) -> dict:
    """{"url": final address, "title", "text"}, of a web page also "published" and "author" as it says them and "whole", every line on it.
    Raises Refused or FetchError."""
    from core import page_text
    at, answer = _open(url)
    kind = (answer.headers.get("Content-Type") or "").lower()
    data = _body(answer, _MAX_PDF_BYTES if "pdf" in kind or at.lower().endswith(".pdf") else _MAX_BYTES)
    said = re.search(r"charset=[\"']?([\w.:-]+)", kind)           # only what the server said: where it says nothing the library assumes Latin-1, and "ş" becomes "ÅŸ"
    letters, doc = said[1] if said else "", {"url": at, "title": ""}
    try:
        if "pdf" in kind or data.startswith(b"%PDF-"):
            doc["text"] = _text_from_pdf(data)
        elif "html" in kind or b"<html" in data[:2000].lower():
            page = page_text.read(data, letters)
            doc.update(title=page.title, text=page.text, published=page.published, author=page.author, whole=page_text.whole(data, letters))
        elif kind.startswith("text/") or "json" in kind or "xml" in kind:
            doc["text"] = page_text.letters(data, letters)
        else:
            raise FetchError(f"not a readable page ({kind or 'unknown type'})")
    except FetchError:
        raise
    except Exception as exc:                                   # noqa: BLE001
        raise FetchError(f"could not read the content ({type(exc).__name__})") from None
    doc["text"] = doc["text"].strip()
    if not doc["text"]:
        raise FetchError("there is no text on the page; it may only show in a browser")
    return doc


def format_page(doc: dict, max_chars: int = 15_000) -> str:
    """The page for a model: marked as somebody else's words, and no more than it asked for."""
    most, text = min(max(int(max_chars or 15_000), 2_000), 40_000), doc["text"]
    head = "".join(f"{name}: {doc.get(key) or ''}\n" for name, key in (("URL", "url"), ("TITLE", "title"), ("PUBLISHED", "published"), ("AUTHOR", "author"))
                   if doc.get(key) or key == "title")
    cut = f"\n\n[page truncated at {most} of {len(text)} characters]" if len(text) > most else ""
    return outcome.untrusted("web", f"{head}\n{text[:most]}{cut}")


def fetch_page(url: str, max_chars: int = 15_000) -> str:
    """Read and laid out for a model, or why not."""
    try:
        return format_page(fetch_document(url), max_chars)
    except (FetchError, Refused) as why:
        return outcome.failed("fetch_page", str(why), url=url)
