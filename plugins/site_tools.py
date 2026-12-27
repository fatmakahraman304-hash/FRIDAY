"""An architect's quick sums, without a model and without the internet: stairs, zoning, quantities, slope, scale — and
where the sun is: which facade gets it, when, and how long the shadow is. web/site.js has the same sums for the phone;
tests/test_site_tools.py keeps the two equal."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone, tzinfo

from core.turkish import at

PLUGIN = {
    "name": "site_tools",
    "description": (
        "Exact architect's calculations, offline. action=stairs: 'merdiveni hesapla', kat yüksekliğinden basamak sayısı, rıht, genişlik, "
        "kol boyu. zoning: 'TAKS KAKS hesapla', taban oturumu, toplam inşaat alanı, kat sayısı. takeoff: metraj — tuğla, gazbeton, beton, şap, "
        "sıva, seramik, parke, alçıpan, yalıtım, boya. slope: eğim yüzde/derece/kot farkı; 'yüzde 6 rampa kaç metre' = percent + rise. scale: ölçek çevirme. sun: 'güneş analizi', 'bu cephe ne zaman "
        "güneş alır', 'gölge boyu', gün doğumu/batımı. ramp: engelli rampası (rise: kot farkı m; run verilirse sığar mı). parking: gereken otopark (flats: '6x95, 4x140' = adet x brüt m²). "
        "insulation: duvar/çatı U değeri (layers: 'sıva 2, tuğla 19, eps 5' = malzeme cm), target_u verilirse kaç cm yalıtım. roof: beşik/kırma çatı (width, length, percent, eaves). "
        "daylight: pencere/döşeme oranı ve ışığın derinliği (area, glass, depth, head). pool: havuz hacmi, kaplama, dolma süresi (width, length, shallow, deep). Use it instead of computing in your head; lengths in metres "
        "unless the name says cm. Say the assumption line it returns."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "stairs | zoning | takeoff | slope | scale | sun | ramp | parking | insulation | roof | daylight | pool"},
        "flats": {"type": "STRING", "description": "parking: '6x95, 4x140' (kaç daire x brüt m²)"},
        "layers": {"type": "STRING", "description": "insulation: içten dışa malzeme ve cm: 'sıva 2, tuğla 19, taşyünü 6'"},
        "target_u": {"type": "NUMBER", "description": "insulation: istenen U (W/m²K)"},
        "element": {"type": "STRING", "description": "insulation: duvar | çatı | döşeme"},
        "width": {"type": "NUMBER", "description": "roof / pool: en (m)"},
        "length": {"type": "NUMBER", "description": "roof / pool: boy (m)"},
        "eaves": {"type": "NUMBER", "description": "roof: saçak (m)"},
        "hipped": {"type": "BOOLEAN", "description": "roof: kırma çatı (dört yana)"},
        "glass": {"type": "NUMBER", "description": "daylight: cam alanı m²"},
        "depth": {"type": "NUMBER", "description": "daylight: odanın derinliği m"},
        "head": {"type": "NUMBER", "description": "daylight: pencere üst kotu m"},
        "shallow": {"type": "NUMBER", "description": "pool: sığ yer (m)"},
        "deep": {"type": "NUMBER", "description": "pool: derin yer (m)"},
        "height": {"type": "NUMBER", "description": "stairs: floor-to-floor height (m). sun: height of the thing casting the shadow (m)"},
        "tread_cm": {"type": "NUMBER", "description": "stairs: wanted tread depth in cm (else 63 − 2 × riser)"},
        "max_riser_cm": {"type": "NUMBER", "description": "stairs: highest riser allowed, default 17.5"},
        "plot": {"type": "NUMBER", "description": "zoning: plot area m²"},
        "taks": {"type": "NUMBER", "description": "zoning: e.g. 0.30"},
        "kaks": {"type": "NUMBER", "description": "zoning: emsal, e.g. 0.60"},
        "material": {"type": "STRING", "description": "takeoff: brick | block | concrete | screed | plaster | tile | parquet | plasterboard | insulation | paint"},
        "area": {"type": "NUMBER", "description": "takeoff: net area m² (openings already taken off)"},
        "thickness_cm": {"type": "NUMBER", "description": "takeoff concrete / screed / plaster: thickness in cm"},
        "piece_w_cm": {"type": "NUMBER", "description": "takeoff brick/tile: visible width of one piece"},
        "piece_h_cm": {"type": "NUMBER", "description": "takeoff brick/tile: visible height of one piece"},
        "joint_cm": {"type": "NUMBER", "description": "takeoff: joint, default 1 (brick) / 0.3 (tile)"},
        "waste_pct": {"type": "NUMBER", "description": "takeoff: waste, default 5 (brick, concrete) / 10 (tile, paint)"},
        "coats": {"type": "INTEGER", "description": "takeoff paint: coats, default 2; plasterboard: layers or sides, default 1"},
        "cover": {"type": "NUMBER", "description": "takeoff paint: m² one litre covers in one coat, default 10"},
        "rise": {"type": "NUMBER", "description": "slope: height difference (m)"},
        "run": {"type": "NUMBER", "description": "slope: horizontal length (m). stairs: the length there is for it (m)"},
        "percent": {"type": "NUMBER", "description": "slope: percent, when the height difference or the ramp's length is asked"},
        "scale": {"type": "NUMBER", "description": "scale: the N of 1/N"},
        "drawing_cm": {"type": "NUMBER", "description": "scale: length on paper in cm"},
        "real_m": {"type": "NUMBER", "description": "scale: real length in m"},
        "city": {"type": "STRING", "description": "sun: city, e.g. Lefkoşa"},
        "lat": {"type": "NUMBER", "description": "sun: latitude, instead of the city"},
        "lon": {"type": "NUMBER", "description": "sun: longitude"},
        "day": {"type": "STRING", "description": "sun: YYYY-MM-DD, default today"},
        "facade": {"type": "NUMBER", "description": "sun: compass degrees the front faces (0 north, 90 east, 180 south), default 180"},
    }, "required": ["action"]},
}

CITIES = {"lefkoşa": (35.185, 33.382), "girne": (35.336, 33.318), "gazimağusa": (35.125, 33.950), "mağusa": (35.125, 33.950), "güzelyurt": (35.200, 32.993),
          "iskele": (35.287, 33.892), "istanbul": (41.008, 28.978), "ankara": (39.933, 32.860), "izmir": (38.424, 27.143), "antalya": (36.897, 30.713),
          "adana": (37.000, 35.321), "mersin": (36.812, 34.641), "bursa": (40.183, 29.067), "konya": (37.871, 32.485), "gaziantep": (37.066, 37.383),
          "trabzon": (41.003, 39.717), "muğla": (37.215, 28.364), "bodrum": (37.034, 27.430), "diyarbakır": (37.914, 40.230), "erzurum": (39.904, 41.268),
          "lefke": (35.110, 32.850), "lapta": (35.336, 33.176), "dipkarpaz": (35.598, 34.380), "karpaz": (35.598, 34.380), "larnaka": (34.900, 33.623), "limasol": (34.707, 33.022), "baf": (34.772, 32.430),
          "eskişehir": (39.767, 30.526), "kayseri": (38.722, 35.487), "samsun": (41.287, 36.330), "denizli": (37.783, 29.094), "sakarya": (40.773, 30.394), "kocaeli": (40.765, 29.940), "izmit": (40.765, 29.940),
          "manisa": (38.613, 27.426), "balıkesir": (39.649, 27.886), "aydın": (37.845, 27.839), "çanakkale": (40.146, 26.406), "edirne": (41.677, 26.556), "tekirdağ": (40.978, 27.511), "hatay": (36.202, 36.160),
          "antakya": (36.202, 36.160), "şanlıurfa": (37.167, 38.796), "urfa": (37.167, 38.796), "mardin": (37.313, 40.735), "van": (38.501, 43.373), "malatya": (38.355, 38.333), "elazığ": (38.674, 39.223),
          "kahramanmaraş": (37.575, 36.923), "maraş": (37.575, 36.923), "sivas": (39.748, 37.015), "rize": (41.026, 40.518), "ordu": (40.984, 37.876), "nevşehir": (38.624, 34.724), "alanya": (36.544, 31.999),
          "fethiye": (36.622, 29.116), "marmaris": (36.855, 28.274), "kuşadası": (37.858, 27.261), "çeşme": (38.323, 26.306), "ısparta": (37.765, 30.556), "afyon": (38.757, 30.539), "afyonkarahisar": (38.757, 30.539),
          "kars": (40.602, 43.095), "zonguldak": (41.456, 31.799), "bolu": (40.736, 31.606)}
SIDES = ("kuzey", "kuzeydoğu", "doğu", "güneydoğu", "güney", "güneybatı", "batı", "kuzeybatı")


def tr(x: float, n: int = 2) -> str:
    """1234.5 -> '1.234,5' """
    s = f"{x:,.{n}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return s.rstrip("0").rstrip(",") if "," in s else s


def _num(p: dict, key: str, low: float, high: float, default=None) -> float:
    v = p.get(key)
    if v in (None, ""):
        if default is None:
            raise ValueError(f"{WORDS.get(key, key)} gerekli.")
        return float(default)
    v = float(v)
    if not math.isfinite(v) or not low <= v <= high:
        raise ValueError(f"{WORDS.get(key, key)} {tr(low)} ile {tr(high)} arasında olmalı.")
    return v


WORDS = {"height": "Kat yüksekliği", "plot": "Parsel alanı", "taks": "TAKS", "kaks": "KAKS", "area": "Alan", "thickness_cm": "Kalınlık",
         "piece_w_cm": "Parça genişliği", "piece_h_cm": "Parça yüksekliği", "run": "Yatay mesafe", "scale": "Ölçek", "lat": "Enlem", "lon": "Boylam",
         "tread_cm": "Basamak genişliği", "max_riser_cm": "En fazla rıht", "facade": "Cephe yönü", "rise": "Kot farkı", "percent": "Eğim", "width": "En", "length": "Boy", "eaves": "Saçak", "glass": "Cam alanı", "depth": "Derinlik", "head": "Pencere üst kotu",
         "shallow": "Sığ derinlik", "deep": "Derin yer", "target_u": "İstenen U"}


# ── the sums ─────────────────────────────────────────────────────────────────
def stairs(height: float, tread_cm: float = 0, max_riser_cm: float = 17.5) -> dict:
    """The fewest risers that stay under the limit; the tread makes two risers and a tread 63 cm."""
    n = max(2, math.ceil(height * 100 / max_riser_cm - 1e-9))
    riser = height * 100 / n
    tread = tread_cm or min(32.0, max(25.0, round((63 - 2 * riser) * 2) / 2))
    walk = 2 * riser + tread
    return {"risers": n, "riser": riser, "tread": tread, "run": (n - 1) * tread / 100, "step": walk, "easy": 60 <= walk <= 65,
            "angle": math.degrees(math.atan2(riser, tread)), "landing": n > 18}


def slope(rise: float, run: float) -> dict:
    return {"percent": rise / run * 100, "degrees": math.degrees(math.atan2(rise, run)), "length": math.hypot(rise, run)}


def zoning(plot: float, taks: float, kaks: float) -> dict:
    ground, total = plot * taks, plot * kaks
    return {"ground": ground, "total": total, "floors": total / ground}


def pieces(area: float, w_cm: float, h_cm: float, joint_cm: float, waste_pct: float) -> int:
    return math.ceil(area * (1 + waste_pct / 100) / ((w_cm + joint_cm) * (h_cm + joint_cm) / 1e4) - 1e-9)


def sun_at(lat: float, lon: float, when: datetime) -> tuple[float, float]:
    """(altitude, compass azimuth) in degrees; the NOAA formulas, good to about a tenth of a degree. `when` carries its zone."""
    u = when.astimezone(timezone.utc)
    days = (u - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    c = days / 36525
    mean = math.radians((280.46646 + c * (36000.76983 + c * 0.0003032)) % 360)
    m = math.radians(357.52911 + c * (35999.05029 - 0.0001537 * c))
    centre = math.sin(m) * (1.914602 - c * (0.004817 + 0.000014 * c)) + math.sin(2 * m) * (0.019993 - 0.000101 * c) + math.sin(3 * m) * 0.000289
    node = math.radians(125.04 - 1934.136 * c)
    true = mean + math.radians(centre - 0.00569 - 0.00478 * math.sin(node))
    tilt = math.radians(23.439291 - 0.0130042 * c + 0.00256 * math.cos(node))
    decl = math.asin(math.sin(tilt) * math.sin(true))
    right = math.atan2(math.cos(tilt) * math.sin(true), math.cos(true))
    sidereal = math.radians((280.46061837 + 360.98564736629 * days + lon) % 360)
    hour, phi = sidereal - right, math.radians(lat)
    alt = math.asin(math.sin(phi) * math.sin(decl) + math.cos(phi) * math.cos(decl) * math.cos(hour))
    az = math.atan2(-math.sin(hour), math.tan(decl) * math.cos(phi) - math.sin(phi) * math.cos(hour))
    return math.degrees(alt), math.degrees(az) % 360


def side_of(az: float) -> str:
    return SIDES[int((az % 360 + 22.5) // 45) % 8]


def _edge(lat: float, lon: float, t: datetime, way: int) -> datetime:
    """The last minute near `t`, going back (-1) or on (1), at which the sun's rim is still over the horizon."""
    for k in range(5, 0, -1):
        if sun_at(lat, lon, t + timedelta(minutes=way * k))[0] > -0.833:
            return t + timedelta(minutes=way * k)
    return t


