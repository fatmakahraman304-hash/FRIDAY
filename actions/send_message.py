"""A message to somebody, after the user has seen it on the screen and said yes. WhatsApp and Telegram go through their pages in the user's Chrome, where
every step is seen; without that, and for the other programs, the message is typed into the program itself, and what was not seen is never told as sent.
"""
from __future__ import annotations

import sys
import threading
import time

from config import get_os
from core import activity, confirm, outcome
from core.action_risk import fold
from core.lazyimport import LazyModule, installed
from core.swallowed import note as _swallowed

_PYAUTOGUI, _PYPERCLIP = installed("pyautogui"), installed("pyperclip")


def _settle(module) -> None:
    module.FAILSAFE, module.PAUSE = True, 0.06   # a chat program wants a little longer between two keys than a shortcut does


pyautogui, pyperclip = LazyModule("pyautogui", _settle), LazyModule("pyperclip")
_SEND_LOCK = threading.Lock()                    # two messages are never typed into each other


# ── the keyboard ─────────────────────────────────────────────────────────────
def _with_main_key(letter: str) -> None:
    pyautogui.hotkey("command" if get_os() == "mac" else "ctrl", letter)


def _press(key: str, then: float, times: int = 1) -> None:
    for _ in range(times):
        pyautogui.press(key)
        time.sleep(then)


def _paste_text(text: str) -> None:
    if not _PYPERCLIP:
        pyautogui.write(text, interval=0.03)
        return
    pyperclip.copy(text)
    time.sleep(0.15)
    _with_main_key("v")
    time.sleep(0.1)


def _search_in_app(name: str) -> None:
    """Into the program's own search box, over whatever stands there."""
    _with_main_key("f")
    time.sleep(0.5)
    _with_main_key("a")
    time.sleep(0.1)
    _press("delete", 0.1)
    _paste_text(name)
    time.sleep(1.0)


def _type_and_send(message: str) -> None:
    _paste_text(message)
    time.sleep(0.2)
    _press("enter", 0.3)


def _open_app(name: str) -> bool:
    from actions import open_app
    from core import appidentity
    asked = open_app._LAUNCHERS[open_app._SYSTEM](appidentity.launcher_name(name))
    time.sleep(2.5)
    return asked


def _open_browser_url(url: str) -> bool:
    from core import open_page
    opened = open_page.page(url)
    if opened:
        time.sleep(4.0)
    return bool(opened)


# ── one way for each program ─────────────────────────────────────────────────
def _blind(app: str, receiver: str, opened: bool, steps) -> str:
    """Do the typing, and say plainly that nobody saw where it went: none of these programs tells whether the message left."""
    facts = {"platform": app, "to": receiver}
    if not opened:
        return outcome.failed("send_message", f"{app} could not be opened, so nothing was typed and no message was sent", **facts)
    steps()
    return outcome.unverified("send_message", f"the message was typed into {app} blind - no confirmation is available there, so it is NOT known to have been sent", **facts)


def _desktop_send(app: str, receiver: str, message: str) -> str:
    def steps():
        time.sleep(1.0)
        _search_in_app(receiver)
        _press("enter", 0.8)
        _type_and_send(message)
    return _blind(app, receiver, _open_app(app), steps)


def _send_signal(receiver: str, message: str) -> str:
    return _desktop_send("Signal", receiver, message)


def _send_discord(receiver: str, message: str) -> str:
    return _desktop_send("Discord", receiver, message)


def _send_instagram(receiver: str, message: str) -> str:
    def steps():
        _paste_text(receiver)                    # the page opens with the cursor in "to whom"
        time.sleep(1.5)
        _press("down", 0.3)
        _press("enter", 0.4)
        _press("tab", 0.15, times=4)
        _press("enter", 2.0)
        _type_and_send(message)
    return _blind("Instagram", receiver, _open_browser_url("https://www.instagram.com/direct/new/"), steps)


def _send_messenger(receiver: str, message: str) -> str:
    def steps():
        _search_in_app(receiver)
        time.sleep(0.5)
        _press("down", 0.3)
        _press("enter", 1.0)
        _type_and_send(message)
    return _blind("Messenger", receiver, _open_browser_url("https://www.messenger.com/"), steps)


