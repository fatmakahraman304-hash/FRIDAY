"""A piece of land from a map: the KML or GeoJSON that the land registry's parcel query (TKGM Parsel Sorgu), Google Earth or a surveyor gives, and
GPX tracks. Turned into metres on the ground, so that an area can be told and a house designed on it.

    read(path)         -> [Land(name, rings, about, line)]      rings: corners as (east, north) on the map, the outer one first
    metres(ring)       -> ([(x, y) in metres, y north, the middle at 0, 0], (lon, lat) of the middle)
    parcel(lands)      -> corners in metres when it is certain which one is meant, else []
    report(path)       drawing(land)                            drawing: core.arch_drawings, for DXF and PNG

Degrees are taken on the WGS84 ellipsoid (a transverse Mercator about the parcel itself, so nothing is stretched). GeoError carries a sentence.
"""
from __future__ import annotations

import json
import math
import re
import zipfile
from pathlib import Path
from typing import NamedTuple

from core.swallowed import note as _swallowed

KINDS = {".kml", ".kmz", ".geojson", ".gpx"}
MOST_BYTES, MOST_LANDS, MOST_POINTS = 60_000_000, 20_000, 200_000
_A, _F = 6378137.0, 1 / 298.257223563


class GeoError(ValueError):
    pass


class Land(NamedTuple):
    name: str
    rings: list                                     # [[(lon, lat) or (east, north), …], hole, …]; a line has one ring that is not closed
    about: dict
    line: bool = False


# ── reading ───────────────────────────────────────────────────────────────────
def _numbers(text: str) -> list[tuple[float, float]]:
    """"33.3,35.1,0 33.4,35.1,0" — tabs and new lines between them as well."""
    out = []
    for m in re.finditer(r"([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)\s*,\s*([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)(?:\s*,\s*[-+]?[\d.eE+-]*)?", text or ""):
        out.append((float(m[1]), float(m[2])))
        if len(out) >= MOST_POINTS:
            break
    return out


def _xml(data: bytes):
    from lxml import etree
    root = etree.fromstring(data.lstrip(), etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=True))
    if root is None:
        raise GeoError("okunamadı; bozuk ya da yarım inmiş olabilir")
    return root


def _tag(el) -> str:
    return el.tag.rsplit("}", 1)[-1].lower() if isinstance(el.tag, str) else ""


def _all(el, name: str):
    return [x for x in el.iter() if _tag(x) == name]


def _first(el, name: str) -> str:
    return next((" ".join((x.text or "").split()) for x in el if _tag(x) == name), "")


def _kml(data: bytes) -> list[Land]:
    out = []
    for place in _all(_xml(data), "placemark"):
        about = {}
        for d in _all(place, "data"):
            about[d.get("name") or ""] = next((x.text or "" for x in d if _tag(x) == "value"), "")
        for d in _all(place, "simpledata"):
            about[d.get("name") or ""] = d.text or ""
        for k, v in re.findall(r"(?is)<t[dh][^>]*>\s*([^<>]{1,40}?)\s*:?\s*</t[dh]>\s*<td[^>]*>\s*([^<>]{0,200}?)\s*</td>", _first(place, "description")):
            about.setdefault(k, v)
        name = _first(place, "name")
        for poly in _all(place, "polygon"):
            rings = [_numbers(" ".join(c.text or "" for c in _all(b, "coordinates"))) for b in poly if _tag(b) in ("outerboundaryis", "innerboundaryis")]
            rings = [r for r in rings if len(r) > 2]
            if rings:
                out.append(Land(name, rings, about))
        for line in _all(place, "linestring") + _all(place, "linearring"):
            if any(_tag(p) in ("outerboundaryis", "innerboundaryis") for p in line.iterancestors()):
                continue
            pts = _numbers(" ".join(c.text or "" for c in line if _tag(c) == "coordinates"))
            if len(pts) > 1:
                closed = len(pts) > 3 and pts[0] == pts[-1]
                out.append(Land(name, [pts], about, not closed))
        for track in _all(place, "track"):
            pts = [(float(a), float(b)) for a, b in (re.findall(r"[-+]?\d+(?:\.\d+)?", x.text or "")[:2] for x in _all(track, "coord") if len(re.findall(r"[-+]?\d+(?:\.\d+)?", x.text or "")) >= 2)]
            if len(pts) > 1:
                out.append(Land(name, [pts], about, True))
        if len(out) >= MOST_LANDS:
            break
    return out


