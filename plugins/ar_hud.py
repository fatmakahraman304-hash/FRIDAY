"""AR HUD: news, weather, the to-do list or the computer's state as holographic
pages over the live camera, turned with a wave of the hand (gui/ar_view.py)."""
from __future__ import annotations
from core.swallowed import note as _swallowed

import threading
import time

PLUGIN = {
    "name": "ar_hud",
    "description": (
        "Show things as an augmented-reality HUD: the camera opens full screen and holographic "
        "cards float in front of the user; they turn pages by waving a hand (right = next, "
        "left = back). USE THIS whenever the user says 'haberler', 'haberleri göster', "
        "'gündem', 'son dakika', 'X hakkındaki haberler' (topic=news, query=X), "
        "'hava durumunu HUD'da göster' / 'havayı göster' (topic=weather, city), "
        "'yapılacaklarımı göster' (topic=todo), 'sistemi göster' / 'bilgisayarın durumu HUD' "
        "(topic=system), 'kitaplığımı tara' / 'kitaplarımı göster' (topic=books: the camera "
        "labels every readable book spine; tapping one shows its card and summary; while it is "
        "open 'X kitabını aç' → action=pick, query=X; 'yeniden tara' → action=rescan), "
        "or asks to put any list in front of them as a HUD (topic=custom with "
        "title and items). Spoken page control: 'sonraki' / 'ileri' (action=next), "
        "'önceki' / 'geri' (action=prev), 'kapat' / 'HUD'ı kapat' (action=close). "
        "For a quick spoken weather answer without the HUD use weather_report instead."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "show (default) | next | prev | close | pick | rescan"},
            "topic": {"type": "STRING", "description": "news | weather | todo | system | books | custom"},
            "query": {"type": "STRING", "description": "news topic, e.g. 'yapay zekâ', 'Galatasaray'; empty = top stories"},
            "city": {"type": "STRING", "description": "for weather; empty = the user's own city"},
            "title": {"type": "STRING", "description": "custom: the header"},
            "items": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "custom: one card per item"},
            "camera": {"type": "BOOLEAN", "description": "false = no camera behind the cards"},
        },
        "required": [],
    },
}

PER_PAGE = 3


def _pages(cards: list[dict], per_page: int = PER_PAGE) -> list[list[dict]]:
    return [cards[i:i + per_page] for i in range(0, len(cards), per_page)] or [[]]


def _now() -> str:
    return time.strftime("%H:%M")


# ── content ─────────────────────────────────────────────────────────────────
def news_payload(query: str = "") -> dict:
    from core import news
    items = news.headlines(query, limit=15)
    cards = [{"meta": " · ".join(x for x in (it.get("source"), it.get("published")) if x),
              "title": it["title"], "body": ""} for it in items]
    return {"title": "HABERLER" if not query else f"HABERLER · {query.upper()}",
            "subtitle": f"{'Türkiye gündemi' if not query else 'Konu: ' + query} · {_now()} · {len(cards)} başlık",
            "pages": _pages(cards), "speak": f"{len(cards)} başlık var. İlki: {items[0]['title']}."}


def _home_city() -> str:
    try:
        from memory.memory_manager import load_memory
        city = (load_memory().get("identity") or {}).get("city") or {}
        return str(city.get("value") if isinstance(city, dict) else city or "").strip()
    except Exception:
        return ""


