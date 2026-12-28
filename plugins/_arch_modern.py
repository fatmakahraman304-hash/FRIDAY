"""Modern houses FRIDAY composes from words: L, U round a courtyard, an upper floor that stands out, a long gabled house — with a
garage, a covered terrace, a pool where the house opens, and a style that decides roof, facade and glass.

    wishes(text)          → {"form", "style", "garage", …}   what the words ask for
    design(text)          → plan | None                      None: the words ask for nothing this module knows (then _arch_templates does it)
    options(text, n=3)    → [{"title", "why", "plan"}]       different answers to the same brief, to choose from
    unmet(text, plan)     → [str]                            what was asked for and is not in the plan — said, never hidden

Every plan goes through the same checks as a model's (plugins/_blender_brain.check_plan) and has a hall every room opens to.
"""
from __future__ import annotations

import copy
import math
import re

from plugins import _arch_levels as levels
from plugins import _arch_templates as ready
from plugins._arch_layout import Building, area2, union
from plugins._arch_templates import T, _has, _r

STEP = 0.05

STYLES = {
    "modern": {"said": "modern", "words": ("modern", "çağdaş", "cagdas", "contemporary"),
               "roof": {"type": "flat"}, "style": {"facade": "modern"}, "glass": True, "overhang": 0.9, "clad": "wood"},
    "minimal": {"said": "minimal", "words": ("minimal", "minimalist", "sade"),
                "roof": {"type": "flat"}, "style": {"facade": "modern"}, "glass": True, "overhang": 0.0, "clad": None},
    "japandi": {"said": "japandi", "words": ("japandi", "japon", "zen"),
                "roof": {"type": "flat"}, "style": {"facade": "modern", "facade_color": [0.84, 0.81, 0.75]}, "glass": True, "overhang": 1.2, "clad": "wood", "louvers": True, "floor": "wood"},
    "akdeniz": {"said": "Akdeniz / Ege", "words": ("akdeniz", "ege", "bodrum evi", "bodrum tarzı", "bodrum tarzi", "mediterranean", "alaçatı", "alacati"),
                "roof": {"type": "flat"}, "style": {"facade": "modern", "facade_color": [0.93, 0.92, 0.88], "frame_color": [0.10, 0.16, 0.24]}, "glass": False, "overhang": 0.0, "clad": "stone", "pergola": True},
    "brutalist": {"said": "brütalist", "words": ("brütal", "brutal", "brüt beton", "brut beton"),
                  "roof": {"type": "flat"}, "style": {"facade": "concrete", "frames": "dark"}, "glass": True, "overhang": 1.0, "clad": None},
    "iskandinav": {"said": "İskandinav", "words": ("iskandinav", "nordik", "scandinav", "barn", "ahır tarzı"),
                   "roof": {"type": "gable", "pitch": 38, "overhang": 0.25}, "style": {"facade": "wood", "facade_color": [0.05, 0.045, 0.04], "frames": "dark", "roof_color": [0.07, 0.07, 0.075]}, "glass": True, "overhang": 0.0, "clad": None},
    "endustriyel": {"said": "endüstriyel", "words": ("endüstriyel", "endustriyel", "industrial", "loft"),
                    "roof": {"type": "shed", "pitch": 8, "overhang": 0.4}, "style": {"facade": "brick", "frames": "dark"}, "glass": True, "overhang": 0.0, "clad": None},
    "dag": {"said": "dağ evi", "words": ("dağ evi", "dag evi", "şale", "chalet", "kütük"),
            "roof": {"type": "gable", "pitch": 40, "overhang": 0.8}, "style": {"facade": "wood", "facade_color": [0.36, 0.21, 0.11], "frames": "dark", "roof_color": [0.12, 0.11, 0.11]}, "glass": False, "overhang": 0.0, "clad": "stone0"},
}
FORMS = {"L": "L plan", "U": "avlulu U plan", "konsol": "konsollu iki blok", "kompakt": "kompakt blok"}

# rooms that can be asked for by name, and what they are called on the sheet
ROOMS = (("spor", "Spor odası"), ("fitness", "Spor odası"), ("sinema", "Sinema odası"), ("kütüphane", "Kütüphane"), ("kutuphane", "Kütüphane"), ("hobi", "Hobi odası"), ("oyun oda", "Oyun odası"),
         ("misafir oda", "Misafir odası"), ("çalışma oda", "Çalışma odası"), ("calisma oda", "Çalışma odası"), ("ev ofis", "Çalışma odası"), ("home ofis", "Çalışma odası"), ("müzik oda", "Müzik odası"), ("atölye", "Atölye"),
         ("atolye", "Atölye"), ("sauna", "Sauna"), ("hamam", "Hamam"), ("kış bahçesi", "Kış bahçesi"), ("kis bahcesi", "Kış bahçesi"), ("bakıcı", "Bakıcı odası"))


