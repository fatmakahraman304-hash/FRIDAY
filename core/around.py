"""What is around a place, how high it lies and which way the ground falls. OpenStreetMap (Overpass) and Open-Meteo's height service; free, no key.

"Mağusa'da eczane", "ofisin yakınında nalbur", "arsanın eğimi ne tarafa". What nobody has drawn into OpenStreetMap is not found; that is said.
"""
from __future__ import annotations

import json
import math
import threading
import urllib.parse
import urllib.request

from core.world_live import km

# word: (its name, OSM tags; any of them)
KINDS = {
    "eczane": ("eczane", ("amenity=pharmacy",)), "hastane": ("hastane", ("amenity=hospital", "amenity=clinic")), "doktor": ("doktor", ("amenity=doctors", "amenity=clinic")), "dis": ("diş hekimi", ("amenity=dentist",)),
    "veteriner": ("veteriner", ("amenity=veterinary",)), "benzin": ("benzin istasyonu", ("amenity=fuel",)), "sarj": ("elektrikli araç şarjı", ("amenity=charging_station",)), "otopark": ("otopark", ("amenity=parking",)),
    "market": ("market", ("shop=supermarket", "shop=convenience")), "firin": ("fırın", ("shop=bakery",)), "atm": ("ATM", ("amenity=atm", "amenity=bank")), "banka": ("banka", ("amenity=bank",)),
    "kafe": ("kafe", ("amenity=cafe",)), "restoran": ("restoran", ("amenity=restaurant",)), "yemek": ("yemek yeri", ("amenity=restaurant", "amenity=fast_food")), "otel": ("otel", ("tourism=hotel", "tourism=guest_house")),
    "nalbur": ("nalbur / yapı market", ("shop=hardware", "shop=doityourself", "shop=trade")), "kirtasiye": ("kırtasiye", ("shop=stationery",)), "baski": ("baskı ve ozalit", ("shop=copyshop", "craft=printer")),
    "polis": ("polis", ("amenity=police",)), "itfaiye": ("itfaiye", ("amenity=fire_station",)), "okul": ("okul", ("amenity=school",)), "universite": ("üniversite", ("amenity=university",)), "park": ("park", ("leisure=park",)),
    "cami": ("cami", ("amenity=place_of_worship",)), "durak": ("otobüs durağı", ("highway=bus_stop",)), "posta": ("postane", ("amenity=post_office",)), "kargo": ("kargo", ("amenity=post_office", "office=courier")),
    "spor": ("spor salonu", ("leisure=fitness_centre", "leisure=sports_centre")), "berber": ("berber / kuaför", ("shop=hairdresser",)), "belediye": ("belediye", ("amenity=townhall",)), "noter": ("noter", ("office=notary",)),
    "lastik": ("lastikçi", ("shop=tyres",)), "tamir": ("oto tamir", ("shop=car_repair",)), "muze": ("müze", ("tourism=museum",)), "plaj": ("plaj", ("natural=beach",)),
}
_ALIAS = {"petrol": "benzin", "akaryakit": "benzin", "bankamatik": "atm", "yapi market": "nalbur", "hirdavat": "nalbur", "ozalit": "baski", "fotokopi": "baski", "kuafor": "berber", "lokanta": "restoran", "supermarket": "market",
          "bakkal": "market", "klinik": "hastane", "saglik ocagi": "hastane", "ptt": "posta", "kahve": "kafe", "acil": "hastane", "sanayi": "tamir", "gym": "spor", "bus": "durak", "otobus": "durak", "pharmacy": "eczane"}
SERVERS = ("https://overpass-api.de/api/interpreter", "https://z.overpass-api.de/api/interpreter")
PLAN_B = "https://nominatim.openstreetmap.org/search"        # knows the same places, ten at a time: when Overpass is full or shut
_found: list[dict] = []
_lock = threading.Lock()


def kind_of(said: str) -> str:
    from core.turkish import alike, fold
    t = fold(said)
    for w in sorted([*KINDS, *_ALIAS], key=len, reverse=True):
        if any(p == w or p.startswith(w) and len(w) > 3 or alike(p, w) for p in t.split()) or " " in w and w in t:
            return _ALIAS.get(w, w)
    return ""


def last() -> list[dict]:
    with _lock:
        return [dict(r) for r in _found]