def weather_payload(city: str = "") -> dict:
    import urllib.parse
    from datetime import date
    from core import open_data as od
    city = city or _home_city()
    if not city:
        raise ValueError("Hangi şehrin havasını göstereyim?")
    g = od.geocode(city)
    if not g:
        raise ValueError(f"'{city}' diye bir yer bulamadım.")
    q = urllib.parse.urlencode({
        "latitude": g["lat"], "longitude": g["lon"], "timezone": "auto", "forecast_days": 7,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max"})
    js = od._get(f"https://api.open-meteo.com/v1/forecast?{q}")
    cur, d = js.get("current") or {}, js.get("daily") or {}
    cards = [{"meta": "şu an", "value": f"{round(cur.get('temperature_2m', 0))}°",
              "title": od.WMO.get(cur.get("weather_code"), ""),
              "body": " · ".join(x for x in (
                  f"hissedilen {round(cur['apparent_temperature'])}°" if cur.get("apparent_temperature") is not None else "",
                  f"rüzgâr {round(cur['wind_speed_10m'])} km/s" if cur.get("wind_speed_10m") is not None else "") if x)}]
    for i, day in enumerate((d.get("time") or [])[:7]):
        try:
            name = "Bugün" if i == 0 else "Yarın" if i == 1 else od.DAYS_TR[date.fromisoformat(day).weekday()]
        except (ValueError, IndexError):
            name = day
        rain = (d.get("precipitation_probability_max") or [None] * 7)[i]
        cards.append({"meta": name, "value": f"{round(d['temperature_2m_min'][i])}° / {round(d['temperature_2m_max'][i])}°",
                      "title": od.WMO.get(d["weather_code"][i], ""),
                      "body": f"yağış ihtimali %{rain}" if rain is not None else ""})
    return {"title": "HAVA DURUMU", "subtitle": f"{g['name']} · {_now()}", "pages": _pages(cards),
            "speak": f"{g['name']}: şu an {cards[0]['value']}, {cards[0]['title']}."}


def todo_payload() -> dict:
    from plugins import todo_list
    items = [k[len(todo_list.PREFIX):] for k in todo_list._items()]
    cards = [{"meta": f"madde {i}", "title": t, "body": ""} for i, t in enumerate(items, 1)]
    if not cards:
        cards = [{"meta": "liste", "title": "Yapılacaklar listen boş.", "body": "'Listeye … ekle' diyebilirsin."}]
    return {"title": "YAPILACAKLAR", "subtitle": f"{len(items)} madde · {_now()}", "pages": _pages(cards),
            "speak": f"Listende {len(items)} madde var." if items else "Listen boş."}


def system_payload() -> dict:
    import psutil
    cards = [{"meta": "işlemci", "value": f"%{round(psutil.cpu_percent(interval=0.4))}",
              "title": f"{psutil.cpu_count(logical=True)} çekirdek", "body": ""}]
    vm = psutil.virtual_memory()
    cards.append({"meta": "bellek", "value": f"%{round(vm.percent)}",
                  "title": f"{vm.used / 2**30:.1f} / {vm.total / 2**30:.1f} GB", "body": ""})
    try:
        import os
        du = psutil.disk_usage(os.path.abspath(os.sep))
        cards.append({"meta": "disk", "value": f"%{round(du.percent)}",
                      "title": f"{du.free / 2**30:.0f} GB boş", "body": ""})
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            cards.append({"meta": "pil", "value": f"%{round(bat.percent)}",
                          "title": "şarj oluyor" if bat.power_plugged else "pilde", "body": ""})
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        boot = time.time() - psutil.boot_time()
        cards.append({"meta": "açık kalma", "value": f"{int(boot // 3600)} sa", "title": f"{int(boot % 3600 // 60)} dk",
                      "body": ""})
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return {"title": "SİSTEM", "subtitle": f"Bu bilgisayar · {_now()}", "pages": _pages(cards),
            "speak": f"İşlemci {cards[0]['value']}, bellek {cards[1]['value']}."}


def books_payload() -> dict:
    return {"title": "KİTAPLIK", "subtitle": f"Tarama · {_now()}", "mode": "books", "pages": [[]],
            "speak": "Kitaplığını tarıyorum."}


def custom_payload(title: str, items) -> dict:
    if isinstance(items, str):
        items = [x for x in items.splitlines() if x.strip()]
    cards = [{"meta": f"{i:02d}", "title": str(t).strip()[:300], "body": ""}
             for i, t in enumerate(items or [], 1) if str(t).strip()]
    if not cards:
        raise ValueError("Gösterilecek madde yok.")
    return {"title": (title or "FRIDAY").upper()[:40], "subtitle": f"{len(cards)} madde · {_now()}",
            "pages": _pages(cards)}


BUILDERS = {"news": lambda p: news_payload(str(p.get("query") or "")),
            "weather": lambda p: weather_payload(str(p.get("city") or "")),
            "todo": lambda p: todo_payload(),
            "system": lambda p: system_payload(),
            "books": lambda p: books_payload(),
            "custom": lambda p: custom_payload(str(p.get("title") or ""), p.get("items"))}
OPENING = {"news": "Haberler HUD'da açılıyor — elini sağa savurarak sayfaları çevirebilirsin.",
           "weather": "Hava durumu HUD'da açılıyor.", "todo": "Yapılacaklar HUD'da.",
           "system": "Sistem durumu HUD'da.", "custom": "HUD'da gösteriyorum.",
           "books": "Kitaplığın taranıyor patron — kameraya kitapların sırtını göster."}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = dict(parameters or {})
        action = str(p.get("action") or "show").strip().lower()
        if player is None or not callable(getattr(player, "show_ar", None)):
            return "AR HUD bu cihazda yok; masaüstündeki FRIDAY'da açılır."
        if action in ("next", "prev", "close", "rescan"):
            player.ar_command(action)
            return {"next": "Sonraki sayfa.", "prev": "Önceki sayfa.", "close": "HUD kapandı.",
                    "rescan": "Yeniden tarıyorum."}[action]
        if action == "pick":
            query = str(p.get("query") or p.get("title") or "").strip()
            if not query:
                return "Hangi kitabı açayım?"
            player.ar_command("pick:" + query[:160])
            return f"'{query}' kitabını açıyorum."
        topic = str(p.get("topic") or ("custom" if p.get("items") else "news")).strip().lower()
        if topic not in BUILDERS:
            return f"'{topic}' için HUD yok. Seçenekler: haberler, hava, yapılacaklar, sistem, kitaplık."
        camera = p.get("camera", True) is not False

        def work():
            try:
                payload = BUILDERS[topic](p)
            except Exception as exc:
                msg = str(exc) or type(exc).__name__
                payload = {"title": "HUD", "subtitle": "açılamadı", "pages": [[{
                    "meta": "hata", "title": msg[:200], "body": ""}]]}
                if callable(getattr(player, "write_log", None)):
                    player.write_log(f"SYS: AR HUD açılamadı — {msg[:160]}")
            payload["camera"] = camera or topic == "books"
            payload["topic"] = topic
            player.show_ar(payload)

        threading.Thread(target=work, daemon=True, name=f"ar-hud-{topic}").start()
        return OPENING[topic]
    except Exception as exc:
        return f"HUD açılamadı: {exc}"
