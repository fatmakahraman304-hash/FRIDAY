"""The way between two places for normal_map action=route (a helper, not a tool of its own); no live traffic."""
from __future__ import annotations

import json
import math
import os
import re
from urllib.request import Request, urlopen

from core.world_live import km

WAYS = {"car": ("arabayla", "routed-car"), "foot": ("yürüyerek", "routed-foot"), "bike": ("bisikletle", "routed-bike")}


def _way(text) -> str:
    text = str(text or "").strip().casefold()
    return "foot" if text.startswith(("foot", "walk", "yür", "yaya")) else "bike" if text.startswith(("bi", "cycl")) else "car"


def duration(seconds: float) -> str:
    """"1 saat 9 dakika"."""
    minutes = max(1, round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    return " ".join(x for x in (f"{hours} saat" if hours else "", f"{minutes} dakika" if minutes else "") if x)


def distance(metres: float) -> str:
    return f"{metres / 1000:.0f} km" if metres >= 10_000 else f"{metres / 1000:.1f} km".replace(".", ",") if metres >= 1000 else f"{metres:.0f} metre"


def route(start: dict, end: dict, way: str = "car", stops: list[dict] | None = None) -> dict:
    coords = ";".join(f"{p['lon']},{p['lat']}" for p in (start, *(stops or []), end))
    own = (os.environ.get("FRIDAY_ROUTER_URL") or "").rstrip("/")
    bases = [own] if own else [f"https://routing.openstreetmap.de/{WAYS[way][1]}"] + (["https://router.project-osrm.org"] if way == "car" else [])
    data, last = None, None
    for base in bases:
        try:
            with urlopen(Request(base + "/route/v1/driving/" + coords + "?overview=full&geometries=geojson", headers={"User-Agent": "FridayPersonalMap/1.0"}), timeout=15) as r:
                data = json.loads(r.read(8_000_000))
            break
        except Exception as exc:                            # noqa: BLE001 - the second server may answer
            last = exc
    if data is None:
        raise last or OSError("rota servisi")
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError("Bu iki yer arasında yol bulunamadı.")
    got = data["routes"][0]
    points = got["geometry"]["coordinates"]
    if not 2 <= len(points) <= 200_000:
        raise ValueError("Yol çizgisi okunamadı.")
    for lon, lat in points:
        if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("Yol çizgisi okunamadı.")
    length, seconds = float(got["distance"]), float(got["duration"])
    if not all(math.isfinite(v) and v >= 0 for v in (length, seconds)):
        raise ValueError("Yolun uzunluğu okunamadı.")
    points = _light(points)
    legs = [(float(x.get("distance") or 0), float(x.get("duration") or 0)) for x in got.get("legs") or [] if isinstance(x, dict)]
    return {"points": points, "legs": legs, "distance": length, "duration": seconds, "start": _short(start["name"]), "end": _short(end["name"]), "way": way,
            "words": f"{distance(length)}, {WAYS[way][0]} {duration(seconds)}"}


def _light(points: list, most: int = 1500) -> list:
    """The same line for the eye with far fewer points: what lies within a few metres of the straight way between its neighbours
    goes, more generously until few enough are left. Every bend stays, unlike with "every third point"."""
    if len(points) <= 400:
        return points
    if len(points) > 6000:
        step = len(points) // 6000 + 1
        points = points[::step] + [points[-1]]
    wide = max(max(p[0] for p in points) - min(p[0] for p in points), max(p[1] for p in points) - min(p[1] for p in points))
    near = max(2e-5, wide / 12000)
    while True:
        keep, todo = {0, len(points) - 1}, [(0, len(points) - 1)]
        while todo:
            a, b = todo.pop()
            (x0, y0), (x1, y1) = points[a][:2], points[b][:2]
            dx, dy = x1 - x0, y1 - y0
            size, far, at = math.hypot(dx, dy), 0.0, 0
            for i in range(a + 1, b):
                x, y = points[i][0] - x0, points[i][1] - y0
                d = abs(dx * y - dy * x) / size if size else math.hypot(x, y)
                if d > far:
                    far, at = d, i
            if far > near:
                keep.add(at)
                todo += [(a, at), (at, b)]
        if len(keep) <= most:
            return [points[i] for i in sorted(keep)]
        near *= 1.6


def _short(name: str) -> str:
    """"Gazimağusa, Gazimağusa Kazası, Kuzey Kıbrıs…" → "Gazimağusa"."""
    return str(name).split(",")[0].strip()[:60]


def pair(starts: list[dict], ends: list[dict]) -> tuple[dict, dict]:
    """The two that are meant: names repeat over the world ("Lefke", "Girne"), and the ones asked together lie near each other.
    The first answers win unless others are much nearer."""
    def cost(i, a, j, b):
        return km(a["lat"], a["lon"], b["lat"], b["lon"]) + 250 * (i + j)
    return min(((a, b) for a in starts for b in ends), key=lambda ab: cost(starts.index(ab[0]), ab[0], ends.index(ab[1]), ab[1]))


def start(parameters: dict, player=None) -> str:
    """Finds the way, draws it on the globe and gives its length and time back to be said."""
    from plugins.normal_map import find
    origin, target = str(parameters.get("origin") or "").strip(), str(parameters.get("destination") or "").strip()
    if not origin or not target or max(len(origin), len(target)) > 500:
        return "status=ask Nereden nereye? Kullanıcıya eksik olanı sor; bulunduğu yeri IP'den tahmin etme."
    way = _way(parameters.get("way"))
    try:
        starts, ends = find(origin), find(target)
    except Exception as exc:                                # noqa: BLE001 - no internet, or the service is busy
        return f"status=failed Yer arama servisine ulaşılamadı ({type(exc).__name__}). Birazdan yeniden dene."
    if not starts or not ends:
        return f"'{origin if not starts else target}' haritada bulunamadı; şehri ya da ülkeyi de söyle."
    a, b = pair(starts, ends)
    named = [s.strip() for s in re.split(r"\s*;\s*", str(parameters.get("stops") or "")) if s.strip()][:8]
    stops = []
    try:
        for name in named:
            hits = find(name)
            if not hits:
                return f"'{name}' haritada bulunamadı; şehri ya da ülkeyi de söyle."
            # the one that lies best on the way
            stops.append(min(hits, key=lambda h: km(a["lat"], a["lon"], h["lat"], h["lon"]) + km(h["lat"], h["lon"], b["lat"], b["lon"])))
    except Exception as exc:                                # noqa: BLE001
        return f"status=failed Yer arama servisine ulaşılamadı ({type(exc).__name__}). Birazdan yeniden dene."
    try:
        got = route(a, b, way, stops) if stops else route(a, b, way)
    except ValueError as exc:
        air = km(a["lat"], a["lon"], b["lat"], b["lon"])
        return f"{exc} Kuş uçuşu {air:.0f} km." + (" Arada deniz olabilir." if air > 30 else "")
    except Exception as exc:                                # noqa: BLE001 - said, not hidden
        return f"status=failed Yol servisine ulaşılamadı ({type(exc).__name__}). Birazdan yeniden dene."
    if callable(getattr(player, "show_route", None)):
        player.show_route(got)
    return (f"{' → '.join([got['start'], *(_short(s['name']) for s in stops), got['end']])}: {got['words']}.{_parts(got, a, stops, b)}{_plan(got, parameters, way)} Yol dünya ekranında çizildi. Mesafeyi ve süreyi söyle; "
            "sürenin canlı trafiği içermediğini yalnız sorarsa ya da yola çıkacaksa belirt.")


def _parts(got: dict, a: dict, stops: list[dict], b: dict) -> str:
    names = [_short(p["name"]) for p in (a, *stops, b)]
    legs = got.get("legs") or []
    return "" if not stops or len(legs) != len(names) - 1 else " Arası: " + "; ".join(f"{x} – {y} {distance(m)}, {duration(s)}" for x, y, (m, s) in zip(names, names[1:], legs)) + "."


def _plan(got: dict, p: dict, way: str) -> str:
    """When to leave, and what the petrol comes to; only when asked."""
    from datetime import datetime, timedelta

    from core import turkish as tr
    out = ""
    if p.get("arrive"):
        clock = tr.clock(str(p["arrive"]))
        if clock:
            there = datetime.combine(datetime.now().date(), datetime.strptime(clock, "%H:%M").time())
            margin = max(5, round(got["duration"] / 60 * .15 / 5) * 5) if way == "car" else 5
            go = there - timedelta(seconds=got["duration"]) - timedelta(minutes=margin)
            go -= timedelta(minutes=go.minute % 5)
            out += f" {tr.at(clock)} orada olmak için {go:%H:%M} gibi çık ({margin} dakika pay koydum)."
    if way == "car" and (p.get("fuel_price") or p.get("litres_100")):
        try:
            per, price = float(p.get("litres_100") or 7), float(p.get("fuel_price") or 0)
        except (TypeError, ValueError):
            return out
        if 1 <= per <= 60 and 0 <= price < 10_000:
            litres = got["distance"] / 1000 * per / 100
            out += f" 100 km'de {per:g} litreyle {litres:.1f} litre yakar".replace(".", ",") + (", yaklaşık " + f"{round(litres * price):,}".replace(",", ".") + " tutar" if price else "") + "."
    return out
