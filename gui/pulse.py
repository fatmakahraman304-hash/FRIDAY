"""Notices when FRIDAY's window stands still, and what held it up.

A timer on the window's thread leaves the time behind; a thread of its own looks at it. Is it old, the window was not answering: then
what its thread was doing is written down, and which other threads were at work meanwhile. The system audit shows the list
(core/system_audit.py), the log keeps the long ones. It costs twenty short looks a second."""
from __future__ import annotations

import collections
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer

BEAT = 50                    # ms
LONG = 0.25                  # seconds without a beat that are felt
ASLEEP = 20.0                # the computer slept: nobody was held up
ROOT = str(Path(__file__).resolve().parent.parent)
halts: collections.deque = collections.deque(maxlen=60)
_beat = [0.0]
_timer: QTimer | None = None
_stop = threading.Event()


def _where(frame) -> str:
    """The innermost lines of FRIDAY's own code."""
    lines = []
    while frame is not None and len(lines) < 3:
        name = frame.f_code.co_filename
        if name.startswith(ROOT) and "site-packages" not in name:
            lines.append(f"{Path(name).name}:{frame.f_lineno} {frame.f_code.co_name}")
        frame = frame.f_back
    return " < ".join(lines) or "Qt / Windows"


def _work() -> dict:
    """{native id: seconds of processor}"""
    try:
        import psutil
        return {t.id: t.user_time + t.system_time for t in psutil.Process().threads()}
    except Exception:
        return {}


def _watch(main: int, stop: threading.Event) -> None:
    last = time.monotonic()
    while not stop.wait(BEAT / 1000):
        now = time.monotonic()
        slept, last = now - last > ASLEEP, now
        if slept:
            _beat[0] = now
        began = _beat[0]
        if now - began < LONG:
            continue
        frame = sys._current_frames().get(main)
        where = _where(frame)
        del frame
        before = _work()
        while _beat[0] == began and not stop.wait(BEAT / 1000):
            continue
        took, after = _beat[0] - began, _work()
        last = time.monotonic()
        if stop.is_set() or took <= 0 or took > 600:
            continue
        names = {t.native_id: t.name for t in threading.enumerate() if t.ident != main}
        busy = sorted(((after[i] - before.get(i, 0.0), names[i]) for i in after if i in names), reverse=True)
        busy = [f"{name} {spent:.1f} sn" for spent, name in busy[:3] if spent > .05]
        halts.append({"at": time.time(), "took": round(took, 2), "where": where, "busy": busy})
        if took >= 1:
            print(f"[Akıcılık] pencere {took:.1f} sn bekledi: {where}" + (f" | çalışan: {', '.join(busy)}" if busy else ""))


def start(app) -> None:
    """Once, on the window's thread, when the window is there."""
    global _timer
    if _timer is not None:
        return
    _stop.clear()
    _beat[0] = time.monotonic()
    _timer = QTimer(app)
    _timer.setTimerType(Qt.TimerType.PreciseTimer)
    _timer.timeout.connect(lambda: _beat.__setitem__(0, time.monotonic()))
    _timer.start(BEAT)
    threading.Thread(target=_watch, args=(threading.get_ident(), _stop), daemon=True, name="friday-pulse").start()


def stop() -> None:
    global _timer
    _stop.set()
    if _timer is not None:
        _timer.stop()
        _timer = None


def worst(hours: float = 24, most: int = 5) -> list[dict]:
    """The places that held the window up longest in all, newest list first by weight: [{where, times, took, longest, busy}]"""
    since, by = time.time() - hours * 3600, {}
    for h in list(halts):
        if h["at"] >= since:
            row = by.setdefault(h["where"], {"where": h["where"], "times": 0, "took": 0.0, "longest": 0.0, "busy": []})
            row["times"] += 1
            row["took"] += h["took"]
            if h["took"] > row["longest"]:
                row["longest"], row["busy"] = h["took"], h["busy"]
    return sorted(by.values(), key=lambda r: -r["took"])[:most]
