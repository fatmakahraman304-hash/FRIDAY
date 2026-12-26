"""The way between two places for normal_map action=route (a helper, not a tool of its own); no live traffic."""
from __future__ import annotations

import json
import math
import os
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


def route(start: dict, end: dict, way: str = "car") -> dict:
    coords = f"{start['lon']},{start['lat']};{end['lon']},{end['lat']}"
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
    if len(points) > 4000:                                  # enough for the eye, light for the page
        step = len(points) // 4000 + 1
        points = points[::step] + [points[-1]]
    return {"points": points, "distance": length, "duration": seconds, "start": _short(start["name"]), "end": _short(end["name"]), "way": way,
            "words": f"{distance(length)}, {WAYS[way][0]} {duration(seconds)}"}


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
    try:
        got = route(a, b, way)
    except ValueError as exc:
        air = km(a["lat"], a["lon"], b["lat"], b["lon"])
        return f"{exc} Kuş uçuşu {air:.0f} km." + (" Arada deniz olabilir." if air > 30 else "")
    except Exception as exc:                                # noqa: BLE001 - said, not hidden
        return f"status=failed Yol servisine ulaşılamadı ({type(exc).__name__}). Birazdan yeniden dene."
    if callable(getattr(player, "show_route", None)):
        player.show_route(got)
    return (f"{got['start']} → {got['end']}: {got['words']}. Yol dünya ekranında çizildi. Mesafeyi ve süreyi söyle; "
            "sürenin canlı trafiği içermediğini yalnız sorarsa ya da yola çıkacaksa belirt.")
