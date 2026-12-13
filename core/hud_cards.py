"""Which of FRIDAY's actions deserve a HUD card, and what the card says.

Not every tool: memory saves, internal checks and plumbing stay off the screen.
A card is shown for what a person would want to SEE happening — a search, an
app opening, a message going out, the weather, a level being set — and it says
what in their language, not the tool's.

Pure data, no Qt: `card_for(...)` returns a plain dict (or None) that
gui/hud_cards.py draws. Three kinds:

    action  a task in flight: title, detail, a spinner that becomes ✓ or ✕
    gauge   a level 0–100 on an arc: volume, brightness, battery
    info    a headline value with a line under it: weather, a reminder, a device
"""
from __future__ import annotations

import re

# tool -> (title, icon, parameter(s) whose value is the detail)
ACTIONS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "web_search": ("WEB ARAMASI", "⌕", ("query", "items")),
    "open_app": ("UYGULAMA AÇILIYOR", "▣", ("app_name",)),
    "send_message": ("MESAJ GÖNDERİLİYOR", "✉", ("receiver", "platform")),
    "youtube_video": ("YOUTUBE", "▶", ("query", "url")),
    "video_player": ("VİDEO", "▶", ("source", "action")),
    "browser_control": ("TARAYICI", "◎", ("url", "query", "action")),
    "file_controller": ("DOSYALAR", "▤", ("path", "action")),
    "file_processor": ("DOSYA İŞLENİYOR", "▤", ("file_path", "action")),
    "flight_finder": ("UÇUŞ ARAMASI", "✈", ("destination", "date")),
    "dev_agent": ("KOD AJANI", "</>", ("project_name", "description")),
    "code_helper": ("KOD YARDIMCISI", "</>", ("description", "action")),
    "github_develop": ("GITHUB GELİŞTİRME", "</>", ("instruction",)),
    "generate_image": ("GÖRSEL ÜRETİLİYOR", "◈", ("prompt",)),
    "map_route": ("ROTA", "⌖", ("destination", "origin")),
    "normal_map": ("HARİTA", "⌖", ("place", "action")),
    "smart_home": ("AKILLI EV", "⌂", ("target", "action")),
    "wiz_light": ("IŞIK", "☀", ("action",)),
    "send_to_device": ("CİHAZA GÖNDERİLİYOR", "⇄", ("device", "what")),
    "file_to_device": ("CİHAZA GÖNDERİLİYOR", "⇄", ("device", "name")),
    "currency": ("DÖVİZ", "₺", ("base", "targets")),
    "disk_cleanup": ("DİSK TEMİZLİĞİ", "⌫", ("action",)),
    "install_package": ("PAKET KURULUYOR", "⬇", ("package",)),
    "self_update": ("GÜNCELLEME", "⟳", ("action",)),
    "self_check": ("SİSTEM DENETİMİ", "⛨", ("action",)),
    "network_check": ("AĞ KONTROLÜ", "⌁", ()),
    "computer_control": ("BİLGİSAYAR KONTROLÜ", "⌘", ("action", "app_name")),
    "desktop_control": ("MASAÜSTÜ", "▦", ("action",)),
    "windows_power": ("GÜÇ", "⏻", ("action",)),
    "focus_mode": ("ODAK MODU", "◔", ("action", "minutes")),
    "game_updater": ("OYUN GÜNCELLEME", "⬇", ("game_name", "platform")),
    "wake_lan": ("CİHAZ UYANDIRILIYOR", "⏻", ("name",)),
    "blender_studio": ("BLENDER", "◈", ("request", "action")),
    "apps": ("UYGULAMA BAĞLANTISI", "⇄", ("toolkit", "use_case")),
}

_LEVEL_ACTIONS = {
    "volume_set": "SES", "volume_up": "SES", "volume_down": "SES", "mute": "SES", "unmute": "SES",
    "brightness_set": "PARLAKLIK", "brightness_up": "PARLAKLIK", "brightness_down": "PARLAKLIK",
}
_TEMP = re.compile(r"(-?\d+)\s*°C")


