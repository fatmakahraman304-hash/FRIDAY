"""Proje hafızası — kararlar ve nedenleri, ölçüler, teslim tarihi, teslimde istenenler.

Kayıtlar projenin kendi klasöründedir (core/project_memory.py). Teslim yaklaşınca eksikleri
FRIDAY kendiliğinden söyler (core/initiative.py).
"""
from __future__ import annotations

PLUGIN = {
    "name": "project_memory",
    "description": (
        "Her projenin (mimari proje, ödev, iş) kendi hafızası: kararlar ve NEDENLERİ, parsel ve ölçüler, teslim tarihi, "
        "teslimde istenenler. 'Merdiveni neden kuzeye almıştık?', 'parsel kaç metreydi?' → ask (question=sözleri). "
        "Kullanıcı bir karar ya da neden söylerse → note (text=karar, why=yalnızca KULLANICININ söylediği neden). "
        "'Teslim 15 Ocak' → deadline (day=YYYY-AA-GG); 'teslimde kesit, render, maket isteniyor' → need (items virgülle); "
        "'maketi bitirdim' → done; bir ölçü/bilgi → fact (key, value); projenin özeti → brief. "
        "'Teslimleri hatırlatma' → reminders_off, geri açmak → reminders_on. project boşsa son mimari proje; mimari "
        "olmayan iş için adını ver. Genel kişisel bilgi için bunu değil save_memory'yi kullan."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "ask | note | fact | deadline | need | done | drop | brief | list | "
                                                    "reminders_on | reminders_off"},
        "project": {"type": "STRING", "description": "Proje adı (boş: son mimari proje)"},
        "question": {"type": "STRING", "description": "ask: kullanıcının sorusu, kendi sözleriyle"},
        "text": {"type": "STRING", "description": "note: karar"},
        "why": {"type": "STRING", "description": "note: kullanıcının söylediği neden; söylemediyse boş bırak"},
        "key": {"type": "STRING", "description": "fact: neyin bilgisi"},
        "value": {"type": "STRING", "description": "fact: değer (boş: sil)"},
        "day": {"type": "STRING", "description": "deadline: YYYY-AA-GG (boş: tarihi kaldır)"},
        "items": {"type": "STRING", "description": "need / done / drop: virgülle ayrılmış maddeler"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import project_memory as pm
        p = parameters or {}
        action = str(p.get("action") or "brief").strip().lower()
        name = str(p.get("project") or "").strip()
        if action in ("reminders_on", "reminders_off"):
            from memory.config_manager import save_plugin_config
            save_plugin_config("initiative", {"enabled": action.endswith("_on")})
            return "Teslim hatırlatmaları " + ("açık." if action.endswith("_on") else "kapalı; istersen yeniden açarım.")
        if action == "list":
            rows = [f"{pm.title(f)}" + (f" — teslim {pm.load(f)['deadline']}" if pm.load(f)["deadline"] else "")
                    for f in pm.all_folders()]
            return "Hafızası olan projeler:\n- " + "\n- ".join(rows) if rows else "Henüz hafızası olan bir proje yok."
        writes = action in ("note", "fact", "deadline", "need", "done", "drop")
        folder = pm.folder_for(name, create=writes and bool(name))
        if folder is None:
            return (f"'{name}' adında bir proje bulamadım." if name else
                    "Henüz bir mimari proje yok; hangi proje için olduğunu adıyla söyle.")
        if writes and name and not pm.load(folder)["name"] and not (folder / "plan.json").is_file():
            pm.set_name(folder, name)
        title = pm.title(folder)
        if action == "ask":
            return f"{title}:\n" + pm.answer(folder, str(p.get("question") or ""))
        if action == "note":
            if not str(p.get("text") or "").strip():
                return "Hangi kararı not edeyim?"
            row = pm.decide(folder, p["text"], str(p.get("why") or ""))
            return f"{title} için not ettim: {row['text']}" + (f" (neden: {row['why']})" if row["why"] else
                                                                " (neden söylenmedi)")
        if action == "fact":
            if not str(p.get("key") or "").strip():
                return "Neyin bilgisini kaydedeyim?"
            pm.set_fact(folder, p["key"], str(p.get("value") or ""))
            return f"{title}: {p['key']} = {p.get('value') or '(silindi)'}"
        if action == "deadline":
            try:
                day = pm.set_deadline(folder, str(p.get("day") or ""))
            except ValueError:
                return "Gün anlaşılamadı ya da takvimde yok; teslim gününü YYYY-AA-GG olarak ver."
            from datetime import date

            from core.deadlines import left, say_day
            when = date.fromisoformat(day) if day else None
            return f"{title} teslimi {say_day(when)}, {left(when, date.today())}. Yaklaşınca eksikleri söylerim." if day else f"{title}: teslim tarihi kaldırıldı."
        if action in ("need", "done", "drop"):
            from core.turkish import items as split
            items = split(p.get("items"))
            if not items:
                return "Hangi maddeler?"
            state = {"need": False, "done": True, "drop": None}[action]
            for item in items:
                if state is not False and not pm.has_need(folder, item):
                    return f"{title} için istenenler arasında '{item}' yok. Yazılı olanlar: {', '.join(pm.load(folder)['needs']) or 'hiçbiri'}."
                pm.set_need(folder, item, state)
            lacks = pm.missing(folder)
            return f"{title}: " + ("eksik kalanlar: " + ", ".join(lacks) if lacks else "teslim için eksik görünmüyor.")
        if action == "brief":
            return pm.brief(folder)
        return f"Bilinmeyen işlem: {action}"
    except ValueError as exc:
        return f"Kaydedemedim: {exc}"
    except Exception as exc:                                   # a plugin never raises
        return f"Proje hafızasına ulaşamadım: {exc}"