def sun_day(lat: float, lon: float, start: datetime, facade: float = 180) -> dict:
    """The day in five-minute steps from local midnight: rise, set, highest, and when each of the four facades has sun."""
    walls = {name: {"az": (facade + turn) % 360, "minutes": 0, "spans": []} for name, turn in (("ön", 0), ("sağ", -90), ("arka", 180), ("sol", 90))}
    rise = down = None
    top = (-90.0, start, 0.0)
    hours = []
    for i in range(288):
        t = start + timedelta(minutes=5 * i)
        alt, az = sun_at(lat, lon, t)
        if alt > top[0]:
            top = (alt, t, az)
        if alt <= -0.833:
            continue
        rise, down = rise or t, t
        for w in walls.values():
            if alt > 0 and math.cos(math.radians(az - w["az"])) > 0.02:
                w["minutes"] += 5
                if w["spans"] and t - w["spans"][-1][1] == timedelta(minutes=5):
                    w["spans"][-1][1] = t
                else:
                    w["spans"].append([t, t])
        if i % 12 == 0 and alt > 3:
            hours.append((t, alt, az))
    if rise:                                                           # between two steps: to the minute, as the almanac gives it
        rise, down = _edge(lat, lon, rise, -1), _edge(lat, lon, down, 1)
    return {"rise": rise, "set": down, "top": top, "walls": walls, "hours": hours}


