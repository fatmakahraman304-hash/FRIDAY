"""Inside the rooms: furniture layout, reflected ceiling plan, electrical and lighting plan.

Rule-based, from the same Building as every other drawing, so a piece of furniture never stands in a
door swing, a wardrobe never stands in front of a window, a switch is on the latch side of the door
and a light is over the bed's foot, the dining table or the middle of the seating group.

    furniture(b, level)  -> [Piece]                     every piece with its footprint and what it is
    services(b, level)   -> {"lights", "switches", "outlets", "panel", "circuits", "ceilings"}
    furniture_plan(b, level) / ceiling_plan(b, level) / electrical_plan(b, level) -> Drawing

The architect can place pieces themselves: plan["furniture"] = {"Salon": [{"item": "sofa",
"rect": [x0, y0, x1, y1]}, ...]} replaces the automatic layout of that room; plan["furniture"] =
false leaves every room empty; plan["services"] = false leaves out the ceiling and electrical plans.
The electrical plan is a design-stage layout, not a substitute for the engineer's installation project.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

# ── what a room is ───────────────────────────────────────────────────────────
TYPES = [
    ("shaft", r"^asansör(?: kuyusu)?(?: \d+)?$|^asansor(?: kuyusu)?(?: \d+)?$|galeri bo[sş]"),            # nothing stands in it, nothing hangs from it
    ("stairs", r"merdiven|stair"),
    ("cinema", r"sinema"), ("gym", r"spor|fitness"), ("hobby", r"hobi|oyun"), ("technical", r"teknik|kazan|tesisat"), ("dressing", r"giyinme|dressing"),
    ("bath", r"banyo|duş|dus\b|bath|ebeveyn banyo"),
    ("wc", r"\bwc\b|tuvalet|lavabo|toilet"),
    ("kitchen", r"mutfak|kitchen|kitchenette"),
    ("bedroom", r"yatak|bedroom|ebeveyn|çocuk|cocuk|misafir od"),
    ("meeting", r"toplantı|toplanti|meeting"),
    ("living", r"salon|oturma|living|yaşam|yasam|aile"),
    ("dining", r"yemek|dining"),
    ("study", r"çalışma|calisma|ofis|office|study|kütüphane|kutuphane"),
    ("hall", r"hol|antre|giriş|giris|koridor|hall|corridor|sofa\b|geçiş|gecis"),
    ("laundry", r"çamaşır|camasir|kiler|depo|laundry|storage|vestiyer|giyinme"),
]


def room_type(name: str) -> str:
    low = str(name or "").translate({ord("İ"): "i", ord("I"): "ı"}).lower()
    for kind, pattern in TYPES:
        if re.search(pattern, low):
            return kind
    return "room"


def open_plan(name: str) -> bool:
    """A living room and a kitchen in one: "Salon + mutfak", "Açık mutfaklı salon"."""
    low = str(name or "").translate({ord("İ"): "i", ord("I"): "ı"}).lower()
    return room_type(name) == "kitchen" and bool(re.search(r"salon|oturma|living|yaşam|yasam", low))


WET = {"bath", "wc", "kitchen", "laundry"}


# ── geometry helpers ─────────────────────────────────────────────────────────
def _hit(a, b, gap=0.0):
    return a[0] < b[2] - gap and b[0] < a[2] - gap and a[1] < b[3] - gap and b[1] < a[3] - gap


def _within(r, box, tol=1e-6):
    return r[0] >= box[0] - tol and r[1] >= box[1] - tol and r[2] <= box[2] + tol and r[3] <= box[3] + tol


def _norm(rect):
    x0, y0, x1, y1 = (float(v) for v in rect)
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


@dataclass
class Piece:
    kind: str
    name: str
    rect: tuple                 # x0, y0, x1, y1 (metres, axis-aligned)
    side: str = ""             # the wall it stands against: S (y0), N (y1), W (x0), E (x1); "" free-standing
    height: float = 0.75
    room: str = ""
    parts: list = field(default_factory=list)   # extra symbols (pillows, burners …) as (kind, data)
    front: str = "S"           # which way a free-standing piece is turned


HEIGHT = {"bed": 0.5, "nightstand": 0.5, "wardrobe": 2.2, "desk": 0.75, "chair": 0.9, "sofa": 0.85, "armchair": 0.85,
          "coffee": 0.4, "tv": 0.5, "table": 0.75, "counter": 0.9, "fridge": 1.85, "wc": 0.4, "basin": 0.85,
          "shower": 0.05, "bath": 0.55, "washer": 0.85, "shoe": 1.0, "shelf": 2.0, "meeting": 0.75, "console": 0.8, "lamp": 1.6, "screen": 2.2, "billiard": 0.85, "treadmill": 1.3, "bike": 1.2,
          "bench": 0.5, "boiler": 1.4, "tank": 1.8}
NAMES = {"bed": "Yatak", "nightstand": "Komodin", "wardrobe": "Gardırop", "desk": "Çalışma masası", "chair": "Sandalye",
         "sofa": "Kanepe", "armchair": "Berjer", "coffee": "Orta sehpa", "tv": "TV ünitesi", "table": "Yemek masası",
         "counter": "Tezgah", "fridge": "Buzdolabı", "wc": "Klozet", "basin": "Lavabo", "shower": "Duş teknesi",
         "bath": "Küvet", "washer": "Çamaşır makinesi", "shoe": "Ayakkabılık", "shelf": "Kitaplık",
         "meeting": "Toplantı masası", "console": "Konsol", "lamp": "Lambader", "screen": "Perde", "billiard": "Bilardo masası", "treadmill": "Koşu bandı",
         "bike": "Kondisyon bisikleti", "bench": "Ağırlık sehpası", "boiler": "Kazan / ısı pompası", "tank": "Su deposu"}


class RoomFit:
    """One room's free floor: what is blocked (door swings, stairs, windows for tall pieces) and what is placed."""

    def __init__(self, b, level, room):
        self.b, self.level, self.room = b, level, room
        self.name = str(room.get("name", ""))
        x0, y0, x1, y1 = _norm(room["rect"])
        k = 0.06                                                  # half an inner wall / finish
        self.box = (x0 + k, y0 + k, x1 - k, y1 - k)
        self.blocked = []                                         # rects nothing may stand in
        self.windows = {"S": [], "N": [], "W": [], "E": []}       # spans along a side with a window
        self.doors = []                                           # (centre, hinge point, latch point, into-room dir, width, kind)
        self.pieces = []
        self.zones = []                                           # use zones of placed pieces
        self._openings()
        if b.stairs:
            st = _norm(b.stairs)
            if _hit(st, self.box):
                self.blocked.append(st)

    def _openings(self):
        f = self.b.levels[self.level]
        x0, y0, x1, y1 = self.box
        for w in f.walls:
            dx, dy = w.dir
            horizontal = abs(dx) >= abs(dy)
            tol = w.t / 2 + 0.12
            for o in w.openings:
                a, e = w.point(o.u - o.width / 2), w.point(o.u + o.width / 2)
                if o.flip:
                    a, e = e, a
                c = w.point(o.u)
                if horizontal:
                    side = "S" if abs(c[1] - y0) <= tol else "N" if abs(c[1] - y1) <= tol else None
                    span = tuple(sorted((a[0], e[0])))
                    lo, hi = x0, x1
                else:
                    side = "W" if abs(c[0] - x0) <= tol else "E" if abs(c[0] - x1) <= tol else None
                    span = tuple(sorted((a[1], e[1])))
                    lo, hi = y0, y1
                if side is None or min(span[1], hi) - max(span[0], lo) < 0.05:
                    continue
                if o.kind == "window":
                    self.windows[side].append(span)
                    continue
                # a door: its swing (or the clear space in front of it) belongs to nobody
                inward = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}[side]
                reach = min(o.width, 1.0) + 0.1
                if side == "S":
                    z = (span[0] - 0.1, y0, span[1] + 0.1, y0 + reach)
                elif side == "N":
                    z = (span[0] - 0.1, y1 - reach, span[1] + 0.1, y1)
                elif side == "W":
                    z = (x0, span[0] - 0.1, x0 + reach, span[1] + 0.1)
                else:
                    z = (x1 - reach, span[0] - 0.1, x1, span[1] + 0.1)
                self.blocked.append(z)
                # hinge at u0, latch at u1 (as the plan draws the leaf)
                self.doors.append({"centre": c, "hinge": a, "latch": e, "inward": inward, "width": o.width,
                                   "kind": o.kind, "side": side, "span": span})

    def free(self, r, gap=0.0):
        if not _within(r, self.box):
            return False
        if any(_hit(r, z) for z in self.blocked):
            return False
        if any(_hit(r, p.rect, gap) for p in self.pieces):
            return False
        return not any(_hit(r, z) for z in self.zones)

    def against(self, side, start, w, d):
        x0, y0, x1, y1 = self.box
        if side == "S":
            return (start, y0, start + w, y0 + d)
        if side == "N":
            return (start, y1 - d, start + w, y1)
        if side == "W":
            return (x0, start, x0 + d, start + w)
        return (x1 - d, start, x1, start + w)

    def span(self, side):
        x0, y0, x1, y1 = self.box
        return (x0, x1) if side in ("S", "N") else (y0, y1)

    def length(self, side):
        a, b = self.span(side)
        return b - a

    def depth(self, side):
        x0, y0, x1, y1 = self.box
        return (y1 - y0) if side in ("S", "N") else (x1 - x0)

    def window_free(self, side, a, b):
        return not any(lo < b and a < hi for lo, hi in self.windows[side])

    def zone(self, r, side, depth):
        """The space in front of a piece (to open a wardrobe, sit at a desk, walk past a bed)."""
        x0, y0, x1, y1 = r
        if side == "S":
            return (x0, y1, x1, y1 + depth)
        if side == "N":
            return (x0, y0 - depth, x1, y0)
        if side == "W":
            return (x1, y0, x1 + depth, y1)
        if side == "E":
            return (x0 - depth, y0, x0, y1)
        return (x0 - depth, y0 - depth, x1 + depth, y1 + depth)

    def place(self, kind, w, d, sides=None, prefer="centre", tall=False, use=0.6, window_ok=True, name=None,
              starts=None):
        """The first free position against one of the sides; prefer centre | corner | <coordinate>."""
        sides = sides or self.sides_by_length()
        for side in sides:
            a, b = self.span(side)
            if b - a < w:
                continue
            if starts is not None:
                cands = [s for s in starts if a - 1e-6 <= s <= b - w + 1e-6]
            else:
                mid = (a + b - w) / 2
                steps = [a + k * 0.05 for k in range(int((b - w - a) / 0.05) + 1)]
                if prefer == "corner":
                    cands = sorted(steps, key=lambda s: min(abs(s - a), abs(b - w - s)))
                elif isinstance(prefer, (int, float)):
                    cands = sorted(steps, key=lambda s: abs(s + w / 2 - prefer))
                else:
                    cands = sorted(steps, key=lambda s: abs(s - mid))
            for s in cands:
                r = self.against(side, s, w, d)
                if (tall or not window_ok) and not self.window_free(side, s, s + w):
                    continue
                z = self.zone(r, side, use)
                zc = (max(z[0], self.box[0]), max(z[1], self.box[1]), min(z[2], self.box[2]), min(z[3], self.box[3]))
                if not self.free(r):
                    continue
                if any(_hit(zc, p.rect) for p in self.pieces):
                    continue
                if use and (zc[2] - zc[0] < 1e-6 or zc[3] - zc[1] < 1e-6 or
                            (side in ("S", "N") and zc[3] - zc[1] < use * 0.7) or
                            (side in ("W", "E") and zc[2] - zc[0] < use * 0.7)):
                    continue
                piece = Piece(kind, name or NAMES.get(kind, kind), r, side, HEIGHT.get(kind, 0.75), self.name)
                self.pieces.append(piece)
                if use:
                    self.zones.append(zc)
                return piece
        return None

    def free_piece(self, kind, r, name=None, use=0.0):
        if not self.free(r):
            return None
        piece = Piece(kind, name or NAMES.get(kind, kind), r, "", HEIGHT.get(kind, 0.75), self.name)
        self.pieces.append(piece)
        if use:
            self.zones.append((r[0] - use, r[1] - use, r[2] + use, r[3] + use))
        return piece

    def sides_by_length(self, window_free_first=False):
        sides = sorted("SNWE", key=lambda s: -self.length(s))
        if window_free_first:
            sides.sort(key=lambda s: len(self.windows[s]) > 0)
        return sides

    def opposite(self, side):
        return {"S": "N", "N": "S", "W": "E", "E": "W"}[side]


