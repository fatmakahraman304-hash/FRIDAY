"""Diğer mesaj uygulamaları — FRIDAY WhatsApp'taki gibi Telegram'da da asistanın olarak yazışır (core/telegram_web.py).

"Telegram'ı takip et", "Telegram'da Ahmet'le sen ilgilen", "Telegram'da Ahmet'e 5 olur de", "Telegram'da yazışmayı bırak".
Instagram ve Messenger sayfasını henüz bilmiyor: "Instagram sayfasını öğren" açık sayfanın yazısız iskeletini bir dosyaya
kaydeder; dosya geliştiriciye verilince o platform da eklenir.
"""
from __future__ import annotations

import time
from pathlib import Path

PLUGIN = {
    "name": "message_assistant",
    "description": (
        "FRIDAY as the user's assistant on messaging apps OTHER than WhatsApp (for WhatsApp use whatsapp). platform=telegram works fully: "
        "'take_over' = FRIDAY herself carries on the whole conversation with one person or group, answering every reply ('Telegram'da Ahmet'le "
        "sen ilgilen'); 'tell' = the user's decision for a running conversation; 'stop'; 'forget'; 'status'; 'unread' = who has written and waits; 'catch_up' = what was talked about with name; 'watch_on' / 'watch_off' = say "
        "when somebody writes. The user's yes is asked once per person. What is followed or running is known ONLY from this tool: call it "
        "every time. platform=instagram | messenger: only action='learn' for now (saves the open page's structure, without anybody's words, "
        "to a file the user can hand to the developer). For ONE fixed message use send_message. Discord is not offered: it closes accounts "
        "that are automated."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "platform": {"type": "STRING", "description": "telegram | instagram | messenger"},
            "action": {"type": "STRING", "description": "unread | catch_up | take_over | tell | stop | forget | status | watch_on | watch_off | learn"},
            "name": {"type": "STRING", "description": "the person or group, exactly as written in that app"},
            "goal": {"type": "STRING", "description": "take_over: what to achieve and what is allowed, in the user's words"},
            "message": {"type": "STRING", "description": "tell: what the user decided or wants said"},
        },
        "required": ["platform", "action"],
    },
}

PAGES = {"instagram": ("Instagram", "instagram.com/direct"), "messenger": ("Messenger", "facebook.com/messages"),
         "whatsapp": ("WhatsApp", "web.whatsapp.com"), "telegram": ("Telegram", "web.telegram.org")}
_called_at = float("-inf")
_called_for = ""                                     # which action; '' when not known


def called_lately(action: str = "", seconds: float = 25.0) -> bool:
    """Did the model already do this for what was just said? Having asked for the status is not having done it."""
    return time.monotonic() - _called_at < seconds and _called_for in ("", action)


def platform_of(text: str) -> str:
    from core.action_risk import fold
    t = fold(text)
    for key, words in {"telegram": ("telegram", "tg"), "instagram": ("instagram", "insta", "ig"),
                       "messenger": ("messenger", "facebook", "fb"), "discord": ("discord",), "whatsapp": ("whats", "wp")}.items():
        if any(w == t or (len(w) > 2 and w in t) for w in words):
            return key
    return ""


def _who(name: str):
    return {"name": name, "phone": "", "unknown": True}, ""      # there is no address book: only an exact chat title opens


def _desktop() -> Path:
    from core import places
    p = places.known("desktop")
    return p if p.is_dir() else Path.home()


def _learn(platform: str, player) -> str:
    from core import chrome_bridge
    app, address = PAGES[platform]
    if not chrome_bridge.available():
        return chrome_bridge.why_not()
    try:
        got = chrome_bridge.Bridge.get().call("skeleton", 40, site=platform) or {}
    except chrome_bridge.BridgeError as e:
        return f"{app} sayfasını okuyamadım ({e}). Chrome'da {address} adresini aç, bir sohbete gir, sonra yeniden söyle."
    path = _desktop() / f"friday-{platform}-sayfa.txt"
    path.write_text(f"{got.get('host')} {got.get('path')} {got.get('size')} satır={got.get('lines')}\n{got.get('text')}", encoding="utf-8")
    if player:
        player.write_log(f"[mesaj] {app} sayfasının iskeleti kaydedildi: {path}")
    return (f"{app} sayfasının iskeletini masaüstüne kaydettim: {path.name}. İçinde mesaj ya da isim yok, harfler gizli. "
            "Bu dosyayı geliştiren kişiye ver.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _called_at, _called_for
    _called_at, _called_for = time.monotonic(), str((parameters or {}).get("action") or "").strip().lower()
    try:
        p = parameters or {}
        platform = platform_of(str(p.get("platform") or ""))
        action = str(p.get("action") or "status").strip().lower()
        if platform == "discord":
            return "Discord'da kişisel hesabı otomatik kullanmak yasak ve hesap kapatılabiliyor; orada yazışmıyorum."
        if platform not in PAGES:
            return "Hangi uygulama? Telegram hazır; Instagram ve Messenger için önce sayfasını öğrenmem gerekiyor."
        if action == "learn":
            return _learn(platform, player)
        if platform == "whatsapp":
            from plugins import whatsapp
            return whatsapp.run({k: v for k, v in p.items() if k != "platform"}, player, session_memory)
        if platform != "telegram":
            app, address = PAGES[platform]
            return (f"{app}'da yazışmayı henüz bilmiyorum. Chrome'da {address} adresinde bir sohbet açıp '{app} sayfasını öğren' dersen "
                    "sayfanın yapısını kaydederim; ondan sonra eklenebilir.")
        from core import whatsapp_chat
        from plugins.whatsapp import conversation
        return conversation(whatsapp_chat.get(player, platform), player, action, " ".join(str(p.get("name") or "").split()),
                            str(p.get("goal") or "").strip(), str(p.get("message") or "").strip(), _who)
    except Exception as e:                        # noqa: BLE001 — a plugin never raises
        return f"Mesaj işinde hata: {e}"