# ── what is said ─────────────────────────────────────────────────────────────
def _plain(v) -> float | None:
    """The number as it came, or None when it is none (then _num says what is wrong with it)."""
    try:
        return float(v) if v not in (None, "") and not isinstance(v, bool) else None
    except (TypeError, ValueError):
        return None


def _metres(p, key, low, high, default=None):
    """A length in metres; 280 for a floor height can only be centimetres, and is said to have been read so."""
    v = _plain(p.get(key))
    if v is not None and v > high and low <= v / 100 <= high and v >= 50:
        return v / 100, f"{tr(v)} değerini santimetre saydım. "
    return _num(p, key, low, high, default), ""


def _share(p, key, high):
    """TAKS 30 is 0,30: a share of the plot written in percent."""
    v = _plain(p.get(key))
    if v is not None and high < v <= 100 * high and v >= 5:
        return v / 100, f"{WORDS[key]} {tr(v)} değerini yüzde saydım ({tr(v / 100)}). "
    return _num(p, key, 0.01, high), ""


def _stairs(p):
    h, note = _metres(p, "height", 0.3, 20)
    r = stairs(h, _num(p, "tread_cm", 20, 45, 0) if p.get("tread_cm") else 0, _num(p, "max_riser_cm", 10, 22, 17.5))
    out = [f"{r['risers']} rıht × {tr(r['riser'])} cm, basamak {tr(r['tread'])} cm. Tek kolda yatay boy {tr(r['run'])} m, eğim {tr(r['angle'], 1)}°.",
           f"2 rıht + 1 basamak = {tr(r['step'], 1)} cm" + (" — rahat çıkılır." if r["easy"] else " — 60–65 dışında, rahatsız olur.")]
    if r["landing"]:
        out.append("18 rıhtı geçiyor; araya sahanlık koy.")
    if r["risers"] >= 6:
        long = r["risers"] - r["risers"] // 2                       # the longer flight of the two
        out.append(f"İki kollu yaparsan {r['risers'] // 2} + {long} rıht; uzun kolun yatay boyu {tr((long - 1) * r['tread'] / 100)} m, sahanlık hariç.")
    if p.get("run") not in (None, ""):                              # "4 metreye sığar mı?"
        room, _n = _metres(p, "run", 0.3, 100)
        fits = room * 100 / (r["risers"] - 1)
        out.append(f"{tr(room)} m'ye tek kolda " + ("sığar." if r["run"] <= room + 1e-9 else
                   f"ancak {tr(fits, 1)} cm basamakla sığar; 25 cm'nin altı dar kalır, iki kollu düşün." if fits < 25 else f"{tr(fits, 1)} cm basamakla sığar."))
    return out, note + "En fazla rıht " + tr(_num(p, "max_riser_cm", 10, 22, 17.5)) + " cm alındı. Yürürlükteki yönetmeliğin sınırını ayrıca kontrol et."


