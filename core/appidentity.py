"""Which program is meant by a spoken name, and is it running: opening, closing and bringing to the front all ask here.

No list says which programs exist. A name is compared with what runs on this computer now, and the best fit comes first; `PROGRAMS` only
knows the few that every system starts by another name. FRIDAY herself, what she needs and whatever would take her down with it are never
closed.
"""
from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from functools import cache
from typing import Iterable, Optional

from core.lazyimport import LazyModule, installed
from core.swallowed import note as _swallowed

_PSUTIL = installed("psutil")
psutil = LazyModule("psutil")
_OS = platform.system()                                        # "Windows", "Darwin" or "Linux"


# ── names ────────────────────────────────────────────────────────────────────
def fold(text: str) -> str:
    """A name with nothing left but its letters and digits, small and without accents: "Visual-Studio Code" and "visualstudiocode" are one.
    ı becomes i as well: speech writes "Spotıfy", and to miss the program for a dot would be the worse mistake."""
    apart = unicodedata.normalize("NFKD", str(text or "")).casefold().replace("ı", "i")
    return "".join(letter for letter in apart if letter.isalnum())


# What is said, then what Windows, macOS and Linux start it by ("=" is the first word itself, "-" the one before it). Edge is not used here:
# asking for it, or for Safari where there is none, opens Chrome.
PROGRAMS = """
chrome, google chrome, edge, microsoft edge | chrome | Google Chrome | google-chrome
safari | chrome | Safari | google-chrome
firefox | = | Firefox | =
brave | = | Brave Browser | brave-browser
opera | = | Opera | =
whatsapp | WhatsApp | - | whatsapp
telegram | Telegram | - | telegram
discord | Discord | - | discord
slack | Slack | - | slack
zoom | Zoom | zoom.us | zoom
teams | msteams | Microsoft Teams | teams
skype | = | Skype | =
signal | = | Signal | =
spotify | Spotify | - | spotify
vlc | = | VLC | =
netflix | Netflix | - | firefox
instagram | Instagram | - | firefox
tiktok | TikTok | - | firefox
vscode, visual studio code, code | code | Visual Studio Code | code
terminal | wt | Terminal | x-terminal-emulator
cmd | cmd.exe | Terminal | bash
powershell | powershell.exe | Terminal | bash
git | git-bash | Terminal | bash
postman | Postman | - | postman
figma | Figma | - | figma
blender | = | Blender | =
word | winword | Microsoft Word | libreoffice --writer
excel | excel | Microsoft Excel | libreoffice --calc
powerpoint | powerpnt | Microsoft PowerPoint | libreoffice --impress
libreoffice | soffice | LibreOffice | libreoffice
notepad, textedit | notepad.exe | TextEdit | gedit
explorer, file explorer, finder | explorer.exe | Finder | nautilus
task manager | taskmgr.exe | Activity Monitor | gnome-system-monitor
settings | ms-settings: | System Preferences | gnome-control-center
calculator | calc.exe | Calculator | gnome-calculator
paint | mspaint.exe | Preview | gimp
notion | Notion | - | notion
obsidian | Obsidian | - | obsidian
capcut | CapCut | - | capcut
steam | = | Steam | =
epic, epic games | EpicGamesLauncher | Epic Games Launcher | legendary
"""


def _programs() -> dict[str, dict[str, str]]:
    out = {}
    for line in PROGRAMS.strip().splitlines():
        said, *starts = (cell.strip() for cell in line.split("|"))
        names = [name.strip() for name in said.split(",")]
        for i, start in enumerate(starts):
            starts[i] = names[0] if start == "=" else starts[i - 1] if start == "-" else start
        out.update({name: dict(zip(("Windows", "Darwin", "Linux"), starts)) for name in names})
    return out


ALIASES = _programs()


# What the system's own programs are called in Turkish, and names written the way they sound. The value is an alias above
# or the program's own name.
SAID: dict[str, str] = {
    "hesap makinesi": "calculator", "not defteri": "notepad", "dosya gezgini": "explorer", "gezgin": "explorer", "görev yöneticisi": "task manager", "ayarlar": "settings", "komut istemi": "cmd",
    "krom": "chrome", "kırom": "chrome", "vatsap": "whatsapp", "watsap": "whatsapp", "votsap": "whatsapp", "telegıram": "telegram", "spotifay": "spotify", "eksel": "excel", "vörd": "word",
    "pavırpoint": "powerpoint", "blendır": "blender", "fotoşop": "Photoshop", "otokad": "AutoCAD", "oto kad": "AutoCAD", "skeçap": "SketchUp", "arşikad": "ArchiCAD", "lümyon": "Lumion", "stim": "steam",
}


