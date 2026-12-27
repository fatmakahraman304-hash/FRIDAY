"""The free services FRIDAY asks, asked for real (CI): each must still answer in the shape the code reads."""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    from actions import web_search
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
        "ikinci servis": (lambda: around.told("eczane", [{"title": e["tags"].get("name", "?"), "lines": ["uzakta"]} for e in around._from_nominatim(("amenity=pharmacy",), 35.12, 33.94, 3)["elements"]], "Gazimağusa"), "uzakta"),
        "nalbur": (lambda: around.told("nalbur", around.nearby("nalbur", 35.18, 33.36), "Lefkoşa"), "uzakta"),
        "arazi": (lambda: around.ground_told(around.ground(35.28, 33.42), "Beşparmaklar"), "alçalıyor"),
        "yol": (lambda: _map_route.start({"origin": "Gazimağusa", "destination": "Girne", "stops": "Lefkoşa", "arrive": "10:00", "fuel_price": 45}), "gibi çık"),
        "arama": (lambda: web_search._search("KKTC imar yönetmeliği merdiven genişliği")[:900], "From the page itself"),
        "bing": (lambda: str([(r["title"], r["url"]) for r in web_search._bing_feed("KKTC imar yönetmeliği merdiven genişliği", 6, {"region": "tr-tr"})]), "http"),
        "haber": (lambda: web_search._news("Kıbrıs", "week")[:500], "Published:"),
        "haber akışı": (lambda: str(web_search._feed_news("Gazimağusa", 3)), "source"),
        "fiyat": (lambda: web_search._price("gazbeton 20 cm"), "Prices shown there"),
        "sayfa": (lambda: web_search._page("https://www.iana.org/help/example-domains")[:400], "Title:"),
        "hız": (lambda: network_check.speed_line(network_check._rate("down", 3), network_check._rate("up", 3)), "yükleme"),
    }
    from core import tls
    import urllib.request
    bad = 0
    for url in ("https://api.gold-api.com/price/XAU", "https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=%5Bamenity=pharmacy%5D%20Gazima%C4%9Fusa"):     # the phone's page asks these itself: they must let it
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"Origin": "https://fatmakahraman304-hash.github.io", "User-Agent": "FridayPersonalMap/1.0 (https://github.com/fatmakahraman304-hash/FRIDAY)"}), timeout=30, context=tls.context())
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
