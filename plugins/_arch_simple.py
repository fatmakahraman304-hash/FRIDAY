"""Everyday changes to a building, by arithmetic: a part taken away, the pool put where it was said, a room made larger or smaller by
the very measure said. No model is asked, so it is exact, it is quick, and it works when every free brain has used up its quota.

    wish(text, plan)       -> the changed plan, or None when the words say anything more than one of these; ValueError says why it cannot be
    pool_side(text)        -> "front" | "back" | "left" | "right" | None: where the words want the pool
    put_pool(plan, side)   -> the plan with its pool on that side of the building
Pure Python (no bpy, no Qt).
"""
from __future__ import annotations

import copy
import re

from plugins._arch_transform import TR_SIDE, _fold, _rooms_said

TOL = 0.03
_GONE = r"\b(?:kaldir|sil|cikar|iptal et|olmasin|istemiyorum|yok et)\w*"
_LASTING = r"\b(?:olmasin|istemiyorum)\b"
_FILL = r"\b(?:lutfen|friday|simdi|artik|sadece|yalniz|yalnizca|tamamen|tum|butun|hepsini|su|bu|o|bir|tane|da|de|ya|bence|et|yap|olsun|projede|projeden|planda|plandan|evin|evde|evden|binanin|villanin|mi|misin)\b"
_THINGS = (("balconies", r"\bbalkon\w*", "balkon"), ("pool", r"\b(?:yuzme )?havuz\w*", "havuz"), ("landscape", r"\b(?:peyzaj\w*|bahce duzen\w*|agac\w*)", "ağaç ve peyzaj"))
_ADD = r"\b(?:ekle|koy|yap|olsun|al|tasi|gotur|getir|yerlestir|istiyorum|gelsin)\w*"
_SIDES = (("back", r"\barka(?:da|ya|si|sinda|sina|ki)?\b(?: (?:taraf|bahce|cephe)\w*)?"), ("front", r"\bon(?:e|de|une|unde|deki)\b|\bon (?:taraf|bahce|cephe)\w*"),
          ("right", r"\bsag(?:da|a|inda|ina|daki)?\b(?: (?:taraf|yan|bahce|cephe)\w*)?"), ("left", r"\bsol(?:da|a|unda|una|daki)?\b(?: (?:taraf|yan|bahce|cephe)\w*)?"))


def _words(text) -> str:
    return " ".join(re.sub(r"[^\w,.; ]", " ", _fold(text)).split())


def _left(t: str, *used) -> list[str]:
    for rx in (*used, _FILL):
        t = re.sub(rx, " ", t)
    return re.sub(r"[,.;]", " ", t).split()


# ── the pool ─────────────────────────────────────────────────────────────────
def pool_side(text) -> str | None:
    """"Arkada havuz", "havuz sağda olsun", "ön bahçede havuz". What stands nearest to the word counts; a comma ends what is about it."""
    for clause in re.split(r"[,.;]", _words(text)):
        m = re.search(r"\bhavuz\w*", clause)
        if not m:
            continue
        near = []
        for side, rx in _SIDES:
            for s in re.finditer(rx, clause):
                gap = clause[s.end():m.start()] if s.end() <= m.start() else clause[m.end():s.start()]
                if len(gap.split()) <= 3:
                    near.append((len(gap.split()), side))
        if near:
            return min(near)[1]
    return None


def _outline(plan: dict) -> tuple[float, float, float, float]:
    foot = plan.get("footprint")
    if foot:
        xs, ys = [float(p[0]) for p in foot], [float(p[1]) for p in foot]
        return min(xs), min(ys), max(xs), max(ys)
    w, d = float(plan["width"]) / 2, float(plan["depth"]) / 2
    return -w, -d, w, d


def where_pool(plan: dict) -> str | None:
    """The side of the building its pool lies on; None without one, or when it lies within the building's outline (a courtyard)."""
    rect = (plan.get("pool") or {}).get("rect")
    if not rect:
        return None
    x0, y0, x1, y1 = _outline(plan)
    a, b, c, d = (float(v) for v in rect)
    off = {"front": y0 - max(b, d), "back": min(b, d) - y1, "left": x0 - max(a, c), "right": min(a, c) - x1}
    side = max(off, key=off.get)
    return side if off[side] > -0.5 else None