def _send_on_page(page, receiver: str, message: str) -> str | None:
    """Through WhatsApp Web / Telegram Web in the owner's Chrome, where every step is seen: the chat that opened, the text in
    the box, the message in the chat. None when the FRIDAY Köprüsü is not connected (then the desktop program is used)."""
    from core import chrome_bridge
    from core.whatsapp_web import WhatsAppError
    if not chrome_bridge.available():
        return None
    facts = {"platform": page.app, "to": receiver}
    try:
        page.ready(open_chrome=False)
        with page.lock:                               # the watcher must not turn to another chat in between
            title = page.open_chat(receiver)
            said, detail = "failed", ""
            for _ in range(3):
                seen = page.read()
                if fold(seen.get("title")) != fold(title):
                    return outcome.failed("send_message", "another chat opened; nothing was sent", **facts)
                messages = seen.get("messages") or []
                said, detail = page.send(title, message, messages[-1]["id"] if messages else "")
                if said != "changed":                 # somebody wrote in that second: look again, then send
                    break
    except WhatsAppError as exc:
        return outcome.failed("send_message", str(exc), **facts)
    if said == "sent":
        return outcome.done("send_message", verified=True, receipt="sent", **facts)
    if said == "unverified":
        return outcome.unverified("send_message", detail, receipt="unknown", **facts)
    return outcome.failed("send_message", {"draft": "the owner has a half-written message in that chat; it was not touched",
                                           "changed": "new messages kept arriving; nothing was sent"}.get(said, detail), **facts)


def _send_telegram(receiver: str, message: str) -> str:
    from core.telegram_web import Telegram
    return _send_on_page(Telegram(), receiver, message) or _desktop_send("Telegram", receiver, message)


def _send_whatsapp(receiver: str, message: str) -> str:
    from core.whatsapp_web import WhatsApp
    if seen := _send_on_page(WhatsApp(), receiver, message):
        return seen
    if sys.platform != "win32":
        return _desktop_send("WhatsApp", receiver, message)
    from core import whatsapp_receipts as receipts

    facts = {"platform": "WhatsApp", "to": receiver}
    if not _open_app("WhatsApp") or not (window := receipts.foreground_window()):
        return outcome.failed("send_message", "WhatsApp could not be brought to the foreground", **facts)
    _search_in_app(receiver)
    if receipts.foreground_window() != window and not receipts.refocus(window):
        return outcome.failed("send_message", "WhatsApp lost focus during contact search", **facts)
    pyautogui.press("enter")
    time.sleep(0.8)

    before = receipts.read_conversation(window, receiver, message)
    if before is not None and not before.matches_recipient:
        return outcome.failed("send_message", "the open WhatsApp chat does not match the requested contact", **facts)
    if receipts.foreground_window() != window and not receipts.refocus(window):
        return outcome.failed("send_message", "WhatsApp lost focus before typing", **facts)
    _paste_text(message)
    time.sleep(0.2)
    if receipts.foreground_window() != window and not receipts.refocus(window):
        return outcome.failed("send_message", "WhatsApp lost focus before sending", **facts)
    pyautogui.press("enter")

    # A read-back error after pressing Enter must never cause another send.
    try:
        status = receipts.wait_for_receipt(window, receiver, message, before)
    except Exception as exc:
        print(f"[SendMessage] WhatsApp receipt read failed: {type(exc).__name__}")
        status = ""
    if status in {"sent", "delivered", "read"}:
        return outcome.done("send_message", verified=True, receipt=status, **facts)
    if status == "failed":
        return outcome.failed("send_message", "WhatsApp marked the message as failed to send", receipt=status, **facts)
    reasons = {
        "pending": "WhatsApp shows the new message as still sending",
        "visible": "the message text appeared as a new entry in the WhatsApp conversation; no send receipt was visible",
    }
    return outcome.unverified("send_message", reasons.get(status, "WhatsApp did not expose a receipt for this send"),
                              receipt=status or "unknown", **facts)


_WAYS = {"whatsapp": _send_whatsapp, "wapp": _send_whatsapp, "wp": _send_whatsapp, "telegram": _send_telegram, "tg": _send_telegram, "instagram": _send_instagram,
         "insta": _send_instagram, "ig": _send_instagram, "signal": _send_signal, "discord": _send_discord, "messenger": _send_messenger, "facebook": _send_messenger, "fb": _send_messenger}


def _way(platform: str):
    said = platform.strip()
    return next((way for name, way in _WAYS.items() if name in said.lower()), None) or (lambda receiver, message: _desktop_send(said.title(), receiver, message))


