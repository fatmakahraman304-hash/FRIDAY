"""FRIDAY's icon on the desktop, and her start together with the computer. No console window opens for either, on no system."""
from __future__ import annotations

import os
import platform
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

from core.swallowed import note as _swallowed

NAME = "FRIDAY"
ROOT = Path(__file__).resolve().parent.parent
MAIN, ICON, PICTURE = ROOT / "main.py", ROOT / "config" / "friday.ico", ROOT / "config" / "friday.png"
_WITH_WINDOWS = r"Software\Microsoft\Windows\CurrentVersion\Run"
_MAC_ID = "com.friday.assistant"
_BEFORE = "AETHER_AI"                           # what the entry was called in this user's registry before FRIDAY had her name


def _python() -> str:
    """The Python she runs with; on Windows the one that opens no black window."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet if quiet.exists() else sys.executable)


# ── the icon on the desktop ──────────────────────────────────────────────────
def _link(at: Path) -> None:
    """A Windows shortcut, made by Windows' own script host: through pywin32 where it is, else by a small script (wscript shows no window)."""
    about = {"TargetPath": _python(), "Arguments": f'"{MAIN}"', "WorkingDirectory": str(ROOT), "Description": NAME, "IconLocation": str(ICON)}
    try:
        from win32com.client import Dispatch     # type: ignore
        link = Dispatch("WScript.Shell").CreateShortcut(str(at))
        for name, value in about.items():
            setattr(link, name, value)
        link.Save()
        return
    except ImportError as exc:
        _swallowed(exc)

    def quoted(text: str) -> str:
        return '"' + text.replace('"', '""') + '"'
    lines = [f'Set link = CreateObject("WScript.Shell").CreateShortcut({quoted(str(at))})', *(f"link.{name} = {quoted(value)}" for name, value in about.items()), "link.Save"]
    held, script = tempfile.mkstemp(suffix=".vbs")
    try:
        with os.fdopen(held, "w", encoding="utf-16") as file:
            file.write("\r\n".join(lines))
        subprocess.run(["wscript.exe", "/nologo", script], timeout=20, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    finally:
        Path(script).unlink(missing_ok=True)


def _mac_app(at: Path) -> None:
    """A program of its own for the Finder, which starts her without a Terminal."""
    start, about = at / "Contents" / "MacOS" / NAME, {"CFBundleExecutable": NAME, "CFBundleIdentifier": _MAC_ID, "CFBundleName": NAME, "CFBundlePackageType": "APPL", "CFBundleVersion": "1.0"}
    start.parent.mkdir(parents=True, exist_ok=True)
    start.write_text(f'#!/bin/sh\ncd "{ROOT}" && exec "{sys.executable}" "{MAIN}"\n', encoding="utf-8")
    start.chmod(0o755)
    try:
        from PIL import Image
        picture = at / "Contents" / "Resources" / "AppIcon.icns"
        picture.parent.mkdir(exist_ok=True)
        Image.open(PICTURE).save(picture, "ICNS")
        about["CFBundleIconFile"] = picture.stem
    except Exception as exc:                     # noqa: BLE001 - it works without a picture
        _swallowed(exc)
    (at / "Contents" / "Info.plist").write_bytes(plistlib.dumps(about))


def _linux_entry(at: Path, *more: str) -> None:
    at.parent.mkdir(parents=True, exist_ok=True)
    lines = ["[Desktop Entry]", "Type=Application", f"Name={NAME}", f'Exec="{sys.executable}" "{MAIN}"', f"Path={ROOT}", f"Icon={PICTURE}", "Terminal=false", "Categories=Utility;", *more]
    at.write_text("\n".join(lines) + "\n", encoding="utf-8")
    at.chmod(0o755)


def make_shortcut() -> Path:
    """Put her icon on the desktop and say where it is. Raises when that cannot be done."""
    from core import places
    system, desktop = platform.system(), places.known("desktop")
    make, ending = {"Windows": (_link, ".lnk"), "Darwin": (_mac_app, ".app")}.get(system, (_linux_entry, ".desktop"))
    at = desktop / (NAME + ending)
    make(at)
    return at


def renew_shortcut() -> None:
    """Once on every Windows computer: a shortcut from before the icon had its present name shows a white page."""
    if platform.system() != "Windows":
        return
    try:
        from core import places
        from core.identity import data_home
        done = data_home() / "shortcut_icon_friday"
        link = places.known("desktop") / f"{NAME}.lnk"
        if link.exists() and not done.exists():
            _link(link)
            done.parent.mkdir(parents=True, exist_ok=True)
            done.write_text("1", encoding="utf-8")
    except Exception as exc:                     # noqa: BLE001
        print(f"[Kısayol] simgesi yenilenemedi: {exc}")


# ── starting with the computer ───────────────────────────────────────────────
def _start_file() -> Path:
    return Path.home() / ("Library/LaunchAgents/com.friday.assistant.plist" if platform.system() == "Darwin" else ".config/autostart/friday.desktop")


def starts_with_computer() -> bool:
    if platform.system() != "Windows":
        return _start_file().exists()
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _WITH_WINDOWS, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        def kept(name: str) -> str:
            try:
                return str(winreg.QueryValueEx(key, name)[0])
            except OSError:                      # no such entry
                return ""
        if old := kept(_BEFORE):
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, kept(NAME) or old)
            winreg.DeleteValue(key, _BEFORE)
        return bool(kept(NAME))


def start_with_computer(on: bool) -> None:
    system = platform.system()
    if system == "Windows":
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _WITH_WINDOWS, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{_python()}" "{MAIN}"')
            elif starts_with_computer():
                winreg.DeleteValue(key, NAME)
    elif not on:
        _start_file().unlink(missing_ok=True)
    elif system == "Darwin":
        _start_file().parent.mkdir(parents=True, exist_ok=True)
        _start_file().write_bytes(plistlib.dumps({"Label": _MAC_ID, "ProgramArguments": [sys.executable, str(MAIN)], "RunAtLoad": True}))
    else:
        _linux_entry(_start_file(), "X-GNOME-Autostart-enabled=true")
