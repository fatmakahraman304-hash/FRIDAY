"""İki kez düzeltilince öğrenilen kurallar: göster, sil (core/corrections.py)."""
from __future__ import annotations

PLUGIN = {
    "name": "learned_rules",
    "description": (
        "FRIDAY'in, kullanıcı aynı şeyi iki kez düzeltince kendiliğinden öğrendiği kurallar. 'Benden ne öğrendin?', "
        "'düzeltmelerimden çıkardığın kurallar' → list; 'şu kuralı unut', 'ikinci kuralı sil' → forget (which = numara "
        "ya da kuralın sözleri). Mimari kuralı doğrudan öğretmek için architect action=teach."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "list | forget"},
        "which": {"type": "STRING", "description": "forget: numara ya da kuralın sözleri"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import corrections
        p = parameters or {}
        if str(p.get("action") or "list").strip().lower() == "forget":
            gone = corrections.forget(str(p.get("which") or ""))
            return f"Unuttum: {gone}" if gone else "Tek bir kuralla eşleşmedi; numarasını söyle.\n" + _listed(corrections)
        return _listed(corrections)
    except Exception as exc:                                   # a plugin never raises
        return f"Öğrenilen kurallara ulaşamadım: {exc}"


def _listed(corrections) -> str:
    have = corrections.rules()
    return "Düzeltmelerinden öğrendiklerim:\n" + "\n".join(f"{i}. {r}" for i, r in enumerate(have, 1)) if have else \
        "Henüz iki kez düzelttiğin bir şey olmadı; öğrenilmiş kural yok."
