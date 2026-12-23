"""Telegram Web in the owner's own Chrome — the WhatsApp driver with Telegram's page (opTg in browser_bridge/background.js)."""
from __future__ import annotations

import threading

from core.whatsapp_web import WhatsApp, WhatsAppError


class Telegram(WhatsApp):
    app, op, needed = "Telegram", "tg", "1.12.0"
    lock = threading.RLock()
    groups_loud = False                          # groups and channels look alike in the list: only people are announced
    login_help = "telefonunda Telegram › Ayarlar › Cihazlar › Bilgisayar bağla ile karekodu okut, sonra yeniden söyle."

    def contacts(self) -> list:
        raise WhatsAppError("Telegram rehberini almıyorum; kişiyi Telegram'daki adıyla söyle.")

    def open_chat(self, title: str, phone: str = "") -> str:
        return super().open_chat(title)          # by name only: Telegram has no link that opens a number without asking
