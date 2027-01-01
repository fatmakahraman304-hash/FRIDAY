"""Mouse, keyboard and clipboard one step at a time, a window to the front, a program closed, a place on the screen found by a picture.

Whatever presses or writes goes to a window the owner has seen on the question and said yes to; if that window has changed since, nothing is
pressed. Whole tasks on the screen are Skydive's and core/screen_agent.py's.
"""
from __future__ import annotations

import copy
import io
import json
import random
import re
import secrets
import string
import subprocess
import time
from pathlib import Path
from typing import Optional

from config import get_os as _get_os
from core import appidentity, outcome
from core.lazyimport import LazyModule, installed
from core.swallowed import note as _swallowed

_PYAUTOGUI, _PYPERCLIP = installed("pyautogui"), installed("pyperclip")


def _set_up(module) -> None:
    module.FAILSAFE, module.PAUSE = True, 0.05


pyautogui = LazyModule("pyautogui", _set_up)
pyperclip = LazyModule("pyperclip")


def _require_pyautogui() -> None:
    if not _PYAUTOGUI:
        raise RuntimeError("pyautogui is missing: pip install pyautogui")


def _require_pyperclip() -> bool:
    return _PYPERCLIP


def _short(text: str) -> str:
    return text[:60] + "…" * (len(text) > 60)


def _with_ctrl(key: str) -> None:
    pyautogui.hotkey("command" if _get_os() == "mac" else "ctrl", key)


# ── writing ──────────────────────────────────────────────────────────────────
def _typeable(text: str) -> bool:
    """pyautogui has only the keys of an American keyboard and leaves out the rest without a word: "dünya" became "dnya"."""
    return re.fullmatch(r"[\n\t -~]*", text) is not None


def _paste_text(text: str) -> bool:
    if not _require_pyperclip():
        return False
    pyperclip.copy(text)
    time.sleep(0.1)
    _with_ctrl("v")
    return True


def _write(text: str, by_clipboard: bool, interval: float) -> str:
    if (by_clipboard or not _typeable(text)) and _paste_text(text):
        return f" (clipboard): {_short(text)}"
    pyautogui.typewrite(text, interval=interval)
    return f": {_short(text)}"


def _type(text: str, interval: float = 0.03) -> str:
    """Where the cursor is, letter by letter."""
    _require_pyautogui()
    time.sleep(0.3)                              # the window that was just brought forward gets its keyboard
    return "Typed" + _write(str(text or ""), False, interval)


def _clear_field() -> str:
    _require_pyautogui()
    _with_ctrl("a")
    time.sleep(0.1)
    _press("delete")
    return "Field cleared"


def _smart_type(text: str, clear_first: bool = True) -> str:
    """The field emptied first, and more than a few words through the clipboard."""
    _require_pyautogui()
    text = str(text or "")
    if clear_first and _clear_field():
        time.sleep(0.1)
    return "Smart-typed" + _write(text, len(text) > 20, 0.04)


def _known(keys) -> list[str]:
    """The keys by the names the keyboard library knows; one it does not know is said, never passed over."""
    from core import screenact
    keys = [screenact.normalise_key(key) for key in keys]
    if bad := screenact.unknown_key(keys):
        raise ValueError(f"'{bad}' diye bir tuş yok")
    return keys


def _hotkey(keys) -> str:
    """"ctrl+c", "Ctrl + C", "ctrl,c" and ["ctrl", "c"] are the same."""
    from core.screenact import split_keys
    together = split_keys(keys.lower().replace(",", " ")) if isinstance(keys, str) else [str(key).strip().lower() for key in keys or [] if str(key).strip()]
    if not together:
        return outcome.failed("computer_control", "no keys given for hotkey")
    _require_pyautogui()
    together = _known(together)
    pyautogui.hotkey(*together)
    return f"Hotkey: {'+'.join(together)}"


def _press(key: str) -> str:
    """One key, down and up."""
    _require_pyautogui()
    key = _known([str(key).strip() or key])[0]
    pyautogui.press(key)
    return "Pressed: " + str(key)


