"""WhatsApp aramaları — FRIDAY senin asistanın olarak arar, açar, konuşur (core/whatsapp_call.py).

"WhatsApp aramalarına sen bak", "aramayı sen aç", "Ahmet'i ara, yarın 3'e randevu al", "5 olur de", "aramayı bana ver",
"aramayı kapat". Kendini yapay zekâ asistanın olarak tanıtır; konuşma bitince özetler.
"""
from __future__ import annotations

import threading
import time

from core import outcome
from core.swallowed import note as _swallowed

PLUGIN = {
    "name": "whatsapp_call",
    "description": (
        "FRIDAY SPEAKS on WhatsApp voice calls herself as the user's assistant. 'call' = ring a person and talk with them about goal "
        "('Ahmet'i ara, yarın 3'e randevu al'); 'answer' = pick up the call ringing now; 'join' = enter a group call that is ALREADY going on (name = the group, may be left out); 'calls_on' / 'calls_off' = from now on answer "
        "incoming calls (one-to-one and group; the camera stays off) when the user does not; 'tell' = the user's words for the running call; 'take' = the "
        "user takes the call over with his own microphone; 'listen' = the user hears FRIDAY's calls live on the laptop, both "
        "sides (message='kulaklık' when he wears headphones), 'listen_off' ends that; 'hangup'; 'decline'; 'status'. What is on or running is known only "
        "from this tool. For writing on WhatsApp use whatsapp, not this."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "call | answer | join | calls_on | calls_off | tell | take | listen | listen_off | hangup | decline | status"},
            "name": {"type": "STRING", "description": "call: the person or group, as saved in WhatsApp, or a phone number"},
            "goal": {"type": "STRING", "description": "call: what to say or arrange, with every limit; calls_on: what to tell callers"},
            "message": {"type": "STRING", "description": "tell: what the user decided"},
        },
        "required": ["action"],
    },
}


_called_at = float("-inf")
_called_for = ""                                     # which action; '' when not known


def called_lately(action: str = "", seconds: float = 25.0) -> bool:
    """Did the model already do this for what was just said? Having asked for the status is not having done it."""
    return time.monotonic() - _called_at < seconds and _called_for in ("", action)


def _background(desk, title, work):
    def go():
        try:
            text = work()
        except Exception as e:                    # noqa: BLE001 — the reason goes to the owner
            text = f"{title} olmadı: {e}"
            desk.say("Tell the user briefly: " + text[:300])
        try:
            desk.log(text)
        except Exception as e:                    # noqa: BLE001
            _swallowed(e)
    threading.Thread(target=go, daemon=True, name="whatsapp-call-work").start()


def _spoken_group(name: str) -> str:
    """"aile" for the group "Aile 🏡" when joining: here a group is always meant."""
    from core import whatsapp_contacts as book
    found = book.find_groups(name + " grubu")
    return found[0] if len(found) == 1 else ""


def _exact_group(name: str):
    from core import whatsapp_contacts as book
    return name if book.is_group(name) else None


