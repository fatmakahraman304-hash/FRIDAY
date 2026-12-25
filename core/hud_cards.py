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
from core.swallowed import note as _swallowed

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
    "image_search": ("FOTOĞRAF ARAMASI", "▦", ("query",)),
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
    "architect": ("MİMARİ STÜDYO", "⌂", ("request", "action")),
    "project_memory": ("PROJE HAFIZASI", "⌂", ("question", "text", "items", "day", "project", "action")),
    "autocad_live": ("AUTOCAD", "⌗", ("request", "action")),
    "photoshop": ("PHOTOSHOP", "◩", ("request", "action")),
    "apps": ("UYGULAMA BAĞLANTISI", "⇄", ("toolkit", "use_case")),
    # added after the end-to-end review (docs/hud-analizi.md)
    "background_tasks": ("ARKA PLAN GÖREVİ", "⧗", ("action",)),
    "android_device": ("PROJEKSİYON / TV", "▭", ("action", "device")),
    "tv_screen": ("TV", "▭", ("action", "value")),
    "application_learning": ("UYGULAMA ÖĞRENİLİYOR", "◈", ("name",)),
    "camera_scan": ("KAMERA TARAMASI", "◉", ()),
    "scan_research": ("NESNE ARAŞTIRMASI", "⌕", ("subject",)),
    "survey": ("RÖLÖVE", "▱", ("room", "action")),
    "site_diary": ("ŞANTİYE DEFTERİ", "✎", ("text", "action")),
    "deadlines": ("TESLİM TAKVİMİ", "◷", ("name", "action")),
    "my_documents": ("BELGELERİNDE ARANIYOR", "▤", ("question", "action",)),
    "page_watch": ("SAYFA TAKİBİ", "◎", ("name", "action",)),
    "dictation": ("DİKTE", "✎", ("action",)),
    "meeting_notes": ("TOPLANTI NOTU", "✎", ("name", "action",)),
    "mcp_servers": ("MCP BAĞLANTISI", "⇄", ("server", "tool",)),
    "ifc_model": ("IFC MODELİ", "▤", ("file", "other",)),
    "doc_compare": ("BELGE FARKI", "≠", ("old", "new",)),
    "timers": ("SAYAÇ", "⏱", ("name", "minutes",)),
    "special_days": ("ÖNEMLİ GÜN", "✦", ("name", "date",)),
    "expenses": ("GİDER", "₺", ("what", "amount",)),
    "calendar_days": ("TAKVİM", "◷", ("name", "action",)),
    "work_plan": ("İŞ PROGRAMI", "▤", ("name", "task", "action",)),
    "pdf_tools": ("PDF", "▤", ("file", "action",)),
    "presentation": ("SUNUM", "▭", ("title",)),
    "folder_backup": ("KLASÖR YEDEĞİ", "⛁", ("folder", "action",)),
    "file_tidy": ("DOSYA DÜZENİ", "▦", ("folder", "action",)),
    "flashcards": ("TEKRAR KARTLARI", "❖", ("deck", "action",)),
    "sources": ("KAYNAKÇA", "❡", ("work", "title",)),
    "habits": ("ALIŞKANLIK", "✓", ("name", "action",)),
    "pc_security": ("GÜVENLİK", "⛨", ("action",)),
    "show_me": ("İZLEYEREK ÖĞREN", "◉", ("name",)),
    "site_tools": ("ŞANTİYE HESABI", "◿", ()),
    "capacity_simulation": ("KAPASİTE SİMÜLASYONU", "◔", ()),
    "clipboard_bridge": ("PANO GÖNDERİLİYOR", "⇄", ("device",)),
    "gallery": ("GALERİ", "▤", ("query", "action")),
    "night_shift": ("GECE MESAİSİ", "☾", ("mode", "topic")),
    "pc_extra": ("BİLGİSAYAR", "⌘", ("op", "action", "name")),
    "protocol": ("PROTOKOL", "▶", ("name", "action")),
    "workspace_mode": ("ÇALIŞMA DÜZENİ", "▦", ("mode",)),
    "ai_chat": ("YAPAY ZEKÂ SOHBETİ", "💬", ("site", "action")),
    "whatsapp": ("WHATSAPP", "💬", ("name", "action")),
    "message_assistant": ("MESAJ ASİSTANI", "💬", ("platform", "name", "action")),
    "whatsapp_call": ("WHATSAPP ARAMASI", "📞", ("name", "action")),
}

