"""Does FRIDAY open? Every opening is written down before anything is loaded and struck out once she has stayed open.

Two openings in a row that died: when they come right after an update, the version before it is put back; otherwise the third
opening is a safe one (the user's own plugins stay out, the computer's own microphone and speaker are used). Standard library
only: this runs before FRIDAY's other modules may load.

The versions are kept beside the program (.aether-update-history.json), the openings in FRIDAY's data folder: an installation that
was never updated gets no new file.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

HISTORY = ".aether-update-history.json"
KEEP = 20
TRIES = 2                    # openings that died in a row before something is done about it
STAYED = 45                  # seconds after which an opening counts as a good one
SAFE = False                 # this opening is a safe one
_SHA = re.compile("[0-9a-f]{40}")


def _read(path: Path):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _write(path: Path, data) -> bool:
    """Whole or not at all. A disk that cannot be written to never keeps FRIDAY from opening."""
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".friday-", suffix=".tmp", delete=False) as f:
            temporary = f.name
            json.dump(data, f, ensure_ascii=False)
        os.replace(temporary, path)
        return True
    except OSError:
        if temporary:
            Path(temporary).unlink(missing_ok=True)
        return False


# ── versions ──────────────────────────────────────────────────────────────────
def versions(root) -> list[dict]:
    """[{"at", "before", "after", "state": new | ok | back}], oldest first. new: has not stayed open yet."""
    rows = _read(Path(root) / HISTORY)
    return [r for r in rows if isinstance(r, dict) and _SHA.fullmatch(str(r.get("after") or ""))] if isinstance(rows, list) else []


def updated(root, before, after) -> None:
    rows = versions(root)
    if rows and rows[-1]["after"] == after and rows[-1].get("state") == "new":
        return                                                # told twice: by the updater and by the recovery of a stopped one
    rows.append({"at": int(time.time()), "before": str(before or ""), "after": str(after), "state": "new"})
    _write(Path(root) / HISTORY, rows[-KEEP:])
    closed(root)                                              # how the version before it died says nothing about this one


def _mark(root, state: str) -> None:
    rows = versions(root)
    if rows and rows[-1].get("state") != state:
        rows[-1]["state"] = state
        _write(Path(root) / HISTORY, rows)


def put_aside(root, sha: str) -> None:
    """This version was left for the one before it, by whichever way."""
    rows = versions(root)
    for row in rows:
        if row["after"] == sha:
            row["state"] = "back"
    if any(row["after"] == sha for row in rows):
        _write(Path(root) / HISTORY, rows)


def went_back(root, sha: str = "") -> bool:
    """Was this version put aside? It is not offered again; the next one is. Without a sha: was the last update?"""
    rows = versions(root)
    return any(r["after"] == sha and r.get("state") == "back" for r in rows) if sha else bool(rows) and rows[-1].get("state") == "back"


def unproven(root) -> bool:
    """The last update has not stayed open even once."""
    rows = versions(root)
    return bool(rows) and rows[-1].get("state") == "new"


# ── openings ──────────────────────────────────────────────────────────────────
def _boot_path(root) -> Path:
    from core.identity import data_home
    return Path(data_home()) / f"acilis-{hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:10]}.json"


def begin(root) -> int:
    """An opening starts. How many before it, in a row, never got to stay open."""
    boot = _read(_boot_path(root))
    boot = boot if isinstance(boot, dict) else {}
    try:
        died = int(boot.get("died") or 0) + 1 if boot.get("open") else 0
    except (TypeError, ValueError):
        died = 0
    _write(_boot_path(root), {**boot, "open": True, "died": died, "at": int(time.time())})
    return died


def stayed(root) -> None:
    """FRIDAY has been open for a while: this version works."""
    boot = _read(_boot_path(root))
    _write(_boot_path(root), {**(boot if isinstance(boot, dict) else {}), "open": False, "died": 0})
    if unproven(root):
        _mark(root, "ok")


def closed(root) -> None:
    """Closed on purpose, however soon: no crash, and no proof of the new version either."""
    boot = _read(_boot_path(root))
    _write(_boot_path(root), {**(boot if isinstance(boot, dict) else {}), "open": False, "died": 0})


def tell(root, text: str) -> None:
    boot = _read(_boot_path(root))
    _write(_boot_path(root), {**(boot if isinstance(boot, dict) else {}), "note": text})


def take_note(root) -> str:
    """What was done before the window opened, told once."""
    boot = _read(_boot_path(root))
    if not isinstance(boot, dict) or not boot.get("note"):
        return ""
    note = str(boot.pop("note"))
    _write(_boot_path(root), boot)
    return note


def rescue(root) -> str:
    """The new version does not open: put the one before it back. '' when there is nothing to go back to or it could not be done."""
    if not unproven(root):
        return ""
    from core.app_updater import roll_back
    try:
        text = roll_back(root)
    except Exception as exc:                                  # going back must never be what keeps her closed
        tell(root, f"Yeni sürüm iki kez açılamadı ama önceki sürüme de dönemedim: {exc}")
        return ""
    tell(root, f"Yeni sürüm iki kez açılamadı; önceki sürüme kendim döndüm. {text}")
    closed(root)
    return text


def opening(root) -> bool:
    """Called before anything is loaded. True: the version was changed, start again with clean modules."""
    global SAFE
    died = begin(root)
    if died < TRIES:
        return False
    if rescue(root):
        return True
    SAFE = True
    return False