# ── layouts per room type ────────────────────────────────────────────────────
def _bedroom(f: RoomFit):
    x0, y0, x1, y1 = f.box
    area = (x1 - x0) * (y1 - y0)
    double = area >= 10.5 and min(x1 - x0, y1 - y0) >= 2.9
    bw, bl = (1.6, 2.0) if double else (0.9, 2.0)
    bed = None
    for side in f.sides_by_length(window_free_first=True):
        if f.depth(side) < bl + 0.6:
            continue
        bed = f.place("bed", bw, bl, [side], "centre", window_ok=False, use=0.6) or \
            f.place("bed", bw, bl, [side], "centre", use=0.6)
        if bed:
            break
    if bed:
        side = bed.side
        a, b = (bed.rect[0], bed.rect[2]) if side in ("S", "N") else (bed.rect[1], bed.rect[3])
        for s in ((a - 0.47, b + 0.02) if double else (b + 0.02, a - 0.47)):
            if f.place("nightstand", 0.45, 0.4, [side], starts=[s], use=0) and not double:
                break
    first = min(2.4, max(1.2, f.length(f.sides_by_length()[0]) * 0.45))
    for length in sorted({first, 1.8, 1.2}, reverse=True):          # a shorter wardrobe where a long one does not fit
        if length <= first and f.place("wardrobe", length, 0.6, None, "corner", tall=True, use=0.8):
            break
    if area >= 9.5:
        desk = f.place("desk", 1.2, 0.6, None, "corner", use=0.75)
        if desk:
            _chair(f, desk)


def _chair(f, desk):
    x0, y0, x1, y1 = desk.rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    off = {"S": (0, 0.5), "N": (0, -0.5), "W": (0.5, 0), "E": (-0.5, 0)}.get(desk.side, (0, 0.5))
    c = (cx + off[0] + (0.0 if desk.side in ("S", "N") else 0), cy + off[1])
    if desk.side in ("S", "N"):
        c = (cx, (y1 + 0.3) if desk.side == "S" else (y0 - 0.3))
    elif desk.side in ("W", "E"):
        c = ((x1 + 0.3) if desk.side == "W" else (x0 - 0.3), cy)
    r = (c[0] - 0.23, c[1] - 0.23, c[0] + 0.23, c[1] + 0.23)
    if _within(r, f.box):
        f.pieces.append(Piece("chair", "Sandalye", r, desk.side, 0.9, f.name))


_BACK = {"S": (0, -1), "N": (0, 1), "W": (-1, 0), "E": (1, 0)}           # towards the wall of that side


def _seat(f, kind, c, along, deep, back, name=None):
    """A seat standing free, its back to `back`."""
    w, h = (along, deep) if back in ("S", "N") else (deep, along)
    p = f.free_piece(kind, (c[0] - w / 2, c[1] - h / 2, c[0] + w / 2, c[1] + h / 2), name)
    if p:
        p.front = back
    return p


def _lounge(f: RoomFit) -> bool:
    """A large living room: the television on a quiet wall, the sofa across from it, two armchairs, a coffee table, a lamp — in the room, not along
    its walls. False when it does not fit; then the simple layout does it."""
    seen = lambda s: sum(b - a for a, b in f.windows[s]) + sum(d["width"] for d in f.doors if d["side"] == s)          # noqa: E731
    for wall in sorted("SNWE", key=lambda s: (seen(s) / max(0.1, f.length(s)) > 0.45, seen(s), -f.length(s))):
        if f.depth(wall) < 4.4 or f.length(wall) < 3.8:
            continue
        a, b = f.span(wall)
        third = [a + (b - a) * k for k in (0.3, 0.7, 0.5, 0.22, 0.78)] if b - a > 6.4 else [(a + b) / 2]
        for mid in third:
            tv = f.place("tv", 2.2, 0.45, [wall], mid, use=0.0, window_ok=False)
            if tv is None:
                continue
            r, n = tv.rect, _BACK[wall]
            m = (r[0] + r[2]) / 2 if n[1] else (r[1] + r[3]) / 2
            reach = min(3.0, f.depth(wall) - 0.45 - 1.0)                      # from the screen to the front of the sofa
            at = lambda out, side=0.0: (m + side, (r[3] + out if n[1] < 0 else r[1] - out)) if n[1] else ((r[2] + out if n[0] < 0 else r[0] - out), m + side)      # noqa: E731,B023
            left = f.depth(wall) - 0.45 - reach - 1.0
            if left < 0.8:                                                     # no way behind it: against the wall across
                reach += left
            sofa = _seat(f, "sofa", at(reach + 0.48), 2.8, 0.95, f.opposite(wall))
            if sofa is None:
                f.pieces.remove(tv)
                continue
            _seat(f, "coffee", at(reach - 0.75), 1.2, 0.65, f.opposite(wall))
            for s in (-1, 1):
                low, high = ("W", "E") if n[1] else ("S", "N")
                _seat(f, "armchair", at(reach - 0.75, s * 1.55), 0.8, 0.8, low if s < 0 else high)
            for s in (-1, 1):
                if _seat(f, "lamp", at(reach + 0.5, s * 1.68), 0.4, 0.4, "S"):
                    break
            ends = [at(0.0, -2.0), at(reach + 1.0, 2.0)]
            f.zones.append((min(p[0] for p in ends), min(p[1] for p in ends), max(p[0] for p in ends), max(p[1] for p in ends)))
            return True
    return False


def _living_wide(f: RoomFit):
    x0, y0, x1, y1 = f.box
    area = (x1 - x0) * (y1 - y0)
    if area < 24 or not _lounge(f):
        _living(f)
        return
    if area >= 28:
        seats = 8 if area >= 40 else 6
        _dining(f, 2.2 if seats == 8 else 1.7, 0.95, seats) or _dining(f, 1.4, 0.85, 4)
    f.place("console", 1.6, 0.4, None, "centre", window_ok=False, use=0.5)
    f.place("shelf", 1.6, 0.35, None, "corner", tall=True, use=0.5)


def _cinema(f: RoomFit):
    walls = sorted("SNWE", key=lambda s: (bool(f.windows[s]) or any(d["side"] == s for d in f.doors), -f.depth(s)))
    for wall in walls:                                                          # the screen where no door and no window breaks it
        wide = min(3.2, f.length(wall) - 0.6)
        screen = f.place("screen", wide, 0.12, [wall], "centre", use=0.0, window_ok=False) if wide >= 1.6 and f.depth(wall) >= 3 else None
        if not screen:
            continue
        a, b = f.span(wall)
        n, m = _BACK[wall], (a + b) / 2
        x0, y0, x1, y1 = f.box
        first = max(2.4, wide * 1.0)
        for row in range(3):
            out = first + row * 1.5
            if out + 1.0 > f.depth(wall):
                break
            c = (m, (y0 + out + 0.45) if n[1] < 0 else (y1 - out - 0.45)) if n[1] else ((x0 + out + 0.45) if n[0] < 0 else (x1 - out - 0.45), m)
            _seat(f, "sofa", c, min(3.0, b - a - 1.6), 0.95, f.opposite(wall), "Sinema koltuğu")
        return


def _gym(f: RoomFit):
    f.place("treadmill", 0.85, 1.9, None, "corner", use=0.5)
    f.place("bike", 0.6, 1.2, None, "corner", use=0.4)
    f.place("shelf", 1.6, 0.4, None, "corner", tall=True, use=0.6, name="Ağırlık rafı")
    c = _centre(f.box)
    _seat(f, "bench", c, 0.6, 1.5, "S")


def _hobby(f: RoomFit):
    x0, y0, x1, y1 = f.box
    if min(x1 - x0, y1 - y0) >= 4.4 and (x1 - x0) * (y1 - y0) >= 28:             # a cue's length round the table
        long_x = x1 - x0 >= y1 - y0
        w, d = (2.5, 1.4) if long_x else (1.4, 2.5)
        cx, cy = _centre(f.box)
        for k in (0.0, 0.1, -0.1, 0.2, -0.2):
            c = (cx + (x1 - x0) * k, cy) if long_x else (cx, cy + (y1 - y0) * k)
            r = (c[0] - w / 2, c[1] - d / 2, c[0] + w / 2, c[1] + d / 2)
            if f.free(_grow(r, 1.2)) and f.free_piece("billiard", r, use=1.2):
                break
    else:
        _dining(f, 1.4, 0.8, 4)
    f.place("sofa", 2.2, 0.9, None, "centre", use=0.4)
    f.place("shelf", 2.0, 0.35, None, "corner", tall=True, use=0.6)


def _technical(f: RoomFit):
    f.place("boiler", 0.8, 0.8, None, "corner", use=0.7)
    f.place("tank", 1.0, 1.0, None, "corner", use=0.5)
    f.place("shelf", 1.2, 0.4, None, "corner", tall=True, use=0.6, name="Raf")


def _dressing(f: RoomFit):
    for side in f.sides_by_length():
        for length in (3.6, 3.0, 2.4, 1.8, 1.2):
            if length <= f.length(side) and f.depth(side) >= 1.5 and f.place("wardrobe", length, 0.6, [side], "corner", tall=True, use=0.8):
                break
        if sum(p.kind == "wardrobe" for p in f.pieces) == 2:
            break


