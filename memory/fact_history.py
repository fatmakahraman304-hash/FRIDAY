"""What used to be true. When a remembered fact changes, the old value is kept with the days it was good for.

A memory that only overwrites cannot answer "eskiden nerede oturuyordum" or "önce kaç kattı", and a wrong
correction loses the right value for good. The idea is the validity window of temporal memories such as Graphiti
(Apache-2.0; the idea, not the code), kept as small as this program needs: one JSON file beside the memory, on this
computer only. Forgetting a fact — here or on another device — forgets its past too.
"""
from __future__ import annotations

import json
from pathlib import Path

PER_FACT = 5
MAX_FACTS = 400


def load(path: Path) -> dict:
    """{"category/key": [{"value", "from", "until"}, …]}, oldest first. An unreadable file is an empty past."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: [e for e in v if isinstance(e, dict) and e.get("value")] for k, v in data.items() if isinstance(v, list)}


def _value(entry) -> str:
    return str((entry.get("value") if isinstance(entry, dict) else entry) or "").strip()


def _when(entry) -> str:
    return str(entry.get("updated") or "") if isinstance(entry, dict) else ""


def follow(past: dict, before: dict, after: dict, skip: tuple = ()) -> bool:
    """Compare two states of the memory and note what was replaced. True when `past` changed."""
    changed = False
    for name in after.get("_deleted") or {}:
        cat, _, key = name.partition("/")
        if name in past and key not in (after.get(cat) or {}):
            del past[name]
            changed = True
    for cat, items in before.items():
        now = after.get(cat)
        if cat.startswith("_") or not isinstance(items, dict) or not isinstance(now, dict):
            continue
        for key, old in items.items():
            was, new = _value(old), _value(now.get(key))
            if not was or not new or was.casefold() == new.casefold() or str(key).startswith(skip):
                continue
            row = past.setdefault(f"{cat}/{key}", [])
            row.append({"value": was, "from": _when(old), "until": _when(now[key])})
            del row[:-PER_FACT]
            changed = True
    if len(past) > MAX_FACTS:
        for name in sorted(past, key=lambda n: past[n][-1]["until"] if past[n] else "")[:len(past) - MAX_FACTS]:
            del past[name]
    return changed


def told(entries: list[dict], limit: int = 2) -> str:
    """' (önceden: Izmir, 2026-12-10 tarihine kadar)' — newest first, for recall and the Settings page."""
    parts = [f"{e['value']}" + (f", {str(e['until'])[:10]} tarihine kadar" if e.get("until") else "")
             for e in reversed(entries[-limit:])]
    return f" (önceden: {'; '.join(parts)})" if parts else ""
