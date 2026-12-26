"""The weather hour by hour, and what may be done outside in it: "yarın öğlen yağmur var mı", "bu hafta ne zaman beton dökebilirim".

The numbers are Open-Meteo's (free, no key); the limits for work are the usual ones of the trade and are said along with the answer,
because the material's own sheet and the crane's own book come first.
"""
from __future__ import annotations

import urllib.parse
from datetime import date, timedelta

PARTS = (("sabah", 7, 11), ("ogle", 11, 14), ("ikindi", 14, 17), ("aksam", 18, 22), ("gece", 22, 24))
FIELDS = "temperature_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m,wind_gusts_10m,relative_humidity_2m"
# job: (its name, lowest and highest °C, dry?, strongest gust km/h, highest humidity %, dry hours needed afterwards, what is said)
JOBS = {
    "beton": ("beton dökümü", 5, 32, True, 60, 101, 4, "5–32 °C, döküm ve ardından 4 saat yağışsız; gece dona dikkat"),
    "boya": ("dış cephe boyası", 5, 35, True, 40, 85, 3, "5–35 °C, nem %85 altı, 3 saat yağışsız"),
    "vinc": ("vinçle kaldırma", -10, 45, False, 45, 101, 0, "hamle 45 km/s altı; vincin kendi sınırı önce gelir"),
    "cati": ("çatı işi", 2, 38, True, 45, 101, 0, "kuru, hamle 45 km/s altı"),
    "olcu": ("arazide ölçü ve rölöve", 0, 38, True, 50, 101, 0, "kuru, 0–38 °C"),
}
_ALIAS = {"beton": "beton", "dokum": "beton", "sap": "beton", "harc": "beton", "boya": "boya", "siva": "boya", "cephe": "boya", "mantolama": "boya", "vinc": "vinc", "celik": "vinc",
          "montaj": "vinc", "cati": "cati", "membran": "cati", "yalitim": "cati", "olcu": "olcu", "rolove": "olcu", "santiye": "olcu", "gezi": "olcu"}
DAY_FROM, DAY_TO, LEAST = 7, 18, 4


def job_of(said: str) -> str:
    from core.turkish import fold
    t = fold(said)
    return next((j for w, j in _ALIAS.items() if w in t), "")


def asked(said: str, today: date | None = None) -> tuple[date | None, tuple[int, int] | None]:
    """"yarın öğlen" → (tomorrow, (11, 14)); "cuma saat 3'te" → (friday, (15, 16)); (None, None) when no single time was meant."""
    import re

    from core import turkish as tr
    today, t = today or date.today(), tr.fold(said)
    if not t or re.search(r"hafta(?!ya)|week|\b[2-7] gun\b", t):
        return None, None
    t = {"today": "bugun", "tomorrow": "yarin", "tonight": "bu gece"}.get(t, t)
    span = next(((a, b) for w, a, b in PARTS if re.search(rf"\b{w}", t)), None)
    clock = re.search(r"\b(\d{1,2})[:.]\d\d\b", t) or re.search(r"saat (\d{1,2})\b", t)
    hour = int(clock[1]) if clock else None
    if hour is not None and hour < 24:
        if "saat" in t and hour < 7 and not re.search(r"gece|sabah", t):
            hour += 12
        span = (hour, hour + 1)
    bare = re.sub(r"\bsaat \d{1,2}(?:[:.]\d\d)?(?:['’]?\w{1,3})?\b|\b\d{1,2}:\d\d(?:['’]\w{1,3})?\b|\b(?:sabah|ogle|ikindi|aksam|gece)\w*(?: sonra)?", " ", t)
    bare = " ".join(re.sub(r"\bbu\b", " ", bare).split())
    day = tr.day(bare, today) if bare else today
    return (day, span) if day and 0 <= (day - today).days < 7 else (None, None)


def fetch(lat: float, lon: float) -> dict:
    from core import open_data
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7, "hourly": FIELDS})
    return open_data._get(f"https://api.open-meteo.com/v1/forecast?{q}")


def rows(js: dict) -> list[dict]:
    h = js.get("hourly") or {}
    out = []
    for i, t in enumerate(h.get("time") or []):
        def v(key):
            x = (h.get(key) or [])[i:i + 1]
            return x[0] if x and isinstance(x[0], (int, float)) and not isinstance(x[0], bool) else None
        if v("temperature_2m") is not None:
            out.append({"day": t[:10], "hour": int(t[11:13]), "temp": v("temperature_2m"), "rain": v("precipitation_probability"), "mm": v("precipitation") or 0.0, "code": v("weather_code"),
                        "wind": v("wind_speed_10m") or 0.0, "gust": v("wind_gusts_10m") or 0.0, "damp": v("relative_humidity_2m") or 0.0})
    return out


