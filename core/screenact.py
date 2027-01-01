"""The hands: mouse and keyboard, on what core/screenview.py found.

A click is given a control (`Element`), or a `Point` that says where it came from; both in the mouse's coordinates. Before anything is pressed
the place is checked: a control that is off, has no size or stands outside the screens is refused, so is FRIDAY's own window, and nothing is
ever typed into a field the system itself calls secret. An `Act` tells whether the input went out, not whether the program did what was
hoped; that is seen by looking again.

Text goes out as characters, never as the keys of an American keyboard, so ğ, ş and @ arrive on every layout. "ctrl+s" is Command+S on a Mac.
"""
from __future__ import annotations

import functools
import os
import platform
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Union

from core.lazyimport import LazyModule, installed
from core.screenview import Element
from core.swallowed import note as _swallowed

_OS = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")
_HAS_PYAUTOGUI, _HAS_PYPERCLIP = installed("pyautogui"), installed("pyperclip")


def _set_up(module: Any) -> None:
    module.FAILSAFE = True                                     # the mouse thrown into the corner stops everything, whatever else hangs
    module.PAUSE = 0.0                                         # the waits below are enough


pyautogui = LazyModule("pyautogui", _set_up)
pyperclip = LazyModule("pyperclip")

# seconds the computer itself needs; whether the program has answered is seen by looking, not by waiting
MOVE_S, HOVER_S = 0.16, 0.05
AFTER_CLICK_S, AFTER_KEY_S = 0.05, 0.03
CLIPBOARD_S = 0.07
ASCII_INTERVAL = 0.012
OVERSIZED_FRACTION = 0.6                                       # of the screen: the middle of such a control is no exact place

SELF_POINT = "that spot is on the assistant's own window; bring the program the task is in to the front first"
SELF_FOCUS = "the assistant's own window has the keyboard, so keys would go to the assistant; bring the program the task is in to the front first"


# ── what is aimed at, and what came of it ────────────────────────────────────
@dataclass(frozen=True)
class Point:
    """A place, and who named it: "element" (a control's middle), "vision" (a model saw it in the picture), "user", "relative"."""
    x: int
    y: int
    origin: str = "vision"
    label: str = ""

    @classmethod
    def from_element(cls, el: Element) -> "Point":
        return cls(*el.center, origin="element", label=el.label)


Target = Union[Point, Element]                                 # what every hand below takes


@dataclass
class Act:
    """`ok`: the input went out. `target` is the control's name as the screen shows it, `origin` who named the place."""
    ok: bool
    action: str
    detail: str = ""
    error: str = ""
    target: str = ""
    origin: str = ""
    point: tuple[int, int] = (0, 0)
    warnings: list[str] = field(default_factory=list)

    __bool__ = lambda act: act.ok                              # noqa: E731 - `if act:` means it went out

    def __str__(self) -> str:
        said = (self.action + ("" if self.ok else " FAILED"), self.target and repr(self.target[:48]), self.detail, self.error and f"({self.error})",
                self.warnings and "warn: " + "; ".join(self.warnings))
        return " ".join(part for part in said if part)


def _fail(action: str, error: str, **more) -> Act:
    return Act(False, action, error=error, **more)


class _No(Exception):
    """Said before anything was pressed: why this is not done."""

    def __init__(self, why: str, at: Optional[Target] = None):
        super().__init__(why)
        self.at = Point.from_element(at) if isinstance(at, Element) else at


def _hand(action: str, trouble: str = ""):
    """What every hand does around its own work: is the mouse there at all, and an Act instead of an error (`trouble`: how it is said)."""
    def around(work: Callable[..., Act]) -> Callable[..., Act]:
        @functools.wraps(work)
        def hand(*args, **how) -> Act:
            fine, why = available()
            if not fine:
                return _fail(action, why)
            try:
                return work(*args, **how)
            except _No as no:
                at = no.at
                return _fail(action, str(no), **({"target": at.label, "origin": at.origin, "point": (at.x, at.y)} if at else {}))
            except Exception as exc:                           # noqa: BLE001 - told in the Act
                if type(exc).__name__ == "FailSafeException":
                    return _fail(action, "aborted by the mouse-corner failsafe")
                if not trouble:
                    raise
                return _fail(action, f"{trouble}: {exc}")
        return hand
    return around


# ── may the mouse be used here? ──────────────────────────────────────────────
_support: Any = None                                           # what the system allows, once asked; False: it could not be known
_asking_support = threading.Lock()


