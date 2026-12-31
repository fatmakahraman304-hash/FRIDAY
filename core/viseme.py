"""The mouth's shapes, from the words she says.

The sound tells WHEN the mouth moves and how loud it is, but m, b and p, which are the ones people read off a mouth, look like nothing special in it. The words
know them for certain. So the shape is taken mostly from the words and the timing wholly from the sound.

Every letter of every alphabet that is written as it sounds is brought down to one of the 26 Latin ones; a script that does not show its sounds (Chinese,
Arabic…) gives no shapes, and the mouth then moves by the sound alone.
"""
from __future__ import annotations

import unicodedata
from collections import deque
from typing import NamedTuple

import numpy as np

# ── from the sound ───────────────────────────────────────────────────────────
HOP, WINDOW = 480, 1024                          # at 24 kHz: a shape every 20 ms, seen in the 43 ms from there on
_QUIET, _LOUD = 60.0, 2600.0                     # below the first it is the room, from the second on it is as loud as it gets
_BANDS = {"shut": (150, 450), "jaw": (450, 1100), "round": (600, 1300), "spread": (1700, 3200), "hiss": (3800, 8000)}         # Hz, where a voice has its strength


def loudness(samples) -> float:
    """How loud 16-bit sound is, 0 to 1; 0 for the room alone."""
    sound = np.asarray(samples, dtype=np.float32)
    strength = float(np.sqrt(np.mean(sound * sound))) if sound.size else 0.0
    return min(1.0, max(0.0, (strength - _QUIET) / (_LOUD - _QUIET)))


def heard(samples, rate: int = 24000) -> list[tuple[float, float, float]]:
    """[(loudness, open, wide)] every 20 ms of the sound; [] when it is too short to tell.

    A voice shows its mouth in two places: the lower one rises as the jaw falls (a is open, i and u are nearly shut), the upper one is high for a spread mouth
    (i, e) and low for a rounded one (o, u). No words and no language are needed for that. The last pieces look past the end of the sound: a silence is put there,
    because a piece without a shape would leave the mouth behind the voice.
    """
    sound = np.asarray(samples, dtype=np.float32)
    if sound.size < WINDOW:
        return []
    window, tones = np.hanning(WINDOW).astype(np.float32), np.fft.rfftfreq(WINDOW, 1.0 / rate)
    places = [(tones >= low) & (tones < high) for low, high in _BANDS.values()]
    padded, out = np.concatenate([sound, np.zeros(WINDOW, dtype=np.float32)]), []
    for at in range(0, sound.size, HOP):
        level = loudness(sound[at:at + HOP])
        if not level:
            out.append((0.0, 0.0, 0.0))
            continue
        piece = padded[at:at + WINDOW]
        strength = np.abs(np.fft.rfft((piece - piece.mean()) * window))
        shut, jaw, rounded, spread, hiss = (float(strength[place].sum()) for place in places)
        opened = jaw / (shut + jaw + 1e-6)
        wide = (spread - rounded) / (spread + rounded + 1e-6) * (1.0 - opened) ** 0.8            # a wide open jaw cannot purse, though a looks rounded here
        opened *= 1.0 - 0.65 * min(1.0, 2.5 * hiss / (shut + jaw + rounded + spread + hiss + 1e-6))           # s and sh are made with the teeth together
        out.append((level, min(1.0, max(0.0, opened)), min(1.0, max(-1.0, wide))))
    return out


# ── from the words ───────────────────────────────────────────────────────────
class Shape(NamedTuple):
    letters: str
    open: float                                  # 0 shut … 1 wide
    wide: float                                  # -1 rounded … 1 spread
    shut: float                                  # 1: the lips press together, however loud it is
    lasts: float                                 # against an ordinary sound


SHAPES = {
    "rest": Shape("", 0.0, 0.0, 0.0, 1.0), "a": Shape("a", 0.92, -0.05, 0.0, 1.15), "e": Shape("e", 0.52, 0.42, 0.0, 1.05), "i": Shape("iy", 0.20, 0.62, 0.0, 1.0),
    "o": Shape("o", 0.55, -0.52, 0.0, 1.1), "u": Shape("uw", 0.26, -0.74, 0.0, 1.05), "lips": Shape("mbp", 0.0, 0.0, 1.0, 0.5), "teeth": Shape("fv", 0.10, 0.22, 0.55, 0.8),
    "hiss": Shape("szcjx", 0.16, 0.42, 0.0, 0.9), "l": Shape("l", 0.36, 0.18, 0.0, 0.65), "tip": Shape("tdn", 0.28, 0.12, 0.0, 0.5),
    "back": Shape("kghq", 0.30, -0.04, 0.0, 0.55), "r": Shape("r", 0.28, -0.16, 0.0, 0.55),
}
_OF_LETTER = {letter: name for name, shape in SHAPES.items() for letter in shape.letters}
_OF_PAIR = {pair: name for name, pairs in {"hiss": "sh ch ts", "tip": "th", "back": "ck ng gh qu", "teeth": "ph", "u": "oo wh", "o": "ou ow", "i": "ee ea ie"}.items() for pair in pairs.split()}

