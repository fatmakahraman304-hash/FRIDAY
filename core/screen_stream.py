"""A live, cheap view of the screen for the screen agent's fluid mode.

WHY
    The screen agent used to work photo by photo: act, then walk the whole
    accessibility tree again and again until two walks agreed (up to 1.2 s a
    walk, up to 4 s a step), then take a new screenshot and walk the tree once
    more for the model. Most of a step was spent waiting to see.

WHAT THIS DOES
    While the agent runs, one background thread grabs the screen about ten
    times a second at a tiny size (a 160×90 greyscale thumbnail) and notes the
    moment it last changed. That gives:

      wait_quiet()     "the screen has stopped moving" in ~0.25 s, from pixels,
                       instead of repeated tree walks;
      changed_since()  whether anything moved since a moment — so a tree that
                       was just read can be reused instead of read again;
      wait_change()    "the click did something" as soon as it shows.

    The thread runs only while an agent runs (start/stop), and grabbing a
    thumbnail costs a few milliseconds.

Injectable `grab` (returns a 2-D list or numpy array of grey values), so it is
tested without a screen.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import threading
import time

THUMB = (160, 90)
FPS = 10
REST_AFTER = 4.0      # seconds without a question after which it looks only now and then
REST = 0.5
CHANGE = 2.5          # mean grey-level difference (0..255) that counts as "moved"


def default_grab():
    import numpy as np
    from core import screenview
    mon = screenview.monitor_rect()
    with screenview._mss() as sct:
        shot = sct.grab({"left": mon["left"], "top": mon["top"],
                         "width": mon["width"], "height": mon["height"]})
    return thumbnail(np.frombuffer(shot.bgra, np.uint8).reshape(shot.height, shot.width, 4))


def thumbnail(bgra):
    """Grey, 160×90. Every fourth dot or so is looked at: turning the whole screen into RGB first took ten times as long, twenty
    times a second, and held up FRIDAY's window and the hands themselves."""
    import numpy as np
    from PIL import Image
    step = max(1, bgra.shape[1] // (THUMB[0] * 4))
    a = bgra[::step, ::step, :3].astype(np.uint16)
    grey = ((a[..., 0] * 29 + a[..., 1] * 150 + a[..., 2] * 77) >> 8).astype(np.uint8)
    return np.asarray(Image.fromarray(grey).resize(THUMB, Image.Resampling.BOX), dtype=np.int16)


def _spots(a, b) -> int:
    """How many of the thumbnail's dots moved: text sliding over a white page hardly changes the mean."""
    try:
        import numpy as np
        a, b = np.asarray(a, dtype=np.int16), np.asarray(b, dtype=np.int16)
        return int((np.abs(a - b) > 6).sum()) if a.shape == b.shape else a.size
    except Exception as e:
        _swallowed(e)
        return 0


def _diff(a, b) -> float:
    try:
        import numpy as np
        a, b = np.asarray(a, dtype=np.int16), np.asarray(b, dtype=np.int16)
        if a.shape != b.shape:
            return 255.0
        return float(np.abs(a - b).mean())
    except Exception as e:
        _swallowed(e)
        return 255.0


class ScreenStream:
    def __init__(self, grab=None, fps: float = FPS, change: float = CHANGE, spots: int = 0):
        """`spots` > 0: that many moved dots count as movement too (core/skydive.py clicks right after a scroll)."""
        self.spots = spots
        self.grab = grab or default_grab
        self.period = 1.0 / max(1.0, fps)
        self.change = change
        self.changed_at = time.monotonic()
        self.frames = 0
        self.failed = False
        self._prev = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._cv = threading.Condition()
        self._asked = time.monotonic()          # when somebody last wanted to know: nobody looks, nobody hurries

    # ── life ──
    def start(self) -> "ScreenStream":
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="screen-stream", daemon=True)
            self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        with self._cv:
            self._cv.notify_all()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=1.0)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self.failed)

    def _loop(self) -> None:
        errors = 0
        while not self._stop.is_set():
            t0 = time.monotonic()
            try:
                cur = self.grab()
                errors = 0
            except Exception as e:
                errors += 1
                if errors >= 5:
                    _swallowed(e)
                    self.failed = True           # callers fall back to the old, slower way
                    return
                self._stop.wait(self.period)
                continue
            with self._cv:
                if self._prev is None or _diff(cur, self._prev) >= self.change or (self.spots and _spots(cur, self._prev) >= self.spots):
                    self.changed_at = time.monotonic()
                self._prev = cur
                self.frames += 1
                self._cv.notify_all()
            with self._cv:
                if t0 - self._asked < REST_AFTER:
                    left = self.period - (time.monotonic() - t0)
                    rest = False
                else:
                    left, rest = REST, True
                if rest and not self._stop.is_set():
                    self._cv.wait(left)                    # a question wakes it at once
            if not rest:
                self._stop.wait(max(0.0, left))

    def _ask(self) -> None:
        with self._cv:
            idle = time.monotonic() - self._asked >= REST_AFTER
            self._asked = time.monotonic()
            if idle:
                self._cv.notify_all()

    # ── questions ──
    def changed_since(self, t: float) -> bool:
        self._ask()
        return self.changed_at > t

    def _wait_frames(self, n: int, timeout: float) -> None:
        end = time.monotonic() + timeout
        self._ask()
        with self._cv:
            target = self.frames + n
            while self.frames < target and not self.failed:
                left = end - time.monotonic()
                if left <= 0:
                    return
                self._cv.wait(left)

    def wait_change(self, after: float, timeout: float = 1.5, stop=None) -> bool:
        """True as soon as the screen moved after `after` (a monotonic time)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end and not self.failed:
            if stop is not None and stop.is_set():
                return False
            if self.changed_at > after:
                return True
            self._wait_frames(1, min(self.period * 2, max(0.0, end - time.monotonic())))
        return self.changed_at > after

    def wait_quiet(self, quiet_s: float = 0.25, timeout: float = 3.0, stop=None) -> bool:
        """True once nothing has moved for `quiet_s`; False if it never settles in time."""
        if self.failed:
            return False
        end = time.monotonic() + timeout
        self._wait_frames(1, self.period * 3)            # at least one fresh frame
        while time.monotonic() < end and not self.failed:
            if stop is not None and stop.is_set():
                return True
            if time.monotonic() - self.changed_at >= quiet_s:
                return True
            self._wait_frames(1, min(self.period * 2, max(0.0, end - time.monotonic())))
        return not self.failed and time.monotonic() - self.changed_at >= quiet_s