def _permitted() -> tuple[bool, str]:
    global _support
    with _asking_support:
        if _support is None:
            from core import platform_support
            try:
                _support = platform_support.detect()
            except Exception as exc:                           # noqa: BLE001 - it will be seen at the first click
                _swallowed(exc)
                _support = False
    if getattr(_support, "can_control_input", True):
        return True, ""
    return False, "; ".join(getattr(_support, "notes", None) or ()) or "this session does not permit programs to drive the keyboard and mouse"


def available() -> tuple[bool, str]:
    """(True, '') or (False, why not)."""
    return _permitted() if _HAS_PYAUTOGUI else (False, "pyautogui is not installed. Run: pip install pyautogui")


# ── is this the right place? ─────────────────────────────────────────────────
def _screen_size() -> tuple[int, int]:
    try:
        width, height = pyautogui.size()
        return int(width), int(height)
    except Exception:                                          # noqa: BLE001 - no display
        return 0, 0


def _on_screen(x: int, y: int) -> bool:
    """On any of the monitors. When nobody knows their size the system keeps the mouse inside by itself."""
    try:
        from core import screenview
        left, top, width, height = (int(screenview.virtual_rect()[side]) for side in ("left", "top", "width", "height"))
    except Exception:                                          # noqa: BLE001
        left, top, (width, height) = 0, 0, _screen_size()
    return not (width and height) or 0 <= x - left < width and 0 <= y - top < height


def _ours(whose: str, *at: int) -> bool:
    try:
        from core import screenview
        pid = getattr(screenview, whose)(*at)
        return bool(pid) and screenview.is_own_pid(pid)
    except Exception:                                          # noqa: BLE001 - nobody says
        return False


def _lands_on_self(x: int, y: int) -> bool:
    return _ours("window_pid_at", int(x), int(y))


def _self_has_keyboard() -> bool:
    return _ours("foreground_pid")


def _place(target: Target, typing: bool = False) -> Point:
    """Where to press for this, or _No with the reason."""
    if isinstance(target, Element):
        if min(target.width, target.height) < 2:
            raise _No("that control has no clickable area", target)
        if not target.enabled:
            raise _No("that control is disabled, so clicking it would do nothing", target)
        if typing and target.protected:                        # nothing turns this off
            raise _No("that is a password or other secret field; the user has to type in it themselves", target)
    point = target if isinstance(target, Point) else Point.from_element(target)
    if not _on_screen(point.x, point.y):
        raise _No("that point is off the screen" if point is target else "that control is outside the visible screen; scroll it into view first", point)
    return point


def _resolve(target: Target, action: str, *, for_typing: bool = False) -> tuple[Optional[Point], Optional[Act]]:
    """(the place, None) or (None, the refusal), without touching anything."""
    try:
        return _place(target, for_typing), None
    except _No as no:
        return None, _fail(action, str(no), target=no.at.label, origin=no.at.origin, point=(no.at.x, no.at.y))


def _go(target: Target, *, settle: bool = True) -> Point:
    """The mouse to this place, and only if the place is not FRIDAY's own window."""
    point = _place(target)
    pyautogui.moveTo(point.x, point.y, duration=MOVE_S)
    if settle and HOVER_S:
        time.sleep(HOVER_S)
    if _lands_on_self(point.x, point.y):
        raise _No(SELF_POINT, point)
    return point


def _done(action: str, at: Optional[Point] = None, detail: str = "", **more) -> Act:
    if at is not None:
        more = {"target": at.label, "origin": at.origin, "point": (at.x, at.y), **more}
    return Act(True, action, detail=detail, **more)


def _occluding_process(point: Point) -> str:
    """The program whose window really lies at this place; '' when nobody says."""
    try:
        import psutil
        from core import screenview
        pid = screenview.window_pid_at(int(point.x), int(point.y))
        return str(psutil.Process(int(pid)).name() or "") if pid else ""
    except Exception:                                          # noqa: BLE001
        return ""


def _differs(one: str, other: str) -> bool:
    from core.appidentity import fold
    a, b = (fold(str(name).rsplit(".", 1)[0]) for name in (one, other))
    return bool(a and b) and a not in b and b not in a