def _utility(f: RoomFit):
    if re.search(r"çamaşır|camasir|laundry", f.name.translate({ord("İ"): "i"}).lower()):
        f.place("washer", 0.6, 0.6, None, "corner", use=0.6)
        f.place("washer", 0.6, 0.6, None, "corner", use=0.6, name="Kurutma makinesi")
        f.place("counter", 1.8, 0.6, None, "corner", use=0.8, name="Tezgah")
    for _ in range(2):
        f.place("shelf", 1.8, 0.4, None, "corner", tall=True, use=0.7, name="Raf") or f.place("shelf", 1.0, 0.4, None, "corner", tall=True, use=0.7, name="Raf")


def _living(f: RoomFit):
    """A sofa, the television it looks at, a coffee table, an armchair, a dining table: of the ways they fit, the one where the screen is not in
    front of a window and nobody dines between the sofa and the screen."""
    x0, y0, x1, y1 = f.box
    area = (x1 - x0) * (y1 - y0)
    best, before = None, (list(f.pieces), list(f.zones))
    for order, side in enumerate(f.sides_by_length(window_free_first=True)):
        for where in ("centre", "corner"):
            f.pieces[:], f.zones[:] = before
            sofa = f.place("sofa", min(2.4, f.length(side) - 0.8), 0.9, [side], where, use=0.0) if f.depth(side) >= 3.0 else None
            if sofa is None:
                continue
            quiet = _sofa_and_screen(f, sofa)
            table = area >= 24 and (_dining(f, 1.6, 0.9, 6) or _dining(f, 1.3, 0.85, 4) or _dining(f, 1.1, 0.75, 4))
            score = (3 if quiet == 2 else quiet) + (2 if table else 0) - 0.05 * order - (0.02 if where == "corner" else 0)
            if best is None or score > best[0]:
                best = (score, list(f.pieces), list(f.zones))
    f.pieces[:], f.zones[:] = best[1:] if best else before
    if best is None and (sofa := f.place("sofa", 2.0, 0.9, None, "centre", use=0.0)):
        _sofa_and_screen(f, sofa)
        if area >= 24:
            _dining(f, 1.6, 0.9, 6)


def _sofa_and_screen(f, sofa) -> int:
    """What stands before a sofa. 2: the screen on a quiet wall, 1: before a window, 0: no screen."""
    s = sofa.side
    a, b = (sofa.rect[0], sofa.rect[2]) if s in ("S", "N") else (sofa.rect[1], sofa.rect[3])
    mid = (a + b) / 2
    opp = f.opposite(s)
    tv = f.place("tv", 1.8, 0.45, [opp], mid, use=0.0, window_ok=False)
    quiet = 2
    if tv is not None and abs((tv.rect[0] + tv.rect[2]) / 2 - mid if s in "SN" else (tv.rect[1] + tv.rect[3]) / 2 - mid) > 1.2:      # too far to the side to be watched
        f.pieces.remove(tv)
        tv = None
    if tv is None:
        quiet, tv = 1, f.place("tv", 1.8, 0.45, [opp], mid, use=0.0)
    # coffee table in front of the sofa
    if s == "S":
        r = (mid - 0.55, sofa.rect[3] + 0.4, mid + 0.55, sofa.rect[3] + 1.0)
    elif s == "N":
        r = (mid - 0.55, sofa.rect[1] - 1.0, mid + 0.55, sofa.rect[1] - 0.4)
    elif s == "W":
        r = (sofa.rect[2] + 0.4, mid - 0.55, sofa.rect[2] + 1.0, mid + 0.55)
    else:
        r = (sofa.rect[0] - 1.0, mid - 0.55, sofa.rect[0] - 0.4, mid + 0.55)
    f.free_piece("coffee", r)
    f.zones.append(_grow(sofa.rect, 0.5))
    # an armchair at the side of the coffee table
    c = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    for dx, dy in ((1.0, 0), (-1.0, 0), (0, 1.0), (0, -1.0)):
        if (s in ("S", "N") and dy) or (s in ("W", "E") and dx):
            continue
        ar = (c[0] + dx * 1.05 - 0.4, c[1] + dy * 1.05 - 0.4, c[0] + dx * 1.05 + 0.4, c[1] + dy * 1.05 + 0.4)
        if f.free_piece("armchair", ar):
            break
    if tv is None:
        return 0
    p, q = sofa.rect, tv.rect                                             # the look from the sofa to the screen stays free
    f.zones.append((min(max(p[0], q[0]), min(p[2], q[2])), min(p[1], q[1]), max(max(p[0], q[0]), min(p[2], q[2])), max(p[3], q[3])) if s in "SN" else
                   (min(p[0], q[0]), min(max(p[1], q[1]), min(p[3], q[3])), max(p[2], q[2]), max(max(p[1], q[1]), min(p[3], q[3]))))
    return quiet


def _grow(r, k):
    return (r[0] - k, r[1] - k, r[2] + k, r[3] + k)


def _dining(f: RoomFit, tw, td, seats):
    """A table with chairs on its long sides wherever 0.9 m around it is free."""
    x0, y0, x1, y1 = f.box
    for horizontal in (True, False):
        w, d = (tw, td) if horizontal else (td, tw)
        best = None
        steps_x = [x0 + 0.9 + k * 0.1 for k in range(int((x1 - x0 - 1.8 - w) / 0.1) + 1)]
        steps_y = [y0 + 0.9 + k * 0.1 for k in range(int((y1 - y0 - 1.8 - d) / 0.1) + 1)]
        for sx in steps_x:
            for sy in steps_y:
                r = (sx, sy, sx + w, sy + d)
                if f.free(_grow(r, 0.75)):
                    score = -min(sx - x0, x1 - sx - w, sy - y0, y1 - sy - d)
                    if best is None or score < best[0]:
                        best = (score, r)
        if best:
            r = best[1]
            t = f.free_piece("table", r, use=0.0)
            if not t:
                continue
            n = seats // 2
            for k in range(n):
                if horizontal:
                    cx = r[0] + (k + 0.5) * (w / n)
                    for cy in (r[1] - 0.28, r[3] + 0.28):
                        f.pieces.append(Piece("chair", "Sandalye", (cx - 0.21, cy - 0.21, cx + 0.21, cy + 0.21), "", 0.9, f.name))
                else:
                    cy = r[1] + (k + 0.5) * (d / n)
                    for cx in (r[0] - 0.28, r[2] + 0.28):
                        f.pieces.append(Piece("chair", "Sandalye", (cx - 0.21, cy - 0.21, cx + 0.21, cy + 0.21), "", 0.9, f.name))
            f.zones.append(_grow(r, 0.75))
            return t
    return None


def _kitchen(f: RoomFit, beside_living=False):
    """The worktop along the window wall, a fridge at its end, a table. Beside a living room (one open space) it keeps to a short wall
    and leaves the long ones and the middle to the sofa."""
    sides = sorted("SNWE", key=lambda s: (-(len(f.windows[s]) > 0), -f.length(s)))
    if beside_living:
        sides = sorted("SNWE", key=lambda s: (f.length(s) < 2.4, f.length(s), -(len(f.windows[s]) > 0)))
    run = None
    for side in sides:
        a, b = f.span(side)
        # the longest door-free stretch along this side
        best, cur = None, a
        stops = sorted([(z[0], z[2]) if side in ("S", "N") else (z[1], z[3]) for z in f.blocked
                        if _hit(f.against(side, a, b - a, 0.6), z)])
        for lo, hi in stops + [(b, b)]:
            if lo - cur > (best[1] - best[0] if best else 0):
                best = (cur, lo)
            cur = max(cur, hi)
        if beside_living and best and best[1] - best[0] > 3.6:       # from the nearer corner
            best = (best[0], best[0] + 3.6) if best[0] - a <= b - best[1] else (best[1] - 3.6, best[1])
        if best and best[1] - best[0] >= 1.8:
            run = f.place("counter", best[1] - best[0], 0.6, [side], starts=[best[0]], use=1.0, name="Tezgah")
            if run:
                break
    if run:
        side = run.side
        a, b = (run.rect[0], run.rect[2]) if side in ("S", "N") else (run.rect[1], run.rect[3])
        win = f.windows[side]
        sink_c = ((win[0][0] + win[0][1]) / 2) if win else (a + b) / 2
        sink_c = min(max(sink_c, a + 0.5), b - 0.5)
        hob_c = sink_c + 1.0 if sink_c + 1.4 <= b else sink_c - 1.0
        run.parts = [("sink", sink_c), ("hob", hob_c)]
        if b - a >= 3.0:                                    # a fridge closes the run at the end without a window
            end = b - 0.7 if hob_c < sink_c or abs(b - sink_c) > abs(a - sink_c) else a
            end = a if abs(end - a) < 1e-6 or hob_c > sink_c else b - 0.7
            if f.window_free(side, end, end + 0.7):
                run.rect = (run.rect[0], run.rect[1], run.rect[2] - 0.7, run.rect[3]) if (side in ("S", "N") and end > a) \
                    else (run.rect[0] + 0.7, run.rect[1], run.rect[2], run.rect[3]) if side in ("S", "N") \
                    else (run.rect[0], run.rect[1], run.rect[2], run.rect[3] - 0.7) if end > a \
                    else (run.rect[0], run.rect[1] + 0.7, run.rect[2], run.rect[3])
                fr = f.against(side, end, 0.7, 0.7)
                f.pieces.append(Piece("fridge", "Buzdolabı", fr, side, 1.85, f.name))
    if not any(p.kind == "fridge" for p in f.pieces):          # no room for it at the end of the run: near it, on another wall
        near = [run.side] + [s for s in f.sides_by_length() if s != run.side] if run else None
        f.place("fridge", 0.7, 0.7, near, "corner", tall=True, use=0.9)
    if beside_living:
        _living(f)
    x0, y0, x1, y1 = f.box
    if (x1 - x0) * (y1 - y0) >= 10 and min(x1 - x0, y1 - y0) >= 2.6 and not any(p.kind == "table" for p in f.pieces):
        _dining(f, 1.2, 0.8, 4)


def _bath(f: RoomFit, small=False):
    x0, y0, x1, y1 = f.box
    if not small:
        long_sides = [s for s in f.sides_by_length() if f.length(s) >= 2.4 and f.depth(s) >= 1.5]
        if not (long_sides and f.place("bath", 1.7, 0.75, long_sides, "corner", use=0.6)):
            f.place("shower", 0.9, 0.9, None, "corner", use=0.6)
    f.place("wc", 0.4, 0.7, None, "corner" if small else "centre", use=0.6)
    f.place("basin", 0.6 if not small else 0.45, 0.45 if not small else 0.35, None, "centre", use=0.6)
    if not small and (x1 - x0) * (y1 - y0) >= 5:
        f.place("washer", 0.6, 0.6, None, "corner", use=0.6)


