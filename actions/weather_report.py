"""The weather, told from real figures (Open-Meteo): now and the coming days, the hours that were asked about, the days fit for a job outside, or the air itself.
A search page is opened only when the service cannot be reached.
"""
from __future__ import annotations

from datetime import date
from urllib.parse import quote_plus

from core import hours, open_data
from core.swallowed import note as _swallowed

_ASK = ('status=ask Hangi şehrin havası? Kullanıcıya sor; söyleyince cevabı ver, sonra bir kez "Bu şehri hatırlayayım mı?" diye sor; evet derse save_memory ile (identity, city) kaydet.')


def _answer(wish: dict, city: str, when: str) -> str:
    if str(wish.get("air")).lower() == "true":
        return open_data.air(city=city)
    job, (day, span) = hours.job_of(str(wish.get("work") or "")), hours.asked(when)
    if job or span or (day and (day - date.today()).days > 1):               # today and tomorrow stand in the daily answer, with the weather now
        return open_data.weather_hours(city, day, span, job)
    return open_data.weather(city=city, days=7 if any(word in when for word in ("hafta", "week", "7")) else 3)


def weather_action(parameters: dict, player=None) -> str:
    wish = parameters or {}
    when = str(wish.get("time") or "today").strip().lower()
    city = str(wish.get("city") or "").strip() or open_data.home_city()       # "yarın hava nasıl": where the user lives, when they have said it
    said = _answer(wish, city, when) if city else _ASK
    if said.startswith("Hava durumu alınamadı"):
        try:
            from core import open_page
            if open_page.page("https://www.google.com/search?q=" + quote_plus(f"{city} hava durumu {when}")):
                said += " Tarayıcıda açtım."
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
    if player:
        player.write_log(f"FRIDAY: {said.splitlines()[0]}")
    return said


TOOL = {
    "name": "weather_report",
    "description": "Hava durumu: şu anki sıcaklık ve gökyüzü, önümüzdeki günlerin en düşük/en yüksek "
                   "sıcaklığı ve yağış ihtimali (gerçek veri). time: today | tomorrow | week ya da söylenen an ('yarın öğlen', 'cuma saat 15:00'): o saatler. "
                   "Dışarıda iş ('ne zaman beton dökebilirim', 'boya için hava uygun mu', 'vinç çalışır mı') → work=beton | boya | vinç | çatı | ölçü: uygun günler ve saatler. "
                   "'Hava kalitesi nasıl', 'toz var mı', 'UV kaç' → air=true.",
    "parameters": {"type": "OBJECT", "required": [], "properties": {
        "city": {"type": "STRING", "description": "Şehir; söylenmediyse boş bırak"},
        "time": {"type": "STRING", "description": "today | tomorrow | week | söylendiği gibi: 'yarın öğlen', 'cuma 15:00'"},
        "work": {"type": "STRING", "description": "Dışarıdaki iş: beton | boya | vinç | çatı | ölçü"},
        "air": {"type": "BOOLEAN", "description": "Hava durumu yerine hava kalitesi, çöl tozu ve UV"},
    }},
    "handler": weather_action,
}
