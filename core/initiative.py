"""FRIDAY speaks up by itself when it matters: a hand-in is close and something is missing.

Only projects with a deadline the user gave (core/project_memory.py). It speaks at 7, 3, 1 and
0 days, once each, between 09:00 and 22:00, at a quiet moment — and at 7 and 3 days only when
something is actually missing. Nothing else is worth an interruption.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

DAYS = (0, 1, 3, 7)
HOURS = (9, 22)


def _told_file() -> Path:
    from core.identity import data_home
    return data_home() / "initiative_told.json"


def enabled() -> bool:
    from memory.config_manager import get_plugin_config
    return (get_plugin_config("initiative") or {}).get("enabled", True) is not False


def _told() -> dict:
    try:
        data = json.loads(_told_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def mark(note: dict) -> None:
    told = {k: v for k, v in _told().items() if str(v)[:4] >= note["today"][:4]}
    told[note["key"]] = note["today"]
    path = _told_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(told, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def due(now: datetime | None = None, folders=None) -> list[dict]:
    """Notes worth saying now, the most urgent first."""
    from core import project_memory as pm
    now = now or datetime.now()
    if not HOURS[0] <= now.hour < HOURS[1]:
        return []
    told, out = _told(), []
    for folder in pm.all_folders() if folders is None else folders:
        try:
            day = pm.load(folder)["deadline"]
            if not day:
                continue
            left = (datetime.strptime(day, "%Y-%m-%d").date() - now.date()).days
            step = next((d for d in DAYS if left <= d), None)
            if left < 0 or step is None:
                continue
            key = f"{folder}|{day}|{step}"
            lacks = pm.missing(folder)
            if key in told or (not lacks and step > 1):
                continue
            out.append({"key": key, "today": now.date().isoformat(), "left": left, "missing": lacks,
                        "title": pm.title(folder)})
        except Exception as exc:                            # one unreadable project must not hide the others
            print(f"[Initiative] {folder}: {exc}")
    return sorted(out, key=lambda n: n["left"])


def instruction(note: dict) -> str:
    when = "bugün" if note["left"] == 0 else "yarın" if note["left"] == 1 else f"{note['left']} gün sonra"
    lacks = ", ".join(note["missing"][:6])
    name = re.sub(r"[\[\]\n]", " ", note["title"])[:80]
    return (f"[INITIATIVE] '{name}' projesinin teslimi {when}. " + (f"Eksik: {lacks}. " if lacks else "Eksik görünmüyor. ")
            + "Say this once, in ONE short sentence, the way FRIDAY would ('Patron, teslime iki gün var, kesitler "
              "eksik.'), and offer to start on what is missing. Do not call any tool until they answer. If they do not "
              "want such notes: project_memory(action=reminders_off).")