def _hall(f: RoomFit):
    if any(d["kind"] == "entrance" for d in f.doors):
        f.place("shoe", 1.2, 0.4, None, "corner", use=0.7)


def _study(f: RoomFit):
    desk = f.place("desk", 1.4, 0.7, None, "centre", use=0.8)
    if desk:
        _chair(f, desk)
    f.place("shelf", min(2.0, f.length(f.sides_by_length()[0]) * 0.5), 0.35, None, "corner", tall=True, use=0.6)


def _meeting(f: RoomFit):
    x0, y0, x1, y1 = f.box
    seats = max(4, min(12, int(((x1 - x0) * (y1 - y0)) / 2.2) // 2 * 2))
    tw = max(1.6, min(x1 - x0, y1 - y0, 6) - 2.0)
    _dining(f, max(tw, 1.6), 1.1, seats) or _dining(f, 1.6, 0.9, 4)
    for p in f.pieces:
        if p.kind == "table":
            p.kind, p.name = "meeting", NAMES["meeting"]


LAYOUTS = {"bedroom": _bedroom, "living": _living, "kitchen": _kitchen, "bath": _bath,
           "wc": lambda f: _bath(f, small=True), "hall": _hall, "study": _study, "meeting": _meeting,
           "dining": lambda f: _dining(f, 1.8, 0.9, 6)}
FULLER = {"living": _living_wide, "cinema": _cinema, "gym": _gym, "hobby": _hobby, "technical": _technical, "dressing": _dressing, "laundry": _utility}      # plan["furnish"]: 2


ALIASES = {"yatak": "bed", "çift kişilik yatak": "bed", "tek kişilik yatak": "bed", "komodin": "nightstand",
           "gardırop": "wardrobe", "dolap": "wardrobe", "elbise dolabı": "wardrobe", "çalışma masası": "desk",
           "masa": "table", "yemek masası": "table", "sandalye": "chair", "kanepe": "sofa", "koltuk": "sofa",
           "köşe koltuk": "sofa", "berjer": "armchair", "orta sehpa": "coffee", "sehpa": "coffee", "tv": "tv",
           "tv ünitesi": "tv", "televizyon": "tv", "tezgah": "counter", "mutfak tezgahı": "counter",
           "buzdolabı": "fridge", "klozet": "wc", "lavabo": "basin", "küvet": "bath", "duş": "shower",
           "duşakabin": "shower", "çamaşır makinesi": "washer", "ayakkabılık": "shoe", "kitaplık": "shelf",
           "raf": "shelf", "toplantı masası": "meeting", "couch": "sofa", "kitchen": "counter", "toilet": "wc",
           "sink": "basin", "bathtub": "bath", "closet": "wardrobe", "dining": "table"}


def item_kind(value) -> str:
    """A furniture kind from what the model or the user called it (English or Turkish)."""
    text = str(value or "").strip().lower().translate({ord("İ"): "i"})
    if text in HEIGHT:
        return text
    if text in ALIASES:
        return ALIASES[text]
    for word, kind in sorted(ALIASES.items(), key=lambda kv: -len(kv[0])):
        if word in text:
            return kind
    return text if text in NAMES else "table"


def wall_side(given, rect, box, reach=0.35) -> str:
    """The wall a piece stands against: as given (S/N/W/E or front/back/left/right), else the room wall it touches."""
    g = str(given or "").strip().lower()
    named = {"s": "S", "n": "N", "w": "W", "e": "E", "front": "S", "back": "N", "left": "W", "right": "E",
             "ön": "S", "arka": "N", "sol": "W", "sağ": "E", "south": "S", "north": "N", "west": "W", "east": "E"}
    if g in named:
        return named[g]
    x0, y0, x1, y1 = rect
    bx0, by0, bx1, by1 = box
    gaps = {"S": y0 - by0, "N": by1 - y1, "W": x0 - bx0, "E": bx1 - x1}
    side = min(gaps, key=lambda k: abs(gaps[k]))
    return side if abs(gaps[side]) <= reach else ""


def _moved_piece(p: Piece, m) -> Piece:
    r = tuple(m.rect(p.rect))
    along = "front" if (p.side or p.front) in ("S", "N") else "left"
    return Piece(p.kind, p.name, r, m.wall(p.side), p.height, p.room, [(k, m.along(along, at)) for k, at in p.parts],
                 m.wall(p.front))


def _towards(p, q):
    """The side of p that looks at q."""
    (x0, y0, x1, y1), (cx, cy) = q.rect, _centre(p.rect)
    dx, dy = min(max(cx, x0), x1) - cx, min(max(cy, y0), y1) - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:                     # pushed under the table: the nearest edge decides
        gaps = {"E": cx - x0, "W": x1 - cx, "N": cy - y0, "S": y1 - cy}
        return min(gaps, key=gaps.get)
    return ("E" if dx > 0 else "W") if abs(dx) > abs(dy) else ("N" if dy > 0 else "S")


_OPPOSITE = {"S": "N", "N": "S", "W": "E", "E": "W"}
SEAT_AT = {"chair": (("table", "desk", "meeting", "counter"),), "armchair": (("coffee",), ("tv", "screen"), ("sofa",)), "sofa": (("coffee",), ("tv", "screen"))}


def _gap(p, q):
    return math.hypot(max(p.rect[0] - q.rect[2], q.rect[0] - p.rect[2], 0.0), max(p.rect[1] - q.rect[3], q.rect[1] - p.rect[3], 0.0))


def labels(pieces, level) -> list[str]:
    """A name for every piece by its room: what changes next door does not rename it."""
    count, out = {}, []
    for p in pieces:
        k = count[(p.room, p.name)] = count.get((p.room, p.name), 0) + 1
        out.append(f"{p.name} {p.room} {level}-{k}")
    return out


def looks_at(p, pieces):
    """What a seat is for: the table a chair is drawn up to, the coffee table or the screen of an armchair; None for a chair on its own."""
    for kinds in SEAT_AT.get(p.kind, ()):
        near = [q for q in pieces if q.kind in kinds and q.room == p.room and _gap(p, q) <= (0.9 if p.kind == "chair" else 6.0)]
        if near:
            return min(near, key=lambda q: _gap(p, q))
    return None


def _seated(pieces):
    """Every seat turned to what it is for. `side` is the wall behind a piece, `front` the side its back is on when no wall is there."""
    for p in pieces:
        at = looks_at(p, pieces)
        if at is not None and (p.kind == "chair" or not p.side):
            p.side, p.front = "", _OPPOSITE[_towards(p, at)]
    return pieces


def furniture(b, level) -> list[Piece]:
    if b.first is not None:                               # a turned / mirrored building: its furniture came along
        out = furniture(b.first, level)
        for m in b.maps:
            out = [_moved_piece(p, m) for p in out]
        return out
    own = b.plan.get("furniture")
    if own is False:
        return []
    out = []
    for room in b.rooms_of(level):
        name = str(room.get("name", ""))
        given = (own or {}).get(name) if isinstance(own, dict) else None
        if isinstance(given, list):
            box = _norm(room["rect"])
            mine = []
            for g in given:
                if not isinstance(g, dict) or not g.get("rect"):
                    continue
                try:
                    rect = _norm(g["rect"])
                except (TypeError, ValueError):
                    continue
                kind = item_kind(g.get("item") or g.get("kind") or g.get("name") or "table")
                side = wall_side(g.get("side"), rect, box)
                mine.append(Piece(kind, str(g.get("name") or NAMES.get(kind, kind)), rect, side,
                                 float(g.get("height", HEIGHT.get(kind, 0.75))), name))
            out += _seated(mine)
            continue
        f = RoomFit(b, level, room)
        layout = (lambda fit: _kitchen(fit, beside_living=True)) if open_plan(name) else (b.plan.get("furnish") == 2 and FULLER.get(room_type(name))) or LAYOUTS.get(room_type(name))
        if layout:
            try:
                layout(f)
            except Exception as exc:                          # one room never stops the drawing set
                print(f"[Mimari] room could not be furnished: {exc!r}")
        out += _seated(f.pieces)
    return out


# ── a picture from inside a room ─────────────────────────────────────────────
_SEEN = {"bed": 3.0, "sofa": 3.0, "counter": 3.0, "meeting": 3.0, "table": 2.0, "desk": 2.0, "bath": 2.0, "basin": 2.0, "wc": 1.5, "shower": 1.5,
         "armchair": 1.0, "coffee": 1.0, "tv": 1.0, "fridge": 1.0, "wardrobe": 1.0, "shelf": 1.0, "washer": 0.7, "screen": 5.0, "billiard": 3.0, "treadmill": 2.0, "boiler": 1.0, "tank": 1.0}
_NORMAL = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}


def _crosses(p, q, r):
    """Whether the way from p to q runs through the rectangle r."""
    t0, t1 = 0.0, 1.0
    for a, b, lo, hi in ((p[0], q[0], r[0], r[2]), (p[1], q[1], r[1], r[3])):
        d = b - a
        if abs(d) < 1e-9:
            if not lo < a < hi:
                return False
            continue
        u, v = sorted(((lo - a) / d, (hi - a) / d))
        t0, t1 = max(t0, u), min(t1, v)
    return t1 - t0 > 1e-6


def named_room(b, name, level=0):
    """(level, room) the words mean: that name on the given floor, else on another one; without a name the largest room of the floor one
    would show a visitor — not its stair hall."""
    def plain(text):
        return str(text or "").translate({ord("İ"): "i", ord("I"): "ı"}).lower().strip()
    levels = sorted((f.level for f in b.levels), key=lambda k: (k != level, k))
    want = plain(name)
    for same in ((lambda n: n == want), (lambda n: want in n), (lambda n: n and n in want)) if want else ():
        for k in levels:
            hit = next((r for r in b.rooms_of(k) if r.get("rect") and same(plain(r.get("name")))), None)
            if hit:
                return k, hit
    rooms = [r for r in b.rooms_of(levels[0]) if r.get("rect")]

    def worth(r):
        q, kind = _norm(r["rect"]), room_type(r.get("name"))
        return (q[2] - q[0]) * (q[3] - q[1]) * (0.1 if kind in ("stairs", "hall", "bath", "wc", "laundry") else 1.0)
    return (levels[0], max(rooms, key=worth)) if rooms else (levels[0], None)


def has_room(b, name) -> bool:
    """Does a room of this building go by that name?"""
    plain = lambda text: str(text or "").translate({ord("İ"): "i", ord("I"): "ı"}).lower().strip()          # noqa: E731
    want = plain(name)
    return bool(want) and any(plain(r.get("name")) and (want in plain(r.get("name")) or plain(r.get("name")) in want) for f in b.levels for r in f.rooms)


def best_view(b, level, room, hfov=96.0, inset=0.35):
    """Where a photographer would stand in a room and where they would look: ((x, y), (dx, dy)). The place along the walls that sees most
    of its furniture, from the front and not from its side, a window or two and as much of the room as it can; never inside a
    wardrobe, on the stair or with a fridge right before the lens."""
    fit = RoomFit(b, level, room)
    x0, y0, x1, y1 = fit.box
    pieces = [p for p in furniture(b, level) if p.room == fit.name and _hit(p.rect, fit.box)]
    stair = [_norm(b.stairs)] if b.stairs and _hit(_norm(b.stairs), fit.box) else []
    tall = [p.rect for p in pieces if p.height >= 1.2] + stair
    high = [p for p in pieces if p.height >= 1.2 or p.kind == "tv"]                 # what fills the picture when one stands beside it
    windows = []
    for side, spans in fit.windows.items():
        for a, e in spans:
            a, e = (max(a, x0), min(e, x1)) if side in ("S", "N") else (max(a, y0), min(e, y1))
            at = {"S": y0, "N": y1, "W": x0, "E": x1}[side]
            windows.append((((a + e) / 2, at) if side in ("S", "N") else (at, (a + e) / 2), min(e - a, 3.0)))
    dx, dy = min(inset, (x1 - x0) / 3), min(inset, (y1 - y0) / 3)
    ax0, ay0, ax1, ay1 = x0 + dx, y0 + dy, x1 - dx, y1 - dy
    spots = [(ax1, ay1), (ax0, ay1), (ax1, ay0), (ax0, ay0)]
    for k in range(1, 6):
        t = k / 6
        spots += [(ax0 + (ax1 - ax0) * t, y) for y in (ay1, ay0)] + [(x, ay0 + (ay1 - ay0) * t) for x in (ax1, ax0)]
    half, across = math.radians(hfov / 2), math.hypot(x1 - x0, y1 - y0)
    best = None
    for n, at in enumerate(spots):
        if any(_hit((at[0], at[1], at[0], at[1]), _grow(p.rect, 0.3 if p.height >= 1.2 else 0.05)) for p in pieces) or \
                any(_hit((at[0], at[1], at[0], at[1]), _grow(r, 0.1)) for r in stair):
            continue
        for step in range(36):
            turn = math.radians(step * 10)

            def shown(q):
                d = math.hypot(q[0] - at[0], q[1] - at[1])
                off = abs((math.atan2(q[1] - at[1], q[0] - at[0]) - turn + math.pi) % (2 * math.pi) - math.pi)
                return d, (off < half - 0.06)
            score = 0.0 if n < 4 else -0.4                                       # a corner shows two walls whole
            for p in pieces:
                r = p.rect
                pts = [((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)] + [(r[0] + (r[2] - r[0]) * u, r[1] + (r[3] - r[1]) * v) for u in (.1, .9) for v in (.1, .9)]
                seen = 0.0
                for q in pts:
                    d, inside = shown(q)
                    if inside and not any(t is not r and _crosses(at, q, t) for t in tall):
                        seen += min(1.0, max(0.0, (d - 0.6) / 1.6)) / len(pts)   # what stands at one's feet is cut by the picture's edge
                if p.side in _NORMAL:
                    d = math.hypot(at[0] - pts[0][0], at[1] - pts[0][1]) or 1.0
                    front = ((at[0] - pts[0][0]) * _NORMAL[p.side][0] + (at[1] - pts[0][1]) * _NORMAL[p.side][1]) / d
                    seen *= 0.4 + 0.6 * max(0.0, front)
                score += _SEEN.get(p.kind, 0.3) * seen
            for p in high:
                q = (min(max(at[0], p.rect[0]), p.rect[2]), min(max(at[1], p.rect[1]), p.rect[3]))
                near = [shown(c) for c in (q, *((x, y) for x in p.rect[::2] for y in p.rect[1::2]))]
                d = min(d for d, _in in near)
                if d < 1.6 and any(inside for _d, inside in near):
                    score -= 1.6 * (1.6 - d)
            for q, wide in windows:
                d, inside = shown(q)
                if inside and not any(_crosses(at, q, t) for t in tall):
                    score += 0.45 * wide * min(1.0, d / 2.0)
            reach = 0.0
            for k in (-0.8, -0.4, 0.0, 0.4, 0.8):
                ux, uy = math.cos(turn + half * k), math.sin(turn + half * k)
                to = min([(x1 - at[0]) / ux if ux > 1e-6 else (x0 - at[0]) / ux if ux < -1e-6 else 1e9,
                          (y1 - at[1]) / uy if uy > 1e-6 else (y0 - at[1]) / uy if uy < -1e-6 else 1e9])
                reach += to / across / 5
            score += 5.0 * reach
            if best is None or score > best[0] + 1e-9:
                best = (score, at, (math.cos(turn), math.sin(turn)))
    if best is None:                                                             # a room full to its walls: its middle, the long way
        return ((x0 + x1) / 2, (y0 + y1) / 2), ((-1.0, 0.0) if x1 - x0 >= y1 - y0 else (0.0, -1.0))
    return best[1], best[2]


# ── ceilings, lights, switches, sockets ──────────────────────────────────────
CEILING = {
    "bath": ("Su yeşili alçıpan asma tavan", 0.20), "wc": ("Su yeşili alçıpan asma tavan", 0.20),
    "kitchen": ("Alçıpan asma tavan", 0.15), "living": ("Alçıpan asma tavan, gizli ışık bandı", 0.15),
    "hall": ("Alçıpan asma tavan, spotlar", 0.20), "laundry": ("Su yeşili alçıpan asma tavan", 0.20),
    "meeting": ("Taşyünü 60×60 karo asma tavan", 0.25), "study": ("Saten alçı, boya", 0.0),
}


def _beside_stair(b, level, box):
    """The largest part of a hall with no stair in it: a ceiling light over the open stairwell cannot be reached or hung."""
    if b.stair_here(level) is None or not _hit(_norm(b.stairs), box, 0.05):
        return tuple(box)
    x0, y0, x1, y1 = box
    sx0, sy0, sx1, sy1 = _norm(b.stairs)
    parts = [(x0, y0, sx0, y1), (sx1, y0, x1, y1), (x0, y0, x1, sy0), (x0, sy1, x1, y1)]
    parts = [p for p in parts if p[2] - p[0] >= 0.8 and p[3] - p[1] >= 0.8]
    return max(parts, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]), default=tuple(box))


