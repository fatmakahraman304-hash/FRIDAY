"""Several blocks on one parcel: how many the words ask for, where they stand, the road, the parking and the garden between them.

plan["campus"] = {"noun": "Blok"|"Villa", "gap": metres between blocks, "parcel": [w, h] when the user said it,
                  "blocks": [{"name": "A", "at": [x, y], "turn": degrees, "shift": [dx, dy], "spin": degrees}], "types": {"B": plan of a block that
                  differs}, "site": {what arrange() laid: boundary, street, roads, paths, bays, trees, play, gate}}
The plan itself is the building every block repeats; a block with a plan of its own stands in "types".
Every program takes the site from here: placed() for the blocks, solids() for what lies between them.

Pure Python (no bpy, no Qt); Blender loads it as the module `_arch_campus`."""
import copy
import json
import math
import re

try:
    import _arch_layout as L                                  # inside Blender
except ImportError:
    from plugins import _arch_layout as L

_KEPT: dict = {}


def _built(plan):
    """The building of a plan, for looking only: a site asks for the same few again and again."""
    key = json.dumps(plan, sort_keys=True, ensure_ascii=False, default=str)
    if key not in _KEPT:
        while len(_KEPT) >= 12:
            _KEPT.pop(next(iter(_KEPT)), None)
        _KEPT[key] = L.Building(plan)
    return _KEPT[key]


LETTERS = "ABCDEFGHIJKLMNOPRSTUVYZ"
NUM = {"bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10, "oniki": 12}
_N = r"(\d+|" + "|".join(sorted(NUM, key=len, reverse=True)) + r")"
MOST = 20
SETBACK, ROAD, BAY, BAY_W, WALK = 5.0, 6.0, 5.0, 2.5, 3.0
TURKISH = str.maketrans("çğıöşüâîûÇĞİIÖŞÜ", "cgiosuaiucgiiosu")


def _norm(text) -> str:
    return re.sub(r"\s+", " ", str(text or "").translate(TURKISH).lower().replace("\u0307", "").replace("'", " ").replace("’", " "))


def _int(word) -> int:
    return int(word) if word.isdigit() else NUM[word]


def wanted(text: str) -> dict | None:
    """{"n", "noun", "gap", "parcel", "floors": {"B": 8}} when the words ask for more than one building, else None."""
    t = _norm(text)
    out = {"n": 0, "noun": "Blok", "gap": None, "parcel": None, "floors": {}}
    listed = re.search(r"\b((?:[a-z]\s*(?:,|ve|ile|-|/)?\s*)*[a-z])\s*blok", t)
    names = re.findall(r"\b[a-z]\b", listed[1]) if listed else []
    single = re.search(r"\b" + _N + r"\s*(?:adet |tane |ayri |tip )?(blok|apartman|bina|kule|villa|ev|konut)(?!\w*\s*(?:kat|m2))", t)
    if m := re.search(r"\b" + _N + r"\s*(?:adet |tane |ayri )?blok", t):
        out["n"] = _int(m[1])
    elif len(names) > 1 and names == [chr(97 + i) for i in range(len(names))]:
        out["n"] = len(names)
    elif single and _int(single[1]) > 1:
        out["n"] = _int(single[1])
        if single[2] in ("villa", "ev"):
            out["noun"] = "Villa"
    elif re.search(r"\b(apartmanlar|bloklar\b|birden (?:fazla|cok) (?:\w+ )?(?:apartman|blok|bina)|bloklu|toplu konut|blok tarzi|apartman sitesi|siteler\b)", t):
        out["n"] = 3
    elif re.search(r"\b(villalar|villa sitesi|birden (?:fazla|cok) villa)", t):
        out["n"], out["noun"] = 4, "Villa"
    elif re.search(r"\bsite(?:si|yi|de|ye|nin)?\b", t) and not re.search(r"\b(web|internet|sosyal|haber)\b|site ?plan", t) and re.search(r"apartman|konut|blok|daire|villa|kat", t):
        out["n"], out["noun"] = (4, "Villa" if "villa" in t else "Blok")
    if out["n"] < 2:
        return None
    if "villa" in t and "blok" not in t:
        out["noun"] = "Villa"
    out["n"] = min(MOST, out["n"])
    out["gap"], out["parcel"] = _gap_said(t), _parcel_said(t)
    for m in re.finditer(r"\b([a-z])\s*blok\w*\s*(\d+)\s*kat", t):
        if not re.search(r"\b[a-z]\s*(?:,|ve|-|/)?\s*$", t[:m.start()]):                 # "A B C blok 6 katlı" is said of all of them
            out["floors"][m[1].upper()] = int(m[2])
    return out


def _gap_said(t):
    m = re.search(r"(?:blok|bina|villa)\w*\s*ara\w*\s*(?:mesafe\w*\s*)?(\d+(?:[.,]\d+)?)", t) or re.search(r"ara\w*\s*mesafe\w*\s*(\d+(?:[.,]\d+)?)", t)
    return float(m[1].replace(",", ".")) if m else None


def _parcel_said(t):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m|metre)?\s*(?:x|\*|×|e|a)\s*(\d+(?:[.,]\d+)?)\s*(?:m|metre|lik)?\s*(?:bir\s*)?(?:arsa|parsel|arazi)", t) \
        or re.search(r"(?:arsa|parsel|arazi)\w*\s*(\d+(?:[.,]\d+)?)\s*(?:m|metre)?\s*(?:x|\*|×)\s*(\d+(?:[.,]\d+)?)", t)
    return [float(m[1].replace(",", ".")), float(m[2].replace(",", "."))] if m else None