def _zoning(p):
    plot = _num(p, "plot", 1, 1e8)
    if p.get("taks") in (None, "") and p.get("kaks") not in (None, ""):
        kaks = _num(p, "kaks", 0.01, 30)
        return [f"Toplam inşaat {tr(plot * kaks)} m². Taban oturumu ve kat sayısı için TAKS da gerekli."], "Emsal dışı alanlar hesaba katılmadı."
    (taks, n1), (kaks, n2) = _share(p, "taks", 1), (_share(p, "kaks", 1) if float(p.get("taks") or 0) > 1 else (_num(p, "kaks", 0.01, 30), ""))
    r = zoning(plot, taks, kaks)
    whole = math.floor(r["floors"] + 1e-9)
    out = [f"Tabana en fazla {tr(r['ground'])} m², toplam inşaat {tr(r['total'])} m².",
           f"Tabanı tam kullanırsan {tr(r['floors'])} kat çıkar" + ("." if abs(r["floors"] - whole) < 1e-6 else f": {whole} tam kat, kalan {tr(r['total'] - whole * r['ground'])} m².")]
    return out, n1 + n2 + "Çekme mesafeleri, gabari ve emsal dışı alanlar hesaba katılmadı."


def _takeoff(p):
    from core.turkish import find
    hit = find(str(p.get("material") or ""), MATERIALS)
    kind = MATERIALS[hit[0]] if hit else ""
    if not kind:
        raise ValueError("Ne sayayım: tuğla, gazbeton, beton, şap, sıva, seramik, parke, alçıpan, yalıtım ya da boya?")
    area = _num(p, "area", 0.01, 1e7)
    waste = _num(p, "waste_pct", 0, 50, 5 if kind in ("brick", "block", "concrete", "screed") else 10)
    if kind in ("plaster", "screed"):
        t = _num(p, "thickness_cm", 0.3, 30, 2 if kind == "plaster" else 5)
        return [f"{tr(area * t / 100 * (1 + waste / 100))} m³ {'sıva' if kind == 'plaster' else 'şap'}."], f"Kalınlık {tr(t)} cm, %{tr(waste)} zayiat."
    if kind in ("parquet", "insulation"):
        return [f"{tr(area * (1 + waste / 100))} m² {'parke' if kind == 'parquet' else 'yalıtım levhası'}."], f"%{tr(waste)} zayiat; süpürgelik, yapıştırıcı ve dübel yok."
    if kind == "board":
        w, h, sides = _num(p, "piece_w_cm", 1, 400, 120), _num(p, "piece_h_cm", 1, 600, 250), int(_num(p, "coats", 1, 6, 1))
        n = pieces(area * sides, w, h, 0, waste)
        return [f"{tr(n, 0)} levha alçıpan."], f"Levha {tr(w)}×{tr(h)} cm, {sides} kat, %{tr(waste)} zayiat; profil ve vida yok. İki yüz ya da çift kat ise söyle."
    if kind == "concrete":
        t = _num(p, "thickness_cm", 1, 500)
        return [f"{tr(area * t / 100 * (1 + waste / 100))} m³ beton."], f"%{tr(waste)} zayiat eklendi; demir ve kalıp yok."
    if kind == "paint":
        coats, cover = int(_num(p, "coats", 1, 6, 2)), _num(p, "cover", 1, 30, 10)
        return [f"{tr(area * coats / cover * (1 + waste / 100), 1)} litre boya."], f"{coats} kat, litresi {tr(cover)} m² kapatır, %{tr(waste)} zayiat."
    size = {"brick": (19, 13.5, 1), "block": (60, 25, 0.3), "tile": (60, 60, 0.3)}[kind]
    joint = _num(p, "joint_cm", 0, 5, size[2])
    w, h = _num(p, "piece_w_cm", 1, 300, size[0]), _num(p, "piece_h_cm", 1, 300, size[1])
    n = pieces(area, w, h, joint, waste)
    return [f"{tr(n, 0)} adet {dict(brick='tuğla', block='gazbeton blok', tile='karo')[kind]}."], f"Parça {tr(w)}×{tr(h)} cm, derz {tr(joint)} cm, %{tr(waste)} zayiat."