def _stair_lamp(b, level, fit):
    """(point on a wall at the turn of the stair, its height above the floor) with no window behind it, or None."""
    st = b.stair_here(level)
    x0, y0, x1, y1 = fit.box
    up = b.goes_up(level)
    if st["landings"]:
        r0, r1, l0, l1, z = st["landings"][0]
    else:                                                      # one flight: beside its middle
        start, way, l0, l1, _z, count, going = st["flights"][0]
        middle, z = start + way * count * going / 2, b.fh / 2
        r0, r1 = middle - 0.4, middle + 0.4
    high = min(b.wall_h - 0.35, z + 1.8) if up else 1.9          # above the landing one stands on
    ax0, ay0, ax1, ay1 = (l0, r0, l1, r1) if st["along_y"] else (r0, l0, r1, l1)
    spots = []
    for side, gap, line, lo, hi in (("N", y1 - ay1, y1, ax0, ax1), ("S", ay0 - y0, y0, ax0, ax1), ("E", x1 - ax1, x1, ay0, ay1), ("W", ax0 - x0, x0, ay0, ay1)):
        for v in ((lo + hi) / 2, lo + 0.25, hi - 0.25):
            if gap <= 0.4 and not any(w0 - 0.2 < v < w1 + 0.2 for w0, w1 in fit.windows[side] + [d["span"] for d in fit.doors if d["side"] == side]):
                spots.append((v, line) if side in "NS" else (line, v))
    return (spots[0], high) if spots else None