def _things(plan: dict):
    """What stands in the garden already, as boxes."""
    land = plan.get("landscape") or {}
    for t in land.get("trees") or []:
        yield float(t[0]) - 1, float(t[1]) - 1, float(t[0]) + 1, float(t[1]) + 1
    for key in ("planters", "hedges"):
        for r in land.get(key) or []:
            yield min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])
    for key in ("pergola", "carport", "terrace"):
        part = plan.get(key)
        for r in part if isinstance(part, list) else [part]:
            if isinstance(r, dict) and r.get("rect"):
                r = r["rect"]
                yield min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])


def put_pool(plan: dict, side: str) -> dict:
    """The pool on that side, along the wall, its own size kept; as far off that nothing in the garden is run over."""
    new = copy.deepcopy(plan)
    x0, y0, x1, y1 = _outline(plan)
    old = plan.get("pool") or {}
    if old.get("rect"):
        a, b, c, d = (float(v) for v in old["rect"])
        long_, deep = sorted((abs(c - a), abs(d - b)), reverse=True)
    else:
        long_, deep = 8.0, 4.0
    deck = float(old.get("deck") or 1.5)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    first = None
    for gap in (5.5, 4.5, 3.5, 6.5, 7.5, 9.0):
        if side in ("front", "back"):
            y = y0 - gap - deep if side == "front" else y1 + gap
            rect = [cx - long_ / 2, y, cx + long_ / 2, y + deep]
        else:
            x = x0 - gap - deep if side == "left" else x1 + gap
            rect = [x, cy - long_ / 2, x + deep, cy + long_ / 2]
        rect = [round(v, 2) for v in rect]
        first = first or rect
        if not any(rect[0] - deck < c and rect[2] + deck > a and rect[1] - deck < d and rect[3] + deck > b for a, b, c, d in _things(plan)):
            break
    else:
        rect = first
    new["pool"] = {"depth": 1.4, "loungers": 2, "deck": 1.5, **old, "rect": rect}
    for key in ("infinity", "loungers_side"):                  # said for the side it lay on before
        new["pool"].pop(key, None)
    return new


# ── a room ───────────────────────────────────────────────────────────────────
_GROW, _SHRINK = r"\b(?:buyut|genislet|uzat|artir)\w*", r"\b(?:kucult|daralt|kisalt|azalt)\w*"
_AMOUNT = re.compile(r"\b((?:\d+(?:[.,]\d+)?|yarim|bir|iki|uc|bir bucuk|iki bucuk)(?: \d+)?) ?(metrekare|m2|santimetre|santim|cm|metre|mt|m)\b")
_WAY = (("right", r"\bsag(?:a|dan|a dogru)?\b"), ("left", r"\bsol(?:a|dan|a dogru)?\b"), ("back", r"\barka(?:ya|dan|ya dogru)\b"), ("front", r"\bon(?:e|den|e dogru)\b"))


def _amount(m) -> tuple[float, bool] | None:
    """(metres or square metres, is it an area)"""
    from core import turkish
    if m[2] in ("metrekare", "m2"):
        n = turkish.number(m[1])
        return (n, True) if n else None
    n = turkish.metres(f"{m[1]} {m[2]}")
    return (n, False) if n else None


def _moved(rooms: list[dict], i: int, side: str, step: float) -> list[dict] | None:
    """The rooms with the wall on that side of room i moved outwards by `step` (inwards when negative), all along its straight run; None
    when that wall is an outer one or a room beside it would be turned inside out."""
    a = 0 if side in ("left", "right") else 1
    high = side in ("right", "back")
    rects = [[min(r["rect"][0], r["rect"][2]), min(r["rect"][1], r["rect"][3]), max(r["rect"][0], r["rect"][2]), max(r["rect"][1], r["rect"][3])] for r in rooms]
    line = rects[i][a + 2 if high else a]
    lo, hi = rects[i][1 - a], rects[i][3 - a]
    touched: dict[int, int] = {}                                # room → which of its edges stands on the line
    grown = True
    while grown:
        grown = False
        for k, r in enumerate(rects):
            edge = a + 2 if abs(r[a + 2] - line) < TOL else a if abs(r[a] - line) < TOL else None
            if edge is None or k in touched or min(hi, r[3 - a]) - max(lo, r[1 - a]) < TOL:
                continue
            touched[k], grown = edge, True
            lo, hi = min(lo, r[1 - a]), max(hi, r[3 - a])
    if not any(e != touched[i] for e in touched.values()):
        return None                                            # nobody on the other side: an outer wall
    to = line + (step if high else -step)
    out = copy.deepcopy(rooms)
    for k, edge in touched.items():
        r = list(rects[k])
        r[edge] = round(to, 3)
        if r[a + 2] - r[a] < 0.9:
            return None
        out[k]["rect"] = r
    return out