# ── mouse ────────────────────────────────────────────────────────────────────
def _click(x=None, y=None, button: str = "left", clicks: int = 1) -> str:
    _require_pyautogui()
    here = x is None or y is None
    pyautogui.click(*([] if here else [x, y]), button=button, clicks=clicks)
    return f"{'Double-clicked' if clicks == 2 else 'Clicked'} {'at current position' if here else (x, y)} [{button}]"


def _move(x: int, y: int) -> str:
    _require_pyautogui()
    pyautogui.moveTo(x, y, duration=0.3)
    return f"Mouse → ({x}, {y})"


def _drag(x1: int, y1: int, x2: int, y2: int) -> str:
    _require_pyautogui()
    pyautogui.moveTo(x1, y1, duration=0.2)
    pyautogui.dragTo(x2, y2, duration=0.5, button="left")
    return f"Dragged ({x1},{y1}) → ({x2},{y2})"


def _scroll(direction: str = "down", amount: int = 3) -> str:
    """`amount` in notches of the wheel; pyautogui counts one as 120 on Windows."""
    _require_pyautogui()
    notches = min(max(abs(int(amount)), 1), 60)
    way = notches * (120 if _get_os() == "windows" else 1) * (1 if direction in ("up", "right") else -1)
    (pyautogui.scroll if direction in ("up", "down") else pyautogui.hscroll)(way)
    return f"Scrolled {direction} ×{notches}"


# ── clipboard and picture ────────────────────────────────────────────────────
def _clipboard_get() -> str:
    """What was copied last."""
    if _require_pyperclip():
        return str(pyperclip.paste() or "")
    _require_pyautogui()
    _with_ctrl("c")
    return "(copied; it cannot be read back without pyperclip)"


def _clipboard_paste(text: str) -> str:
    _require_pyautogui()
    return f"Pasted: {_short(text)}" if _paste_text(text) else "pyperclip not available"


_SAFE_SCREENSHOT_ROOTS = (Path.home(),)


def _safe_screenshot_path(requested: Optional[str]) -> Path:
    """Where it was asked for, as long as that is the user's own; else the desktop."""
    from core import places
    try:
        path = Path(requested).expanduser().resolve() if requested else None
        if path and any(path.is_relative_to(root.resolve()) for root in _SAFE_SCREENSHOT_ROOTS):
            path.parent.mkdir(parents=True, exist_ok=True)
            return path
    except (OSError, ValueError) as exc:
        _swallowed(exc)
    return places.known("desktop") / "friday_screenshot.png"


def _screenshot(save_path: Optional[str] = None) -> str:
    from core import this_pc
    path = _safe_screenshot_path(save_path)
    this_pc.picture().save(str(path))
    return f"Screenshot saved: {path}"


def _screen_find(description: str) -> Optional[tuple[int, int]]:
    """Where a thing described in words stands, by showing the model a picture of the screen."""
    from core import gemini
    if not gemini.api_key():
        print("[ComputerControl] ekranda aramak için API anahtarı yok")
        return None
    try:
        from google.genai import types
        _require_pyautogui()
        width, height = pyautogui.size()
        png = io.BytesIO()
        pyautogui.screenshot().save(png, format="PNG")
        asked = (f"The picture is a computer screen of {width}×{height} pixels. Where is the middle of this: '{description}'? "
                 "Answer with nothing but x,y in pixels, or NOT_FOUND when it is not there.")
        said = gemini.call([types.Part.from_bytes(data=png.getvalue(), mime_type="image/png"), asked], tier=gemini.FAST, timeout_ms=20_000)
        place = re.search(r"(\d+)\s*,\s*(\d+)", (said.text if said else "") or "")
        return (int(place[1]), int(place[2])) if place else None
    except Exception as exc:                                   # noqa: BLE001 - then it was not found
        print(f"[ComputerControl] ekranda aranamadı: {exc}")
        return None