def wishes(text: str) -> dict:
    t = ready._small(text)
    style = next((k for k, s in STYLES.items() if k != "modern" and _has(t, *s["words"])), None) or ("modern" if _has(t, *STYLES["modern"]["words"]) else None)
    form = "U" if re.search(r"\bu\s*(?:şeklinde|seklinde|plan|tip|form|biçim|bicim|villa|ev\b)|avlu|courtyard", t) else \
        "L" if re.search(r"\bl\s*(?:şeklinde|seklinde|plan|tip|form|biçim|bicim|villa|ev\b)", t) else \
        "konsol" if re.search(r"konsol|cantilever|üst kat\w* (?:taş|öne|dışarı)", t) else None
    cars = 0
    if re.search(r"garaj", t) and not re.search(r"garaj\w*\s*(?:olmasın|olmasin|istemiyorum|yok)", t):
        cars = 2 if re.search(r"(?:iki|2|çift|cift)\s*(?:arabal|araçl|aracl|araba|araç|arac)", t) else 1
    count = re.search(r"(\d+)\s*(?:adet |tane |kw )?(?:güneş|gunes|solar|fotovolt)", t)
    return {"form": form, "style": style, "garage": cars, "carport": _has(t, "sundurma") and _has(t, "araç", "arac", "araba", "otopark"),
            "pergola": _has(t, "pergola", "kamelya", "veranda", "üstü kapalı teras"), "pool": _has(t, "havuz", "pool"),
            "chimney": _has(t, "şömine", "somine", "baca", "soba"), "solar": (int(count[1]) if count else 10) if _has(t, "güneş paneli", "gunes paneli", "güneş enerji", "gunes enerji", "solar", "fotovolt") else 0,
            "skylight": _has(t, "ışıklık", "isiklik", "çatı pencere", "cati pencere", "skylight", "tepe pencere"), "wall": _has(t, "bahçe duvar", "bahce duvar", "çevre duvar", "cevre duvar"),
            "garden": _has(t, "bahçe", "bahce", "ağaç", "agac", "peyzaj", "garden"), "shed": bool(re.search(r"tek (?:eğim|egim|yöne|yone)", t)),
            "rooms": _rooms_said(t), **levels.wanted(text)}


def _rooms_said(t):
    """The rooms named for the house itself; what is wanted in the basement is counted there."""
    under = levels.wanted(t)["basement_rooms"]
    return [n for n in dict.fromkeys(name for w, name in ROOMS if w in t) if n not in under]


# ── masses and rooms ─────────────────────────────────────────────────────────
def _grid(v):
    return round(round(v / STEP) * STEP, 2)


def _whole(plan, groups):
    """Rooms on whole 5 cm steps, the outline drawn 25 cm round each group of them, everything about the origin."""
    foot = union([[(x0 - T, y0 - T), (x1 + T, y0 - T), (x1 + T, y1 + T), (x0 - T, y1 + T)] for x0, y0, x1, y1 in groups])
    xs, ys = [p[0] for p in foot], [p[1] for p in foot]
    dx, dy = -(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2
    plan["footprint"] = [[round(x + dx, 3), round(y + dy, 3)] for x, y in foot]
    plan["width"], plan["depth"] = round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)
    for r in plan["rooms"]:
        r["rect"] = [round(v + (dx, dy)[i % 2], 3) for i, v in enumerate(r["rect"])]
    return dx, dy


def _long_house(beds, cars, court, slot, sx=1.0, sy=1.0, cellar=False):
    """One floor. The living side along the road, the bedrooms in a wing behind it with their corridor on the garden; with `court` a third
    wing closes the garden to a courtyard. Everything opens to the hall and its corridor."""
    X, Y = (lambda v: _grid(v * sx)), (lambda v: _grid(v * sy))
    sal, kit, hall, cor = X(7.0 if court else 6.4), X(3.8 if court else 3.6), 3.05 if cellar else 1.8, 1.4
    d = max(6.8 if cellar else 5.6, Y(6.8))
    a, b = sal, sal + kit
    side = max(3.6, X(4.1))
    end = b + hall + side
    wide = max(side, 5.8) if cars == 2 else side
    rooms = [_r("Salon", 0, 0, a, d), _r("Mutfak", a, 0, b, d), _r("Antre", b, 0, b + hall, d)]
    wc = 1.6
    deep = d - wc
    inside_wing = beds - (0 if cars or slot else 1)
    if cars:
        rooms += [_r("Garaj", b + hall, 0, b + hall + wide, deep), _r("WC", b + hall, deep, end, d)]
        if wide > side + 0.01:
            rooms.append(_r("Depo", end, deep, b + hall + wide, d))
    else:
        rooms += [_r(slot or f"Yatak odası {beds}", b + hall, 0, end, deep), _r("WC", b + hall, deep, end, d)]
    y, k = d, 1
    x = b + cor
    bath, ens, bed, own = max(2.0, Y(2.3)), max(1.9, Y(2.1)), max(3.0, Y(3.5)), max(3.6, Y(4.2))
    rooms.append(_r("Banyo", x, y, end, y + bath))
    y += bath
    for k in range(1, max(1, inside_wing)):
        rooms.append(_r(f"Yatak odası {k}" if inside_wing > 2 or not (cars or slot) else "Yatak odası", x, y, end, y + bed))
        y += bed
    rooms.append(_r("Ebeveyn banyosu", x, y, end, y + ens))
    rooms.append(_r("Koridor", b, d, x, y + ens))
    y += ens
    rooms.append(_r("Ebeveyn yatak odası", b, y, end, y + own))
    y += own
    groups = [(0, 0, b + hall + wide, d), (b, d - 0.5, end, y)]
    open_x = (0.0, b)
    if court:
        w = max(4.0, X(4.4))
        far = d + max(4.0, min(y - d, Y(5.4)))
        rooms.append(_r("Yemek odası", 0, d, w, far))
        groups.append((0, d - 0.5, w, far))
        open_x = (w, b)
    plan = {"floors": 1, "floor_height": 3.0, "door_rule": 2, "rooms": rooms}
    dx, dy = _whole(plan, groups)
    if cellar:                                                     # down along the kitchen's wall; one arrives in the middle of the hall
        plan["stairs"] = {"rect": [round(b + 0.08 + dx, 3), round(0.9 + dy, 3), round(b + 1.2 + dx, 3), round(5.15 + dy, 3)]}
    plan["entrance"] = {"side": "front", "x": _grid(b + (2.15 if cellar else hall / 2) + dx), "width": 1.2, "height": 2.4, "canopy": True}
    yard = (open_x[0] + dx + (T if court else 0), d + T + dy, open_x[1] + dx - T, y + dy)
    plan["openings"] = [{"room": "Salon", "side": "back" if not court else "front", "width": _fit(sal, 4.6), "height": 2.4, "kind": "door"}]
    if court:
        plan["openings"].append({"side": "back", "at": _grid((w + a) / 2 + dx + 0.1), "width": _fit(a - w - 0.3, 2.6), "height": 2.4, "kind": "door"})
        plan["openings"].append({"room": "Yemek odası", "side": "right", "width": _fit(far - d, 3.6), "height": 2.4, "kind": "door"})
    if cars != 2:
        plan["openings"].append({"room": "WC", "side": "right", "width": 0.6, "height": 0.6, "sill": 1.7})
    if cars:
        plan["openings"].append({"room": "Garaj", "side": "front", "width": 5.0 if cars == 2 else 2.8, "height": 2.2, "kind": "garage"})
    return plan, yard, "back"