def _day(d: date, today: date) -> str:
    from core.open_data import DAYS_TR
    return {0: "Bugün", 1: "Yarın"}.get((d - today).days, DAYS_TR[d.weekday()])


def told(js: dict, place: str, day: date, span: tuple[int, int] | None, today: date | None = None) -> str:
    from core.open_data import WMO
    today = today or date.today()
    mine = [r for r in rows(js) if r["day"] == day.isoformat() and (span[0] <= r["hour"] < span[1] if span else r["hour"] >= 6)]
    if not mine:
        return f"{place}: o saatin tahmini yok."
    when = _day(day, today) + (f" {span[0]:02d}:00" + (f"–{span[1]:02d}:00" if span[1] - span[0] > 1 else "") if span else "")
    low, high = round(min(r["temp"] for r in mine)), round(max(r["temp"] for r in mine))
    sky = max(mine, key=lambda r: (r["mm"], r["code"] or 0))
    chance = max((r["rain"] for r in mine if r["rain"] is not None), default=None)
    text = f"{place}, {when}: {low if low == high else f'{low}–{high}'}°C, {WMO.get(sky['code'], 'bilinmiyor')}"
    wet = [r for r in mine if (r["rain"] or 0) >= 40 or r["mm"] >= 0.3]
    text += f", yağış ihtimali %{round(chance)}" if chance is not None else ""
    if wet and not (span and span[1] - span[0] == 1):
        text += f" ({_runs([r['hour'] for r in wet])}, toplam {sum(r['mm'] for r in wet):.1f} mm)".replace(".", ",")
    gust = max(r["gust"] for r in mine)
    return text + f", rüzgâr {round(max(r['wind'] for r in mine))} km/s" + (f", hamlesi {round(gust)}" if gust >= 40 else "") + "."


def _runs(hours: list[int]) -> str:
    out: list[list[int]] = []
    for h in hours:
        if out and h == out[-1][1]:
            out[-1][1] = h + 1
        else:
            out.append([h, h + 1])
    return ", ".join(f"{a:02d}:00–{b:02d}:00" for a, b in out)


def _fits(r: dict, after: list[dict], job: tuple) -> str:
    """"" when the work may be done in this hour, else what stands against it."""
    _n, low, high, dry, gust, damp, later, _s = job
    if r["temp"] < low:
        return "soğuk"
    if r["temp"] > high:
        return "sıcak"
    if dry and any((x["rain"] or 0) >= 40 or x["mm"] >= 0.2 for x in [r, *after[:later]]):
        return "yağış"
    return "rüzgâr" if r["gust"] > gust else "nem" if r["damp"] > damp else ""


def work(js: dict, place: str, kind: str, now: tuple[str, int] | None = None, today: date | None = None) -> str:
    """The stretches of at least four daylight hours in which the job can be done, and why the other days are out."""
    from datetime import datetime
    today = today or date.today()
    now = now or (today.isoformat(), datetime.now().hour)
    job, every = JOBS[kind], rows(js)
    good, bad = [], []
    for d in dict.fromkeys(r["day"] for r in every):
        hours, why = [], {}
        for i, r in enumerate(every):
            if r["day"] != d or not DAY_FROM <= r["hour"] < DAY_TO or (r["day"], r["hour"]) < now:
                continue
            against = _fits(r, every[i + 1:], job)
            if against:
                why[against] = why.get(against, 0) + 1
            else:
                hours.append(r["hour"])
        runs = [x for x in _runs(hours).split(", ") if x and int(x[6:8]) - int(x[:2]) >= LEAST] if hours else []
        name = _day(date.fromisoformat(d), today)
        if runs:
            night = [r["temp"] for r in every if r["day"] == (date.fromisoformat(d) + timedelta(days=1)).isoformat() and r["hour"] < 8]
            frost = kind == "beton" and night and min(night) <= 0
            good.append(f"{name} {', '.join(runs)}" + (f" (gece {round(min(night))}°C: don, örtmek gerekir)" if frost else ""))
        elif why:
            bad.append(f"{name} ({max(why, key=why.get)})")
    head = f"{place}, {job[0]} için "
    text = head + ("uygun saatler: " + "; ".join(good) + "." if good else "önümüzdeki 7 günde dört saatlik uygun bir aralık görünmüyor.")
    return text + (f" Uygun değil: {', '.join(bad)}." if bad else "") + f" Ölçü: {job[7]}. Üç günden sonrası değişebilir."
