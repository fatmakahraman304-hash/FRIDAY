"""What Skydive writes on the screen itself, over whatever is open: short speech bubbles, captions, and how they look.

    place()     the calm spot for a bubble: beside what it speaks of, over nothing that can be read or pressed
    said_so_far the first sentence of an answer while the model is still writing it, so that it stands on the screen at once
    look_order  "balonları sarı yap", "ekrandaki yazıları büyüt": the new look, understood here without a model
    on_screen   "ekrana Merhaba yaz": the words, as they are
    follows     "ben oynarken yorum yap": she stays and comments; captions: "söylediklerimi İngilizce altyazı yap"

No Qt, no model. The bubbles are drawn by gui/skydive.py.
"""
from __future__ import annotations

import io
import json
import math
import re

from core.library import fold
from core.swallowed import note as _swallowed

MOST = 220                                                # letters in one bubble; more belongs on a card
STYLE = {"color": "#ffffff", "background": "#0b0b0f", "size": 17}
SIZES = (12, 40)
COLOURS = {"siyah": "#0b0b0f", "beyaz": "#ffffff", "kirmizi": "#ff4d4f", "sari": "#ffd84d", "mavi": "#3d8bff", "acik mavi": "#8fd3ff", "lacivert": "#14234f", "yesil": "#35d07f",
           "turuncu": "#ff9f43", "mor": "#9b6bff", "pembe": "#ff7ac6", "gri": "#8a8f98", "turkuaz": "#2fd6d0", "kahverengi": "#8b5e3c", "bordo": "#7d1531", "altin": "#e0b84c"}