def _fit(room, want):
    return _grid(min(want, room - 1.1))


def _tall_house(W, D, floors, beds, cars, form):
    """Two floors or more round a stair hall; the living room of an L runs out into the garden, a U has a dining wing too, and the
    upper floor of a `konsol` house stands out over the entrance."""
    plan = ready.compose(W, D, floors, beds, "ev")
    x0, y0, x1, y1 = -W / 2 + T, -D / 2 + T, W / 2 - T, D / 2 - T
    main = [round(v, 3) for v in (x0, y0, x1, y1)]
    groups = [tuple(main)]
    rooms = {r["name"]: r for r in plan["rooms"]}
    salon, kitchen = rooms.get("Salon"), rooms.get("Mutfak")
    out, plan["openings"] = 3.8, []
    upper = [[-W / 2, -D / 2], [W / 2, -D / 2], [W / 2, D / 2], [-W / 2, D / 2]]
    if form in ("L", "U") and salon:
        a = salon["rect"][2]
        salon["rect"][1] = _grid(y0 - out)
        groups.append((x0, y0 - out, a, y0 + 0.5))
        plan["openings"].append({"room": "Salon", "side": "front", "width": _fit(a - x0, 4.4), "height": 2.4, "kind": "door"})
    if form == "U" and kitchen:
        k0 = kitchen["rect"][0]
        plan["rooms"].append(_r("Yemek odası", k0, y0 - out, x1, y0))
        groups.append((k0, y0 - out, x1, y0 + 0.5))
        plan["openings"].append({"room": "Yemek odası", "side": "front", "width": _fit(x1 - k0, 3.0), "height": 2.4, "kind": "door"})
    if form == "konsol":
        over = 1.5
        for rs in plan["floor_rooms"].values():
            for r in rs:
                if abs(r["rect"][1] - y0) < 0.02:
                    r["rect"][1] = _grid(y0 - over)
        upper = [[-W / 2, -D / 2 - over], [W / 2, -D / 2 - over], [W / 2, D / 2], [-W / 2, D / 2]]
    if cars:
        g = 5.8 if cars == 2 else 3.7
        plan["rooms"].append(_r("Garaj", x1, y0, x1 + g, y0 + 6.0))
        groups.append((x1 - 0.5, y0, x1 + g, y0 + 6.0))
        plan["openings"].append({"room": "Garaj", "side": "front", "width": 5.0 if cars == 2 else 2.8, "height": 2.2, "kind": "garage"})
    if len(groups) > 1 or form == "konsol":
        foot = union([[(p[0] - T, p[1] - T), (p[2] + T, p[1] - T), (p[2] + T, p[3] + T), (p[0] - T, p[3] + T)] for p in groups])
        plan["footprint"] = [[round(x, 3), round(y, 3)] for x, y in foot]
        if floors > 1:
            plan["floor_footprints"] = {"1": upper}
    if not any(o["room"] == "Salon" for o in plan["openings"]) and salon and W >= 9.6:                # a small house has its door in that wall
        plan["openings"].append({"room": "Salon", "side": "front", "width": _fit(salon["rect"][2] - salon["rect"][0], 4.4), "height": 2.4, "kind": "door"})
    low = min(p[1] for p in plan.get("footprint") or upper)
    return plan, (x0, low - 11.0, x1, low), "front"