def _enters(plan: dict, rooms: list[dict]) -> str:
    """The room the entrance opens into."""
    door = plan.get("entrance") or {}
    x0, y0, x1, y1 = _outline(plan)
    side, at = str(door.get("side", "front")), float(door.get("x", 0.0))
    p = {"front": (at, y0 + 0.6), "back": (at, y1 - 0.6), "left": (x0 + 0.6, at), "right": (x1 - 0.6, at)}.get(side, (at, y0 + 0.6))
    return next((str(r["name"]) for r in rooms if min(r["rect"][0], r["rect"][2]) <= p[0] <= max(r["rect"][0], r["rect"][2])
                 and min(r["rect"][1], r["rect"][3]) <= p[1] <= max(r["rect"][1], r["rect"][3])), "")


def _door_in(plan: dict, rooms: list[dict]) -> float | None:
    """Metres the front door has to move so that its whole opening stands before the room it leads into; None when that room is too narrow for it."""
    door = plan.get("entrance") or {}
    room = next((r for r in rooms if str(r.get("name")) == _enters(plan, rooms)), None)
    if room is None:
        return 0.0
    k = 0 if str(door.get("side", "front")) in ("front", "back") else 1
    lo, hi = sorted((float(room["rect"][k]), float(room["rect"][k + 2])))
    half, at = float(door.get("width") or 1.0) / 2 + 0.06, float(door.get("x", 0.0))
    if hi - lo < 2 * half:
        return None
    return round(min(max(at, lo + half), hi - half) - at, 3)


def resize(plan: dict, name: str, amount: float, area: bool, way: str | None = None) -> dict:
    """The room larger (amount > 0) or smaller by exactly that much: one inner wall is moved, the one that disturbs least. ValueError when none can be."""
    from plugins._blender_brain import check_plan
    from plugins.architect import check
    floors = [("0", plan.get("rooms") or []), *(sorted((plan.get("floor_rooms") or {}).items()))]
    level, rooms = next((k, v) for k, v in floors if any(r.get("name") == name for r in v))
    i = next(n for n, r in enumerate(rooms) if r.get("name") == name)
    x0, y0, x1, y1 = (float(v) for v in rooms[i]["rect"])
    was_bad, was_said = set(check_plan(plan)), set(check(plan))
    tried = []
    for side in ("right", "left", "back", "front"):
        if way and side != way:
            continue
        step = amount / (abs(y1 - y0) if side in ("left", "right") else abs(x1 - x0)) if area else amount
        got = _moved(rooms, i, side, step)
        if got is None:
            continue
        new = copy.deepcopy(plan)
        if level == "0":
            new["rooms"] = got
        else:
            new["floor_rooms"][level] = got
        if level == "0" and _enters(new, got) != _enters(plan, rooms):
            continue                                           # the front door would open into another room
        door = _door_in(new, got) if level == "0" and _door_in(plan, rooms) == 0.0 else 0.0
        if door is None:
            continue                                           # ...or stand half in a wall
        if door:
            new["entrance"] = {**new["entrance"], "x": round(float(new["entrance"].get("x", 0.0)) + door, 3)}
        try:
            if [b for b in check_plan(new) if b not in was_bad]:
                continue
            worse = [n for n in check(new) if n not in was_said and not any(n.split(":")[0] == o.split(":")[0] for o in was_said)]
        except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
            continue
        others = [r["name"] for r, o in zip(got, rooms) if r["rect"] != o["rect"] and r["name"] != name]
        tried.append((len(worse), len(others), side, new, others, door))
    if not tried:
        raise ValueError(f"{name} {'büyütülemiyor' if amount > 0 else 'küçültülemiyor'}: {'o yöndeki' if way else 'hiçbir'} iç duvar{'ı' if way else 'ını'} bu kadar oynatınca "
                         "yanındaki oda, merdiven ya da giriş bozuluyor. Daha küçük bir ölçü söyle ya da hangi odadan alacağımı yaz.")
    _w, _n, side, new, others, door = min(tried, key=lambda x: x[:2])
    new["notes"] = [*(plan.get("notes") or []), f"{name}: {TR_SIDE[side]} duvarı {abs(step_of(rooms, new, level, i, side)):.2f} m {'dışa' if amount > 0 else 'içe'} aldım. "
                                                + _others(rooms, new["rooms"] if level == "0" else new["floor_rooms"][level], others)
                    + (f" Giriş kapısı duvara girmesin diye {abs(door) * 100:.0f} cm kaydı." if door else "")]
    return new


