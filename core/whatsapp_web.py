"""WhatsApp Web in the owner's own Chrome, through the FRIDAY Köprüsü extension (opWa in browser_bridge/background.js).

One step at a time, each one checked: the chat that opened is the one asked for, the text in the box is the one meant,
nothing new came in between. `send` says what was SEEN, never what was hoped:

    sent         the new message is in the chat
    changed      somebody wrote just before sending: nothing was sent, read again
    draft        the owner has half a message in the box: nothing was touched
    failed       nothing was sent
    unverified   the button was pressed and the message was not seen: never send it again blindly
"""
from __future__ import annotations

import re
import threading
import time

from core.action_risk import fold

NEEDED = "1.9.2"
LOCK = threading.RLock()                         # one WhatsApp page: the watcher and a command never mix


def key(text: str) -> str:
    """The letters and digits of a message: WhatsApp redraws emoji, *bold* and spaces its own way."""
    return re.sub(r"[\W_]+", "", fold(text)) or fold(text)


class WhatsAppError(RuntimeError):
    """A sentence for the user, in Turkish."""


def _older(have: str, needed: str = NEEDED) -> bool:
    try:
        return tuple(map(int, have.split("."))) < tuple(map(int, needed.split(".")))
    except ValueError:
        return True


class WhatsApp:
    """The steps every messaging page shares; core/telegram_web.py changes only the words and the extension's op names."""
    app, op, needed = "WhatsApp", "wa", NEEDED
    lock = LOCK
    groups_loud = True                           # are groups announced? (not where a list is full of channels)
    login_help = ("telefonunda WhatsApp › Bağlı cihazlar › Cihaz bağla ile karekodu okut, sonra yeniden söyle.")

    def __init__(self, bridge=None, sleep=time.sleep):
        self._bridge, self.sleep = bridge, sleep

    def _call(self, op, timeout=20, **kw):
        bridge = self._bridge
        if bridge is None:
            from core import chrome_bridge
            if not chrome_bridge.available():
                raise WhatsAppError(chrome_bridge.why_not())
            bridge = chrome_bridge.Bridge.get()
            if _older(bridge.version, self.needed):
                raise WhatsAppError(f"Chrome'daki FRIDAY Köprüsü eski ({bridge.version or '?'}, gereken {self.needed}); "
                                    "chrome://extensions sayfasında ⟳'ye bas.")
        return bridge.call(op, timeout, **kw)

    def step(self, kind, **kw) -> dict:
        return self._call(self.op, kind=kind, **kw) or {}

    def ready(self, wait: float = 45, open_chrome: bool = True) -> None:
        """WhatsApp Web open and signed in, or a WhatsAppError that says what the owner has to do."""
        if self._bridge is None and open_chrome:
            from core import chrome_bridge
            chrome_bridge.ensure()
        with self.lock:
            self._call(self.op + "_open", 60)
            st: dict = {}
            for _ in range(max(1, int(wait))):
                st = self.step("state")
                if st.get("elsewhere"):
                    raise WhatsAppError(f"{self.app} Web başka bir pencerede açık; oradaki sekmeyi kapat ya da 'Burada kullan'a bas.")
                if st.get("ready"):
                    return
                if st.get("login"):
                    self._call(self.op + "_show")
                    raise WhatsAppError(f"{self.app} Web giriş istiyor. Pencereyi öne getirdim: " + self.login_help)
                self.sleep(1)
            raise WhatsAppError(f"{self.app} Web açıldı ama sohbet listesi gelmedi.")

    def chats(self) -> list:
        with self.lock:
            got = self.step("chats")
        if not got.get("ready"):
            raise WhatsAppError(f"{self.app} Web'in sohbet listesi görünmüyor.")
        return got.get("chats") or []

    def contacts(self) -> list:
        with self.lock:
            got = self._call("wa_contacts", 60) or {}
        if not got.get("ok"):
            raise WhatsAppError(got.get("why") or "WhatsApp rehberi okunamadı.")
        return got.get("contacts") or []

    def _opened(self, title, phone="", tries=16) -> bool:
        for _ in range(tries):
            now = self.step("state").get("open") or ""
            if now and (fold(now) == fold(title) or (phone and "".join(filter(str.isdigit, now)) == phone)):
                return True
            self.sleep(0.5)
        return False

    def open_chat(self, title: str, phone: str = "") -> str:
        """Open exactly this person's chat; returns the title WhatsApp shows for it."""
        with self.lock:
            got = self.step("open", title=title)
            if got.get("many") and not phone:
                raise WhatsAppError(f"{self.app}'ta '{title}' adıyla {got['many']} sohbet var; yanlış kişiye yazmamak için açmadım.")
            if not got.get("ok"):                             # not among the rows on screen: search for it
                if not got.get("many") and self.step("search", text=title).get("ok"):
                    for _ in range(8):
                        self.sleep(0.5)
                        got = self.step("open", title=title)
                        if got.get("ok") or got.get("many"):
                            break
                    ok = bool(got.get("ok")) and self._opened(title, phone)
                    self.step("search", text="")
                    if got.get("many") and not phone:
                        raise WhatsAppError(f"{self.app}'ta '{title}' adıyla {got['many']} sohbet var; hangisi olduğunu bilemedim.")
                    if ok:
                        return self.step("state")["open"]
                if not phone:
                    raise WhatsAppError(f"{self.app}'ta '{title}' adlı bir sohbet bulamadım.")
                self._call("wa_phone", 60, phone=phone)
                if not self._opened(title, phone, tries=60):
                    raise WhatsAppError(f"{title} için sohbet açılamadı; numarası WhatsApp'ta olmayabilir.")
                return self.step("state")["open"]
            if not self._opened(title, phone):
                raise WhatsAppError(f"{title} sohbeti açılmadı.")
            return self.step("state")["open"]

    def read(self) -> dict:
        with self.lock:
            return self.step("read")

    def send(self, title: str, text: str, last: str) -> tuple[str, str]:
        """(outcome, id of the new message or the reason). `last`: id of the newest message when the text was written."""
        text = " ".join(text.split())
        with self.lock:
            typed = self.step("type", title=title, text=text)
            if not typed.get("ok"):
                return ("draft" if typed.get("draft") else "failed"), typed.get("why") or "yazılamadı"
            got: dict = {}
            for _ in range(6):                                 # the box and the send button take a moment
                self.sleep(0.4)
                got = self.step("send", title=title, text=text, last=last)
                if got.get("ok") or got.get("changed"):
                    break
            if not got.get("ok"):
                self.step("clear", text=text)
                return ("changed" if got.get("changed") else "failed"), got.get("why") or "gönderilemedi"
            for _ in range(16):
                self.sleep(0.5)
                page = self.step("read")
                msgs = page.get("messages") or []
                ids = [m["id"] for m in msgs]
                new = msgs[ids.index(last) + 1:] if last in ids else msgs
                outs = [m for m in new if m["out"]]
                mine = next((m for m in outs if key(m["text"]) == key(text)), None)
                if mine is None and last in ids and len(outs) == 1 and not page.get("draft"):
                    mine = outs[0]                             # the box emptied and one new message of ours is there
                if mine:
                    return "sent", mine["id"]
        return "unverified", "mesaj sohbette görünmedi"