# ── the style ────────────────────────────────────────────────────────────────
def dress(plan, key, wish):
    s = STYLES[key]
    n = plan["floors"]
    plan["roof"] = copy.deepcopy(s["roof"])
    if wish.get("shed"):
        plan["roof"] = {"type": "shed", "pitch": 10, "overhang": 0.6}
    plan["style"] = copy.deepcopy(s["style"])
    m = {}
    if s["glass"]:
        m["glazing"] = "full"
        plan["windows"] = {"sides": ["front", "back", "left", "right"]}
    else:
        plan["windows"] = {"width": 1.4, "height": 1.6, "sill": 0.8, "spacing": 3.0, "sides": ["front", "back", "left", "right"]}
    if s["overhang"] and plan["roof"]["type"] == "flat":
        m["overhang"] = s["overhang"]
        m["overhang_sides"] = ["front", "back"] if n > 1 else ["front", "back", "left", "right"]
    top = n - 1
    if s["clad"] == "wood":
        m["cladding"] = [{"material": "wood", "floors": [top], "sides": ["front", "back", "left", "right"] if n > 1 else ["front"]}]
    elif s["clad"] in ("stone", "stone0"):
        m["cladding"] = [{"material": "stone", "floors": [0], "sides": ["front", "left"] if s["clad"] == "stone" else ["front", "back", "left", "right"]}]
    if n > 1 and key in ("modern", "japandi") and "floor_footprints" in plan:
        m["frames"], m["frame_floors"] = ["front"], [top]
    if s.get("louvers"):
        m["louvers"] = [{"sides": ["front"], "floors": [top], "span": [0.05, 0.3], "spacing": 0.14}]
    if s.get("floor"):
        m["floor"] = s["floor"]
    if n > 1 and "floor_footprints" in plan:
        plan["terrace_rail"] = "glass"
    if m:
        plan["modern"] = m
    if not s["glass"]:
        for o in plan.get("openings") or []:
            if o.get("kind") == "door":
                o["width"] = min(o["width"], 3.0)
    plan["house_style"] = s["said"]
    return plan


# ── around it ────────────────────────────────────────────────────────────────
def _around(plan, yard, side, key, w):
    x0, y0, x1, y1 = yard
    s = STYLES[key]
    want_pergola = w["pergola"] or bool(s.get("pergola"))
    deep = 0.0
    if want_pergola:
        r = next((r["rect"] for r in plan["rooms"] if r["name"] == "Salon"), None)
        deep = 3.2
        if side == "back":
            p = [max(x0, r[0]), y0, min(x1, max(x0, r[0]) + 5.5), y0 + deep]
        else:
            p = [r[0], r[1] - T - deep, min(r[2], r[0] + 5.5), r[1] - T]
        plan["pergola"] = {"rect": [_grid(v) for v in p], "height": 2.6, "material": "wood"}
    if w["pool"]:
        if x1 - x0 < 7.4:                                          # a narrow courtyard: the pool runs along it
            y = y0 + max(deep + 1.0, 2.4)
            plan["pool"] = {"rect": [_grid(x0 + 1.2), _grid(y), _grid(x1 - 1.2), _grid(y + 6.5)], "depth": 1.4, "loungers": 0, "deck": 0.9}
        long_ = min(9.0, max(5.0, x1 - x0 - 2.4))
        cx = (x0 + x1) / 2
        gap = max(deep + 1.0, 2.4)
        py = (y0 + gap, y0 + gap + 3.6) if side == "back" else (y1 - gap - 4.0, y1 - gap)
        if x1 - x0 >= 7.4:
            plan["pool"] = {"rect": [_grid(cx - long_ / 2), _grid(py[0]), _grid(cx + long_ / 2), _grid(py[1])], "depth": 1.4, "loungers": 2, "deck": 1.0}
            if side == "back":
                plan["pool"]["loungers_side"] = "back"
    if w["garden"]:
        b = Building(plan)
        plan["landscape"] = {"tree": "round", "path": True, "trees": [[_grid(b.x0 - 3.5), _grid(b.y0 - 2), 6.5], [_grid(b.x1 + 3.5), _grid(b.y0 - 3), 7], [_grid(b.x0 - 4), _grid(b.y1 + 2), 6]]}
    if w["carport"]:
        b = Building(plan)
        plan["carport"] = {"rect": [_grid(b.x1 + 0.0), _grid(b.y0), _grid(b.x1 + 3.4), _grid(b.y0 + 5.4)]}
        edge = max(x for x, y in b.polys[0] if y <= b.y0 + 5.4 + 1e-6)
        plan["carport"]["rect"][0], plan["carport"]["rect"][2] = _grid(edge), _grid(edge + 3.4)
    if w["wall"]:
        b = Building(plan)
        gx0, gy0, gx1, gy1 = (_grid(v) for v in (b.x0 - 5, b.y0 - (5 if side == "back" else 13), b.x1 + 5, b.y1 + (10 if side == "back" else 4)))
        at = float(plan["entrance"]["x"])
        plan["garden_wall"] = {"path": [[gx0, gy0], [gx1, gy0], [gx1, gy1], [gx0, gy1], [gx0, gy0]], "height": 1.2, "gate": [_grid(at - 1.6), gy0 - 0.5, _grid(at + 1.6), gy0 + 0.5]}
    if w["chimney"]:
        r = next((r["rect"] for r in plan["rooms"] if r["name"] == "Salon"), None)
        if r:
            top = Building(plan)
            at = (r[0] + 0.45, (r[1] + r[3]) / 2)
            from plugins._arch_layout import inset, inside
            if not inside(inset(top.polys[-1], 0.35), at):              # the living room runs out under a terrace: the flue goes up inside the house
                poly = top.polys[-1]
                at = (min(p[0] for p in poly) + 0.7, max(min(p[1] for p in poly) + 0.7, min(at[1], max(p[1] for p in poly) - 0.7)))
            plan["chimney"] = {"at": [_grid(at[0]), _grid(at[1])], "size": [0.6, 0.6], "above": 0.8, "material": "stone" if key in ("dag", "akdeniz") else "plaster"}
    if w["skylight"] and plan["roof"]["type"] == "flat":
        rs = plan["rooms"] if plan["floors"] == 1 else plan["floor_rooms"][str(plan["floors"] - 1)]
        r = next((r["rect"] for r in rs if r["name"] in ("Koridor", "Hol")), rs[0]["rect"])
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        hx, hy = min(1.0, (r[2] - r[0]) / 2 - 0.15), min(1.0, (r[3] - r[1]) / 2 - 0.15)
        plan["skylights"] = {"rect": [_grid(cx - hx), _grid(cy - hy), _grid(cx + hx), _grid(cy + hy)]}
    if w["solar"]:
        from plugins import _arch_parts as pt
        plan["solar"] = {"count": w["solar"]}
        plan["solar"]["count"] = max(1, min(w["solar"], len(pt._solar(Building(plan), {"count": w["solar"]}))))


