"""Python's collector runs only on the window's thread.

It starts by itself in whichever thread happens to ask for memory. When that was a worker (reading the answer with the points
of a way: thousands of little lists), it emptied the slots of windows closed earlier while the window's thread was still
calling them, and Windows ended FRIDAY without a word (27.12.2026; tests/test_collector.py does it again). Here it is
switched off and asked for between two events of the window, where nothing of Qt can be half gone."""
from __future__ import annotations

import gc

from PyQt6.QtCore import QTimer

EVERY = 1000                # ms between two looks
YOUNG, MIDDLE, OLD = 2000, 10, 12
_timer: QTimer | None = None


def look() -> int:
    """Collects as much as has gathered. → the generation collected, or -1"""
    young, middle, old = gc.get_count()
    if old >= OLD:
        gc.collect(2)
        return 2
    if middle >= MIDDLE:
        gc.collect(1)
        return 1
    if young >= YOUNG:
        gc.collect(0)
        return 0
    return -1


def start(app) -> None:
    """Once, on the window's thread. What is there by now stays for good and is not looked through again: shorter looks."""
    global _timer
    if _timer is not None:
        return
    gc.disable()
    gc.collect()
    gc.freeze()
    _timer = QTimer(app)
    _timer.setInterval(EVERY)
    _timer.timeout.connect(look)
    _timer.start()


def stop() -> None:
    global _timer
    if _timer is not None:
        _timer.stop()
        _timer = None
    gc.unfreeze()
    gc.enable()