def _ask(query: str) -> dict:
    from core import tls
    problem = None
    for url in SERVERS:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": query}).encode(), headers={"User-Agent": "FridayPersonalMap/1.0 (https://github.com/fatmakahraman304-hash/FRIDAY)"})
            with urllib.request.urlopen(req, timeout=12, context=tls.context()) as r:
                js = json.loads(r.read(6_000_000))
            if isinstance(js, dict) and isinstance(js.get("elements"), list):
                return js
        except Exception as exc:                            # noqa: BLE001 - the second server may answer
            problem = exc
    raise problem or OSError("Overpass")


def _from_nominatim(tags: tuple, lat: float, lon: float, reach: float) -> dict:
    """The same answer from the place search, tag by tag, one question a second as it asks."""
    import time

    from core import tls
    dy, dx = reach / 111.2, reach / (111.2 * max(.05, math.cos(math.radians(lat))))
    out = []
    for n, tag in enumerate(tags):
        if n:
            time.sleep(1.1)
        url = PLAN_B + "?" + urllib.parse.urlencode({"q": f"[{tag}]", "format": "jsonv2", "extratags": 1, "limit": 30, "bounded": 1, "viewbox": f"{lon - dx:.5f},{lat + dy:.5f},{lon + dx:.5f},{lat - dy:.5f}"})
        req = urllib.request.Request(url, headers={"User-Agent": "FridayPersonalMap/1.0 (https://github.com/fatmakahraman304-hash/FRIDAY)"})
        with urllib.request.urlopen(req, timeout=15, context=tls.context()) as r:
            for p in json.loads(r.read(2_000_000)):
                try:
                    where = {"type": p.get("osm_type"), "id": p.get("osm_id"), "lat": float(p["lat"]), "lon": float(p["lon"])}
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
                out.append({**where, "tags": {**(p.get("extratags") or {}), **({"name": p["name"]} if p.get("name") else {})}})
    return {"elements": out}


def nearby(kind: str, lat: float, lon: float, within: float = 3.0) -> list[dict]:
    """The nearest first, each with name, km, and what is known of it. Widens once when there is nothing close."""
    name, tags = KINDS[kind]
    for reach in (within, within * 5):
        parts = "".join(f'nwr[{t.split("=")[0]}="{t.split("=")[1]}"](around:{int(reach * 1000)},{lat:.6f},{lon:.6f});' for t in tags)
        try:
            js = _ask(f"[out:json][timeout:20];({parts});out center tags 200;")
        except Exception as exc:                            # noqa: BLE001 - the other service may answer
            print(f"[Yakın] Overpass: {type(exc).__name__}")
            js = _from_nominatim(tags, lat, lon, reach)
        rows, seen = [], set()
        for e in js["elements"]:
            at, t = (e.get("center") or e), e.get("tags") or {}
            try:
                y, x = float(at["lat"]), float(at["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            title = str(t.get("name:tr") or t.get("name") or t.get("brand") or t.get("operator") or name.capitalize())[:80]
            key = (title, round(y, 3), round(x, 3))
            if key in seen or not (abs(y) <= 90 and abs(x) <= 180) or kind == "cami" and t.get("religion") not in (None, "muslim"):
                continue
            seen.add(key)
            d = km(lat, lon, y, x)
            street = " ".join(v for v in (t.get("addr:street"), t.get("addr:housenumber")) if v)
            lines = [f"{far(d)} uzakta"] + [f"{label}{v}"[:120] for label, v in (("", street), ("saat: ", t.get("opening_hours")), ("tel: ", t.get("phone") or t.get("contact:phone"))) if v]
            rows.append({"id": f"{e.get('type', 'n')}{e.get('id')}", "lat": y, "lon": x, "title": title, "km": d, "lines": lines})
        if rows:
            rows.sort(key=lambda r: r["km"])
            with _lock:
                _found[:] = rows[:40]
            return rows
    return []


def far(d: float) -> str:
    return f"{round(d * 100) * 10} m" if d < 1 else f"{d:.1f} km".replace(".", ",")


def told(kind: str, rows: list[dict], place: str) -> str:
    name = KINDS[kind][0]
    if not rows:
        return f"{place} çevresinde haritada kayıtlı {name} yok. OpenStreetMap'te eksik olabilir; web'de aramayı öner."
    return f"{place} çevresinde en yakın {name}:\n" + "\n".join(f"- {r['title']}, {', '.join(r['lines'])}" for r in rows[:6]) + (
        "\nNöbetçi eczane bilgisi haritada yok; o gün için web'de ara." if kind == "eczane" else "") + "\nUzaklık kuş uçuşu."


SIDES = ("kuzeye", "kuzeydoğuya", "doğuya", "güneydoğuya", "güneye", "güneybatıya", "batıya", "kuzeybatıya")


def ground(lat: float, lon: float, reach: float = 100.0) -> dict:
    """Height of the point, and the plane through nine heights around it: how steep, falling which way. The service's own grid is about 90 m."""
    from core import open_data
    dy, dx = reach / 111_200, reach / (111_200 * max(.05, math.cos(math.radians(lat))))
    grid = [(j, i) for j in (-1, 0, 1) for i in (-1, 0, 1)]
    js = open_data._get("https://api.open-meteo.com/v1/elevation?" + urllib.parse.urlencode({"latitude": ",".join(f"{lat + j * dy:.6f}" for j, _i in grid), "longitude": ",".join(f"{lon + i * dx:.6f}" for _j, i in grid)}))
    z = [float(v) for v in js["elevation"]]
    if len(z) != 9 or not all(math.isfinite(v) for v in z):
        raise open_data.BadAnswer(open_data.BadAnswer.TEXT)
    east = sum(v * i for v, (_j, i) in zip(z, grid)) / 6 / reach
    north = sum(v * j for v, (j, _i) in zip(z, grid)) / 6 / reach
    slope = math.hypot(east, north) * 100
    return {"height": z[4], "slope": slope, "falls": math.degrees(math.atan2(-east, -north)) % 360, "low": min(z), "high": max(z), "reach": reach}


def ground_told(g: dict, place: str) -> str:
    text = f"{place}: denizden yaklaşık {round(g['height'])} m yüksekte. "
    if g["slope"] < 1:
        text += "Çevresi neredeyse düz."
    else:
        text += f"Arazi {SIDES[int((g['falls'] + 22.5) // 45) % 8]} doğru alçalıyor, ortalama %{g['slope']:.0f} eğimle"
        text += f"; {round(2 * g['reach'])} m içinde {round(g['high'] - g['low'])} m kot farkı var."
        text += " Güneşe bakan yamaç." if 112 <= g["falls"] <= 248 and g["slope"] >= 5 else ""
    return text + " Bu 90 metrelik uydu ızgarasından; projede haritacının kotlarını kullan."