def one_of_them(text: str) -> str:
    """The same words about ONE of the buildings: what the plan of the repeated block is made from."""
    out = re.sub(r"\d+(?:[.,]\d+)?\s*(?:m|metre)?\s*[xX×*]\s*\d+(?:[.,]\d+)?\s*(?:m|metre|lik)?\s*(?:bir\s*)?(?:arsa|parsel|arazi)\w*", " ", str(text or ""), flags=re.I)
    out = re.sub(r"\b[A-Za-z]\s*blok\w*\s*\d+\s*kat\w*", lambda m: " " if not re.search(r"\b[A-Za-z]\s*(?:,|ve|-|/)?\s*$", m.string[:m.start()]) else m[0], out, flags=re.I)
    out = re.sub(r"(?:blok|bina|villa)\w*\s+aras\w*\s*(?:mesafe\w*\s*)?\d+\S*\s*(?:m|metre)?\b", " ", out, flags=re.I)
    out = re.sub(r"\b(?:[A-Za-z]\s*(?:,|ve|-|/)?\s*)+(?=blok)", " ", out, flags=re.I)
    number = r"(?:\d+|bir|iki|üç|uc|dört|dort|beş|bes|altı|alti|yedi|sekiz|dokuz|on)"
    out = re.sub(rf"\b{number}\s*(?:adet|tane|ayrı|ayri)?\s*blok\w*", " apartman ", out, flags=re.I)
    out = re.sub(rf"\b{number}\s*(?:adet|tane|ayrı|ayri)?\s*(apartman|villa|bina|kule|ev)(?=\b|lı|li|lu|dan|den|lık)\w*", r" \1 ", out, flags=re.I)
    out = re.sub(r"\bbirden (?:fazla|çok|cok)\b|\btoplu konut\w*|\bsite(?:si|yi|de|ye|ler)?\b|\bblok\w*(?:\s*tarz\w*)?", " apartman " if not re.search("villa", out, re.I) else " ", out, flags=re.I)
    out = re.sub(r"\bapartmanlar\w*", "apartman", out, flags=re.I)
    out = re.sub(r"\bvillalar\w*", "villa", out, flags=re.I)
    out = re.sub(r"(\bapartman\b[\s,]*)+", "apartman ", re.sub(r"\s+", " ", out)).strip(" ,.")
    if not re.search(r"apartman|villa|\bev\b|daire|bina", out, re.I):
        out += " apartman"
    return out


# ── the blocks ───────────────────────────────────────────────────────────────
def is_campus(plan) -> bool:
    return isinstance(plan, dict) and isinstance(plan.get("campus"), dict) and bool(plan["campus"].get("blocks"))


def base(plan: dict) -> dict:
    """The repeated building alone."""
    return {k: v for k, v in plan.items() if k not in ("campus", "site")} if is_campus(plan) else plan


def type_of(plan: dict, name: str) -> dict:
    own = plan["campus"].get("types", {}).get(name)
    return own if isinstance(own, dict) else base(plan)


def label(plan: dict, name: str) -> str:
    noun = plan["campus"].get("noun") or "Blok"
    return f"{name} {noun}" if noun == "Blok" else f"{noun} {name}"


