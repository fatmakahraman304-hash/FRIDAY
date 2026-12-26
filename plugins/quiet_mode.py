"""'Bir saat rahatsız etme', 'toplantıdayım', 'film izliyorum sessiz ol', 'sessiz modu kapat'.

The state and rules are core/quiet.py; FRIDAY holds back everything it would
volunteer and tells it in one short report when quiet ends.
"""
from __future__ import annotations

import re

from core.swallowed import note as _swallowed

PLUGIN = {
    "name": "quiet_mode",
    "description": (
        "Do-not-disturb for FRIDAY itself: while on, it volunteers nothing (finished jobs, things it noticed, "
        "offers, check-ins, news wait and are told in one short report afterwards); reminders still come and "
        "it still answers when spoken to. 'bir saat rahatsız etme', 'toplantıdayım', 'film izliyorum, sessiz "
        "ol', 'ben söyleyene kadar sessiz', 'sessiz modu kapat', 'sessiz mod açık mı'. "
        "action: on | off | status. minutes: how long, or until: a clock ('akşam 8'e kadar'); omit both for 'until I say'. reason: optional, e.g. 'meeting'. "
        "listen=false for a meeting or a phone call ('toplantıdayım', 'telefondayım', 'görüşmedeyim'): FRIDAY also "
        "stops listening so other people's words are not taken as commands, and wakes by itself when it ends. "
        "action=sleep: 'uyu', 'biraz kestir', 'uykuya dal' — only sleep, until the user snaps their fingers or types. Telling you to sleep is NEVER a meeting: not on, not listen=false."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "on | off | status | sleep"},
        "minutes": {"type": "NUMBER", "description": "on: how many minutes; omit for until the user ends it"},
        "until": {"type": "STRING", "description": "on: until this clock today, HH:MM"},
        "reason": {"type": "STRING", "description": "on: why (meeting, film, call …), optional"},
        "listen": {"type": "BOOLEAN", "description": "on: false = also stop listening (meetings, calls)"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import away, quiet
        action = str(parameters.get("action") or "status").strip().lower()
        if action == "on":
            minutes = parameters.get("minutes")
            minutes = float(minutes) if minutes not in (None, "") else None
            if minutes is None and str(parameters.get("until") or "").strip():
                from datetime import datetime, timedelta

                from core import turkish
                until = re.sub(r"(?:['’]?(?:e|a|ye|ya))?\s*kadar$", "", str(parameters["until"]).strip())
                now, at = datetime.now(), turkish.clock(until)
                wait = None if at else turkish.duration(re.sub(r"\s*(?:boyunca|sonraya|sonra)$", "", until))     # "1 saat": how long, not until when
                if at is None and not wait:
                    return "Saat kaça kadar? Anlayamadım; sessiz mod açılmadı."
                end = now + timedelta(seconds=wait) if wait else now.replace(hour=int(at[:2]), minute=int(at[3:]), second=0, microsecond=0)
                minutes = ((end if end > now else end + timedelta(days=1)) - now).total_seconds() / 60
                at = at or f"{end:%H:%M}"
                if minutes > quiet.MAX_HOURS * 60:
                    return f"{at} bugün geçti ya da {quiet.MAX_HOURS} saatten uzak; sessiz mod açılmadı. Saat kaça kadar?"
            listen = parameters.get("listen")
            listen = True if listen is None else str(listen).lower() not in ("false", "0", "no")
            quiet.start(minutes, str(parameters.get("reason") or ""), listen=listen)
            if not listen and player is not None and hasattr(player, "request_sleep"):
                try:
                    player.request_sleep("sessiz mod — dinlemiyorum")   # after the confirmation is heard
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            if player is not None:
                try:
                    player.write_log("SYS: Sessiz mod açık — " + quiet.describe())
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            return quiet.describe() + " Confirm in a few words ('Anlaşıldı, patron; sessizim.') and say nothing more."
        if action == "sleep":
            if player is None or not hasattr(player, "request_snap_sleep"):
                return "Şu an uyuyamıyorum: ses oturumu yok."
            player.request_snap_sleep()                     # after the confirmation is heard
            return "Going to sleep; a finger snap or a typed line wakes you. Confirm in two or three words and say nothing more."
        if action == "off":
            was = quiet.stop()
            if not was:
                return "Quiet mode was not on."
            n = len(away.pending())
            return ("Quiet mode is off." + (f" {n} held item(s) will be told in a moment." if n else
                                            " Nothing came up meanwhile."))
        if action == "status":
            return quiet.describe()
        return "Unknown action; use on, off, status or sleep."
    except Exception as exc:
        return f"Could not change quiet mode: {exc}"