def services(b, level, pieces=None) -> dict:
    if b.first is not None:                               # wired as it was, in its new place
        out = services(b.first, level)
        for m in b.maps:
            for it in out["lights"]:
                it["at"] = tuple(m.rect(it["at"])) if len(it["at"]) == 4 else m.p(*it["at"])
            for it in out["switches"]:
                it["at"], it["door"] = m.p(*it["at"]), m.p(*it["door"])
            for it in out["outlets"]:
                it["at"] = m.p(*it["at"])
            for it in out["ceilings"]:
                it["box"] = tuple(m.rect(it["box"]))
            if out["panel"]:
                out["panel"].update(at=m.p(*out["panel"]["at"]), side=m.wall(out["panel"]["side"]))
        return out
    pieces = furniture(b, level) if pieces is None else pieces
    f = b.levels[level]
    lights, switches, outlets, ceilings = [], [], [], []
    rooms = [r for r in b.rooms_of(level) if room_type(r.get("name")) != "shaft"]
    for room in rooms:
        name = str(room.get("name", ""))
        kind = room_type(name)
        fit = RoomFit(b, level, room)
        x0, y0, x1, y1 = fit.box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        mine = [p for p in pieces if p.room == name]
        text, drop = CEILING.get(kind, ("Saten alçı, boya", 0.0))
        if kind == "stairs":
            text, drop = "Saten alçı, boya", 0.0
        ceilings.append({"room": name, "kind": kind, "box": fit.box, "text": text,
                         "height": b.wall_h - drop, "grid": kind == "meeting", "cove": "gizli ışık" in text})
        own = []
        if kind in ("hall",):
            hx0, hy0, hx1, hy1 = _beside_stair(b, level, fit.box)
            L = max(hx1 - hx0, hy1 - hy0)
            n = max(1, int(L / 1.5))
            for k in range(n):
                t = (k + 0.5) / n
                p = (hx0 + (hx1 - hx0) * t, (hy0 + hy1) / 2) if (hx1 - hx0) >= (hy1 - hy0) else ((hx0 + hx1) / 2, hy0 + (hy1 - hy0) * t)
                own.append(("spot", p))
            lamp = _stair_lamp(b, level, fit) if (hx0, hy0, hx1, hy1) != tuple(fit.box) else None
            if lamp:                                               # and the steps lit from the wall of the landing
                own.append(("wall", *lamp))
        elif kind == "living":
            seat = [p for p in mine if p.kind in ("coffee",)]
            own.append(("pendant", _centre(seat[0].rect) if seat else (cx, cy)))
            for t in [p for p in mine if p.kind == "table"]:
                own.append(("pendant", _centre(t.rect)))
            own.append(("cove", fit.box))
        elif kind == "kitchen":
            tables = [p for p in mine if p.kind == "table"]
            counters = [p for p in mine if p.kind == "counter"]
            if tables and counters:                      # the working light over the counter's front, not the table
                c = counters[0]
                mx, my = _centre(c.rect)
                off = {"S": (0, 1.0), "N": (0, -1.0), "W": (1.0, 0), "E": (-1.0, 0)}.get(c.side, (0, 0))
                own.append(("ceiling", (mx + off[0], my + off[1])))
            else:
                own.append(("ceiling", (cx, cy)))
            for t in tables:
                own.append(("pendant", _centre(t.rect)))
            for c in [p for p in mine if p.kind == "counter"]:
                own.append(("linear", c.rect))
        elif kind in ("bath", "wc"):
            own.append(("ceiling_ip", (cx, cy)))
            for bs in [p for p in mine if p.kind == "basin"]:
                own.append(("mirror", _wall_point(bs, 0.0)))
            own.append(("fan", (x1 - 0.35, y1 - 0.35)))
        elif kind == "bedroom":
            bed = [p for p in mine if p.kind == "bed"]
            own.append(("ceiling", (cx, cy)))
            for ns in [p for p in mine if p.kind == "nightstand"]:
                own.append(("wall", _wall_point(ns, 0.0)))
            del bed
        elif kind == "stairs":
            own.append(("wall", (x0 + 0.1, cy)))
        elif kind == "meeting":
            for gx in (x0 + (x1 - x0) / 3, x0 + 2 * (x1 - x0) / 3):
                for gy in (y0 + (y1 - y0) / 3, y0 + 2 * (y1 - y0) / 3):
                    own.append(("panel", (gx, gy)))
        else:
            own.append(("ceiling", (cx, cy)))
        for kind_l, at, *z in own:
            lights.append({"room": name, "kind": kind_l, "at": at, **({"z": round(z[0], 2)} if z else {})})
        # one switch per door into the room, inside, on the latch side; two doors → two-way switches
        doors = [d for d in fit.doors if d["kind"] in ("door", "entrance")]     # not on a balcony door
        for d in doors:
            lx, ly = d["latch"]
            hx, hy = d["hinge"]
            dx, dy = lx - hx, ly - hy
            n = math.hypot(dx, dy) or 1.0
            ix, iy = d["inward"]
            wall_t = 0.12 if d["kind"] == "door" else b.t
            p = (lx + dx / n * 0.2 + ix * (wall_t / 2 + 0.05), ly + dy / n * 0.2 + iy * (wall_t / 2 + 0.05))
            if not (x0 - 0.2 <= p[0] <= x1 + 0.2 and y0 - 0.2 <= p[1] <= y1 + 0.2):
                p = (hx - dx / n * 0.2 + ix * (wall_t / 2 + 0.05), hy - dy / n * 0.2 + iy * (wall_t / 2 + 0.05))
            switches.append({"room": name, "at": p, "two_way": len(doors) > 1, "door": d["centre"]})
        # sockets: by the furniture first, then along free walls
        for p in mine:
            if p.kind == "nightstand":
                outlets.append({"room": name, "at": _wall_point(p, 0.0), "kind": "priz", "h": 0.4})
            elif p.kind in ("desk",):
                outlets.append({"room": name, "at": _wall_point(p, 0.3), "kind": "priz", "h": 0.4})
                outlets.append({"room": name, "at": _wall_point(p, -0.3), "kind": "data", "h": 0.4})
            elif p.kind == "tv":
                outlets.append({"room": name, "at": _wall_point(p, -0.4), "kind": "priz", "h": 0.4})
                outlets.append({"room": name, "at": _wall_point(p, 0.4), "kind": "tv", "h": 0.4})
            elif p.kind == "sofa" and p.side:
                outlets.append({"room": name, "at": _wall_point(p, None), "kind": "priz", "h": 0.4})
            elif p.kind == "counter":
                a, e = (p.rect[0], p.rect[2]) if p.side in ("S", "N") else (p.rect[1], p.rect[3])
                n = max(2, int((e - a) / 1.0))
                for k in range(n):
                    t = a + (k + 0.5) * (e - a) / n
                    outlets.append({"room": name, "at": _along(p, t), "kind": "tezgah", "h": 1.1})
                for part, at in p.parts:
                    if part == "hob":
                        outlets.append({"room": name, "at": _along(p, at), "kind": "ocak", "h": 0.3})
                    if part == "sink":
                        outlets.append({"room": name, "at": _along(p, at + 0.6), "kind": "bulasik", "h": 0.3})
            elif p.kind == "fridge":
                outlets.append({"room": name, "at": _wall_point(p, 0.0), "kind": "priz", "h": 0.3})
            elif p.kind == "washer":
                outlets.append({"room": name, "at": _wall_point(p, 0.0), "kind": "camasir", "h": 1.1})
            elif p.kind == "basin" and kind == "bath":
                outlets.append({"room": name, "at": _wall_point(p, 0.45), "kind": "ip44", "h": 1.2})
        need = {"living": 5, "bedroom": 3, "study": 4, "meeting": 4, "hall": 1, "kitchen": 0, "dining": 2, "room": 2}
        have = sum(1 for o in outlets if o["room"] == name)
        for p in _perimeter_points(fit, max(0, need.get(kind, 0) - have)):
            outlets.append({"room": name, "at": p, "kind": "priz", "h": 0.4})
    panel = None
    fits = {str(r.get("name", "")): RoomFit(b, level, r) for r in rooms}
    for nm, fit in fits.items():
        fit.pieces = [p for p in pieces if p.room == nm]
    taken = [o["at"] for o in outlets] + [s_["at"] for s_ in switches]
    ent = [(nm, d) for nm, fit in fits.items() for d in fit.doors if d["kind"] == "entrance"]
    if ent:
        nm, d = ent[0]
        spot = _wall_spot(fits[nm], d["centre"], taken)
        if spot:
            panel = {"at": spot[0], "side": spot[1], "name": "DAĞITIM PANOSU", "short": "DP", "room": nm}
    if panel is None and b.stairs:
        sc = _centre(_norm(b.stairs))
        order = sorted(fits.items(), key=lambda kv: (room_type(kv[0]) not in ("hall",),
                                                       room_type(kv[0]) != "stairs",
                                                       math.dist(_centre(kv[1].box), sc)))
        for nm, fit in order:
            if room_type(nm) in WET:
                continue
            spot = _wall_spot(fit, sc, taken)
            if spot:
                panel = {"at": spot[0], "side": spot[1], "name": "BODRUM KAT PANOSU" if b.below else "DAĞITIM PANOSU" if level == 0 else f"{level}. KAT PANOSU",
                         "short": "DP" if level == 0 and not b.below else "KP", "room": nm}
                break
    circuits = _circuits(level, lights, outlets)
    return {"lights": lights, "switches": switches, "outlets": outlets, "panel": panel, "circuits": circuits,
            "ceilings": ceilings}


def _wall_spot(fit: "RoomFit", near, taken, size=(0.5, 0.25)):
    """The free wall point of a room closest to `near`: no furniture, door swing, stairs, socket or switch."""
    x0, y0, x1, y1 = fit.box
    cands = []
    step = 0.1
    for k in range(int((x1 - x0) / step) + 1):
        x = x0 + k * step
        cands += [((x, y0), "S"), ((x, y1), "N")]
    for k in range(int((y1 - y0) / step) + 1):
        y = y0 + k * step
        cands += [((x0, y), "W"), ((x1, y), "E")]
    cands.sort(key=lambda c: math.dist(c[0], near))
    w, d = size
    inward = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}
    for (x, y), side in cands:
        probe = (x - w / 2 - 0.1, y - 0.4, x + w / 2 + 0.1, y + 0.4) if side in ("S", "N") else \
            (x - 0.4, y - w / 2 - 0.1, x + 0.4, y + w / 2 + 0.1)
        if any(_hit(probe, z) for z in fit.blocked) or any(_hit(probe, p.rect) for p in fit.pieces):
            continue
        if any(math.dist((x, y), t) < 0.5 for t in taken):
            continue
        if side in ("S", "N") and not (x0 + w / 2 <= x <= x1 - w / 2):
            continue
        if side in ("W", "E") and not (y0 + w / 2 <= y <= y1 - w / 2):
            continue
        if not fit.window_free(side, (x if side in ("S", "N") else y) - w / 2, (x if side in ("S", "N") else y) + w / 2):
            continue
        ix, iy = inward[side]
        return (x + ix * d / 2, y + iy * d / 2), side
    return None


def _centre(r):
    return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)


def _wall_point(p: Piece, offset):
    """A point on the wall a piece stands against (offset along the wall from its middle; None = its end)."""
    x0, y0, x1, y1 = p.rect
    cx, cy = _centre(p.rect)
    if offset is None:
        offset = ((x1 - x0) / 2 + 0.15) if p.side in ("S", "N") else ((y1 - y0) / 2 + 0.15)
    return {"S": (cx + offset, y0), "N": (cx + offset, y1), "W": (x0, cy + offset), "E": (x1, cy + offset)}.get(
        p.side, (cx + offset, cy))


def _along(p: Piece, t):
    x0, y0, x1, y1 = p.rect
    return {"S": (t, y0), "N": (t, y1), "W": (x0, t), "E": (x1, t)}.get(p.side, (t, y0))


def _perimeter_points(fit: RoomFit, n):
    """n wall points spread round the room, clear of doors and of furniture standing at the wall."""
    if n <= 0:
        return []
    x0, y0, x1, y1 = fit.box
    per = 2 * ((x1 - x0) + (y1 - y0))
    out = []
    k = 0
    tries = 0
    while len(out) < n and tries < 200:
        t = ((k + 0.5) / max(n, 1) + tries * 0.013) % 1.0 * per
        tries += 1
        k += 1
        if t < x1 - x0:
            p = (x0 + t, y0)
        elif t < (x1 - x0) + (y1 - y0):
            p = (x1, y0 + t - (x1 - x0))
        elif t < 2 * (x1 - x0) + (y1 - y0):
            p = (x1 - (t - (x1 - x0) - (y1 - y0)), y1)
        else:
            p = (x0, y1 - (t - 2 * (x1 - x0) - (y1 - y0)))
        probe = (p[0] - 0.15, p[1] - 0.15, p[0] + 0.15, p[1] + 0.15)
        if any(_hit(probe, z) for z in fit.blocked) or any(_hit(probe, q.rect) for q in fit.pieces):
            continue
        if any(math.dist(p, q) < 0.8 for q in out):
            continue
        out.append(p)
    return out


