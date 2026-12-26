"""The free services FRIDAY asks, asked for real (CI): each must still answer in the shape the code reads."""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    from core import hours, money, open_data, places
    from plugins import _map_route, network_check
    asked = {
        "hava": (lambda: open_data.weather("Lefkoşa"), "şu an"),
        "saatlik": (lambda: open_data.weather_hours("Gazimağusa", date.today() + timedelta(days=1), (11, 14)), "°C"),
        "beton": (lambda: open_data.weather_hours("Gazimağusa", None, None, "beton"), "beton dökümü"),
        "kur": (lambda: open_data.currency("sterlin", "TL"), "TRY"),
        "değişim": (lambda: money.moved("USD", "TRY", "ay"), "En yüksek"),
        "altın": (lambda: money.metal("çeyrek altın", 1), "çeyrek altın ≈"),
        "yakında": (lambda: places.told("eczane", places.nearby("eczane", 35.12, 33.94), "Gazimağusa"), "uzakta"),
        "nalbur": (lambda: places.told("nalbur", places.nearby("nalbur", 35.18, 33.36), "Lefkoşa"), "uzakta"),
        "arazi": (lambda: places.ground_told(places.ground(35.28, 33.42), "Beşparmaklar"), "alçalıyor"),
        "yol": (lambda: _map_route.start({"origin": "Gazimağusa", "destination": "Girne", "stops": "Lefkoşa", "arrive": "10:00", "fuel_price": 45}), "gibi çık"),
        "hız": (lambda: network_check.speed_line(network_check._rate("down", 3), network_check._rate("up", 3)), "yükleme"),
    }
    bad = 0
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