def _geojson(data) -> list[Land]:
    out = []

    def ring(points) -> list:
        return [(float(p[0]), float(p[1])) for p in points if isinstance(p, (list, tuple)) and len(p) >= 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p[:2])][:MOST_POINTS]

    def walk(shape, name: str, about: dict, deep: int = 0) -> None:
        if not isinstance(shape, dict) or deep > 20 or len(out) >= MOST_LANDS:
            return
        kind, at = shape.get("type"), shape.get("coordinates")
        if kind == "GeometryCollection":
            for g in shape.get("geometries") or []:
                walk(g, name, about, deep + 1)
        elif not isinstance(at, list):
            return
        elif kind in ("Polygon", "MultiPolygon"):
            for poly in [at] if kind == "Polygon" else at:
                rings = [r for r in (ring(x) for x in poly if isinstance(x, list)) if len(r) > 2] if isinstance(poly, list) else []
                if rings:
                    out.append(Land(name, rings, about))
        elif kind in ("LineString", "MultiLineString"):
            for line in [at] if kind == "LineString" else at:
                pts = ring(line) if isinstance(line, list) else []
                if len(pts) > 1:
                    closed = len(pts) > 3 and pts[0] == pts[-1]
                    out.append(Land(name, [pts], about, not closed))
    if not isinstance(data, dict):
        return out
    for f in (data.get("features") or []) if data.get("type") == "FeatureCollection" else [data]:
        if isinstance(f, dict) and f.get("type") == "Feature":
            about = {str(k): v for k, v in (f.get("properties") or {}).items() if isinstance(v, (str, int, float)) and not isinstance(v, bool)} if isinstance(f.get("properties"), dict) else {}
            walk(f.get("geometry"), str(next((v for k, v in about.items() if k.lower() in ("name", "ad", "adi", "adı", "title")), "")), about)
        elif isinstance(f, dict):
            walk(f, "", {})
    return out


def _gpx(data: bytes) -> list[Land]:
    out = []
    for track in _all(_xml(data), "trkseg") + _all(_xml(data), "rte"):
        pts = []
        for p in track:
            if _tag(p) in ("trkpt", "rtept"):
                try:
                    pts.append((float(p.get("lon")), float(p.get("lat"))))
                except (TypeError, ValueError):
                    continue
        if len(pts) > 1:
            parent = track.getparent()
            closed = len(pts) > 3 and math.dist(pts[0], pts[-1]) < 3e-5                  # walked round and back to where it began, within three metres
            out.append(Land(_first(track, "name") or (_first(parent, "name") if parent is not None else ""), [pts], {}, not closed))
    return out


def read(path) -> list[Land]:
    path = Path(path)
    if path.stat().st_size > MOST_BYTES:
        raise GeoError(f"{path.name} okunamayacak kadar büyük")
    data = path.read_bytes()
    try:
        if data[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(path) as z:
                name = next((n for n in sorted(z.namelist(), key=lambda n: (n.count("/"), n.lower() != "doc.kml")) if n.lower().endswith(".kml")), None)
                if name is None or z.getinfo(name).file_size > MOST_BYTES:
                    raise GeoError("içinde harita yok")
                data = z.read(name)
        head = data.lstrip(b"\xef\xbb\xbf \r\n\t")[:1]
        if head == b"{":
            from core.table import decode
            got = _geojson(json.loads(decode(data)))
        elif head == b"<":
            got = _gpx(data) if re.search(rb"<(?:\w+:)?gpx\b", data[:3000]) else _kml(data)
        else:
            raise GeoError("bir harita dosyası değil")
    except GeoError as exc:
        raise GeoError(f"{path.name} {exc}") from None
    except (ValueError, KeyError, zipfile.BadZipFile, RecursionError, OSError, RuntimeError) as exc:
        _swallowed(exc)
        raise GeoError(f"{path.name} okunamadı; bozuk ya da yarım inmiş olabilir") from None
    except Exception as exc:                                           # noqa: BLE001 — lxml's own errors, when it is not installed or gives up
        _swallowed(exc)
        raise GeoError(f"{path.name} okunamadı ({type(exc).__name__})") from None
    return got


# ── on the ground ─────────────────────────────────────────────────────────────
def in_degrees(ring) -> bool:
    return all(abs(x) <= 180 and abs(y) <= 90 for x, y in ring)


def _to_ground(lon: float, lat: float, lon0: float, lat0: float) -> tuple[float, float]:
    """East and north in metres of the point (lon0, lat0): transverse Mercator (Krüger) with its line through the middle of the parcel."""
    n = _F / (2 - _F)
    big = _A / (1 + n) * (1 + n * n / 4 + n ** 4 / 64)
    al = (n / 2 - 2 * n * n / 3 + 5 * n ** 3 / 16, 13 * n * n / 48 - 3 * n ** 3 / 5, 61 * n ** 3 / 240)

    def north(phi: float, dl: float) -> tuple[float, float]:
        e = math.sqrt(_F * (2 - _F))
        t = math.sinh(math.atanh(math.sin(phi)) - e * math.atanh(e * math.sin(phi)))
        xi, eta = math.atan2(t, math.cos(dl)), math.asinh(math.sin(dl) / math.hypot(t, math.cos(dl)))
        return (big * (xi + sum(a * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, a in enumerate(al, 1))),
                big * (eta + sum(a * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, a in enumerate(al, 1))))
    phi, phi0 = (math.radians(max(-89.9999, min(89.9999, v))) for v in (lat, lat0))
    y, x = north(phi, math.radians(lon - lon0))
    return x, y - north(phi0, 0.0)[0]


def metres(ring) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    at = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    pts = [_to_ground(x, y, *at) for x, y in ring] if in_degrees(ring) else [(x - at[0], y - at[1]) for x, y in ring]
    cx, cy = (min(x for x, _ in pts) + max(x for x, _ in pts)) / 2, (min(y for _, y in pts) + max(y for _, y in pts)) / 2
    return [(x - cx, y - cy) for x, y in pts], at


def _area(points) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]])) / 2