def _area(text):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m2|m²|metre\s*kare)", ready._small(text))
    v = float(m[1].replace(",", ".")) if m else None
    return v if v and v >= 45 else None


def _taken(text):
    """An explicit "14 x 10" (not an area)."""
    got = ready.size_in(text)
    return got if got and re.search(r"\d\s*(?:m|mt|metre\w*)?\s*(?:[x×*]|['’]?\s*[ey]?[ea]\b)\s*\d", text, re.I) else None


def build(text, form, key, w=None) -> dict:
    """One plan of this form in this style for these words."""
    w = dict(w or wishes(text))
    beds = ready.beds_in(text) or 3
    said, area, size = ready.floors_in(text), _area(text), _taken(text)
    floors = max(1, min(4, said or (2 if form == "konsol" else 1 if form in ("L", "U", None) and (form or w["garage"]) else 2 if beds > 3 or w["garage"] else 1)))
    if form == "konsol" and floors < 2:
        form = "kompakt"
    short = []
    if floors == 1 and (w["lift"] or w["gallery"]) and not said and not w["basement"]:
        floors = 2                                                 # neither has a place in a house of one floor
    grown = levels.SHAFT_W if w["lift"] and floors > 1 else 0.0     # the lift's strip is let in afterwards
    if floors == 1 and w["basement"]:
        form = form if form in ("L", "U") else "L"
    if floors == 1 and (form in ("L", "U") or w["garage"]):
        slot = next(iter(w["rooms"]), None)
        n = max(2, min(5, beds))
        plan, yard, side = _long_house(n, w["garage"], form == "U", slot if not w["garage"] else None, cellar=w["basement"])
        now = abs(area2(plan["footprint"])) / 2
        sx = sy = math.sqrt(area / now) if area else 1.0
        if size:
            sx, sy = size[0] / plan["width"], size[1] / plan["depth"]
        if abs(sx - 1) > 0.01 or abs(sy - 1) > 0.01:
            for _ in range(4):                                         # halls and baths do not shrink with the rest: come nearer step by step
                plan, yard, side = _long_house(n, w["garage"], form == "U", slot if not w["garage"] else None, min(1.7, max(0.72, sx)), min(1.7, max(0.8, sy)), cellar=w["basement"])
                if size:
                    sx, sy = sx * size[0] / plan["width"], sy * size[1] / plan["depth"]
                else:
                    f = math.sqrt(area / (abs(area2(plan["footprint"])) / 2))
                    sx, sy = sx * f, sy * f
            now = abs(area2(plan["footprint"])) / 2
            if size and (abs(plan["width"] - size[0]) > 0.3 or abs(plan["depth"] - size[1]) > 0.3):
                short.append(f"{size[0]:g}×{size[1]:g} m bu forma ve oda sayısına uymadı, plan {plan['width']:g}×{plan['depth']:g} m oldu")
            elif area and abs(now / area - 1) > 0.07:
                short.append(f"{area:g} m² bu forma ve oda sayısına uymadı, taban {now:.0f} m² oldu")
        if w["rooms"] and not w["garage"]:
            w["rooms"] = w["rooms"][1:]
        form = "U" if form == "U" else "L"
    else:
        per = area / (floors if re.search(r"toplam", text, re.I) or not said else 1) if area else None          # "180 m² ev" is the whole house
        W, D = size or ((max(11.0, round(math.sqrt(per * 1.35) * 2) / 2), max(9.0, round(math.sqrt(per / 1.35) * 2) / 2)) if per else (13.0, 10.0) if floors > 1 else (min(18.0, 9.0 + 1.7 * beds), 10.5))
        if size and W - grown >= 9.6:
            W = round(W - grown, 2)
        if w["gallery"] and not size and floors > 1:                # the room it takes away is made up for
            W = max(W, 13.0)
        if floors > 1 and (W < 9.6 or D < 8):
            form = "kompakt"
        form = form if form and floors > 1 else "kompakt"
        plan, yard, side = _tall_house(W, D, floors, beds, w["garage"], form)
        if size is None and per and abs(W * D / per - 1) > 0.1:
            short.append(f"{per:g} m² taban bu programa dar geldi, {W:g}×{D:g} m kullandım")
    free = [r for r in plan["rooms"] if r["name"] in ("Çalışma odası", "Misafir odası", "Çamaşır odası", "Depo")]
    for name in list(w["rooms"]):
        have = [r["name"] for rs in [plan["rooms"], *(plan.get("floor_rooms") or {}).values()] for r in rs]
        if name in have:
            w["rooms"].remove(name)
            continue
        slot = next((r for r in free if r["name"] != name and r["name"] not in w["rooms"]), None)
        if slot:
            slot["name"] = name
            free.remove(slot)
            w["rooms"].remove(name)
    plan, more = _levels(plan, w)
    short += more
    if grown and plan["width"] and not more:
        yard = (yard[0] - grown / 2, yard[1], yard[2] + grown / 2, yard[3])
    if said and said > floors:
        short.append(f"{said} kat bu ev düzenine göre değil, {floors} kat kuruldu")
    dress(plan, key, w)
    if _has(text, "beşik", "besik", "kırma", "kirma", "kiremit") and not w["shed"]:       # the roof said in words comes before the style's
        plan["roof"] = {"type": "hip" if _has(text, "kırma", "kirma") else "gable", "pitch": 30, "overhang": 0.6}
        (plan.get("modern") or {}).pop("overhang_sides", None)
        (plan.get("modern") or {}).pop("overhang", None)
    _around(plan, yard, side, key, w)
    if side == "back":
        plan["render"] = {"view": "aerial", "yaw": -140, "pitch": 20, "sun": -165}
    plan.update(name=f"{STYLES[key]['said'][:1].upper().replace('i', 'İ')}{STYLES[key]['said'][1:]} {'villa' if _has(text, 'villa') or floors > 1 else 'ev'}", form=form, window_rule=2, furnish=2, brief=str(text)[:300], fallback=True)
    if short:
        plan["unmet"] = [*(plan.get("unmet") or []), *short]
    return plan


