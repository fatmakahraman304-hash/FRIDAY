"""The memory as it was on earlier days: one copy a day, made just before the first change of that day, two weeks kept.

The one backup beside the memory is overwritten by every save, so a wrong correction noticed the next morning was past saving.
What the user had forgotten is taken out of the copies too: a copy never brings back what was forgotten on purpose.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

KEEP = 14
_NAME = re.compile(r"\d{4}-\d\d-\d\d")


def folder() -> Path:
    from memory import memory_manager as mm
    return mm.MEMORY_PATH.with_name("memory_copies")


def days() -> list[str]:
    """ISO days with a copy, newest first. The copy of a day is the memory as that day began."""
    try:
        return sorted((p.stem for p in folder().glob("*.json") if _NAME.fullmatch(p.stem)), reverse=True)
    except OSError:
        return []


def load(day: str) -> dict:
    from memory import memory_manager as mm
    if not _NAME.fullmatch(str(day)):
        raise ValueError("gün")
    data = json.loads((folder() / f"{day}.json").read_text(encoding="utf-8"))
    mm._validate_memory(data)
    return data


def keep(previous: dict) -> None:
    """Called with the memory as it is, before the day's first write replaces it."""
    from memory import memory_manager as mm
    path = folder() / f"{date.today().isoformat()}.json"
    if path.exists() or not mm._all_entries(previous):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    mm._atomic_json(path, previous)
    for old in days()[KEEP:]:
        (folder() / f"{old}.json").unlink(missing_ok=True)


def forget(names) -> None:
    """names: "category/key" of what was forgotten; it leaves every copy."""
    from memory import memory_manager as mm
    names = [n.partition("/")[::2] for n in names]
    if not names:
        return
    for day in days():
        path = folder() / f"{day}.json"
        try:
            data = load(day)
        except (OSError, ValueError):
            path.unlink(missing_ok=True)                  # unreadable: nobody can say what is still in it
            continue
        hit = False
        for cat, key in names:
            if isinstance(data.get(cat), dict) and data[cat].pop(key, None) is not None:
                hit = True
        if hit:
            mm._atomic_json(path, data)


def differences(day: str) -> dict:
    """{"back": [(cat, key, then, now or "")], "new": [(cat, key, now)]}; lists such as hand-in days and measured rooms are not facts."""
    from memory import memory_manager as mm
    then, now = load(day), mm.load_memory()
    gone = now.get("_deleted", {})
    back, new = [], []
    for cat in mm._empty_memory():
        old, cur = then.get(cat) or {}, now.get(cat) or {}
        for key, entry in old.items():
            was, is_ = mm._entry_value(entry), mm._entry_value(cur.get(key))
            if was and was != is_ and not mm.is_list_line(key) and (is_ or f"{cat}/{key}" not in gone):
                back.append((cat, key, was, is_))
        new += [(cat, k, mm._entry_value(e)) for k, e in cur.items() if k not in old and mm._entry_value(e) and not mm.is_list_line(k)]
    return {"back": back, "new": new}


def restore(day: str) -> dict:
    """Every fact that was changed or lost since comes back; what was learned since stays. The present values go to the history."""
    from memory import memory_manager as mm
    with mm._lock:
        diff = differences(day)
        update: dict = {}
        for cat, key, was, _is in diff["back"]:
            update.setdefault(cat, {})[key] = {"value": was}
        if update:
            mm.update_memory(update)
    return diff
