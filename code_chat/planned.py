"""Coding work that starts by itself: every day at an hour, on some days of the week, or every few hours.

One small file beside the conversations (zamanli.json). One thread looks at it twice a minute while FRIDAY is open; each time is a new
conversation in the project's folder, with the same questions and the same limits as one begun by hand. When FRIDAY was closed at that hour the
work is done once when she is opened again on the same day; older ones are left. No Qt.
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from core.swallowed import note as _swallowed

DAYS = ("pzt", "sal", "çar", "per", "cum", "cmt", "paz")
_LIKE = [{"id": "", "text": "", "folder": "", "at": "", "days": [0], "hours": 0, "on": True, "last": 0.0, "made": 0.0}]
MOST = 30
_lock = threading.RLock()
_thread: threading.Thread | None = None
_stop = threading.Event()


def _file(store=None) -> Path:
    from code_chat import engine
    return (Path(store) if store else engine.data_dir() / "sohbetler").parent / "zamanli.json"


def rows(store=None) -> list[dict]:
    from core import statefile
    return [r for r in statefile.read(_file(store), [], _LIKE) if r["id"] and r["text"] and r["folder"]]


def _write(data: list[dict], store=None) -> None:
    from core import statefile
    path = _file(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not statefile.write(path, data):
        raise OSError("Zamanlanmış iş yazılamadı.")


def understood(words: str) -> dict:
    """"09:00 testleri çalıştır", "hafta içi 9:30 …", "pzt cum 18:00 …", "3 saatte bir …" → {at, days, hours, text}. Raises ValueError with what to write."""
    words = " ".join(words.split())
    m = re.fullmatch(r"(?:her\s+)?(\d{1,2})\s*(?:saatte bir|sa|h)\s+(.+)", words, re.I)
    if m and 1 <= int(m[1]) <= 24:
        return {"at": "", "days": [], "hours": int(m[1]), "text": m[2][:4000]}
    m = re.fullmatch(r"(.*?)(?:saat\s+)?(\d{1,2})[:.](\d{2})(?:['’]?\s*(?:da|de|ta|te))?\s+(.+)", words, re.I)
    if not m or int(m[2]) > 23 or int(m[3]) > 59:
        raise ValueError("Örnek: /schedule 09:00 testleri çalıştır, bozulanı düzelt · hafta içi 18:30 … · pzt cum 10:00 … · 3 saatte bir …")
    when, days = m[1].replace("İ", "i").lower().strip(), []
    if re.search(r"hafta ?içi", when):
        days, when = [0, 1, 2, 3, 4], re.sub(r"hafta ?içi", "", when)
    elif re.search(r"hafta ?sonu", when):
        days, when = [5, 6], re.sub(r"hafta ?sonu", "", when)
    for w in re.findall(r"\w+", when):
        full = {"pazartesi": 0, "salı": 1, "çarşamba": 2, "perşembe": 3, "cuma": 4, "cumartesi": 5, "pazar": 6}.get(w, DAYS.index(w) if w in DAYS else None)
        if full is not None:
            days.append(full)
        elif w not in ("her", "gün", "ve", "günleri"):
            raise ValueError(f"“{w}” anlaşılmadı. Gün adı (pzt, sal, çar, per, cum, cmt, paz), hafta içi ya da hafta sonu yazılır.")
    return {"at": f"{int(m[2]):02d}:{m[3]}", "days": sorted(set(days)), "hours": 0, "text": m[4][:4000]}


def add(words: str, folder, store=None) -> dict:
    row = {"id": uuid.uuid4().hex[:8], "folder": str(folder), "on": True, "last": 0.0, "made": time.time(), **understood(words)}
    with _lock:
        have = rows(store)
        if len(have) >= MOST:
            raise ValueError(f"En çok {MOST} zamanlanmış iş olur; önce birini sil.")
        _write([*have, row], store)
    return row


def change(row_id: str, store=None, **fields) -> None:
    with _lock:
        _write([{**r, **fields} if r["id"] == row_id else r for r in rows(store)], store)


def remove(row_id: str, store=None) -> None:
    with _lock:
        _write([r for r in rows(store) if r["id"] != row_id], store)


def said(row: dict) -> str:
    """When, in words."""
    if row["hours"]:
        return f"{row['hours']} saatte bir"
    days = row["days"]
    return ("her gün" if not days or len(days) == 7 else "hafta içi" if days == [0, 1, 2, 3, 4] else "hafta sonu" if days == [5, 6] else ", ".join(DAYS[d] for d in days if 0 <= d < 7)) + " " + row["at"]


def due(row: dict, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    since = max(row["last"], row["made"])
    if not row["on"]:
        return False
    if row["hours"]:
        return now - since >= row["hours"] * 3600
    try:
        hour, minute = map(int, row["at"].split(":"))
        today = datetime.fromtimestamp(now)
        at = today.replace(hour=hour, minute=minute, second=0, microsecond=0)
    except ValueError:
        return False
    return at.timestamp() <= now and since < at.timestamp() and (not row["days"] or today.weekday() in row["days"])


def following(row: dict, now: float | None = None) -> float:
    """When it comes next, for the page."""
    now = time.time() if now is None else now
    if row["hours"]:
        return max(now, max(row["last"], row["made"]) + row["hours"] * 3600)
    hour, minute = map(int, row["at"].split(":"))
    for d in range(8):
        at = datetime.fromtimestamp(now).replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(days=d)
        if at.timestamp() > now and (not row["days"] or at.weekday() in row["days"]):
            return at.timestamp()
    return now


def round_(store=None, brains=None, now: float | None = None) -> list[str]:
    """Start what is due. A project where something is being done already waits for the next look."""
    from code_chat import hub
    out = []
    for r in rows(store):
        if not due(r, now):
            continue
        folder = Path(r["folder"])
        if any(s.folder == folder for s in hub.busy()):
            continue
        change(r["id"], store, last=time.time() if now is None else now)      # first: a fault below must not start it again and again
        if not folder.is_dir():
            change(r["id"], store, on=False)
            continue
        s = hub.start(folder, store, brains)
        s.title = "⏱ " + r["text"][:60]
        s.send(f"[Zamanlanmış iş, {said(r)}] {r['text']}")
        out.append(s.id)
    return out


def start() -> None:
    """Begin to look at the clock; a second call changes nothing."""
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()

        def go():
            while not _stop.wait(30):
                try:
                    if _file().is_file():
                        round_()
                except Exception as exc:                     # noqa: BLE001 - one bad round must not end the clock
                    _swallowed(exc)
        _thread = threading.Thread(target=go, daemon=True, name="kod-zamanli")
        _thread.start()


def stop() -> None:
    _stop.set()


__all__ = ["add", "change", "due", "following", "remove", "round_", "rows", "said", "start", "stop", "understood"]
