"""
Countdown timers and a stopwatch: "on dakika say", "çayın kaç dakikası kaldı". (A reminder at an hour or on a day is reminder / routines.)

The end is kept as a clock time on disk, so a timer outlives a restart; one that ran out while FRIDAY was off is told as such. It rings
by itself on this computer and is then said, so it is heard even when no conversation is open.
"""
from __future__ import annotations

import os
import threading
import time

from core.swallowed import note as _swallowed

LONGEST, MOST = 24 * 3600, 20
_lock = threading.RLock()
_wake = threading.Condition(_lock)
_say = None
_running = False


def _path():
    from core.identity import data_home
    return data_home() / "timers.json"


def load() -> list[dict]:
    from core import statefile
    data = statefile.read(_path(), [])
    return sorted((t for t in data if isinstance(t, dict) and isinstance(t.get("end"), (int, float)) and t.get("name")), key=lambda t: t["end"])


def _save(items: list[dict]) -> None:
    from core import statefile
    if not statefile.write(_path(), items):
        raise OSError("sayaç yazılamadı")


def span(seconds: float) -> str:
    s = max(0, int(seconds + .5))
    parts = [f"{n} {w}" for n, w in ((s // 3600, "saat"), (s % 3600 // 60, "dakika"), (s % 60, "saniye")) if n]
    return " ".join(parts[:2]) or "0 saniye"


def start(seconds: float, name: str = "", now: float | None = None) -> dict:
    if not 1 <= seconds <= LONGEST:
        raise ValueError("sayaç bir saniye ile 24 saat arasında olur")
    now = time.time() if now is None else now
    with _wake:
        items = load()
        if len(items) >= MOST:
            raise ValueError(f"en çok {MOST} sayaç aynı anda çalışır")
        name = " ".join(name.split())[:60] or f"{span(seconds)} sayacı"
        have, base, n = {t["name"].casefold() for t in items}, name, 2
        while name.casefold() in have:
            name, n = f"{base} {n}", n + 1
        item = {"name": name, "end": now + seconds, "length": seconds}
        _save([*items, item])
        _wake.notify_all()
    return item


def cancel(name: str = "") -> list[str]:
    from core.turkish import find, fold
    with _wake:
        items, q = load(), fold(name)
        q = "" if q in ("hepsi", "hepsini", "tumu", "tumunu", "all") else q
        exact = [t for t in items if fold(t["name"]) == q]
        near = find(name, [t["name"] for t in items]) if q else []
        hit = items if not q else exact or [t for t in items if q in fold(t["name"])] or [t for t in items if t["name"] in near]
        if hit:
            _save([t for t in items if t not in hit])
            _wake.notify_all()
        return [t["name"] for t in hit]


def take_due(now: float | None = None) -> list[dict]:
    """The ones that have run out, taken off the list."""
    now = time.time() if now is None else now
    with _lock:
        items = load()
        due = [t for t in items if t["end"] <= now]
        if due:
            _save([t for t in items if t["end"] > now])
        return due


def instruction(t: dict, late: float) -> str:
    head = f"[TIMER_DONE] The user's countdown \"{t['name']}\" ({span(t.get('length') or 0)}) "
    if late > 90:
        return head + f"ran out {span(late)} ago, while FRIDAY was closed or the computer asleep. Say so in one short sentence."
    return head + "has just run out. Say it now in one short natural sentence, naming what it was for. No tools."


def ring() -> None:
    if os.name != "nt":
        return
    import winsound
    for freq in (880, 1175, 1568, 0, 880, 1175, 1568):
        if freq:
            winsound.Beep(freq, 170)
        else:
            time.sleep(.25)


def bind(say) -> None:
    """main.py: how a finished timer is said. Starts the one thread that waits for them."""
    global _say, _running
    with _wake:
        _say = say
        if not _running:
            _running = True
            threading.Thread(target=_loop, daemon=True, name="friday-timers").start()
        _wake.notify_all()


def _tell(t: dict) -> None:
    late = time.time() - t["end"]
    if late <= 90:
        threading.Thread(target=_ring_safely, daemon=True, name="friday-timer-ring").start()
    if _say is not None:
        _say(instruction(t, late), t["name"])


def _ring_safely() -> None:
    try:
        ring()
    except Exception as exc:
        _swallowed(exc)


def _loop() -> None:
    while True:
        try:
            for t in take_due():
                _tell(t)
            with _wake:
                items = load()
                _wake.wait(min(30.0, max(.05, items[0]["end"] - time.time())) if items else 60.0)     # 30 s: the clock may be set, the computer may sleep
        except Exception as exc:
            _swallowed(exc)
            time.sleep(5)