# Letters that are no Latin one with a mark on it; the same place in both strings. The two signs that make no sound of their own become a blank.
_LATIN = str.maketrans("ıøđħŀŧßæœþðŋł" "абвгдеёжзийклмнопрстуфхцчшщыэюяіїєґўъь" "αβγδεζηθικλμνξοπρσςτυφχψω",
                       "iodhltsaotdnl" "abvgdeejziiklmnoprstufhssssieuaiiegu  " "avgdezitiklmnsoprsstifhso")
_STOPS = frozenset(".,;:!?…\n")
READABLE = 0.55                                  # with fewer of its letters known than this, a text is not one that shows its sounds
LONGEST = 600                                    # sounds that may wait; a turn that hangs does not pile up more


def to_latin(letter: str) -> str:
    """One of a-z for any letter that has a sound of its own, else ""."""
    plain = unicodedata.normalize("NFKD", letter.lower().translate(_LATIN).translate(_LATIN))[:1].translate(_LATIN)
    return plain if "a" <= plain <= "z" else ""


def coverage(text: str) -> float:
    """How much of the text's letters can be read as sounds, 0 to 1."""
    known = [bool(to_latin(c)) for c in text or "" if c.isalpha()]
    return sum(known) / len(known) if known else 0.0


def text_to_visemes(text: str) -> list[tuple[str, float]]:
    """[(shape's name, how long it lasts)] for a line of speech; [] when its script does not show its sounds."""
    if coverage(text) < READABLE:
        return []
    said, out = text.lower(), []
    plain, at = [to_latin(c) for c in said], 0
    while at < len(said):
        here, pair = said[at], "".join(plain[at:at + 2])
        name = _OF_PAIR.get(pair) if len(pair) == 2 and plain[at] else None
        at += 2 if name else 1
        name = name or _OF_LETTER.get(plain[at - 1])
        if here in _STOPS:
            out.append(("rest", 1.4))
        elif here.isspace():
            if out and out[-1][0] != "rest":     # between two words the mouth holds its shape a moment; closing there would look like chewing
                out.append((out[-1][0], 0.35))
        elif name and not (out and out[-1][0] == name):       # a letter written twice is one sound
            out.append((name, SHAPES[name].lasts))
    return out


class VisemeStream:
    """The words' shapes, waiting to be laid on the sound as it is played. Fed and read from the same loop, so it needs no lock."""

    QUICK, SLOW, MANY = 0.045, 0.105, 45         # seconds for one sound: the more of them wait, the quicker they go, so the mouth keeps up with the voice

    def __init__(self) -> None:
        self._waiting: deque[tuple[str, float]] = deque(maxlen=LONGEST)
        self.reset()

    def reset(self) -> None:
        self._waiting.clear()
        self._now, self._gone = ("rest", 1.0), 0.0

    def feed_text(self, text: str) -> None:
        self._waiting.extend(text_to_visemes(text))

    def _go_on(self, seconds: float) -> None:
        pace = self.SLOW - (self.SLOW - self.QUICK) * min(1.0, len(self._waiting) / self.MANY)
        self._gone += seconds / (pace * max(self._now[1], 0.01))
        while self._gone >= 1.0 and self._waiting:
            self._now = self._waiting.popleft()
            self._gone -= 1.0
        self._gone = min(self._gone, 1.0)        # nothing waits: the last shape is held

    def frames(self, audio, hop: float) -> list[tuple[float, float, float]]:
        """[(loudness, open, wide)] of the sound, with the words' shapes in it. In a silence the words wait too, or the mouth would run ahead of the voice."""
        out = []
        for level, heard_open, heard_wide in audio:
            if level <= 0:
                out.append((0.0, 0.0, 0.0))
                continue
            self._go_on(hop)
            shape, opened, spread = SHAPES[self._now[0]], heard_open, heard_wide
            if self._waiting or self._now[0] != "rest":
                opened = (0.72 * shape.open + 0.28 * heard_open) * (1.0 - shape.shut)
                spread = 0.78 * shape.wide + 0.22 * heard_wide
            out.append((level, min(max(opened, 0.0), 1.0), min(max(spread, -1.0), 1.0)))
        return out
