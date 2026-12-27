"""What happens on Earth right now, for the globe: earthquakes, aircraft and nature's events, from free public feeds without a key.

Earthquakes  EMSC (seismicportal.eu), or USGS when it does not answer
Aircraft     adsb.lol around the place on the screen, OpenSky for the whole Earth
Events       NASA EONET: fires, storms, volcanoes, floods that are going on

Each returns plain rows the page can draw: {"id", "lat", "lon", "title", "lines", …}. Nothing about the owner is sent but the
middle of the map, and that only while the aircraft layer is on.
"""
from __future__ import annotations

import json
import math
import threading
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen

AGENT = {"User-Agent": "FridayPersonalMap/1.0 (https://github.com/fatmakahraman304-hash/FRIDAY)"}
_lock = threading.Lock()
_kept: dict[str, tuple[float, list]] = {}


def _get(url: str, most: int = 12_000_000):
    with urlopen(Request(url, headers=AGENT), timeout=15) as r:       # noqa: S310 - fixed https addresses below
        return json.loads(r.read(most))


def _fresh(key: str, seconds: float, make) -> list:
    """The rows asked for a moment ago are given again: the feeds are free because nobody hammers them."""
    with _lock:
        at, rows = _kept.get(key, (-math.inf, []))
        if time.monotonic() - at < seconds:
            return rows
    rows = make()
    with _lock:
        if len(_kept) > 40:
            _kept.clear()
        _kept[key] = (time.monotonic(), rows)
    return rows


def _point(lat, lon) -> tuple[float, float] | None:
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    return (lat, lon) if math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180 else None


def km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    """Distance as the crow flies."""
    p, q = math.radians(a_lat), math.radians(b_lat)
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b_lon - a_lon) / 2) ** 2
    return 12742 * math.asin(min(1.0, math.sqrt(h)))


def _number(x: float, digits: int = 0) -> str:
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def ago(when: float, now: float | None = None) -> str:
    minutes = max(0, ((time.time() if now is None else now) - when) / 60)
    return "az önce" if minutes < 2 else f"{minutes:.0f} dakika önce" if minutes < 90 else f"{minutes / 60:.0f} saat önce" if minutes < 48 * 60 \
        else f"{minutes / 1440:.0f} gün önce"


# ── earthquakes ──────────────────────────────────────────────────────────────

_REGIONS = {
    "CYPRUS REGION": "Kıbrıs çevresi", "WESTERN TURKEY": "Batı Türkiye", "CENTRAL TURKEY": "Orta Türkiye", "EASTERN TURKEY": "Doğu Türkiye",
    "TURKEY": "Türkiye", "TURKEY-SYRIA BORDER REGION": "Türkiye–Suriye sınırı", "TURKEY-IRAN BORDER REGION": "Türkiye–İran sınırı",
    "NEAR THE COAST OF WESTERN TURKEY": "Batı Türkiye kıyısı", "NEAR THE COAST OF SOUTHERN TURKEY": "Güney Türkiye kıyısı",
    "NEAR THE SOUTH COAST OF TURKEY": "Güney Türkiye kıyısı", "DODECANESE ISLANDS, GREECE": "Oniki Ada", "DODECANESE IS.-TURKEY BORDER REG": "Oniki Ada–Türkiye arası",
    "AEGEAN SEA": "Ege Denizi", "CRETE, GREECE": "Girit", "GREECE": "Yunanistan", "SOUTHERN GREECE": "Güney Yunanistan", "BLACK SEA": "Karadeniz",
    "EASTERN MEDITERRANEAN SEA": "Doğu Akdeniz", "CENTRAL MEDITERRANEAN SEA": "Orta Akdeniz", "SYRIA": "Suriye", "LEBANON - SYRIA REGION": "Lübnan–Suriye",
    "ISRAEL": "İsrail", "DEAD SEA REGION": "Lut Gölü çevresi", "EGYPT": "Mısır", "WESTERN IRAN": "Batı İran", "SOUTHERN IRAN": "Güney İran", "IRAN-IRAQ BORDER REGION": "İran–Irak sınırı",
    "CAUCASUS REGION, RUSSIA": "Kafkasya", "GEORGIA (SAK'ART'VELO)": "Gürcistan", "AZERBAIJAN": "Azerbaycan", "ROMANIA": "Romanya", "ALBANIA": "Arnavutluk",
    "SOUTHERN ITALY": "Güney İtalya", "CENTRAL ITALY": "Orta İtalya", "NEAR EAST COAST OF HONSHU, JAPAN": "Japonya, Honşu açıkları",
}