def as_named(spoken: str) -> str:
    """The program's name without what Turkish adds to it: "Chrome'u" → Chrome, "not defterini" → notepad, "fotoşop" → Photoshop."""
    from core import turkish
    plain = re.sub(r"['’][^\W\d_]+", "", str(spoken or "")).strip() or str(spoken or "")
    if plain.lower() in ALIASES:
        return plain
    return next((name for said, name in SAID.items() if turkish.alike(plain, said)), None) or next((k for k in ALIASES if len(k) > 3 and turkish.alike(plain, k)), plain)

def launcher_name(spoken: str) -> str:
    """What this system starts it by; a name nobody wrote down stays as it was said. A known name counts only as a word of its own:
    "open google chrome please" is Chrome, "msedgewebview2" is not Edge."""
    name = as_named(spoken)
    words = (name or "").lower().strip()
    known = words if words in ALIASES else next((alias for alias in sorted(ALIASES, key=len, reverse=True)
                                                 if re.search(rf"(?<![^\W_]){re.escape(alias)}(?![^\W_])", words)), None)
    return ALIASES[known].get(_OS, name) if known else name


def spelling_variants(spoken: str) -> list[str]:
    """What it may be called among the running programs: as it was said, its own name, and what it is started by."""
    return [name for name in dict.fromkeys(map(fold, (spoken, as_named(spoken), launcher_name(spoken)))) if name]


def _stem(program: str) -> str:
    return os.path.splitext(program or "")[0]


# ── what is FRIDAY herself ───────────────────────────────────────────────────
def _own_stem() -> str:
    """The name of the program this runs in: python, pythonw or the built FRIDAY."""
    return fold(_stem(os.path.basename(sys.executable or "")))


def _ancestor_pids() -> set[int]:
    """This process and those it was started from: when the window they belong to closes, FRIDAY goes with it."""
    pids = {os.getpid()}
    try:
        pids.update(p.pid for p in psutil.Process().parents() if p.pid > 1)
    except Exception as exc:                                   # noqa: BLE001 - without psutil, or a parent that is just ending
        _swallowed(exc)
    return pids


_USER_APPS: set[int] = set()                                   # started by FRIDAY's hand, but the user's own: these may be closed


def mark_user_app(pid: int) -> None:
    try:
        _USER_APPS.add(int(pid))
    except (TypeError, ValueError) as exc:
        _swallowed(exc)


def _chain_pids() -> set[int]:
    """`_ancestor_pids` and the helpers FRIDAY started for herself; not what she opened for the user, nor what that started."""
    pids = _ancestor_pids()
    try:
        for child in psutil.Process().children(recursive=True):
            above = {child.pid, *(p.pid for p in child.parents())} if _USER_APPS else set()
            if not above & _USER_APPS:
                pids.add(child.pid)
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
    return pids


def _programs_of(pids: Iterable[int]) -> set[str]:
    """The program files of these processes, with the one running this in any case."""
    files = {sys.executable}
    for pid in pids:
        try:
            files.add(psutil.Process(pid).exe())
        except Exception:                                      # noqa: BLE001 - ended, or not ours to ask
            continue
    return {os.path.normcase(file) for file in files if file}


@cache
def self_exes() -> frozenset[str]:
    """What FRIDAY is. What she only started is something else, or every Chrome would be FRIDAY once she has opened one."""
    return frozenset(_programs_of(_ancestor_pids()))


@cache
def own_exes() -> frozenset[str]:
    """What must not be closed: herself and her helpers. Asked once, at the first closing."""
    return frozenset(_programs_of(_chain_pids()))


def own_pids() -> set[int]:
    """Every process that must not be closed. A program of today is many processes side by side, so all that run the same file belong to it."""
    pids, files = _chain_pids(), own_exes()
    try:
        pids.update(p.info["pid"] for p in psutil.process_iter(["pid", "exe"]) if p.info["exe"] and os.path.normcase(p.info["exe"]) in files)
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
    return pids


