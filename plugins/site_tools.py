"""An architect's quick sums, without a model and without the internet: stairs, zoning, quantities, slope, scale — and
where the sun is: which facade gets it, when, and how long the shadow is. web/site.js has the same sums for the phone;
tests/test_site_tools.py keeps the two equal."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

PLUGIN = {
    "name": "site_tools",
    "description": (
        "Exact architect's calculations, offline. action=stairs: 'merdiveni hesapla', kat yüksekliğinden basamak sayısı, rıht, genişlik, "
        "kol boyu. zoning: 'TAKS KAKS hesapla', taban oturumu, toplam inşaat alanı, kat sayısı. takeoff: metraj — tuğla, beton, "
        "seramik, boya. slope: eğim yüzde/derece/kot farkı. scale: ölçek çevirme. sun: 'güneş analizi', 'bu cephe ne zaman "
        "güneş alır', 'gölge boyu', gün doğumu/batımı. Use it instead of computing in your head; lengths in metres "
        "unless the name says cm. Say the assumption line it returns."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "stairs | zoning | takeoff | slope | scale | sun"},
        "height": {"type": "NUMBER", "description": "stairs: floor-to-floor height (m). sun: height of the thing casting the shadow (m)"},
        "tread_cm": {"type": "NUMBER", "description": "stairs: wanted tread depth in cm (else 63 − 2 × riser)"},
        "max_riser_cm": {"type": "NUMBER", "description": "stairs: highest riser allowed, default 17.5"},
        "plot": {"type": "NUMBER", "description": "zoning: plot area m²"},
        "taks": {"type": "NUMBER", "description": "zoning: e.g. 0.30"},
        "kaks": {"type": "NUMBER", "description": "zoning: emsal, e.g. 0.60"},
        "material": {"type": "STRING", "description": "takeoff: brick | concrete | tile | paint"},
        "area": {"type": "NUMBER", "description": "takeoff: net area m² (openings already taken off)"},
        "thickness_cm": {"type": "NUMBER", "description": "takeoff concrete: thickness in cm"},
        "piece_w_cm": {"type": "NUMBER", "description": "takeoff brick/tile: visible width of one piece"},
        "piece_h_cm": {"type": "NUMBER", "description": "takeoff brick/tile: visible height of one piece"},
        "joint_cm": {"type": "NUMBER", "description": "takeoff: joint, default 1 (brick) / 0.3 (tile)"},
        "waste_pct": {"type": "NUMBER", "description": "takeoff: waste, default 5 (brick, concrete) / 10 (tile, paint)"},
        "coats": {"type": "INTEGER", "description": "takeoff paint: coats, default 2"},
        "cover": {"type": "NUMBER", "description": "takeoff paint: m² one litre covers in one coat, default 10"},
        "rise": {"type": "NUMBER", "description": "slope: height difference (m)"},
        "run": {"type": "NUMBER", "description": "slope: horizontal length (m)"},
        "percent": {"type": "NUMBER", "description": "slope: percent, when the height difference is asked"},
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
          "trabzon": (41.003, 39.717), "muğla": (37.215, 28.364), "bodrum": (37.034, 27.430), "diyarbakır": (37.914, 40.230), "erzurum": (39.904, 41.268)}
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
         "tread_cm": "Basamak genişliği", "max_riser_cm": "En fazla rıht", "facade": "Cephe yönü", "rise": "Kot farkı", "percent": "Eğim"}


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
    return {"rise": rise, "set": down, "top": top, "walls": walls, "hours": hours}


# ── what is said ─────────────────────────────────────────────────────────────
def _stairs(p):
    h = _num(p, "height", 0.3, 20)
    r = stairs(h, _num(p, "tread_cm", 20, 45, 0) if p.get("tread_cm") else 0, _num(p, "max_riser_cm", 10, 22, 17.5))
    out = [f"{r['risers']} rıht × {tr(r['riser'])} cm, basamak {tr(r['tread'])} cm. Tek kolda yatay boy {tr(r['run'])} m, eğim {tr(r['angle'], 1)}°.",
           f"2 rıht + 1 basamak = {tr(r['step'], 1)} cm" + (" — rahat çıkılır." if r["easy"] else " — 60–65 dışında, rahatsız olur.")]
    if r["landing"]:
        out.append("18 rıhtı geçiyor; araya sahanlık koy.")
    return out, "En fazla rıht " + tr(_num(p, "max_riser_cm", 10, 22, 17.5)) + " cm alındı. Yürürlükteki yönetmeliğin sınırını ayrıca kontrol et."


def _zoning(p):
    plot, taks, kaks = _num(p, "plot", 1, 1e8), _num(p, "taks", 0.01, 1), _num(p, "kaks", 0.01, 30)
    r = zoning(plot, taks, kaks)
    whole = math.floor(r["floors"] + 1e-9)
    out = [f"Tabana en fazla {tr(r['ground'])} m², toplam inşaat {tr(r['total'])} m².",
           f"Tabanı tam kullanırsan {tr(r['floors'])} kat çıkar" + ("." if abs(r["floors"] - whole) < 1e-6 else f": {whole} tam kat, kalan {tr(r['total'] - whole * r['ground'])} m².")]
    return out, "Çekme mesafeleri, gabari ve emsal dışı alanlar hesaba katılmadı."


def _takeoff(p):
    kind = {"tuğla": "brick", "beton": "concrete", "seramik": "tile", "fayans": "tile", "karo": "tile", "boya": "paint"}.get(
        str(p.get("material") or "").strip().lower(), str(p.get("material") or "").strip().lower())
    if kind not in ("brick", "concrete", "tile", "paint"):
        raise ValueError("Ne sayayım: tuğla, beton, seramik ya da boya?")
    area = _num(p, "area", 0.01, 1e7)
    waste = _num(p, "waste_pct", 0, 50, 5 if kind in ("brick", "concrete") else 10)
    if kind == "concrete":
        t = _num(p, "thickness_cm", 1, 500)
        return [f"{tr(area * t / 100 * (1 + waste / 100))} m³ beton."], f"%{tr(waste)} zayiat eklendi; demir ve kalıp yok."
    if kind == "paint":
        coats, cover = int(_num(p, "coats", 1, 6, 2)), _num(p, "cover", 1, 30, 10)
        return [f"{tr(area * coats / cover * (1 + waste / 100), 1)} litre boya."], f"{coats} kat, litresi {tr(cover)} m² kapatır, %{tr(waste)} zayiat."
    joint = _num(p, "joint_cm", 0, 5, 1 if kind == "brick" else 0.3)
    w, h = _num(p, "piece_w_cm", 1, 300, 19 if kind == "brick" else 60), _num(p, "piece_h_cm", 1, 300, 13.5 if kind == "brick" else 60)
    n = pieces(area, w, h, joint, waste)
    return [f"{tr(n, 0)} adet {'tuğla' if kind == 'brick' else 'karo'}."], f"Parça {tr(w)}×{tr(h)} cm, derz {tr(joint)} cm, %{tr(waste)} zayiat."


def _slope(p):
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
        from memory.config_manager import read_config
        name = str((read_config() or {}).get("city") or "")
    hit = CITIES.get(name.replace("İ", "i").replace("I", "ı").lower())
    if not hit:
        raise ValueError(f"'{name}' listemde yok; enlem ve boylamını söyle." if name else "Hangi şehir? Ya da enlem ve boylam ver.")
    return *hit, name


def _zone(name: str):
    """The city's own clock when this computer knows it; None = the computer's."""
    if name.replace("İ", "i").replace("I", "ı").lower() not in CITIES:
        return None
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        return ZoneInfo("Asia/Nicosia" if CITIES[name.replace("İ", "i").replace("I", "ı").lower()][0] < 35.5 else "Europe/Istanbul")
    except (ZoneInfoNotFoundError, OSError):                    # Windows without the zone list
        return None


def _sun(p):
    lat, lon, name = _place(p)
    day = date.fromisoformat(str(p["day"])) if p.get("day") else date.today()
    facade = _num(p, "facade", 0, 360, 180)
    start = datetime(day.year, day.month, day.day, tzinfo=_zone(name)) if _zone(name) else datetime(day.year, day.month, day.day).astimezone()
    r = sun_day(lat, lon, start, facade)
    if r["rise"] is None:
        raise ValueError("O gün güneş hiç doğmuyor.")
    hm = lambda t: t.strftime("%H:%M")                                                      # noqa: E731
    out = [f"{name}, {day.strftime('%d.%m.%Y')}: doğuş {hm(r['rise'])}, batış {hm(r['set'])}; en yüksek {hm(r['top'][1])}'de {tr(r['top'][0], 1)}°."]
    for wall, w in r["walls"].items():
        out.append(f"{wall.capitalize()} cephe ({side_of(w['az'])}): " + (
            f"{tr(w['minutes'] / 60, 1)} saat güneş, " + " ve ".join(f"{hm(a)}–{hm(b)}" for a, b in w["spans"]) + "." if w["minutes"] else "güneş almıyor."))
    if p.get("height") not in (None, ""):
        h = _num(p, "height", 0.1, 1000)
        out.append(f"{tr(h)} m'lik kütlenin gölgesi: " + ", ".join(
            f"{hm(t)} {tr(h / math.tan(math.radians(alt)), 1)} m {side_of(az + 180)}" for t, alt, az in r["hours"][::2]) + ".")
    return out, "Komşu bina, ağaç ve arazi gölgesi yok. Saatler " + ("o şehrin" if _zone(name) else "bu bilgisayarın") + " saatine göre."


RUN = {"stairs": (_stairs, "Merdiven"), "zoning": (_zoning, "İmar hesabı"), "takeoff": (_takeoff, "Metraj"), "slope": (_slope, "Eğim"),
       "scale": (_scale, "Ölçek"), "sun": (_sun, "Güneş analizi")}


def run(parameters: dict, player=None, session_memory=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "").strip().lower()
    if action not in RUN:
        return "Hangi hesap: merdiven, imar, metraj, eğim, ölçek ya da güneş?"
    do, title = RUN[action]
    try:
        lines, note = do(p)
    except (ValueError, TypeError) as exc:
        return f"Hesaplayamadım: {exc}"
    report = "\n".join(lines) + (f"\nVarsayım: {note}" if note else "")
    if player is not None and callable(getattr(player, "show_content", None)):
        player.show_content(title, report)
    return report
