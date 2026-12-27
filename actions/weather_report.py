from core.swallowed import note as _swallowed
import webbrowser
from urllib.parse import quote_plus


def weather_action(
    parameters: dict,
    player=None,
    session_memory=None,
) -> str:
    city     = parameters.get("city")
    when     = parameters.get("time", "today")  

    if not city or not isinstance(city, str) or not city.strip():
        from core.open_data import home_city
        city = home_city()                       # "yarın hava nasıl": where the user lives, when they have said it
    if not city:
        msg = "status=ask Hangi şehrin havası? Kullanıcıya sor; söyleyince cevabı ver, sonra bir kez \"Bu şehri hatırlayayım mı?\" diye sor; evet derse save_memory ile (identity, city) kaydet."
        _log(msg, player)
        return msg

    city = city.strip()
    when = (when or "today").strip().lower()
    days = 7 if any(w in when for w in ("hafta", "week", "7")) else 3
    # Real numbers to say aloud (Open-Meteo, free, no key); the browser only
    # when the service cannot be reached.
    from core import open_data
    if parameters.get("air") is True or str(parameters.get("air")).lower() == "true":
        msg = open_data.air(city=city)
        _log(msg.splitlines()[0], player)
        return msg
    from core import hours
    job = hours.job_of(str(parameters.get("work") or ""))
    day, span = hours.asked(when)
    from datetime import date
    if job or span or (day and (day - date.today()).days > 1):            # today and tomorrow stand in the daily answer, with the weather now
        msg = open_data.weather_hours(city, day, span, job)
    else:
        msg = open_data.weather(city=city, days=days)
    if msg.startswith("Hava durumu alınamadı"):
        try:
            from core import chrome_bridge
            url = f"https://www.google.com/search?q={quote_plus(f'weather in {city} {when}')}"
            if not chrome_bridge.show_page(url):
                webbrowser.open(url)
            msg += " Tarayıcıda açtım."
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    _log(msg.splitlines()[0], player)
    return msg


def _log(message: str, player=None) -> None:
    try:
        print(f"[Weather] {message}")
    except Exception:                      # a Windows console that cannot print Turkish letters
        print(f"[Weather] {message}".encode("ascii", "replace").decode())
    if player:
        try:
            player.write_log(f"FRIDAY: {message}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "weather_report",
    "description": "Hava durumu: şu anki sıcaklık ve gökyüzü, önümüzdeki günlerin en düşük/en yüksek "
                   "sıcaklığı ve yağış ihtimali (gerçek veri). time: today | tomorrow | week ya da söylenen an ('yarın öğlen', 'cuma saat 15:00'): o saatler. "
                   "Dışarıda iş ('ne zaman beton dökebilirim', 'boya için hava uygun mu', 'vinç çalışır mı') → work=beton | boya | vinç | çatı | ölçü: uygun günler ve saatler. "
                   "'Hava kalitesi nasıl', 'toz var mı', 'UV kaç' → air=true.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "city": {
                "type": "STRING",
                "description": "City name"
            },
            "time": {"type": "STRING", "description": "today | tomorrow | week | söylendiği gibi: 'yarın öğlen', 'cuma 15:00'"},
            "work": {"type": "STRING", "description": "Dışarıdaki iş: beton | boya | vinç | çatı | ölçü"},
            "air": {"type": "BOOLEAN", "description": "Hava durumu yerine hava kalitesi, çöl tozu ve UV"}
        },
        "required": [
        ]
    },
    "handler": weather_action,
}