# ── what goes into a form ────────────────────────────────────────────────────
_MADE_UP = {"first": "Deniz Umut Derya Ege Çınar Ada Toprak Güneş Yağmur Bulut Evren Özgür", "last": "Yılmaz Kaya Demir Çelik Şahin Aydın Arslan Doğan Kılıç Koç",
            "street": "Çınar Sokak,Gül Sokak,Atatürk Caddesi,Okul Sokak,Bahçe Sokak", "city": "Ankara,İstanbul,İzmir,Antalya,Bursa"}


def _random_data(data_type: str) -> str:
    """Something made up for a form that is only being tried; the addresses belong to nobody."""
    from core.turkish import fold
    first, last = (random.choice(_MADE_UP[key].split()) for key in ("first", "last"))
    street, city = (random.choice(_MADE_UP[key].split(",")) for key in ("street", "city"))
    kind = data_type.lower().strip()
    if kind == "password":
        signs = "!@#$%"
        letters = [secrets.choice(some) for some in (string.ascii_uppercase, string.ascii_lowercase, string.digits, signs)]
        letters += [secrets.choice(string.ascii_letters + string.digits + signs) for _ in range(10)]
        secrets.SystemRandom().shuffle(letters)
        return "".join(letters)
    made = {"first_name": first, "last_name": last, "name": f"{first} {last}", "city": city, "address": f"{street} No: {random.randint(1, 120)}",
            "username": f"{fold(first)}{random.randint(100, 9999)}", "email": f"{fold(first)}.{fold(last)}{random.randint(10, 999)}@example.com",
            "phone": f"+90 555 {random.randint(100, 999)} {random.randint(10, 99)} {random.randint(10, 99)}", "zip_code": f"{random.randint(1, 81):02d}{random.randint(0, 999):03d}",
            "birthday": f"{random.randint(1, 28):02d}.{random.randint(1, 12):02d}.{random.randint(1980, 2000)}"}
    return made.get(kind) or f"random_{data_type}_{random.randint(1000, 9999)}"


def _user_profile() -> dict:
    """What the memory knows of the user: name, city, address …"""
    try:
        from memory.memory_manager import _entry_value, load_memory
        return {key: _entry_value(entry) for key, entry in (load_memory().get("identity") or {}).items()}
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
        return {}


def _user_data(field: str) -> str:
    return _user_profile().get(field) or outcome.failed("computer_control", "requested user field is not recorded", field=field)


# ── windows and programs ─────────────────────────────────────────────────────
def _focus_window(title: str) -> str:
    """The window with this in its title. The title is only ever a word to compare, never part of a command."""
    system, fine = _get_os(), f"Focused window: {title}"
    if system == "windows":
        from core import this_pc
        came = this_pc.show_window(title, "front")
        why = "no open window has that title" if came is None else "Windows did not bring it to the front"
        return fine if came else outcome.failed("focus_window", why, title=title)
    mac = 'on run argv\ntell application "System Events" to set frontmost of (first process whose name contains (item 1 of argv)) to true\nend run'
    ways = [["osascript", "-e", mac, title]] if system == "mac" else [["wmctrl", "-a", title], ["xdotool", "search", "--name", title, "windowactivate"]]
    why = "no open window has that title"
    for way in ways:
        try:
            if subprocess.run(way, capture_output=True, timeout=5).returncode == 0:
                time.sleep(0.3)
                return fine
        except FileNotFoundError:
            why = f"{way[0]} is not installed"
        except subprocess.TimeoutExpired:
            why = f"{way[0]} did not answer"
    return outcome.failed("focus_window", why, title=title)


