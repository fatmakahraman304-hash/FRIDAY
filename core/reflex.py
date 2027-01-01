"""Reflexes: what is too fast to ask a model about. Skydive's model looks at a game and writes a small PLAN: which things matter and what is
to be done about them. This plays it, looking at the game's own part of the screen some dozens of times a second, with no model in between.

A plan (all numbers in the pixels of the picture the model saw; Plan.from_model turns them into the screen's):

    region   [x, y, w, h]                       only this is looked at, and only here is anything clicked
    objects  [{"name", "x", "y"}]               the thing that stands at x, y in that picture: its colour and size are learnt from there.
             {"color": "#rrggbb", "size": 20}   ...or said; "many": true: every such thing; "moving": true: whatever moves
             "in": [x, y, w, h]                 it is only looked for there (two paddles of one colour)
             {"x", "y", "look": [w, h]}         a figure of many colours is known by its picture, w by h around x, y
    rules    {"do": "mouse", "object", "axis": "x|y|both", "meet": y}         the pointer goes with it; meet: to where it will cross that line
             {"do": "steer", "player", "object", "axis", "keys": [less, more], "meet", "away"}    keys held until the player stands there
             {"do": "click", "object", "cooldown"}                            it is clicked where it will be in a moment
             {"do": "press", "keys", "when", "cooldown", "seconds"}           a key when something is so; "do": "hold" for as long as it is so
             {"do": "path", "player", "keys": {"left", "right", "jump"}, "path": [{"x", "y", "jump": true, "wait": when}, ...]}
                                                a figure is walked along the way, jumping where it is said or where the next place is higher; one
                                                such rule for each figure, all at the same time. What fails is tried again from the place before
             {"do": "aim", "object", "fire": "left" | key}      the view is turned (mouse in a 3D game) until the thing stands in the middle, then fired
    when     {"object", "in": [x, y, w, h]} | {"object", "player", "within": 0.4} (seconds until they meet) | {"changed": [x, y, w, h]}
             | {"object", "gone": true}

Nothing here is code from the model: only these words are understood. Keys are letters, digits, arrows, space and shift, never
Enter, Windows, Alt or Ctrl. The hands stop when the program in front changes, the user takes the mouse, "dur" is said, or nothing moves any more.
No Qt; eyes, hands and clock can be handed in, so games are played in the tests without a screen.
"""
from __future__ import annotations

import math
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from core.swallowed import note as _swallowed

HZ = 60.0
STILL_S = 4.0                                             # nothing moved for this long: the round is over
LOST_S = 0.4
TOUCH_PX = 60                                             # the pointer is this far from where it was put: the user has it
KEYS = {*"abcdefghijklmnopqrstuvwxyz0123456789", "left", "right", "up", "down", "space", "shift", "-", "+", ",", "."}
_KEY_NAMES = {"arrowleft": "left", "arrowright": "right", "arrowup": "up", "arrowdown": "down", " ": "space", "spacebar": "space", "sol": "left", "sağ": "right",
              "yukarı": "up", "aşağı": "down", "boşluk": "space"}
# Matches against other people, watched over by software that takes such hands for cheating: the user's account would pay for it.
GUARDED = re.compile(r"^(?:valorant|cs2|csgo|fortnite|leagueclient|league of legends|r5apex|apex|overwatch|pubg|tslgame|rainbowsix|cod(?![a-z])|codhq|modernwarfare|rocketleague|dota2|destiny2|escapefromtarkov|"
                     r"battlefield|bf\d|faceit|vgc|marvel|thefinals|halo|robloxplayer|fifa|fc2\d|easfc)", re.I)


def _box(v, dx=0.0, dy=0.0, k=1.0):
    x, y, w, h = (float(n) for n in v)
    if not all(map(math.isfinite, (x, y, w, h))) or w <= 0 or h <= 0:
        raise ValueError("alan")
    return (x - dx) / k, (y - dy) / k, w / k, h / k


def _hex(c):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or "").strip())
    if not m:
        return None
    return tuple(int(m[1][i:i + 2], 16) for i in (4, 2, 0))        # as the screen gives it: blue, green, red


def key(name) -> str:
    k = str(name or "").strip().lower() if str(name) != " " else " "
    k = _KEY_NAMES.get(k, k)
    if k not in KEYS:
        raise ValueError(f"bu tuşa oyunda basmam: {name}")
    return k


def keys_of(names) -> list[str]:
    """The keys that are to go down together; "all": every one that writes or moves."""
    rows = names if isinstance(names, list) else ["+"] if str(names or "").strip() == "+" else re.split(r"[+\s]+", str(names or ""))
    out: list[str] = []
    for n in rows:
        out += sorted(KEYS) if str(n).strip().lower() in ("all", "hepsi") else [key(n)] if str(n).strip() or n == " " else []
    if not out:
        raise ValueError("tuş yok")
    return list(dict.fromkeys(out))


# ── the plan ───────────────────────────────────────────────────────────────
@dataclass
class Thing:
    name: str
    color: tuple | None = None                             # blue, green, red
    area: float = 0.0                                      # 0: not known
    many: bool = False
    moving: bool = False
    inside: tuple | None = None
    tol: int = 42
    look: object = None                                    # a picture of it, as the screen gives it: blue, green, red


LATE_S = 0.045                                              # Windows and the game: from drawn to seen, and from pressed to felt (three frames)


