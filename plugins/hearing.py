"""Kulak sınavı: FRIDAY'in seni hangi canlı modelle en iyi anladığını kendi sesinle ölçer ve ona geçer. The work is core/hearing.py."""
from __future__ import annotations

PLUGIN = {
    "name": "hearing",
    "description": (
        "KULAK SINAVI: FRIDAY kullanıcıyı yanlış anlıyorsa ('beni hep yanlış anlıyorsun', 'dediklerimi duymuyorsun', 'kulak sınavı yap', 'beni daha iyi anla') → test: "
        "kullanıcı ekranda çıkan altı kısa cümleyi okur, bütün canlı ses modelleri aynı kaydı dinler, en iyi anlayana geçilir. Tek bir yanlış kelimede çağırma; önce düzelt. "
        "Son sonuç, kullanılan model ve ne kadar hızlı cevap verdiğin ('kaç saniyede cevap veriyorsun') → status. Sınavı bırakmak → stop. Eski sıraya dönmek → reset. Hoparlör ya da mikrofon seçmek bu değildir."
    ),
    "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING", "description": "test | status | stop | reset"}}, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import gemini, hearing, pace
        from memory.config_manager import get_plugin_config
        action = str((parameters or {}).get("action") or "test").strip().lower()
        if action == "status":
            last = get_plugin_config(hearing.NS).get("exam") or {}
            return f"Dinleyen model: {hearing.short(gemini.live_model())}." + (f" Son kulak sınavı ({last['at']}):\n{last['text']}" if last.get("text") else " Kulak sınavı henüz yapılmadı.") + (" " + pace.mine().line()).rstrip()
        if action == "stop":
            return "Kulak sınavını durdurdum." if hearing.stop() else "Süren bir kulak sınavı yok."
        if action == "reset":
            hearing.keep("")
            again = getattr(player, "hear_again", None)
            if callable(again):
                again()
            return "Dinleme modelini eski sırasına aldım."
        if action != "test":
            return "test, status, stop ya da reset."
        if player is None:
            return "Kulak sınavı bilgisayardaki FRIDAY'da yapılır."
        return hearing.exam(player) or ("[STARTED] Kulak sınavı başladı. Kullanıcıya TEK kısa cümle söyle: ekranda çıkan altı cümleyi sırayla okusun, sonra iki üç dakika beklesin. "
                                        "Cümleleri sen okuma, sonuç ekranda görünecek.")
    except Exception as exc:
        return f"Kulak sınavı başlayamadı: {exc}"
