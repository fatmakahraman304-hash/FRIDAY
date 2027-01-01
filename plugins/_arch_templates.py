"""Plans FRIDAY draws itself when the model cannot write one.

Before this, "Blender'da havuzlu modern villa yap" with a model that returned no usable plan (a free model on the
user's FreeLLMAPI, a full quota …) dropped the architecture engine and asked the model for a free-form script —
which came back as a few floating boxes and spheres. Then one ready villa stood in for every house: "6×8 metre
küçük ev" came out 20 × 11 m. Now the request's own words (size, floors, bedrooms, flats, office, pool, garden,
roof) compose the plan: the rooms stand around a hall, the stair starts in it, and every bedroom and bathroom has
its own door to it.
"""
from __future__ import annotations

import copy
import math
import re


def _r(name, x0, y0, x1, y1):
    return {"name": name, "rect": [round(v, 2) for v in (x0, y0, x1, y1)]}


MODERN_VILLA = {
    "name": "Modern villa", "floors": 2, "floor_height": 3.3, "door_rule": 2,
    "footprint": [[-10, -5.5], [10, -5.5], [10, 5.5], [-10, 5.5]],
    "floor_footprints": {"1": [[-10, -5.5], [3, -5.5], [3, 5.5], [-10, 5.5]]},
    "rooms": [_r("Salon", -9.75, -5.25, 0, 1), _r("Mutfak", 0, -5.25, 9.75, 1), _r("Çalışma odası", -9.75, 1, -6.3, 5.25),
              _r("WC", -6.3, 1, -4.4, 5.25), _r("Hol", -4.4, 1, 2.75, 5.25), _r("Misafir odası", 2.75, 1, 9.75, 5.25)],
    "floor_rooms": {"1": [_r("Ebeveyn yatak odası", -9.75, -5.25, -3, 1), _r("Yatak odası 2", -3, -5.25, 2.75, 1),
                          _r("Ebeveyn banyosu", -9.75, 1, -7.1, 5.25), _r("Banyo", -7.1, 1, -4.4, 5.25), _r("Koridor", -4.4, 1, 2.75, 5.25)]},
    "windows": {"sides": ["front", "back", "left", "right"]},
    "entrance": {"side": "front", "x": -7.6, "width": 1.4, "height": 2.6, "canopy": False},
    "stairs": {"rect": [-1.45, 2.75, 2.6, 5.15]},
    "roof": {"type": "flat"}, "style": {"facade": "modern"},
    "modern": {"glazing": "full", "overhang": 1.1, "overhang_sides": ["front", "back", "left", "right"], "frames": ["front"], "frame_floors": [1],
               "cladding": [{"material": "wood", "floors": [1], "sides": ["front", "left", "right", "back"]}],
               "louvers": [{"sides": ["front"], "floors": [1], "span": [0.62, 0.98], "spacing": 0.14}]},
    "pool": {"rect": [-3, -15.5, 9, -10.5], "depth": 1.4, "loungers": 4, "infinity": "front", "deck": 1.8},
    "landscape": {"tree": "birch", "trees": [[-13.5, -9, 8.5], [13.5, -7.5, 9], [-14, 3, 7.5], [14, 4, 8], [11.5, -18, 7]],
                  "hedges": [[-12.5, -16.8, -5.5, -16.0]], "planters": [[-9.6, -8.5, -6.2, -7.5]], "path": True},
}

