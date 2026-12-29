"""The world for a film (video_engine/src/World.jsx): real borders, flags and the way from a country's code to its place on the picture.

Borders are Natural Earth's (public domain), flags those of flag-icons (MIT), packed in video_engine/dunya.zip with their licences. A
model names only codes, places and values; what lies outside the country it is said to be in is left out, never drawn wrong.
"""
from __future__ import annotations

import functools
import json
import math
import re
import zipfile
from pathlib import Path

PACK = Path(__file__).resolve().parent.parent / "video_engine" / "dunya.zip"
HATS = ("kalpak", "fur", "skullcap", "wool", "beret", "brim", "top", "turban", "crown")
_COLOURS = ("#e4573d", "#3f9be0", "#3fae6a", "#f0a92e", "#9a5fd0", "#2bb8b0", "#e06aa0", "#8aa83a", "#5f74e0", "#d0813c")


@functools.lru_cache(maxsize=1)
def countries() -> dict[str, dict]:
    with zipfile.ZipFile(PACK) as z:
        return json.loads(z.read("ulkeler.json"))


@functools.lru_cache(maxsize=1)
def flags() -> frozenset:
    with zipfile.ZipFile(PACK) as z:
        return frozenset(n[7:-4] for n in z.namelist() if n.startswith("bayrak/"))


def code(v) -> str:
    """The country a model means, by code or name; "" when there is none with a flag."""
    from core.turkish import fold
    v = str(v or "").strip()
    low = {"uk": "gb", "en": "gb", "trnc": "kktc"}.get(v.lower(), v.lower())
    if low in flags() and low in countries():
        return low
    said = fold(v).lower()
    return next((k for k, c in countries().items() if k in flags() and said and said in (fold(c["tr"]).lower(), c["en"].lower())), "")


def name(iso: str, turkish: bool = True) -> str:
    return countries()[iso]["tr" if turkish else "en"]


def flat(lon: float, lat: float) -> tuple[float, float]:
    """Mercator, in degrees of longitude; y grows downwards."""
    lat = max(-60.0, min(83.5, lat))
    return lon, -math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def _rings(iso: str) -> list[list[tuple[float, float]]]:
    return [list(zip(r[::2], r[1::2])) for r in countries()[iso]["r"]]


def _size(r) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))) / 2


def _in(p, r) -> bool:
    x, y, inside = p[0], p[1], False
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def holds(iso: str, lat: float, lon: float, slack: float = 0.35) -> bool:
    """Does this place lie in that country? A coast is drawn a little roughly, so its harbours count too."""
    rings = _rings(iso)
    return any(_in((lon, lat), r) for r in rings) or any(abs(x - lon) < slack and abs(y - lat) < slack for r in rings for x, y in r)


@functools.lru_cache(maxsize=512)
def box(iso: str) -> tuple[float, float, float, float]:
    """(centre x, centre y, width, height) of the country itself, without its islands far away."""
    rows = sorted(((_size(r), r) for r in _rings(iso)), key=lambda x: -x[0])
    big = rows[0][1]
    bx = sum(p[0] for p in big) / len(big)
    pts = [flat(*p) for s, r in rows if s >= rows[0][0] * 0.08 and abs(sum(p[0] for p in r) / len(r) - bx) < 60 for p in r]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)


@functools.lru_cache(maxsize=512)
def colour(iso: str) -> str:
    """The strongest colour of its flag that can be seen on a dark map; "" when there is none."""
    with zipfile.ZipFile(PACK) as z:
        found = re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", z.read(f"bayrak/{iso}.svg").decode("utf-8"))[:60]
    best = ("", 0.0)
    for c in found:
        c = "".join(x * 2 for x in c) if len(c) == 3 else c
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
        strong = (max(r, g, b) - min(r, g, b)) / 255 * min(1.0, (0.35 * r + 0.55 * g + 0.1 * b) / 70)
        if strong > best[1] + 0.08:
            best = (f"#{c.lower()}", strong)
    return best[0] if best[1] > 0.3 else ""


def _path(iso: str, fine: bool) -> str:
    out, step = [], 0.05 if fine else 0.22
    for r in _rings(iso):
        if not fine and _size(r) < 0.12:
            continue
        pts = [flat(*p) for p in r]
        kept = [pts[0]]
        for p in pts[1:]:
            if abs(p[0] - kept[-1][0]) + abs(p[1] - kept[-1][1]) >= step:
                kept.append(p)
        if len(kept) > 2:
            out.append("M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in kept) + "Z")
    return "".join(out)


def view(show: list[str], pins: list[dict], tall: bool) -> list[float]:
    """[x, y, width] of the piece of the world on which all of them are seen."""
    boxes = [box(i) for i in show]
    x0 = min([b[0] - b[2] / 2 for b in boxes] + [p["x"] for p in pins])
    x1 = max([b[0] + b[2] / 2 for b in boxes] + [p["x"] for p in pins])
    y0 = min([b[1] - b[3] / 2 for b in boxes] + [p["y"] for p in pins])
    y1 = max([b[1] + b[3] / 2 for b in boxes] + [p["y"] for p in pins])
    shape = 1.95 if tall else 4.0                                      # width to height of the part that nothing covers
    wide = max((x1 - x0) * 1.2, (y1 - y0) * 1.12 * shape, 9.0)
    return [round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3), round(min(wide, 330.0), 3)]


