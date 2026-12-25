"""Her yıl gelen günler: 'annemin doğum günü 14 Mart', 'yaklaşan önemli günler', 'evlilik yıldönümümüz ne zaman'."""
from __future__ import annotations

PLUGIN = {
    "name": "special_days",
    "description": (
        "Her yıl tekrarlanan günler (doğum günü, yıldönümü, yenileme günü), bütün cihazlarda aynı liste: 'annemin doğum günü 14 Mart' → add; 'yaklaşan önemli günler', "
        "'babamın doğum günü ne zaman' → list; 'onu listeden çıkar' → remove; 'takvimime ekle' → calendar (.ics dosyası). Bir hafta önce, bir gün önce ve o gün kendin hatırlatırsın. date: AA-GG, yıl biliniyorsa YYYY-AA-GG. "
        "Bir kerelik teslim için deadlines, saatli hatırlatma için reminder."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | list | remove | calendar"},
        "name": {"type": "STRING", "description": "Kimin / neyin günü: 'annemin doğum günü'"},
        "date": {"type": "STRING", "description": "add: AA-GG ya da YYYY-AA-GG"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from datetime import date

        from core import yearly
        from core.deadlines import left, say_day
        from memory import memory_manager as mm
        from plugins.deadlines import _fold
        p = parameters or {}
        action, name = str(p.get("action") or "list").strip().lower(), " ".join(str(p.get("name") or "").split())[:80]
        today = date.today()
        items = yearly.entries(mm.load_memory(), today)
        if action == "add":
            when = yearly.parse(p.get("date"))
            if not name:
                return "Kimin ya da neyin günü?"
            if when is None:
                return "Hangi gün? Günü ve ayı söylemen yeterli."
            if when[0] and date(when[0], when[1], min(when[2], 28)) > today:
                return "Bu yıl daha gelmedi; bir kerelik bir gün ise teslim ya da hatırlatma olarak yazayım."
            old = next((n for n, _d, _y in items if _fold(n) == _fold(name)), name)
            mm.remember(yearly.PREFIX + old, yearly.text_of(when), "notes")
            day = yearly.next_day(when, today)
            return f"Yazıldı: {old}, {say_day(day)} ({left(day, today)}). Yaklaşınca söylerim."
        if action not in ("list", "remove", "calendar"):
            return "add, list, remove ya da calendar."
        if not items:
            return "Kayıtlı önemli gün yok."
        if action == "calendar":
            from core import calendar_file as cf
            return cf.hand_out([cf.Event(n, d, repeat="FREQ=YEARLY", alarm=900) for n, d, _y in items], "Önemli günler")
        from core.turkish import pick
        hits = pick(name, items, lambda e: e[0])
        if not hits:
            return "Bu adla bir gün bulamadım. Kayıtlı olanlar: " + ", ".join(e[0] for e in items) + "."
        if action == "list":
            return "\n".join(f"{n}: {say_day(d)} — {left(d, today)}{f', {y}. yıl' if y else ''}" for n, d, y in hits)
        if len(hits) > 1:
            return "Hangisi? " + ", ".join(e[0] for e in hits) + "."
        mm.forget(yearly.PREFIX + hits[0][0], "notes")
        return f"{hits[0][0]} listeden çıktı."
    except Exception as exc:
        return f"error: önemli günler: {exc}"