# Every tool has a decision: a card (above, or a special case in card_for) or
# one of these reasons for none. tests/test_hud_cards.py fails when a new tool
# appears without one, so the HUD is reviewed as FRIDAY grows.
SPECIAL = frozenset({"computer_settings", "weather_report", "reminder", "laptop_battery",
                     "voice_volume", "todo_list", "quiet_mode", "focus_mode"})
NO_CARD = {
    **dict.fromkeys(("assistant_help", "capabilities", "core_modes", "thinking_studio", "studio_utilities",
                     "search_history", "while_away", "work_status", "status_report", "day_report",
                     "screen_time", "plugin_review", "native_diagnostics", "hearing"), "answer is text in the content panel"),
    **dict.fromkeys(("awareness", "home_alerts", "care_notes", "learned_rules", "system_alerts", "routines"),
                    "a switch; its events reach the HUD through the log"),
    **dict.fromkeys(("chess", "holo_desk", "control_center", "ar_hud", "debate_room"),
                    "opens its own screen; the page reveal plays"),
    **dict.fromkeys(("coding_setup", "friday_everywhere", "job_control", "window_flash"),
                    "settings / setup / diagnostics"),
    "learn_new_skill": "the coding hologram shows the agent writing the new tool",
    "skydive": "has its own panel at the top of the screen (gui/skydive.py)",
    "screen_agent": "draws its own live step card (EKRAN AJANI) while it works",
    "web_agent": "the browser window itself shows the work; each step is in the log",
    "video_studio": "draws its own VİDEO STÜDYOSU job card (stage and render %, then ✓ / ✕) and plays the MP4",
    "gemini_accounts": "status / settings; account switches are written to the log",
    "full_authority": "status / off switch; the HUD shows a red TAM YETKİ mark while it is on",
    "chrome_bridge": "status / setup; opens Chrome's extensions page",
    "web_studio": "draws its own WEB STÜDYOSU job card (stage by stage, then ✓ / ✕) and opens the site",
}

# Tools deliberately WITHOUT a card, and why (kept here so the decision is
# reviewable next to the list above; the full table is docs/hud-analizi.md):
#   answers shown in the content panel — assistant_help, capabilities, core_modes,
#     thinking_studio, studio_utilities, search_history, while_away, work_status,
#     status_report, day_report, screen_time, plugin_review, native_diagnostics
#   switches whose EVENTS already reach the HUD through the log — awareness,
#     home_alerts, care_notes, system_alerts, routines
#   tools that open their own full screen (the page-reveal effect plays) — chess,
#     holo_desk, control_center
#   settings and bookkeeping — coding_setup, friday_everywhere, job_control,
#     window_flash, remember/forget-style memory tools

_LEVEL_ACTIONS = {
    "volume_set": "SES", "volume_up": "SES", "volume_down": "SES", "mute": "SES", "unmute": "SES",
    "brightness_set": "PARLAKLIK", "brightness_up": "PARLAKLIK", "brightness_down": "PARLAKLIK",
}
_TEMP = re.compile(r"(?<!\d)(-?\d{1,4})\s{0,3}°C")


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
    if (low.startswith(("status=failed", "tool '", "error", "hata", "not executed"))
            or "status=failed" in low[:80] or " failed:" in low[:120]):
        return True
    from core.activity import status_of              # "açılamadı", "… bulamadım": no green tick beside a sentence that says it was not done
    return status_of(text) == "fail" or (status_of(text) == "warn" and not text.startswith("status=") and not _asks(text))