def _levels(plan, w):
    """(the plan with the gallery, the lift and the basement the words ask for, what found no place)."""
    short = []
    for key, make, name in (("gallery", levels.gallery, "galeri boşluğu"), ("lift", levels.lift, "asansör"), ("basement", lambda p: levels.basement(p, w["basement_rooms"]), "bodrum kat")):
        if w.get(key):
            made = make(plan)
            plan, short = (made, short) if made else (plan, [*short, f"{name} için ikinci kat gerekir, yerleşmedi" if key != "basement" and int(plan.get("floors", 1)) < 2 else f"{name} bu plana yerleşmedi"])
    return plan, short


def design(text: str) -> dict | None:
    w = wishes(text)
    if _has(text, "apartman", "apartment", "daire", "blok", "ofis", "büro", "buro", "dükkan", "dukkan", "mağaza", "kafe", "cafe", "restoran"):
        return None
    more = w["form"] or w["garage"] or w["style"] not in (None, "modern") or any(w[k] for k in ("pergola", "chimney", "solar", "skylight", "wall", "carport", "shed", "rooms", "basement", "lift", "gallery"))
    if not more:
        return None
    plan = build(text, w["form"], w["style"] or "modern", w)
    return plan


def why(plan) -> str:
    """What the plan's form is good and bad at."""
    return (WHY_TALL if plan.get("floors", 1) > 1 else {}).get(plan.get("form")) or WHY.get(plan.get("form"), "")


WHY_TALL = {"L": "Salon zeminde bahçeye uzanır, üstü yatak katının terası olur; L'nin içi korunaklı bir dış mekân verir.",
            "U": "Salon ve yemek odası öne iki kol uzatır, aralarında korunaklı bir giriş avlusu kalır; üstleri teras olur."}
WHY = {"L": "Salon ve yatak kanadı iki kola ayrılır; ikisi de bahçeye bakar, mahremiyet doğal olarak kurulur.",
       "U": "Üç kol bir avluyu sarar: komşudan ve rüzgârdan korunan bir açık yaşama alanı, bütün ana mekânlar ona açılır.",
       "konsol": "Üst kat öne konsol çıkar; girişi gölgeler, küçük tabanda daha çok alan verir. Konsol statikte pahalıdır.",
       "kompakt": "Tek blok: en az dış duvar, en kısa sirkülasyon, en ucuz ve ısıtması en kolay çözüm."}


def options(text: str, n: int = 3) -> list[dict]:
    """Different forms for one brief, each a whole plan. A form the user named comes first."""
    from plugins import _blender_brain as brain
    w = wishes(text)
    said = ready.floors_in(text)
    forms = ["L", "U", "kompakt"] if said == 1 else ["konsol", "L", "kompakt", "U"] if said else ["L", "konsol", "U", "kompakt"]
    if w["form"]:
        forms.remove(w["form"]) if w["form"] in forms else None
        forms.insert(0, w["form"])
    styles = [w["style"]] * 9 if w["style"] and w["style"] != "modern" else ["modern", "japandi", "minimal", "akdeniz"]
    out = []
    styles = iter(styles)
    for form in forms:
        key = next(styles, "modern")
        try:
            plan = build(text, form, key)
            bad = brain.check_plan(plan)
        except Exception as exc:
            print(f"[Mimari] {form} seçeneği kurulamadı: {type(exc).__name__}: {exc}")
            continue
        if any(o["plan"]["form"] == plan["form"] for o in out):
            continue
        if bad:
            print(f"[Mimari] {form} seçeneği tutmadı: {bad[:2]}")
            continue
        out.append({"title": f"{FORMS[plan['form']]}, {STYLES[key]['said']}", "why": why(plan), "plan": plan})
        if len(out) >= n:
            break
    return out


# ── one part added, changed or taken away by the words ───────────────────────
_ADD = r"\b(?:ekle|koy|yap|olsun|istiyorum|yerlestir|gelsin|kur|cevir|degistir|kapla)\w*"
_GONE = r"\b(?:kaldir|sil|cikar|iptal|olmasin|istemiyorum)\w*"
_FILL = (r"\b(?:bir|bi|tane|adet|lutfen|friday|eve|evin|villaya|villanin|binaya|binanin|catiya|catinin|catida|catiyi|cati|onune|one|on|salonun|salon|bahceye|bahce|terasa|teraslarin|terasin|teras|ustune|uzerine|de|da|ve|"
         r"simdi|sonra|biraz|bana|hadi|tamam|yeni|buyuk|kucuk|guzel|modern|dis|butun|tum|cephe|cepheyi|cepheler|cepheleri|cephesi|cepheye|tipi|turu|sekli|bunu|onu|ev|etrafina|cevresine|cevre)\b|\b\d+\b")