@dataclass
class Plan:
    region: tuple                                          # screen: left, top, width, height
    things: dict = field(default_factory=dict)
    rules: list = field(default_factory=list)
    seconds: float = 60.0
    still: float = STILL_S

    @classmethod
    def from_model(cls, d: dict, picture, mapping: dict) -> "Plan":
        """`picture`: the look the model saw (RGB array); `mapping`: its left, top and scale on the screen. ValueError says what is wrong."""
        k = float(mapping.get("k") or 1)
        h, w = picture.shape[:2]
        rx, ry, rw, rh = _box(d.get("region") or (0, 0, w, h))
        rx, ry = max(0.0, rx), max(0.0, ry)
        rw, rh = min(rw, w - rx), min(rh, h - ry)
        if rw * k < 1 or rw < 24 or rh < 24:
            raise ValueError("oyun alanı (region) çok küçük ya da ekranın dışında")
        plan = cls(region=(int(mapping["left"] + rx / k), int(mapping["top"] + ry / k), int(rw / k), int(rh / k)),
                   seconds=max(2.0, min(600.0, float(d.get("seconds") or 60))), still=max(1.0, min(30.0, float(d.get("still") or STILL_S))))

        def local(v):
            return _box(v, rx, ry, k)
        for o in (d.get("objects") or [])[:12]:
            t = Thing(str(o.get("name") or f"şey{len(plan.things) + 1}"), many=o.get("many") is True, moving=o.get("moving") is True, inside=local(o["in"]) if o.get("in") else None)
            if o.get("look"):
                t.look = _cut(picture, o, k)
                t.area = float(t.look.shape[0] * t.look.shape[1])
            elif not t.moving:
                t.color = _hex(o.get("color"))
                t.area = float(o.get("size") or 0) ** 2 / k ** 2
                if t.color is None or not t.area:
                    if o.get("x") is None or o.get("y") is None:
                        raise ValueError(f"{t.name}: yeri (x, y) ya da rengi ve boyu gerekir")
                    color, area = learn(picture, float(o["x"]), float(o["y"]))
                    t.color, t.area = t.color or color, t.area or area / k ** 2
            plan.things[t.name] = t
        for r in (d.get("rules") or [])[:12]:
            r = dict(r)
            do = r.get("do")
            if do not in ("mouse", "steer", "click", "press", "hold", "path", "aim"):
                raise ValueError(f"bilmediğim kural: {do}")
            when = r["when"] = dict(r.get("when") or {})
            steps = r["path"] = [dict(s) for s in (r.get("path") or []) if isinstance(s, dict)][:40]
            for name in [r.get("object"), r.get("player"), when.get("object"), when.get("player"), *(v for s in steps for v in ((s.get("wait") or {}).get("object"), (s.get("wait") or {}).get("player")))]:
                if name is not None and name not in plan.things:
                    raise ValueError(f"tanımlanmamış nesne: {name}")
            if do == "path":
                if not r.get("player") or not steps:
                    raise ValueError("path: oyuncu (player) ya da yol (path) yok")
                named = r["keys"] if isinstance(r.get("keys"), dict) else dict(zip(("left", "right", "jump"), r.get("keys") or ("left", "right", "up")))
                r["keys"] = {n: key(named[n]) for n in ("left", "right", "jump") if named.get(n)}
                if len(r["keys"]) < 2:
                    raise ValueError("path: sol ve sağ tuşları gerekir")
                for s in steps:
                    s["x"], s["y"], s["wait"] = (float(s["x"]) - rx) / k, (float(s["y"]) - ry) / k, dict(s.get("wait") or {})
                    for at in ("in", "changed"):
                        if s["wait"].get(at):
                            s["wait"][at] = local(s["wait"][at])
            if do == "aim" and r.get("fire") not in (None, "", "left"):
                r["fire"] = key(r["fire"])
            if do in ("mouse", "steer", "click", "aim") and not r.get("object") or do == "steer" and not r.get("player"):
                raise ValueError(f"{do}: hangi nesne olduğu yok")
            if do == "steer":
                r["keys"] = [key(x) for x in (r.get("keys") or ["left", "right"])][:2]
                if len(r["keys"]) < 2:
                    raise ValueError("steer iki tuş ister")
            if do in ("press", "hold"):
                r["keys"] = [key(x) for x in (r["keys"] if isinstance(r.get("keys"), list) else [r.get("keys")])]
                if not when:
                    raise ValueError(f"{do}: ne zaman (when) basılacağı yok")
            for at in ("in", "changed"):
                if when.get(at):
                    when[at] = local(when[at])
            r["axis"] = r.get("axis") if r.get("axis") in ("x", "y", "both") else "x"
            if r.get("meet") is not None:
                r["meet"] = (float(r["meet"]) - (ry if r["axis"] == "x" else rx)) / k
            plan.rules.append(r)
        if not plan.rules:
            raise ValueError("kural yok")
        return plan


def _cut(picture, o: dict, k: float):
    """The picture of a figure, as large as it is on the screen."""
    import cv2
    w, h = (float(v) for v in (o["look"] if isinstance(o["look"], (list, tuple)) else (32, 32)))
    if o.get("x") is None or o.get("y") is None or not 6 <= w <= 400 or not 6 <= h <= 400:
        raise ValueError(f"{o.get('name')}: resmiyle tanımam için x, y ve look: [genişlik, yükseklik] gerekir")
    x, y = float(o["x"]) - w / 2, float(o["y"]) - h / 2
    x, y, w, h = _snug(picture, x, y, w, h)
    part = picture[max(0, int(y)):int(y + h), max(0, int(x)):int(x + w), ::-1]
    if part.shape[0] < 6 or part.shape[1] < 6:
        raise ValueError(f"{o.get('name')}: görüntünün dışında")
    return cv2.resize(part, (max(6, round(part.shape[1] / k)), max(6, round(part.shape[0] / k))), interpolation=cv2.INTER_AREA)