def _close_app(app_name: str, confirmed_index=None) -> str:
    """Ask the named program to close, with all its processes, and see whether it did. FRIDAY herself never closes this way, a program that
    wants to save first is left to ask, and of two that fit alike the user says which."""
    name, me = (app_name or "").strip(), "close_app"
    if not name:
        return outcome.failed(me, "no application name was given")
    if not appidentity._PSUTIL:
        return outcome.failed(me, "psutil is not installed, so running applications cannot be found - run: pip install psutil", app=name)
    found = appidentity.running(name)
    if not found:
        if any(match.is_self for match in appidentity.running(name, include_self=True)):
            return outcome.failed(me, "the only thing matching that name is the assistant itself, and it will not close itself - if the user really wants the "
                                  "assistant closed they should close its window themselves", app=name)
        return outcome.failed(me, "no running application matches that name - it may already be closed, or be running under a different name", app=name)

    programs: dict[str, list] = {}                             # twenty processes of one name are one program; the best fit is first
    for match in found:
        programs.setdefault(match.label, []).append(match)
    alike = [label for label, group in programs.items() if group[0].score == found[0].score]
    if len(alike) > 1:
        exactly = [label for label in alike if appidentity.fold(label) == appidentity.fold(name)] if confirmed_index else []
        if len(exactly) != 1:
            return outcome.ask(me, f"more than one application matches '{name}' equally well: {', '.join(alike[:4])} - which one should be closed?",
                               app=name, candidates=len(alike))
        alike = exactly
    label = alike[0]
    if len(programs) > 1:
        print(f"[ComputerControl] close_app: '{name}' -> {label} (uyan ötekiler: {', '.join(other for other in list(programs)[:5] if other != label)})")

    answers = [appidentity.request_close(match) for match in programs[label]]
    left = [why for gone, why in answers if not gone]
    if not left:
        return outcome.done(me, app=name, closed=label, processes=len(answers), verified=True)
    why = next(filter(None, left), "the application did not close")
    if len(left) < len(answers):
        return outcome.unverified(me, f"{len(answers) - len(left)} of {len(answers)} processes closed; the rest are still running - {why}", app=name, closed=label)
    return outcome.failed(me, why, app=name, matched=label)


# ── one step by its name ─────────────────────────────────────────────────────
def _copy(params: dict) -> str:
    text = params.get("text")
    if not text:
        return _clipboard_get()
    from core import this_pc
    this_pc.clipboard_write(text)
    return outcome.done("computer_control", operation="copy", on_clipboard=str(text)[:60])


def _find(params: dict) -> str:
    place = _screen_find(params.get("description", ""))
    return "{},{}".format(*place) if place else "NOT_FOUND"


def _find_and_click(params: dict) -> str:
    what = params.get("description", "")
    place = _screen_find(what)
    if not place:
        return f"Element not found on screen: '{what}'"
    time.sleep(0.2)
    _click(*place)
    return f"Clicked '{what}' at {place}"


def _wait(params: dict) -> str:
    seconds = min(float(params.get("seconds", 1.0)), 30.0)
    time.sleep(seconds)
    return f"Waited {seconds}s"


def _pc(name: str, *args) -> str:
    from core import this_pc
    return getattr(this_pc, name)(*args)


def _numbers(params: dict, *names: str) -> list[int]:
    return [int(params.get(name, 0)) for name in names]


_STEPS = {
    "type": lambda p: _type(p.get("text", "")),
    "smart_type": lambda p: _smart_type(p.get("text", ""), clear_first=p.get("clear_first", True)),
    "click": lambda p: _click(p.get("x"), p.get("y")),
    "double_click": lambda p: _click(p.get("x"), p.get("y"), clicks=2),
    "right_click": lambda p: _click(p.get("x"), p.get("y"), button="right"),
    "move": lambda p: _move(*_numbers(p, "x", "y")),
    "drag": lambda p: _drag(*_numbers(p, "x1", "y1", "x2", "y2")),
    "hotkey": lambda p: _hotkey(p.get("keys", "")),
    "press": lambda p: _press(p.get("key", "enter")),
    "scroll": lambda p: _scroll(p.get("direction", "down"), p.get("amount", 3)),
    "copy": _copy,
    "paste": lambda p: _clipboard_paste(str(p.get("text") or "")),
    "clear_field": lambda p: _clear_field(),
    "screenshot": lambda p: _screenshot(p.get("path")),
    "screen_find": _find,
    "screen_click": _find_and_click,
    "wait": _wait,
    "focus_window": lambda p: _focus_window(p.get("title", "")),
    "close_app": lambda p: _close_app(p.get("app_name") or p.get("text") or "", confirmed_index=p.get("confirmed")),
    "end_program": lambda p: _pc("end_program", p.get("app_name") or ""),
    "busiest": lambda p: _pc("busiest"),
    "random_data": lambda p: _random_data(p.get("type", "name")),
    "user_data": lambda p: _user_data(p.get("field", "name")),
}
_STEPS.update(left_click=_STEPS["click"], close_application=_STEPS["close_app"], quit_app=_STEPS["close_app"])


