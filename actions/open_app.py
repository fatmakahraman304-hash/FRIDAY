"""Open a program, and know whether it has opened.

That something could be started says nothing: Windows starts a shell for any word. So a program is started by its own file or address, never through a
shell, and is called open only when a new process with that name is there. The answer comes at once ("opening"); the watching goes on beside the talk
and speaks up only when nothing came. A program that runs already is brought to the front.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import threading
import time
from typing import Iterable

from core import appidentity, outcome
from core.lazyimport import LazyModule, installed
from core.swallowed import note as _swallowed

_ME = "open_app"
_SYSTEM = platform.system()                                    # "Windows", "Darwin" or "Linux"
_PYAUTOGUI = installed("pyautogui")
pyautogui = LazyModule("pyautogui")

_LAUNCH_TIMEOUT = 12.0                                         # seconds: a text editor is there at once, a game launcher takes ten
_SEARCH_SETTLE = 0.8


# ── starting ─────────────────────────────────────────────────────────────────
def _start(file: str | None) -> bool:
    """This program file, without a shell. It is the user's own from then on: she may be asked to close it."""
    if not file:
        return False
    try:
        appidentity.mark_user_app(subprocess.Popen([file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid)
        return True
    except OSError as exc:
        print(f"[open_app] {file} başlatılamadı: {exc}")
        return False


def _on_path(names: Iterable[str]) -> str | None:
    return next(filter(None, map(shutil.which, dict.fromkeys(names))), None)


def _accepts(*command: str, wait: float = 5) -> bool:
    try:
        return subprocess.run(list(command), capture_output=True, timeout=wait).returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        _swallowed(exc)
        return False


def _desktop_search(app_name: str) -> bool:
    """The name typed into the start menu or Spotlight, as a person does it: the only way to programs of the store. Letters like ş come
    through the clipboard; typed, they would be left out."""
    if not _PYAUTOGUI:
        return False
    mac = _SYSTEM == "Darwin"
    try:
        pyautogui.hotkey("command", "space") if mac else pyautogui.press("win")
        time.sleep(_SEARCH_SETTLE)
        if app_name.isascii():
            pyautogui.write(app_name, interval=0.05)
        else:
            import pyperclip
            pyperclip.copy(app_name)
            time.sleep(0.1)
            pyautogui.hotkey("command" if mac else "ctrl", "v")
        time.sleep(_SEARCH_SETTLE)               # the list under the field catches up
        pyautogui.press("enter")
    except Exception as exc:                                   # noqa: BLE001 - no desktop, or the mouse in the corner
        print(f"[open_app] masaüstü araması olmadı: {exc}")
        return False
    return True


def _launch_windows(app_name: str) -> bool:
    if _start(shutil.which(app_name)):
        return True
    if re.match(r"[A-Za-z][A-Za-z0-9]+:.", app_name) or app_name == "ms-settings:":       # an address such as steam://…; "C:\\…" is a file
        try:
            os.startfile(app_name)
            return True
        except OSError as exc:
            print(f"[open_app] {app_name} açılamadı: {exc}")
    return _desktop_search(app_name)


def _launch_macos(app_name: str) -> bool:
    return _accepts("open", "-a", app_name, wait=8) or _start(_on_path((app_name, app_name.lower()))) or _desktop_search(app_name)


_TERMINALS = ("x-terminal-emulator gnome-terminal konsole xfce4-terminal xterm lxterminal mate-terminal tilix alacritty kitty").split()


def _launch_linux(app_name: str) -> bool:
    small = app_name.lower()
    names = _TERMINALS if app_name in ("terminal", "gnome-terminal", _TERMINALS[0]) else (app_name, small, small.replace(" ", "-"), small.replace(" ", "_"))
    if _start(_on_path(names)):
        return True
    named = dict.fromkeys((small, small.replace(" ", "-"), small.replace(" ", "")))
    return any(_accepts("gtk-launch", name) for name in named) or _accepts("xdg-open", app_name) or _desktop_search(app_name)


_LAUNCHERS = {"Windows": _launch_windows, "Darwin": _launch_macos, "Linux": _launch_linux}


# ── watching whether it comes ────────────────────────────────────────────────
def _tell(player, method: str, text: str) -> None:
    try:
        getattr(player, method, lambda _text: None)(text)
    except Exception as exc:                                   # noqa: BLE001 - the window is closing
        _swallowed(exc)


def _came(spoken: str, before: set[int], wait: float) -> str:
    """The name of the program that has come, or ''. Some take up their old window and no new process appears."""
    new = appidentity.wait_for_launch(spoken, before, timeout=wait)
    if new is not None:
        return new.label
    there = appidentity.running(spoken)
    clear = there and there[0].titles and (len(there) == 1 or there[0].score > there[1].score)
    return there[0].label if clear and appidentity.focus(there[0]) else ""


def _launch_and_verify(player, spoken: str, launcher_name: str, before: set[int]) -> None:
    """Silent when it worked: the user sees the window."""
    try:
        launch = _LAUNCHERS[_SYSTEM]
        asked = launch(launcher_name) or launcher_name.lower() != spoken.lower() and launch(spoken)
        name = _came(spoken, before, _LAUNCH_TIMEOUT)
        file = shutil.which(launcher_name) if not asked else None
        if not name and file and _SYSTEM == "Windows" and file.lower().endswith(".exe"):       # refused the first time, though the file is there
            asked = _start(file)
            name = _came(spoken, before, _LAUNCH_TIMEOUT) if asked else ""
        if name:
            _tell(player, "write_log", f"FRIDAY: {name} is open.")
            return
        why = (f"{spoken} was asked to start but no new application appeared within {int(_LAUNCH_TIMEOUT)} seconds, so it is NOT confirmed open - it may be slow to load, or not "
               "installed under that name") if asked else f"{spoken} could not be started - nothing on this system answers to that name, so it may not be installed"
        _tell(player, "write_log", f"FRIDAY: {why}")
    except Exception as exc:                                   # noqa: BLE001 - told, never lost in the thread
        print(f"[open_app] {type(exc).__name__}: {exc}")
        why = f"opening {spoken} failed - {exc}"
    _tell(player, "request_say", f"Tell the user, in one short sentence in their own language: {why}")


def open_app(parameters=None, player=None) -> str:
    spoken = str((parameters or {}).get("app_name") or "").strip()
    if not spoken:
        return outcome.failed(_ME, "no application name was given")
    if _SYSTEM not in _LAUNCHERS:
        return outcome.failed(_ME, f"this operating system ({_SYSTEM}) is not supported", app=spoken)
    # One program is many processes, and only one of them has the window. When none has (only an icon by the clock), starting it again brings it.
    for running in appidentity.running(spoken, include_self=True)[:8]:
        if appidentity.focus(running):
            _tell(player, "write_log", f"FRIDAY: {running.label} brought to the front.")
            return outcome.done(_ME, app=spoken, matched=running.label, already_running=True, focused=True, verified=True)
    _tell(player, "write_log", f"FRIDAY: Opening {spoken}…")
    threading.Thread(target=_launch_and_verify, args=(player, spoken, appidentity.launcher_name(spoken), appidentity.snapshot()), name=f"open-app-{spoken[:20]}", daemon=True).start()
    return outcome.started(_ME, app=spoken)


TOOL = {
    "name": _ME,
    "description": (
        "Opens a program on this computer, or brings it to the front when it runs already. The answer comes at once and the program is watched for afterwards: on status=started say "
        "only that it is opening, never that it is open; if it does not come you are told, and you pass that on. Never say that you opened something without calling this. Closing a "
        "program is computer_control (close_app); pages and going to an address are browser_control."),
    "parameters": {
        "type": "OBJECT",
        "properties": {"app_name": {"type": "STRING", "description": (
            "The program's real name, not a short form of it: 'wp' and 'whats' are 'WhatsApp', 'ig' is 'Instagram', 'vs code' is 'Visual Studio Code' ('wp' as it is would find WPS "
            "Office). Any program of this computer, there is no list.")}},
        "required": ["app_name"],
    },
    "handler": open_app,
}