def _others(before, after, names) -> str:
    """"Küçülen: Antre. Aynı duvarla büyüyen: Mutfak." — nothing that changed goes unsaid."""
    size = lambda r: abs((r["rect"][2] - r["rect"][0]) * (r["rect"][3] - r["rect"][1]))                  # noqa: E731
    less = [a["name"] for a, b in zip(before, after) if a["name"] in names and size(b) < size(a)]
    more = [n for n in names if n not in less]
    return " ".join(f"{what}: {', '.join(rows)}." for what, rows in (("Küçülen", less), ("Aynı duvarla büyüyen", more)) if rows)


def step_of(rooms, new, level, i, side) -> float:
    k = {"left": 0, "front": 1, "right": 2, "back": 3}[side]
    after = new["rooms"] if level == "0" else new["floor_rooms"][level]
    a, b = rooms[i]["rect"], after[i]["rect"]
    old = [min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3])]
    return float(b[k]) - float(old[k])


# ── the words ────────────────────────────────────────────────────────────────
def wish(text: str, plan: dict) -> dict | None:
    t = _words(text)
    extras = " ".join(_fold(str(e.get("name"))) for e in plan.get("extras") or [] if isinstance(e, dict))
    for key, rx, label in _THINGS:
        if not re.search(rx, t):
            continue
        if re.search(_GONE, t):
            if _left(t, rx, _GONE) or re.search(rx, extras):
                return None                                    # "ön balkonu kaldır", or one the user had drawn specially: a model reads it
            if not plan.get(key):
                raise ValueError(f"Planda {label} yok; hiçbir şeyi değiştirmedim.")
            new = copy.deepcopy(plan)
            new.pop(key)
            if re.search(_LASTING, t):
                new["user_rules"] = list(dict.fromkeys([*(plan.get("user_rules") or []), f"{label} olmasın"]))
            return new
        if key == "pool" and re.search(_ADD, t) and not re.search(rx, extras):
            side = pool_side(text)
            if _left(t, rx, _ADD, *(r for _s, r in _SIDES)) or not side and plan.get("pool"):
                return None
            if side and plan.get("pool") and where_pool(plan) == side:
                raise ValueError(f"Havuz zaten {TR_SIDE[side]} tarafta; hiçbir şeyi değiştirmedim.")
            return put_pool(plan, side or ("back" if str((plan.get("entrance") or {}).get("side", "front")) == "front" else "front"))
    grow, shrink, amount = re.search(_GROW, t), re.search(_SHRINK, t), _AMOUNT.search(t)
    if bool(grow) != bool(shrink) and amount and not plan.get("furniture"):
        named, left = _rooms_said(t[:amount.start()] + " " + t[amount.end():], plan)      # "salonu 1 metre": the 1 is no room's number
        way = [s for s, rx in _WAY if re.search(rx, t)]
        if len(named) != 1 or len(way) > 1 or _left(re.sub("·", " ", left), _GROW, _SHRINK, r"\b(?:daha|kadar|dogru|odasini|odayi|y?[iu]|n[iu])\b", *(rx for _s, rx in _WAY)):
            return None
        got = _amount(amount)
        if got is None:
            return None
        return resize(plan, named[0][1], got[0] if grow else -got[0], got[1], way[0] if way else None)
    return None