def corners(ring) -> list[list[float]]:
    """Without the closing point, without points on a straight side, anticlockwise from where it began."""
    pts = [p for i, p in enumerate(metres(ring)[0])]
    out = []
    for p in pts:
        if not out or math.dist(p, out[-1]) > 0.02:
            out.append(p)
    while len(out) > 3 and math.dist(out[0], out[-1]) <= 0.02:
        out.pop()
    k = 0
    while k < len(out) and len(out) > 3:
        a, b, c = out[k - 1], out[k], out[(k + 1) % len(out)]
        side = math.dist(a, c)
        off = abs((c[0] - a[0]) * (b[1] - a[1]) - (b[0] - a[0]) * (c[1] - a[1])) / side if side > 1e-9 else 1.0
        if off < 0.01 and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0:
            out.pop(k)
        else:
            k += 1
    out = [[round(x, 3), round(y, 3)] for x, y in out]
    return out if _area(out) > 0 else [out[0], *out[:0:-1]] if out else out


def area(land: Land) -> float:
    first, at = metres(land.rings[0])
    total = abs(_area(first))
    for hole in land.rings[1:]:
        total -= abs(_area(metres(hole)[0]))
    return total


_ABOUT = (("ada", r"ada(?:no|adi)?"), ("parsel", r"parsel(?:no)?"), ("mahalle", r"mahalle(?:ad|adi)?|koy"), ("ilçe", r"ilce(?:ad|adi)?"), ("il", r"il(?:ad|adi)?"), ("mevki", r"mevki+(?:i)?"), ("nitelik", r"nitelik|cinsi?"),
          ("tapu alanı", r"alan|tapualani|yuzolcumu?|hesapalani"), ("pafta", r"pafta(?:no)?"))


def told(land: Land) -> dict:
    """What the registry writes beside the shape, under our names."""
    from core.turkish import fold
    out = {}
    for key, value in land.about.items():
        name, value = re.sub(r"[^a-z]", "", fold(key)), " ".join(str(value).split())[:120]
        for ours, shape in _ABOUT:
            if value and value != "-" and ours not in out and re.fullmatch(shape, name):
                out[ours] = value
    return out


def title(land: Land) -> str:
    t = told(land)
    lot = " ".join(f"{k.capitalize()} {t[k]}" for k in ("ada", "parsel") if k in t)
    place = ", ".join(t[k] for k in ("mahalle", "ilçe", "il") if k in t)
    return (f"{lot} ({place})" if lot and place else lot or place) or " ".join(land.name.split())[:80] or "Adsız alan"


def parcel(lands: list[Land]) -> list[list[float]]:
    """The one closed shape that can be a parcel; [] when there is none or more than one."""
    fit = [x for x in lands if not x.line and 30 <= area(x) <= 500_000]
    got = corners(fit[0].rings[0]) if len(fit) == 1 else []
    return got if 3 <= len(got) <= 60 else []