# ── mouse ────────────────────────────────────────────────────────────────────
def click(target: Target, *, button: str = "left", clicks: int = 1, expect_process: str = "") -> Act:
    """Press on it. With `expect_process` the Act warns when another program's window lies over the place."""
    action = "right_click" if button == "right" else {2: "double_click", 3: "triple_click"}.get(clicks, "click")

    @_hand(action, "the click could not be delivered")
    def press_it() -> Act:
        point, doubts = _go(target), []
        width, height = _screen_size()
        if isinstance(target, Element) and width and target.area >= OVERSIZED_FRACTION * width * height:
            doubts.append("that control covers most of the screen, so its centre is not a precise place to click")
        there = _occluding_process(point) if expect_process else ""
        if there and _differs(there, expect_process):
            doubts.append(f"the window at that point belongs to {there}, not {expect_process}; something may be covering it")
        pyautogui.click(button=button, clicks=max(clicks, 1), interval=0.06 if clicks > 1 else 0.0)
        time.sleep(AFTER_CLICK_S)
        return _done(action, point, f"at {point.x},{point.y}", warnings=doubts)
    return press_it()


def double_click(target: Target, **how) -> Act:
    return click(target, clicks=2, **how)


def right_click(target: Target, **how) -> Act:
    return click(target, button="right", **how)


@_hand("hover", "the cursor could not be moved")
def hover(target: Target) -> Act:
    """Only stand on it: some menus and names show themselves then."""
    point = _place(target)
    pyautogui.moveTo(point.x, point.y, duration=MOVE_S)
    time.sleep(HOVER_S)
    return _done("hover", point)


@_hand("drag", "the drag could not be delivered")
def drag(start: Target, end: Target, *, duration: float = 0.45) -> Act:
    _place(start)
    there = _place(end)                                        # where it ends is checked first: a drag cannot be taken back half way
    if _lands_on_self(there.x, there.y):
        raise _No(SELF_POINT, there)
    here = _go(start)
    pyautogui.dragTo(there.x, there.y, duration=max(duration, 0.1), button="left")
    return _done("drag", here, f"{here.x},{here.y} -> {there.x},{there.y}", point=(there.x, there.y))


