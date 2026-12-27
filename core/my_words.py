"""The names only this user says: projects, places, people, brands. No model has heard "Saklıkent karşısı arsa" often enough to write it down right.

He teaches them by voice ("şu kelimeyi öğren: Saklıkent", "sıklıkent diye duyuyorsun, doğrusu Saklıkent"). They go to the listening model as
words to expect, to the conversation as names to understand, and what was still written down wrong is put right before FRIDAY acts on it.
Kept in the settings on this computer; only what he taught, nothing collected.
"""
from __future__ import annotations

import re

from core.turkish import fold

NS = "my_words"
MOST = 120


def _load() -> list[dict]:
    from memory.config_manager import get_plugin_setting
    rows = get_plugin_setting(NS, "words") or []
    return [{"word": str(r["word"]), "heard": [str(h) for h in r.get("heard") or []]} for r in rows if isinstance(r, dict) and r.get("word")] if isinstance(rows, list) else []


def _save(rows: list[dict]) -> None:
    from memory.config_manager import save_plugin_config
    save_plugin_config(NS, {"words": rows[-MOST:]})


def _clean(text) -> str:
    return " ".join(re.sub(r"[\[\]{}<>\"“”\r\n]", " ", str(text or "")).split())[:60].strip(" .,;:!?")


def teach(word: str, heard: str = "") -> str:
    """'' when learned, else why not."""
    word, heard = _clean(word), _clean(heard)
    if len(word) < 2 or not re.search(r"[^\W\d_]", word):
        return "Hangi kelimeyi öğreneyim?"
    if len(word.split()) > 6:
        return "Bu bir cümle; yalnız adı söyle."
    if heard and fold(heard) == fold(word):
        heard = ""
    if heard and len(fold(heard)) < 4:
        return f"'{heard}' çok kısa; onu her duyduğumda değiştirirsem başka sözleri bozarım. '{word}' kelimesini öğrenebilirim."
    rows = _load()
    row = next((r for r in rows if fold(r["word"]) == fold(word)), None)
    if row is None:
        row = {"word": word, "heard": []}
    else:
        rows.remove(row)
        row["word"] = word
    if heard:
        for r in rows:                                               # one wrong hearing belongs to one word
            r["heard"] = [h for h in r["heard"] if fold(h) != fold(heard)]
        row["heard"] = [*[h for h in row["heard"] if fold(h) != fold(heard)], heard][-6:]
    _save([*rows, row])
    return ""


def forget(word: str) -> str:
    """The word that went, '' when it was not there."""
    rows = _load()
    row = next((r for r in rows if fold(r["word"]) == fold(_clean(word))), None)
    if row is None:
        return ""
    _save([r for r in rows if r is not row])
    return row["word"]


def words() -> list[str]:
    return [r["word"] for r in _load()]


def rows() -> list[dict]:
    return _load()


def fix(text: str) -> str:
    """What was written down, with his own names put right: the ending he said stays ("sıklıkente" → "Saklıkente")."""
    if not text:
        return text
    pairs = [(h, r["word"]) for r in _load() for h in r["heard"]]
    for heard, word in sorted(pairs, key=lambda p: -len(p[0])):
        # letter by letter in both spellings, so that I/ı/İ and marks do not matter
        pattern = r"\s+".join("".join(_LETTER.get(c, re.escape(c)) for c in part) for part in fold(heard).split())
        text = re.sub(rf"(?<!\w){pattern}(?='|’|(?:y|n|s)?(?:[aeıiuü]|[dt][ae]n?|[ıiuü]n|l[ae]r\w*|l[ae]|[ıiuü]m\w*)?(?!\w))", word.replace("\\", ""), text)
    return text


_LETTER = {a: f"[{b}]" for a, b in {"c": "cçCÇ", "g": "gğGĞ", "i": "ıiIİ", "o": "oöOÖ", "s": "sşSŞ", "u": "uüUÜ", "a": "aâAÂ"}.items()}
_LETTER.update({c: f"[{c}{c.upper()}]" for c in "bdefhjklmnpqrtvwxyz"})


def prompt_block() -> str:
    got = _load()
    if not got:
        return ""
    lines = [f"- {r['word']}" + (f" (it often sounds or is written like: {', '.join(r['heard'])})" if r["heard"] else "") for r in got[-60:]]
    return "\n[NAMES THE USER TAUGHT YOU — when something close to one of these is said, it is that name; write and say it exactly so]\n" + "\n".join(lines) + "\n"
