"""What a house has besides its floors side by side: a basement, a lift through all of them, a gallery over the living room.

    basement(plan, names)    → plan | None     rooms under the ground floor, their walls under its walls, round the same stair
    lift(plan)               → plan | None     a shaft beside the stair hall on every floor; the house grows by the shaft's width
    gallery(plan)            → plan | None     the room over the living room opened to it, with a railing on the hall's side
    wanted(text)             → {"basement", "basement_rooms", "lift", "gallery"}

Arithmetic on the plan's rooms, no model asked: the same functions serve a house composed from words and an "asansör ekle" said later.
None means the plan has no place for it; the caller says so. The geometry itself (holes, wells, railings) is _arch_layout's.
"""
from __future__ import annotations

import copy
import re

from plugins._arch_layout import _number, _plain, _Room, basement_of, union

SHAFT_W, SHAFT_D = 1.7, 1.75                    # a home lift for a wheelchair (cabin about 1.10 × 1.25), walls' centre lines
NAMES = (("sinema", "Sinema odası"), ("spor", "Spor odası"), ("fitness", "Spor odası"), ("hobi", "Hobi odası"), ("oyun", "Oyun odası"), ("sauna", "Sauna"), ("hamam", "Hamam"), ("atolye", "Atölye"),
         ("sarap", "Şarap mahzeni"), ("mahzen", "Şarap mahzeni"), ("camasir", "Çamaşır odası"), ("muzik", "Müzik odası"), ("misafir", "Misafir odası"), ("kiler", "Kiler"), ("depo", "Depo"), ("teknik", "Teknik oda"), ("calisma", "Çalışma odası"))
_BASEMENT = re.compile(r"\bbodrum(?:lu\b| ?kat\w*|unda\b|una\b|u\b|uyla\b| (?:da )?(?:olsun|ekle|yap|koy|istiyorum|kaz)\w*)|\bbodrum\w*[^.;]{0,24}\b(?:oda\w*|depo\w*|sinema\w*|spor\w*|hobi\w*|sauna\w*|kiler\w*|mahzen\w*|teknik\w*|camasir\w*)")
_NOT_BASEMENT = re.compile(r"\bbodrum(?:suz\b|[^.;]{0,16}\b(?:olmasin|istemiyorum|yok|kaldir\w*)\b)")
_GALLERY = re.compile(r"galeri bos|\basma kat|cift (?:kat )?yukseklik|double height|(?:salon|tavan)\w* (?:iki|cift) kat (?:yuksek|boyu)|\bgaleri(?:li| kat)\b")


def wanted(text: str) -> dict:
    t = _plain(text).replace("'", "").replace("’", "")
    base = bool(_BASEMENT.search(t)) and not _NOT_BASEMENT.search(t)
    after = t[t.index("bodrum"):] if base else ""
    said = after.split(".")[0]
    names = [name for word, name in NAMES if re.search(r"\b" + word, said)]
    return {"basement": base, "basement_rooms": list(dict.fromkeys(names)), "lift": bool(re.search(r"\basansor", t)) and not re.search(r"asansor\w* (?:olmasin|istemiyorum|yok)|asansorsuz", t),
            "gallery": bool(_GALLERY.search(t))}


def _rooms(plan, level):
    return (plan.get("floor_rooms") or {}).get(str(level)) or plan.get("rooms") or []


def _hall(rooms, stair):
    """The room the stair stands in."""
    x0, x1 = sorted((float(stair[0]), float(stair[2])))
    y0, y1 = sorted((float(stair[1]), float(stair[3])))
    mid = ((x0 + x1) / 2, (y0 + y1) / 2)
    return next((r for r in rooms if _Room(r).holds(mid)), None)


def _touch(a, b, least=0.95):
    """How much wall two boxes share, 0 when it is too little for a door."""
    for k in (0, 1):
        if abs(a[k + 2] - b[k]) < 0.05 or abs(b[k + 2] - a[k]) < 0.05:
            n = min(a[3 - k], b[3 - k]) - max(a[1 - k], b[1 - k])
            if n >= least:
                return n
    return 0.0