def _asks(result: str) -> bool:
    from core.activity import status_of
    text = str(result or "")
    return status_of(text) == "warn" and bool(re.match(r"[^.!\n]{2,160}\?(?:\s|$)", text))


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
        if args.get("air") and "hava kalitesi" in first:
            return {"id": cid, "kind": "action", "title": "HAVA KALİTESİ", "icon": "☁", "detail": first.split(" (")[0][:60], "state": "ok"}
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
        if phase != "end" or not str(result or "").startswith("Hatırlatma kuruldu"):          # a question, a list or a cancellation sets nothing
            return None
        when = " ".join(x for x in (str(args.get("date") or ""), str(args.get("time") or "")) if x)
        return {"id": cid, "kind": "info", "title": "HATIRLATMA KURULDU", "icon": "⏰",
                "value": str(args.get("time") or "✓")[:8], "detail": (f"{when} · " if when else "")
                + " ".join(str(args.get("message") or "").split())[:60], "state": "ok"}

    if tool == "voice_volume" and phase == "end" and not _failed(result):
        m = re.search(r"%\s?(\d{1,3})|(\d{1,3})\s?%", str(result or ""))
        level = int(m.group(1) or m.group(2)) if m else None
        if level is None:
            try:
                level = int(float(args.get("level")))
            except (TypeError, ValueError):
                level = None
        if level is not None:
            level = max(0, min(100, level))
            return {"id": cid, "kind": "gauge", "title": "FRIDAY SESİ", "value": level, "detail": f"%{level}",
                    "state": "ok"}
        return None

    if tool == "todo_list" and phase == "end" and not _failed(result):
        from core.turkish import upper
        title = upper(" ".join(str(args.get("list_name") or "").split())[:24]) or "YAPILACAKLAR"
        if action in ("add", "ekle") and args.get("item"):
            return {"id": cid, "kind": "info", "title": title, "icon": "☑", "value": "EKLENDİ",
                    "detail": " ".join(str(args["item"]).split())[:70], "state": "ok"}
        if action in ("done", "complete", "tamamla", "remove", "sil") and args.get("item"):
            return {"id": cid, "kind": "info", "title": title, "icon": "☑", "value": "✓ TAMAM",
                    "detail": " ".join(str(args["item"]).split())[:70], "state": "ok"}
        return None

    if tool == "quiet_mode" and phase == "end" and not _failed(result):
        on = action in ("on", "start", "aç", "ac", "enable")
        off = action in ("off", "stop", "kapat", "disable")
        if on or off:
            return {"id": "quiet", "kind": "info", "title": "SESSİZ MOD", "icon": "☾",
                    "value": "AÇIK" if on else "KAPALI",
                    "detail": (f"{args.get('minutes')} dk" if on and args.get("minutes") else ""), "state": "ok"}
        return None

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
                         or "status=ask" in text[:40] or "status=pending" in text[:40] or _asks(text)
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
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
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


# ── system events, read from the activity log ───────────────────────────────
#
# Most of FRIDAY's own status — connection, microphone, quiet mode, a new
# version, background jobs, resource warnings — is announced in one place:
# FridayUI.write_log. Reading those lines there turns them into cards without
# touching the dozens of places that write them. Only the lines below become
# cards; everything else stays a log line.
def _alert_gauges(text: str) -> list[dict]:
    out = []
    for name, pattern in (("İŞLEMCİ", r"CPU usage[^(]*\((\d+)%\)"), ("RAM", r"RAM is at (\d+)%"),
                          ("SICAKLIK", r"temperature is (\d+)°C"), ("EKRAN KARTI", r"GPU load is at (\d+)%")):
        m = re.search(pattern, text)
        if m:
            value = int(m.group(1))
            out.append({"id": f"alert:{name}", "kind": "gauge", "title": f"{name} UYARISI",
                        "value": max(0, min(100, value)),
                        "detail": f"{value}°C" if name == "SICAKLIK" else f"%{value}", "state": "fail"})
    return out