def _circuits(level, lights, outlets):
    """Lighting lines of up to 10 points, socket lines of up to 8, own lines for cooker, dishwasher, washer."""
    out = []
    tag = "Z" if level == 0 else str(level)
    lit = [x for x in lights if x["kind"] not in ("cove", "linear")] + [x for x in lights if x["kind"] in ("cove", "linear")]
    for k in range(0, len(lit), 10):
        name = f"L{tag}{k // 10 + 1}"
        for x in lit[k:k + 10]:
            x["circuit"] = name
        out.append((name, f"Aydınlatma — {len(lit[k:k + 10])} nokta, 3×1.5 mm² NYM, 10 A"))
    normal = [o for o in outlets if o["kind"] in ("priz", "tezgah", "ip44")]
    for k in range(0, len(normal), 8):
        name = f"P{tag}{k // 8 + 1}"
        for o in normal[k:k + 8]:
            o["circuit"] = name
        out.append((name, f"Priz — {len(normal[k:k + 8])} adet, 3×2.5 mm² NYM, 16 A"))
    special = {"ocak": ("Ocak / fırın", "5×2.5 mm², 3×16 A"), "bulasik": ("Bulaşık makinesi", "3×2.5 mm², 16 A"),
               "camasir": ("Çamaşır makinesi", "3×2.5 mm², 16 A"), "data": ("Data (Cat6)", "zayıf akım"),
               "tv": ("TV / uydu", "zayıf akım")}
    n = 0
    for o in outlets:
        if o["kind"] in special:
            label, spec = special[o["kind"]]
            if o["kind"] in ("data", "tv"):
                o["circuit"] = "ZA"
                continue
            n += 1
            o["circuit"] = f"S{tag}{n}"
            out.append((o["circuit"], f"{label} — {spec}"))
    if any(o.get("circuit") == "ZA" for o in outlets):
        out.append(("ZA", "Zayıf akım: data ve TV hatları (ayrı boru)"))
    return out