MATERIALS = {"brick": "brick", "tuğla": "brick", "block": "block", "gazbeton": "block", "ytong": "block", "bims": "block", "concrete": "concrete", "beton": "concrete", "tile": "tile", "seramik": "tile", "fayans": "tile",
             "karo": "tile", "granit": "tile", "paint": "paint", "boya": "paint", "plaster": "plaster", "sıva": "plaster", "screed": "screed", "şap": "screed", "parquet": "parquet", "parke": "parquet", "laminat": "parquet",
             "plasterboard": "board", "alçıpan": "board", "alçı levha": "board", "insulation": "insulation", "yalıtım": "insulation", "mantolama": "insulation", "strafor": "insulation"}


def _slope(p):
    if p.get("run") in (None, "") and p.get("percent") not in (None, "") and p.get("rise") not in (None, ""):      # "45 cm kot, yüzde 6: rampa kaç metre?"
        pct, rise = _num(p, "percent", 0.01, 1000), _num(p, "rise", 0.001, 1e5)
        r = slope(rise, rise * 100 / pct)
        return [f"{tr(rise)} m kot farkı %{tr(pct)} eğimle {tr(rise * 100 / pct)} m yatay boy ister ({tr(r['degrees'], 1)}°; eğik boy {tr(r['length'])} m)."], "Araya konacak sahanlıklar bu boya dahil değil."
    run = _num(p, "run", 0.01, 1e6)
    if p.get("percent") not in (None, ""):
        pct = _num(p, "percent", 0, 1000)
        r = slope(run * pct / 100, run)
        return [f"%{tr(pct)} eğimle {tr(run)} m'de {tr(run * pct / 100)} m kot farkı olur ({tr(r['degrees'], 1)}°)."], ""
    rise = _num(p, "rise", 0, 1e5)
    r = slope(rise, run)
    return [f"Eğim %{tr(r['percent'], 1)}, {tr(r['degrees'], 1)}°; eğik boy {tr(r['length'])} m."], ""