def _call(desk, name, goal, join=False):
    from core import action_risk, confirm, provenance
    from plugins.whatsapp import _who, group_words
    person, problem = ({"name": name, "phone": "", "group": True}, "") if join else _who(name)
    if problem:
        return problem

    def go():
        def ring():
            desk.line.prepare()
            if join:
                desk.join(person["name"], goal)
                return f"{person['name']} aramasına katılıyorum"
            desk.dial(person["name"], person["phone"], goal, bool(person.get("group")))
            return f"{person['name']} aranıyor"
        _background(desk, "Arama", ring)
        return outcome.started("whatsapp_call", person=person["name"], note="ringing; the result will be told after the call")

    # The yes given once is for his own orders, not for one that turns up out of a message or a page (as in plugins/whatsapp.py).
    if action_risk.fold(person["name"]) in desk.approved and not person.get("guessed") and provenance.answered_since_read():
        return go()
    return confirm.request(
        "whatsapp_call", "FRIDAY bu aramaya katılsın mı?" if join else "FRIDAY bu kişiyi arasın mı?",
        f"{'Grup' if person.get('group') else 'Kişi'}: {person['name']}" + (f" (+{person['phone']})" if person["phone"] else "") + f"\nKonu: {goal}\nFRIDAY kendini yapay zekâ "
        "asistanın olarak tanıtır ve konuşur. Bir daha onay sorulmaz." + group_words(person), go,
        risk=action_risk.Risk(action_risk.OUTBOUND, "WhatsApp'ta senin adına arama"))


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _called_at, _called_for
    _called_at, _called_for = time.monotonic(), str((parameters or {}).get("action") or "").strip().lower()
    try:
        from core import action_risk, confirm, provenance, whatsapp_call
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        goal = str(p.get("goal") or "").strip()
        desk = whatsapp_call.get(player)
        if action == "status":
            return desk.status()
        if action == "calls_off":
            desk.set_on(False)
            return "WhatsApp aramalarına artık cevap vermiyorum."
        if action == "calls_on":
            def on():
                def begin():
                    desk.line.prepare()
                    desk.groups = True
                    desk.set_on(True, goal)
                    return "WhatsApp aramalarına bakıyorum; sen açmazsan ben açarım."
                _background(desk, "Aramalara bakma", begin)
                return outcome.started("whatsapp_call", what="watching for incoming calls")
            if desk.on and desk.groups and provenance.answered_since_read():
                return on()
            return confirm.request(
                "whatsapp_calls_on", "WhatsApp aramalarına FRIDAY cevap versin mi?",
                f"Sana gelen aramaları (birebir ve grup), sen {whatsapp_call.OWNER_FIRST} saniye içinde açmazsan FRIDAY açar, yapay zekâ "
                "asistanın olduğunu söyler ve konuşur. Grupta yalnız ona seslenilince konuşur. Kameran hiç açılmaz. 'Aramalara bakma' diyene kadar sürer.", on,
                risk=action_risk.Risk(action_risk.OUTBOUND, "WhatsApp aramalarına senin adına cevap"))
        if action == "answer":
            def pick():
                desk.line.prepare()
                return f"{desk.answer()} ile arama açılıyor"
            _background(desk, "Aramayı açma", pick)
            return outcome.started("whatsapp_call", what="answering")
        if action == "decline":
            return "Aramayı reddettim." if desk.line.press("decline").get("ok") else "Çalan bir WhatsApp araması görmüyorum."
        if action == "hangup":
            return "Aramayı bitiriyorum." if desk.hang_up() else "Süren bir WhatsApp araması yok."
        if action == "take":
            return "Arama sende, konuşabilirsin." if desk.hand_over() else "Şu an konuştuğum bir arama yok."
        if action in ("listen", "listen_headset"):
            headset = action == "listen_headset" or "kulakl" in action_risk.fold(p.get("message") or "")
            desk.set_listen("headset" if headset else "speaker")
            when = "Aramayı duyuyorsun" if desk.talk else "Bundan sonraki aramalarımı duyacaksın"
            return when + ("." if headset else "; hoparlör açıkken odayı dinlemem, bana yazarak söyle.")
        if action == "listen_off":
            desk.set_listen("")
            return "Aramaların sesini laptopta kapattım."
        if action == "tell":
            words = str(p.get("message") or goal).strip()
            if not words:
                return "Ne söyleyeyim?"
            if not provenance.answered_since_read():      # the caller's own words may not decide what he is told
                return ("NOT EXECUTED: the user has not answered since the caller's question came in. Ask them, and call this again with "
                        "THEIR words.")
            return "Aramada iletiyorum." if desk.tell(words) else "Şu an konuştuğum bir arama yok."
        if action == "join":
            name = " ".join(str(p.get("name") or "").split())
            if not name:
                groups = desk.going_on()
                if len(groups) != 1:
                    return outcome.ask("whatsapp_call", "Which group's call should FRIDAY join?", options=", ".join(groups[:6]) or "unknown")
                name = groups[0]
            elif name not in desk.going_on() and _exact_group(name) is None:
                name = _spoken_group(name) or name
            return _call(desk, name, goal or "Aramaya katıl, dinle, sana sorulursa yardımcı ol; konuşulanları bana özetle.", join=True)
        if action == "call":
            name = " ".join(str(p.get("name") or "").split())
            if not name:
                return "Kimi arayayım?"
            return _call(desk, name, goal or "Hâlini hatırını sor, kısaca sohbet et ve bir isteği varsa not al.")
        return "call, answer, join, calls_on, calls_off, tell, take, listen, listen_off, hangup, decline ya da status."
    except Exception as e:                        # noqa: BLE001 — a plugin never raises
        return f"WhatsApp aramasında hata: {e}"
