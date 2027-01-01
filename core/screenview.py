"""What stands on the screen, as data: `look()` gives a View, the window in front with its controls.

Every desktop keeps a tree of its controls for screen readers (UI Automation, macOS Accessibility, AT-SPI). It knows what each control is,
what it is called, where it stands and whether it can be used, so it is asked before any picture is looked at. A window that tells nothing
(a game, a drawing surface) is read by OCR when an engine is installed; such a View is `degraded`, because words in a picture have no roles.

Coordinates are always the mouse's: what `Element.center` says can be clicked as it is. Roles are the few English words below; names stay
as the screen shows them. Nothing here clicks, types or raises: when nothing can be read, the View says why in `reason`.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import threading
import time
from collections import Counter, deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from operator import attrgetter
from typing import Any, Callable, Iterable, Optional

from core.appidentity import fold
from core.lazyimport import installed
from core.swallowed import note as _swallowed

_OS = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")

# ── what this computer can read with ─────────────────────────────────────────
_HAS_MSS, _HAS_PIL, _HAS_PYAUTOGUI = (installed(name) for name in ("mss", "PIL", "pyautogui"))
_HAS_RAPIDOCR, _HAS_PADDLEOCR = installed("rapidocr_onnxruntime"), installed("paddleocr")
_HAS_OCR = _HAS_RAPIDOCR or _HAS_PADDLEOCR
# system: (what the View calls it, the module, the package to install)
_TREES = {"windows": ("uia", "pywinauto", "pywinauto"), "mac": ("ax", "ApplicationServices", "pyobjc-framework-ApplicationServices"),
          "linux": ("atspi", "pyatspi", "pyatspi")}
_HAS_TREE = installed(_TREES[_OS][1])


def _mss():
    """The screen grabber, by its new name or the older one."""
    import mss
    return (getattr(mss, "MSS", None) or mss.mss)()


# ── roles ────────────────────────────────────────────────────────────────────
ROLE_WINDOW, ROLE_DIALOG, ROLE_BUTTON, ROLE_LINK, ROLE_EDIT, ROLE_TEXT = "window", "dialog", "button", "link", "edit", "text"
ROLE_CHECKBOX, ROLE_RADIO, ROLE_COMBOBOX, ROLE_LIST, ROLE_LISTITEM = "checkbox", "radio", "combobox", "list", "listitem"
ROLE_MENU, ROLE_MENUITEM, ROLE_TAB, ROLE_SLIDER, ROLE_IMAGE = "menu", "menuitem", "tab", "slider", "image"
ROLE_TABLE, ROLE_ROW, ROLE_CELL, ROLE_TREE, ROLE_TREEITEM = "table", "row", "cell", "tree", "treeitem"
ROLE_TOOLBAR, ROLE_GROUP, ROLE_SCROLLBAR, ROLE_PROGRESS, ROLE_OTHER = "toolbar", "group", "scrollbar", "progressbar", "other"

INTERACTABLE = frozenset((ROLE_BUTTON, ROLE_LINK, ROLE_EDIT, ROLE_CHECKBOX, ROLE_RADIO, ROLE_COMBOBOX, ROLE_LISTITEM, ROLE_MENUITEM,
                          ROLE_TAB, ROLE_SLIDER, ROLE_TREEITEM, ROLE_CELL))                      # a step can be done on these
READABLE = frozenset((ROLE_TEXT, ROLE_LIST, ROLE_TABLE, ROLE_ROW, ROLE_WINDOW, ROLE_DIALOG, ROLE_IMAGE))    # these only say something
_SCROLLS = frozenset((ROLE_LIST, ROLE_TABLE, ROLE_TREE, ROLE_GROUP))
_BARE = frozenset((ROLE_OTHER, ROLE_GROUP))                    # without a name these are only the window's scaffolding
_TEXTUAL_ROLES = frozenset((ROLE_EDIT, ROLE_COMBOBOX, ROLE_TEXT, ROLE_SLIDER))      # what stands in them is not what they are called


def _table(**words: str) -> dict[str, str]:
    """{the system's own word: our role}, written as role="word, word"."""
    return {word.strip(): role for role, said in words.items() for word in said.split(",")}


# These are fixed names of each system, the same whatever language the desktop speaks. A UIA "document" is a whole page, not a box to
# fill in; as text it is never taken for something to click.
_UIA_ROLES = _table(
    button="button, splitbutton", link="hyperlink", edit="edit", text="document, text, statusbar", checkbox="checkbox", radio="radiobutton",
    combobox="combobox", list="list, tab", listitem="listitem, dataitem", menu="menu, menubar", menuitem="menuitem", tab="tabitem",
    slider="slider, spinner", image="image", table="table, datagrid", row="header", cell="headeritem", tree="tree", treeitem="treeitem",
    toolbar="toolbar", group="group, pane, custom", scrollbar="scrollbar", progressbar="progressbar", window="window, titlebar")
_AX_ROLES = _table(
    button="button, popupbutton, menubutton, togglebutton", link="link", edit="textfield, textarea, searchfield", text="statictext",
    checkbox="checkbox", radio="radiobutton", combobox="combobox", list="list, tabgroup", table="table", tree="outline", row="row", cell="cell",
    treeitem="outlinerow", menu="menu, menubar", menuitem="menuitem, menubaritem", slider="slider, incrementor", image="image", toolbar="toolbar",
    group="group, radiogroup, splitgroup, scrollarea", scrollbar="scrollbar", progressbar="progressindicator", window="window", dialog="sheet, dialog")
_ATSPI_ROLES = _table(
    button="push button, toggle button", link="link", edit="entry, text, password text", text="label, static, heading",
    checkbox="check box, check menu item", radio="radio button, radio menu item", combobox="combo box", list="list, list box, page tab list",
    listitem="list item", menu="menu, menu bar", menuitem="menu item", tab="page tab", slider="slider, spin button", image="image, icon",
    table="table", row="table row", cell="table cell", tree="tree, tree table", treeitem="tree item", toolbar="tool bar",
    group="panel, filler, scroll pane", scrollbar="scroll bar", progressbar="progress bar", window="frame, window", dialog="dialog, alert")

# ── limits ───────────────────────────────────────────────────────────────────
SCAN_BUDGET_S = 1.2          # seconds for reading one window
MAX_ELEMENTS = 900
MAX_DEPTH = 28
MIN_SIZE_PX = 3              # smaller is a line, not a control
MODEL_ELEMENT_CAP = 220      # what a model is given
THIN_INTERACTABLE = 3        # fewer in a window larger than this: it draws its controls itself
THIN_MIN_WIDTH, THIN_MIN_HEIGHT = 400, 300

# Program names, not words of a language. Their pages are worked on through the FRIDAY Köprüsü extension.
_BROWSER_EXES = frozenset("chrome chromium opera opera_gx operagx brave vivaldi yandex firefox librewolf waterfox safari arc zen thorium "
                          "ungoogled-chromium".split())


def _looks_like_browser(process_name: str) -> bool:
    return fold(str(process_name or "").rsplit(".", 1)[0]) in {fold(name) for name in _BROWSER_EXES}


class _TooSlow:
    """Windows that ran out of time once; they are not asked again in this run."""

    def __init__(self):
        self._known, self._guard = set(), threading.Lock()

    def __contains__(self, window: str) -> bool:
        with self._guard:
            return window in self._known

    def add(self, window: str) -> None:
        with self._guard:
            self._known.add(window)

    def clear(self) -> None:
        with self._guard:
            self._known.clear()


_too_slow = _TooSlow()
forget_slow_windows = _too_slow.clear


# ── one control ──────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Element:
    """One control. `eid` is its number in the View it came from. `protected`: the system itself calls it a secret field."""
    eid: int
    role: str
    name: str
    value: str
    left: int
    top: int
    width: int
    height: int
    enabled: bool = True
    focused: bool = False
    scrollable: bool = False
    depth: int = 0
    protected: bool = False

    rect = property(attrgetter("left", "top", "width", "height"), doc="(left, top, width, height)")
    center = property(lambda el: (el.left + el.width // 2, el.top + el.height // 2), doc="Where a click goes.")
    area = property(lambda el: max(el.width, 0) * max(el.height, 0))

    @property
    def interactable(self) -> bool:
        return self.enabled and self.role in INTERACTABLE

    @property
    def label(self) -> str:
        """What a person would call it."""
        return self.name if self.name else self.value

    def to_dict(self, *, verbose: bool = False) -> dict:
        """What a model is told of it: only what is there, and never what stands in a secret field."""
        said = {"id": self.eid, "role": self.role, "name": self.name, "value": "" if self.protected or self.value == self.name else self.value,
                "rect": list(self.rect), "disabled": not self.enabled, "focused": self.focused, "scrollable": self.scrollable, "protected": self.protected}
        out = {key: what for key, what in said.items() if key == "id" or what}
        if verbose:
            out["depth"] = self.depth
        return out


def _how_well(want: str, el: Element) -> Optional[int]:
    """0 is the very name, 5 a name the screen has cut short; None: not this one."""
    name, value = fold(el.name), fold(el.value)
    fits = (name == want, value == want, name.startswith(want), want in name, want in value, bool(name) and name in want)
    return next((rank for rank, yes in enumerate(fits) if yes), None)


# ── one reading of the screen ────────────────────────────────────────────────
@dataclass
class View:
    """What stood on the screen at one moment, and how it was read."""
    os_name: str = _OS
    source: str = "none"                                       # uia | ax | atspi | ocr | self | none
    degraded: bool = True
    reason: str = ""                                           # why, in words a model may be told
    app: str = ""                                              # the program in front
    title: str = ""
    pid: int = 0
    bounds: tuple[int, int, int, int] = (0, 0, 0, 0)           # the screen: left, top, width, height
    window_rect: tuple[int, int, int, int] = (0, 0, 0, 0)      # the window in front; zeros when the system does not say
    elements: list[Element] = field(default_factory=list)
    away: list[Element] = field(default_factory=list)          # scrolled out of sight; core/skydive.py brings them in before a click
    windows: list[tuple[str, str]] = field(default_factory=list)    # every open window as (program, title), whatever stands in front
    digest: str = ""                                           # changes with anything
    stable_digest: str = ""                                    # changes with what can be used, not with a clock
    scan_ms: float = 0.0

    def find(self, text: str = "", *, role: str = "", roles: Iterable[str] = (), interactable_only: bool = False, limit: int = 12) -> list[Element]:
        """The controls meant by `text`, best first; without a text, all of these roles. Of two that fit alike the one that does
        something comes before a label, and the smaller before the larger."""
        want, kinds = fold(text), {r for r in (role, *roles) if r}
        hits = []
        for el in self.elements:
            if kinds and el.role not in kinds or interactable_only and not el.interactable:
                continue
            rank = _how_well(want, el) if want else 0
            if rank is not None:
                hits.append((rank, bool(want) and not el.interactable, el.area, el))
        hits.sort(key=lambda hit: hit[:3])
        return [hit[3] for hit in hits[:max(limit, 1)]]

    def first(self, text: str = "", **how) -> Optional[Element]:
        return next(iter(self.find(text, limit=1, **how)), None)

    def by_id(self, eid: int) -> Optional[Element]:
        return next((el for el in self.elements if el.eid == eid), None)

    @property
    def dialog(self) -> Optional[Element]:
        return next((el for el in self.elements if el.role == ROLE_DIALOG), None)

    @property
    def usable(self) -> bool:
        return not self.degraded and any(el.interactable for el in self.elements)

    def to_model_json(self, *, cap: int = MODEL_ELEMENT_CAP, verbose: bool = False) -> str:
        """The View for a model. When there is too much, what can be used is kept before what can be read, and that before the rest."""
        kept = self.elements
        if len(kept) > cap:
            worth = sorted(kept, key=lambda e: (not e.interactable, e.role not in READABLE, e.depth))
            kept = sorted(worth[:cap], key=lambda e: e.eid)
        told: dict[str, Any] = {"os": self.os_name, "app": self.app, "window_title": self.title,
                                "screen": dict(zip(("left", "top", "width", "height"), self.bounds)), "perception": self.source,
                                "open_windows": [{"app": app, "title": title} for app, title in self.windows[:40]],
                                "elements": [el.to_dict(verbose=verbose) for el in kept]}
        if self.degraded:
            told.update(degraded=True, degraded_reason=self.reason or "no accessibility data")
        if left_out := len(self.elements) - len(kept):
            told["elements_omitted"] = left_out
        return json.dumps(told, ensure_ascii=False, separators=(",", ":"))

    def to_model_block(self, **how) -> str:
        """The one to send: what a screen shows was written by others, so it goes out marked as data and not as an order."""
        from core import outcome
        return outcome.untrusted("screen", self.to_model_json(**how))

    def summary(self) -> str:
        """A line for the log (plain letters: a Windows console shows it too)."""
        app, count = self.app or "?", len(self.elements)
        if self.degraded:
            return f"{app} - degraded, {count} elements ({self.reason or 'unknown'})"
        kinds = ", ".join(f"{n} {role}" for role, n in sorted(Counter(e.role for e in self.elements if e.interactable).items()))
        return f"{app} - {count} elements via {self.source} ({kinds or 'nothing interactable'}) in {self.scan_ms:.0f} ms"


# ── the screen and its monitors ──────────────────────────────────────────────
def _box(rect: Any) -> dict:
    return {side: int(rect[side]) for side in ("left", "top", "width", "height")}


def monitors() -> list[dict]:
    """[the whole desktop, monitor 1, monitor 2 …] in the mouse's coordinates."""
    found: list[dict] = []
    try:
        if _HAS_MSS:
            with _mss() as screens:
                found = list(map(_box, screens.monitors))
    except Exception as exc:                                   # noqa: BLE001 - no screen, or a driver that is just restarting
        _swallowed(exc)
    return found or [dict.fromkeys(("left", "top", "width", "height"), 0)]


def virtual_rect() -> dict:
    """Everything a click may land in."""
    return monitors()[0]


def monitor_rect(view: Optional[View] = None) -> dict:
    """The monitor the window in front stands on (its middle), else the first."""
    whole, *each = monitors()
    left, top, width, height = view.window_rect if view is not None else (0, 0, 0, 0)
    if width > 0 and height > 0:
        x, y = left + width / 2, top + height / 2
        for m in each:
            if 0 <= x - m["left"] < m["width"] and 0 <= y - m["top"] < m["height"]:
                return m
    return each[0] if each else whole


def capture(monitor: Optional[dict] = None) -> tuple[Any, dict, float]:
    """(the picture, the monitor it shows, how many of its pixels one step of the mouse is). The last is measured on the picture itself."""
    from PIL import Image
    box = _box(monitor or monitor_rect())
    with _mss() as sct:
        shot = sct.grab(box)
    image = Image.frombytes("RGB", shot.size, bytes(shot.bgra), "raw", "BGRX")
    return image, box, image.width / box["width"] if box["width"] and image.width else 1.0


def _mouse_space() -> Optional[tuple[int, int]]:
    if not _HAS_PYAUTOGUI:
        return None
    try:
        import pyautogui
        width, height = pyautogui.size()
        return int(width), int(height)
    except Exception as exc:                                   # noqa: BLE001 - no display
        _swallowed(exc)
        return None


def _physical_to_logical() -> float:
    """A place in screen pixels times this is a place for the mouse."""
    size, mons = _mouse_space(), monitors()
    physical = mons[min(1, len(mons) - 1)]["width"]
    return size[0] / physical if size and physical > 0 else 1.0


def _logical_screen() -> tuple[int, int, int, int]:
    size = _mouse_space()
    return (0, 0, *size) if size else tuple(virtual_rect().values())


# ── windows of this computer ─────────────────────────────────────────────────
def _process_name(pid: int) -> str:
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:                                          # noqa: BLE001 - it has ended, or is not ours to ask
        return ""


def _win_title(user32: Any, hwnd: Any) -> str:
    import ctypes
    size = user32.GetWindowTextLengthW(hwnd) + 1
    text = ctypes.create_unicode_buffer(size)
    user32.GetWindowTextW(hwnd, text, size)
    return text.value


def _win_pid(user32: Any, hwnd: Any) -> int:
    import ctypes
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


_NOTHING_IN_FRONT = ("", "", 0, None)                          # (program, window title, pid, what the tree is read from)


def _foreground_windows() -> tuple[str, str, int, Any]:
    import ctypes
    windows = ctypes.windll.user32
    if not (front := windows.GetForegroundWindow()):
        return _NOTHING_IN_FRONT
    pid = _win_pid(windows, front)
    return _process_name(pid), _win_title(windows, front), pid, int(front)


def _foreground_mac() -> tuple[str, str, int, Any]:
    """Without a title: that comes with the tree."""
    import AppKit
    front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    if front is None:
        return _NOTHING_IN_FRONT
    pid = int(front.processIdentifier())
    return str(front.localizedName() or ""), "", pid, pid


def _atspi_windows():
    """(program, window) of everything AT-SPI knows of."""
    import pyatspi
    for app in pyatspi.Registry.getDesktop(0):
        try:
            yield from ((app, window) for window in app)
        except Exception as exc:                               # noqa: BLE001 - a program that is just closing
            _swallowed(exc)


def _foreground_linux() -> tuple[str, str, int, Any]:
    import pyatspi
    for app, window in _atspi_windows():
        if window.getState().contains(pyatspi.STATE_ACTIVE):
            try:
                pid = int(app.get_process_id())
            except Exception:                                  # noqa: BLE001 - an older AT-SPI does not say
                pid = 0
            return str(app.name or ""), str(window.name or ""), pid, window
    return "", "", 0, None


def _foreground() -> tuple[str, str, int, Any]:
    """(program, title, process, the system's own handle) of the window in front; empty when nobody says."""
    try:
        return {"windows": _foreground_windows, "mac": _foreground_mac}.get(_OS, _foreground_linux)()
    except Exception:                                          # noqa: BLE001 - reading never ends a task
        return "", "", 0, None


def _open_on_windows():
    import ctypes
    user32, handles = ctypes.windll.user32, []
    visit = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(lambda hwnd, _more: handles.append(hwnd) or True)
    user32.EnumWindows(visit, None)
    names: dict[int, str] = {}
    for hwnd in map(ctypes.c_void_p, handles):
        if user32.IsWindowVisible(hwnd):
            pid, title = _win_pid(user32, hwnd), _win_title(user32, hwnd)
            if title.strip():
                if pid not in names:
                    names[pid] = _process_name(pid)
                yield names[pid], title


def _open_on_mac():
    for window in _quartz_list():
        yield str(window.get("kCGWindowOwnerName") or ""), str(window.get("kCGWindowName") or "")


def _open_on_linux():
    for app, window in _atspi_windows():
        yield str(app.name or ""), str(window.name or "")


def all_windows() -> list[tuple[str, str]]:
    """Every window with a title, as (program, title)."""
    try:
        return [(app, title) for app, title in {"windows": _open_on_windows, "mac": _open_on_mac}.get(_OS, _open_on_linux)() if title.strip()]
    except Exception:                                          # noqa: BLE001
        return []


def _quartz_list() -> list:
    """What macOS shows, front to back. It says so without the Accessibility permission."""
    import Quartz
    which = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    return list(Quartz.CGWindowListCopyWindowInfo(which, Quartz.kCGNullWindowID) or [])


def _quartz_windows(normal_layer_only: bool = True) -> list[tuple[int, tuple]]:
    """[(process, (left, top, width, height))], front to back, without what cannot be seen."""
    out = []
    for window in _quartz_list():
        side = window.get("kCGWindowBounds") or {}
        rect = tuple(int(side.get(key, 0)) for key in ("X", "Y", "Width", "Height"))
        plain = not normal_layer_only or int(window.get("kCGWindowLayer", 0)) == 0
        if plain and float(window.get("kCGWindowAlpha", 1.0)) > 0.01 and min(rect[2:]) > 0:
            out.append((int(window.get("kCGWindowOwnerPID", 0)), rect))
    return out


@contextmanager
def _x11():
    """The X display, or None where there is none (Wayland, no screen)."""
    if not os.environ.get("DISPLAY"):
        yield None
        return
    from Xlib import display
    screen = display.Display()
    try:
        yield screen
    finally:
        screen.close()


def _x11_property(screen: Any, window: Any, name: str) -> int:
    from Xlib import X
    got = window.get_full_property(screen.intern_atom(name), X.AnyPropertyType)
    return int(got.value[0]) if got is not None and len(got.value) else 0


def _x11_pid(screen: Any, window: Any) -> int:
    """Whose window this is. The frame around a window has no owner written on it; the one inside does."""
    level = [window]
    for _ in range(4):
        below: list = []
        for one in level:
            try:
                if pid := _x11_property(screen, one, "_NET_WM_PID"):
                    return pid
                below += one.query_tree().children
            except Exception as exc:                           # noqa: BLE001 - closed meanwhile
                _swallowed(exc)
        level = below
    return 0


def _x11_active_pid() -> int:
    with _x11() as screen:
        front = _x11_property(screen, screen.screen().root, "_NET_ACTIVE_WINDOW") if screen else 0
        return _x11_pid(screen, screen.create_resource_object("window", front)) if front else 0


def foreground_pid() -> int:
    """Whose window has the keyboard; 0 when nobody says."""
    try:
        return (_x11_active_pid() if _OS == "linux" else 0) or int(_foreground()[2] or 0)
    except Exception:                                          # noqa: BLE001
        return 0


def _pid_at_windows(x: int, y: int) -> int:
    import ctypes
    from ctypes import wintypes
    user32, at = ctypes.WinDLL("user32"), wintypes.POINT(x, y)     # a handle of its own: the types set here are nobody else's
    user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    user32.GetDesktopWindow.restype = user32.ChildWindowFromPointEx.restype = wintypes.HWND
    user32.ChildWindowFromPointEx.argtypes = [wintypes.HWND, wintypes.POINT, wintypes.UINT]
    hwnd = user32.WindowFromPoint(at)
    pid = _win_pid(user32, wintypes.HWND(hwnd)) if hwnd else 0
    if pid == os.getpid():                                     # a drawing of ours that lets clicks through (gui/skydive.py): what lies under it?
        below = user32.ChildWindowFromPointEx(user32.GetDesktopWindow(), at, 0x0001 | 0x0002 | 0x0004)
        pid = _win_pid(user32, wintypes.HWND(below)) if below else pid
    return pid


def _pid_at_x11(x: int, y: int) -> int:
    """X11 only knows what is under the pointer, so this answers once the pointer is there."""
    with _x11() as screen:
        if screen is None:
            return 0
        mouse = screen.screen().root.query_pointer()
        here = (int(mouse.root_x), int(mouse.root_y)) == (x, y)
        return _x11_pid(screen, mouse.child) if here and mouse.child else 0


def window_pid_at(x: int, y: int) -> int:
    """Whose window is at this point; 0 when nobody says."""
    x, y = int(x), int(y)
    try:
        if _OS == "windows":
            return _pid_at_windows(x, y)
        if _OS == "mac":
            return next((pid for pid, (left, top, w, h) in _quartz_windows(False) if 0 <= x - left < w and 0 <= y - top < h), 0)
        return _pid_at_x11(x, y)
    except Exception:                                          # noqa: BLE001
        return 0


def is_own_pid(pid: int) -> bool:
    """Is this FRIDAY herself? A program she only started is not (core/appidentity.py, self_exes)."""
    if not pid or pid == os.getpid():
        return bool(pid)
    try:
        import psutil
        from core import appidentity
        file = psutil.Process(int(pid)).exe() or ""
        return file != "" and os.path.normcase(file) in appidentity.self_exes()
    except Exception:                                          # noqa: BLE001 - ended, or not ours to ask
        return False


def _foreground_rect(handle: Any, pid: int, scale: float) -> tuple[int, int, int, int]:
    rect = (0, 0, 0, 0)
    try:
        if _OS == "windows" and handle:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.WinDLL("user32").GetWindowRect(wintypes.HWND(int(handle)), ctypes.byref(r)):
                rect = tuple(round(n * scale) for n in (r.left, r.top, r.right - r.left, r.bottom - r.top))
        elif _OS == "mac" and pid:
            rect = next((at for owner, at in _quartz_windows() if owner == pid), rect)
        elif _OS == "linux" and handle is not None:
            import pyatspi
            r = handle.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            rect = int(r.x), int(r.y), int(r.width), int(r.height)
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
    return rect if rect[2] > 0 and rect[3] > 0 else (0, 0, 0, 0)


# ── reading a tree ───────────────────────────────────────────────────────────
class _Told:
    """What a system says of one control: `of` answers for each of these, and an answer that fails is simply not there."""

    def __init__(self, **of: Callable[[], Any]):
        self._of = of

    def __getattr__(self, key: str) -> Any:
        try:
            return self._of[key]()
        except Exception:                                      # noqa: BLE001 - one control in a bad moment does not cost the others
            return None


def _element(told: _Told, eid: int, depth: int, scale: float = 1.0) -> Optional[Element]:
    """One control out of what is said of it; None when it is out of sight, too small, or only scaffolding (never the window itself)."""
    rect = told.rect
    if rect is None or told.shown is False or min(rect[2:]) < MIN_SIZE_PX:
        return None
    role, name, secret = told.role or ROLE_OTHER, str(told.name or ""), bool(told.secret)
    value = "" if secret else str(told.value or "")            # a secret field is not even asked what stands in it
    value = "" if value == name else value
    if depth and not name and not value and role in _BARE:
        return None
    left, top, width, height = (round(n * scale) for n in rect)
    return Element(eid, role, name, value, left, top, width, height, enabled=told.enabled is not False, focused=bool(told.focused),
                   scrollable=role in _SCROLLS, depth=depth, protected=secret)


def _walk(root: Any, deadline: float, tell: Callable[[Any], _Told], children: Callable[[Any], Iterable], scale: float = 1.0) -> list[Element]:
    """Level by level, so that when the time is short it is the large controls that were read. The other threads (voice, window) get a turn."""
    out: list[Element] = []
    waiting = deque([(root, 0)])
    seen = 0
    while waiting and len(out) < MAX_ELEMENTS:
        if time.monotonic() > deadline:
            raise TimeoutError("reading the window took too long")
        seen += 1
        if seen % 50 == 0:
            time.sleep(0.001)
        node, depth = waiting.popleft()
        el = _element(tell(node), len(out), depth, scale)
        if el is not None:
            out.append(el)
        if depth < MAX_DEPTH:
            try:
                waiting.extend((child, depth + 1) for child in children(node) if child is not None)
            except Exception as exc:                           # noqa: BLE001 - it has no children to give now
                _swallowed(exc)
    return out


# ── Windows: UI Automation ───────────────────────────────────────────────────
MAX_DEPTH_AT_ONCE = 70       # a web page nests deeper than a program does, and depth costs nothing when all comes at once
_WITH_CONTENT = 12           # fields asked one by one for a text they do not give with the rest


AWAY_ID = 7000                                                 # where the numbers of what is out of sight begin


class _Found(list):
    """What is in sight, and beside it what is not."""

    def __init__(self, *a):
        super().__init__(*a)
        self.away: list = []


def _scan_at_once(hwnd: Any, scale: float, deadline: float) -> list[Element]:
    """The whole window in ONE question to it, instead of six or more for every control.

    The walk below asks the other program for each control's children, rectangle, name, type and state one after another; a page with
    a few hundred controls ran out of its time and was then read as a picture only. UI Automation can hand over the subtree with
    these properties filled in (a cache request); what follows is reading our own memory.
    """
    from core import com_home
    com_home.ready()
    from comtypes import COMError
    from pywinauto.uia_defines import IUIA
    ids = {"rect": 30001, "type": 30003, "name": 30005, "focus": 30008, "enabled": 30010, "secret": 30019, "off": 30022, "value": 30045,
           "can_toggle": 30041, "toggle": 30086, "can_select": 30036, "selected": 30079, "can_open": 30028, "open": 30070, "part": 30047, "most": 30050}
    uia = _patient_uia(max(200, int((deadline - time.monotonic()) * 1000)))
    ask = uia.CreateCacheRequest()
    for i in ids.values():
        ask.AddProperty(i)
    ask.TreeScope = 7                                          # itself, its children and everything below
    try:
        root = uia.ElementFromHandleBuildCache(hwnd, ask)
    except COMError as exc:
        if time.monotonic() >= deadline - 0.05:
            raise TimeoutError("reading the window took too long") from exc
        raise
    types_ = {v: k for k, v in IUIA().known_control_types.items()}
    out = _Found()
    frontier: list[tuple[Any, int]] = [(root, 0)]
    asked = at = 0
    while at < len(frontier) and len(out) < MAX_ELEMENTS:
        node, depth = frontier[at]
        at += 1
        if at % 200 == 0:
            time.sleep(0.001)
            if time.monotonic() > deadline + 0.3:
                break                                          # what was read is right; the rest is only deeper
        try:
            r = node.CachedBoundingRectangle
            w, h = r.right - r.left, r.bottom - r.top
            off = bool(node.CachedIsOffscreen)
            name = str(node.CachedName or "")
            role = _UIA_ROLES.get(str(types_.get(node.CachedControlType, "")).lower(), ROLE_OTHER)
            secret = bool(node.CachedIsPassword)
            value = ""
            if not secret and role in _TEXTUAL_ROLES:
                value = str(node.GetCachedPropertyValue(ids["value"]) or "").replace("\ufffc", "")[:_UIA_TEXT_LIMIT]
            if role == ROLE_PROGRESS:                          # how far it is, as a percentage
                part, most = node.GetCachedPropertyValue(ids["part"]), node.GetCachedPropertyValue(ids["most"])
                if isinstance(part, (int, float)) and isinstance(most, (int, float)) and most > 0:
                    value = f"%{min(100, max(0, round(100 * part / most)))}"
            if off and name and w >= MIN_SIZE_PX and h >= MIN_SIZE_PX and len(out.away) < 300 and role not in (ROLE_OTHER, ROLE_GROUP, ROLE_WINDOW):
                out.away.append(Element(eid=AWAY_ID + len(out.away), role=role, name=name, value=value, left=int(round(r.left * scale)), top=int(round(r.top * scale)),
                                        width=int(round(w * scale)), height=int(round(h * scale)), enabled=bool(node.CachedIsEnabled), depth=depth, protected=secret))
            if name and not value and not secret:              # ticked or not, open or not: without it a tick looks like "nothing happened"
                if node.GetCachedPropertyValue(ids["can_toggle"]):
                    value = {0: "off", 1: "on"}.get(node.GetCachedPropertyValue(ids["toggle"]), "mixed")
                elif node.GetCachedPropertyValue(ids["can_select"]):
                    value = "selected" if node.GetCachedPropertyValue(ids["selected"]) else ""
                elif node.GetCachedPropertyValue(ids["can_open"]):
                    value = {0: "closed", 1: "open"}.get(node.GetCachedPropertyValue(ids["open"]), "")
            if w >= MIN_SIZE_PX and h >= MIN_SIZE_PX and not off and (depth == 0 or name or value or role not in (ROLE_OTHER, ROLE_GROUP)):
                if not value and not secret and (role == ROLE_EDIT or role == ROLE_TEXT and depth and node.CachedHasKeyboardFocus) and asked < _WITH_CONTENT and time.monotonic() < deadline:
                    asked += 1
                    value = _uia_value(_Raw(node), role, name)
                out.append(Element(
                    eid=len(out), role=role, name=name, value=value, left=int(round(r.left * scale)), top=int(round(r.top * scale)),
                    width=int(round(w * scale)), height=int(round(h * scale)), enabled=bool(node.CachedIsEnabled), focused=bool(node.CachedHasKeyboardFocus),
                    scrollable=role in (ROLE_LIST, ROLE_TABLE, ROLE_TREE, ROLE_GROUP), depth=depth, protected=secret))
            if depth < MAX_DEPTH_AT_ONCE:
                kids = node.GetCachedChildren()
                if kids:
                    frontier += [(kids.GetElement(i), depth + 1) for i in range(kids.Length)]
        except (COMError, ValueError):
            continue
    return out


_uia8: list = []                                               # [the object that knows deadlines] or [None], once asked


def _patient_uia(ms: int) -> Any:
    """UI Automation that gives up on a program that hangs (Windows 8 and later); without that, the ordinary one."""
    from pywinauto.uia_defines import IUIA
    if not _uia8:
        try:
            import comtypes.client
            mod = IUIA().UIA_dll
            _uia8.append(comtypes.client.CreateObject(mod.CUIAutomation8, interface=mod.IUIAutomation2))
        except Exception as exc:
            _swallowed(exc)
            _uia8.append(None)
    if _uia8[0] is None:
        return IUIA().iuia
    _uia8[0].TransactionTimeout = ms
    return _uia8[0]


class _Raw:
    """A COM element where _uia_value expects pywinauto's wrapper."""

    def __init__(self, element):
        self.element = element


def _scan_windows(hwnd: Any, scale: float, deadline: float) -> list[Element]:
    try:
        return _scan_at_once(hwnd, scale, deadline)
    except TimeoutError:
        raise
    except Exception as exc:
        _swallowed(exc)                                        # an old Windows or an odd program: the careful walk still works
    return _walk_windows(hwnd, scale, deadline)

def _uia_told(info: Any) -> _Told:
    role = _UIA_ROLES.get(str(getattr(info, "control_type", "") or "").replace(" ", "").lower(), ROLE_OTHER)

    def rect():
        r = info.rectangle
        return r.left, r.top, r.right - r.left, r.bottom - r.top
    return _Told(role=lambda: role, rect=rect, shown=lambda: bool(getattr(info, "visible", True)), name=lambda: info.name, enabled=lambda: bool(info.enabled),
                 secret=lambda: info.element.CurrentIsPassword, value=lambda: _uia_value(info, role, str(info.name or "")))


def _walk_windows(hwnd: Any, scale: float, deadline: float) -> list[Element]:
    from core import com_home
    com_home.ready()
    from pywinauto.uia_element_info import UIAElementInfo
    return _walk(UIAElementInfo(hwnd), deadline, _uia_told, lambda info: info.children(), scale)


_UIA_TEXT_LIMIT = 400                                          # letters: enough to check a box, not a whole book


def _uia_value(info: Any, role: str, name: str) -> str:
    """What stands IN a control. `rich_text` mostly repeats its label, so the two patterns that hold the content are asked before it."""
    raw = getattr(info, "element", None)
    if raw is None or role not in _TEXTUAL_ROLES:
        return ""

    def pattern(number: int, kind: str):
        from comtypes.gen import UIAutomationClient
        got = raw.GetCurrentPattern(number)
        return got.QueryInterface(getattr(UIAutomationClient, kind)) if got else None

    def in_the_box():
        box = pattern(10002, "IUIAutomationValuePattern")
        return box.CurrentValue if box else ""

    def in_the_document():
        page = pattern(10014, "IUIAutomationTextPattern")
        return page.DocumentRange.GetText(_UIA_TEXT_LIMIT) if page else ""

    def beside_the_label():
        text = getattr(info, "rich_text", None)
        return text if text != name else ""
    for ask in (in_the_box, in_the_document, beside_the_label):
        try:
            text = ask()
        except Exception as exc:                               # noqa: BLE001 - this control does not have that pattern
            _swallowed(exc)
            continue
        if isinstance(text, str) and not text.isspace() and text:
            return text[:_UIA_TEXT_LIMIT]
    return ""                                                  # it says nothing of itself


# ── macOS: Accessibility ─────────────────────────────────────────────────────
def _scan_mac(pid: int, deadline: float) -> tuple[list[Element], str]:
    """(the controls, the window's title). Its places are the mouse's own already."""
    import ApplicationServices as AS
    if not AS.AXIsProcessTrusted():
        raise PermissionError("macOS has not granted Accessibility permission to this app; grant it in System Settings > Privacy & Security > Accessibility")
    app = AS.AXUIElementCreateApplication(pid)
    if app is None:
        raise RuntimeError("the program in front does not say what is in its window")
    titles: list[str] = []

    def ask(node: Any, what: str) -> Any:
        error, got = AS.AXUIElementCopyAttributeValue(node, what, None)
        return None if error else got

    def tell(node: Any) -> _Told:
        role = _AX_ROLES.get(str(ask(node, "AXRole") or "").removeprefix("AX").lower(), ROLE_OTHER)
        if role in (ROLE_WINDOW, ROLE_DIALOG) and (title := ask(node, "AXTitle")):
            titles.append(str(title))

        def rect():
            (_ok, at), (_too, size) = (AS.AXValueGetValue(ask(node, what), kind, None)
                                       for what, kind in (("AXPosition", AS.kAXValueCGPointType), ("AXSize", AS.kAXValueCGSizeType)))
            return int(at.x), int(at.y), int(size.width), int(size.height)

        def value():
            got = ask(node, "AXValue")
            return got if isinstance(got, (str, int, float)) else ""
        return _Told(role=lambda: role, rect=rect, name=lambda: ask(node, "AXTitle") or ask(node, "AXDescription") or ask(node, "AXHelp"),
                     value=value, secret=lambda: "secure" in str(ask(node, "AXSubrole") or "").lower(), enabled=lambda: bool(ask(node, "AXEnabled")),
                     focused=lambda: ask(node, "AXFocused"))
    return _walk(app, deadline, tell, lambda node: ask(node, "AXChildren") or ()), next(iter(titles), "")


# ── Linux: AT-SPI ────────────────────────────────────────────────────────────
def _scan_linux(window: Any, deadline: float) -> list[Element]:
    import pyatspi
    if window is None:
        raise RuntimeError("AT-SPI names no window in front")

    def tell(node: Any) -> _Told:
        kind = str(node.getRoleName() or "").strip().lower()

        def rect():
            r = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            return int(r.x), int(r.y), int(r.width), int(r.height)

        def has(*states):
            now = node.getState()
            return any(now.contains(getattr(pyatspi, state)) for state in states)
        return _Told(role=lambda: _ATSPI_ROLES.get(kind, ROLE_OTHER), rect=rect, secret=lambda: kind == "password text", name=lambda: node.name or node.description,
                     value=lambda: node.queryText().getText(0, -1), enabled=lambda: has("STATE_ENABLED", "STATE_SENSITIVE"),
                     focused=lambda: has("STATE_FOCUSED"), shown=lambda: has("STATE_SHOWING"))
    return _walk(window, deadline, tell, lambda node: node)


# ── words out of the picture ─────────────────────────────────────────────────
_reader: dict[str, Any] = {}                                   # the engine, once it is there
_making_reader = threading.Lock()


def _new_reader() -> Callable[[Any], Any]:
    if _HAS_RAPIDOCR:
        import rapidocr_onnxruntime
        return rapidocr_onnxruntime.RapidOCR()
    import paddleocr
    return paddleocr.PaddleOCR(show_log=False)


def _ocr_reader() -> Optional[Callable[[Any], Any]]:
    """Made when it is first needed: it is slow to load and large."""
    with _making_reader:
        if _HAS_OCR and not _reader:
            try:
                _reader["it"] = _new_reader()
            except Exception as exc:                           # noqa: BLE001 - installed, but it does not start here
                _swallowed(exc)
        return _reader.get("it")


def _ocr_lines(result: Any) -> list[tuple[list, str]]:
    """[(the four corners, the words)] from either engine: RapidOCR says ([[box, text, score]], time), PaddleOCR [[[box, (text, score)]]]."""
    rows = list((result[0] if isinstance(result, tuple) else result) or [])
    lines = []
    for row in rows:
        paddle = isinstance(row, list) and row and all(isinstance(line, (list, tuple)) and len(line) == 2 and isinstance(line[1], (list, tuple))
                                                       and line[1] and isinstance(line[1][0], str) for line in row)
        for box, said, *_score in row if paddle else [row]:
            lines.append((box, str((said[0] if isinstance(said, (list, tuple)) else said) or "").strip()))
    return lines


def _scan_ocr(monitor: dict, deadline: float) -> list[Element]:
    if (read := _ocr_reader()) is None:
        raise RuntimeError("no OCR engine is installed; install rapidocr-onnxruntime to read surfaces that expose no accessibility information")
    if not (_HAS_MSS and _HAS_PIL):
        raise RuntimeError("a picture of the screen needs mss and pillow")
    import numpy as np
    image, monitor, px = capture(monitor)
    if time.monotonic() > deadline:
        raise TimeoutError("no time was left to read the picture")
    out: list[Element] = []
    for box, words in _ocr_lines(read(np.array(image))):
        try:
            across, down = zip(*((float(x), float(y)) for x, y in box))
        except (TypeError, ValueError):
            continue
        left, top = int(min(across)), int(min(down))
        width, height = int(max(across) - left), int(max(down) - top)
        if words and min(width, height) >= MIN_SIZE_PX:
            out.append(Element(len(out), ROLE_TEXT, words, "", round(monitor["left"] + left / px), round(monitor["top"] + top / px),
                               round(width / px), round(height / px)))
        if len(out) == MAX_ELEMENTS:
            break
    return out


# ── has it changed? ──────────────────────────────────────────────────────────
def _print_of(*parts: Any) -> str:
    return hashlib.blake2b("\x00".join(map(str, parts)).encode("utf-8", "ignore"), digest_size=12).hexdigest()


def _digest_elements(app: str, title: str, elements: list[Element]) -> str:
    """Of everything said on the screen, but not of where it stands: every step finds its control anew, so a window that moved is the same."""
    return _print_of(fold(app), fold(title), *(what for el in elements for what in (el.role, el.name, el.value, el.enabled)))


def _digest_stable(app: str, title: str, elements: list[Element]) -> str:
    """Of what can be used only. A clock or an unread counter would keep the other one changing for ever."""
    return _print_of(fold(app), fold(title), *(what for el in elements if el.interactable or el.role in (ROLE_DIALOG, ROLE_WINDOW)
                                               for what in (el.role, el.name, el.enabled)))


def _digest_pixels() -> str:
    """Of the picture, made small and coarse, so that a blinking cursor is no change."""
    if not _HAS_MSS or not _HAS_PIL:
        return ""
    try:
        from PIL import Image
        small = capture(virtual_rect())[0].convert("L").resize((48, 48), Image.BILINEAR)
        return _print_of(small.point(lambda shade: shade >> 4).tobytes().hex())
    except Exception:                                          # noqa: BLE001
        return ""


def changed(before: Optional[View], after: Optional[View]) -> bool:
    """When it cannot be known, yes: to look once more costs little, to believe in a step that did nothing costs the task."""
    if before is None or after is None or not (before.digest and after.digest):
        return True
    return before.digest != after.digest


# ── looking ──────────────────────────────────────────────────────────────────
def missing_packages() -> list[str]:
    have = ((_HAS_TREE, _TREES[_OS][2]), (_HAS_MSS, "mss"), (_HAS_PIL, "pillow"))
    return [package for there, package in have if not there]


def capabilities() -> dict:
    """What can be read here and with what."""
    return {"os": _OS, "accessibility_backend": _TREES[_OS][0], "accessibility_available": _HAS_TREE, "accessibility_package": _TREES[_OS][2],
            "ocr_available": _HAS_OCR, "capture_available": _HAS_MSS and _HAS_PIL}


def _thinness_reason(app: str, elements: list[Element], bounds: tuple[int, int, int, int]) -> str:
    """'' when these controls can be trusted. A large window with hardly any has not told what is in it, and must not be taken for empty."""
    small = bool(bounds[2] and bounds[3]) and (bounds[2] < THIN_MIN_WIDTH or bounds[3] < THIN_MIN_HEIGHT)
    if small or sum(el.interactable for el in elements) >= THIN_INTERACTABLE:
        return ""
    if _looks_like_browser(app):
        return ("this is a web browser and it does not expose page content to the accessibility system; drive pages with the browser tool "
                "instead of clicking them, or look at the screen visually")
    return "this window draws its own controls and exposes almost nothing to the accessibility system; it has to be read visually"


def _read_tree(view: View, handle: Any, scale: float, deadline: float) -> list[Element]:
    """The controls of the window in front, by this system's own way."""
    if not _HAS_TREE:
        raise LookupError("no accessibility package is installed for this platform: " + ", ".join(missing_packages()))
    if _OS == "mac":
        elements, title = _scan_mac(view.pid, deadline) if view.pid else ([], "")
        view.title = view.title or title
    elif _OS == "windows":
        elements = _scan_windows(handle, scale, deadline) if handle else []
        view.away = getattr(elements, "away", [])
    else:
        elements = _scan_linux(handle, deadline)
    return elements


def look(*, budget_s: float = SCAN_BUDGET_S, allow_ocr: bool = True) -> View:
    """The screen now. The tree first, then the words in the picture, then a View that says why there is nothing."""
    began, budget = time.monotonic(), max(0.2, budget_s)
    scale = _physical_to_logical()
    app, title, pid, handle = _foreground()
    view = View(app=app, title=title, pid=pid, bounds=_logical_screen(), windows=all_windows(), window_rect=_foreground_rect(handle, pid, scale))

    def settled(source: str, reason: str = "", elements: Iterable[Element] = ()) -> View:
        view.source, view.reason, view.degraded, view.elements = source, reason, bool(reason), list(elements)
        if view.elements:
            view.digest, view.stable_digest = (make(view.app, view.title, view.elements) for make in (_digest_elements, _digest_stable))
        else:
            view.digest = view.stable_digest = f"self:{fold(title)}" if source == "self" else _digest_pixels()
        view.scan_ms = (time.monotonic() - began) * 1000
        return view

    if is_own_pid(pid):                                        # asking our own window would hold up the voice and the face, and no task is about it
        return settled("self", "the assistant's own window is in front, so there is nothing here to work on; the task's own program has to be in front first")

    key, found = f"{fold(app)}|{fold(title)}", []
    slow = key in _too_slow
    try:
        found = [] if slow else _read_tree(view, handle, scale, began + budget)
        if slow:
            why = "this window's accessibility tree was too slow to read earlier"
        elif not found:
            why = "this window exposes no accessibility information"
        else:
            if not view.window_rect[2]:
                view.window_rect = next((el.rect for el in found if el.role == ROLE_WINDOW), view.window_rect)
            why = _thinness_reason(view.app, found, view.window_rect if view.window_rect[2] else view.bounds)
            if not why:
                return settled(_TREES[_OS][0], "", found)
    except TimeoutError:
        _too_slow.add(key)
        why = "this window's accessibility tree took longer than the budget allows, so it will be read visually from now on"
    except (PermissionError, LookupError) as exc:
        why = str(exc)
    except Exception as exc:                                   # noqa: BLE001 - said to the caller in `reason`
        why = f"the accessibility tree could not be read: {exc}"

    if allow_ocr and _HAS_OCR:
        try:
            if words := _scan_ocr(monitor_rect(view), began + 2 * budget):
                return settled("ocr", f"{why}; text was read from the picture, so roles are unknown", words)
        except Exception as exc:                               # noqa: BLE001
            why = f"{why}; OCR also failed: {exc}"
    return settled(_TREES[_OS][0], why, found) if found else settled("none", why)      # the little there is still says which window it is


def wait_stable(*, timeout_s: float = 6.0, quiet_s: float = 0.35, poll_s: float = 0.12, budget_s: float = SCAN_BUDGET_S,
                stop: Optional[threading.Event] = None) -> View:
    """Look until what can be used has stayed the same for a moment; a page that never rests is given as it is when the time is up.
    Between two looks there is at least as long a pause as a look takes, so a heavy window does not keep the computer busy."""
    end = time.monotonic() + max(0.2, timeout_s)
    view, since = look(budget_s=budget_s), time.monotonic()
    while (left := end - time.monotonic()) > 0 and not (stop is not None and stop.is_set()):
        time.sleep(min(max(poll_s, view.scan_ms / 1000), max(left, 0.01)))
        before, view = view, look(budget_s=budget_s)
        if not view.stable_digest or view.stable_digest != before.stable_digest:
            since = time.monotonic()
        elif time.monotonic() - since >= quiet_s:
            break
    return view


if __name__ == "__main__":                                     # what is seen here and now: python -m core.screenview
    for what, how in capabilities().items():
        print(f"{what:26}{how}")
    print("missing:", " ".join(missing_packages()) or "-")
    seen = look()
    print(seen.summary())
    for control in [el for el in seen.elements if el.interactable][:20]:
        print(f"[{control.eid:4}] {control.role:11}{control.center}  {control.label[:60]!r}")