_NUM = {"bir": 1, "tek": 1, "iki": 2, "üç": 3, "uc": 3, "dört": 4, "dort": 4, "beş": 5, "bes": 5, "altı": 6, "alti": 6,
        "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10}
_COUNT = r"(\d+|bir|tek|iki|üç|uc|dört|dort|beş|bes|altı|alti|yedi|sekiz|dokuz|on)"
T = 0.25                                 # the outer wall
UNIT = r"(?:m|mt|metre\w*)?"


def _count(word):
    return int(word) if word.isdigit() else _NUM.get(word.lower())


def _small(text) -> str:
    """Small letters as in Turkish: "İki" becomes "iki" (lower() makes two letters of the "İ", and the number's name is not found)."""
    return str(text or "").replace("İ", "i").replace("I", "ı").lower()


def floors_in(text: str) -> int | None:
    text = _small(text)
    m = re.search(_COUNT + r"\s*-?\s*kat", text, re.I)
    if m:
        return _count(m.group(1))
    return 2 if re.search(r"dubleks|duplex", text, re.I) else 3 if re.search(r"tripleks|triplex", text, re.I) else None


def size_in(text: str) -> tuple[float, float] | None:
    """(width, depth) said as "12x9", "12'ye 9 metre", "12 metreye 9"; or a square of the area said ("120 metrekare")."""
    num = r"(\d+(?:[.,]\d+)?)"
    m = re.search(rf"{num}\s*{UNIT}\s*(?:[x×*]|['’]?\s*[ey]?[ea]\b)\s*{num}", text, re.I)
    if m:
        w, d = (float(v.replace(",", ".")) for v in m.groups())
        if 5 <= w <= 60 and 5 <= d <= 60:
            return w, d
    m = re.search(rf"{num}\s*(?:m2|m²|metre\s*kare)", text, re.I)
    if m:
        area = float(m[1].replace(",", "."))
        if area >= 30:
            per = area / (floors_in(text) or 1) if re.search(r"toplam", text, re.I) else area
            d = max(6.0, round(math.sqrt(per / 1.35) * 2) / 2)
            return max(5.5, round(per / d * 2) / 2), d
    return None


def beds_in(text: str) -> int | None:
    text = _small(text)
    m = re.search(r"\b(\d)\s*(?:\+|artı)\s*1\b", text)
    if m:
        return int(m[1])
    m = re.search(_COUNT + r"\s*(?:tane\s*)?(?:yatak\s*)?oda(?!sı\w*\s*kat)", text, re.I)
    return _count(m[1]) if m else None


def _has(text, *words):
    text = _small(text)
    return any(re.search(r"\b" + w, text, re.I) for w in words)


# What the places of a plan are called in a house, an office, a shop
_WORDS = {
    "ev": {"front": ("Salon", "Mutfak"), "entry": "Antre", "extra": "Misafir odası", "wet": "WC", "store": "Çamaşır odası", "one": "Salon mutfak",
           "upper": "Yatak odası", "bath": "Banyo", "ensuite": "Ebeveyn banyosu", "sitting": "Oturma odası"},
    "ofis": {"front": ("Açık ofis", "Toplantı odası"), "entry": "Giriş holü", "extra": "Müdür odası", "wet": "WC", "store": "Arşiv", "one": "Açık ofis",
             "upper": "Ofis", "bath": "WC", "ensuite": "Arşiv", "sitting": "Açık ofis"},
    "dükkan": {"front": ("Satış alanı", "Mutfak"), "entry": "Giriş holü", "extra": "Depo", "wet": "WC", "store": "Kiler", "one": "Satış alanı",
               "upper": "Salon", "bath": "WC", "ensuite": "Depo", "sitting": "Salon"},
}


def _named(base, n, of):
    return base if of == 1 else f"{base} {n}"


def compose(W: float, D: float, floors: int, beds: int, use: str = "ev") -> dict:
    """{"width", "depth", "floors", "rooms", "floor_rooms", "stairs", "entrance"} of a building of this size: rooms around a hall."""
    w = _WORDS[use]
    x1, y1 = W / 2 - T, D / 2 - T
    x0, y0, iw, id_ = -x1, -y1, 2 * x1, 2 * y1
    plan = {"width": W, "depth": D, "floors": floors, "floor_height": 3.0, "door_rule": 2}
    door = {"side": "front", "x": 0.0, "width": 1.2, "height": 2.3, "canopy": True}
    if floors == 1:
        plan["rooms"], door["x"] = _one_floor(w, x0, y0, x1, y1, beds, use)
    elif iw >= 7.4 and id_ >= 7.2:
        ground, upper, plan["stairs"], door["x"], per = _around_hall(w, x0, y0, x1, y1, beds, floors, use)
        plan["rooms"] = ground
        plan["floor_rooms"] = {str(k): upper(k) for k in range(1, floors)}
        if per:
            plan["short_of"] = per
    else:
        plan["rooms"], up, plan["stairs"], door["x"] = _narrow(w, x0, y0, x1, y1)
        plan["floor_rooms"] = {str(k): copy.deepcopy(up) for k in range(1, floors)}
        got = 2 * (floors - 1)
        if beds > got:
            plan["short_of"] = got
    plan["entrance"] = dict(door, x=round(door["x"], 2))
    return plan


def _one_floor(w, x0, y0, x1, y1, beds, use):
    iw, id_ = x1 - x0, y1 - y0
    bath = 2.0 if iw < 8 else 2.3
    shop = use == "dükkan"
    if iw * id_ < 62 or iw < 8 or shop:                         # small: everything opens to one room, no floor lost to a corridor
        y = y0 + id_ * (0.62 if shop else 0.55)
        n = max(1, min(beds, int((iw - bath) / 2.6)))
        step = (iw - bath) / n
        names = ["Mutfak", "Depo", "Ofis", "Kiler"] if shop else [_named(w["upper"], i + 1, n) for i in range(n)]
        rooms = [_r(w["one"], x0, y0, x1, y)] + [_r(names[i], x0 + i * step, y, x0 + (i + 1) * step, y1) for i in range(min(n, len(names)))]
        return rooms + [_r(w["bath"], x1 - bath, y, x1, y1)], x0 + iw * 0.3
    c = 1.4                                                     # a corridor from wall to wall, the living side in front, the bedrooms behind
    front = (id_ - c) * 0.54
    ya, yb = y0 + front, y0 + front + c
    ens = 1.9 if beds >= 3 and iw >= 12.4 else 0.0
    behind = max(1, min(beds, int((iw - bath - ens) / 2.75)))
    rest = max(0, min(beds - behind, int((iw - 4.4 - 1.8 - 2.8) / 2.75)))
    back, x, step = [], x0, (iw - bath - ens) / behind
    total = behind + rest
    for i in range(behind):
        back.append(_r(_named("Ebeveyn yatak odası" if use == "ev" and i == 0 and ens else w["upper"], "" if ens and i == 0 else i + 1, 1 if ens and i == 0 else total), x, yb, x + step, y1))
        x += step
        if i == 0 and ens:
            back.append(_r(w["ensuite"], x, yb, x + ens, y1))
            x += ens
    back.append(_r(w["bath"], x, yb, x1, y1))
    side = min(3.6, (iw - 1.8 - 4.4) / (1 + rest)) if rest else (iw - 1.8) * 0.42
    a = x1 - side * (1 + rest) - 1.8
    rooms = [_r(w["front"][0], x0, y0, a, ya), _r(w["entry"], a, y0, a + 1.8, ya), _r(w["front"][1], a + 1.8, y0, a + 1.8 + side, ya)]
    rooms += [_r(f"{w['upper']} {behind + i + 1}", a + 1.8 + side * (i + 1), y0, a + 1.8 + side * (i + 2), ya) for i in range(rest)]
    return rooms + [_r("Koridor", x0, ya, x1, yb)] + back, a + 0.9


def _around_hall(w, x0, y0, x1, y1, beds, floors, use):
    iw, id_ = x1 - x0, y1 - y0
    run = 4.0 if iw >= 9 else 3.5                              # the stair lies along the back wall, its first step inside the hall
    deep = min(max(3.85, id_ * 0.42), 4.6)
    y = y1 - deep
    hall = run + (1.7 if iw >= 12 else 1.3)
    rest = iw - hall
    if rest < 4.9 and beds > 2 * (floors - 1) and iw - 4.8 >= 4.6:      # a shorter flight, and the third bedroom stands beside the stair (10 × 9 m)
        run, hall = 3.5, 4.8
        rest = iw - hall
        right = 1.95
    else:
        right = rest if rest < 4.9 else max(2.2, min(2.8, rest - 2.7)) if rest < 7.5 else rest * 0.37
    left = rest - right
    hx1 = x1 - right
    hx0 = hx1 - hall
    stairs = {"rect": [round(v, 2) for v in (hx1 - run - 0.05, y1 - 2.4, hx1 - 0.08, y1 - 0.06)]}
    three = iw >= 11.6 and hall >= 5.2
    fits = (3 if three else 2) + (1 if left else 0)
    wanted = max(1, beds)
    extra = left and wanted > fits * (floors - 1)              # one bedroom on the ground floor

    def cut(n, lo, hi):
        """n rooms side by side in front, each with a metre of the hall behind it."""
        if n == 1:
            return [(x0, x1)]
        if n == 2:
            m = min(max((x0 + x1) / 2, lo + 1.1), hi - 1.1)
            return [(x0, m), (m, x1)]
        a = max(lo + 1.1, x0 + iw / 3 - 0.8)
        b = min(hi - 1.1, max(a + 2.7, x0 + 2 * iw / 3 + 0.8))
        return [(x0, a), (a, b), (b, x1)]

    entry = 1.9 if iw >= 9.4 else 0.0
    if entry:
        a = min(max(x0 + (iw - entry) * 0.56, hx0), hx1 - entry)
        ground = [_r(w["front"][0], x0, y0, a, y), _r(w["entry"], a, y0, a + entry, y), _r(w["front"][1], a + entry, y0, x1, y)]
        at = a + entry / 2
    else:
        a = min(max(x0 + iw * 0.58, hx0 + 1.2), hx1 - 1.1)
        ground = [_r(w["front"][0], x0, y0, a, y), _r(w["front"][1], a, y0, x1, y)]
        at = x0 + (a - x0) * 0.45
    ground += [_r("Hol", hx0, y, hx1, y1)]
    if right > 3.4:
        ground += [_r(w["wet"], hx1, y, hx1 + 1.8, y1), _r(w["store"], hx1 + 1.8, y, x1, y1)]
    else:
        ground += [_r(w["wet"], hx1, y, x1, y1)]
    if left:
        ground += [_r(w["extra"] if extra or use != "ev" else "Çalışma odası", x0, y, hx0, y1)]

    def upper(level):
        here = min(fits, max(1, wanted - (1 if extra else 0) - fits * (level - 1)))
        front = 3 if three and here >= 3 else 2
        rooms, n = [], 0
        for i, (a_, b_) in enumerate(cut(front, hx0, hx1)):
            if n < here:
                n += 1
                rooms.append(_r(f"{w['upper']} {n}" if here > 1 else w["upper"], a_, y0, b_, y))
            else:
                rooms.append(_r(w["sitting"], a_, y0, b_, y))
        if left:
            n += 1
            rooms.append(_r(f"{w['upper']} {n}" if n <= here else "Giyinme odası" if use == "ev" else w["ensuite"], x0, y, hx0, y1))
        rooms.append(_r("Koridor", hx0, y, hx1, y1))
        if right > 4.4:
            return rooms + [_r(w["bath"], hx1, y, hx1 + right / 2, y1), _r(w["ensuite"], hx1 + right / 2, y, x1, y1)]
        return rooms + [_r(w["bath"], hx1, y, x1, y1)]
    have = fits * (floors - 1) + (1 if extra else 0)
    return ground, upper, stairs, at, have if beds > have else 0


def _narrow(w, x0, y0, x1, y1):
    """Two floors on a small plot: the stair climbs along the right wall, the bathroom stands before it."""
    id_ = y1 - y0
    run = 3.4 if id_ < 8 else 4.0
    y, hx, wet = y1 - run - 1.2, x1 - 2.75, x1 - 1.6
    ground = [_r(w["front"][0], x0, y0, wet, y), _r(w["wet"], wet, y0, x1, y), _r(w["front"][1], x0, y, hx, y1), _r("Hol", hx, y, x1, y1)]
    up = [_r(f"{w['upper']} 1", x0, y0, wet, y), _r(w["bath"], wet, y0, x1, y), _r(f"{w['upper']} 2", x0, y, hx, y1), _r("Koridor", hx, y, x1, y1)]
    return ground, up, {"rect": [round(v, 2) for v in (x1 - 2.4, y1 - run - 0.05, x1 - 0.06, y1 - 0.05)]}, x0 + (wet - x0) * 0.45


def apartment(floors: int, beds: int = 1, size: tuple | None = None, lift: bool = False, cellar: bool = False) -> dict:
    """Two flats on a floor, one on each side of the stair hall; inside a flat every room opens to the flat's own hall."""
    W, D = size if size and size[0] >= 14 and size[1] >= 9 else {1: (16.0, 11.0), 2: (21.0, 11.5)}.get(beds, (26.0, 12.0))
    x1, y1 = W / 2 - T, D / 2 - T
    flat = x1 - 1.5
    beds = min(beds, 1 if flat < 7.6 else 2 if flat < 10.6 else 3)
    c = 1.6
    south = (2 * y1 - c) * 0.52
    ya, yb = -y1 + south, -y1 + south + c

    def rooms(k):                                              # measured from the stair hall outwards: (name, from, to, y0, y1)
        if k == 1:
            return [("salon", 0, flat, -y1, ya), ("hol", 0, flat * 0.62, ya, yb), ("banyo", flat * 0.62, flat, ya, yb),
                    ("mutfak", 0, flat * 0.44, yb, y1), ("yatak", flat * 0.44, flat, yb, y1)]
        bath = 2.2
        if k == 2:
            step = (flat - bath) / 2
            return [("mutfak", 0, flat * 0.4, -y1, ya), ("salon", flat * 0.4, flat, -y1, ya), ("hol", 0, flat, ya, yb),
                    ("banyo", 0, bath, yb, y1), ("yatak 1", bath, bath + step, yb, y1), ("yatak 2", bath + step, flat, yb, y1)]
        step = (flat - bath) / 3
        return [("mutfak", 0, flat * 0.4, -y1, ya), ("salon", flat * 0.4, flat, -y1, ya), ("hol", 0, flat, ya, yb), ("banyo", 0, bath, yb, y1)] + \
            [(f"yatak {i + 1}", bath + i * step, bath + (i + 1) * step, yb, y1) for i in range(3)]
    hall = [_r("Merdiven holü", -1.5, -y1, 1.5, y1)]
    if lift:                                                   # the shaft in the hall, across from the stair: a way of 1.3 m past it
        a = -y1 + 2.0
        hall = [_r("Giriş holü", -1.5, -y1, 1.5, a), _r("Geçiş", -1.5, a, -0.2, a + 1.75), _r("Asansör", -0.2, a, 1.5, a + 1.75), _r("Merdiven holü", -1.5, a + 1.75, 1.5, y1)]
    out = copy.deepcopy(hall)
    for name, s in (("A", -1), ("B", 1)):
        out += [_r(f"Daire {name} {what}", *sorted((s * (1.5 + a), s * (1.5 + b)))[:1], lo, sorted((s * (1.5 + a), s * (1.5 + b)))[1], hi) for what, a, b, lo, hi in rooms(beds)]
    living = next(r["rect"] for r in out if r["name"] == "Daire B salon")
    at = round((living[0] + living[2]) / 2, 2)
    low = {}
    if cellar:                                                 # stores and the plant on both sides of the hall
        first, last = -y1 + (3.75 if lift else 0.0), y1 - 4.25        # where the hall is free of the shaft and the stair: every store has its door there
        cut = (-y1, (first + last) / 2, y1)
        names = ("Teknik oda", "Depo 1", "Bisiklet odası", "Depo 2")
        low["basement"] = {"height": 2.8, "rooms": copy.deepcopy(hall) + [_r(names[i + 2 * s], *((-x1, cut[i], -1.5) if s == 0 else (1.5, cut[i], x1)), cut[i + 1]) for s in (0, 1) for i in range(2)]}
    return {**low, "name": "Apartman", "width": W, "depth": D, "floors": floors, "floor_height": 3.0, "door_rule": 2, "rooms": out,
            "windows": {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 3.2}, "entrance": {"side": "front", "x": 0.0, "width": 1.6, "height": 2.5},
            "balconies": {"side": "front", "width": 3.4, "depth": 1.4, "from_floor": 1, "positions": [-at, at], "rail": "glass"},
            "stairs": {"rect": [-1.2, round(y1 - 4.25, 2), 1.2, round(y1 - 0.25, 2)]}, "roof": {"type": "gable", "pitch": 30, "overhang": 0.5},
            "style": {"facade": "plaster", "facade_color": [0.85, 0.8, 0.7]}}


def _outside(plan, W, D):
    """A pool in front and a few trees, clear of the building whatever its size."""
    f = -D / 2
    plan["pool"] = {"rect": [round(-W * 0.2, 1), round(f - 9.5, 1), round(-W * 0.2 + 8, 1), round(f - 5.5, 1)], "depth": 1.4, "loungers": 2, "deck": 1.5}
    s = W / 2 + 3.5
    plan["landscape"] = {"tree": "round", "trees": [[round(-s, 1), round(f - 3, 1), 6.5], [round(s, 1), round(f - 2, 1), 7], [round(-s, 1), round(D / 4, 1), 6]], "path": True}


def fallback_plan(request: str) -> dict:
    """A plan from the request's own words — only what it names (no pool or trees unless asked), the pool where they want it."""
    from plugins import _arch_simple as simple
    plan, side = _from_words(request), simple.pool_side(request)
    return simple.put_pool(plan, side) if side and plan.get("pool") and simple.where_pool(plan) != side else plan


def _from_words(request: str) -> dict:
    text = str(request or "")
    from plugins import _arch_levels as levels
    from plugins import _arch_modern as modern                             # L, U, courtyard, garage, a named style …
    try:
        if plan := modern.design(text):
            return plan
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        print(f"[Mimari] modern ev kurulamadı, sade plan: {type(exc).__name__}: {exc}")
    size, beds, floors = size_in(text), beds_in(text), floors_in(text)
    use = "ofis" if _has(text, "ofis", "büro", "buro", "office", "plaza") else "dükkan" if _has(text, "kafe", "cafe", "dükkan", "dukkan", "mağaza", "magaza", "restoran", "lokanta") else "ev"
    if _has(text, "apartman", "apartment", "daire", "blok"):
        want = levels.wanted(text)
        plan = apartment(max(2, min(12, floors)) if floors else 4, beds or 1, size, lift=want["lift"], cellar=want["basement"])
        if not _has(text, "balkon"):
            plan.pop("balconies", None)
    elif size or beds or use != "ev" or (floors or 2) == 1:
        n = max(1, min(6 if use == "ofis" else 4, floors or (2 if (beds or 0) > 3 and not (size and size[0] * size[1] > 140) else 1)))
        k = beds or (3 if use == "ofis" else max(1, min(4, round(n * (size[0] * size[1] if size else 110) / 55))))
        W, D = size or ((8.5 + 1.6 * min(k, 4), 10.5) if n == 1 else (12.5, 10.0))
        grown = levels.SHAFT_W if size and n > 1 and W >= 11.3 and levels.wanted(text)["lift"] else 0.0      # the lift's strip is let in afterwards
        plan = compose(round(W - grown, 2), D, n, k, use)
        plan, short = modern._levels(plan, levels.wanted(text))
        if short:
            plan["unmet"] = [*(plan.get("unmet") or []), *short]
        W, D = plan["width"], plan["depth"]
        plan["windows"] = {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 2.9, "sides": ["front", "back", "left", "right"]}
        plan["roof"] = {"type": "gable" if use == "ev" else "flat", **({"pitch": 28, "overhang": 0.5} if use == "ev" else {})}
        plan["style"] = {"facade": "plaster"}
        if _has(text, "modern", "villa", "çağdaş"):
            plan.update(roof={"type": "flat"}, style={"facade": "modern"}, modern={"glazing": "full", "overhang": 0.8, "overhang_sides": ["front"]}, windows={"sides": ["front", "back", "left", "right"]})
        _outside(plan, W, D)
    else:
        plan = copy.deepcopy(MODERN_VILLA)
        n = max(1, min(4, floors or 2))
        plan["floors"] = n
        for k in range(2, n):
            plan["floor_footprints"][str(k)] = copy.deepcopy(plan["floor_footprints"]["1"])
            plan["floor_rooms"][str(k)] = copy.deepcopy(plan["floor_rooms"]["1"])
        top = list(range(1, n))
        plan["modern"]["frame_floors"] = top
        plan["modern"]["cladding"][0]["floors"] = top
        plan["modern"]["louvers"][0]["floors"] = top
    if not _has(text, "havuz", "pool"):
        plan.pop("pool", None)
    if not _has(text, "bahçe", "bahce", "ağaç", "agac", "peyzaj", "garden", "tree", "çit", "cit"):
        plan.pop("landscape", None)
    if _has(text, "beşik", "besik", "kırma", "kirma", "kiremit", "eğimli", "egimli"):
        plan["roof"] = {"type": "hip" if _has(text, "kırma", "kirma") else "gable", "pitch": 30, "overhang": 0.6}
        plan.get("modern", {}).pop("overhang_sides", None)
    if _has(text, "klasik", "geleneksel", "tuğla", "tugla"):
        plan["style"] = {"facade": "brick" if _has(text, "tuğla", "tugla") else "plaster"}
        plan.pop("modern", None)
    if "name" not in plan or plan["name"] == "Modern villa":
        plan["name"] = {"ofis": "Ofis", "dükkan": "Dükkân"}.get(use) or ("Villa" if _has(text, "villa") else "Ev")
    plan["brief"] = text[:300]
    plan["fallback"] = True
    return plan


def said_of(plan: dict) -> str:
    """What the ready plan is, in one breath, and what of the wish it could not hold."""
    rooms = [r["name"] for v in [plan.get("rooms") or []] + [plan.get("floor_rooms", {}).get(str(k)) or [] for k in range(1, plan["floors"])] for r in v]
    foot = plan.get("footprint")
    W, D = (plan["width"], plan["depth"]) if not foot else (max(p[0] for p in foot) - min(p[0] for p in foot), max(p[1] for p in foot) - min(p[1] for p in foot))
    beds = sum(bool(re.search(r"yatak|misafir", n, re.I)) for n in rooms)
    short = f"; istediğin oda sayısı bu ölçüye sığmadı, {plan['short_of']} yatak odası koydum" if plan.get("short_of") else ""
    from plugins import _arch_modern as modern
    missing = modern.unmet(plan.get("brief") or "", plan) if plan.get("fallback") else []
    kind = f"{modern.FORMS[plan['form']]}, {plan.get('house_style')} üslup, " if plan.get("form") in modern.FORMS else ""
    return f"{kind}{W:g}×{D:g} m, {'bodrum + ' if plan.get('basement') else ''}{plan['floors']} kat" + (f", {beds} yatak odası" if beds else "") + short + (f"; sözünle uyuşmayan: {', '.join(missing)}" if missing else "")
