"""Hold a key to talk, let it go to stop.

On Windows the keys are looked at thirty times a second, whatever program is in front (`RegisterHotKey` tells only the press, and here the letting go matters as
much). Elsewhere no program may see the keys of another, so there the window's own shortcut does it, and only while the window is in front: `scope` says which.
"""
from __future__ import annotations

import ctypes
import platform
import threading

from core.swallowed import note as _swallowed

DEFAULT_CHORD = ("ctrl", "space")
LOOK_EVERY = 1 / 30
HELD_AFTER = 2                                   # looks in a row: a key brushed in passing does not open the microphone

_KEYS = {"ctrl": ("Ctrl", 0x11), "shift": ("Shift", 0x10), "alt": ("Alt", 0x12), "space": ("Space", 0x20), "capslock": ("CapsLock", 0x14), "insert": ("Ins", 0x2D),
         **{f"f{n}": (f"F{n}", 0x6F + n) for n in range(1, 13)}, **{c: (c.upper(), ord(c.upper())) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}


def chord_label(chord=DEFAULT_CHORD) -> str:
    """"Ctrl+Space": as it is written for people, and as Qt reads it."""
    return "+".join(_KEYS[key][0] if key in _KEYS else key.title() for key in chord)


class PushToTalk:
    """Calls `on_change(True)` when the keys go down and `on_change(False)` when they come up. May be started and stopped as often as wanted."""

    def __init__(self, on_change, chord=DEFAULT_CHORD):
        self._tell, self._chord = on_change, tuple(chord)
        self.held, self.scope = False, "window"
        self._end: threading.Event | None = None

    label = property(lambda keys: chord_label(keys._chord), doc="The keys, as they are written for people.")

    def start(self) -> str:
        """Begin; gives back where the keys are heard, "global" or "window"."""
        self.stop()
        if platform.system() == "Windows" and all(key in _KEYS for key in self._chord):
            self.scope, self._end = "global", threading.Event()
            threading.Thread(target=self._watch, args=(self._end,), name="friday-keys", daemon=True).start()
        return self.scope

    def stop(self) -> None:
        if self._end is not None:
            self._end.set()
        self.scope, self._end = "window", None
        self.set_held(False)

    def set_held(self, held: bool) -> None:
        """What is seen of the keys; the window's shortcut says it here too."""
        if held == self.held:
            return
        self.held = held
        try:
            self._tell(held)
        except Exception as exc:                 # noqa: BLE001 - whoever listens must not end the watching
            _swallowed(exc)

    def _watch(self, end: threading.Event) -> None:
        down, seen = ctypes.windll.user32.GetAsyncKeyState, 0
        while not end.wait(LOOK_EVERY):
            seen = seen + 1 if all(down(_KEYS[key][1]) & 0x8000 for key in self._chord) else 0
            if not end.is_set() and (seen == 0 or seen >= HELD_AFTER):
                self.set_held(seen > 0)
