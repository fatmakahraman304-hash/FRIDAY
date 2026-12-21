"""What the chat shows for a system line: words for a person, never a debug line.

Tools write progress with player.write_log(...). Some of those lines were written for the console —
"[FileProcessor] IMAGE | w4lxG0aJlePXz7S1Fsux…qqYE.jpg | action=describe" — and the chat printed them as
they were. humanize() is the last stop before the chat: it drops the [Tool] tag, the "| key=value" fields
and the upper-case type words, shortens random 40-character file names and translates the few English
progress verbs tools still use. Lines that are already plain Turkish pass through unchanged.
"""
from __future__ import annotations

import re

_TAG = re.compile(r"^\s*\[([A-Za-z][\w .-]{0,30})\]\s*")
_KV = re.compile(r"\s*\|\s*[a-z_]{2,20}=[^|]*")
_PIPES = re.compile(r"\s*\|\s*")
_LONG = re.compile(r"[\w\-]{36,}(\.[A-Za-z0-9]{2,5})?")
_TYPES = {"IMAGE": "fotoğraf", "PDF": "PDF", "DOCX": "Word", "TEXT": "metin", "CSV": "tablo", "EXCEL": "Excel",
          "JSON": "JSON", "XML": "XML", "CODE": "kod", "AUDIO": "ses", "VIDEO": "video", "ARCHIVE": "arşiv"}
_EN = (("Searching:", "Arıyorum:"), ("Summarizing:", "Özetliyorum:"), ("Getting info:", "Bilgi alıyorum:"),
       ("Trending:", "Gündemdekiler:"), ("Action:", "İşlem:"), ("Build started...", "Derleme başladı…"),
       ("Writing code...", "Kod yazıyorum…"), ("Editing file...", "Dosyayı düzenliyorum…"),
       ("Analyzing code...", "Kodu inceliyorum…"), ("Optimizing code...", "Kodu iyileştiriyorum…"),
       ("Taking screenshot for analysis...", "İncelemek için ekran görüntüsü alıyorum…"),
       ("Running ", "Çalıştırıyorum: "), ("Attempt ", "Deneme "), ("Fixing (attempt ", "Düzeltiyorum (deneme "),
       ("(sandbox)", "(güvenli alanda)"), (" on ", " · "))
_TAG_TR = {"filepro": "📎", "youtube": "▶ YouTube", "code": "💻", "devagent": "💻 Kod ajanı", "reminder": "⏰",
           "flightfinder": "✈ Uçuş", "gameupdater": "🎮 Oyun", "msg": "💬"}


def _short(match) -> str:
    word = match.group(0)
    ext = match.group(1) or ""
    stem = word[: len(word) - len(ext)] if ext else word
    return f"{stem[:10]}…{stem[-6:]}{ext}"


def humanize(line: str) -> str:
    text = str(line or "")
    m = _TAG.match(text)
    prefix = ""
    if m:
        key = re.sub(r"[^a-z]", "", m.group(1).lower())
        prefix = next((v for k, v in _TAG_TR.items() if key.startswith(k)), "")
        text = text[m.end():]
    if "=" in text and "|" in text:
        text = _KV.sub("", text)
    if "|" in text:
        parts = [p for p in _PIPES.split(text) if p]
        parts = [_TYPES.get(p.strip(), p) for p in parts]
        text = " · ".join(parts)
    for en, tr in _EN:
        text = text.replace(en, tr)
    text = _LONG.sub(_short, text)
    text = text.strip(" ·")
    return f"{prefix} {text}".strip() if prefix else text


def is_debug(line: str) -> bool:
    """True when a chat line still looks like a console line (used by the system audit)."""
    t = str(line or "")
    return bool(_TAG.match(t)) or bool(re.search(r"\|\s*[a-z_]{2,20}=", t)) or bool(_LONG.search(t))


def short_name(name: str, limit: int = 40) -> str:
    """A file name that fits one line: 'w4lxG0aJle…qqYE.jpg' instead of a 180-character random name."""
    name = str(name or "")
    if len(name) <= limit:
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot or len(ext) > 5:
        stem, ext = name, ""
    keep = max(8, limit - len(ext) - 2)
    return f"{stem[:keep - 8]}…{stem[-7:]}" + (f".{ext}" if ext else "")