def _scale(p):
    n = _num(p, "scale", 1, 1e6)
    if p.get("drawing_cm") not in (None, ""):
        d = _num(p, "drawing_cm", 0.001, 1e5)
        return [f"1/{tr(n, 0)} ölçekte {tr(d)} cm, gerçekte {tr(d * n / 100)} m."], ""
    real = _num(p, "real_m", 0.001, 1e7)
    return [f"{tr(real)} m, 1/{tr(n, 0)} ölçekte {tr(real * 100 / n)} cm çizilir."], ""


def _place(p):
    if p.get("lat") not in (None, "") and p.get("lon") not in (None, ""):
        return _num(p, "lat", -66, 66), _num(p, "lon", -180, 180), "verilen konum"
    name = str(p.get("city") or "").strip()
    if not name:
        from core.open_data import home_city
        name = home_city()
    hit = _city(name)
    if not hit:
        raise ValueError(f"'{name}' listemde yok; enlem ve boylamını söyle." if name else "Hangi şehir? Ya da enlem ve boylam ver.")
    return *hit, name


def _city(name: str):
    from core.turkish import find
    hit = find(name, CITIES) if name else []
    return CITIES[hit[0]] if hit and len({CITIES[h] for h in hit}) == 1 else None


class _Clock(tzinfo):
    """Cyprus (two hours ahead, an hour more from the last Sunday of March to that of October, turned at 01:00 UTC) and Turkey (always three)."""

    def __init__(self, hours: int, summer: bool):
        self.hours, self.summer = hours, summer

    def dst(self, when):
        if not self.summer or when is None:
            return timedelta(0)
        turn = [datetime(when.year, m, 31, 1) - timedelta(days=(datetime(when.year, m, 31).weekday() + 1) % 7) for m in (3, 10)]
        utc = when.replace(tzinfo=None) - timedelta(hours=self.hours)
        # wall clock: the lost hour counts as summer, the repeated one as its `fold` says
        return timedelta(hours=1) if turn[0] <= utc < turn[1] + timedelta(hours=0 if when.fold else 1) else timedelta(0)

    def utcoffset(self, when):
        return timedelta(hours=self.hours) + self.dst(when)

    def tzname(self, when):
        return "Kıbrıs" if self.summer else "Türkiye"


def _zone(name: str):
    """The city's own clock when this computer knows it; None = the computer's."""
    if not _city(name):
        return None
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        return ZoneInfo("Asia/Nicosia" if _city(name)[0] < 35.75 else "Europe/Istanbul")
    except (ZoneInfoNotFoundError, OSError):                    # Windows has no zone list Python can read
        return _Clock(2, True) if _city(name)[0] < 35.75 else _Clock(3, False)


def _sun(p):
    lat, lon, name = _place(p)
    day = date.fromisoformat(str(p["day"])) if p.get("day") else date.today()
    facade = _num(p, "facade", 0, 360, 180)
    start = datetime(day.year, day.month, day.day, tzinfo=_zone(name)) if _zone(name) else datetime(day.year, day.month, day.day).astimezone()
    r = sun_day(lat, lon, start, facade)
    if r["rise"] is None:
        raise ValueError("O gün güneş hiç doğmuyor.")
    hm = lambda t: t.strftime("%H:%M")                                                      # noqa: E731
    out = [f"{name}, {day.strftime('%d.%m.%Y')}: doğuş {hm(r['rise'])}, batış {hm(r['set'])}; en yüksek {at(hm(r['top'][1]))} {tr(r['top'][0], 1)}°."]
    for wall, w in r["walls"].items():
        out.append(f"{wall.capitalize()} cephe ({side_of(w['az'])}): " + (
            f"{tr(w['minutes'] / 60, 1)} saat güneş, " + " ve ".join(f"{hm(a)}–{hm(b)}" for a, b in w["spans"]) + "." if w["minutes"] else "güneş almıyor."))
    if p.get("height") not in (None, ""):
        h = _num(p, "height", 0.1, 1000)
        out.append(f"{tr(h)} m'lik kütlenin gölgesi: " + ", ".join(
            f"{hm(t)} {tr(h / math.tan(math.radians(alt)), 1)} m {side_of(az + 180)}" for t, alt, az in r["hours"][::2]) + ".")
    return out, "Komşu bina, ağaç ve arazi gölgesi yok. Saatler " + ("o şehrin" if _zone(name) else "bu bilgisayarın") + " saatine göre."


