"""How her face moves. How it looks is core/friday_face.py; this only says, for every moment, how far each part of it has gone.

The mouth follows the very sound that is being played, 20 milliseconds at a time, so it cannot drift from the voice. Her state is on the face too: she looks away
to think, back at the user to listen, and lets her lids down to sleep.
"""
from __future__ import annotations

import math
from random import choice, random, uniform

from core import friday_face

# Seconds in which a part goes most of the way to where it should be. In seconds and not "per picture", so she moves alike at 20, 30 and 60 pictures a second.
JAW_OPENS, JAW_SHUTS, JAW_RESTS = 0.022, 0.012, 0.055      # shutting is quickest: the closure of a "p" lasts one or two steps of the sound
SHAPE, LIPS = 0.018, 0.030
NOD_UP, NOD_DOWN = 0.055, 0.32
SWAY, SWAY_MUTED, SWAY_TALKING = 1.0, 0.55, 1.25
GLOW_UP, GLOW_DOWN, GAZE, GAZE_AWAY, LIDS = 0.075, 0.30, 0.09, 0.55, 0.40
BLINK = 8.5                                      # lids opened again per second

ROOM_NOISE = 0.14                                # below this the microphone hears the room, not a voice
SHUT_BELOW = 0.10                                # of this voice's own loud level (20 dB under it): the lips are together
_THINKS, _SLEEPS = ("THINKING", "PROCESSING"), ("SLEEPING", "STANDBY", "OFFLINE")


def _toward(now: float, goal: float, dt: float, seconds: float) -> float:
    return now + (goal - now) * (1.0 - math.exp(-dt / seconds))


