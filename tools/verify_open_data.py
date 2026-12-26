"""The free services FRIDAY asks, asked for real (CI): each must still answer in the shape the code reads."""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    from core import around, hours, money, open_data
    from plugins import _map_route, network_check
    asked = {
        "hava": (lambda: open_data.weather("Lefkoşa"), "şu an"),
        "saatlik": (lambda: open_data.weather_hours("Gazimağusa", date.today() + timedelta(days=1), (11, 14)), "°C"),
        "beton": (lambda: open_data.weather_hours("Gazimağusa", None, None, "beton"), "beton dökümü"),
        "kur": (lambda: open_data.currency("sterlin", "TL"), "TRY"),
        "değişim": (lambda: money.moved("USD", "TRY", "ay"), "En yüksek"),
        "altın": (lambda: money.metal("çeyrek altın", 1), "çeyrek altın ≈"),
        "yakında": (lambda: around.told("eczane", around.nearby("eczane", 35.12, 33.94), "Gazimağusa"), "uzakta"),
        "nalbur": (lambda: around.told("nalbur", around.nearby("nalbur", 35.18, 33.36), "Lefkoşa"), "uzakta"),
        "arazi": (lambda: around.ground_told(around.ground(35.28, 33.42), "Beşparmaklar"), "alçalıyor"),
        "yol": (lambda: _map_route.start({"origin": "Gazimağusa", "destination": "Girne", "stops": "Lefkoşa", "arrive": "10:00", "fuel_price": 45}), "gibi çık"),
        "hız": (lambda: network_check.speed_line(network_check._rate("down", 3), network_check._rate("up", 3)), "yükleme"),
    }
    from core import tls
    import urllib.request
    bad = 0
    for url in ("https://api.gold-api.com/price/XAU", "https://overpass-api.de/api/interpreter?data=%5Bout%3Ajson%5D%3Bnode(1)%3Bout%3B"):     # the phone's page asks these itself: they must let it
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"Origin": "https://fatmakahraman304-hash.github.io", "User-Agent": "Mozilla/5.0"}), timeout=30, context=tls.context())
            allowed = r.headers.get("Access-Control-Allow-Origin")
        except Exception as exc:
            allowed = f"{type(exc).__name__}: {exc}"
        ok = allowed in ("*", "https://fatmakahraman304-hash.github.io")
        bad += not ok
        print("OK  " if ok else "OLMADI", "telefondan:", url.split("/")[2], allowed, flush=True)
    for name, (ask, want) in asked.items():
        try:
            said = ask()
        except Exception as exc:
            said = f"{type(exc).__name__}: {exc}"
        ok = want in said
        bad += not ok
        print(("OK   " if ok else "OLMADI ") + f"{name}: {said}".replace("\n", " | "), flush=True)
    return min(bad, 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