def placed(plan: dict) -> list[dict]:
    """[{"name", "label", "at": (x, y), "turn": degrees, "plan": the block's own plan}] with the user's own moves on top of the layout."""
    out = []
    for b in plan["campus"]["blocks"]:
        dx, dy = b.get("shift") or (0, 0)
        out.append({"name": b["name"], "label": label(plan, b["name"]), "at": (b["at"][0] + dx, b["at"][1] + dy),
                    "turn": (float(b.get("turn") or 0) + float(b.get("spin") or 0)) % 360, "plan": type_of(plan, b["name"])})
    return out


def kinds(plan: dict) -> list[tuple[dict, list[dict]]]:
    """[(the plan, the blocks built from it)]: each different building once."""
    out = []
    for b in placed(plan):
        same = next((row for row in out if row[0] == b["plan"]), None)
        if same:
            same[1].append(b)
        else:
            out.append((b["plan"], [b]))
    return out


def spot(block, x, y):
    """A point of the building where the block has it."""
    a = math.radians(block["turn"])
    c, s = math.cos(a), math.sin(a)
    return (block["at"][0] + x * c - y * s, block["at"][1] + x * s + y * c)


def with_floors(plan: dict, n: int) -> dict:
    new = copy.deepcopy(plan)
    old, new["floors"] = int(plan.get("floors") or 1), n
    for key in ("floor_rooms", "floor_footprints"):
        rows = new.get(key)
        if isinstance(rows, dict) and n > old:
            top = rows.get(str(old - 1))
            for k in range(old, n):
                if top is not None:
                    rows.setdefault(str(k), copy.deepcopy(top))
        elif isinstance(rows, dict):
            new[key] = {k: v for k, v in rows.items() if int(k) < n}
    return new


def flats(plan: dict) -> int:
    """Dwellings in one block."""
    b = _built(base(plan))
    n = 0
    for f in b.levels:
        n += len({m[1] for r in f.rooms if (m := re.match(r"Daire\s+(\w+)\s", str(r.get("name", ""))))})
    return n or 1


def _reach(b):
    """How far a building's own things (balconies, eaves) go past the middle: x0, y0, x1, y1."""
    out = 0.6
    bal = b.plan.get("balconies")
    if isinstance(bal, dict):
        out = max(out, float(bal.get("depth") or 1.4))
    out = max(out, float((b.plan.get("roof") or {}).get("overhang") or 0) if isinstance(b.plan.get("roof"), dict) else 0)
    xs = [p[0] for poly in b.polys for p in poly]
    ys = [p[1] for poly in b.polys for p in poly]
    box = [min(xs) - out, min(ys) - out, max(xs) + out, max(ys) + out]
    for key in ("pool", "terrace", "pergola", "carport"):
        r = (b.plan.get(key) or {}).get("rect") if isinstance(b.plan.get(key), dict) else None
        if r:
            box = [min(box[0], r[0], r[2]), min(box[1], r[1], r[3]), max(box[2], r[0], r[2]), max(box[3], r[1], r[3])]
    return box


def neighbour_gap(floors: int) -> float:
    """Room between two blocks: twice a side distance of 3 m that grows by half a metre for every storey above the fourth, never under 10 m."""
    return max(10.0, 2 * (3 + 0.5 * max(0, floors - 4)))