def _detail(args: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = args.get(key)
        if isinstance(value, (list, tuple)):
            value = ", ".join(str(v) for v in value)
        value = " ".join(str(value or "").split())
        if value:
            return value[:90]
    return ""


def _failed(result: str) -> bool:
    text = str(result or "")
    low = text.lower()
    return (low.startswith(("status=failed", "tool '", "error", "hata", "not executed"))
            or "status=failed" in low[:80] or " failed:" in low[:120])


def card_for(tool: str, args: dict | None, phase: str, result: str = "", call_id: str = "") -> dict | None:
    """The card for one moment of one tool call, or None to show nothing.

    `phase` is "start" or "end". The same `id` ties both together, so the card
    that appeared with a spinner turns into ✓ or ✕ instead of a second one."""
    args = dict(args or {})
    cid = call_id or f"{tool}:{id(args)}"
    action = str(args.get("action") or "").lower()

    if tool == "computer_settings" and action in _LEVEL_ACTIONS:
        if phase != "end":
            return None
        label = _LEVEL_ACTIONS[action]
        level = _level(label, args, result)
        muted = action == "mute"
        return {"id": cid, "kind": "gauge", "title": label, "value": 0 if muted else level,
                "detail": "SESSİZ" if muted else (f"%{level}" if level is not None else "değişti"),
                "state": "fail" if _failed(result) else "ok"}

    if tool == "weather_report":
        if phase == "start":
            return {"id": cid, "kind": "action", "title": "HAVA DURUMU", "icon": "☁",
                    "detail": _detail(args, ("city",)), "state": "running"}
        first = str(result or "").splitlines()[0] if result else ""
        temp = _TEMP.search(first)
        if temp and not _failed(result):
            place, _, rest = first.partition(":")
            return {"id": cid, "kind": "info", "title": "HAVA DURUMU", "icon": "☁",
                    "value": f"{temp.group(1)}°", "detail": (place.strip() + " · " + rest.split(",", 2)[1].strip()
                                                             if rest.count(",") >= 1 else place.strip())[:60],
                    "state": "ok"}
        return {"id": cid, "kind": "action", "title": "HAVA DURUMU", "icon": "☁",
                "detail": _detail(args, ("city",)), "state": "fail"}

    if tool == "reminder":
        if phase != "end" or _failed(result):
            return None
        when = " ".join(x for x in (str(args.get("date") or ""), str(args.get("time") or "")) if x)
        return {"id": cid, "kind": "info", "title": "HATIRLATMA KURULDU", "icon": "⏰",
                "value": str(args.get("time") or "✓")[:8], "detail": (f"{when} · " if when else "")
                + " ".join(str(args.get("message") or "").split())[:60], "state": "ok"}

    if tool in ("laptop_battery",) and phase == "end":
        m = re.search(r"%\s?(\d{1,3})|(\d{1,3})\s?%", str(result or ""))
        if m:
            level = int(m.group(1) or m.group(2))
            return {"id": cid, "kind": "gauge", "title": "PİL", "value": max(0, min(100, level)),
                    "detail": f"%{level}", "state": "ok"}
        return None

    spec = ACTIONS.get(tool)
    if spec is None:
        return None
    title, icon, keys = spec
    card = {"id": cid, "kind": "action", "title": title, "icon": icon, "detail": _detail(args, keys)}
    if phase == "start":
        card["state"] = "running"
    else:
        text = str(result or "")
        card["state"] = ("waiting" if text.startswith(("STILL RUNNING", "[STARTED]", "status=started"))
                         or "status=ask" in text[:40] or "status=pending" in text[:40]
                         else "fail" if _failed(text) else "ok")
    return card


def _level(label: str, args: dict, result: str):
    """The level after the change: read back from the computer when it can be,
    otherwise the number that was asked for."""
    try:
        from actions import computer_settings as cs
        now = cs.volume_get() if label == "SES" else cs.brightness_get()
        if isinstance(now, (int, float)):
            return max(0, min(100, int(now)))
    except Exception:
        pass
    m = re.search(r"(\d{1,3})\s*%|%\s*(\d{1,3})", str(result or ""))
    if m:
        return max(0, min(100, int(m.group(1) or m.group(2))))
    try:
        value = int(float(args.get("value")))
        return max(0, min(100, value)) if str(args.get("action", "")).endswith("_set") else None
    except (TypeError, ValueError):
        return None


def device_card(event: str, name: str, caps: str = "") -> dict | None:
    if event == "new":
        return {"id": f"device:{name}", "kind": "info", "title": "YENİ CİHAZ", "icon": "⇄",
                "value": "BAĞLANDI", "detail": f"{name}" + (f" · {caps}" if caps else ""), "state": "ok"}
    if event == "offline":
        return {"id": f"device:{name}", "kind": "info", "title": "CİHAZ", "icon": "⇄",
                "value": "AYRILDI", "detail": name, "state": "fail"}
    return None