# ── basement ─────────────────────────────────────────────────────────────────
def basement(plan: dict, names=(), height: float = 2.8) -> dict | None:
    """Under the hall and the rooms that open to it: the walls stand on each other, and every basement room has its door to the hall."""
    if basement_of(plan) or not (plan.get("stairs") or {}).get("rect"):
        return None
    new = copy.deepcopy(plan)
    ground = [_Room(r) for r in _rooms(new, 0)]
    hall = _hall(_rooms(new, 0), new["stairs"]["rect"])
    if hall is None:
        return None
    hub = _Room(hall)
    top = [_Room(r).box for r in _rooms(new, 1)] if int(new.get("floors", 1)) > 1 else []
    low = min((q[1] for q in top), default=None), max((q[3] for q in top), default=None)
    side = min((q[0] for q in top), default=None), max((q[2] for q in top), default=None)
    # halls that carry on from the stair hall belong to it; a wing's corridor does not go down with it
    hubs = [hub.box] + [r.box for r in ground if r.kind == "hub" and r.box != hub.box and _touch(r.box, hub.box) and (r.box[2] - r.box[0]) * (r.box[3] - r.box[1]) < 5.0 and "gecis" in _plain(r.name)]
    chosen = []
    for r in ground:
        if r.box in hubs or re.search(r"garaj", _plain(r.name)) or r.kind == "hub" and max(r.box[2] - r.box[0], r.box[3] - r.box[1]) > 7.2:
            continue
        q = list(r.box)
        if not top and (q[1] < hub.box[1] - 0.05 or q[3] > hub.box[3] + 0.05):          # a one-floor house: the block beside its hall, not the wing behind
            continue
        if top:                                                # not under a wing of one floor: the walls above carry the house
            q = [max(q[0], side[0]), max(q[1], low[0]), min(q[2], side[1]), min(q[3], low[1])]
        if min(q[2] - q[0], q[3] - q[1]) < 1.0 or not any(_touch(q, h) for h in hubs):
            continue
        chosen.append((r, [round(v, 3) for v in q]))
    if not chosen:
        return None
    t = _number(new.get("wall"), 0.25)
    foot = union([[(q[0] - t, q[1] - t), (q[2] + t, q[1] - t), (q[2] + t, q[3] + t), (q[0] - t, q[3] + t)] for q in [h for h in hubs] + [q for _r, q in chosen]])
    if not foot:
        return None
    size = lambda q: (q[2] - q[0]) * (q[3] - q[1])                # noqa: E731
    rooms = [{"name": "Bodrum holü" if k == 0 else r"Geçiş", "rect": [round(v, 3) for v in h]} for k, h in enumerate(hubs)]
    asked, left = list(names), []
    for r, q in sorted(chosen, key=lambda c: -size(c[1])):
        if r.kind == "lift":
            rooms.append({"name": "Asansör", "rect": q})
        elif r.kind == "bath" and not any(x["name"] == "WC" for x in rooms):
            rooms.append({"name": "WC", "rect": q})
        else:
            left.append(q)
    if left and "Teknik oda" not in asked:                        # the boiler and the pumps need a place: the smallest room that holds them
        spot = min((q for q in left if size(q) >= 3.5), key=size, default=None)
        if spot is not None and len(left) > len(asked):
            rooms.append({"name": "Teknik oda", "rect": spot})
            left.remove(spot)
    queue = asked + [n for n in ("Hobi odası", "Depo", "Çamaşır odası", "Kiler") if n not in asked]
    for k, q in enumerate(left):
        rooms.append({"name": queue[k] if k < len(queue) else f"Depo {k}", "rect": q})
    short = asked[len(left):]
    new["basement"] = {"height": height, "rooms": rooms, "footprint": [[round(x, 3), round(y, 3)] for x, y in foot]}
    if short:
        new["unmet"] = [*(new.get("unmet") or []), "bodruma sığmayan: " + ", ".join(short)]
    return new