def _computer_control(parameters: dict, player=None) -> str:
    """The step itself, once it may be done. The log gets its name only: what is typed is the user's own."""
    params = parameters or {}
    action = str(params.get("action") or "").lower().strip()
    if action not in _STEPS:
        return outcome.failed("computer_control", "unknown action" if action else "no action specified", operation=action or None)
    print(f"[ComputerControl] ▶ {action}")
    try:
        return _STEPS[action](params)
    except Exception as exc:                                   # noqa: BLE001 - told, never thrown at the voice
        print(f"[ComputerControl] {action} olmadı: {exc}")
        return outcome.failed("computer_control", str(exc), operation=action)


# Generic input is not a reliable way to classify the effect of a UI action.
_INPUT_ACTIONS = frozenset({"type", "smart_type", "click", "left_click", "double_click",
                            "right_click", "drag", "hotkey", "press", "paste", "clear_field", "screen_click"})


def _desktop_snapshot():
    from core import screenview
    view = screenview.look(budget_s=1.0, allow_ocr=False)
    if view.degraded or not view.pid or not view.title or not view.digest or not view.elements:
        raise RuntimeError("Hedef pencere güvenilir biçimde okunamadı; giriş yapılmadı.")
    # The normal screen digest deliberately ignores coordinates. Consent must
    # also reject controls that moved while the user reviewed the request.
    return (view.pid, view.app, view.title, view.window_rect, view.digest,
            tuple((element.rect, element.focused) for element in view.elements))


def _request_desktop_input(params, player):
    from core import confirm
    request = copy.deepcopy(params)
    before = _desktop_snapshot()
    if request["action"].lower().strip() == "screen_click":
        coords = _screen_find(request.get("description", ""))
        if not coords:
            return outcome.failed("computer_control", "requested screen element was not found")
        request.update(action="click", x=coords[0], y=coords[1])
    if request["action"].lower().strip() in ("click", "left_click", "double_click", "right_click"):
        if request.get("x") is None or request.get("y") is None:
            _require_pyautogui()
            request["x"], request["y"] = pyautogui.position()
        points = [(request["x"], request["y"])]
    elif request["action"].lower().strip() == "drag":
        points = [(request.get("x1", 0), request.get("y1", 0)), (request.get("x2", 0), request.get("y2", 0))]
    else:
        points = []
    left, top, width, height = before[3]
    if any(not (left <= float(x) < left + width and top <= float(y) < top + height) for x, y in points):
        return outcome.failed("computer_control", "input target lies outside the reviewed window")
    risk = _input_risk(request, before)
    detail = (f"Pencere: {before[2]}\nUygulama: {before[1]}\n"
              f"İşlem: {json.dumps(request, ensure_ascii=False)}\n"
              f"Risk: {risk.label}{(' — ' + risk.reason) if risk.reason else ''}. Yalnızca bu hedef için onayla.")

    def execute():
        try:
            _focus_window(before[2])
            if _desktop_snapshot() != before:
                return outcome.failed("computer_control", "target changed after consent request; no input was delivered")
            result = _computer_control(request, player)
            if str(result).startswith("status="):
                return result
            return outcome.unverified("computer_control", "input delivered; inspect the application's actual result", operation=request["action"])
        except Exception as exc:
            return outcome.failed("computer_control", str(exc))

    return confirm.request("desktop_input", "Bilgisayar etkileşimini onayla", detail, execute, risk=risk)