# ── windows (Windows only; elsewhere the programs' names are enough) ─────────
def _visible_windows() -> list[tuple[int, int, str]]:
    """[(handle, process, title)] of what is seen, front to back."""
    if _OS != "Windows":
        return []
    try:
        import ctypes
        from ctypes import wintypes
        user32, out = ctypes.WinDLL("user32"), []

        def one(hwnd, _more) -> bool:
            if user32.IsWindowVisible(wintypes.HWND(hwnd)):
                pid, title = wintypes.DWORD(), ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(wintypes.HWND(hwnd)) + 1)
                user32.GetWindowTextW(wintypes.HWND(hwnd), title, len(title))
                user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
                out.append((int(hwnd), pid.value, title.value))
            return True
        user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(one), 0)
        return out
    except Exception as exc:                                   # noqa: BLE001
        print(f"[appidentity] pencereler okunamadı: {exc}")
        return []


def _windows_by_pid() -> dict[int, list[str]]:
    titles: dict[int, list[str]] = {}
    for _hwnd, pid, title in _visible_windows():
        if title:
            titles.setdefault(pid, []).append(title)
    return titles


# ── what is running ──────────────────────────────────────────────────────────
@dataclass
class Match:
    """A running program that may be the one meant; the higher `score`, the better it fits."""
    pid: int
    name: str
    score: int
    is_self: bool
    titles: list[str] = field(default_factory=list)          # of its windows; for us, never for the model

    @property
    def label(self) -> str:
        """What to call it. Never by its window's title: that is the open document or the person written to, and this goes to the model."""
        return _stem(self.name) or self.name or f"pid {self.pid}"


_EXACT, _PREFIX, _CONTAINS, _TITLE_ONLY = 100, 60, 30, 20
_HAS_WINDOW = 5                                                # of two alike, the one that can be seen
_MIN_PARTIAL = 4                                               # letters: "wp" also begins wps.exe, so less than this has to be the whole name


def _score(query: str, process_name: str, titles: list[str]) -> int:
    name = fold(_stem(process_name))
    if not name or name != query and len(query) < _MIN_PARTIAL:
        return 0
    if name == query:
        return _EXACT
    if name.startswith(query) or query.startswith(name):
        return _PREFIX
    if query in name:
        return _CONTAINS
    return _TITLE_ONLY if any(query in fold(title) for title in titles) else 0


def running(spoken: str, include_self: bool = False) -> list[Match]:
    """What runs under this name, best first. FRIDAY herself is left out, or marked `is_self` when asked for."""
    asked = spelling_variants(spoken)
    if not (_PSUTIL and asked):
        return []
    family, files, titles, found = _ancestor_pids(), self_exes(), _windows_by_pid(), []
    try:
        for process in psutil.process_iter(["pid", "name", "exe"]):
            pid, name, exe = (process.info.get(key) for key in ("pid", "name", "exe"))
            seen = titles.get(pid, [])
            score = max(_score(query, name, seen) for query in asked) if pid and name else 0
            if score:                                          # a file that cannot be read is judged by its name: better one refusal too many
                own = pid in family or (os.path.normcase(exe) in files if exe else fold(_stem(name)) == _own_stem())
                if include_self or not own:
                    found.append(Match(pid, name, score + _HAS_WINDOW * bool(seen), own, seen))
    except Exception as exc:                                   # noqa: BLE001
        print(f"[appidentity] çalışan programlar okunamadı: {exc}")
    return sorted(found, key=lambda m: (-m.score, m.pid))


def is_running(pid: int) -> bool:
    try:
        process = psutil.Process(pid)
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except Exception:                                          # noqa: BLE001 - it has ended
        return False


def snapshot() -> set[int]:
    """Every process now, to know later what is new."""
    try:
        return set(psutil.pids())
    except Exception:                                          # noqa: BLE001
        return set()