_LOG_RULES: tuple[tuple[str, dict], ...] = (
    (r"Bağlantı yeniden kuruluyor|model stopped answering|reconnecting", {"id": "conn", "kind": "action", "title": "BAĞLANTI", "icon": "⌁", "detail": "yeniden kuruluyor", "state": "running"}),
    (r"Reconnected|conversation restored|FRIDAY online", {"id": "conn", "kind": "action", "title": "BAĞLANTI", "icon": "⌁", "detail": "hazır", "state": "ok"}),
    (r"Could not restore the conversation|bağlantısı tamamlanmadı", {"id": "conn", "kind": "action", "title": "BAĞLANTI", "icon": "⌁", "detail": "kurulamadı", "state": "fail"}),
    (r"Mikrofon sustu", {"id": "mic", "kind": "action", "title": "MİKROFON", "icon": "◉", "detail": "sinyal yok — yeniden bağlanıyor", "state": "running"}),
    (r"Mikrofon yeniden bağlandı", {"id": "mic", "kind": "action", "title": "MİKROFON", "icon": "◉", "detail": "yeniden bağlandı", "state": "ok"}),
    (r"Hoparlör yeniden bağlandı", {"id": "spk", "kind": "action", "title": "HOPARLÖR", "icon": "◖", "detail": "yeniden bağlandı", "state": "ok"}),
    (r"Speaker '.*' unavailable", {"id": "spk", "kind": "action", "title": "HOPARLÖR", "icon": "◖", "detail": "seçili cihaz yok — varsayılan kullanılıyor", "state": "waiting"}),
    (r"Sessiz mod açık", {"id": "quiet", "kind": "info", "title": "SESSİZ MOD", "icon": "☾", "value": "AÇIK", "detail": "bilgiler sonraya saklanıyor", "state": "ok"}),
    (r"Sessiz mod bitti", {"id": "quiet", "kind": "info", "title": "SESSİZ MOD", "icon": "☾", "value": "BİTTİ", "detail": "saklananlar söyleniyor", "state": "ok"}),
    (r"Yeni (FRIDAY )?sürüm", {"id": "update", "kind": "info", "title": "GÜNCELLEME", "icon": "⟳", "value": "YENİ SÜRÜM", "detail": "Ayarlar → Genel → GÜNCELLE", "state": "ok"}),
    (r"Phone connected|Telefon bağlandı", {"id": "phone", "kind": "info", "title": "TELEFON", "icon": "▯", "value": "BAĞLANDI", "detail": "uzaktan kumanda hazır", "state": "ok"}),
    (r"Günaydın — sabah brifingi", {"id": "brief", "kind": "info", "title": "SABAH BRİFİNGİ", "icon": "☀", "value": "GÜNAYDIN", "detail": "haberler, takvim, hava", "state": "ok"}),
    (r"Sen yokken", {"id": "away", "kind": "info", "title": "SEN YOKKEN", "icon": "⌂", "value": "ÖZET", "detail": "", "state": "ok"}),
    (r"Background task started — ", {"kind": "action", "title": "ARKA PLAN GÖREVİ", "icon": "⧗", "state": "running"}),
    (r"Background task finished — ", {"kind": "action", "title": "ARKA PLAN GÖREVİ", "icon": "⧗", "state": "ok"}),
    (r"Background task failed — ", {"kind": "action", "title": "ARKA PLAN GÖREVİ", "icon": "⧗", "state": "fail"}),
    (r"Background task waiting for a model", {"kind": "action", "title": "ARKA PLAN GÖREVİ", "icon": "⧗", "state": "waiting"}),
    (r"Background task cancelled — ", {"kind": "action", "title": "ARKA PLAN GÖREVİ", "icon": "⧗", "state": "fail"}),
)


def log_cards(line: str) -> list[dict]:
    """Cards for one activity-log line (usually none)."""
    text = str(line or "")
    if "[SYSTEM_ALERT]" in text:
        return _alert_gauges(text)
    for pattern, template in _LOG_RULES:
        if re.search(pattern, text):
            card = dict(template)
            if card["title"] == "ARKA PLAN GÖREVİ":
                title = text.split(" — ", 1)[1] if " — " in text else ""
                title = title.split(":")[0].split(";")[0].strip()
                card["id"] = "task:" + title[:60]
                card["detail"] = title[:80]
            elif card.get("id") == "away":
                card["detail"] = text.split("Sen yokken", 1)[1].strip(" :—-")[:80]
            return [card]
    return []


def timer_card(card_id: str, title: str, seconds: float, detail: str = "", icon: str = "◔") -> dict:
    """A countdown ring that empties as the time runs out."""
    import time as _t
    total = max(1.0, float(seconds))
    return {"id": card_id, "kind": "timer", "title": title, "icon": icon, "detail": detail,
            "ends_at": _t.time() + total, "total": total, "state": "running"}
