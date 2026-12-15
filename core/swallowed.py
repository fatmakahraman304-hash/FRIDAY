"""Errors FRIDAY deliberately carries on after, written down instead of vanishing (audit L-5).

Many places catch an exception and go on: a socket that is already closed, a window that is
gone, an optional feature that is missing. Going on is right; forgetting it happened is not —
a disk that is full or a permission that is refused looked exactly like nothing.
`note(exc)` prints one short line to FRIDAY's log (core/logbook captures stdout), at most once
per place every 10 minutes, so a handler inside a paint loop cannot flood it. It never raises.

Standard library only: it is imported by modules that load before everything else.
"""
from __future__ import annotations

import sys
import threading
import time

_EVERY = 600.0
_seen: dict[tuple[str, int], float] = {}
_lock = threading.Lock()


def note(exc: BaseException | None = None, _depth: int = 1) -> None:
    try:
        frame = sys._getframe(_depth)
        where = (frame.f_code.co_filename, frame.f_lineno)
        now = time.monotonic()
        with _lock:
            last = _seen.get(where)
            if last is not None and now - last < _EVERY:
                return
            _seen[where] = now
            if len(_seen) > 5000:
                _seen.clear()
        name = where[0].replace("\\", "/").rsplit("/", 2)
        place = "/".join(name[-2:])
        what = f"{type(exc).__name__}: {str(exc)[:160]}" if exc is not None else "?"
        if sys.stdout is not None:
            print(f"[yutulan hata] {place}:{where[1]} {what}", flush=False)
    except Exception:       # noqa: S110 — this function must never be the reason something fails
        return
