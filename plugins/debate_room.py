"""Tartışma Odası: open a room where JARVIS and ULTRON — two different free
brains — debate with the user (core/debate.py, gui/debate_room.py)."""
from __future__ import annotations

PLUGIN = {
    "name": "debate_room",
    "description": (
        "The debate room (Tartışma Odası): JARVIS and ULTRON, each on a DIFFERENT model, argue a question WITH the user, out loud; "
        "FRIDAY is not one of them. Open it when the user says 'tartışma odasını aç', 'odayı aç', 'Jarvis'le tartışalım', "
        "'Ultron'la tartışalım', 'Jarvis ve Ultron X'i tartışsın' (action=open, topic=X) and then say nothing yourself. WHILE THE "
        "ROOM IS OPEN it hears the user by itself: do not call this tool for what he says there. Only when he begins with your name "
        "is he talking to you: 'Friday, sence kim haklı?' → action=read gives you what was said so far, then answer in one or two "
        "sentences. 'devam edin' → continue; 'özetle' → summary; 'dur' / 'susun' → stop; 'odayı kapat' → close; "
        "'sesli konuşun' → voice_on; 'sessiz olun' → voice_off."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "open | read | say | continue | summary | stop | close | voice_on | voice_off"},
            "topic": {"type": "STRING", "description": "open: the question to debate (optional)"},
            "text": {"type": "STRING", "description": "say: the user's words, verbatim"},
            "voice": {"type": "BOOLEAN", "description": "open: speak the lines aloud (default on)"},
        },
        "required": [],
    },
}

ACTIONS = ("open", "read", "say", "continue", "summary", "stop", "close", "voice_on", "voice_off")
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
        if action == "read":
            from core import debate
            return debate.said_so_far() or "Odada henüz bir şey konuşulmadı."
        if action == "open":
            topic = str(p.get("topic") or "").strip()
            player.debate("open", {"topic": topic, "voice": p.get("voice", True) is not False})
            if topic:
                player.debate("say", {"text": topic})
                return "Tartışma odası açıldı; JARVIS ve ULTRON konuyu tartışmaya başladı. Sen bir şey söyleme."
            return "Tartışma odası açık ve konuyu bekliyor. Sen bir şey söyleme."
        if action == "say":
            text = str(p.get("text") or "").strip()
            if not text:
                return "Odaya iletilecek söz yok."
            if not getattr(player, "debate_open", True):
                player.debate("open", {"topic": "", "voice": True})
            player.debate("say", {"text": text})
            return "Odaya iletildi; JARVIS ve ULTRON cevaplıyor. Sen bir şey söyleme."
        player.debate(action, {})
        return REPLIES[action]
    except Exception as exc:
        return f"Tartışma odası çalışmadı: {exc}"
