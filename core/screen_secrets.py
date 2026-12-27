"""Passwords, card numbers and one-time codes on the screen never reach a model: not in the list of controls, not in the picture.

The platform marks a password box itself (Element.protected). What it does not mark is a card number standing on a page, a code in a
message, a password shown in clear. They are found here in the words of the controls; the list gets HIDDEN in their place and the
picture a black patch where they stand. Used by core/screen_agent.py default_look, so by the screen agent and by Skydive.

What it cannot do: a picture whose words nothing has read (a program that shows no controls, on a computer without text recognition)
holds what it holds. No Qt, no screen; never raises for what it is given.
"""
from __future__ import annotations

import dataclasses
import re

from core.redact import HIDDEN, clean

_CARD = re.compile(r"(?<![\d.,])\d(?:[ \-\u00a0]?\d){12,18}(?![\d.,]?\d)")
_CODE_WORD = (r"(?:(?:do[gğ]rulama|onay|g[uü]venlik|aktivasyon|giri[sş]|tek kullan[ıi]ml[ıi]k|sms|verification|security|confirmation|one[- ]time|log ?in|sign[- ]in|auth\w*|2fa|otp)"
              r"[^\d\n]{0,24}?(?:kod\w*|[sş]ifre\w*|parola\w*|code|password|passcode|pin)|\botp\b|\bcvv2?\b|\bcvc2?\b)")
_DIGITS = r"(?<![\d.,])\d(?:[ \-]?\d){2,7}(?![\d.,]?\d)"
_AFTER = re.compile(rf"(?i)({_CODE_WORD}[^\d\n]{{0,30}})({_DIGITS})")
_BEFORE = re.compile(rf"(?i)({_DIGITS})([^\d\n]{{0,24}}{_CODE_WORD})")
_CODE_LABEL = re.compile(rf"(?i){_CODE_WORD}")
_ONLY_DIGITS = re.compile(r"\d(?:[ \-]?\d){3,7}")
_SECRET_FIELD = re.compile(r"(?i)\b(?:[sş]ifre|parola|password|passwd|passcode|pin kodu|cvv2?|cvc2?|kart numaras[ıi]|card number|" + _CODE_WORD[3:])
NEAR = (420, 130)                                         # a code stands under or beside the words that call it one
BIG = 0.25                                                # of the screen: a page that merely contains the secret is covered only when nothing smaller does


def is_card(digits: str) -> bool:
    """13 to 19 digits that pass the check every card number passes. An order or phone number passes it one time in ten: hidden too, no harm."""
    d = [int(c) for c in digits if c.isdigit()]
    if not 13 <= len(d) <= 19 or len(set(d)) < 2:
        return False
    twice = [x * 2 - 9 if x > 4 else x * 2 for x in d[-2::-2]]
    return (sum(d[-1::-2]) + sum(twice)) % 10 == 0


def has_card(text) -> bool:
    return any(is_card(m[0]) for m in _CARD.finditer(str(text or "")))


def hide(text):
    """`text` without card numbers, one-time codes, passwords after their name, and keys."""
    if not isinstance(text, str) or len(text) < 3:
        return text
    text = _CARD.sub(lambda m: HIDDEN if is_card(m[0]) else m[0], text)
    text = _AFTER.sub(lambda m: m[1] + HIDDEN, text)
    text = _BEFORE.sub(lambda m: HIDDEN + m[2], text)
    return clean(text)


def refuses(text, label: str = "") -> str:
    """Why these words may not be typed by FRIDAY, or ''. `label`: the field they go into."""
    if has_card(text):
        return "kart numarası"
    if _SECRET_FIELD.search(str(label or "")):
        return "şifre ya da kod"
    return ""


def _near(a, b) -> bool:
    return abs(a.center[0] - b.center[0]) <= NEAR[0] + a.width // 2 and -40 <= b.center[1] - a.center[1] <= NEAR[1] + a.height // 2


def cover(view) -> list[tuple[int, int, int, int]]:
    """Take the secrets out of the view's words; the rectangles (mouse coordinates) to be painted over in its picture."""
    if getattr(view, "secret_rects", None) is not None:   # looked at before: the words are gone, the places are not
        return view.secret_rects
    rects: list[tuple[int, int, int, int]] = []
    labels = [e for e in view.elements if _CODE_LABEL.search(f"{e.name} {e.value}") and len(e.name) < 200]

    def one(e, seen: bool):
        name, value = hide(e.name), hide(e.value)
        if e.protected or (e.role in ("edit", "combobox", "text") and e.value and e.value != e.name and _SECRET_FIELD.search(e.name)):
            value = "" if e.protected else HIDDEN
        elif labels and _ONLY_DIGITS.fullmatch((e.name or e.value).strip()) and any(x is not e and _near(x, e) for x in labels):
            name, value = HIDDEN if e.name else "", HIDDEN if e.value else ""
        if (name, value) == (e.name, e.value) and not e.protected:
            return e
        if seen:
            rects.append(e.rect)
        return dataclasses.replace(e, name=name, value=value)
    view.elements = [one(e, True) for e in view.elements]
    if getattr(view, "away", None):
        view.away = [one(e, False) for e in view.away]
    view.title = hide(view.title)
    view.windows = [(a, hide(t)) for a, t in view.windows]
    screen = max(1, view.bounds[2] * view.bounds[3]) if len(view.bounds) == 4 else 1

    def holds(big, small):
        return big != small and big[0] <= small[0] and big[1] <= small[1] and big[0] + big[2] >= small[0] + small[2] and big[1] + big[3] >= small[1] + small[3]
    view.secret_rects = [r for r in dict.fromkeys(rects) if r[2] * r[3] < BIG * screen or not any(holds(r, s) for s in rects)]
    return view.secret_rects


def black(image, rects, left: float, top: float, k: float) -> None:
    """Paint the rectangles over in a picture whose pixel (0, 0) is mouse position (left, top), k pixels to one mouse unit."""
    if not rects:
        return
    from PIL import ImageDraw
    d = ImageDraw.Draw(image)
    for x, y, w, h in rects:
        d.rectangle([(x - left) * k - 1, (y - top) * k - 1, (x - left + w) * k + 1, (y - top + h) * k + 1], fill=(12, 12, 16))