def _way(a, b) -> str:
    """Where the outside of this side looks (the shape goes anticlockwise)."""
    names = ("doğu", "kuzeydoğu", "kuzey", "kuzeybatı", "batı", "güneybatı", "güney", "güneydoğu")
    return names[int((math.degrees(math.atan2(-(b[0] - a[0]), b[1] - a[1])) % 360 + 22.5) // 45) % 8]


def report(path, most: int = 12) -> str:
    from core.dxf_read import _m
    path, lands = Path(path), read(path)
    if not lands:
        return f"{path.name}: içinde alan ya da çizgi yok."
    out = [f"{path.name}: {sum(not x.line for x in lands)} alan" + (f", {n} çizgi" if (n := sum(x.line for x in lands)) else "") + "."]
    ordered = sorted(lands, key=lambda x: (x.line, -area(x) if not x.line else 0))
    for x in ordered[:most]:
        pts, at = metres(x.rings[0])
        where = f"ortası {f'{at[1]:.6f}'.replace('.', ',')} K, {f'{at[0]:.6f}'.replace('.', ',')} D" if in_degrees(x.rings[0]) else "ülke koordinatında (metre)"
        if x.line:
            out.append(f"{title(x)}: {_m(sum(math.dist(a, b) for a, b in zip(pts, pts[1:])))} m uzunluğunda çizgi, {where}.")
            continue
        c = corners(x.rings[0])
        t = told(x)
        size = area(x)
        text = f"{title(x)}: {_m(size)} m², {len(c)} köşe"
        if len(c) <= 24:
            text += "; kenarlar " + ", ".join(f"{_m(math.dist(a, b))} m ({_way(a, b)})" for a, b in zip(c, [*c[1:], c[0]]))
        text += f"; {where}."
        if "tapu alanı" in t:
            said = _said_area(t["tapu alanı"])
            text += f" Yanında yazan alan {t['tapu alanı']}" + (f"; çizimden {_m(abs(size - said))} m² farklı" if said and abs(size - said) > max(1.0, 0.005 * said) else "") + "."
        if extra := [f"{k} {t[k]}" for k in ("nitelik", "mevki", "pafta") if k in t]:
            text += " " + ", ".join(extra).capitalize() + "."
        if len(x.rings) > 1:
            text += f" İçinden çıkarılan {len(x.rings) - 1} boşluk var."
        out.append(text)
    if len(ordered) > most:
        out.append(f"… {len(ordered) - most} tane daha.")
    return "\n".join(out)


def _said_area(text: str) -> float:
    t = re.sub(r"[^\d.,]", "", text)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t) or "," in t and "." not in t:
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return 0.0


def drawing(land: Land):
    """The parcel to scale with its sides measured, north up: for a DXF in metres and for a picture."""
    from core.arch_drawings import Drawing
    from core.dxf_read import _m
    c, name = corners(land.rings[0]), title(land)
    d = Drawing(name)
    size = max(max(x for x, _ in c) - min(x for x, _ in c), max(y for _, y in c) - min(y for _, y in c), 1.0)
    h = max(0.25, size / 45)
    d.poly([tuple(p) for p in c], "PARSEL", weight=3)
    for a, b in zip(c, [*c[1:], c[0]]):
        long = math.dist(a, b)
        if long < 3 * h:
            continue
        nx, ny = (b[1] - a[1]) / long, -(b[0] - a[0]) / long
        turn = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        turn = turn - 180 if turn > 90.01 else turn + 180 if turn < -89.99 else turn
        d.text(((a[0] + b[0]) / 2 + nx * h * 1.1, (a[1] + b[1]) / 2 + ny * h * 1.1), _m(long), h, "OLCU", "center", turn)
    for hole in land.rings[1:]:
        _first_ring, at = metres(land.rings[0])
        pts = [_to_ground(x, y, *at) for x, y in hole] if in_degrees(hole) else [(x - at[0], y - at[1]) for x, y in hole]
        d.poly(pts, "BOSLUK")
    d.text((0, h), name, h * 1.2, "YAZI")
    d.text((0, -h), f"{_m(area(land))} m²", h, "YAZI")
    x, y = max(p[0] for p in c) + 3 * h, max(p[1] for p in c)
    d.line((x, y - 4 * h), (x, y), "YAZI")
    d.poly([(x, y), (x - h * 0.6, y - 1.4 * h), (x + h * 0.6, y - 1.4 * h)], "YAZI", fill=True)
    d.text((x, y + h), "K", h, "YAZI")
    return d
