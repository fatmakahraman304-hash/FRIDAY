"""Tartışma Odası: open a room where JARVIS and FRIDAY — two different free
brains — debate with the user (core/debate.py, gui/debate_room.py)."""
from __future__ import annotations

PLUGIN = {
    "name": "debate_room",
    "description": (
        "The debate room (Tartışma Odası): JARVIS and FRIDAY, each on a DIFFERENT model, "
        "argue a question with the user; both answer in the room, in writing and (if voice is "
        "on) out loud. Open it when the user says 'tartışma odasını aç', 'odayı aç', 'Jarvis'le "
        "tartışalım', 'ikiniz tartışın', 'Jarvis ve Friday X'i tartışsın' (action=open, "
        "topic=X). WHILE THE ROOM IS OPEN pass EVERYTHING the user says to the room with "
        "action=say and text = their exact words, and then say nothing yourself — JARVIS "
        "and FRIDAY answer in the room. 'devam edin' / 'tartışmaya devam' → action=continue; "
        "'özetle' → summary; 'dur' / 'susun' → stop; 'odayı kapat' → close; "
        "'sesli konuşun' → voice_on; 'sessiz olun' → voice_off."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "open | say | continue | summary | stop | close | voice_on | voice_off"},
            "topic": {"type": "STRING", "description": "open: the question to debate (optional)"},
            "text": {"type": "STRING", "description": "say: the user's words, verbatim"},
            "voice": {"type": "BOOLEAN", "description": "open: speak the lines aloud (default on)"},
        },
        "required": [],
    },
}

ACTIONS = ("open", "say", "continue", "summary", "stop", "close", "voice_on", "voice_off")
REPLIES = {
    "continue": "Devam ediyorlar.", "summary": "Tartışmayı özetliyorum, odada.",
    "stop": "Durdurdum.", "close": "Tartışma odası kapandı.",
    "voice_on": "Artık sesli konuşuyorlar.", "voice_off": "Artık sadece yazıyorlar.",
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = dict(parameters or {})
        action = str(p.get("action") or "open").strip().lower()
        if action not in ACTIONS:
            return f"'{action}' bilinmiyor. Seçenekler: {', '.join(ACTIONS)}."
        if player is None or not callable(getattr(player, "debate", None)):
            return "Tartışma odası masaüstündeki FRIDAY'da açılır."
        if action == "open":
            topic = str(p.get("topic") or "").strip()
            player.debate("open", {"topic": topic, "voice": p.get("voice", True) is not False})
            if topic:
                player.debate("say", {"text": topic})
                return ("Tartışma odası açıldı. JARVIS ve FRIDAY konuyu tartışıyor; araya "
                        "girmek için konuşman yeterli.")
            return "Tartışma odası açık. Konuyu söyle, JARVIS ve FRIDAY tartışsın."
        if action == "say":
            text = str(p.get("text") or "").strip()
            if not text:
                return "Odaya iletilecek söz yok."
            if not getattr(player, "debate_open", True):
                player.debate("open", {"topic": "", "voice": True})
            player.debate("say", {"text": text})
            return "Odaya iletildi; JARVIS ve FRIDAY cevaplıyor. Sen bir şey söyleme."
        player.debate(action, {})
        return REPLIES[action]
    except Exception as exc:
        return f"Tartışma odası çalışmadı: {exc}"