def arrange(plan: dict, want: dict | None = None) -> dict:
    """The blocks in rows along the site's own road, their entrances on it; parking on both sides of the road, gardens behind."""
    new = copy.deepcopy(plan)
    old = new.pop("campus", None) or {}
    new.pop("site", None)
    want = want or {}
    if str(new.get("name") or "") in ("", "Apartman", "Villa", "Modern villa", "Ev"):
        new["name"] = "Villa Sitesi" if (want.get("noun") or old.get("noun")) == "Villa" else "Konut Sitesi"
    n = max(2, min(MOST, int(want.get("n") or len(old.get("blocks") or []) or 3)))
    camp = {"noun": want.get("noun") or old.get("noun") or "Blok", "blocks": [], "types": dict(old.get("types") or {})}
    before = {b["name"]: b for b in old.get("blocks") or []}
    names = list(before)[:n]
    names += [c for c in LETTERS if c not in names][:n - len(names)]
    for name, floors in (want.get("floors") or {}).items():
        if name in names:
            camp["types"][name] = with_floors(camp["types"].get(name) or new, floors)
    camp["types"] = {k: v for k, v in camp["types"].items() if k in names and v != new}
    camp["parcel"] = want.get("parcel") or old.get("parcel")
    built = {name: _built(camp["types"].get(name) or new) for name in names}
    boxes = {k: _reach(b) for k, b in built.items()}
    tallest = max(b.floors for b in built.values())
    said = want.get("gap") or old.get("said_gap")
    if said:
        camp["said_gap"] = said
    gap = said or neighbour_gap(tallest)
    per = n if n <= 3 else math.ceil(n / 2) if n <= 12 else math.ceil(n / 4)
    rows = [names[i:i + per] for i in range(0, n, per)]
    width = lambda name: 2 * max(-boxes[name][0], boxes[name][2])                     # noqa: E731 — the same either way it is turned
    deep = lambda name: boxes[name][3] - boxes[name][1]                               # noqa: E731
    front = lambda name: -boxes[name][1]                                             # noqa: E731
    row_w = lambda row, g: sum(map(width, row)) + g * (len(row) - 1)                  # noqa: E731
    band = ROAD + 2 * BAY + 2 * WALK                                                  # the road, a row of cars on each side, a walk to the doors
    pairs = [rows[i:i + 2] for i in range(0, len(rows), 2)]
    depths = [[max(map(deep, r)) for r in pair] for pair in pairs]
    lane = SETBACK + ROAD                                                             # the way in from the street, along the left side
    need_h = 2 * SETBACK + sum(band + sum(d) for d in depths) + gap * (len(pairs) - 1) + 8.0
    need_w = lambda g: max(row_w(r, g) for r in rows) + lane + 2 * SETBACK            # noqa: E731
    pw, ph = camp["parcel"] or (0, 0)
    if pw and need_w(gap) > pw + 0.01 and not said:                                    # a narrow parcel: closer, but never under 6 m
        gap = max(6.0, gap - (need_w(gap) - pw) / max(1, per - 1))
    camp["gap"] = round(gap, 2)
    W, H = math.ceil(need_w(gap)), math.ceil(need_h)
    camp["fits"] = not camp["parcel"] or (W <= pw + 0.51 and H <= ph + 0.51)
    if camp["parcel"] and camp["fits"]:
        W, H = pw, ph
    x0, x1, y0, y1 = -W / 2, W / 2, -H / 2, H / 2
    spare = H - need_h
    ins, inx = x0 + lane + 1.0, x1 - SETBACK
    site = {"boundary": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "street": [x0 - 6, y0 - 9.5, x1 + 6, y0 - 1.5], "roads": [], "paths": [], "bays": [], "trees": []}
    gate = [x0 + SETBACK - 0.5, x0 + SETBACK - 0.5 + ROAD]
    y = y0 + SETBACK
    last = y
    for k, pair in enumerate(pairs):
        both = len(pair) == 2
        if both:
            y += depths[k][0]
        doors = {}
        road = (y + (WALK if both else 1.0) + BAY, y + (WALK if both else 1.0) + BAY + ROAD)
        for j, row in enumerate(pair):
            south = both and j == 0                                                   # the row below the road looks up at it
            free = (inx - ins) - row_w(row, gap)
            x = ins + free / 2
            for name in row:
                w = width(name)
                line = road[0] - BAY - WALK if south else road[1] + BAY + WALK
                at = [round(x + w / 2, 2), round(line - front(name) if south else line + front(name), 2)]
                block = {"name": name, "at": at, "turn": 180 if south else 0}
                for key in ("shift", "spin"):
                    if before.get(name, {}).get(key):
                        block[key] = before[name][key]
                camp["blocks"].append(block)
                door = built[name].entrance_x if hasattr(built[name], "entrance_x") else float((built[name].plan.get("entrance") or {}).get("x") or 0) if (built[name].plan.get("entrance") or {}).get("side", "front") == "front" else 0.0
                dx = at[0] + (-door if south else door)
                doors.setdefault(south, []).append(dx)
                edge = built[name].y0
                walk = (road[0] - BAY - WALK - 0.01, road[0]) if south else (road[1], road[1] + BAY + WALK)
                near = at[1] - edge if south else at[1] + edge
                site["paths"].append([round(dx - 1.0, 2), round(min(walk[0], near) if south else walk[0], 2), round(dx + 1.0, 2), round(walk[1] if south else max(walk[1], near), 2)])
                x += w + gap
        site["roads"].append([gate[1], road[0], inx, road[1]])
        for south, (b0, b1) in ((True, (road[0] - BAY, road[0])), (False, (road[1], road[1] + BAY))):
            x = ins
            while x + BAY_W <= inx + 0.01:
                if all(x + BAY_W <= d - 1.05 or x >= d + 1.05 for d in doors.get(south, [])):
                    site["bays"].append([round(x, 2), round(b0, 2), round(x + BAY_W, 2), round(b1, 2)])
                    x += BAY_W
                else:
                    x = min(d for d in doors[south] if d + 1.05 > x) + 1.05
        top = road[1] + BAY + WALK + depths[k][1 if both else 0]
        last = road[1]
        y = top + gap
    site["roads"].insert(0, [gate[0], y0 - 1.5, gate[1], last])
    site["gate"] = [round(g, 2) for g in gate]
    back = y - gap + 0.8                                                                 # the garden behind the last row
    if y1 - back > 6:
        site["play"] = [round(-6.0, 2), round(back + 1.2, 2), 6.0, round(min(y1 - 1.5, back + 1.2 + min(9.0, 5.0 + spare / 2)), 2)]
    camp["site"] = site
    new["campus"] = camp
    enough = math.ceil(sum(flats(p) * len(group) for p, group in kinds(new)) * 1.3) + 2     # a place for every home and some for visitors, the nearest to the doors
    doors_at = [((p[0] + p[2]) / 2, (p[1] + p[3]) / 2) for p in site["paths"]]
    near = sorted(range(len(site["bays"])), key=lambda i: min(math.dist(doors_at[k], site["bays"][i][:2]) for k in range(len(doors_at))))[:enough]
    site["bays"] = [site["bays"][i] for i in sorted(near)]
    _trees(new)
    _disabled(new)
    return new