# ── drawing ──────────────────────────────────────────────────────────────────
def _rect(d, r, layer):
    d.poly([(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], layer)


def _dashed(d, a, b, layer, dash=0.18, gap=0.12):
    L = math.dist(a, b)
    if L < 1e-6:
        return
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    t = 0.0
    while t < L:
        e = min(L, t + dash)
        d.line((a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e), layer)
        t = e + gap


def draw_piece(d, p: Piece, layer="MOBILYA"):
    x0, y0, x1, y1 = p.rect
    cx, cy = _centre(p.rect)
    w, h = x1 - x0, y1 - y0
    k = p.kind
    if k == "sofa" and not p.side:                            # standing free: its back is where `front` says
        p = Piece(p.kind, p.name, p.rect, p.front, p.height, p.room)
    if k == "lamp":
        d.circle((cx, cy), w / 2, layer)
        d.circle((cx, cy), 0.04, layer)
        return
    if k == "tank":
        d.circle((cx, cy), min(w, h) / 2, layer)
        d.text((cx, cy), "SU", 0.14, "YAZI")
        return
    if k in ("chair",):                                       # the seat, and its back away from the table
        d.circle((cx, cy), min(w, h) / 2 * 0.9, layer)
        n = _BACK.get(p.side or p.front, (0, -1))
        e, s = min(w, h) / 2 * 0.95, min(w, h) / 2 * 0.75
        for off in (e, e - 0.05):
            d.line((cx + n[0] * off - n[1] * s, cy + n[1] * off + n[0] * s), (cx + n[0] * off + n[1] * s, cy + n[1] * off - n[0] * s), layer)
        return
    _rect(d, p.rect, layer)
    head = {"S": (0, -1), "N": (0, 1), "W": (-1, 0), "E": (1, 0)}.get(p.side, (0, -1))
    if k == "bed":
        # pillows at the headboard, the cover folded back
        if p.side in ("S", "N"):
            yb = y0 if p.side == "S" else y1
            sgn = 1 if p.side == "S" else -1
            n = 2 if w > 1.2 else 1
            for i in range(n):
                px0 = x0 + 0.08 + i * (w - 0.16) / n
                _rect(d, (px0, min(yb + sgn * 0.08, yb + sgn * 0.43), px0 + (w - 0.16) / n - 0.06,
                          max(yb + sgn * 0.08, yb + sgn * 0.43)), layer)
            d.line((x0, yb + sgn * 0.6), (x1, yb + sgn * 0.6), layer)
        else:
            xb = x0 if p.side == "W" else x1
            sgn = 1 if p.side == "W" else -1
            n = 2 if h > 1.2 else 1
            for i in range(n):
                py0 = y0 + 0.08 + i * (h - 0.16) / n
                _rect(d, (min(xb + sgn * 0.08, xb + sgn * 0.43), py0, max(xb + sgn * 0.08, xb + sgn * 0.43),
                          py0 + (h - 0.16) / n - 0.06), layer)
            d.line((xb + sgn * 0.6, y0), (xb + sgn * 0.6, y1), layer)
    elif k == "sofa":
        inset_ = 0.2
        if p.side in ("S", "N"):
            yb = y0 if p.side == "S" else y1
            sgn = 1 if p.side == "S" else -1
            d.line((x0 + inset_, yb + sgn * inset_), (x1 - inset_, yb + sgn * inset_), layer)
            d.line((x0 + inset_, y0), (x0 + inset_, y1), layer)
            d.line((x1 - inset_, y0), (x1 - inset_, y1), layer)
            for i in (1, 2):
                xm = x0 + inset_ + (w - 2 * inset_) * i / 3
                d.line((xm, yb + sgn * inset_), (xm, y1 if sgn > 0 else y0), layer)
        else:
            xb = x0 if p.side == "W" else x1
            sgn = 1 if p.side == "W" else -1
            d.line((xb + sgn * inset_, y0 + inset_), (xb + sgn * inset_, y1 - inset_), layer)
            d.line((x0, y0 + inset_), (x1, y0 + inset_), layer)
            d.line((x0, y1 - inset_), (x1, y1 - inset_), layer)
    elif k == "armchair":
        _rect(d, (x0 + 0.12, y0 + 0.12, x1 - 0.12, y1 - 0.12), layer)
    elif k == "billiard":
        _rect(d, (x0 + 0.12, y0 + 0.12, x1 - 0.12, y1 - 0.12), layer)
    elif k in ("treadmill", "bench", "bike"):
        _rect(d, (x0 + 0.1, y0 + 0.1, x1 - 0.1, y1 - 0.1), layer)
        d.line((x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2), layer)
    elif k == "boiler":
        d.text((cx, cy), "KAZAN", 0.12, "YAZI")
    elif k in ("table", "meeting", "coffee"):
        _rect(d, (x0 + 0.03, y0 + 0.03, x1 - 0.03, y1 - 0.03), layer)
    elif k == "wardrobe":
        d.line((x0, y0), (x1, y1), layer)
        if p.side in ("S", "N"):
            n = max(2, int(w / 0.5))
            for i in range(1, n):
                d.line((x0 + w * i / n, y0), (x0 + w * i / n, y1), layer)
    elif k == "counter":
        for part, at in p.parts:
            c = _along(p, at)
            off = {"S": (0, 0.3), "N": (0, -0.3), "W": (0.3, 0), "E": (-0.3, 0)}.get(p.side, (0, 0.3))
            c = (c[0] + off[0], c[1] + off[1])
            if part == "sink":
                _rect(d, (c[0] - 0.3, c[1] - 0.2, c[0] + 0.3, c[1] + 0.2) if p.side in ("S", "N")
                      else (c[0] - 0.2, c[1] - 0.3, c[0] + 0.2, c[1] + 0.3), layer)
                d.circle(c, 0.04, layer)
            else:
                for ox in (-0.14, 0.14):
                    for oy in (-0.12, 0.12):
                        d.circle((c[0] + ox, c[1] + oy), 0.08, layer)
    elif k == "fridge":
        d.text((cx, cy), "BZD", 0.14, "YAZI")
    elif k == "wc":
        if p.side in ("S", "N"):
            sgn = 1 if p.side == "S" else -1
            base = y0 if sgn > 0 else y1
            _rect(d, (x0, min(base, base + sgn * 0.2), x1, max(base, base + sgn * 0.2)), layer)
            d.circle((cx, base + sgn * 0.45), 0.17, layer)
        else:
            sgn = 1 if p.side == "W" else -1
            base = x0 if sgn > 0 else x1
            _rect(d, (min(base, base + sgn * 0.2), y0, max(base, base + sgn * 0.2), y1), layer)
            d.circle((base + sgn * 0.45, cy), 0.17, layer)
    elif k == "basin":
        d.circle((cx, cy), min(w, h) * 0.32, layer)
    elif k in ("shower",):
        d.line((x0, y0), (x1, y1), layer)
        d.line((x0, y1), (x1, y0), layer)
        d.circle((cx, cy), 0.05, layer)
    elif k == "bath":
        _rect(d, (x0 + 0.06, y0 + 0.06, x1 - 0.06, y1 - 0.06), layer)
    elif k == "washer":
        d.circle((cx, cy), min(w, h) * 0.35, layer)
    elif k == "tv":
        d.text((cx, cy), "TV", 0.14, "YAZI")
    elif k == "shelf":
        d.line((x0, y0), (x1, y1), layer)
    del head


LIGHT_SYMBOL = {"ceiling": "tavan armatürü", "pendant": "sarkıt armatür", "spot": "spot (gömme)",
                "ceiling_ip": "nem korumalı tavan armatürü (IP44)", "mirror": "ayna üstü aplik", "wall": "aplik",
                "fan": "aspiratör", "linear": "tezgah altı LED", "cove": "gizli ışık (LED şerit)",
                "panel": "60×60 LED panel"}


def draw_light(d, l, layer="AYDINLATMA"):
    k = l["kind"]
    if k == "cove":
        x0, y0, x1, y1 = l["at"]
        g = 0.35
        pts = [(x0 + g, y0 + g), (x1 - g, y0 + g), (x1 - g, y1 - g), (x0 + g, y1 - g)]
        for a, b2 in zip(pts, pts[1:] + pts[:1]):
            _dashed(d, a, b2, layer)
        return
    if k == "linear":
        x0, y0, x1, y1 = l["at"]
        if (x1 - x0) >= (y1 - y0):
            _dashed(d, (x0 + 0.1, (y0 + y1) / 2), (x1 - 0.1, (y0 + y1) / 2), layer, 0.3, 0.08)
        else:
            _dashed(d, ((x0 + x1) / 2, y0 + 0.1), ((x0 + x1) / 2, y1 - 0.1), layer, 0.3, 0.08)
        return
    x, y = l["at"]
    if k in ("ceiling", "pendant", "ceiling_ip"):
        r = 0.2
        d.circle((x, y), r, layer)
        d.line((x - r * 0.7, y - r * 0.7), (x + r * 0.7, y + r * 0.7), layer)
        d.line((x - r * 0.7, y + r * 0.7), (x + r * 0.7, y - r * 0.7), layer)
        if k == "pendant":
            d.circle((x, y), 0.06, layer, fill=True)
        if k == "ceiling_ip":
            d.text((x, y - 0.35), "IP44", 0.1, layer)
    elif k == "spot":
        d.circle((x, y), 0.08, layer)
        d.circle((x, y), 0.03, layer, fill=True)
    elif k in ("mirror", "wall"):
        d.poly([(x - 0.15, y - 0.06), (x + 0.15, y - 0.06), (x + 0.15, y + 0.06), (x - 0.15, y + 0.06)], layer)
        d.circle((x, y), 0.05, layer, fill=True)
    elif k == "fan":
        d.poly([(x - 0.15, y - 0.15), (x + 0.15, y - 0.15), (x + 0.15, y + 0.15), (x - 0.15, y + 0.15)], layer)
        d.line((x - 0.15, y - 0.15), (x + 0.15, y + 0.15), layer)
        d.text((x, y - 0.3), "ASP", 0.1, layer)
    elif k == "panel":
        d.poly([(x - 0.3, y - 0.3), (x + 0.3, y - 0.3), (x + 0.3, y + 0.3), (x - 0.3, y + 0.3)], layer)
        d.line((x - 0.3, y - 0.3), (x + 0.3, y + 0.3), layer)


OUTLET_LABEL = {"priz": "", "tezgah": "T", "ocak": "OCK", "bulasik": "BM", "camasir": "ÇM", "ip44": "IP",
                "data": "D", "tv": "TV"}


def draw_outlet(d, o, layer="ELEKTRIK"):
    x, y = o["at"]
    d.circle((x, y), 0.11, layer)
    d.line((x - 0.11, y), (x + 0.11, y), layer)
    if o["kind"] in ("ocak", "bulasik", "camasir"):
        d.circle((x, y), 0.05, layer, fill=True)
    if o["kind"] in ("data", "tv"):
        d.poly([(x - 0.11, y - 0.11), (x + 0.11, y - 0.11), (x + 0.11, y + 0.11), (x - 0.11, y + 0.11)], layer)
    label = OUTLET_LABEL.get(o["kind"], "")
    if label:
        d.text((x, y + 0.24), label, 0.1, layer)


def draw_switch(d, s, layer="ELEKTRIK"):
    x, y = s["at"]
    d.circle((x, y), 0.07, layer, fill=True)
    d.line((x, y), (x + 0.18, y + 0.18), layer)
    if s["two_way"]:
        d.line((x, y), (x - 0.18, y - 0.18), layer)


def label(d, room, pieces, h=0.2, extra=(), taken=()):
    """The room's name where no furniture, door swing or stair is under it (the middle if it is free, else the clearest spot)."""
    x0, y0, x1, y1 = _norm(room["rect"])
    from core.turkish import upper
    text = upper(room.get("name", ""))
    longest = max([len(text)] + [len(line) * 0.8 for line, _l in extra])
    h = min(h, (x1 - x0 - 0.3) / max(1.0, longest * 0.7))          # narrow rooms: smaller letters, never past the wall
    w = longest * h * 0.7 + 0.2
    lines = 1 + len(extra)
    best = None
    for fy in (0.5, 0.65, 0.35, 0.8, 0.2, 0.9, 0.1, 0.28, 0.72):
        for fx in (0.5, 0.35, 0.65, 0.25, 0.75, 0.15, 0.85):
            c = (x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy)
            box = (c[0] - w / 2, c[1] - h * lines * 1.6, c[0] + w / 2, c[1] + h)
            if box[0] < x0 or box[2] > x1 or box[1] < y0 or box[3] > y1:
                continue
            hits = sum(_hit(box, p.rect) for p in pieces if p.room == room.get("name")) + sum(_hit(box, z) for z in taken)
            if best is None or hits < best[0]:
                best = (hits, c)
            if hits == 0:
                break
        if best and best[0] == 0:
            break
    c = best[1] if best else ((x0 + x1) / 2, (y0 + y1) / 2)
    d.text(c, text, h, "YAZI")
    for k, (line, layer) in enumerate(extra):
        d.text((c[0], c[1] - h * 1.4 * (k + 1)), line, h * 0.8, layer)


def _legend(d, x, y, rows, title):
    """rows: text, or (draw(d, at), text) — the symbol itself drawn in front of its meaning."""
    d.text((x, y), title, 0.22, "YAZI", "left")
    yy = y - 0.09
    for row in rows:
        yy -= 0.5 if isinstance(row, tuple) else 0.36                # a symbol with letters under it needs more height than a line
        if isinstance(row, tuple):
            row[0](d, (x + 0.2, yy + 0.06))
            d.text((x + 0.55, yy), row[1], 0.16, "YAZI", "left")
        else:
            d.text((x, yy), row, 0.16, "YAZI", "left")


def _light_key(kind):
    def draw(d, at):
        if kind == "cove":
            _dashed(d, (at[0] - 0.2, at[1]), (at[0] + 0.25, at[1]), "AYDINLATMA", 0.1, 0.06)
        elif kind == "linear":
            _dashed(d, (at[0] - 0.2, at[1]), (at[0] + 0.25, at[1]), "AYDINLATMA", 0.2, 0.05)
        else:
            draw_light(d, {"kind": kind, "at": at})
    return draw


def furniture_plan(b, level, floor_name=None):
    from core.arch_drawings import Drawing, _in_the_way, plan_shell
    title = (floor_name or ("ZEMİN KAT" if level == 0 else f"{level}. KAT")) + " MOBİLYA YERLEŞİM PLANI"
    d = Drawing(title)
    plan_shell(b, level, d)
    pieces = furniture(b, level)
    for p in pieces:
        draw_piece(d, p)
    taken = [box for box, _weight in _in_the_way(b, level)]
    for room in b.rooms_of(level):
        label(d, room, pieces, taken=taken)
    counts = {}
    for p in pieces:
        counts[p.name] = counts.get(p.name, 0) + 1
    rows = [f"{n} × {name}" for name, n in sorted(counts.items(), key=lambda kv: -kv[1])][:16]
    _legend(d, b.x1 + 1.2, b.y1, rows or ["Mobilya yok"], "MOBİLYA LİSTESİ")
    d.text(((b.x0 + b.x1) / 2, b.y0 - 2.2), f"{title}   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


def ceiling_plan(b, level, floor_name=None):
    from core.arch_drawings import Drawing, plan_shell
    title = (floor_name or ("ZEMİN KAT" if level == 0 else f"{level}. KAT")) + " TAVAN PLANI"
    d = Drawing(title)
    plan_shell(b, level, d, doors=False, stairs=False)
    sv = services(b, level)
    for c in sv["ceilings"]:
        x0, y0, x1, y1 = c["box"]
        if c["grid"]:
            gx = x0 + 0.6
            while gx < x1 - 0.05:
                d.line((gx, y0), (gx, y1), "TAVAN")
                gx += 0.6
            gy = y0 + 0.6
            while gy < y1 - 0.05:
                d.line((x0, gy), (x1, gy), "TAVAN")
                gy += 0.6
        elif c["height"] < b.wall_h - 1e-6:
            _rect(d, (x0 + 0.05, y0 + 0.05, x1 - 0.05, y1 - 0.05), "TAVAN")
        h = min(0.18, (x1 - x0) / 14)
        lit = [Piece("light", "", (l["at"][0] - 0.3, l["at"][1] - 0.3, l["at"][0] + 0.3, l["at"][1] + 0.3), room=c["room"])
               for l in sv["lights"] if l["room"] == c["room"] and l["kind"] not in ("cove", "linear")]
        label(d, {"name": c["room"], "rect": c["box"]}, lit, h,
              [(f"TAVAN +{c['height']:.2f}", "TAVAN"), (c["text"], "TAVAN")])
    for l in sv["lights"]:
        if l["kind"] not in ("mirror", "wall"):
            draw_light(d, l)
    used = sorted({l["kind"] for l in sv["lights"] if l["kind"] not in ("mirror", "wall")})
    _legend(d, b.x1 + 1.2, b.y1, [(_light_key(k), LIGHT_SYMBOL[k]) for k in used] +
            ["Kotlar bitmiş döşemeden tavan altına (m)"], "AYDINLATMA / TAVAN")
    d.text(((b.x0 + b.x1) / 2, b.y0 - 2.2), f"{title}   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d


def electrical_plan(b, level, floor_name=None):
    from core.arch_drawings import Drawing, _in_the_way, plan_shell
    title = (floor_name or ("ZEMİN KAT" if level == 0 else f"{level}. KAT")) + " ELEKTRİK VE AYDINLATMA PLANI"
    d = Drawing(title)
    plan_shell(b, level, d)
    pieces = furniture(b, level)
    for p in pieces:
        draw_piece(d, p, "MOBILYA")
    sv = services(b, level, pieces)
    marks = pieces + [Piece("light", "", (l["at"][0] - 0.3, l["at"][1] - 0.3, l["at"][0] + 0.3, l["at"][1] + 0.3),
                            room=l["room"]) for l in sv["lights"] if l["kind"] not in ("cove", "linear")]
    taken = [box for box, _weight in _in_the_way(b, level)]
    for room in b.rooms_of(level):
        label(d, room, marks, 0.16, taken=taken)
    for l in sv["lights"]:
        draw_light(d, l)
    for o in sv["outlets"]:
        draw_outlet(d, o)
    for s in sv["switches"]:
        draw_switch(d, s)
        # the switch leg to the room's lights (dashed), as installation drawings show it
        mine = [l for l in sv["lights"] if l["room"] == s["room"] and l["kind"] not in ("cove", "linear", "fan")]
        if mine:
            target = min(mine, key=lambda l: math.dist(l["at"], s["at"]))["at"]
            _dashed(d, s["at"], target, "LINYE", 0.12, 0.1)
    if sv["panel"]:
        x, y = sv["panel"]["at"]
        a, c = (0.25, 0.12) if sv["panel"].get("side", "S") in ("S", "N") else (0.12, 0.25)
        d.poly([(x - a, y - c), (x + a, y - c), (x + a, y + c), (x - a, y + c)], "ELEKTRIK", fill=True)
        d.text((x, y + 0.32), sv["panel"]["short"], 0.16, "ELEKTRIK")
    sw = lambda two: (lambda d_, at: draw_switch(d_, {"at": at, "two_way": two}))           # noqa: E731
    ol = lambda k: (lambda d_, at: draw_outlet(d_, {"at": at, "kind": k}))                   # noqa: E731
    lights_used = sorted({l["kind"] for l in sv["lights"]})
    rows = [(sw(False), "anahtar +1.10"), (sw(True), "vavien (iki yerden yakılır)"),
            (ol("priz"), "priz +0.40"), (ol("tezgah"), "tezgah prizi +1.10"), (ol("ocak"), "ocak / bulaşık / çamaşır (ayrı hat)"),
            (ol("data"), "data / TV (zayıf akım)"),
            (lambda d_, at: _dashed(d_, (at[0] - 0.2, at[1]), (at[0] + 0.25, at[1]), "LINYE", 0.12, 0.08),
             "linye (anahtar → armatür)")]
    rows += [(_light_key(k), LIGHT_SYMBOL[k]) for k in lights_used]
    rows += [f"{name}: {what}" for name, what in sv["circuits"]]
    if sv["panel"]:
        rows.append(f"{sv['panel']['short']}: {sv['panel']['name'].lower()}")
    rows.append("Ön tasarım: uygulama projesini elektrik mühendisi çizer.")
    _legend(d, b.x1 + 1.2, b.y1, rows, "ELEKTRİK")
    d.text(((b.x0 + b.x1) / 2, b.y0 - 2.2), f"{title}   ÖLÇEK 1/{d.scale}", 0.4, "YAZI")
    return d