def _ramp(p):
    from core import site_more as sm
    v = _plain(p.get("rise"))
    rise, note = (v / 100, f"{tr(v)} değerini santimetre saydım. ") if v is not None and 5 < v <= 2000 else (_num(p, "rise", 0.01, 5), "")
    r = sm.ramp(rise)
    out = [f"{tr(rise * 100, 1)} cm kot farkı için en fazla 1/{r['n']} (%{tr(r['percent'], 1)}) eğim: {tr(r['run'])} m rampa."]
    if r["flights"] > 1:
        out.append(f"10 m'yi geçtiği için {r['flights']} kol, her biri {tr(r['each'])} m; {r['flights'] - 1} ara sahanlıkla (1,5 m) toplam {tr(r['total'])} m.")
    if rise > 1.0:
        out.append("Bu kot farkında rampa uzar; engelli asansörü ya da kaldırma platformu da düşün.")
    if p.get("run") not in (None, ""):
        room, _n = _metres(p, "run", 0.1, 1000)
        out.append(f"{tr(room)} m'ye {'sığar' if r['total'] <= room + 1e-9 else 'düz kolla sığmaz; dönüşlü yap'}.")
    return out, note + "Eğim TS 9111 çizelgesinden; temiz genişlik en az 90 cm, başta ve sonda 1,5 × 1,5 m düzlük, küpeşte 70 ve 90 cm. Yürürlükteki metni kontrol et; KKTC'de belediyenin şartı geçerli."


def _parking(p):
    import re

    from core import site_more as sm
    text = str(p.get("flats") or "")
    flats = [(int(n), float(a.replace(",", "."))) for n, a in re.findall(r"(\d{1,4})\s*(?:[x×*]|adet|daire|tane)\s*(?:daire\s*)?(\d{2,4}(?:[.,]\d+)?)", text.lower())]
    if not flats:
        raise ValueError("Kaç daire, brüt kaç metrekare? Örneğin 6x95, 4x140.")
    if any(not 1 <= n <= 5000 or not 10 <= a <= 5000 for n, a in flats):
        raise ValueError("Daire sayısı ya da alanı olağan dışı.")
    total, rows = sm.parking(flats)
    area = total * 25
    return [f"En az {total} otopark yeri: " + ", ".join(f"{n} daire × {tr(a)} m² → {tr(x)}" for n, a, x in rows) + ".",
            f"Yer başına manevrayla 20–25 m² say: yaklaşık {tr(total * 20)}–{tr(area)} m²."], (
        "Türkiye Otopark Yönetmeliği (25.3.2021): 80 m² altı 3 daireye 1, 80–120 m² 2 daireye 1, 120–180 m² 1, üstü 2. Belediye artırmış olabilir; KKTC'de imar emrine bak. Ziyaretçi ve engelli yeri ayrı.")


def _insulation(p):
    import re

    from core import site_more as sm
    from core.turkish import fold
    said = str(p.get("layers") or "")
    found, unknown = [], []
    for bit in re.split(r"\s*(?:[;+/]|,(?!\d)|\sve\s)\s*", said):
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(mm|cm)?", bit)
        name = re.sub(r"\d+(?:[.,]\d+)?\s*(?:mm|cm)?", " ", bit).strip()
        if not name:
            continue
        hit = sm.conductivity(name)
        if hit is None or m is None:
            unknown.append(bit.strip())
            continue
        found.append((name, float(m[1].replace(",", ".")) / (10 if m[2] == "mm" else 1), hit[1]))
    if not found:
        raise ValueError("Katmanları kalınlığıyla söyle: sıva 2, tuğla 19, eps 5.")
    if unknown:
        raise ValueError(f"Şunu bilmiyorum ya da kalınlığı yok: {', '.join(unknown)[:120]}.")
    e = fold(str(p.get("element") or "duvar"))
    kind = "cati" if e.startswith(("cati", "tavan")) else "doseme" if e.startswith(("dos", "taban", "zemin")) else "duvar"
    layers = [(cm, lam) for _n, cm, lam in found]
    u = sm.u_value(layers, kind)
    out = [f"U = {tr(u)} W/m²K (toplam {tr(sum(cm for cm, _l in layers), 1)} cm)."]
    if p.get("target_u") not in (None, ""):
        target = _num(p, "target_u", 0.08, 5)
        soft = min(found, key=lambda x: x[2])
        name, lam = (soft[0], soft[2]) if soft[2] < .06 else ("eps", sm.LAMBDA["eps"])
        more = sm.needed(layers, lam, target, kind)
        out.append(f"U {tr(target)} için yeterli." if more <= 1e-6 else f"U {tr(target)} için {math.ceil(more - 1e-9)} cm daha {name} gerekir.")
    return out, "λ değerleri: " + ", ".join(f"{n} {tr(lam, 3)}" for n, _c, lam in found) + ". Isı köprüsü ve yoğuşma hesapta yok. TS 825 (2024) sınırları iklim bölgesine göre değişti; sınırı söylersen kalınlığı bulurum."


