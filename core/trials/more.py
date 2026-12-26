"""Trials of what the everyday tools have learned since: each through the tool itself, services by stand-in answers."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from core.trials import need
from core.trials._kit import patch, use
from core.trials.deep import trial


def _sky(days=7, **over):
    base = {"temperature_2m": 15, "precipitation_probability": 5, "precipitation": 0, "weather_code": 1, "wind_speed_10m": 12, "wind_gusts_10m": 20, "relative_humidity_2m": 60}
    start = datetime.combine(date.today(), datetime.min.time())
    out = {"time": [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(24 * days)]}
    out.update({k: [over[k](h // 24, h % 24) if k in over else v for h in range(24 * days)] for k, v in base.items()})
    return {"hourly": out}


@trial("hours", "örnek hava verisi")
def _hours(_tmp):
    from core import hours, open_data
    js = _sky(precipitation_probability=lambda d, h: 90 if d == 1 else 5, precipitation=lambda d, h: 2 if d == 1 else 0, weather_code=lambda d, h: 63 if d == 1 else 1)
    with patch.object(open_data, "geocode", lambda c: {"lat": 35.1, "lon": 33.9, "name": c}), patch.object(open_data, "_get", lambda *_a, **_k: js):
        noon = use("weather_report", {"city": "Mağusa", "time": "yarın öğlen"})
        need("Yarın 11:00–14:00" in noon and "yağmurlu" in noon and "%90" in noon, f"yarın öğleni söylemedi: {noon}")
        site = use("weather_report", {"city": "Mağusa", "work": "beton"})
        need("beton dökümü" in site and "Yarın (yağış)" in site and "07:00–18:00" in site, f"döküm günü yanlış: {site}")
    need(hours.job_of("piknik") == "", "piknik için şantiye ölçüsü kullandı")
    return True, "yarın öğleni saat saat söyledi; yağmurlu günü beton için eledi"


@trial("gold_and_change", "örnek fiyatlar")
def _gold(_tmp):
    from core import open_data

    def get(url, timeout=12):
        if "gold-api" in url:
            return {"price": 3110.34768}
        if ".." in url:
            return {"rates": {"2026-11-25": {"TRY": 40.0}, "2026-12-24": {"TRY": 42.0}}}
        return {"rates": {"TRY": 42.0}}
    with patch.object(open_data, "_get", get):
        gold = use("currency", {"base": "çeyrek altın", "amount": 2})
        need("13.505,80 TRY" in gold and "kuyumcu" in gold, f"çeyrek yanlış: {gold}")
        need("%5,0 arttı" in use("currency", {"base": "dolar", "since": "ay"}), "kurun değişimini yanlış söyledi")
    return True, "çeyreği içindeki altından hesapladı, doların bir aylık değişimini söyledi"


@trial("timers_pause")
def _pause(tmp):
    from core import timers
    with patch.object(timers, "_path", lambda: tmp / "timers.json"):
        use("timers", {"action": "start", "minutes": 10, "name": "fırın"})
        need("duraklatıldı" in use("timers", {"action": "pause", "name": "fırını"}), "duraklatmadı")
        need(timers.take_due(4e9) == [], "duraklatılmış sayaç çaldı")
        need("15 dakika" in use("timers", {"action": "extend", "minutes": 5}), "süre eklemedi")
        need("sürüyor" in use("timers", {"action": "resume"}) and len(timers.take_due(4e9)) == 1, "devam etmedi")
        use("timers", {"action": "watch_start"})
        need("1. tur" in use("timers", {"action": "watch_lap"}) and "Turlar" in use("timers", {"action": "watch_stop"}), "tur saymadı")
    return True, "duraklattı, uzattı, sürdürdü; kronometrede tur aldı"


@trial("expenses_monthly")
def _monthly(tmp):
    from core import expenses as ex
    with patch.object(ex, "_path", lambda: tmp / "gider.json"):
        need("1. günü 15.000 TL" in use("expenses", {"action": "monthly", "what": "kira", "amount": "15.000"}), "kirayı almadı")
        n = len(ex.load()["items"])
        ex.settle(date.today() + timedelta(days=62))
        need(len(ex.load()["items"]) in (n + 2, n + 3) and ex.load()["items"][-1]["category"] == "Fatura", "ayı gelince yazmadı")
        need("yazılmayacak" in use("expenses", {"action": "monthly", "what": "kira", "amount": "0"}), "durdurmadı")
        need("yok" in use("expenses", {"action": "monthly"}), "duranı listede tuttu")
    return True, "kirayı her ay bir kez kendisi yazdı, bitince yazmadı"


@trial("line_speed", "örnek ölçüm")
def _speed(_tmp):
    from plugins import network_check as nc
    with patch.object(nc, "tcp_ms", lambda *_a: 20), patch.object(nc, "dns_ms", lambda: 15), patch.object(nc, "local_ip", lambda: "192.168.1.9"), patch.object(nc, "_rate", lambda way, *_a: {"down": 48.0, "up": 9.0}[way]):
        text = use("network_check", {"speed": True})
    need("İndirme 48" in text and "yükleme 9,0" in text and "1 GB" in text, f"hız söylenmedi: {text}")
    return True, "indirme ve yükleme hızını, 1 GB'ın ne kadar süreceğini söyledi"
