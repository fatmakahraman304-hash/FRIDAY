"""
core/open_data.py — live facts from free, keyless public services.

Weather and air quality: Open-Meteo (forecast, air quality, place search), no key, no account.
Exchange rates: Frankfurter (European Central Bank reference rates), no key.

The web app calls the same services from the phone (web/app.js weatherTool,
currencyTool). Standard library only; nothing raises — callers get text.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

WMO = {0: "açık", 1: "çoğunlukla açık", 2: "parçalı bulutlu", 3: "kapalı", 45: "sisli", 48: "kırağılı sis",
       51: "hafif çisenti", 53: "çisenti", 55: "yoğun çisenti", 56: "dondurucu çisenti", 57: "dondurucu çisenti",
       61: "hafif yağmurlu", 63: "yağmurlu", 65: "şiddetli yağmurlu", 66: "dondurucu yağmur", 67: "dondurucu yağmur",
       71: "hafif karlı", 73: "karlı", 75: "yoğun karlı", 77: "kar taneli", 80: "hafif sağanak", 81: "sağanak",
       82: "şiddetli sağanak", 85: "kar sağanağı", 86: "yoğun kar sağanağı", 95: "gök gürültülü fırtına",
       96: "dolu ile fırtına", 99: "şiddetli dolu ile fırtına"}
DAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


class BadAnswer(RuntimeError):
    TEXT = "site beklenmeyen bir yanıt verdi; biraz sonra yeniden dene"


def _get(url: str, timeout: int = 12) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "FRIDAY/1.0"})
    ctx = None
    try:
        from core import tls
        ctx = tls.context()
    except Exception:
        ctx = None
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        raw = r.read()
    try:
        js = json.loads(raw.decode("utf-8"))
    except ValueError:
        js = None
    if not isinstance(js, dict):
        raise BadAnswer(BadAnswer.TEXT)
    return js


def why(exc: Exception) -> str:
    """What went wrong in words: a site that changed its answer shows up here as a KeyError, which tells nobody anything."""
    return BadAnswer.TEXT if isinstance(exc, (KeyError, TypeError, AttributeError, IndexError)) else str(exc)


def degrees_now(js: dict) -> int:
    """The temperature the site gave. Without one there is nothing to say; it is never made up as 0."""
    now = (js.get("current") or {}).get("temperature_2m")
    if isinstance(now, bool) or not isinstance(now, (int, float)):
        raise BadAnswer("site şu anki sıcaklığı göndermedi")
    return round(now)


def home_city() -> str:
    """The city the user said they live in; "" when they never did."""
    try:
        from memory.memory_manager import load_memory
        city = (load_memory().get("identity") or {}).get("city") or {}
        said = str(city.get("value") if isinstance(city, dict) else city or "").strip()
        if said:
            return said
        from memory.config_manager import read_config
        return str((read_config() or {}).get("city") or "").strip()
    except Exception:
        return ""


def geocode(name: str) -> dict | None:
    q = urllib.parse.urlencode({"name": name, "count": 1, "language": "tr", "format": "json"})
    js = _get(f"https://geocoding-api.open-meteo.com/v1/search?{q}")
    res = (js.get("results") or [None])[0]
    if not res:
        return None
    return {"lat": res["latitude"], "lon": res["longitude"],
            "name": ", ".join(x for x in (res.get("name"), res.get("country")) if x)}


def weather_text(js: dict, place: str, days: int = 3) -> str:
    cur = js.get("current") or {}
    d = js.get("daily") or {}
    lines = [f"{place}: şu an {degrees_now(js)}°C, {WMO.get(cur.get('weather_code'), 'bilinmiyor')}"
             + (f", hissedilen {round(cur['apparent_temperature'])}°C" if cur.get("apparent_temperature") is not None else "")
             + (f", rüzgâr {round(cur['wind_speed_10m'])} km/s" if cur.get("wind_speed_10m") is not None else "") + "."]
    from datetime import date
    for i, day in enumerate((d.get("time") or [])[:max(1, days)]):
        try:
            name = "Bugün" if i == 0 else "Yarın" if i == 1 else DAYS_TR[date.fromisoformat(day).weekday()]
        except ValueError:
            name = day
        rain = (d.get("precipitation_probability_max") or [None] * 20)[i]
        lines.append(f"{name}: {round(d['temperature_2m_min'][i])}–{round(d['temperature_2m_max'][i])}°C, "
                     f"{WMO.get(d['weather_code'][i], '')}" + (f", yağış ihtimali %{rain}" if rain is not None else ""))
    return "\n".join(lines)


def weather(city: str = "", lat: float | None = None, lon: float | None = None, days: int = 3) -> str:
    try:
        place = city or "Bulunduğun yer"
        if lat is None or lon is None:
            if not city:
                return "Hangi şehir?"
            g = geocode(city)
            if not g:
                return f"'{city}' diye bir yer bulamadım."
            lat, lon, place = g["lat"], g["lon"], g["name"]
        q = urllib.parse.urlencode({
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": max(1, min(7, days)),
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max"})
        return weather_text(_get(f"https://api.open-meteo.com/v1/forecast?{q}"), place, days)
    except Exception as exc:
        return f"Hava durumu alınamadı: {why(exc)}"


def weather_hours(city: str, day, span, job: str = "") -> str:
    """One day or part of it, hour by hour, or the hours that suit a job outside (core/hours.py)."""
    from core import hours
    try:
        g = geocode(city)
        if not g:
            return f"'{city}' diye bir yer bulamadım."
        js = hours.fetch(g["lat"], g["lon"])
        return hours.work(js, g["name"], job) if job else hours.told(js, g["name"], day, span)
    except Exception as exc:
        return f"Hava durumu alınamadı: {why(exc)}"


AIR_WORDS = ((20, "iyi"), (40, "makul"), (60, "orta"), (80, "kötü"), (100, "çok kötü"), (float("inf"), "aşırı kötü"))      # the European index


def air_text(js: dict, place: str) -> str:
    cur, hourly = js.get("current") or {}, js.get("hourly") or {}
    now = cur.get("european_aqi")
    if not isinstance(now, (int, float)):
        return f"{place} için hava kalitesi verisi yok."

    def word(v):
        return next(w for top, w in AIR_WORDS if v <= top)
    parts = [f"{place}: hava kalitesi {word(now)} (Avrupa ölçeğinde {round(now)}, düşük olan iyi)"]
    parts += [f"{label} {round(cur[key])} µg/m³" for key, label in (("pm2_5", "ince toz (PM2.5)"), ("pm10", "PM10"), ("dust", "çöl tozu")) if isinstance(cur.get(key), (int, float)) and (key != "dust" or cur[key] >= 20)]
    text = ", ".join(parts) + "."
    if isinstance(cur.get("uv_index"), (int, float)):
        uv = cur["uv_index"]
        text += f" UV şu an {round(uv)} ({'düşük' if uv < 3 else 'orta' if uv < 6 else 'yüksek' if uv < 8 else 'çok yüksek'})."
    start = str(cur.get("time") or "")
    ahead = [(t, v) for t, v in zip(hourly.get("time") or [], hourly.get("european_aqi") or []) if t > start and isinstance(v, (int, float))][:24]
    if ahead:
        t, worst = max(ahead, key=lambda x: x[1])
        if word(worst) != word(now) and worst > now:
            text += f" Önümüzdeki 24 saatte en kötüsü {t[11:16]} sularında: {word(worst)} ({round(worst)})."
    return text + " Bu bir model tahmini, istasyon ölçümü değil."


def air(city: str = "", lat: float | None = None, lon: float | None = None) -> str:
    try:
        place = city or "Bulunduğun yer"
        if lat is None or lon is None:
            if not city:
                return "Hangi şehir?"
            g = geocode(city)
            if not g:
                return f"'{city}' diye bir yer bulamadım."
            lat, lon, place = g["lat"], g["lon"], g["name"]
        q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 2, "current": "european_aqi,pm2_5,pm10,dust,uv_index", "hourly": "european_aqi"})
        return air_text(_get(f"https://air-quality-api.open-meteo.com/v1/air-quality?{q}"), place)
    except Exception as exc:
        return f"Hava kalitesi alınamadı: {type(exc).__name__}"


def rain_soon(lat: float, lon: float, hours: int = 6, threshold: int = 50) -> dict | None:
    """The highest rain chance in the next `hours` if it reaches `threshold`: {"prob", "at"} — for
    'take an umbrella' when the user heads out. None when dry or unknown."""
    try:
        q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 2,
                                    "hourly": "precipitation_probability"})
        js = _get(f"https://api.open-meteo.com/v1/forecast?{q}", timeout=8)
        return rain_in(js, hours, threshold)
    except Exception:
        return None


def rain_in(js: dict, hours: int, threshold: int, now_iso: str | None = None) -> dict | None:
    from datetime import datetime
    h = js.get("hourly") or {}
    times, probs = h.get("time") or [], h.get("precipitation_probability") or []
    now = now_iso or datetime.now().strftime("%Y-%m-%dT%H:00")
    ahead = [(t, p) for t, p in zip(times, probs) if t >= now and p is not None][:hours]
    if not ahead:
        return None
    t, p = max(ahead, key=lambda x: x[1])
    return {"prob": int(p), "at": t[11:16]} if p >= threshold else None


CURRENCY_WORDS = {"dolar": "USD", "usd": "USD", "euro": "EUR", "avro": "EUR", "eur": "EUR", "sterlin": "GBP",
                  "pound": "GBP", "gbp": "GBP", "tl": "TRY", "lira": "TRY", "türk lirası": "TRY", "try": "TRY",
                  "frank": "CHF", "chf": "CHF", "yen": "JPY", "ruble": "RUB", "yuan": "CNY"}


def code(word: str) -> str:
    from core.turkish import alike, fold
    w = fold(word)
    return next((c for said, c in CURRENCY_WORDS.items() if alike(w, said)), w.upper()[:3])


def _money(n: float) -> str:
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".").removesuffix(",00")


def _rates_file():
    from core.identity import data_home
    return data_home() / "kurlar.json"


def currency(base: str = "USD", targets: str = "TRY,EUR", amount: float = 1.0, since: str = "") -> str:
    try:
        b = code(base) or "USD"
        import re
        from core import money
        if money.metal_of(base):
            to = re.split(r"\s*(?:,|;|/|\bve\b)\s*", str(targets or "TRY"))[0]
            return money.metal(base, float(amount or 1), code(to) if to and not money.metal_of(to) else "TRY")
        if money.metal_of(targets):
            return "status=ask Altını hangi paraya çevireyim? base=altın, targets=TRY olarak yeniden sor."
        if since:
            to = [code(t) for t in re.split(r"\s*(?:,|;|/|\bve\b)\s*", str(targets or "TRY")) if t.strip()]
            return money.moved(b, next((t for t in to if t != b), "TRY" if b != "TRY" else "USD"), since)
        tg = [code(t) for t in re.split(r"\s*(?:,|;|/|\bve\b)\s*", str(targets or "TRY")) if t.strip()]
        tg = [t for t in tg if t and t != b] or ["TRY" if b != "TRY" else "USD"]
        q = urllib.parse.urlencode({"base": b, "symbols": ",".join(tg), "amount": amount or 1})
        from core import statefile
        try:
            js = _get(f"https://api.frankfurter.dev/v1/latest?{q}")
            old = ""
        except Exception as exc:                                  # no internet: the last rates that were read, with their day
            kept = statefile.read(_rates_file(), {})
            kept = kept.get(b) if isinstance(kept, dict) else None
            if not isinstance(kept, dict) or not all(t in kept.get("rates", {}) for t in tg):
                raise
            js = {"amount": amount or 1, "date": kept.get("date", ""), "rates": {t: kept["rates"][t] * float(amount or 1) for t in tg}}
            old = f" Şu an kura ulaşamadım ({why(exc)}); bunlar son okuduğum kurlar."
        rates = js.get("rates") or {}
        if rates and not old:
            each = {t: v / float(js.get("amount") or 1) for t, v in rates.items()}
            all_kept = statefile.read(_rates_file(), {})
            same_day = (all_kept.get(b) or {}) if (all_kept.get(b) or {}).get("date") == js.get("date") else {}
            statefile.write(_rates_file(), {**all_kept, b: {"date": js.get("date", ""), "rates": {**(same_day.get("rates") or {}), **each}}})
        if not rates:
            return "Kur bulunamadı (bu para birimi desteklenmiyor olabilir)."
        amt = js.get("amount", amount or 1)
        parts = [f"{_money(float(amt))} {b} = {_money(v) if v >= 1 else f'{v:.4f}'.replace('.', ',')} {k}" for k, v in rates.items()]
        return "; ".join(parts) + f" (Avrupa Merkez Bankası, {js.get('date', '')})." + old
    except Exception as exc:
        return f"Kur alınamadı: {why(exc)}"