# ── lift ─────────────────────────────────────────────────────────────────────
def _slide(plan, fx, fr):
    """Every x of the plan through fx, room boxes through fr(level, room) — the plan with a strip let in."""
    def rect(r):
        return [fx(float(r[0])), float(r[1]), fx(float(r[2])), float(r[3])]
    for level, rooms in [("0", plan.get("rooms") or []), *(plan.get("floor_rooms") or {}).items(), ("b", basement_of(plan).get("rooms") or [])]:
        for r in rooms:
            r["rect"] = fr(level, r) or rect(r["rect"])
    for holder, key in ((plan, "footprint"), (basement_of(plan), "footprint"), *((plan.get("floor_footprints") or {}, k) for k in plan.get("floor_footprints") or {})):
        if holder.get(key):
            holder[key] = [[fx(float(p[0])), float(p[1])] for p in holder[key]]
    for key in ("pergola", "carport", "pool", "terrace", "stairs", "solar"):
        if isinstance(plan.get(key), dict) and plan[key].get("rect"):
            plan[key]["rect"] = rect(plan[key]["rect"])
    for s in [plan["skylights"]] if isinstance(plan.get("skylights"), dict) else plan.get("skylights") or []:
        s["rect"] = rect(s["rect"])
    if isinstance(plan.get("chimney"), dict) and plan["chimney"].get("at"):
        plan["chimney"]["at"][0] = fx(float(plan["chimney"]["at"][0]))
    wall = plan.get("garden_wall")
    if isinstance(wall, dict):
        wall["path"] = [[fx(float(p[0])), p[1]] for p in wall.get("path") or []]
        if wall.get("gate"):
            wall["gate"] = rect(wall["gate"])
    for key in ("trees", "hedges", "planters"):
        for q in (plan.get("landscape") or {}).get(key) or []:
            q[0] = fx(float(q[0]))
            if key != "trees":
                q[2] = fx(float(q[2]))
    ent = plan.get("entrance") or {}
    if ent.get("side", "front") in ("front", "back"):
        plan["entrance"] = {**ent, "x": round(fx(float(ent.get("x", 0.0))), 3)}
    for o in plan.get("openings") or []:
        if o.get("at") is not None and o.get("side", "front") in ("front", "back"):
            o["at"] = round(fx(float(o["at"])), 3)
    bal = plan.get("balconies")
    if isinstance(bal, dict) and bal.get("side", "front") in ("front", "back"):
        bal["positions"] = [round(fx(float(v)), 3) for v in bal.get("positions") or []]


def lift(plan: dict) -> dict | None:
    """A strip as wide as the shaft let in beside the stair hall, from the lowest floor to the highest: the lift at its end, a passage before it."""
    floors = int(plan.get("floors", 1))
    stair = (plan.get("stairs") or {}).get("rect")
    if floors < 2 or not stair or plan.get("turned") or plan.get("site") or plan.get("furniture") not in (None, True) or any(isinstance(p, dict) for p in plan.get("footprint") or []):
        return None
    levels = [_rooms(plan, k) for k in range(floors)] + ([basement_of(plan)["rooms"]] if basement_of(plan) else [])
    if any(_Room(r).kind == "lift" for rs in levels for r in rs):
        return None
    halls = [_hall(rs, stair) for rs in levels]
    if any(h is None for h in halls):
        return None
    box = _Room(halls[0]).box
    if any(max(abs(a - c) for a, c in zip(_Room(h).box, box)) > 0.05 for h in halls[1:]) or box[3] - box[1] < SHAFT_D + 1.1:
        return None
    if min(float(stair[0]), float(stair[2])) - box[0] < 0.2 and box[3] - box[1] < 5:    # the steps begin at the wall the strip would come to
        return None
    at, wide = box[0], SHAFT_W
    new = copy.deepcopy(plan)
    if new.get("floor_rooms") is None or any(str(k) not in new["floor_rooms"] for k in range(1, floors)):
        new["floor_rooms"] = {**{str(k): copy.deepcopy(_rooms(plan, k)) for k in range(1, floors)}, **(new.get("floor_rooms") or {})}
    half = wide / 2
    fx = lambda x: round(x - half if x < at - 1e-6 else x + half, 3)       # noqa: E731

    def beside(_level, r):
        q = _Room(r).box
        if min(q[3], box[3]) - max(q[1], box[1]) > 0.3 and q[2] <= at + 1e-6:         # next to the hall: moves away as it is
            return [round(q[0] - half, 3), q[1], round(q[2] - half, 3), q[3]]
        if q[2] <= at + 1e-6 and abs(q[2] - at) < 1e-6:                               # in front of it, ending at the line: grows over the strip
            return [round(q[0] - half, 3), q[1], round(q[2] + half, 3), q[3]]
        return None
    _slide(new, fx, beside)
    a, e = round(at - half, 3), round(at + half, 3)
    for rs in [new["rooms"], *(new["floor_rooms"][str(k)] for k in range(1, floors)), *([new["basement"]["rooms"]] if basement_of(new) else [])]:
        rs += [{"name": "Geçiş", "rect": [a, box[1], e, round(box[3] - SHAFT_D, 3)]}, {"name": "Asansör", "rect": [a, round(box[3] - SHAFT_D, 3), e, box[3]]}]
    if not new.get("footprint"):
        new["width"] = round(_number(new.get("width"), 12) + wide, 3)
    else:
        xs = [p[0] for p in new["footprint"]]
        new["width"] = round(max(xs) - min(xs), 3)
    return new