def _roof(p):
    from core import site_more as sm
    w, n1 = _metres(p, "width", 1, 200)
    ln, n2 = _metres(p, "length", 1, 500)
    pct = _num(p, "percent", 1, 300, 33)
    eaves = _num(p, "eaves", 0, 5, 0)
    hipped = p.get("hipped") in (True, "true", "True", 1)
    r = sm.roof(w, ln, pct, eaves, hipped)
    out = [f"{'Kırma' if hipped else 'Beşik'} çatı, %{tr(pct)} ({tr(r['degrees'], 1)}°): mahya duvar üstünden {tr(r['height'])} m yüksekte, mertek {tr(r['rafter'])} m, çatı alanı {tr(r['area'])} m².",
           f"Mahya boyu {tr(r['ridge'])} m" + (f", eğik dere/mahya {tr(r['hip'])} m." if hipped else ".") + f" Kiremit (m²'ye 15) yaklaşık {tr(math.ceil(r['area'] * 15 * 1.05), 0)} adet."]
    return out, n1 + n2 + f"Saçak {tr(eaves)} m, mahya uzun kenar boyunca, kiremitte %5 fire. Mertek kesiti ve yükler statik hesabın işi."


def _daylight(p):
    from core import site_more as sm
    floor, glass = _num(p, "area", 1, 5000), _num(p, "glass", 0.05, 2000)
    depth, head = _num(p, "depth", 0, 100, 0), _num(p, "head", 0, 20, 0)
    r = sm.daylight(floor, glass, depth, head)
    word = "bol" if r["ratio"] >= .2 else "iyi" if r["ratio"] >= .125 else "sınırda" if r["ratio"] >= .1 else "az"
    out = [f"Cam/döşeme oranı {tr(r['ratio'], 3)} (1/{tr(1 / r['ratio'], 1)}): ışık {word}." + (f" 1/8 için {tr(floor / 8 - glass)} m² daha cam gerekir." if r["ratio"] < .125 else "")]
    if r["reach"]:
        out.append(f"Pencere üstü {tr(head)} m iken doğal ışık yaklaşık {tr(r['reach'], 1)} m içeri ulaşır" + (f"; oda {tr(depth)} m derin, arkası karanlık kalır." if r["deep"] else "."))
    return out, "Kabaca kural: 1/8 iyi, 1/10 en az; derinlik pencere üstünün 2,5 katı. Karşı bina, saçak ve cam geçirgenliği hesapta yok."


def _pool(p):
    from core import site_more as sm
    w, n1 = _metres(p, "width", 0.5, 100)
    ln, n2 = _metres(p, "length", 0.5, 100)
    a, n3 = _metres(p, "shallow", 0.1, 10, 1.4)
    b, n4 = _metres(p, "deep", 0.1, 10, a)
    r = sm.pool(w, ln, min(a, b), max(a, b))
    return [f"{tr(r['m3'])} m³ su ({tr(r['m3'] * 1000, 0)} litre). İç yüzey kaplaması {tr(r['tiles'])} m².",
            f"Bahçe hortumuyla (25 L/dk) {tr(r['hours'], 0)} saatte dolar. Suyu 5 saatte bir çevirmek için filtre {tr(r['pump'], 1)} m³/saat."], n1 + n2 + n3 + n4 + "Taban düz eğimli sayıldı; merdiven, taşma kanalı ve fire yok."


RUN = {"stairs": (_stairs, "Merdiven"), "zoning": (_zoning, "İmar hesabı"), "takeoff": (_takeoff, "Metraj"), "slope": (_slope, "Eğim"),
       "scale": (_scale, "Ölçek"), "sun": (_sun, "Güneş analizi"), "ramp": (_ramp, "Engelli rampası"), "parking": (_parking, "Otopark"), "insulation": (_insulation, "Isı yalıtımı"),
       "roof": (_roof, "Çatı"), "daylight": (_daylight, "Gün ışığı"), "pool": (_pool, "Havuz")}


def run(parameters: dict, player=None, session_memory=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "").strip().lower()
    if action not in RUN:
        return "Hangi hesap: merdiven, imar, metraj, eğim, ölçek, güneş, rampa, otopark, yalıtım, çatı, gün ışığı ya da havuz?"
    do, title = RUN[action]
    try:
        lines, note = do(p)
    except (ValueError, TypeError) as exc:
        return f"Hesaplayamadım: {exc}"
    report = "\n".join(lines) + (f"\nVarsayım: {note}" if note else "")
    if player is not None and callable(getattr(player, "show_content", None)):
        player.show_content(title, report)
    return report
