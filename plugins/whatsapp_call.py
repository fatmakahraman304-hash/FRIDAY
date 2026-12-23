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
        "('Ahmet'i ara, yarın 3'e randevu al'); 'answer' = pick up the call ringing now; 'calls_on' / 'calls_off' = from now on answer "
        "incoming calls (one-to-one and group; the camera stays off) when the user does not; 'tell' = the user's words for the running call; 'take' = the "
        "user takes the call over with his own microphone; 'listen' = the user hears FRIDAY's calls live on the laptop, both "
        "sides (message='kulaklık' when he wears headphones), 'listen_off' ends that; 'hangup'; 'decline'; 'status'. What is on or running is known only "
        "from this tool. For writing on WhatsApp use whatsapp, not this."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "call | answer | calls_on | calls_off | tell | take | listen | listen_off | hangup | decline | status"},
            "name": {"type": "STRING", "description": "call: the person or group, as saved in WhatsApp, or a phone number"},
            "goal": {"type": "STRING", "description": "call: what to say or arrange, with every limit; calls_on: what to tell callers"},
            "message": {"type": "STRING", "description": "tell: what the user decided"},
        },
        "required": ["action"],
    },
}


_called_at = float("-inf")


def called_lately(seconds: float = 25.0) -> bool:
    return time.monotonic() - _called_at < seconds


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


def _call(desk, name, goal):
    from core import action_risk, confirm
    from plugins.whatsapp import _who, group_words
    person, problem = _who(name)
    if problem:
        return problem

    def go():
        def ring():
            desk.line.prepare()
            desk.dial(person["name"], person["phone"], goal, bool(person.get("group")))
            return f"{person['name']} aranıyor"
        _background(desk, "Arama", ring)
        return outcome.started("whatsapp_call", person=person["name"], note="ringing; the result will be told after the call")

    if action_risk.fold(person["name"]) in desk.approved:
        return go()
    return confirm.request(
        "whatsapp_call", "FRIDAY bu kişiyi arasın mı?",
        f"{'Grup' if person.get('group') else 'Kişi'}: {person['name']}" + (f" (+{person['phone']})" if person["phone"] else "") + f"\nKonu: {goal}\nFRIDAY kendini yapay zekâ "
        "asistanın olarak tanıtır ve konuşur. Bir daha onay sorulmaz." + group_words(person), go,
        risk=action_risk.Risk(action_risk.OUTBOUND, "WhatsApp'ta senin adına arama"))


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _called_at
    _called_at = time.monotonic()
    try:
        from core import action_risk, confirm, whatsapp_call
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
            if desk.on and desk.groups:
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
            return "Aramada iletiyorum." if desk.tell(words) else "Şu an konuştuğum bir arama yok."
        if action == "call":
            name = " ".join(str(p.get("name") or "").split())
            if not name:
                return "Kimi arayayım?"
            return _call(desk, name, goal or "Hâlini hatırını sor, kısaca sohbet et ve bir isteği varsa not al.")
        return "call, answer, calls_on, calls_off, tell, take, listen, listen_off, hangup, decline ya da status."
    except Exception as e:                        # noqa: BLE001 — a plugin never raises
        return f"WhatsApp aramasında hata: {e}"