@_hand("draw", "the stroke could not be drawn")
def stroke(points, *, stop=None) -> Act:
    """The pressed mouse drawn through `points` (screen pixels), like a pencil. `stop()` true lifts it at once."""
    spots = [(int(round(x)), int(round(y))) for x, y in points]
    if not spots:
        raise _No("no points to draw through")
    outside = next((p for p in spots if not _on_screen(*p)), None)
    if outside is not None:
        raise _No(f"{outside[0]},{outside[1]} is outside the screen")
    if any(_lands_on_self(*p) for p in (spots[0], spots[len(spots) // 2], spots[-1])):
        raise _No(SELF_POINT)
    pyautogui.moveTo(*spots[0], _pause=False)
    time.sleep(0.015)
    pyautogui.mouseDown(_pause=False)
    _held["buttons"].add("left")
    try:
        time.sleep(0.01)
        way = [spots[0], *(spots[1:] or spots), spots[-1]]
        for before, spot, after in zip(way, way[1:], way[2:]):
            if stop is not None and stop():
                raise _No("stopped")
            pyautogui.moveTo(*spot, _pause=False)
            # A web page looks at the mouse sixty times a second: it is given the time to see a bend, and a corner for certain.
            x, y, u, v = spot[0] - before[0], spot[1] - before[1], after[0] - spot[0], after[1] - spot[1]
            time.sleep(0.02 if x * u + y * v <= abs(x * v - y * u) * 1.7 else 0.009 if abs(x * v - y * u) > 1 else 0.003)
        time.sleep(0.01)
    finally:
        pyautogui.mouseUp(_pause=False)
        _held["buttons"].discard("left")
    return _done("draw", None, f"{len(spots)} points", point=spots[-1])


# ── held down over several steps ─────────────────────────────────────────────
_held: dict[str, set] = {"buttons": set(), "keys": set()}      # release_all() lets go of these when a run ends, however it ends


def _hold(kind: str, name: str) -> None:
    pyautogui.mouseDown(button=name) if kind == "buttons" else pyautogui.keyDown(name)
    _held[kind].add(name)


def _let_go(kind: str, name: str) -> None:
    try:
        pyautogui.mouseUp(button=name) if kind == "buttons" else pyautogui.keyUp(name)
    finally:
        _held[kind].discard(name)


def held() -> dict:
    return {kind: sorted(names) for kind, names in _held.items()}


def release_all() -> None:
    for kind, names in _held.items():
        for name in sorted(names):
            try:
                _let_go(kind, name)
            except Exception as exc:                           # noqa: BLE001 - the others are still let go
                print(f"[screenact] {name} bırakılamadı: {exc}")


@_hand("mouse_down", "the button could not be pressed")
def mouse_down(target: Target, *, button: str = "left") -> Act:
    point = _go(target)
    _hold("buttons", button)
    return _done("mouse_down", point, f"{button} held at {point.x},{point.y}")


@_hand("mouse_up", "the button could not be released")
def mouse_up(target: Optional[Target] = None, *, button: str = "left", duration: float = 0.35) -> Act:
    """Carry what is held to `target` and let go; without one, or when the place is refused, let go where it is."""
    point = None
    try:
        if target is not None:
            point = _place(target)
            if _lands_on_self(point.x, point.y):
                raise _No(SELF_POINT, point)
            pyautogui.moveTo(point.x, point.y, duration=max(duration, 0.1))
    finally:
        _let_go("buttons", button)
    return _done("mouse_up", point, f"{button} released") if point else _done("mouse_up", None, f"{button} released", target="here", point=None)


@_hand("modifier_click", "the click could not be delivered")
def modifier_click(target: Target, modifiers: str, *, button: str = "left") -> Act:
    """Ctrl+click, shift+click and the like."""
    keys = _keys(modifiers)
    if not keys:
        return click(target, button=button)
    point, down = _go(target), []
    try:
        for key in keys:
            down.append(key)
            pyautogui.keyDown(key)
        pyautogui.click(button=button)
    finally:
        for key in reversed(down):
            pyautogui.keyUp(key)
    time.sleep(AFTER_CLICK_S)
    return _done("modifier_click", point, f"{'+'.join(keys)}+{button} click")


_NOTCH = {"windows": 120, "mac": 3, "linux": 1}                # one step of the wheel in each system's own unit


def _wheel(direction: str, notches: int) -> None:
    way = direction.strip().lower()[:1]
    amount = notches * _NOTCH[_OS] * (1 if way in ("u", "r") else -1)
    if way not in ("l", "r"):
        pyautogui.scroll(amount)
    elif _OS == "windows":                                     # pyautogui turns the ordinary wheel for this; 0x1000 is the sideways one
        import ctypes
        ctypes.WinDLL("user32").mouse_event(0x01000, 0, 0, amount, 0)
    else:
        pyautogui.hscroll(amount)


@_hand("scroll", "the scroll could not be delivered")
def scroll(direction: str = "down", amount: int = 3, *, target: Optional[Target] = None) -> Act:
    """Turn the wheel, over `target` when given: of two lists the one under the mouse moves."""
    point = _go(target, settle=False) if target is not None else None
    steps = min(max(int(amount or 3), 1), 20)
    _wheel(str(direction or "down"), steps)
    time.sleep(AFTER_KEY_S)
    return _done("scroll", point, f"{direction} x{steps}", point=(0, 0))


# ── keys ─────────────────────────────────────────────────────────────────────
_KEY_ALIASES = {said: key for key, all_said in {
    "enter": "return cr newline", "esc": "escape", "delete": "del", "insert": "ins", "pageup": "pgup", "pagedown": "pgdn pagedn",
    "ctrl": "control ctl", "alt": "option opt", "command": "cmd meta apple", "winleft": "super win windows start", "space": "spacebar spc",
    "capslock": "caps", "backspace": "back bksp", "up": "arrowup", "down": "arrowdown", "left": "arrowleft", "right": "arrowright",
}.items() for said in all_said.split()}


def normalise_key(name: str) -> str:
    """A key by pyautogui's name. Ctrl and Cmd are both "the key for shortcuts" of this computer; "macctrl" is the Mac's real Control."""
    said = str(name or "").strip().lower()
    if said == "macctrl":
        return "ctrl"
    key = _KEY_ALIASES.get(said) or said
    if _OS == "mac":
        return "command" if key in ("ctrl", "winleft") else key
    return "ctrl" if key == "command" else key


def _keys(said: str) -> list[str]:
    return [normalise_key(key) for key in re.split(r"[+\s,]+", str(said or "")) if key]


def split_keys(keys) -> list[str]:
    """"ctrl+shift+n" → its keys. The plus sign is a key too: "ctrl++" was sent as Ctrl alone, and zooming in did nothing.
    In a chord + and - are the number pad's: on a Turkish keyboard "+" itself stands on Shift+4, and Ctrl+Shift+4 is no zoom."""
    said = re.sub(r"(?:^|(?<=[+\s]))\+$", "plus", " ".join(str(keys or "").split()))
    parts = [k for k in re.split(r"[+\s]+", said) if k]
    chord = len(parts) > 1
    plus = "add" if chord else "+"
    sign = {"plus": plus, "arti": plus, "artı": plus, **({"-": "subtract", "minus": "subtract"} if chord else {})}
    return [normalise_key(sign.get(k.lower(), k)) for k in parts]


def unknown_key(parts) -> str:
    """The first name no key goes by, or ''. pyautogui passes over such a name without a word, and the press was reported as done."""
    try:
        known = getattr(pyautogui, "isValidKey", None)
    except Exception as exc:                               # no screen: the press itself says so, better than a word about its name
        _swallowed(exc)
        return ""
    return next((k for k in parts if known is not None and known(k) is False), "")


def _keys_for_others(said: str) -> list[str]:
    keys = split_keys(said)
    if not keys:
        raise _No("no key was given")
    if bad := unknown_key(keys):
        raise _No(f"there is no key called '{bad}'", Point(0, 0, "", "+".join(keys)))
    if _self_has_keyboard():
        raise _No(SELF_FOCUS, Point(0, 0, "", "+".join(keys)))
    return keys


@_hand("press", "the keystroke could not be delivered")
def press(keys: str, *, presses: int = 1) -> Act:
    """One key or several together: "enter", "ctrl+shift+n"."""
    together = _keys_for_others(keys)
    times = min(max(int(presses or 1), 1), 50)
    for _ in range(times):
        pyautogui.press(*together) if len(together) == 1 else pyautogui.hotkey(*together)
        time.sleep(AFTER_KEY_S)
    shown = "+".join(together)
    return _done("press", None, shown if times == 1 else f"{shown} x{times}", target=shown)


@_hand("hold_key")
def hold_key(keys: str, seconds: float = 0.5) -> Act:
    """Keep them down for a while (at most ten seconds), and let go whatever happens."""
    together = _keys_for_others(keys)
    seconds = min(max(float(seconds or 0.5), 0.05), 10.0)
    try:
        for key in together:
            _hold("keys", key)
        time.sleep(seconds)
    finally:
        for key in reversed(together):
            try:
                _let_go("keys", key)
            except Exception as exc:                           # noqa: BLE001 - the others are still let go
                print(f"[screenact] {key} bırakılamadı: {exc}")
    return _done("hold_key", None, f"{seconds:.1f}s", target="+".join(together))


# ── writing ──────────────────────────────────────────────────────────────────
@_hand("type", "the text could not be typed")
def type_text(text: str, *, target: Optional[Target] = None, clear_first: bool = False) -> Act:
    """Write where the keyboard is, or into `target`. Emptying needs a field that was named: without one, select-all and delete would take
    a whole document, or every file in a folder."""
    text, doubts, point = "" if text is None else str(text), [], None
    if target is not None:
        point = _place(target, typing=True)
        clicked = click(target)
        if not clicked:
            raise _No(f"the field could not be focused: {clicked.error}", point)
        time.sleep(HOVER_S)
        if clear_first and press("ctrl+a"):
            press("delete")
    elif _self_has_keyboard():
        raise _No(SELF_FOCUS)
    elif clear_first:
        doubts.append("nothing was cleared first, because no field was named and select-all would have hit whatever has the keyboard")
    how, trouble = _deliver_text(text)
    if trouble:
        raise _No(f"the text could not be typed: {trouble}", point)
    shown = text[:40] + "..." * (len(text) > 40)
    return _done("type", None, f"typed {shown!r} ({len(text)} chars, {how})", target=point.label if point else "", origin=point.origin if point else "", warnings=doubts)


def _deliver_text(text: str) -> tuple[str, str]:
    """(how it went out, '') or ('', why it did not): as characters, else through the clipboard, else plain letters as keys."""
    if not text:
        return "there is no text to type", ""
    reasons = []
    for how, way in (("unicode input", {"windows": _type_windows, "mac": _type_mac, "linux": _type_linux}[_OS]), ("clipboard", _paste)):
        try:
            trouble = way(text)
        except Exception as exc:                               # noqa: BLE001 - the next way is tried
            if type(exc).__name__ == "FailSafeException":
                raise
            trouble = str(exc) or type(exc).__name__
        if trouble is None:
            return how, ""
        reasons.append(trouble)
    if text.isascii():
        pyautogui.write(text, interval=ASCII_INTERVAL)
        return "key by key (signs may differ on this keyboard)", ""
    return "", "; ".join(reasons)


def _lines(text: str) -> list[str]:
    """The text in runs of letters, with each line end and tab by itself: those two are pressed as keys, a program takes nothing else for them."""
    return [run for run in re.split(r"([\n\t])", text.replace("\r\n", "\n").replace("\r", "\n")) if run]


def _units(text: str) -> list[int]:
    """UTF-16, two for an emoji: what both Windows and macOS count in."""
    raw = text.encode("utf-16-le")
    return [raw[i] | raw[i + 1] << 8 for i in range(0, len(raw), 2)]


def _type_windows(text: str) -> Optional[str]:
    """SendInput with the characters themselves. None: sent."""
    import ctypes
    from ctypes import wintypes as w

    class Key(ctypes.Structure):
        _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

    class Input(ctypes.Structure):                             # Windows takes a record only at its full size, which is that of a mouse event
        class Body(ctypes.Union):
            _fields_ = [("key", Key), ("mouse", ctypes.c_byte * (ctypes.sizeof(Key) + 8))]
        _fields_ = [("type", w.DWORD), ("body", Body)]

    up, letter, events = 0x0002, 0x0004, []
    for run in _lines(text):
        if run in "\n\t":
            vk = 0x0D if run == "\n" else 0x09
            events += [(vk, 0, 0), (vk, 0, up)]
        else:
            events += [(0, unit, letter | way) for unit in _units(run) for way in (0, up)]
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    for at in range(0, len(events), 64):                       # a slow program loses letters out of one great burst
        some = events[at:at + 64]
        records = (Input * len(some))()
        for record, (vk, scan, flags) in zip(records, some):
            record.type, record.body.key = 1, Key(vk, scan, flags, 0, 0)
        sent = user32.SendInput(w.UINT(len(some)), records, ctypes.sizeof(Input))
        if sent != len(some):
            return f"Windows accepted {sent} of {len(some)} input records (error {ctypes.get_last_error()})"
        time.sleep(0.01)
    return None


def _type_mac(text: str) -> Optional[str]:
    """Quartz key events that carry the letters; one event takes at most twenty units. None: sent."""
    import Quartz

    def send(code: int, letters: str = "") -> None:
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
            if letters:
                Quartz.CGEventKeyboardSetUnicodeString(event, len(_units(letters)), letters)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(0.008)
    for run in _lines(text):
        if run in "\n\t":
            send(36 if run == "\n" else 48)
        else:
            for at in range(0, len(run), 8):                   # eight letters are never more than sixteen units
                send(0, run[at:at + 8])
    return None


def _type_linux(text: str) -> Optional[str]:
    """xdotool. None: sent."""
    import shutil
    import subprocess
    if os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY"):
        return "under Wayland no program may type into another"
    tool = shutil.which("xdotool")
    if not tool:
        return "xdotool is missing"
    ran = subprocess.run([tool, "type", "--clearmodifiers", "--delay", "8", "--", text], capture_output=True, timeout=max(10.0, len(text) / 20))
    return None if ran.returncode == 0 else ran.stderr.decode("utf-8", "replace").strip() or f"xdotool exited with {ran.returncode}"


def _paste(text: str) -> Optional[str]:
    """Through the clipboard, and what was on it comes back. A picture reads as '' and is left alone. None: pasted."""
    if not _HAS_PYPERCLIP:
        return "pyperclip is missing: pip install pyperclip"
    before = ""
    try:
        before = pyperclip.paste()
    except Exception as exc:                                   # noqa: BLE001 - then there is nothing to give back
        _swallowed(exc)
    try:
        pyperclip.copy(text)
    except Exception as exc:                                   # noqa: BLE001
        return f"the clipboard could not be written: {exc}"
    try:
        time.sleep(CLIPBOARD_S)
        pyautogui.hotkey(normalise_key("ctrl"), "v")
        time.sleep(2 * CLIPBOARD_S)
    finally:
        if before:
            try:
                pyperclip.copy(before)
            except Exception as exc:                           # noqa: BLE001
                _swallowed(exc)
    return None


# ── windows ──────────────────────────────────────────────────────────────────
@_hand("focus_app", "the window could not be raised")
def focus_app(name: str) -> Act:
    """The program with this name to the front (core/appidentity.py finds and raises it)."""
    from core import appidentity
    named = Point(0, 0, "", name)
    found = appidentity.running(name)
    if not found:
        raise _No(f"nothing called {name!r} appears to be running", named)
    if not appidentity.focus(found[0]):
        raise _No("the window could not be raised; the system refused the request", named)
    return _done("focus_app", None, "window raised", target=name)