# ── what the bubble looks like ─────────────────────────────────────────────
def colour(text) -> str:
    """'#rrggbb' of a colour he or the model named, or ''."""
    raw = str(text or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", raw):
        return raw.lower()
    said = " ".join(re.findall(r"[a-z]+", fold(raw)))
    return COLOURS.get(said, "")


def _light(c: str) -> float:
    r, g, b = ((v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4) for v in (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def readable(color: str, background: str) -> bool:
    a, b = sorted((_light(color), _light(background)))
    return (b + 0.05) / (a + 0.05) >= 3.0


def style(saved, **new) -> dict:
    """A whole, readable look out of what was kept and what is new; words that would vanish in their background get black or white."""
    out = {**STYLE, **{k: v for k, v in (saved if isinstance(saved, dict) else {}).items() if k in STYLE}}
    out["color"], out["background"] = colour(out["color"]) or STYLE["color"], colour(out["background"]) or STYLE["background"]
    color, background = colour(new.get("color")), colour(new.get("background"))
    out["color"], out["background"] = color or out["color"], background or out["background"]
    if not readable(out["color"], out["background"]):
        other = "background" if color and not background else "color"
        mine = out["color" if other == "background" else "background"]
        out[other] = "#0b0b0f" if _light(mine) > 0.18 else "#ffffff"
    try:
        out["size"] = max(SIZES[0], min(SIZES[1], int(float(new.get("size") or out["size"]))))
    except (TypeError, ValueError):
        out["size"] = STYLE["size"]
    return out


_MINE = re.compile(r"\b(?:balon|konusma balon|baloncuk)\w*|\bekran(?:daki|a yazdigin|da yazdigin) (?:yazi|metin)\w*|\b(?:senin|skydive) (?:yazi|metin)\w*|\byazdigin (?:yazi|metin)\w*|\baltyazi\w*")


def look_order(said: str, now: dict) -> dict | None:
    """The new look when the sentence is only about her own words on the screen. "Yazıyı kırmızı yap" alone means the document's."""
    if not _MINE.search(said) or not re.search(r"\b(?:yap|olsun|degistir|buyut\w*|kucult\w*|buyuk|kucuk|dondur|getir)\b", said):
        return None
    if re.search(r"\beski haline|\bilk haline|\bnormal", said):
        return dict(STYLE)
    named = sorted(((m.start(), c) for c in COLOURS for m in re.finditer(rf"\b{c}\b", said)), key=lambda t: t[0])
    named = [(at, c) for at, c in named if not (c == "mavi" and "acik mavi" in said)]
    new: dict = {}
    for at, c in named:
        before = said[:at]
        ground = max(before.rfind("arka"), before.rfind("zemin"))
        words = max(before.rfind("yazi"), before.rfind("metin"), before.rfind("harf"))
        new["background" if ground > words or (ground < 0 and re.search(r"\bbalon", said) and "yazi" not in before) else "color"] = c
    if re.search(r"\bbuyut|\bbuyuk", said):
        new["size"] = now["size"] + 5
    elif re.search(r"\bkucult|\bkucuk", said):
        new["size"] = now["size"] - 4
    return style(now, **new) if new else None


# ── what is written there ──────────────────────────────────────────────────
_SCREEN = re.compile(r"ekrana\s+(?:şunu|şöyle|büyükçe|kocaman|bir yazı)?\s*(?:yaz\s*[:,]?\s+(.+)|[\"“]?(.+?)[\"”]?\s+(?:yaz|yazar mısın|yazsana))", re.I | re.S)


def on_screen(raw: str) -> str:
    """The words of "ekrana Merhaba yaz", or ''. What she should think up herself ("ekrana bir şiir yaz") is not decided here."""
    m = _SCREEN.fullmatch(str(raw or "").strip(" .!"))
    text = next((g for g in m.groups() if g), "").strip(" \"“”") if m else ""
    first = fold(text)
    thinks = re.search(r"^(?:bir|birkac|kisa|komik|guzel|uygun|bununla|bunun|bu|su|onun|ne|hakkinda|yorum)\b|\b(?:hakkinda|ile ilgili|cevir\w*|anlamini|ozet\w*|yorumunu|cevabini|sonucunu)\b", first)
    return "" if thinks and not re.search(r"yaz\s*:", str(raw)) else text[:MOST]


_SAY = re.compile(r'"say"\s*:\s*"((?:[^"\\]|\\.)*)')


def said_so_far(raw: str) -> str:
    """The "say" of an answer that is still being written, without a half-written escape at its end."""
    m = _SAY.search(raw.split('"actions"')[0])
    if not m:
        return ""
    try:
        return str(json.loads(f'"{re.sub(r"(?:u[0-9a-fA-F]{0,3})$", "", m[1]) if re.search(chr(92) * 2 + r"u[0-9a-fA-F]{0,3}$", m[1]) else m[1]}"', strict=False))
    except ValueError:
        return m[1].rsplit("\\", 1)[0]


def seconds(text: str) -> float:
    """How long it takes to notice and read it."""
    return max(4.0, min(16.0, 2.5 + len(text) * 0.075))


_FOLLOWS = re.compile(r"\b(?:yorum yap|yorumla|yorumlar yap|yorum yaz|laf at|esprili yaz)\w*\b.*\b(?:ben|izle\w*|oyna\w*|calis\w*|surekli|canli|boyunca)\b|"
                      r"\b(?:ben|izle\w*|oyna\w*|calis\w*|surekli|canli|boyunca)\b.*\b(?:yorum yap|yorumla|yorumlar yap|yorum yaz|laf at)\w*\b|"
                      r"\b(?:ekrani|beni|videoyu|maci|oyunu|filmi)\b.* (?:izleyip|izle ve|takip et ve|takip edip)\b.*\b(?:soyle|yaz|uyar|anlat|cevir)\w*|\bcanli (?:cevir|altyazi|yorum)\w*")


def follows(said: str) -> bool:
    return bool(_FOLLOWS.search(said)) and not captions(said)


LANGUAGES = {"ingilizce": "İngilizce", "almanca": "Almanca", "fransizca": "Fransızca", "ispanyolca": "İspanyolca", "italyanca": "İtalyanca", "rusca": "Rusça", "arapca": "Arapça",
             "japonca": "Japonca", "korece": "Korece", "cince": "Çince", "romence": "Romence", "turkce": "Türkçe", "portekizce": "Portekizce", "yunanca": "Yunanca"}
_CAPTIONS = re.compile(r"\b(?:soyledik\w*|konustuk\w*|dedik\w*|konusma\w*|sesimi)\b.*\b(?:altyazi\w*|cevir\w*|ekrana yaz\w*)")
_NO_CAPTIONS = re.compile(r"(?:canli )?(?:altyazi\w*|ceviri\w*)(?: modu\w*)? (?:kapat|bitir|durdur|birak|yeter)")


def captions(said: str) -> dict | None:
    """{"to": language or ''} when everything he says from now on is to stand on the screen, {} when that is over, None otherwise."""
    if _NO_CAPTIONS.fullmatch(said):
        return {}
    if not _CAPTIONS.search(said):
        return None
    return {"to": next((name for stem, name in LANGUAGES.items() if re.search(rf"\b{stem}", said)), "")}


# ── where it stands ────────────────────────────────────────────────────────
def room(text: str, size: int, width: float, height: float) -> tuple[float, float]:
    """About how much of the screen (shares of its width and height) the bubble needs; the window measures it to the pixel."""
    scale = max(1.0, height / 1080)
    line = min(max((len(t) for t in str(text).split("\n")), default=1), 34)
    w = line * size * 0.56 + 34
    rows = sum(max(1, math.ceil(len(t) / 34)) for t in str(text).split("\n"))
    return min(0.6, w * scale / width), min(0.5, (rows * size * 1.38 + 22) * scale / height)


def place(jpeg: bytes, need: tuple[float, float], near=None, window=None, taken=(), words=()) -> tuple[float, float]:
    """The upper left corner, in shares of the screen. `near`: the rectangle it speaks of; `window`: the program in front; `taken`: other
    bubbles; `words`: controls, so that nothing he reads or presses is covered. All rectangles are (left, top, width, height) in shares."""
    w, h = need
    busy = None
    try:
        import numpy as np
        from PIL import Image
        im = Image.open(io.BytesIO(jpeg))
        im.draft("L", (480, 270))
        a = np.asarray(im.convert("L").resize((240, 135)), dtype=np.float32)
        edges = np.zeros_like(a)
        edges[:, 1:] += np.abs(np.diff(a, axis=1))
        edges[1:, :] += np.abs(np.diff(a, axis=0))
        busy = np.pad(np.minimum(edges, 60).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    except Exception as exc:                              # noqa: BLE001 - no picture: only distance and rectangles count
        _swallowed(exc)

    def covered(x, y, r) -> float:
        l, t, rw, rh = r
        return max(0.0, min(x + w, l + rw) - max(x, l)) * max(0.0, min(y + h, t + rh) - max(y, t)) / (w * h)
    at = near or window or (0.3, 0.3, 0.4, 0.3)
    inside = [r for r in words if r[2] * r[3] < 0.06]
    best, spot = math.inf, (0.7, 0.3)
    for j in range(23):
        y = 0.09 + (0.93 - h - 0.09) * j / 22
        for i in range(33):
            x = 0.01 + (0.98 - w) * i / 32
            cost = 0.0
            if busy is not None:
                l, t, r, b = int(x * 240), int(y * 135), min(240, int((x + w) * 240) + 1), min(135, int((y + h) * 135) + 1)
                cost += float(busy[b, r] - busy[t, r] - busy[b, l] + busy[t, l]) / max(1, (r - l) * (b - t)) * 0.2
            gap = math.hypot(max(at[0] - (x + w), x - (at[0] + at[2]), 0.0) * 1.6, max(at[1] - (y + h), y - (at[1] + at[3]), 0.0))
            cost += gap * (6.0 if near else 1.5) + abs(y + h / 2 - at[1] - at[3] / 2) * 0.5
            if near:
                cost += 6.0 * covered(x, y, near) + (1.5 if gap < 0.008 else 0.0)
            if window and (x < window[0] or x + w > window[0] + window[2] or y < window[1] or y + h > window[1] + window[3]):
                cost += 0.6
            cost += 9.0 * sum(covered(x, y, r) for r in taken) + 2.5 * min(1.5, sum(covered(x, y, r) for r in inside))
            if y < 0.13 and 0.3 < x + w / 2 < 0.7:        # her own panel
                cost += 2.0
            if cost < best:
                best, spot = cost, (x, y)
    return round(spot[0], 4), round(spot[1], 4)
