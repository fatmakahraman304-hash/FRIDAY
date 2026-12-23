"""Dikte: 'söylediklerimi Word'e yaz', 'dikte başlat', 'dikteyi bitir'. The writing itself is core/dictation.py."""
from __future__ import annotations

PLUGIN = {
    "name": "dictation",
    "description": (
        "Sesli yazdırma: kullanıcının söylediklerini imlecin olduğu programa (Word, e-posta, tarayıcı…) kelimesi kelimesine yazar. 'Dikte başlat', "
        "'söylediklerimi yaz', 'ben söyleyeyim sen yaz' → start; 'dikteyi bitir' → stop. Dikte sürerken cevap verme ve söylenenleri komut sayma. "
        "Bir metni SENİN hazırlayıp yazman istenirse bunu değil computer_control aracını kullan."
    ),
    "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING", "description": "start | stop | status"}}, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import dictation
        action = str((parameters or {}).get("action") or "status").strip().lower()
        if action == "start":
            dictation.arm()
            return ("Dikte hazır. Kullanıcıya tek kısa cümle söyle: yazılacak yere tıklasın ve konuşsun; bitince 'dikteyi bitir' desin. "
                    "Bundan sonra, dikte bitene kadar söylediklerine cevap verme, hiçbir aracı çağırma; yalnız '.' de.")
        if action == "stop":
            return f"Dikte bitti; {dictation.stop()} parça yazıldı."
        if action != "status":
            return "start, stop ya da status."
        return "Dikte açık." if dictation.on() else "Dikte kapalı."
    except Exception as exc:
        return f"Dikteye ulaşamadım: {exc}"
