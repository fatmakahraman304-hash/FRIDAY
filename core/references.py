"""“Yok, öbürü” — the other one.

What FRIDAY last offered or acted on is kept for a few minutes. When the user turns it down with
words that only point ("yok, öbürü", "diğeri", "ikincisi"), the same call is not made again: the
model is told what was turned down and which options are left.
"""
from __future__ import annotations

import json
import re
import threading
import time

from core.intent import _norm, is_read_only

KEEP = 300.0
_lock = threading.Lock()
_last: dict = {"tool": "", "args": {}, "t": 0.0}
_options: dict = {"items": [], "t": 0.0}

_ORDER = {"birinci": 0, "ilk": 0, "ikinci": 1, "ucuncu": 2, "dorduncu": 3, "besinci": 4}
_OTHER = re.compile(r"\b(obur|oteki|diger|digeri|other one|the other)\w*\b(?! (gun|hafta|ay|yil|kat)\w*\b)")
_NTH = re.compile(r"^(?:(?:yok|hayir|degil|no)[ ,]+)?(" + "|".join(_ORDER) +
                  r")(?:s[iu]|s[iu]n[iu]|y[iu])?(?: (?:olsun|ac|sec|al|goster))?[.!]?$")
_ROW = re.compile(r"^[ \t]*(?:\d{1,6}[.)]|[-•📄📁])[ \t]*(\S.*)$", re.M)
_CHOICE = re.compile(r"\b(?:candidates|options|matches)=\"([^\"]+)\"")
_WHICH = re.compile(r"\?\s+([^?\n]{3,300})$")


def is_other(text: str) -> bool:
    """A short turn-down that only points at another option."""
    t = _norm(text)
    if not t or len(t.split()) > 6:
        return False
    return bool(_OTHER.search(t) or (_NTH.search(t)))


def offered(result: str) -> list[str]:
    """The options in a tool's answer: a numbered list, a 'which one?' question, or candidates=…"""
    text = re.sub(r"<<<[^>]*>>>", "", str(result or ""))
    m = _CHOICE.search(text)
    if m:
        items = re.split(r"\s*[,|;]\s*", m.group(1))
    else:
        items = _ROW.findall(text)
        if len(items) < 2:
            m = _WHICH.search(text.strip())
            items = m.group(1).split(",") if m else []
    out = [" ".join(i.split())[:80] for i in items if i.strip()]
    return list(dict.fromkeys(out))[:12] if len(out) > 1 else []


def note(tool: str, args: dict, result, now: float | None = None) -> None:
    now = now or time.monotonic()
    items = offered(result)
    with _lock:
        if items:
            _options.update(items=items, t=now)
        if not is_read_only(tool, args) and not str(result).startswith("NOT EXECUTED"):
            _last.update(tool=tool, args=dict(args or {}), t=now)


def clear() -> None:
    with _lock:
        _last.update(tool="", args={}, t=0.0)
        _options.update(items=[], t=0.0)


def _used(item: str, args: dict) -> bool:
    name = _norm(re.sub(r"\s*\([^)]*\)$", "", item)).rstrip("/")
    return any(len(_norm(str(v))) > 2 and (_norm(str(v)) in name or name in _norm(str(v))) for v in args.values())


def left(text: str = "", now: float | None = None) -> list[str]:
    """The options still open after the last one was turned down; exactly one when the words name its place."""
    now = now or time.monotonic()
    with _lock:
        items = list(_options["items"]) if now - _options["t"] < KEEP else []
        args = dict(_last["args"]) if now - _last["t"] < KEEP else {}
    nth = _NTH.search(_norm(text))
    if nth and not _OTHER.search(_norm(text)):
        i = _ORDER[nth.group(1)]
        return [items[i]] if i < len(items) else []
    return [i for i in items if not _used(i, args)]


def guard(name: str, args: dict, said: str, now: float | None = None) -> str:
    """'' to run the tool; otherwise why this very call was just turned down."""
    now = now or time.monotonic()
    if not is_other(said) or name == "undo":
        return ""
    with _lock:
        same = _last["tool"] == name and _last["args"] == dict(args or {}) and now - _last["t"] < KEEP
    if not same:
        return ""
    others = left(said, now)
    return (f"NOT EXECUTED: the user said \"{said.strip()[:60]}\" — they turned down exactly this. "
            + (f"What they mean: {json.dumps(others, ensure_ascii=False)}. " if others else "")
            + ("Call the tool again with that one." if len(others) == 1 else
               "Take the other one from the conversation; ask one short question only if several are left."))


def context(text: str) -> str:
    """For a typed line: what 'öbürü' points at, or ''."""
    if not is_other(text):
        return ""
    others = left(text)
    with _lock:
        tool, args = _last["tool"], dict(_last["args"])
    if not others and not tool:
        return ""
    return ("\n(FRIDAY'in notu: kullanıcı az öncekini istemiyor" + (f" — {tool} {json.dumps(args, ensure_ascii=False)[:200]}"
            if tool else "") + (f"; kalan seçenekler: {', '.join(others)}" if others else "") + ")")