def _disabled(plan):
    """One bay in twenty is a wide one for the disabled, nearest to the first doors: 1.5 bays each, marked by a flag."""
    bays = plan["campus"]["site"]["bays"]
    for k in range(max(1, len(bays) // 20) if bays else 0):
        i = min(len(bays) - 1, k * 20)
        bays[i] = [*bays[i][:4], 1]


def _hit(x, y, box, room=0.0):
    return box[0] - room < x < box[2] + room and box[1] - room < y < box[3] + room


def outline(block, room=0.0):
    b = _built(block["plan"])
    pts = [spot(block, *p) for poly in b.polys for p in poly]
    return [min(p[0] for p in pts) - room, min(p[1] for p in pts) - room, max(p[0] for p in pts) + room, max(p[1] for p in pts) + room]


def _trees(plan):
    s = plan["campus"]["site"]
    (x0, y0), _b, (x1, y1), _d = s["boundary"]
    taken = [outline(b, 3.2) for b in placed(plan)] + [[r[0] - 1.6, r[1] - 1.6, r[2] + 1.6, r[3] + 1.6] for r in s["roads"] + s["paths"] + [b[:4] for b in s["bays"]] + ([s["play"]] if s.get("play") else [])]
    spots = []
    step = 7.0
    for i in range(int((x1 - x0) // step) + 1):
        for yy in (y0 + 2.2, y1 - 2.2):
            spots.append((x0 + 2.2 + i * step, yy))
    for i in range(1, int((y1 - y0) // step) + 1):
        for xx in (x0 + 2.2, x1 - 2.2):
            spots.append((xx, y0 + 2.2 + i * step))
    row = sorted(placed(plan), key=lambda b: (round(b["at"][1]), b["at"][0]))
    for a, b in zip(row, row[1:]):                                                      # a pair in the garden between two neighbours
        if abs(a["at"][1] - b["at"][1]) < 3:
            m = (a["at"][0] + b["at"][0]) / 2
            spots += [(m, a["at"][1] - 3), (m, a["at"][1] + 3.5)]
    s["trees"] = []
    for k, (x, y) in enumerate(spots):
        if x0 + 1 < x < x1 - 1 and y0 + 1 < y < y1 - 1 and not any(_hit(x, y, t) for t in taken) and all(math.dist((x, y), t[:2]) > 4 for t in s["trees"]):
            s["trees"].append([round(x, 2), round(y, 2), 5.0 + (k * 7 % 5) * 0.4])


# ── what lies between the blocks, as solids for every program ────────────────
def _box(r):
    x0, y0, x1, y1 = r[:4]
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _round(x, y, r, n=10):
    return [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def ground(plan) -> list:
    """The lawn's pieces: open where a basement stands."""
    edge = [tuple(p) for p in plan["campus"]["site"]["boundary"]]
    holes = [outline(b, -0.01) for b in placed(plan) if _built(b["plan"]).cellar and abs(b["turn"] % 90) < 0.01]
    return [_box(r) for r in L.split_rects(edge, holes)] if holes and L.rectilinear(edge) else [edge]


def solids(plan) -> list:
    """[(kind, name, outline, z0, height)] in metres, ground at 0."""
    s = plan["campus"]["site"]
    out = [("CIM", "Yeşil alan", p, -0.12, 0.115) for p in ground(plan)]
    out.append(("ASFALT", "Yol", _box(s["street"]), -0.12, 0.13))
    out += [("ASFALT", "Site içi yol", _box(r), -0.004, 0.03) for r in s["roads"]]
    out += [("PARKE", "Yaya yolu", _box(r), -0.004, 0.045) for r in s["paths"]]
    for k, bay in enumerate(s["bays"], 1):
        x0, y0, x1, y1 = bay[:4]
        out.append(("PARKE", f"Otopark {k}", _box(bay), -0.004, 0.03))
        out.append(("CIZGI", "Park çizgisi", _box([x0 - 0.05, y0 + 0.1, x0 + 0.05, y1 - 0.1]), 0.026, 0.006))
        if len(bay) > 4:
            out.append(("SU", "Engelli yeri", _box([x0 + 0.6, y0 + 1.6, x1 - 0.6, y1 - 1.6]), 0.026, 0.006))
    if p := s.get("play"):
        out.append(("KUM", "Çocuk oyun alanı", _box(p), -0.004, 0.05))
        x, y = (p[0] + p[2]) / 2, (p[1] + p[3]) / 2
        out += [("AHSAP", "Oyun evi", _box([x - 3, y - 0.8, x - 1.4, y + 0.8]), 0.046, 1.9), ("AHSAP", "Kaydırak", _box([x - 1.4, y - 0.4, x + 1.0, y + 0.4]), 0.046, 0.6)]
        out += [("AHSAP", "Bank", _box([x + a, p[1] + 0.3, x + a + 1.6, p[1] + 0.75]), 0.046, 0.42) for a in (1.6, 3.7)]
    (x0, y0), _b, (x1, y1), _d = s["boundary"]
    g0, g1 = s["gate"]
    for r in ([x0, y0, g0 - 0.2, y0 + 0.2], [g1 + 0.2, y0, x1, y0 + 0.2], [x0, y1 - 0.2, x1, y1], [x0, y0 + 0.2, x0 + 0.2, y1 - 0.2], [x1 - 0.2, y0 + 0.2, x1, y1 - 0.2]):
        out.append(("TAS", "Bahçe duvarı", _box(r), -0.1, 1.0))
    for x, y, h in s["trees"]:
        out.append(("AHSAP", "Ağaç gövdesi", _round(x, y, 0.14, 8), -0.05, h * 0.42))
        for r, a, b in ((1.25, 0.34, 0.5), (1.6, 0.5, 0.72), (1.2, 0.72, 0.88), (0.6, 0.88, 1.0)):
            out.append(("YAPRAK", "Ağaç", _round(x, y, r), h * a, h * (b - a)))
    return out


# ── figures and checks ───────────────────────────────────────────────────────
def figures(plan) -> dict:
    from core import arch_drawings as ad
    s = plan["campus"]["site"]
    foot = gross = homes = 0.0
    rows, tall = [], 0.0
    for own, group in kinds(plan):
        b = _built(own)
        _r, _t, g, _bal = ad.area_rows(b)
        f = abs(L.area2(b.polys[0])) / 2
        d = flats(own)
        rows.append({"names": [x["name"] for x in group], "floors": b.floors, "foot": f, "gross": g, "homes": d, "n": len(group)})
        foot, gross, homes, tall = foot + f * len(group), gross + g * len(group), homes + d * len(group), max(tall, b.ridge_height())
    parcel = abs(L.area2([tuple(p) for p in s["boundary"]])) / 2
    hard = sum((r[2] - r[0]) * (min(r[3], 1e9) - max(r[1], s["boundary"][0][1])) for r in s["roads"] + s["paths"] + s["bays"])
    return {"rows": rows, "blocks": len(plan["campus"]["blocks"]), "parcel": parcel, "foot": foot, "gross": gross, "homes": int(homes), "bays": len(s["bays"]),
            "disabled": sum(len(b) > 4 for b in s["bays"]), "green": max(0.0, parcel - foot - hard), "taks": foot / parcel, "kaks": gross / parcel, "height": tall}


def spacing(plan) -> list[tuple[str, str, float]]:
    """The free distance between neighbouring blocks: [(name, name, metres)]."""
    row = [(b, outline(b)) for b in placed(plan)]
    out = []
    for i, (a, p) in enumerate(row):
        for b, q in row[i + 1:]:
            dx, dy = max(q[0] - p[2], p[0] - q[2], 0), max(q[1] - p[3], p[1] - q[3], 0)
            out.append((a["name"], b["name"], math.hypot(dx, dy)))
    return out


def problems(plan) -> list[str]:
    camp, out = plan["campus"], []
    if not camp.get("fits", True):
        w, h = (camp["site"]["boundary"][2][i] - camp["site"]["boundary"][0][i] for i in (0, 1))
        out.append(f"{len(camp['blocks'])} blok {camp['parcel'][0]:g} × {camp['parcel'][1]:g} m arsaya sığmıyor; yolu, otoparkı ve çekme mesafeleriyle {w:g} × {h:g} m yer istiyor")
    boxes = {b["name"]: outline(b) for b in placed(plan)}
    floors = {b["name"]: int(b["plan"].get("floors") or 1) for b in placed(plan)}
    for a, b, d in spacing(plan):
        least = 2 * (3 + 0.5 * max(0, max(floors[a], floors[b]) - 4))
        if d < 0.05:
            out.append(f"{label(plan, a)} ile {label(plan, b)} üst üste geliyor")
        elif d < least - 0.05:
            out.append(f"{label(plan, a)} ile {label(plan, b)} arası {d:.1f} m; {max(floors[a], floors[b])} katta en az {least:g} m bırak")
    (x0, y0), _b, (x1, y1), _d = camp["site"]["boundary"]
    for name, p in boxes.items():
        if p[0] < x0 - 0.01 or p[1] < y0 - 0.01 or p[2] > x1 + 0.01 or p[3] > y1 + 0.01:
            out.append(f"{label(plan, name)} arsa sınırını aşıyor")
        elif any(r[0] < p[2] - 0.05 and r[2] > p[0] + 0.05 and r[1] < p[3] - 0.05 and r[3] > p[1] + 0.05 for r in camp["site"]["roads"] + [b[:4] for b in camp["site"]["bays"]]):
            out.append(f"{label(plan, name)} site yolunun ya da otoparkın üstüne geliyor")
    f = figures(plan)
    if f["bays"] < f["homes"]:
        out.append(f"{f['homes']} konuta {f['bays']} otopark yeri var; kalan {f['homes'] - f['bays']} yer için kapalı otopark gerekir")
    return out


def said(plan) -> str:
    f = figures(plan)
    rows = "; ".join(f"{', '.join(r['names'])}: {r['floors']} kat, {r['homes']} konut, {r['gross']:.0f} m²" for r in f["rows"])
    return (f"{f['blocks']} {plan['campus'].get('noun', 'Blok').lower()}lu site ({rows}). Toplam {f['homes']} konut, {f['bays']} açık otopark ({f['disabled']} engelli), "
            f"inşaat {f['gross']:.0f} m², arsa {f['parcel']:.0f} m², TAKS {f['taks']:.2f}, KAKS {f['kaks']:.2f}, bloklar arası {plan['campus']['gap']:g} m.").replace("villalu", "villalı")


# ── changes from words ───────────────────────────────────────────────────────
def change(plan: dict, words: str):
    """What the words change in the site: ("site", new plan), ("block", name, words) for a change inside one block, or None."""
    t = _norm(words)
    more = re.search(r"\b" + _N + r"\s*(?:tane |adet )?(?:blok|apartman|villa|bina)\w*\s*(?:daha\s*)(?:\w+\s*)?(?:ekle|koy|yap|olsun)|\b(?:yanina|yana|siteye)\s+(?:de\s+)?" + _N + r"?\s*(?:tane |yeni |ayni\w* )?(?:blok|apartman|villa|bina)", t)
    if not is_campus(plan):
        if more:
            return "site", arrange(plan, {"n": 1 + _int(more[1] or more[2] or "bir"), "noun": "Villa" if "villa" in t else "Blok"})
        want = wanted(words)
        if want and re.search(r"blok|site|apartman|villa", t) and re.search(r"yap|olsun|cevir|donustur|cogalt|ekle|istiyorum|ciz", t):
            return "site", arrange(plan, want)
        return None
    camp = plan["campus"]
    names = [b["name"] for b in camp["blocks"]]
    hit = [m.upper() for m in re.findall(r"\b([a-z])\s*(?:blok|blog|villa)", t)] + [m.upper() for m in re.findall(r"(?:blok|villa)\s+([a-z])\b", t)]
    if m := re.search(r"\b([a-z])\s*(?:ve|,|ile)\s*([a-z])\s*blo", t):
        hit = [m[1].upper(), m[2].upper()] + hit
    hit = [h for h in dict.fromkeys(hit) if h in names]
    if more:
        return "site", arrange(plan, {"n": len(names) + _int(more[1] or more[2] or "bir")})
    if hit and re.search(r"\b(kaldir|sil|cikar|iptal|olmasin)", t) and not re.search(r"balkon|pencere|kapi|oda|cati|havuz|asansor|bodrum|merdiven|teras", t):
        left = copy.deepcopy(plan)
        left["campus"]["blocks"] = [b for b in left["campus"]["blocks"] if b["name"] not in hit]
        if len(left["campus"]["blocks"]) >= 2:
            return "site", arrange(left, {"n": len(left["campus"]["blocks"])})
        return "site", {**type_of(plan, left["campus"]["blocks"][0]["name"])} if left["campus"]["blocks"] else plan
    if (g := _gap_said(t)) is not None:
        return "site", arrange(plan, {"gap": g})
    if p := _parcel_said(t):
        return "site", arrange(plan, {"parcel": p})
    if hit and (m := re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m|metre)?\s*(saga|sola|ileri|geri|one|arkaya|yukari|asagi|doguya|batiya|kuzeye|guneye)", t)):
        d = float(m[1].replace(",", "."))
        dx, dy = {"saga": (1, 0), "doguya": (1, 0), "sola": (-1, 0), "batiya": (-1, 0), "ileri": (0, -1), "one": (0, -1), "asagi": (0, -1), "guneye": (0, -1)}.get(m[2], (0, 1))
        return "site", _moved(plan, hit, dx * d, dy * d, 0)
    if hit and (m := re.search(r"(\d+)\s*(?:derece)?\w*\s*(?:dondur|cevir)|\b(?:dondur|cevir)", t)) and not re.search(r"cati|kat plan", t):
        return "site", _moved(plan, hit, 0, 0, float(m[1] or 90))
    if hit and (m := re.search(r"\b" + _N + r"\s*kat(?:li|a)?\b", t)) and not re.search(r"\d\.\s*kat", t):
        return "site", arrange(plan, {"floors": {h: _int(m[1]) for h in hit}})
    if (m := re.search(r"(?:toplam\s*)?\b" + _N + r"\s*(?:blok|villa)\w*\s*(?:olsun|yap|istiyorum|cikar|dusur)", t)) and _int(m[1]) > 1:
        return "site", arrange(plan, {"n": _int(m[1])})
    if len(hit) == 1:
        return "block", hit[0], re.sub(r"\b[A-Za-z]\s*blo[kğ]\w*['’]?\w*", "", str(words), flags=re.I).strip()
    return None


def _moved(plan, names, dx, dy, spin):
    new = copy.deepcopy(plan)
    for b in new["campus"]["blocks"]:
        if b["name"] in names:
            x, y = b.get("shift") or (0, 0)
            b["shift"] = [round(x + dx, 2), round(y + dy, 2)]
            b["spin"] = (float(b.get("spin") or 0) + spin) % 360
    _trees(new)
    return new


def after_edit(old: dict, new: dict) -> dict:
    """The building every block repeats was changed: the site is laid again around it (another width, other storeys)."""
    if not is_campus(old):
        return new
    return arrange({**new, "campus": copy.deepcopy(old["campus"])}, {})