_PARTS = (("solar", r"(?:gunes|solar|fotovoltaik) ?(?:panel|enerji)\w*|solar\w*"), ("pergola", r"(?:ahsap |metal )?(?:pergola|kamelya|veranda)\w*"), ("carport", r"(?:arac |araba )?sundurma\w*"),
          ("lift", r"asansor\w*"), ("gallery", r"galeri bosluk?g?u?\w*|asma kat\w*"), ("basement", r"bodrum kat\w*|bodrum\w*"),
          ("chimney", r"(?:somine |tas )?baca\w*|somine\w*"), ("skylights", r"(?:cati )?isiklik\w*|tepe pencere\w*"), ("garden_wall", r"(?:bahce|cevre) duvar\w*"))
_ROOFS = (("shed", r"tek (?:egim\w*|yone egim\w*)"), ("flat", r"\b(?:duz|teras)\b"), ("hip", r"\bkirma\b"), ("gable", r"\bbesik\b"))
_FACADES = ((r"\bahsap\b", {"material": "wood"}), (r"\b(?:dogal )?tas\b|traverten", {"material": "stone"}), (r"\bantrasit\b|kompozit\w*|\bkoyu panel\w*", {"material": "dark"}))


def part_wish(text: str, plan: dict) -> dict | None:
    """The plan with the one thing the words speak of ("10 güneş paneli koy", "pergolayı kaldır", "çatıyı tek eğimli yap", "teras korkuluğu cam olsun",
    "üst katı ahşap kapla"), by arithmetic; None when the words say anything more than that — then a model reads them."""
    from core.action_risk import fold
    t = " ".join(re.sub(r"[^\w ]", " ", fold(text)).split())
    gone, add = re.search(_GONE, t), re.search(_ADD, t)
    if not gone and not add:
        return None

    def rest(*used):
        left = t
        for rx in (*used, _GONE, _ADD, _FILL):
            left = re.sub(rx, " ", left)
        return left.split()
    new = copy.deepcopy(plan)
    if re.search(r"\bcam korkuluk\w*|korkulu\w+ cam\b", t) and not gone and not rest(r"\bcam\b", r"korkulu\w*"):
        new["terrace_rail"] = "glass"
        return new if new != plan else None
    for key, rx in _PARTS:
        if not re.search(rx, t) or rest(rx):
            continue
        if key in ("lift", "gallery", "basement") and not gone:
            made = {"lift": levels.lift, "gallery": levels.gallery, "basement": levels.basement}[key](new)
            if made is None or pt_problems(made):
                return None
            return made
        if gone:
            return new if new.pop(key, None) is not None else None
        if key in plan and key != "solar":
            return None
        try:
            made = _placed(new, key, t)
        except (KeyError, ValueError, IndexError, StopIteration):
            return None
        return made
    if "cati" in t:
        for kind, rx in _ROOFS:
            if re.search(rx, t) and not gone and not rest(rx):
                new["roof"] = {"type": kind, **({} if kind == "flat" else {"pitch": 10 if kind == "shed" else 30, "overhang": 0.5})}
                return new if new["roof"] != plan.get("roof") else None
    for rx, spec in _FACADES:
        if re.search(r"\bkapla", t) and re.search(rx, t) and not gone and not rest(rx, r"\b(?:zemin|ust|alt|birinci|ikinci) kat\w*", r"\b(?:zemin|ust)\b"):
            m = new.setdefault("modern", {})
            floors = [0] if re.search(r"zemin|alt kat", t) else [int(plan.get("floors") or 1) - 1] if re.search(r"ust kat|en ust", t) else [1] if "birinci kat" in t else [2] if "ikinci kat" in t else list(range(int(plan.get("floors") or 1)))
            old = m.get("cladding") or []
            m["cladding"] = [c for c in ([old] if isinstance(old, dict) else old) if c.get("floors") != floors] + [dict(spec, floors=floors, sides=["front", "back", "left", "right"])]
            return new
    return None


def pt_problems(plan):
    """What the engine finds wrong with a plan changed by arithmetic; its own remarks about rooms that lost their door too."""
    from plugins import _blender_brain as brain
    return brain.check_plan(plan) + [n for n in Building(plan).door_notes if "kapısız" in n or "ulaşılamıyor" in n]


