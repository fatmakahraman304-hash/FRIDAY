"""Alışkanlık takibi: 'her gün 20 sayfa okumayı takip et', 'bugün eskiz yaptım', 'kaç gündür üst üste', 'alışkanlıklarım'."""
from __future__ import annotations

PLUGIN = {
    "name": "habits",
    "description": (
        "Alışkanlık takibi: 'her gün eskiz yapmayı takip et', 'haftada üç gün spor' → add (name, week); 'bugün eskiz yaptım', 'dün de yaptım' → done (name, date); 'onu geri al' → undo; "
        "'kaç gündür üst üste', 'alışkanlıklarım' → list; 'takibi bırak' → remove. Atlanan gün için azarlama ve moral dersi yok. Hatırlatma istenirse routines."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | done | undo | list | remove"},
        "name": {"type": "STRING", "description": "Alışkanlığın kısa adı"},
        "week": {"type": "NUMBER", "description": "add: haftada kaç gün (varsayılan 7)"},
        "date": {"type": "STRING", "description": "done / undo: YYYY-AA-GG (boş: bugün)"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from datetime import date

        from core import habit_log as hb
        from core.deadlines import parse_day
        p = parameters or {}
        action = str(p.get("action") or "list").strip().lower()
        name = " ".join(str(p.get("name") or "").replace("\x00", "").split())[:60]
        if action not in ("add", "done", "undo", "list", "remove"):
            return "add, done, undo, list ya da remove."
        today = date.today()
        with hb._lock:
            items = hb.load()
            h = hb.named(items, name) if name else items[0] if len(items) == 1 else None
            if action == "add":
                if not name:
                    return "Neyi takip edeyim?"
                try:
                    week = int(float(p.get("week") or 7))
                except (TypeError, ValueError, OverflowError):
                    week = 0
                if not 1 <= week <= 7:
                    return "Haftada kaç gün? 1 ile 7 arasında."
                same = next((x for x in items if hb.fold(x["name"]) == hb.fold(name)), None)
                if same:
                    same["week"] = week
                elif len(items) >= hb.MOST:
                    return f"En çok {hb.MOST} alışkanlık takip edebilirim."
                else:
                    items.append({"name": name, "week": week, "days": []})
                hb.save(items)
                return f"{name} takipte: {'her gün' if week == 7 else f'haftada {week} gün'}. Yaptığında söylemen yeter."
            if not items:
                return "Takip ettiğim alışkanlık yok."
            if action == "list":
                shown = [h] if name and h else items
                if player is not None and hasattr(player, "show_content"):
                    player.show_content("ALIŞKANLIKLAR", "\n\n".join(f"{hb.line(x, today)}\n{hb.month_of(x, today)}\n{hb.chart(x, today)}" for x in shown))
                return "\n".join(hb.line(x, today) + (f"; {hb.month_of(x, today)}" if hb.month_of(x, today) else "") for x in shown)
            if h is None:
                return "Hangisi? " + ", ".join(x["name"] for x in items) + "."
            if action == "remove":
                hb.save([x for x in items if x is not h])
                return f"{h['name']} artık takip edilmiyor ({len(h['days'])} günlük kaydı silindi)."
            day = parse_day(str(p["date"])) if p.get("date") else today
            if day is None or day > today:
                return "Hangi gün? Gelecek bir gün yazılamaz."
            iso = day.isoformat()
            if action == "undo":
                if iso not in h["days"]:
                    return f"{h['name']} o gün zaten yazılı değil."
                h["days"].remove(iso)
                hb.save(items)
                return f"Silindi. {hb.line(h, today)}"
            if iso in h["days"]:
                return f"Zaten yazılı. {hb.line(h, today)}"
            h["days"] = sorted([*h["days"], iso])
            hb.save(items)
            return f"Yazıldı. {hb.line(h, today)}"
    except Exception as exc:
        return f"error: alışkanlık: {exc}"
