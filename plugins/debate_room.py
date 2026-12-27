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
        "'sesli konuşun' → voice_on; 'sessiz olun' → voice_off. 'Şu planı / dosyayı tartışın', 'masaya koy' → action=show, file=its full path "
        "(find it first when only its name was said). 'kanıt getirin' → proof (looks the claim up on the web). 'geçen tartışmaya devam' → last."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "open | read | show | proof | last | say | continue | summary | stop | close | voice_on | voice_off"},
            "topic": {"type": "STRING", "description": "open: the question to debate (optional)"},
            "file": {"type": "STRING", "description": "show: full path of the picture, plan, PDF or document to put on the table"},
            "text": {"type": "STRING", "description": "say: the user's words, verbatim"},
            "voice": {"type": "BOOLEAN", "description": "open: speak the lines aloud (default on)"},
        },
        "required": [],
    },
}

ACTIONS = ("open", "read", "show", "proof", "last", "say", "continue", "summary", "stop", "close", "voice_on", "voice_off")
REPLIES = {
    "proof": "İddiayı araştırıyorlar; sonuç kaynaklarıyla odada görünecek.",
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
        if action == "show":
            from pathlib import Path
            path = Path(str(p.get("file") or "").strip().strip('"')).expanduser()
            if not p.get("file") or not path.is_file():
                return f"Dosya bulunamadı: {path.name if p.get('file') else 'adı verilmedi'}. Masaya bir şey konmadı."
            player.debate("open", {"topic": "", "voice": p.get("voice", True) is not False})
            player.debate("show", {"file": str(path)})
            return f"{path.name} masaya konuyor; JARVIS ve ULTRON inceleyip konuşacak. Sen bir şey söyleme."
        if action == "last":
            from core import debate_table
            if not debate_table.kept():
                return "Kayıtlı bir tartışma yok."
            player.debate("open", {"topic": "", "voice": True})
            player.debate("last", {})
            return "Geçen tartışma açılıyor. Sen bir şey söyleme."
        player.debate(action, {})
        return REPLIES[action]
    except Exception as exc:
        return f"Tartışma odası çalışmadı: {exc}"