def _placed(plan, key, t):
    """The part where it belongs by itself: a pergola before the living room, a chimney by its wall, panels on the sunny slope."""
    from plugins import _arch_parts as pt
    b = Building(plan)
    n = re.search(r"\b(\d+)\b", t)
    if key == "solar":
        want = int(n[1]) if n else 10
        got = len(pt._solar(b, {"count": want}))
        if not got:
            return None
        plan["solar"] = {"count": got}
        if got < want:
            plan["notes"] = [*(plan.get("notes") or []), f"Çatıya {want} panelden {got} tanesi sığdı."]
        return plan
    if key == "garden_wall":
        at = float((plan.get("entrance") or {}).get("x", 0.0))
        x0, y0, x1, y1 = _grid(b.x0 - 5), _grid(b.y0 - 5), _grid(b.x1 + 5), _grid(b.y1 + 5)
        if b.site:                                                 # on the parcel's own line
            ring = [[round(x, 3), round(y, 3)] for x, y in b.site["boundary"]]
            plan["garden_wall"] = {"path": [*ring, ring[0]], "height": 1.2, "gate": [_grid(at - 2), min(p[1] for p in ring) - 0.6, _grid(at + 2), min(p[1] for p in ring) + 0.6]}
        else:
            pool = plan.get("pool") or {}
            if pool.get("rect"):
                q = pt._rect(pool["rect"])
                x0, y0, x1, y1 = min(x0, q[0] - 3), min(y0, q[1] - 3), max(x1, q[2] + 3), max(y1, q[3] + 3)
            plan["garden_wall"] = {"path": [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], "height": 1.2, "gate": [_grid(at - 1.6), y0 - 0.5, _grid(at + 1.6), y0 + 0.5]}
        return plan
    if key == "carport":
        edge = max(x for x, y in b.polys[0] if y <= b.y0 + 5.4 + 1e-6)
        plan["carport"] = {"rect": [_grid(edge), _grid(b.y0), _grid(edge + 3.4), _grid(b.y0 + 5.4)]}
        return plan
    rooms = plan.get("rooms") or []
    living = next(r["rect"] for r in rooms if re.search(r"salon|oturma|yaşam|living", ready._small(r.get("name"))))
    living = [min(living[0], living[2]), min(living[1], living[3]), max(living[0], living[2]), max(living[1], living[3])]
    if key == "pergola":
        for side in (("front", "back", "left", "right") if re.search(r"\bon(?:e|une|u)\b", t) else ("back", "front", "left", "right")):
            w = min(5.5, living[2] - living[0])
            x, y = living[0], living[1]
            r = {"back": [x, living[3] + b.t, x + w, living[3] + b.t + 3.2], "front": [x, y - b.t - 3.2, x + w, y - b.t],
                 "left": [x - b.t - 3.2, y, x - b.t, min(living[3], y + 5)], "right": [living[2] + b.t, y, living[2] + b.t + 3.2, min(living[3], y + 5)]}[side]
            trial = dict(plan, pergola={"rect": [round(v, 3) for v in r], "height": 2.6, "material": "metal" if "metal" in t else "wood"})
            door = next((w_.point(o.u, 0.0) for w_ in b.levels[0].walls for o in w_.openings if o.kind == "entrance"), None)
            blocked = door and r[0] - 0.5 < door[0] < r[2] + 0.5 and r[1] - 0.6 < door[1] < r[3] + 0.6
            if not pt.problems(Building(trial)) and not blocked and not (plan.get("pool") and _over(r, pt._rect(plan["pool"]["rect"]))):
                where = {"back": "arkasına", "front": "önüne", "left": "sol yanına", "right": "sağ yanına"}[side]
                trial["notes"] = [*(plan.get("notes") or []), f"Pergola salonun {where} kondu" + ("; ön tarafta giriş ya da havuz var." if re.search(r"\bon(?:e|une|u)\b", t) and side != "front" else ".")]
                return trial
        return None
    if key == "chimney":
        plan["chimney"] = {"at": [_grid(living[0] + 0.45), _grid((living[1] + living[3]) / 2)], "size": [0.6, 0.6], "above": 0.8, **({"material": "stone"} if "tas" in t.split() else {})}
        return plan if not pt.problems(Building(plan)) else None
    if key == "skylights":
        rs = b.rooms_of(b.floors - 1)
        r = next((r["rect"] for r in rs if re.search(r"koridor|hol", ready._small(r.get("name")))), living)
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        hx, hy = min(1.0, abs(r[2] - r[0]) / 2 - 0.15), min(1.0, abs(r[3] - r[1]) / 2 - 0.15)
        plan["skylights"] = {"rect": [_grid(cx - hx), _grid(cy - hy), _grid(cx + hx), _grid(cy + hy)]}
        return plan if not pt.problems(Building(plan)) else None
    return None


def _over(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


CANNOT = ((r"çatı katı|cati kati|çatı arası|cati arasi", "çatı katı"), (r"sığınak|siginak", "sığınak"))


def unmet(text: str, plan: dict) -> list[str]:
    """What the words asked for and FRIDAY's own plan does not have."""
    t = ready._small(text)
    w = wishes(text)
    out = list(plan.get("unmet") or [])
    out += [f"{name} çizilmedi" for rx, name in CANNOT if re.search(rx, t)]
    low = levels.basement_of(plan)
    names = " ".join(ready._small(r.get("name")) for rs in [plan.get("rooms") or [], low.get("rooms") or [], *(plan.get("floor_rooms") or {}).values()] for r in rs)
    out += [f"{r} yerleşmedi" for r in w["rooms"] if ready._small(r) not in names]
    for key, name, there in (("garage", "garaj", "garaj" in names), ("pergola", "pergola", plan.get("pergola")), ("chimney", "baca", plan.get("chimney")), ("solar", "güneş paneli", plan.get("solar")),
                             ("skylight", "çatı ışıklığı", plan.get("skylights")), ("wall", "bahçe duvarı", plan.get("garden_wall")), ("carport", "araç sundurması", plan.get("carport"))):
        if w[key] and not there:
            out.append(f"{name} konmadı")
    said = " ".join(out)
    for key, name, there in (("basement", "bodrum kat", low), ("lift", "asansör", "asansör" in names), ("gallery", "galeri boşluğu", "galeri boşluğu" in names)):
        if w[key] and not there and name not in said:
            out.append(f"{name} yerleşmedi")
    if w["solar"] and plan.get("solar") and plan["solar"].get("count", 0) < w["solar"]:
        out.append(f"{w['solar']} panelden {plan['solar']['count']} tanesi sığdı")
    if w["form"] and plan.get("form") != w["form"]:
        out.append(f"{FORMS[w['form']]} bu ölçüde kurulamadı")
    return list(dict.fromkeys(out))
