"""Şantiye defteri: 'şantiye notu: bodrum perde demiri bağlandı', 'bugün şantiyede ne oldu', 'bu haftanın şantiye raporunu Word yap'.

Notes come from the phone on site or from the laptop (core/site_diary.py); the report is written on the laptop.
"""
from __future__ import annotations

PLUGIN = {
    "name": "site_diary",
    "description": (
        "Şantiye defteri (telefon ve laptop aynı defteri tutar): 'şantiye notu: …', 'şantiyede şunu yaz' → add; 'şantiyede ne oldu' → list; "
        "'şantiye raporu çıkar / Word yap' → report (tarihli Word dosyası; her günün havasıyla: city şantiyenin yeri, boşsa kullanıcının şehri); 'son şantiye notunu sil' → undo. action: add | list | report | undo. "
        "kind: iş | sorun | karar | ölçü | teslimat."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | list | report | undo"},
        "text": {"type": "STRING", "description": "add: not, kullanıcının sözleriyle"},
        "kind": {"type": "STRING", "description": "iş | sorun | karar | ölçü | teslimat"},
        "project": {"type": "STRING", "description": "Hangi proje ya da şantiye"},
        "city": {"type": "STRING", "description": "report: şantiyenin olduğu şehir"},
        "days": {"type": "INTEGER", "description": "list/report: son kaç gün (varsayılan 7)"},
    }, "required": ["action"]},
}


def _folder():
    from actions.file_controller import _get_documents
    return _get_documents() / "FRIDAY" / "Santiye"


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from datetime import datetime, timedelta

        from core import site_diary as sd
        from memory import memory_manager as mm
        p = parameters or {}
        action, project = str(p.get("action") or "list").strip().lower(), " ".join(str(p.get("project") or "").split())[:60]
        now = datetime.now()
        if action == "add":
            text = str(p.get("text") or "").strip()
            if not text:
                return "Deftere ne yazayım?"
            when = now
            with mm._lock:                             # looking for a free second and writing there is one step: two notes at once kept only one
                taken = (mm.load_memory() or {}).get("notes") or {}
                while sd.key_for(when) in taken:
                    when += timedelta(seconds=1)
                mm.remember(sd.key_for(when), sd.value_for(text, p.get("kind"), project), "notes")
            cut = " Uzun olduğu için sonu kesildi; kalanını ayrı not olarak söyle." if len(" ".join(text.split())) > sd.TEXT_MAX else ""
            return f"Şantiye defterine yazıldı ({when:%H:%M}).{cut}"
        if action not in ("list", "report", "undo"):
            return "add, list, report ya da undo."
        if action == "undo":
            rows = sd.entries(mm.load_memory())
            if not rows:
                return "Defterde silinecek not yok."
            mm.forget(sd.PREFIX + rows[-1]["when"], "notes")
            return f"Son şantiye notu silindi: {rows[-1]['text']}"
        try:
            days = min(366, max(1, int(p.get("days") or 7)))
        except (TypeError, ValueError):
            days = 7
        rows = sd.entries(mm.load_memory(), project, (now - timedelta(days=days - 1)).strftime("%Y-%m-%d"))
        if not rows:
            return f"Son {days} günde {project + ' için ' if project else ''}şantiye notu yok."
        text = sd.as_text(rows)
        if player and hasattr(player, "show_content"):
            player.show_content("ŞANTİYE DEFTERİ", text)
        if action == "list":
            return text
        from core.open_data import home_city
        weather = sd.weather_of(rows, " ".join(str(p.get("city") or "").split())[:60] or home_city())
        path = sd.write_report(rows, _folder(), project, weather)
        return f"Şantiye raporu hazır: {len(rows)} kayıt{', günlerin havasıyla' if weather else ''}. Dosya: {path}"
    except Exception as exc:
        return f"Şantiye defterine ulaşamadım: {exc}"