def _quake(uid, lat, lon, mag, depth, when, where) -> dict | None:
    at = _point(lat, lon)
    try:
        mag, depth, when = float(mag), abs(float(depth or 0)), float(when)
    except (TypeError, ValueError):
        return None
    if at is None or not all(map(math.isfinite, (mag, depth, when))):
        return None
    where = _REGIONS.get(str(where).upper().replace("TÜRKIYE", "TURKEY"), str(where).title() if str(where).isupper() else str(where))[:80]
    return {"id": f"d{uid}", "lat": at[0], "lon": at[1], "size": mag, "when": when, "depth": depth, "title": where,
            "lines": [f"Büyüklük {_number(mag, 1)}", f"{_number(depth)} km derinde", ago(when)]}


def quakes(hours: float = 24.0, smallest: float = 2.5) -> list[dict]:
    """Earthquakes of the last hours, newest first."""
    def emsc():
        since = datetime.fromtimestamp(time.time() - hours * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        data = _get(f"https://www.seismicportal.eu/fdsnws/event/1/query?format=json&limit=1500&minmag={smallest}&start={since}")
        for f in data.get("features") or ():
            p = f.get("properties") or {}
            try:
                when = datetime.fromisoformat(str(p.get("time")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            yield _quake(p.get("unid") or f.get("id"), p.get("lat"), p.get("lon"), p.get("mag"), p.get("depth"), when, p.get("flynn_region") or "")

    def usgs():
        data = _get("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/" + ("2.5_day" if hours <= 24 else "2.5_week") + ".geojson")
        for f in data.get("features") or ():
            p, c = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or (None, None, 0)
            yield _quake(f.get("id"), c[1], c[0], p.get("mag"), c[2] if len(c) > 2 else 0, (p.get("time") or 0) / 1000, p.get("place") or "")

    def make():
        for source in (emsc, usgs):
            try:
                rows = [q for q in source() if q and q["size"] >= smallest and time.time() - q["when"] < hours * 3600]
            except Exception as exc:                        # noqa: BLE001 - the other one may answer
                print(f"[Dünya] {source.__name__}: {type(exc).__name__}")
                continue
            if rows:
                return sorted(rows, key=lambda q: -q["when"])
        raise ConnectionError("Deprem servislerine ulaşılamadı.")
    return _fresh(f"quakes {hours} {smallest}", 120, make)


# ── aircraft ─────────────────────────────────────────────────────────────────

def _plane(uid, call, lat, lon, heading, metres, kmh, kind="", country="") -> dict | None:
    at = _point(lat, lon)
    if at is None:
        return None

    def number(v):
        try:
            v = float(v)
            return v if math.isfinite(v) else 0.0
        except (TypeError, ValueError):
            return 0.0
    heading, metres, kmh = number(heading), number(metres), number(kmh)
    call = str(call or "").strip()[:10] or "Adsız uçak"
    return {"id": f"u{uid}", "lat": at[0], "lon": at[1], "heading": heading % 360, "alt": max(0.0, metres), "speed": max(0.0, kmh), "title": call,
            "lines": [x for x in (str(kind)[:12], str(country)[:30], f"{_number(metres)} m yükseklikte" if metres else "", f"{_number(kmh)} km/sa" if kmh else "") if x]}


def planes(lat: float = 35.0, lon: float = 33.0, wide: bool = False) -> list[dict]:
    """Aircraft in the air: within 460 km of a place, or over the whole Earth."""
    def around():
        data = _get(f"https://api.adsb.lol/v2/point/{lat:.2f}/{lon:.2f}/250")
        for a in data.get("ac") or ():
            if a.get("alt_baro") != "ground":
                feet = a.get("alt_geom") or a.get("alt_baro") or 0
                yield _plane(a.get("hex"), a.get("flight") or a.get("r"), a.get("lat"), a.get("lon"), a.get("track") or a.get("true_heading"),
                             feet * .3048 if isinstance(feet, (int, float)) else 0, (a.get("gs") or 0) * 1.852, a.get("t") or "")

    def everywhere():
        box = "" if wide else f"?lamin={max(-90, lat - 4):.1f}&lomin={max(-180, lon - 5):.1f}&lamax={min(90, lat + 4):.1f}&lomax={min(180, lon + 5):.1f}"
        for s in _get("https://opensky-network.org/api/states/all" + box).get("states") or ():
            if len(s) > 10 and not s[8]:
                yield _plane(s[0], s[1], s[6], s[5], s[10], s[7], (s[9] or 0) * 3.6, "", s[2] or "")

    def make():
        for source in (everywhere,) if wide else (around, everywhere):
            try:
                rows = [p for p in source() if p]
            except Exception as exc:                        # noqa: BLE001 - the other one may answer
                print(f"[Dünya] uçaklar, {source.__name__}: {type(exc).__name__}")
                continue
            return rows
        raise ConnectionError("Uçuş servislerine ulaşılamadı.")
    return _fresh("planes wide" if wide else f"planes {lat:.1f} {lon:.1f}", 240 if wide else 9, make)


# ── fires, storms, volcanoes ─────────────────────────────────────────────────

_EVENTS = {"wildfires": "Orman yangını", "severeStorms": "Fırtına", "volcanoes": "Yanardağ", "floods": "Sel", "seaLakeIce": "Buz kütlesi", "landslides": "Heyelan",
           "drought": "Kuraklık", "dustHaze": "Toz ve pus", "snow": "Kar", "tempExtremes": "Aşırı sıcaklık", "waterColor": "Su rengi", "manmade": "İnsan kaynaklı"}


def events() -> list[dict]:
    """What nature is doing now, by NASA's list."""
    def make():
        rows = []
        for e in _get("https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=400&days=30").get("events") or ():
            kind = str(((e.get("categories") or [{}])[0]).get("id") or "")
            spots = [g for g in e.get("geometry") or () if g.get("type") == "Point" and len(g.get("coordinates") or ()) >= 2]
            if not spots or kind == "earthquakes":
                continue
            lon, lat = spots[-1]["coordinates"][:2]
            at = _point(lat, lon)
            if at is None:
                continue
            try:
                when = datetime.fromisoformat(str(spots[-1].get("date")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                when = time.time()
            name = str(e.get("title") or "").removeprefix("Wildfire ").removeprefix("Prescribed Fire ")[:80]
            rows.append({"id": f"o{e.get('id')}", "lat": at[0], "lon": at[1], "kind": kind, "title": name, "when": when,
                         "lines": [_EVENTS.get(kind, "Doğa olayı"), f"son bilgi {ago(when)}"]})
        return rows
    return _fresh("events", 1800, make)


# ── in words, for the voice ──────────────────────────────────────────────────

def near(rows: list[dict], lat: float, lon: float, within: float) -> list[dict]:
    """The rows within some kilometres, nearest first, each with its distance in "km"."""
    out = [{**r, "km": km(lat, lon, r["lat"], r["lon"])} for r in rows]
    return sorted((r for r in out if r["km"] <= within), key=lambda r: r["km"])


def quakes_told(rows: list[dict], place: str = "") -> str:
    if not rows:
        return f"Son 24 saatte {place or 'orada'} çevresinde 2,5'ten büyük deprem yok."
    big = max(rows, key=lambda q: q["size"])
    head = f"Son 24 saatte {f'{place} çevresinde ' if place else 'dünyada '}{len(rows)} deprem oldu. En büyüğü {_number(big['size'], 1)}: {big['title']}, {ago(big['when'])}."
    last = rows[:6] if not place else sorted(rows, key=lambda q: -q["when"])[:6]
    return head + "\nSon olanlar:\n" + "\n".join(f"- {_number(q['size'], 1)} · {q['title']} · {ago(q['when'])} · {_number(q['depth'])} km derinde" for q in last)


def planes_told(rows: list[dict], place: str) -> str:
    if not rows:
        return f"Şu an {place} üzerinde görünen uçak yok."
    return f"Şu an {place} çevresinde {len(rows)} uçak var. En yakındakiler:\n" + "\n".join(
        f"- {p['title']} ({', '.join(p['lines'])}) · {_number(p['km'])} km uzakta" for p in rows[:6])