def _input_risk(request: dict, snapshot):
    """core/action_risk.py on a generic desktop input: the target's words, the window title, and the
    labels of the window's controls (an amount or a basket there makes it a payment window)."""
    from core import action_risk
    title = str(snapshot[2]) if len(snapshot) > 2 else ""
    label = " ".join(str(request.get(k) or "") for k in ("description", "text", "target", "label", "name"))
    action = str(request.get("action") or "click").lower().strip()
    action = {"left_click": "click", "screen_click": "click", "hotkey": "press", "type_text": "type"}.get(action, action)
    key = str(request.get("key") or request.get("keys") or "")
    return action_risk.classify(label, action=action, key=key, title=title,
                                context=_window_text(), typed=str(request.get("text") or ""))


def _window_text() -> str:
    try:
        from core import screenview
        view = screenview.look()
        return " ".join(str(getattr(e, "label", "") or "") for e in getattr(view, "elements", []))[:6000]
    except Exception:                                   # noqa: BLE001 — no tree: the title and label still count
        return ""


def computer_control(parameters: dict = None, player=None) -> str:
    try:
        params = parameters or {}
        if params.get("action", "").lower().strip() in _INPUT_ACTIONS:
            return _request_desktop_input(params, player)
        result = _computer_control(params, player)
        action = params.get("action", "").lower().strip()
        if action == "copy" and not params.get("text"):
            return outcome.untrusted("clipboard", result)
        if action in ("move", "scroll", "focus_window") and not str(result).startswith("status="):
            return outcome.unverified("computer_control", "request returned; actual desktop result needs inspection", operation=action)
        return result
    except Exception as exc:
        return outcome.failed("computer_control", str(exc))

def _field(kind: str, said: str) -> dict:
    return {"type": kind, "description": said}


TOOL = {
    "name": "computer_control",
    "description": (
        "Mouse, keyboard, clipboard and screen, one step at a time, and closing a program. Typing, clicking and keys go only to the window the user "
        "approves on the screen; no argument can approve it. To close or quit a program use close_app with its name in app_name ('Spotify'yi kapat'); "
        "nothing closes 'whatever is in front', because that is mostly the assistant. end_program ends one that no longer answers (asked on the screen, "
        "unsaved work is lost); busiest tells what uses the processor and memory most. copy reads the clipboard, copy with text puts that text on it. "
        "Opening a program is open_app. Go by the status that comes back: done was seen to happen; unverified was sent but could not be seen, so say it "
        "that way; ask means nothing was done and the user has to answer first."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": _field("STRING", " | ".join(step for step in _STEPS if step not in ("left_click", "close_application", "quit_app"))),
            "app_name": _field("STRING", "close_app, end_program: the program as the user called it; any that is running. Never empty."),
            "confirmed": _field("BOOLEAN", "close_app: true only after the tool has asked which program was meant and the user has answered; their answer is app_name."),
            "text": _field("STRING", "What to type, paste or put on the clipboard"),
            "x": _field("INTEGER", "Across, in pixels"),
            "y": _field("INTEGER", "Down, in pixels"),
            "x1": _field("INTEGER", "drag: from here, across"),
            "y1": _field("INTEGER", "drag: from here, down"),
            "x2": _field("INTEGER", "drag: to here, across"),
            "y2": _field("INTEGER", "drag: to here, down"),
            "keys": _field("STRING", "hotkey: keys pressed together, 'ctrl+c'"),
            "key": _field("STRING", "press: one key, 'enter'"),
            "direction": _field("STRING", "scroll: up | down | left | right"),
            "amount": _field("INTEGER", "scroll: notches of the wheel (3)"),
            "seconds": _field("NUMBER", "wait: how long, at most 30"),
            "title": _field("STRING", "focus_window: a word of the window's title"),
            "description": _field("STRING", "screen_find, screen_click: what to look for"),
            "type": _field("STRING", "random_data: name | first_name | last_name | email | username | password | phone | birthday | address | zip_code | city"),
            "field": _field("STRING", "user_data: name | email | city …"),
            "clear_first": _field("BOOLEAN", "smart_type: empty the field first (true)"),
            "path": _field("STRING", "screenshot: where to save it"),
        },
        "required": ["action"],
    },
    "handler": computer_control,
}