def _within(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


class HoloAvatar:
    """One face. `step` once for every tick of the window, `paint` whenever it is drawn."""

    def __init__(self) -> None:
        self._face = friday_face.Face()
        self._t = self._sway = 0.0
        self._muted = False
        # the mouth
        self._mouth = self._wide = self._nod = 0.0
        self._shape, self._loud = 1.0, 0.18      # how open this sound is; how loud this voice gets
        # the eyes
        self._gaze, self._look, self._away = [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]      # where they are, where they go, how far the state turns them
        self._away_to = (0.0, 0.0)
        self._look_next = self._away_next = 0.0
        self._glance: tuple[float, float, float] | None = None                       # (x, y, until): something she was asked to look at
        self._lids, self._blink, self._blink_next = 1.0, 0.0, 3.0
        self._glow = 0.0

    # ── the mouth ────────────────────────────────────────────────────────────
    def _jaw(self, dt: float, live: bool, amp: float, level: float | None, shape: float | None) -> None:
        """`level` is this very moment of her own voice; only the microphone has no such thing and goes by the `amp` of the waveform."""
        if shape is not None:
            self._shape = _toward(self._shape, shape, dt, SHAPE)
        opened = (self._shape if shape is not None else 1.0) ** 0.75
        if level is None:
            drive = _within((amp - ROOM_NOISE) / (1.0 - ROOM_NOISE), 0.0, 1.0) ** 0.6
        else:                                    # against her own loudest, so a low volume or a soft voice opens the mouth as far
            self._loud = max(level, self._loud - 0.55 * dt, 0.18)
            drive = _within((level / self._loud - SHUT_BELOW) / (1.0 - SHUT_BELOW), 0.0, 1.0) ** 0.85
        goal = drive * opened if live else 0.0
        self._mouth = _toward(self._mouth, goal, dt, JAW_OPENS if goal > self._mouth else JAW_SHUTS if live else JAW_RESTS)
        if self._mouth < 0.002:
            self._mouth = 0.0

    # ── the eyes ─────────────────────────────────────────────────────────────
    def _eyes(self, dt: float, live: bool, thinks: bool, sleeps: bool) -> None:
        t = self._t
        if thinks and t >= self._away_next:      # people look aside to think, and stay there a while
            self._away_to, self._away_next = (choice((-1, 1)) * uniform(0.45, 0.8), uniform(0.25, 0.55)), t + uniform(1.4, 3.0)
        elif not thinks:
            self._away_to, self._away_next = (0.0, -0.25 if sleeps else 0.0), 0.0
        if self._glance and t < self._glance[2]:
            self._look = list(self._glance[:2])
        elif t >= self._look_next:               # eyes jump from point to point, oftener while talking
            self._glance = None
            reach, soonest, latest = (0.9, 0.55, 2.25) if live else (0.35, 1.8, 4.2) if thinks else (0.55, 1.3, 4.1)
            self._look, self._look_next = [uniform(-reach, reach), 0.55 * uniform(-reach, reach)], t + uniform(soonest, latest)
        for axis in (0, 1):
            self._away[axis] = _toward(self._away[axis], self._away_to[axis], dt, GAZE_AWAY)
            self._gaze[axis] = _toward(self._gaze[axis], _within(self._look[axis] + self._away[axis], -1.0, 1.0), dt, GAZE)
        self._lids = _toward(self._lids, 0.22 if sleeps else 0.94 if thinks else 1.0, dt, LIDS)
        self._blink = max(0.0, self._blink - BLINK * dt)
        if t >= self._blink_next:
            self._blink = 0.0 if sleeps else 1.0
            self._blink_next = t + (6.0 if sleeps else (5.5 if thinks else 3.4) + 3.1 * random())

    def step(self, dt: float, amp: float, speaking: bool = False, muted: bool = False, state: str = "", v_open: float | None = None, v_wide: float = 0.0,
             v_level: float | None = None, v_seq: list | None = None, v_hop: float = 0.02) -> None:
        """Go `dt` seconds on. `v_*` are the mouth's schedule for the sound being heard (core/viseme.py); without them the mouth goes by `amp` alone.
        `v_seq` holds every part of the schedule since the last tick: a closure between two pictures is then not skipped, and an empty one means that
        nothing of it is new, so the mouth stays."""
        dt, amp = _within(float(dt), 0.001, 0.10), _within(float(amp), 0.0, 1.0)
        self._t += dt
        self._muted, live = bool(muted), speaking and not muted
        if v_seq is None:
            self._jaw(dt, live, amp, v_level, v_open)
        else:
            for level, opened, _spread in v_seq:
                self._jaw(v_hop, live, amp, level, opened)
        self._wide = _toward(self._wide, _within(v_wide, -1.0, 1.0) if live and v_open is not None else 0.0, dt, LIPS)
        # Added up and not reckoned from the time: a pace that changes would throw the head across when she starts or stops talking.
        self._sway += dt * (SWAY_MUTED if muted else SWAY) * (SWAY_TALKING if live else 1.0)
        self._nod = _toward(self._nod, self._mouth, dt, NOD_UP if self._mouth > self._nod else NOD_DOWN)
        lit = 0.0 if muted else amp
        self._glow = _toward(self._glow, lit, dt, GLOW_UP if lit > self._glow else GLOW_DOWN)
        self._eyes(dt, live, (state or "").upper() in _THINKS, (state or "").upper() in _SLEEPS)

    def glance(self, dx: float, dy: float, hold: float = 1.1) -> None:
        """Look somewhere on purpose for `hold` seconds: at what has just come up on the screen."""
        self._glance = _within(float(dx), -1.0, 1.0), _within(float(dy), -1.0, 1.0), self._t + max(0.1, float(hold))
        self._look_next = 0.0

    # ── drawing ──────────────────────────────────────────────────────────────
    @property
    def broken(self) -> bool:
        """Her picture cannot be read; the window shows the core instead."""
        return self._face.broken

    def looks(self) -> dict:
        """All that her picture depends on (gui/draw_page.py draws it from this)."""
        return {"nod": 0.060 * math.sin(0.23 * self._sway + 0.7) + 0.024 * math.sin(0.61 * self._sway) - 0.028 * self._nod, "mouth": self._mouth, "wide": self._wide,
                "open_": (1.0 - self._blink) * self._lids, "gaze": tuple(self._gaze), "t": self._t, "glow": self._glow, "muted": self._muted}

    def paint(self, painter, cx: float, cy: float, r: float, kind: str = "kor") -> None:
        """Draw her round (cx, cy), `2 r` wide; the light on her is that of the chosen core (core/look.py)."""
        self._face.paint(painter, cx, cy, 2 * r, kind=kind, **self.looks())
