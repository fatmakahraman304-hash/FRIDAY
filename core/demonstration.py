"""
"Sana göstereyim": the user does a job once and FRIDAY remembers how it goes.

What is noted: which control was clicked (its name and kind, in which program), the few keys that steer (Enter, Tab, Esc, F keys and
Ctrl + a key), and what a field holds once the user has moved on from it. What is not: single key strokes — nothing here listens to typing —
passwords, card numbers and codes, pictures of the screen, or anything in FRIDAY's own window. It runs only between "göstereyim" and
"bitti", is on the screen the whole time, and ends by itself after ten minutes.

The result is a recipe for core/screen_agent.py. It is never played back blindly: the agent does the job with its own eyes and its own
rules, so what sends, pays or deletes is asked then as always.
"""
from __future__ import annotations

import re
import threading
import time

from core.swallowed import note as _swallowed

LONGEST, MOST = 600.0, 60
KEYS = {0x0D: "enter", 0x09: "tab", 0x1B: "esc", **{0x6F + n: f"f{n}" for n in range(1, 13)}}
CTRL, SHIFT, ALT = 0x11, 0x10, 0x12
FIELDS = {"edit", "document", "combobox"}
_CARD = re.compile(r"(?:\d[ -]?){13,19}")
SECRET_TEXT = "[kullanıcı kendisi yazar]"


class Eyes:
    """Windows itself: the mouse button, the steering keys, the control under the pointer, the field that has the cursor."""

    def __enter__(self):
        import comtypes                                            # the first import already opens COM for the thread it happens on
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            self._opened = True
        except OSError:                                            # open already, in the other mode: usable as it is, and not ours to close
            self._opened = False
        import ctypes

        from pywinauto.uia_defines import IUIA
        from pywinauto.uia_element_info import UIAElementInfo
        self._user, self._uia, self._info = ctypes.windll.user32, IUIA(), UIAElementInfo
        return self

    def __exit__(self, *_a):
        import comtypes
        self._uia = self._info = None
        if self._opened:
            comtypes.CoUninitialize()

    def down(self, code: int) -> bool:
        return bool(self._user.GetAsyncKeyState(code) & 0x8000)

    def pointer(self) -> tuple[int, int]:
        import ctypes
        from ctypes import wintypes
        p = wintypes.POINT()
        self._user.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def _of(self, info) -> dict:
        raw = info.element
        kind, name = str(info.control_type or "").lower(), " ".join(str(info.name or "").split())
        secret, value = bool(raw.CurrentIsPassword), ""
        if kind in FIELDS and not secret:
            from core.screenview import _uia_value
            value = str(_uia_value(info, "edit", name) or "")
        return {"kind": kind, "name": name, "secret": secret, "value": value, "id": str(info.runtime_id), "again": lambda: self._of(info)}

    def at(self, x: int, y: int) -> dict:
        return self._of(self._info.from_point(x, y))

    def focused(self) -> dict:
        return self._of(self._info(self._uia.iuia.GetFocusedElement()))

    def window(self) -> tuple[str, str, bool]:
        from core.screenview import _foreground, is_own_pid
        name, title, pid, _h = _foreground()
        return str(name), " ".join(str(title).split())[:80], bool(pid and is_own_pid(pid))


