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
      wait_change()    "the click did something" as soon as it shows;
      motion()         what kind of movement there is right now: none, one small spot that keeps
                       moving (a spinner, a progress bar, a video), or the whole scene — and where;
      stats()          pictures a second, the cost of one, for the status and the bench.
    A computer that needs long for one picture is asked less often: looking never takes more than about
    a third of one core.

    The thread runs only while an agent runs (start/stop), and grabbing a
    thumbnail costs a few milliseconds.

Injectable `grab` (returns a 2-D list or numpy array of grey values), so it is
tested without a screen.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import threading
import time
from collections import deque

THUMB = (160, 90)
FPS = 10
REST_AFTER = 4.0      # seconds without a question after which it looks only now and then
REST = 0.5
FILM_S, FILM_KEPT, FILM_W = 0.16, 14, 640          # the last two seconds as small colour pictures, for a model that is to see movement
CELLS = (16, 9)       # the picture in fields of 10×10 dots, for "where is it moving"
MOTION_S = 1.5        # how far back motion() looks
SHARE = 3.0           # after a picture that took t seconds, at least this many t until the next begins
CHANGE = 2.5          # mean grey-level difference (0..255) that counts as "moved"


def default_grab(keep=None):
    """`keep`: gets a small colour copy (blue, green, red) of the same picture."""
    import numpy as np
    from core import screenview
    mon = screenview.monitor_rect()
    with screenview._mss() as sct:
        shot = sct.grab({"left": mon["left"], "top": mon["top"],
                         "width": mon["width"], "height": mon["height"]})
    whole = np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)
    if keep is not None:
        step = max(1, shot.width // FILM_W)
        keep(whole[::step, ::step, :3].copy())
    return thumbnail(whole)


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


def _cells(a, b) -> frozenset:
    """The fields (column, row) in which something moved between two thumbnails."""
    try:
        import numpy as np
        a, b = np.asarray(a, dtype=np.int16), np.asarray(b, dtype=np.int16)
        if a.shape != b.shape or a.ndim != 2:
            return frozenset()
        cw, ch = max(1, a.shape[1] // CELLS[0]), max(1, a.shape[0] // CELLS[1])
        ys, xs = np.nonzero(np.abs(a - b) > 6)
        return frozenset(zip((xs // cw).tolist(), (ys // ch).tolist()))
    except Exception as e:
        _swallowed(e)
        return frozenset()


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
        self.grab = grab or self._grab
        self.film: deque = deque(maxlen=FILM_KEPT)      # (at, picture)
        self.period = 1.0 / max(1.0, fps)
        self.change = change
        self.changed_at = time.monotonic()
        self.frames = 0
        self.failed = False
        self._prev = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._cv = threading.Condition()
        self.grab_s = 0.0                       # what one picture costs, a running mean
        self._moves: deque = deque(maxlen=120)  # (at, fields that moved) of the last pictures, also of those where nothing did
        self._asked = time.monotonic()          # when somebody last wanted to know: nobody looks, nobody hurries

    def _grab(self):
        now = time.monotonic()
        due = not self.film or now - self.film[-1][0] >= FILM_S
        return default_grab((lambda picture: self.film.append((now, picture))) if due else None)

    def recent(self, n: int, over: float) -> list[tuple[float, object]]:
        """n pictures of the last `over` seconds, evenly spread, oldest first: (seconds before now, picture)."""
        now = time.monotonic()
        rows = [(now - at, p) for at, p in list(self.film) if now - at <= over]
        return rows if len(rows) <= n else [rows[round(i * (len(rows) - 1) / (n - 1))] for i in range(n)]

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
                took = time.monotonic() - t0
                self.grab_s = took if not self.grab_s else self.grab_s * 0.9 + took * 0.1
            except Exception as e:
                errors += 1
                if errors >= 5:
                    _swallowed(e)
                    self.failed = True           # callers fall back to the old, slower way
                    return
                self._stop.wait(self.period)
                continue
            moved = _cells(cur, self._prev) if self._prev is not None else frozenset()
            with self._cv:
                self._moves.append((time.monotonic(), moved))
                if self._prev is None or _diff(cur, self._prev) >= self.change or (self.spots and _spots(cur, self._prev) >= self.spots):
                    self.changed_at = time.monotonic()
                self._prev = cur
                self.frames += 1
                self._cv.notify_all()
            with self._cv:
                if t0 - self._asked < REST_AFTER:
                    left = max(self.period, self.grab_s * SHARE) - (time.monotonic() - t0)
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

    def set_fps(self, fps: float) -> None:
        self.period = 1.0 / max(1.0, min(30.0, float(fps)))

    # ── questions ──
    def motion(self, over: float = MOTION_S) -> dict:
        """{"kind": "still" | "spot" | "scene", "where": (left, top, width, height) as shares of the screen or None, "share": of the pictures
        that differed}. A caret that blinks in one field is "still"."""
        self._ask()
        now = time.monotonic()
        with self._cv:
            rows = [cells for at, cells in self._moves if now - at <= over]
        moved = [c for c in rows if c]
        fields = frozenset().union(*moved) if moved else frozenset()
        share = len(moved) / len(rows) if rows else 0.0
        if not fields or share < 0.15 or (len(fields) <= 2 and share < 0.4):
            return {"kind": "still", "where": None, "share": round(share, 2)}
        xs, ys = [x for x, _y in fields], [y for _x, y in fields]
        cols, lines = CELLS
        where = (min(xs) / cols, min(ys) / lines, (max(xs) - min(xs) + 1) / cols, (max(ys) - min(ys) + 1) / lines)
        return {"kind": "scene" if len(fields) >= 0.4 * cols * lines else "spot", "where": tuple(round(v, 3) for v in where), "share": round(share, 2)}

    def stats(self) -> dict:
        """What looking costs: pictures a second in the last seconds, milliseconds for one, all pictures so far."""
        now = time.monotonic()
        with self._cv:
            times = [at for at, _c in self._moves if now - at <= 3.0]
        rate = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 and times[-1] > times[0] else 0.0
        return {"fps": round(rate, 1), "grab_ms": round(self.grab_s * 1000, 1), "frames": self.frames}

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