# ── ask, send, tell ──────────────────────────────────────────────────────────
def send_message(parameters: dict, player=None) -> str:
    receiver, message, platform = (str((parameters or {}).get(name) or "").strip() for name in ("receiver", "message_text", "platform"))
    platform = platform or "whatsapp"
    if not receiver:
        return outcome.failed("send_message", "no recipient was given")
    if not message:
        return outcome.failed("send_message", "no message text was given", to=receiver)
    if not _PYAUTOGUI:
        return outcome.failed("send_message", "PyAutoGUI is not installed, so the desktop cannot be driven - run: pip install pyautogui", to=receiver, platform=platform)
    number = ""
    if _way(platform) is _send_whatsapp:         # "Ahmet'e" is the "Ahmet Yılmaz" of the address book; two Ahmets are asked about
        from plugins.whatsapp import _who
        person, question = _who(receiver)
        if question:
            return question.replace("action=whatsapp", "action=send_message", 1)
        receiver, number = person["name"], person["phone"]
    detail = f"Platform: {platform}\nAlıcı: {receiver}" + (f" (+{number})" if number and number not in receiver else "") + f"\nMesaj: {message}"
    return confirm.request("send_message", "Mesaj gönderilsin mi?", detail, lambda: _send_and_report(player, platform, receiver, message))


_RECEIPTS = {"sent": "Gönderildi", "delivered": "Teslim edildi", "read": "Okundu", "pending": "Gönderim bekliyor", "visible": "Sohbette göründü, WhatsApp onayı görünmüyor",
             "failed": "Gönderilemedi", "unknown": "Gönderim doğrulanamadı"}


def _receipt(result: str) -> str:
    """What WhatsApp showed, read from the head of our own answer, never from its free text."""
    head = result.split(maxsplit=4)[2:4]
    said = next((word.removeprefix("receipt=") for word in head if word.startswith("receipt=") and (word is head[0] or head[0] == "verified=true")), "unknown")
    return "failed" if said == "unknown" and result.startswith(f"status={outcome.FAILED} ") else said


def _send_and_report(player, platform: str, receiver: str, message: str) -> str:
    """Send it, then say what happened, also when it did not and when nobody can tell."""
    try:
        with _SEND_LOCK:
            result = _way(platform)(receiver, message)
    except Exception as exc:                     # noqa: BLE001
        result = outcome.failed("send_message", f"it failed: {exc}", to=receiver, platform=platform)
    print(f"[Mesaj] {result[:200]}")
    line = ""
    if (node := activity.node_for_tool("send_message", {"platform": platform})) == "whatsapp":
        line = f"WhatsApp → {receiver} · {_RECEIPTS.get(_receipt(result), _RECEIPTS['unknown'])}"
        activity.record(node, line, activity.status_of(result), count=False)
    elif outcome.is_problem(result):
        line = f"{receiver} için mesaj gönderimi doğrulanamadı."
    if player and line:
        player.write_log(f"[msg] {line}")
    if hasattr(player, "request_say"):
        try:
            player.request_say("Tell the user in their language how the message went, only as far as this says and without sending or trying anything again. "
                               "receipt=sent is sent, receipt=delivered is delivered, receipt=read is read: " + result)
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
    return result


TOOL = {
    "name": "send_message",
    "description": "Sends a text message through WhatsApp, Telegram or another messaging program, only when the user asked for it and said to whom and what. 'message_text' is what they want "
                   "said, in THEIR OWN LANGUAGE. Asking to connect or set up a program is not asking for a trial message. The full text and the recipient appear on the screen "
                   "and only the user can let it go: ask them to look. The tool answers at once and sends afterwards: on status=started say that you are sending it, never that it "
                   "is sent; the result comes by itself. WhatsApp's status=done carries the receipt (sent, delivered, read); status=unverified: it waits or could not be checked; "
                   "status=failed: it was not sent. Never say delivered without that receipt.",
    "parameters": {"type": "OBJECT", "required": ["receiver", "message_text"], "properties": {
        "receiver": {"type": "STRING", "description": "Whom it goes to, by name"},
        "message_text": {"type": "STRING", "description": "The message itself"},
        "platform": {"type": "STRING", "description": "WhatsApp (default), Telegram, Instagram, Signal, Discord, Messenger"},
    }},
    "handler": send_message,
}
