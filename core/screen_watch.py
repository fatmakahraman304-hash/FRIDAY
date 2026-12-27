"""What happens on the screen while nobody asks: programs that open and close, work that is loading, things that move.

core/screen_stream.py says THAT something moved; this says WHAT, in one line a model can read, so that it need not be asked about a
screen it has seen already. Used by core/skydive.py. No model, no Qt; every reader can be handed in, so it is tested without a screen.

    Watch      looks at the list of open windows once a second and keeps what came and went
    loading()  is this window busy with something, and how far is it? From the progress bars and the words of the controls
    met()      has the thing the user is waiting for happened?
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque

from core.screen_secrets import hide
from core.swallowed import note as _swallowed

EVERY = 1.0
KEEP = 40
_BUSY = re.compile(r"\b(?:yukleniyor|yuklenmekte|indiriliyor|kaydediliyor|kopyalaniyor|tasiniyor|isleniyor|hazirlaniyor|kuruluyor|aciliyor|render aliniyor|baglaniliyor|lutfen bekleyin|"
                   r"bekleyiniz|loading|downloading|uploading|saving|copying|processing|installing|rendering|please wait|working on it)\b")
_PERCENT = re.compile(r"(?:%\s?(\d{1,3})(?!\d)|(?<!\d)(\d{1,3})(?:[.,]\d+)?\s?%)")


def _fold(text) -> str:
    from core.action_risk import fold
    return fold(text)


def loading(view) -> dict | None:
    """{"what", "percent" (None when unknown)} of the work in progress in this window, or None when it is at rest."""
    bar = None
    for e in getattr(view, "elements", ()):
        words = f"{e.name} {e.value}".strip()
        if e.role == "progressbar":
            m = _PERCENT.search(words) or re.fullmatch(r"()(\d{1,3})(?:[.,]\d+)?", e.value.strip())
            percent = min(100, int(next(g for g in m.groups() if g))) if m and any(m.groups()) else None
            if percent is None or percent < 100:
                bar = bar or {"what": hide(e.name)[:60], "percent": percent}
    if bar:
        return bar
    for e in getattr(view, "elements", ()):
        words = f"{e.name} {e.value}".strip()
        if len(words) <= 80 and e.role not in ("edit", "document") and _BUSY.search(_fold(words)):
            m = _PERCENT.search(words)
            return {"what": hide(words)[:60], "percent": min(100, int(m[1] or m[2])) if m else None}
    return None


UNTIL = ("loaded", "text", "gone", "window", "window_closed", "still")


def met(kind: str, text: str, view, moving: str = "still") -> bool:
    """Is it so now? loaded: nothing loads any more; text / gone: these words stand on the window, or no longer do (a button counts only
    when it can be pressed); window / window_closed: one with these words is open, or none is; still: nothing moves."""
    want = _fold(text)
    if kind == "still":
        return moving == "still"
    if kind == "loaded":
        return loading(view) is None
    if not want:
        return False
    if kind in ("window", "window_closed"):
        there = any(want in _fold(f"{a} {t}") for a, t in view.windows)
        return there == (kind == "window")
    there = any(want in _fold(f"{e.name} {e.value}") for e in (*view.elements, *getattr(view, "away", ())) if e.enabled)
    return there == (kind == "text")


class Watch:
    """The windows that opened and closed, newest last. Runs only between start() and stop()."""

    def __init__(self, windows=None, every: float = EVERY, clock=time.monotonic):
        self.windows, self.every, self.clock = windows or _windows, every, clock
        self.events: deque = deque(maxlen=KEEP)          # (at, "açıldı" | "kapandı", program, title)
        self._last: set | None = None
        self._over = threading.Event()
        self._mu = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> "Watch":
        if self._thread is None or not self._thread.is_alive():
            self._over.clear()
            self._thread = threading.Thread(target=self._run, name="screen-watch", daemon=True)
            self._thread.start()
        return self

    def stop(self) -> None:
        self._over.set()

    def _run(self) -> None:
        while not self._over.is_set():
            try:
                self.look()
            except Exception as exc:                      # noqa: BLE001 - a program that is just closing
                _swallowed(exc)
            self._over.wait(self.every)

    def look(self) -> None:
        now = {(str(a), str(t)) for a, t in self.windows()}
        with self._mu:
            before, self._last = self._last, now
            if before is None or not now:                 # a list that could not be read is not "everything was closed"
                self._last = now or before
                return
            came, went = now - before, before - now
            for app, title in sorted(came):
                same = next((w for w in went if w[0] == app), None)
                if same:                                  # a new page in the same window is a new title, not a new window
                    went.discard(same)
                    continue
                self.events.append((self.clock(), "açıldı", app, title))
            for app, title in sorted(went):
                self.events.append((self.clock(), "kapandı", app, title))

    def since(self, at: float) -> list[str]:
        """One line for each, oldest first."""
        with self._mu:
            rows = [e for e in self.events if e[0] > at]
        return [f"{hide(title)[:60]} ({app}) {what}" for _at, what, app, title in rows[-8:]]


def _windows():
    from core import screenview
    return [(a, t) for a, t in screenview.all_windows() if not t.startswith("FRIDAY")]