def _snug(picture, x, y, w, h):
    """The box drawn close around the figure when it stands out from what is behind it: a model points a little beside it."""
    import cv2
    import numpy as np
    H, W = picture.shape[:2]
    l, u, r, d = int(max(0, x - w * 0.6)), int(max(0, y - h * 0.6)), int(min(W, x + w * 1.6)), int(min(H, y + h * 1.6))
    part = picture[u:d, l:r].astype(np.int16)
    if min(part.shape[:2]) < 8:
        return x, y, w, h
    behind = np.median(np.concatenate([part[0], part[:, 0], part[:, -1]]), axis=0)      # not the lowest row: that is the ground
    mask = (np.abs(part - behind).max(axis=2) > 45).astype(np.uint8)
    rows = mask.mean(axis=1)
    ground = next((i for i in range(len(rows) // 3, len(rows)) if rows[i] > 0.92), len(rows))       # a row that is full from side to side
    mask[ground:] = 0
    mid = (x + w / 2 - l, y + h / 2 - u)
    fit = [s for s in _spots(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), 20) if 0.6 * w <= s[2] <= 1.5 * w and 0.6 * h <= s[3] <= 1.5 * h]
    if not fit:
        return x, y, w, h
    b = min(fit, key=lambda s: math.dist((s[0] + s[2] / 2, s[1] + s[3] / 2), mid))
    return float(l + b[0]), float(u + b[1]), float(b[2]), float(b[3])


LIKE = 0.55                                               # how alike a figure and its picture must be


def looks_like(picture, thing: Thing, near=None) -> list[tuple]:
    """Where a figure stands that is known by its picture, turned to either side: near its last place first, for that is quick."""
    import cv2
    th, tw = thing.look.shape[:2]
    h, w = picture.shape[:2]
    l, u, r, d = 0, 0, w, h
    if near is not None:
        reach = max(70, 2 * max(tw, th))
        l, u = int(max(0, near[0] - tw / 2 - reach)), int(max(0, near[1] - th / 2 - reach))
        r, d = int(min(w, near[0] + tw / 2 + reach)), int(min(h, near[1] + th / 2 + reach))
    part = picture[u:d, l:r]
    small = 2 if near is None and min(tw, th) >= 20 else 1
    if part.shape[0] < th + small or part.shape[1] < tw + small:
        return []
    best = (LIKE, None)
    for look in (thing.look, thing.look[:, ::-1]):
        a, b = (part[::small, ::small], look[::small, ::small]) if small > 1 else (part, look)
        _low, score, _at, at = cv2.minMaxLoc(cv2.matchTemplate(a.copy(), b.copy(), cv2.TM_CCOEFF_NORMED))
        if score > best[0]:                                # two figures of one shape are told apart by their colours
            there = a[at[1]:at[1] + b.shape[0], at[0]:at[0] + b.shape[1]]
            if max(abs(float(there[..., i].mean()) - float(b[..., i].mean())) for i in range(3)) < 48:
                best = (score, at)
    return [(best[1][0] * small + l, best[1][1] * small + u, tw, th, tw * th)] if best[1] is not None else []


def learn(picture, x: float, y: float) -> tuple[tuple, float]:
    """(colour as blue, green, red; area) of what stands at x, y of the look. A point beside a small thing finds the thing: what differs from
    the ground around it counts."""
    import numpy as np
    h, w = picture.shape[:2]
    x, y = int(min(max(x, 0), w - 1)), int(min(max(y, 0), h - 1))
    r = 26
    l, t = max(0, x - r), max(0, y - r)
    patch = picture[t:y + r + 1, l:x + r + 1].astype(np.int16)
    rim = np.concatenate([patch[0], patch[-1], patch[:, 0], patch[:, -1]])
    ground = np.median(rim, axis=0)
    at = np.median(picture[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3), axis=0)
    if np.abs(at - ground).max() < 34:                     # the ground itself was pointed at: the nearest thing that is not ground
        ys, xs = np.nonzero(np.abs(patch - ground).max(axis=2) > 48)
        if len(xs):
            i = int(((xs + l - x) ** 2 + (ys + t - y) ** 2).argmin())
            ys2, xs2 = slice(max(0, ys[i] - 2), ys[i] + 3), slice(max(0, xs[i] - 2), xs[i] + 3)
            near = patch[ys2, xs2].reshape(-1, 3)
            far = np.abs(near - ground).max(axis=1)
            at = near[int(far.argmax())]
            y, x = int(ys[i] + t), int(xs[i] + l)
    spots = blobs(picture, tuple(int(v) for v in at), 42, 3)
    mine = [b for b in spots if b[0] - 3 <= x <= b[0] + b[2] + 3 and b[1] - 3 <= y <= b[1] + b[3] + 3]
    area = min((b[4] for b in mine), default=100.0)
    return (int(at[2]), int(at[1]), int(at[0])), float(area)


def blobs(picture, color, tol: int, least: float) -> list[tuple]:
    """(left, top, width, height, area) of every spot of this colour."""
    import cv2
    import numpy as np
    low, high = np.array([max(0, c - tol) for c in color], np.uint8), np.array([min(255, c + tol) for c in color], np.uint8)
    return _spots(cv2.inRange(picture, low, high), least)


def _spots(mask, least: float) -> list[tuple]:
    import cv2
    n, _labels, stats, _mid = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n > 1500:                                           # noise, not things
        return []
    return [tuple(int(v) for v in s) for s in stats[1:] if s[4] >= least]


# ── following one thing ────────────────────────────────────────────────────
class Track:
    def __init__(self, thing: Thing):
        self.thing, self.at, self.v, self.size, self.seen, self.all = thing, None, (0.0, 0.0), (0, 0), -9.0, []
        self.speeds: list = []
        self.past: deque = deque(maxlen=6)

    def update(self, found: list[tuple], now: float) -> None:
        t = self.thing
        if t.inside:
            l, u, w, h = t.inside
            found = [b for b in found if l <= b[0] + b[2] / 2 <= l + w and u <= b[1] + b[3] / 2 <= u + h]
        if t.area:                                         # letters of the same colour are not the ball
            found = [b for b in found if t.area * 0.3 <= b[4] <= t.area * 3.2]
        if t.many:
            dt = now - self.seen
            self.speeds = []
            for b in found:                                # many of a kind are told apart by where they stood a moment ago
                old = min(self.all, key=lambda o: math.dist(o[:2], b[:2]), default=None) if dt < LOST_S else None
                self.speeds.append(((b[0] - old[0]) / dt, (b[1] - old[1]) / dt) if old is not None and dt > 0 and math.dist(old[:2], b[:2]) < 3000 * dt + 8 else (0.0, 0.0))
            self.all, self.seen = found, now if found else self.seen
            return
        self.all = found
        if not found:
            return
        mid = [(b[0] + b[2] / 2, b[1] + b[3] / 2) for b in found]
        if self.at is not None and now - self.seen < LOST_S:
            dt = now - self.seen
            want = (self.at[0] + self.v[0] * dt, self.at[1] + self.v[1] * dt)
            i = min(range(len(mid)), key=lambda j: math.dist(mid[j], want))
        else:
            i = min(range(len(mid)), key=lambda j: abs(found[j][4] - (t.area or found[j][4])))
            self.past.clear()
        self.at, self.size, self.seen = mid[i], found[i][2:4], now
        self.past.append((now, *mid[i]))
        self.v = self._speed()

    def _speed(self) -> tuple[float, float]:
        """From the last pictures, begun anew at a bounce: the mean over a bounce would point nowhere."""
        out = []
        rows = list(self.past)
        for a in (1, 2):
            steps = [(rows[i + 1][a] - rows[i][a]) / max(1e-4, rows[i + 1][0] - rows[i][0]) for i in range(len(rows) - 1)]
            keep: list = []
            for s in reversed(steps):
                if keep and s * keep[0] < 0 and abs(s - keep[0]) > 40:
                    break
                keep.append(s)
            out.append(sorted(keep)[len(keep) // 2] if keep else 0.0)
        return out[0], out[1]

    def there(self, now: float) -> bool:
        return self.at is not None and now - self.seen < LOST_S

    def ahead(self, s: float) -> tuple[float, float]:
        return self.at[0] + self.v[0] * s, self.at[1] + self.v[1] * s

    def returns(self, axis: int, line: float, wide: float, deep: float) -> float | None:
        """...and where, when it flies away and is thrown back by the far wall."""
        v, at = self.v[1 - axis], self.at[1 - axis]
        if abs(v) < 20 or (line - at) * v > 0:
            return None
        half = self.size[1 - axis] / 2
        way = (at - half) + (line - half) if v < 0 else (deep - half - at) + (deep - half - line)
        side = self.size[axis] / 2
        room = max(1.0, wide - 2 * side)
        p = (self.at[axis] - side + self.v[axis] * max(0.0, way) / abs(v)) % (2 * room)
        return side + (p if p <= room else 2 * room - p)

    def meets(self, axis: int, line: float, wide: float) -> float | None:
        """Where on `axis` it will be when it crosses `line` on the other one, thrown back by the walls; None while it goes away from it."""
        v = self.v[1 - axis]
        gap = line - self.at[1 - axis]
        if abs(v) < 20 or gap * v < 0:
            return None
        half = self.size[axis] / 2
        room = max(1.0, wide - 2 * half)
        p = (self.at[axis] - half + self.v[axis] * gap / v) % (2 * room)
        return half + (p if p <= room else 2 * room - p)


# ── the hands ──────────────────────────────────────────────────────────────
class Hands:
    """Keys and pointer without the pauses that ordinary work needs. Games read the scan code, so on Windows that is what is sent."""
    _SCAN = {"left": (0x4B, 1), "right": (0x4D, 1), "up": (0x48, 1), "down": (0x50, 1), "space": (0x39, 0), "shift": (0x2A, 0)}
    _VK = {"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "space": 0x20, "shift": 0x10, "-": 0xBD, "+": 0xBB, ",": 0xBC, ".": 0xBE}

    def __init__(self):
        import platform
        self.down: set[str] = set()
        self.put = None                                    # where the pointer was left
        self.win = None
        if platform.system() == "Windows":
            import ctypes
            from ctypes import wintypes
            self.win = ctypes.WinDLL("user32")
            self.win.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
            self.win.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]

    def _key(self, k: str, up: bool) -> None:
        if self.win is None:
            from core.screenact import pyautogui
            (pyautogui.keyUp if up else pyautogui.keyDown)(k, _pause=False)
            return
        vk = self._VK.get(k) or ord(k.upper())
        scan, far = self._SCAN.get(k) or (self.win.MapVirtualKeyW(vk, 0) & 0xFF, 0)
        self.win.keybd_event(vk, scan, (1 if far else 0) | (2 if up else 0), 0)

    def press(self, k: str) -> None:
        if k not in self.down:
            self.down.add(k)
            self._key(k, False)

    def lift(self, k: str) -> None:
        if k in self.down:
            self.down.discard(k)
            self._key(k, True)

    def move(self, x: float, y: float) -> None:
        self.put = (int(x), int(y))
        if self.win is None:
            from core.screenact import pyautogui
            pyautogui.moveTo(*self.put, _pause=False)
            return
        self.win.SetCursorPos(*self.put)
        self.win.mouse_event(0x0001, 0, 0, 0, 0)           # SetCursorPos alone tells a page nothing

    def turn(self, dx: int, dy: int) -> None:
        """The view of a 3D game: the mouse goes on by so much from wherever it is."""
        if self.win is None:
            from core.screenact import pyautogui
            pyautogui.moveRel(dx, dy, _pause=False)
            return
        self.win.mouse_event(0x0001, dx & 0xFFFFFFFF, dy & 0xFFFFFFFF, 0, 0)

    def fire(self) -> None:
        if self.win is None:
            from core.screenact import pyautogui
            pyautogui.click(_pause=False)
            return
        self.win.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.012)                                  # a game that asks once a picture would miss a shorter one
        self.win.mouse_event(0x0004, 0, 0, 0, 0)

    def together(self, keys: list[str], seconds: float, wait=time.sleep) -> None:
        """All of them down in the same moment, and up again."""
        try:
            for k in keys:
                self.press(k)
            wait(seconds)
        finally:
            for k in keys:
                self.lift(k)

    def click(self, x: float, y: float) -> None:
        self.move(x, y)
        if self.win is None:
            from core.screenact import pyautogui
            pyautogui.click(_pause=False)
            return
        self.win.mouse_event(0x0002, 0, 0, 0, 0)
        self.win.mouse_event(0x0004, 0, 0, 0, 0)

    def where(self):
        from core import screenact
        return tuple(screenact.pyautogui.position())

    def shown(self) -> bool:
        """Can the pointer be seen? In doubt yes."""
        if self.win is None:
            return True
        import ctypes
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("cursor", ctypes.c_void_p), ("at", wintypes.POINT)]
        info = Info(size=ctypes.sizeof(Info))
        return not self.win.GetCursorInfo(ctypes.byref(info)) or bool(info.flags & 1 and info.cursor)

    def release(self) -> None:
        for k in list(self.down):
            try:
                self.lift(k)
            except Exception as exc:                       # noqa: BLE001 - the others are let go all the same
                _swallowed(exc)


class Eyes:
    """One part of the screen, again and again. One capture object for the whole game: making it costs more than a picture."""

    def __init__(self, region):
        import mss
        self.sct = mss.mss()
        self.at = {"left": region[0], "top": region[1], "width": region[2], "height": region[3]}

    def __call__(self):
        import numpy as np
        shot = self.sct.grab(self.at)
        picture = np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)[:, :, :3]
        if shot.width != self.at["width"]:                 # a Retina panel gives two dots for one
            import cv2
            picture = cv2.resize(picture, (self.at["width"], self.at["height"]), interpolation=cv2.INTER_NEAREST)
        return picture

    def close(self) -> None:
        self.sct.close()


# ── a figure on its way ────────────────────────────────────────────────────
TRIES = 5                                                 # a step that fails this often needs another way
STUCK_S = 2.2


class Way:
    """One figure's way through a level. keys() gives what must be down just now; nothing is known of the game but where the figure is seen."""

    def __init__(self, rule: dict):
        self.rule, self.steps, self.at, self.tries, self.done, self.hard = rule, rule["path"], 0, 0, False, 0
        self.since = self.jumped = -9.0
        self.best = math.inf
        self.last = None
        self.away = 0.0                                    # the jump key is not pressed again before this
        self.pace = 0.0                                    # how fast it walks: seen
        self.free = False                                  # what this step waited for has come: it is not asked again

    def _go(self, at: int, now: float) -> None:
        self.at, self.since, self.best, self.jumped, self.free = max(0, at), now, math.inf, -9.0, False

    def keys(self, me: Track, now: float, lag: float, so) -> set[str]:
        if self.done or me.at is None or now - me.seen > 4.0:
            return set()
        if not me.there(now):                              # behind the other figure: on from where it was last seen, and it comes out again
            me.v = (0.0, 0.0)
        if self.since < 0:
            self._go(0, now)
        k, step = self.rule["keys"], self.steps[self.at]
        wide, high = max(8.0, me.size[0]), max(8.0, me.size[1])
        vx = me.v[0]
        if len(me.past) > 1 and me.there(now):             # just set off: the mean over the last looks is still too slow
            (t0, x0), (t1, x1) = me.past[-2][:2], me.past[-1][:2]
            fresh = (x1 - x0) / max(1e-3, t1 - t0)
            vx = fresh if fresh * vx >= 0 and abs(fresh) > abs(vx) and abs(fresh) < 1500 else vx
        x = me.at[0] + vx * (lag + LATE_S + (now - me.seen))
        jump_s = now - self.last[2] if self.last is not None else 9.0
        if jump_s < 0.3 and (abs(me.at[0] - self.last[0]) > wide + 1.6 * self.pace * jump_s or abs(me.at[1] - self.last[1]) > high * 1.5 + 1600 * jump_s) and self.pace:       # fallen, and set back somewhere
            self.tries, self.hard = self.tries + 1, self.at
            me.past.clear()
            near = min(range(self.at + 1), key=lambda i: (round(math.dist(me.at, (self.steps[i]["x"], self.steps[i]["y"])) / (2 * wide)), i))
            self._go(near, now)
            step = self.steps[self.at]
        elif jump_s < 0.3:
            self.pace = max(self.pace, min(900.0, abs(me.v[0])))
        self.last = (*me.at, now)
        if step["wait"] and not self.free and not so(step["wait"]):
            self.since = now                               # standing still is what is wanted here
            return set()
        self.free = True
        gap, rise = step["x"] - x, me.at[1] - step["y"]
        flying = abs(me.v[1]) > 45
        near, leaps = max(7.0, wide * 0.45), self.at + 1 < len(self.steps) and self.steps[self.at + 1].get("jump") is True and not self.steps[self.at + 1]["wait"]
        if step.get("jump") is True and self.jumped > 0 and not leaps and self.at + 1 < len(self.steps):
            near = wide * 1.1                              # it has landed over there: no step back towards the edge for the sake of a few dots
        still = leaps and abs(vx) * (lag + LATE_S) > wide * 0.75       # so late a look: it stops before it leaps
        leaps = leaps and not still
        low, high_x = (min(me.at[0], x), max(me.at[0], x)) if leaps else (me.at[0], me.at[0])      # before a leap: by the time the key lands it is that far, not later over the edge
        if low - near <= step["x"] <= high_x + near and abs(rise) <= max(12.0, high * 0.75) and not flying and not still:
            if self.at + 1 >= len(self.steps):
                self.done = True
                return set()
            if self.at > 0:
                self.tries = max(0, self.tries - 1)
            self._go(self.at + 1, now)
            return self.keys(me, now, lag, so)
        if self.at and self.jumped > 0 and now - self.jumped > 0.4 and not flying and me.at[1] - self.steps[self.at - 1]["y"] > high * 0.8:      # it fell beside: from where it stands now
            self.tries, self.hard = self.tries + 1, self.at
            level = [i for i in range(self.at) if abs(self.steps[i]["y"] - me.at[1]) <= high * 0.75]
            self._go(level[-1] if level else self.at - 1, now)
            return set()
        if self.at and self.jumped > 0 and now - self.jumped > 0.45 and not flying and step.get("jump") is True and abs(step["x"] - me.at[0]) > wide * 1.3 and abs(rise) < high:
            self.tries, self.hard = self.tries + 1, self.at      # it came down short, or was set back: once more from the edge
            self._go(self.at - 1, now)
            return set()
        far = abs(step["x"] - me.at[0]) + abs(rise)
        if far < self.best - 3:
            self.best, self.since = far, now
        if now - self.since > STUCK_S and not flying:      # back to the place before, and once more
            self.tries, self.hard = self.tries + 1, self.at
            self._go(self.at - 1 if self.at else 0, now)
            return set()
        out = set()
        leap = step.get("jump") is True and self.jumped < 0
        if leap and (flying or now <= self.away):          # not landed yet: a step now would lead over the edge without the leap
            return out
        dead = max(4.0, wide * 0.16, abs(vx) * lag * 0.6)
        if flying and self.jumped > 0 and gap * (step["x"] - self.steps[self.at - 1]["x"] if self.at else gap) < 0:
            dead = wide * 2.2                              # a little too far is good; turning back in the air ends in what was leapt over
        if abs(gap) > dead:
            out.add(k["right" if gap > 0 else "left"])
        if k.get("jump"):
            up = step.get("jump") is True and self.jumped < 0 or rise > high * 0.8
            if self.jumped > 0 and now - self.jumped < float(step.get("hold") or 0.3):
                out.add(k["jump"])
            elif up and not flying and now > self.away and (self.jumped < 0 or now - self.jumped > 0.6):
                self.jumped, self.away = now, now + 0.45
                out.add(k["jump"])
        return out


class Sight:
    """Turns the view until the thing stands in the middle, as an eye does: one whole turn, a moment until it is seen, then the small rest. How far one step
    of the mouse turns it is not known beforehand: the first step tells."""
    FLIGHT_S = 0.10                                        # so long until a turn is surely seen on the screen

    def __init__(self):
        self.per = 0.0                                     # dots for one step of the mouse; 0: not known yet
        self.last = None                                   # (when, how far it was off, step)
        self.drift = (0.0, 0.0)                            # it moves by itself: dots a second
        self.seen_at = None
        self.calm = None                                   # how far off it was at the look before
        self.sure = 0                                      # so many turns ended where they should
        self.gone = None                                   # (since when nothing is seen, how often was looked around, when last)

    def search(self, now: float, wide: float) -> tuple[int, int]:
        """How far to turn while nothing is in view: back to where it was last seen, then all around, on three heights."""
        if self.gone is None:
            self.gone = [now, 0, now]
        if now - self.gone[2] < 0.2 or self.gone[1] >= 60:
            return 0, 0
        self.gone[1:] = [self.gone[1] + 1, now]
        n, last, per = self.gone[1], self.last, self.per or 1.0
        self.last, self.drift = None, (0.0, 0.0)
        if n == 1 and last is not None and last[2] != (0, 0):
            self.per = 0.0                                 # that turn went wrong, so the measure was wrong: it is taken anew
            return -last[2][0], -last[2][1]
        if n % 12 == 0:
            return 0, int(wide * (0.25 if n % 36 != 24 else -0.5) / per)
        return int(wide * 0.4 / per), 0

    def turn(self, off, now: float) -> tuple[int, int]:
        calm, self.calm = self.calm, off
        if self.last is not None:                          # the turn before must have arrived and come to rest: a second one on top of it would go twice as far
            at, was, step = self.last
            far = math.hypot(*step) * self.per
            rests = calm is not None and math.dist(calm, off) < max(1.5, 0.2 * far)
            if now - at < 0.4 and not (now - at >= 0.05 and rests and math.dist(off, was) > max(2.0, 0.3 * far)) and not (self.per and far < 5 and now - at >= self.FLIGHT_S):
                return 0, 0
        if not self.per:
            if self.last is None:
                if self.seen_at is None or now - self.seen_at[0] > 0.6:
                    self.seen_at = (now, off)
                    return 0, 0
                if now - self.seen_at[0] < 0.12:
                    return 0, 0                            # first: does it move by itself?
                was_at, was = self.seen_at
                self.drift, self.seen_at = tuple((off[i] - was[i]) / (now - was_at) for i in (0, 1)), None
                a = 0 if abs(off[0]) >= abs(off[1]) else 1
                step = tuple(int(math.copysign(24, off[i])) if i == a else 0 for i in (0, 1))
                self.last = (now, off, step)
                return step
            at, was, step = self.last
            a = 0 if step[0] else 1
            per = (was[a] + self.drift[a] * (now - at) - off[a]) / step[a]
            self.per, self.last = max(0.05, min(20.0, per)) if per > 0.02 else 0.0, None
            if not self.per:
                return 0, 0                                # nothing turned yet: the first step is taken again
        elif self.last is not None:
            at, was, step = self.last
            a = 0 if abs(step[0]) >= abs(step[1]) else 1
            rest = math.dist(off, [was[i] - self.per * step[i] for i in (0, 1)])
            if abs(step[a]) > 6 and rest < 0.6 * math.hypot(*was):                           # Windows turns a quick hand further than a slow one: the measure follows
                now_per = (was[a] - off[a]) / step[a]
                self.sure += 1
                if 0.33 < now_per / self.per < 3:
                    self.per += 0.4 * (now_per - self.per)
            slid = [(off[i] - (was[i] - self.per * step[i])) / max(0.02, now - at) for i in (0, 1)]
            self.drift = tuple(0.5 * d + 0.5 * s if abs(s) < 250 else 0.0 for d, s in zip(self.drift, slid))      # more than that is another target
        part = 0.5 if self.sure < 2 else 1.0               # the first turns are careful ones: too far would lose it from view
        want = [(off[i] + self.drift[i] * self.FLIGHT_S) * part for i in (0, 1)]
        step = tuple(int(max(-1500, min(1500, round(v * 0.95 / self.per)))) if abs(v) > 2 else 0 for v in want)
        self.last = (now, off, step)
        return step


# ── playing ────────────────────────────────────────────────────────────────
class Player:
    """play() until it is over; why it ended and what was done in `report`. `plan` may be changed by another thread meanwhile (swap)."""

    def __init__(self, plan: Plan, *, eyes=None, hands=None, clock=time.perf_counter, sleep=time.sleep, front=lambda: "", check=lambda: None, hz: float = HZ):
        self.plan, self.hands, self.clock, self.sleep, self.front, self.check, self.hz = plan, hands or Hands(), clock, sleep, front, check, hz
        self.eyes = eyes
        self.acts = self.looks = 0
        self.report, self.lag = "", 0.02
        self._next: Plan | None = None
        self._mu = threading.Lock()
        self._begin()

    def _begin(self) -> None:
        self.tracks = {n: Track(t) for n, t in self.plan.things.items()}
        self.last: dict[int, float] = {}
        self.lift_at: dict[str, float] = {}
        self.first: dict[int, object] = {}
        self.sent: dict[int, deque] = {}                   # [from, to, direction] of the keys that steer
        self.paces: dict[int, deque] = {}                  # how fast each steered thing goes: seen
        self.clicked: list[tuple] = []
        self.astray = False
        self.ways = {i: Way(r) for i, r in enumerate(self.plan.rules) if r["do"] == "path"}
        self.sights = {i: Sight() for i, r in enumerate(self.plan.rules) if r["do"] == "aim"}

    def troubled(self) -> str:
        """What goes wrong just now, or '': while all goes well no model need be asked."""
        now = self.clock()
        lost = [n for n, t in self.tracks.items() if not t.thing.many and now - t.seen > 1.5]
        stuck = [f"{w.rule['player']} {w.hard + 1}. adımda {w.tries} kez olmadı" for w in self.ways.values() if w.tries]
        return "; ".join(([f"görünmeyen: {', '.join(lost)}"] if lost else []) + stuck + (["hiç hamle yapılmadı"] if not self.acts else []))

    def swap(self, plan: Plan) -> None:
        with self._mu:
            self._next = plan

    def play(self) -> str:
        eyes = self.eyes or Eyes(self.plan.region)
        if self.sights:                                    # the pointer begins inside the game
            l, u, w, h = self.plan.region
            self.hands.move(l + w / 2, u + h / 2)
            self.hands.put = None                          # from here on the game moves it, not the user
        began = now = self.clock()
        program, asked, moved, before, own = self.front(), began, began, None, 0
        try:
            while True:
                t0 = self.clock()
                self.check()
                with self._mu:
                    fresh, self._next = self._next, None
                if fresh is not None:
                    self.hands.release()
                    if fresh.region != self.plan.region and self.eyes is None:
                        eyes.close()
                        eyes = Eyes(fresh.region)
                    self.plan, before = fresh, None
                    self._begin()
                picture = eyes()
                now = self.clock()
                self.looks += 1
                self.lag = self.lag * 0.9 + (now - t0) * 0.1
                small = picture[::4, ::4].astype("int16")
                if before is None or before.shape != small.shape or (abs(small - before).max(axis=2) > 24).sum() > 2:
                    moved = now
                self._see(picture, small, before, now)
                before = small
                if now - began >= self.plan.seconds:
                    return self._over(began, now, "süre doldu")
                if now - moved >= self.plan.still:
                    return self._over(began, now, "sahne durdu; tur bitmiş olabilir")
                if now - asked > 0.25:
                    asked = now
                    if self.front() != program:
                        return self._over(began, now, "öne başka bir program geldi")
                if self.hands.put is not None:
                    at = self.hands.where()
                    own = own + 1 if math.dist(at, self.hands.put) > TOUCH_PX else 0
                    if own >= 3:
                        return self._over(began, now, "fareyi kullanıcı aldı")
                self._act(picture, now)
                if self.astray:
                    return self._over(began, now, "oyun fareyi bıraktı; tur bitmiş olabilir")
                if self.ways and all(w.done for w in self.ways.values()):
                    return self._over(began, now, "yol bitti")
                lost = next((w for w in self.ways.values() if w.tries >= TRIES), None)
                if lost is not None:
                    return self._over(began, now, f"takıldı: {lost.rule['player']}, yolun {lost.hard + 1}. adımı {TRIES} kez olmadı; yolu başka çiz")
                left = 1 / self.hz - (self.clock() - t0)
                if left > 0:
                    self.sleep(left)
        finally:
            self.hands.release()
            if self.sights:                                # a turned view leaves the pointer at the edge of the screen, and a corner stops every later move
                l, u, w, h = self.plan.region
                self.hands.move(l + w / 2, u + h / 2)
            if self.eyes is None:
                eyes.close()

    def _over(self, began, now, why) -> str:
        s = max(0.01, now - began)
        ways = "".join(f"; {w.rule['player']}: {'yolunu bitirdi' if w.done else f'{w.at}/{len(w.steps)} adım'}" for w in self.ways.values())
        self.report = f"{s:.0f} sn oynandı, {self.acts} hamle, saniyede {self.looks / s:.0f} bakış{ways}; bitti: {why}"
        return why

    def _see(self, picture, small, before, now) -> None:
        moving = None
        for t in self.tracks.values():
            if t.thing.moving:
                if moving is None:
                    moving = []
                    if before is not None and before.shape == small.shape:
                        import cv2
                        import numpy as np
                        mask = (abs(small - before).max(axis=2) > 28).astype(np.uint8)
                        mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
                        moving = [(l * 4, u * 4, w * 4, h * 4, a * 16) for l, u, w, h, a in _spots(mask, 2)]
                t.update(moving, now)
            elif t.thing.look is not None:
                near = t.at if t.there(now) else None
                t.update(looks_like(picture, t.thing, near) or (looks_like(picture, t.thing) if near is not None else []), now)
            else:
                t.update(blobs(picture, t.thing.color, t.thing.tol, max(3.0, t.thing.area * 0.3)), now)
                if t.seen < 0 and self.looks % 15 == 0 and t.thing.tol < 80:
                    t.thing.tol += 12                      # never seen yet: the look was a compressed picture and its colours are not exact

    # one rule after another; a key that no rule wants any more is let go
    def _act(self, picture, now) -> None:
        l, u, w, h = self.plan.region
        for k, at in list(self.lift_at.items()):
            if now >= at:
                self.hands.lift(k)
                del self.lift_at[k]
        want: set[str] = set()
        steered: set[str] = set()
        for i, r in enumerate(self.plan.rules):
            do = r["do"]
            wait = now - self.last.get(i, -9e9) < float(r.get("cooldown") or (0.12 if do == "click" else 0.2))
            if do == "mouse":
                spot = self._goal(r, now)
                if spot is not None:
                    x, y = spot
                    here = self.hands.put or self.hands.where()
                    self.hands.move(l + min(max(x, 1), w - 2) if x is not None else min(max(here[0], l + 1), l + w - 2), u + min(max(y, 1), h - 2) if y is not None else min(max(here[1], u + 1), u + h - 2))
                    self.acts += 1
            elif do == "steer":
                steered |= set(r["keys"])
                me, spot = self.tracks[r["player"]], self._goal(r, now)
                if me.there(now) and spot is not None:
                    a = 1 if r["axis"] == "y" else 0
                    seen, held = self.paces.setdefault(i, deque(maxlen=15)), self.sent.get(i)
                    if abs(me.v[a]) > 100 and (not held or held[-1][1] is None and now - held[-1][0] > 0.2):
                        seen.append(min(3000.0, abs(me.v[a])))      # only while a key has long been down, and the middle one: a single look errs
                    pace = sorted(seen)[len(seen) // 2] if len(seen) > 2 else 0.0
                    if pace > 100:                         # what the hands did and the picture does not show yet is added: else it would be done twice
                        sent, since = self.sent.setdefault(i, deque(maxlen=24)), now - self.lag - LATE_S
                        if sent and sent[-1][1] is None and not (r["keys"][1 if sent[-1][2] > 0 else 0]) in self.hands.down:
                            sent[-1][1] = now
                        on = sum(d * max(0.0, (e if e is not None else now) - max(b, since)) for b, e, d in sent if e is None or e > since)
                        gap = spot[a] - min(max(me.at[a] + pace * on, 0), w if a == 0 else h)
                    else:
                        gap = spot[a] - me.ahead(self.lag + 0.02)[a]
                    dead = float(r.get("dead") or max(6.0, me.size[a] * 0.2))
                    if r.get("away"):
                        gap = (-gap or 1.0) if abs(gap) < float(r.get("dead") or me.size[a] * 1.6) else 0.0
                        dead = 0.0
                    if abs(gap) > dead:
                        k = r["keys"][1 if gap > 0 else 0]
                        if not r.get("away") and pace > 100 and abs(gap) / pace < self.lag * 1.2:      # it would be past before the next look: just as long as needed
                            self.hands.lift(r["keys"][0 if gap > 0 else 1])
                            b = self.clock()
                            self.hands.press(k)
                            self.sleep(abs(gap) / pace)
                            self.hands.lift(k)
                            if sent and sent[-1][1] is None:
                                sent[-1][1] = b
                            sent.append([b, self.clock(), 1 if gap > 0 else -1])
                            self.acts += 1
                        else:
                            want.add(k)
                            if pace > 100 and (not sent or sent[-1][1] is not None or sent[-1][2] * gap < 0):
                                if sent and sent[-1][1] is None:
                                    sent[-1][1] = now
                                sent.append([now, None, 1 if gap > 0 else -1])
            elif do == "path":
                way, me = self.ways[i], self.tracks[r["player"]]
                steered |= set(r["keys"].values())
                keys = way.keys(me, now, self.lag, lambda when, i=i, at=way.at: self._so((i, at), when, picture, now))
                want |= keys
            elif do == "aim":
                self._aim(i, r, now, wait)
            elif do == "click" and not wait:
                t = self.tracks[r["object"]]
                self.clicked = [c for c in self.clicked if now - c[2] < 0.35]
                spots = [((b[0] + b[2] / 2, b[1] + b[3] / 2)) for b in t.all] if t.thing.many else [t.ahead(self.lag + 0.015)] if t.there(now) else []
                spots = [s for s in spots if 0 <= s[0] < w and 0 <= s[1] < h and all(math.dist(s, c[:2]) > 14 for c in self.clicked)]
                if spots and (not r["when"] or self._so(i, r["when"], picture, now)):
                    self.hands.click(l + spots[0][0], u + spots[0][1])
                    self.clicked.append((*spots[0], now))
                    self.last[i] = now
                    self.acts += 1
            elif do in ("press", "hold"):
                so = self._so(i, r["when"], picture, now)
                if do == "hold" and so:
                    want |= set(r["keys"])
                steered |= set(r["keys"]) if do == "hold" else set()
                if do == "press" and so and not wait:
                    for k in r["keys"]:
                        self.hands.press(k)
                        self.lift_at[k] = now + max(0.03, min(2.0, float(r.get("seconds") or 0.06)))
                    self.last[i] = now
                    self.acts += 1
        for k in steered - want - set(self.lift_at):
            self.hands.lift(k)
        for k in want:
            if k not in self.hands.down:
                self.acts += 1
            self.hands.press(k)

    def _aim(self, i: int, r: dict, now: float, wait: bool) -> None:
        t, sight = self.tracks[r["object"]], self.sights[i]
        l, u, w, h = self.plan.region
        x, y = self.hands.where()
        if not (l <= x < l + w and u <= y < u + h) and self.hands.shown():       # a game that holds the pointer hides it: it has let go, and the next shot would hit something else
            self.astray = True
            return
        seen = t.all if t.thing.many else [(t.at[0] - t.size[0] / 2, t.at[1] - t.size[1] / 2, *t.size)] if t.there(now) else []
        if not seen:
            turn = sight.search(now, w)
            if turn != (0, 0):
                self.hands.turn(*turn)
                self.acts += 1
            return
        sight.gone = None
        off, size = min((((b[0] + b[2] / 2 - w / 2, b[1] + b[3] / 2 - h / 2), b[2:4]) for b in seen), key=lambda s: math.hypot(*s[0]))
        turn = sight.turn(off, now)
        if turn != (0, 0):
            self.hands.turn(*turn)
            self.acts += 1
        if r.get("fire") and not wait and abs(off[0]) < size[0] * 0.42 and abs(off[1]) < size[1] * 0.42:
            if r["fire"] == "left":
                self.hands.fire()
            else:
                self.hands.press(r["fire"])
                self.lift_at[r["fire"]] = now + 0.05
            self.last[i] = now
            sight.last, sight.calm, sight.drift = None, None, (0.0, 0.0)     # what is seen next may be another target: nothing is learnt from it
            self.acts += 1

    def _goal(self, r, now):
        """(x, y) in the region where it should be; None on an axis that does not matter, None altogether when the thing is not seen."""
        t = self.tracks[r["object"]]
        _l, _u, w, h = self.plan.region
        if t.thing.many:
            me = self.tracks.get(r.get("player"))
            if not t.all:
                return None
            here = me.at if me is not None and me.at is not None else (w / 2, h / 2)
            b = min(t.all, key=lambda b: math.dist((b[0] + b[2] / 2, b[1] + b[3] / 2), here))
            at = (b[0] + b[2] / 2, b[1] + b[3] / 2)
        elif not t.there(now):
            return None
        else:
            at = t.ahead(self.lag + 0.01)
        axis = r["axis"]
        if axis == "both":
            return at
        a = 0 if axis == "x" else 1
        value = at[a]
        if r.get("meet") is not None and not t.thing.many:
            met = t.meets(a, r["meet"], w if a == 0 else h)
            wide = w if a == 0 else h
            back = t.returns(a, r["meet"], wide, h if a == 0 else w) if met is None else None
            value = met if met is not None else (at[a] + wide / 2) / 2 if back is None else 0.75 * back + 0.25 * wide / 2      # it flies away: towards where it will come back
        return (value, None) if a == 0 else (None, value)

    def _so(self, i, when: dict, picture, now) -> bool:
        if when.get("changed"):
            import numpy as np
            l, u, w, h = (int(v) for v in when["changed"])
            l, u = max(0, l), max(0, u)
            part = picture[u:u + max(2, h), l:l + max(2, w)][::2, ::2].astype(np.int16)
            first = self.first.setdefault(i, part)
            return part.size > 0 and first.shape == part.shape and float((abs(part - first).max(axis=2) > 40).mean()) > 0.12
        if not when.get("object"):
            return not when
        t = self.tracks[when["object"]]
        seen = t.all if t.thing.many else [(t.at[0] - t.size[0] / 2, t.at[1] - t.size[1] / 2, *t.size)] if t.there(now) else []
        if when.get("gone"):
            return not seen
        if when.get("within") is not None and when.get("player"):
            me = self.tracks[when["player"]]
            return me.there(now) and self._soon(t, me, float(when["within"]) + 1.5 * self.lag + LATE_S, seen)      # the picture is old, half a look may pass, the key lands later
        if when.get("in"):
            l, u, w, h = when["in"]
            vx, vy = (0.0, 0.0) if t.thing.many else (t.v[0] * self.lag, t.v[1] * self.lag)
            return any(b[0] + vx < l + w and b[0] + b[2] + vx > l and b[1] + vy < u + h and b[1] + b[3] + vy > u for b in seen)
        return bool(seen)

    @staticmethod
    def _soon(t: Track, me: Track, within: float, seen) -> bool:
        """Will one of them stand where the player stands within so many seconds?"""
        (px, py), (pw, ph) = me.at, me.size
        for b, (vx, vy) in zip(seen, t.speeds if t.thing.many else [t.v]):
            for part in (0.25, 0.5, 0.75, 1.0):
                x, y = b[0] + vx * within * part, b[1] + vy * within * part
                if x < px + pw / 2 and x + b[2] > px - pw / 2 and y < py + ph / 2 + 4 and y + b[3] > py - ph / 2 - 4:
                    return True
        return False