def fit(sc: dict, raw: dict, by: dict[str, dict], number, words) -> bool:
    """One kind=map scene out of what a model wrote; False when nothing of it can be shown."""
    listed = raw.get("show") if isinstance(raw.get("show"), list) else []
    balls = [c for c in by.values() if c.get("iso")]
    seen = [str(x).lower() for x in (raw.get("balls") if isinstance(raw.get("balls"), list) else [])]
    here = [c for c in balls if c["id"] in seen or c["iso"] in seen or any(x["who"] == c["id"] for x in sc["lines"])][:6]
    show = [i for i in dict.fromkeys([code(x) for x in listed] + [c["iso"] for c in here]) if i][:14]
    if not show:
        return False
    pins = []
    for p in raw.get("pins") if isinstance(raw.get("pins"), list) else []:
        iso = code(p.get("iso")) if isinstance(p, dict) else ""
        try:
            lat, lon = float(p["lat"]), float(p["lon"])
        except (TypeError, ValueError, KeyError):
            continue
        if iso in show and words(p.get("name"), 24) and holds(iso, lat, lon):
            x, y = flat(lon, lat)
            pins.append({"iso": iso, "name": words(p["name"], 24), "x": round(x, 3), "y": round(y, 3), "lat": lat, "lon": lon, "at": 0.8})
    values = [{"iso": code(v.get("iso")), "text": words(v.get("text"), 16), "at": 0.8} for v in (raw.get("values") if isinstance(raw.get("values"), list) else []) if isinstance(v, dict) and code(v.get("iso")) in show and words(v.get("text"), 16)]
    sc.update(show=show, pins=pins[:8], values=values[:10], balls=[{"id": c["id"], "iso": c["iso"], "name": c["name"], "hat": c.get("hat", ""), "mood": "normal"} for c in here])
    for x in sc["lines"]:
        x["iso"] = by[x["who"]]["iso"] if x["who"] in by and by[x["who"]].get("iso") else x.get("iso", "")
    return True


def direct(film: dict, public: Path, tall: bool) -> None:
    """Once the voices gave the lines their time: what appears when, and the piece of the world each scene needs."""
    scenes = [s for s in film["scenes"] if s["kind"] == "map"]
    if not scenes:
        return
    shown = list(dict.fromkeys(i for s in scenes for i in s["show"]))
    balls = {b["iso"] for s in scenes for b in s["balls"]} | {c["iso"] for c in film["cast"] if c.get("iso")}
    last = None
    for sc in film["scenes"]:
        if sc["kind"] != "map":
            last = None
            continue
        sc["view"] = view(sc["show"], sc["pins"], tall)
        sc["before"], last = last, sc["view"]
        for rows in (sc["pins"], sc["values"]):
            for i, x in enumerate(rows):
                line = next((q for q in sc["lines"] if q.get("iso") == x["iso"]), None)
                x["at"] = round(line["from"] + 0.15 if line else 0.8 + i * max(0.35, (sc["dur"] - 2.2) / max(1, len(rows))), 2)
        half = sc["view"][2] * 0.9 * (1.5 if tall else 1.0)
        near = [sc["view"], *([sc["before"]] if sc["before"] else [])]
        sc["land"] = [i for i in countries() if any(abs(box(i)[0] - v[0]) < half + box(i)[2] / 2 and abs(box(i)[1] - v[1]) < half + box(i)[3] / 2 for v in near)]
        for b in sc["balls"]:
            b["flag"] = f"bayrak-{b['iso']}.svg"
    used, colours = set(), {}
    for i, iso in enumerate(shown):
        c = colour(iso)
        colours[iso] = c if c and c not in used else next((x for x in _COLOURS[i % 10:] + _COLOURS[:i % 10] if x not in used), "#3f9be0")
        used.add(colours[iso])
    film["world"] = {"paths": {i: _path(i, i in shown) for i in dict.fromkeys(shown + [i for s in scenes for i in s["land"]])}, "boxes": {i: [round(v, 3) for v in box(i)] for i in shown}, "colours": colours}
    with zipfile.ZipFile(PACK) as z:
        for iso in balls:
            (public / f"bayrak-{iso}.svg").write_bytes(z.read(f"bayrak/{iso}.svg"))
    stars = [c for c in film["cast"] if c.get("iso")][:3]
    if stars:
        film["cover"].update(balls=[{"flag": f"bayrak-{c['iso']}.svg", "hat": c.get("hat", "")} for c in stars], actor=None)