class Recorder:
    def __init__(self, eyes):
        self.eyes, self.steps, self.app = eyes, [], ""
        self._was: set[int] = set()
        self._field: dict | None = None
        self._window = ""
        self._last = (0.0, (0, 0))
        self._looked = 0.0

    # one look, a hundred times a second at most
    def tick(self, now: float) -> None:
        eyes = self.eyes
        ctrl, alt = eyes.down(CTRL), eyes.down(ALT)
        codes = {0x01, 0x02, *KEYS, *(range(0x41, 0x5B) if ctrl and not alt else ())}        # a letter counts only while Ctrl is held; AltGr types a letter
        held = {c for c in codes if eyes.down(c)}
        fresh, self._was = held - self._was, held
        if not fresh:
            if now - self._looked > .12 and not eyes.window()[2]:
                self._looked = now
                self._watch_field()
            return
        name, _title, own = eyes.window()
        if own:
            return
        if 0x01 in fresh or 0x02 in fresh:
            self._left_field()
            self._note_window(name)
            self._click(now, "click" if 0x01 in fresh else "right_click")
        for code in sorted(fresh - {1, 2}):
            self._left_field()
            self._note_window(name)
            key = KEYS.get(code) or chr(code).lower()
            keys = "+".join([*(["ctrl"] if ctrl else []), *(["shift"] if eyes.down(SHIFT) else []), key])
            self._add("hotkey" if "+" in keys else "press", keys)
        self._looked = 0.0

    def _add(self, action: str, target: str = "", text: str = "", kind: str = "") -> None:
        if len(self.steps) < MOST:
            self.steps.append({"action": action, "target": target[:60], "text": text[:200], **({"kind": kind} if kind else {})})

    def _note_window(self, name: str) -> None:
        if name and name.casefold() != self._window:
            if self._window:
                self._add("switch_window", name)
            self._window, self.app = name.casefold(), self.app or name

    def _click(self, now: float, action: str) -> None:
        x, y = self.eyes.pointer()
        at, (px, py) = self._last
        self._last = (now, (x, y))
        if action == "click" and now - at < .5 and abs(px - x) + abs(py - y) < 8 and self.steps and self.steps[-1]["action"] in ("click", "double_click"):
            self.steps[-1]["action"] = "double_click"
            return
        try:
            c = self.eyes.at(x, y)
        except Exception as exc:
            _swallowed(exc)
            c = {"kind": "", "name": ""}
        self._add(action, c["name"] or "", kind=c["kind"])

    def _watch_field(self) -> None:
        """Which field has the cursor now, what stood in it before the user typed, and what stands there now."""
        try:
            f = self.eyes.focused()
        except Exception as exc:                                   # nothing has the cursor, or its window has just gone
            _swallowed(exc)
            return
        if self._field is not None and self._field["id"] != f["id"]:
            self._left_field()
        if self._field is None:
            if f["kind"] in FIELDS:
                self._field = {**f, "now": f["value"]}
        else:
            self._field["now"] = f["value"]

    def _left_field(self) -> None:
        """The user moves on: what the field holds now, and did not before, is what was typed into it."""
        was, self._field = self._field, None
        if was is None:
            return
        try:
            value = was["again"]()["value"]                        # asked of the field itself: the cursor may already be elsewhere
        except Exception as exc:
            _swallowed(exc)
            value = was["now"]                                     # its window is gone: what was last seen in it
        if was["secret"]:
            if not any(s["target"] == was["name"][:60] and s["text"] == SECRET_TEXT for s in self.steps):
                self._add("type", was["name"], SECRET_TEXT, was["kind"])
        elif value and value != was["value"]:
            typed = value[len(was["value"]):] if was["value"] and value.startswith(was["value"]) else value
            self._add("type", was["name"], self._clean(was["name"], typed), was["kind"])

    @staticmethod
    def _clean(field: str, value: str) -> str:
        from core import action_risk
        if _CARD.search(value) or action_risk._SECRET_FIELD.search(action_risk.fold(field)) or action_risk._SECRET.search(action_risk.fold(field)):
            return SECRET_TEXT
        return " ".join(value.split())

    def finish(self) -> list[dict]:
        self._left_field()
        return self.steps


# ── the one that runs ─────────────────────────────────────────────────────────
_lock = threading.Lock()
_now: dict = {"on": False, "name": "", "steps": [], "app": "", "problem": "", "stop": None, "thread": None}


def on() -> bool:
    return bool(_now["on"])


def start(name: str, eyes=None, told=None) -> None:
    """Begin to watch. `told(text)`: called once if it ends by itself."""
    with _lock:
        if _now["on"]:
            raise RuntimeError("zaten izliyorum")
        stop = threading.Event()
        _now.update(on=True, name=name, steps=[], app="", problem="", stop=stop)

    def work():
        end = time.monotonic() + LONGEST
        by_itself = ""
        try:
            with (eyes or Eyes()) as e:
                r = Recorder(e)
                r._was = {c for c in (1, 2, *KEYS) if e.down(c)}
                while not stop.is_set():
                    r.tick(time.monotonic())
                    _now["steps"], _now["app"] = r.steps, r.app
                    if time.monotonic() > end or len(r.steps) >= MOST:
                        by_itself = "süre doldu" if time.monotonic() > end else f"{MOST} adıma ulaştı"
                        break
                    time.sleep(.012)
                _now["steps"] = r.finish()
        except Exception as exc:
            _swallowed(exc)
            _now["problem"] = by_itself = f"izleyemedim: {str(exc)[:120] or type(exc).__name__}"
        finally:
            _now["on"] = False
        if by_itself and told is not None:
            told(by_itself)
    t = _now["thread"] = threading.Thread(target=work, daemon=True, name="friday-demonstration")
    t.start()


def stop() -> tuple[str, str, list[dict], str]:
    """(name, app, steps, problem) of what was shown."""
    if _now["stop"] is not None:
        _now["stop"].set()
    if _now["thread"] is not None:
        _now["thread"].join(5)
    return _now["name"], _now["app"], list(_now["steps"]), _now["problem"]


def clear() -> None:
    _now.update(steps=[], name="", app="", problem="")


def in_words(steps: list[dict]) -> str:
    says = {"click": "tıkla", "double_click": "çift tıkla", "right_click": "sağ tıkla", "press": "bas", "hotkey": "bas", "switch_window": "pencereye geç", "type": "yaz"}
    out = []
    for n, s in enumerate(steps, 1):
        where = f"“{s['target']}”" if s.get("target") else f"adı olmayan {s.get('kind') or 'yer'}"
        out.append(f"{n}. {where}: {says.get(s['action'], s['action'])}" + (f" → {s['text']}" if s.get("text") else ""))
    return "\n".join(out)