# ── gallery ──────────────────────────────────────────────────────────────────
def gallery(plan: dict) -> dict | None:
    """The first floor's room over the living room, opened to it: a sitting room before a bedroom, one beside the hall."""
    floors = int(plan.get("floors", 1))
    if floors < 2:
        return None
    ground = [_Room(r) for r in _rooms(plan, 0)]
    living = next((r for r in ground if r.kind == "living"), None)
    if living is None:
        return None
    new = copy.deepcopy(plan)
    if "1" not in (new.get("floor_rooms") or {}):
        new.setdefault("floor_rooms", {})["1"] = copy.deepcopy(new.get("rooms") or [])
    if floors > 2 and "2" not in new["floor_rooms"]:               # the floors above keep their room
        new["floor_rooms"]["2"] = copy.deepcopy(new["floor_rooms"]["1"])
    rooms = new["floor_rooms"]["1"]
    if any(_Room(r).kind == "void" for r in rooms):
        return None
    hubs = [_Room(r).box for r in rooms if _Room(r).kind in ("hub", "stair")]
    beds = [r for r in rooms if _Room(r).kind == "bed"]
    best = None
    for r in rooms:
        q = _Room(r)
        if q.kind not in ("living", "bed", "office", "room") or q.master:
            continue
        over = max(0.0, min(q.box[2], living.box[2]) - max(q.box[0], living.box[0])) * max(0.0, min(q.box[3], living.box[3]) - max(q.box[1], living.box[1]))
        size = (q.box[2] - q.box[0]) * (q.box[3] - q.box[1])
        if over < 0.72 * size or not any(_touch(q.box, h) for h in hubs) or q.kind == "bed" and len(beds) < 2:
            continue
        rank = ({"living": 0, "room": 1, "office": 1}.get(q.kind, 2), -over)
        if best is None or rank < best[0]:
            best = (rank, r, q)
    if best is None:
        return None
    _rank, room, q = best
    cut = [max(q.box[0], living.box[0]), max(q.box[1], living.box[1]), min(q.box[2], living.box[2]), min(q.box[3], living.box[3])]
    if q.kind == "bed":                                             # the bedroom finds another place, or is said to be gone
        spare = next((r for r in _rooms(new, 0) if _Room(r).kind == "office" and min(abs(r["rect"][2] - r["rect"][0]), abs(r["rect"][3] - r["rect"][1])) >= 2.6), None)
        if spare is not None:
            spare["name"] = "Misafir yatak odası"
        else:
            new["unmet"] = [*(new.get("unmet") or []), "galeri boşluğu üst kattan bir yatak odasının yerini aldı"]
    room["name"] = "Galeri boşluğu"
    if cut[2] < q.box[2] - 0.05:                                    # what lies beyond the living room stays floor
        if q.box[2] - cut[2] >= 1.2:
            rooms.append({"name": "Galeri", "rect": [cut[2], q.box[1], q.box[2], q.box[3]]})
        else:
            cut[2] = q.box[2]
    if cut[0] > q.box[0] + 0.05:
        cut[0] = q.box[0]
    if cut[1] > q.box[1] + 0.05 and new.get("floor_footprints", {}).get("1"):      # the floor stands out over the garden: not where it is open
        t = _number(new.get("wall"), 0.25)
        room["rect"] = [cut[0], cut[1], cut[2], q.box[3]]
        foot = union([[(x0 - t, y0 - t), (x1 + t, y0 - t), (x1 + t, y1 + t), (x0 - t, y1 + t)] for x0, y0, x1, y1 in (_Room(r).box for r in rooms)])
        if not foot:
            return None
        if floors > 2:
            new["floor_footprints"].setdefault("2", new["floor_footprints"]["1"])
        new["floor_footprints"]["1"] = [[round(x, 3), round(y, 3)] for x, y in foot]
    elif cut[1] > q.box[1] + 0.05 or cut[3] < q.box[3] - 0.05:
        return None
    room["rect"] = [cut[0], cut[1], cut[2], q.box[3]]
    n = 0                                                           # bedrooms counted again, without a gap
    left = [r for r in rooms if re.fullmatch(r"yatak odasi \d+", _plain(r["name"]))]
    for r in left:
        n += 1
        r["name"] = f"Yatak odası {n}" if len(left) > 1 else "Yatak odası"
    return new