def _until(timeout: float, pause: float):
    """Once now and once after every pause, as long as there is time."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        yield
        time.sleep(pause)


def wait_for_launch(spoken: str, before: set[int], timeout: float = 12.0, poll: float = 0.25) -> Optional[Match]:
    """The program that has appeared since `before`, or None. It is FRIDAY's own child here, so only what runs in her own program is passed over."""
    for _ in _until(timeout, poll):
        for match in running(spoken, include_self=True):
            if match.pid not in before and fold(_stem(match.name)) != _own_stem():
                return match
    return None


# ── closing ──────────────────────────────────────────────────────────────────
def _why_not_close(match: Match) -> str:
    """'' or why it is left alone. Asked three ways on purpose: closing the wrong thing cannot be taken back."""
    if match.is_self or match.pid == os.getpid():
        return "that is the assistant's own process, so nothing was closed"
    if match.pid in own_pids():
        return "that process belongs to the assistant, so nothing was closed"
    try:
        file = os.path.normcase(psutil.Process(match.pid).exe() or "")
    except psutil.NoSuchProcess:
        return "that process had already exited before it could be closed, so nothing was done to it"
    except Exception:                                          # noqa: BLE001
        return "this process cannot be inspected, so it was left alone rather than closed on a guess"
    return "that is running the same program as the assistant itself, so nothing was closed" if file and file in own_exes() else ""


def request_close(match: Match, timeout: float = 6.0) -> tuple[bool, str]:
    """(is it gone, why not). Asked the way the X does it, so the program can still ask to save; it is never killed."""
    if not _PSUTIL:
        return False, "psutil is not installed, so applications cannot be found or closed - run: pip install psutil"
    if why := _why_not_close(match):
        return False, why
    try:
        windows = [hwnd for hwnd, pid, _title in _visible_windows() if pid == match.pid]
        for hwnd in windows:
            import ctypes
            ctypes.WinDLL("user32").PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)      # WM_CLOSE
        if not windows:
            psutil.Process(match.pid).terminate()
    except psutil.NoSuchProcess:
        return True, "it was closed already"
    except psutil.AccessDenied:
        return False, "the system refused - it is running with higher privileges than the assistant"
    except Exception as exc:                                   # noqa: BLE001
        return False, f"it could not be asked to close ({exc})"
    if any(not is_running(match.pid) for _ in _until(timeout, 0.15)):
        return True, ""
    return False, "it is still running after being asked to close - it may be showing a dialog, such as asking whether to save changes"


# ── to the front ─────────────────────────────────────────────────────────────
def raise_window(hwnd: int) -> bool:
    """One window to the front (Windows). Windows lets only the program in front do that, so when it refuses, FRIDAY joins the input of
    the one in front for as long as the call takes."""
    try:
        import ctypes
        user32, window = ctypes.WinDLL("user32"), ctypes.c_void_p(hwnd)
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        if user32.IsIconic(window):
            user32.ShowWindow(window, 9)                       # SW_RESTORE
        if user32.SetForegroundWindow(window):
            return True
        front = user32.GetForegroundWindow()
        theirs = user32.GetWindowThreadProcessId(ctypes.c_void_p(front), None) if front else 0
        mine = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        if theirs in (0, mine) or not user32.AttachThreadInput(mine, theirs, True):
            return False
        try:
            user32.BringWindowToTop(window)
            return bool(user32.SetForegroundWindow(window))
        finally:
            user32.AttachThreadInput(mine, theirs, False)
    except Exception as exc:                                   # noqa: BLE001
        print(f"[appidentity] pencere öne getirilemedi: {exc}")
        return False


def _worked(*command: str) -> bool:
    try:
        return subprocess.run(command, capture_output=True, timeout=5).returncode == 0
    except Exception as exc:                                   # noqa: BLE001 - that tool is not on this computer
        _swallowed(exc)
        return False


def focus(match: Match) -> bool:
    """An open program to the front. False when it has no window (only an icon by the clock): then it is started again, which shows it."""
    if _OS == "Windows":
        return any(raise_window(hwnd) for hwnd, pid, _title in _visible_windows() if pid == match.pid)
    if _OS == "Darwin":
        return _worked("osascript", "-e", f'tell application "System Events" to set frontmost of the first process whose unix id is {match.pid} to true')
    return _worked("xdotool", "search", "--pid", str(match.pid), "windowactivate") or any(_worked("wmctrl", "-a", title) for title in match.titles or [match.label] if title)
