"""The desktop itself: its wallpaper, and the files lying on it.

A new wallpaper is read back before it is said to be there, a picture taken from the web stays on the disk (the desktop needs the file for as long
as it shows it), and tidying only moves files, with one undo for all of them.
"""
from __future__ import annotations

import difflib
import os
import platform
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import unquote, urlparse

from core import outcome
from core.swallowed import note as _swallowed
from core.undo import push_moves, push_undo

_OS = platform.system()                                        # "Windows", "Darwin" or "Linux"
_ME, _WALL = "desktop_control", "set_wallpaper"

_IMAGE_EXTS = frozenset(".jpg .jpeg .jfif .png .bmp .webp .gif .tif .tiff .avif .heic".split())
_WINDOWS_CANNOT = frozenset((".webp", ".avif", ".heic"))       # as a wallpaper; they are turned into a JPEG first
_MAX_DOWNLOAD = 40 * 1024 * 1024


def _get_desktop() -> Path:
    from core import places
    return places.known("desktop")                             # OneDrive may have moved it


def _keep_dir() -> Path:
    """Where wallpapers that were downloaded or converted stay."""
    from core import places
    from memory.config_manager import get_base_dir
    pictures = places.known("pictures")
    keep = (pictures if pictures.is_dir() else get_base_dir() / "config") / "FRIDAY Wallpapers"
    keep.mkdir(parents=True, exist_ok=True)
    return keep


def _run(*command: str, timeout: float = 20) -> tuple[str, str]:
    """(what it answered, '') or ('', why it failed)."""
    ran = subprocess.run(list(command), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if ran.returncode == 0:
        return ran.stdout.strip(), ""
    said = (ran.stderr or ran.stdout or "").strip().splitlines()
    return "", said[-1] if said else f"{command[0]} exited {ran.returncode}"


# ── the wallpaper on each system: read it, put it ('' = accepted) ────────────
def _windows_read() -> str:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
        return str(winreg.QueryValueEx(key, "Wallpaper")[0] or "").strip()


def _windows_put(path: Path) -> str:
    import ctypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if user32.SystemParametersInfoW(20, 0, ctypes.c_wchar_p(str(path)), 3):      # SPI_SETDESKWALLPAPER, kept and told to everyone
        return ""
    return f"Windows refused the image ({ctypes.WinError(ctypes.get_last_error()).strerror})"


def _mac_read() -> str:
    return _run("osascript", "-e", 'tell application "System Events" to get picture of desktop 1')[0]


def _mac_put(path: Path) -> str:
    named = str(path).replace("\\", "\\\\").replace('"', '\\"')
    why = _run("osascript", "-e", f'tell application "System Events" to tell every desktop to set picture to POSIX file "{named}"')[1]
    if "not allowed" in why.lower() or "-1743" in why:
        return "macOS has not granted this app permission to control System Events - System Settings, Privacy & Security, Automation"
    return why


def _gnome(schema: str) -> tuple[Callable, Callable]:
    def read() -> str:
        return _clean_path(_run("gsettings", "get", schema, "picture-uri")[0])

    def put(path: Path) -> str:
        why = _run("gsettings", "set", schema, "picture-uri", path.as_uri())[1]
        if not why:
            _run("gsettings", "set", schema, "picture-uri-dark", path.as_uri())       # the dark theme has one of its own since GNOME 42
        return why
    return read, put


_XFCE = ("xfconf-query", "-c", "xfce4-desktop", "-p", "/backdrop/screen0/monitor0/workspace0/last-image")


def _kde_put(path: Path) -> str:
    script = ('for (const d of desktops()) { d.wallpaperPlugin = "org.kde.image"; d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"]; '
              f'd.writeConfig("Image", "{path.as_uri()}"); }}')
    for tool in filter(shutil.which, ("qdbus", "qdbus6", "qdbus-qt6")):
        if not _run(tool, "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script)[1]:
            return ""
    return "Plasma would not accept the wallpaper through qdbus"


def _feh_put(path: Path) -> str:
    if not shutil.which("feh"):
        return "this desktop has no wallpaper setter I can drive - installing 'feh' would give me one"
    return _run("feh", "--bg-scale", str(path))[1]


def _this_desktop() -> tuple[Callable[[], str], Callable[[Path], str]]:
    if _OS in ("Windows", "Darwin"):
        return (_windows_read, _windows_put) if _OS == "Windows" else (_mac_read, _mac_put)
    kind = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "cinnamon" in kind:
        return _gnome("org.cinnamon.desktop.background")
    if "gnome" in kind or "unity" in kind:
        return _gnome("org.gnome.desktop.background")
    if "xfce" in kind:
        return lambda: _run(*_XFCE)[0], lambda path: _run(*_XFCE, "-s", str(path))[1]
    return lambda: "", _kde_put if "kde" in kind else _feh_put


def _read_current() -> str:
    """The file shown now, or '' when the desktop does not say."""
    try:
        return _this_desktop()[0]()
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
        return ""


def _apply(path: Path) -> str:
    try:
        return _this_desktop()[1](path)
    except FileNotFoundError as exc:
        return f"the tool needed to set the wallpaper is not installed: {exc}"
    except subprocess.TimeoutExpired:
        return "the desktop did not answer within 20 seconds"
    except Exception as exc:                                   # noqa: BLE001 - said to the user
        return f"{type(exc).__name__}: {exc}"


# ── changing it ──────────────────────────────────────────────────────────────
def _clean_path(text: str) -> str:
    """A path out of quotes, "~" or file://."""
    path = str(text or "").strip().strip("\"'").strip()
    if path.lower().startswith("file://"):
        path = unquote(urlparse(path).path)
        if _OS == "Windows" and path[2:3] == ":":
            path = path[1:]
    return os.path.expanduser(path)


def _shown(expected: Path, since: float) -> Optional[bool]:
    """Is it there? None: this desktop does not say. Windows writes it down a moment after it has said yes, so it is asked for a while;
    it may name its own copy instead, whose time then tells."""
    copy = Path(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Themes", "TranscodedWallpaper")
    until, says = time.monotonic() + 2.5, ""
    while True:
        says = _read_current()
        if says and Path(says).name.lower() == expected.name.lower():
            return True
        try:
            if _OS == "Windows" and copy.stat().st_mtime >= since - 1:
                return True
        except OSError as exc:
            _swallowed(exc)
        if time.monotonic() >= until:
            return False if says else None
        time.sleep(0.15)


def _usable(path: Path) -> Path:
    """The picture, or a JPEG of it where Windows does not take its kind."""
    if _OS != "Windows" or path.suffix.lower() not in _WINDOWS_CANNOT:
        return path
    from core import pictures
    made = _keep_dir() / f"{path.stem}.jpg"
    pictures.save(pictures.flat(pictures.load(path)), made, quality=95)
    return made


def set_wallpaper(image_path: str) -> str:
    asked = _clean_path(image_path)
    if not asked:
        return outcome.ask(_WALL, "which picture should I use?")
    path = Path(asked)
    if not path.is_file():
        return outcome.failed(_WALL, f"there is no file at '{asked}'. If the exact path is not known, find the picture with file_controller (action='find') and "
                              "call again with the path it returns", path=asked)
    if path.suffix.lower() not in _IMAGE_EXTS:
        return outcome.failed(_WALL, f"'{path.name}' is not an image file", path=asked)
    path = path.resolve()
    try:
        picture = _usable(path)
    except Exception as exc:                                   # noqa: BLE001
        return outcome.failed(_WALL, f"the {path.suffix} image could not be converted: {exc}", image=path.name)
    before, since = _read_current(), time.time()
    if why := _apply(picture):
        return outcome.failed(_WALL, why, image=path.name)
    if before and Path(before).exists():
        old = Path(before)
        push_undo(f"wallpaper → {path.name}", lambda: f"Could not put {old.name} back." if _apply(old) else f"Put {old.name} back.")
    there = _shown(picture, since)
    if there:
        return outcome.done(_WALL, image=path.name, verified=True)
    why = ("this desktop does not report which wallpaper it is using, so the change could not be read back" if there is None else
           f"the desktop still reports '{Path(_read_current()).name}' - it may need a moment, or this environment may not have accepted it")
    return outcome.unverified(_WALL, why, image=path.name)


def _kind_of(head: bytes) -> str:
    """What the first bytes say; an address ends in anything."""
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[4:8] == b"ftyp":
        return ".avif" if b"avif" in head[8:16] else ".heic" if head[8:11] in (b"hei", b"mif") else ""
    return next((kind for sign, kind in ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif"), (b"BM", ".bmp"), (b"II*\0", ".tif"), (b"MM\0*", ".tif"))
                 if head.startswith(sign)), "")


def set_wallpaper_from_url(url: str) -> str:
    import urllib.error
    import urllib.request
    address = str(url or "").strip()

    def failed(why: str) -> str:
        return outcome.failed(_WALL, why, url=address)
    if not address.lower().startswith(("http://", "https://")):
        return failed("that is not a web address")
    try:
        ask = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (compatible; FRIDAY)", "Accept": "image/*,*/*"})
        with urllib.request.urlopen(ask, timeout=25) as answer:
            data, said = answer.read(_MAX_DOWNLOAD + 1), answer.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return failed(f"the server answered {exc.code}")
    except Exception as exc:                                   # noqa: BLE001
        return failed(f"the image could not be downloaded: {exc}")
    if len(data) > _MAX_DOWNLOAD:
        return failed("that file is larger than 40 MB")
    kind = _kind_of(data[:16])
    if not kind:
        return failed(f"what came back is not an image ({said or 'unknown type'})")
    try:
        picture = _keep_dir() / f"wallpaper-{datetime.now():%Y%m%d-%H%M%S}{kind}"
        picture.write_bytes(data)
    except OSError as exc:
        return failed(f"the image could not be saved: {exc}")
    return set_wallpaper(str(picture))


def get_current_wallpaper() -> str:
    now = _read_current()
    return f"Current wallpaper: {now}" if now else "This desktop does not report which wallpaper it is using, so I cannot tell you the file name."


# ── the files on it ──────────────────────────────────────────────────────────
_FOLDER_OF = {f".{ending}": folder for folder, endings in {
    "Images": "jpg jpeg png gif bmp webp svg ico heic", "Documents": "pdf doc docx txt xls xlsx ppt pptx csv odt ods odp",
    "Videos": "mp4 avi mkv mov wmv flv webm m4v", "Music": "mp3 wav flac aac ogg wma m4a", "Archives": "zip rar 7z tar gz bz2 xz",
    "Executables": "exe msi bat cmd appimage deb rpm", "Code": "py js ts html css json xml cpp java cs go rs sh php",
}.items() for ending in endings.split()}
_STAYS = {"desktop.ini", "thumbs.db", "icon\r"}                # the folder's own settings
_SHORTCUTS = {"Windows": (".lnk", ".url"), "Darwin": (".webloc",), "Linux": (".desktop",)}


def _loose_files() -> list[Path]:
    """The user's files on the desktop, without shortcuts and what belongs to the system."""
    return [item for item in sorted(_get_desktop().iterdir()) if item.is_file() and not item.name.startswith(".") and item.name.lower() not in _STAYS
            and item.suffix.lower() not in _SHORTCUTS.get(_OS, ())]


def _move(files: dict[Path, str], label: str) -> tuple[list[tuple[Path, Path]], int]:
    """Each file into its folder on the desktop. -> (what went where, how many stayed: a file of that name is there, or a program has it open)."""
    moved, stayed = [], 0
    for file, folder in files.items():
        there = _get_desktop() / folder / file.name
        try:
            if there.exists():
                raise FileExistsError(there)
            here, new = file.resolve(), not there.parent.exists()
            there.parent.mkdir(exist_ok=True)
            try:
                shutil.move(str(file), str(there))
            except OSError:
                if new:
                    there.parent.rmdir()
                raise
            moved.append((here, there.resolve()))
        except OSError as exc:
            _swallowed(exc)
            stayed += 1
    if moved:
        push_moves(f"{label} ({len(moved)} files)", moved)
    return moved, stayed


def organize_desktop(mode: str = "by_type") -> str:
    def folder(file: Path) -> str:
        return f"{datetime.fromtimestamp(file.stat().st_mtime):%Y-%m}" if mode == "by_date" else _FOLDER_OF.get(file.suffix.lower(), "Others")
    moved, stayed = _move({file: folder(file) for file in _loose_files()}, "organized the desktop")
    said = [f"Desktop organized ({mode}): {len(moved)} files moved.", *(f"{there.name} → {there.parent.name}/" for _here, there in moved[:8])]
    if len(moved) > 8:
        said.append(f"... and {len(moved) - 8} more.")
    if stayed:
        said.append(f"{stayed} file(s) skipped (name conflict or in use).")
    return "\n".join(said)


def clean_desktop() -> str:
    folder = f"Desktop Archive {datetime.now():%Y-%m-%d}"
    moved, stayed = _move(dict.fromkeys(_loose_files(), folder), "archived the desktop")
    left = f" {stayed} file(s) are in use or already there and were left." if stayed else ""
    return (f"Desktop cleaned: {len(moved)} files archived to '{folder}'." if moved else "Desktop is already clean: nothing to archive.") + left


def _bytes(size: int) -> str:
    return f"{size / 1024:.1f} KB" if size < 1024 ** 2 else f"{size / 1024 ** 2:.1f} MB"


def list_desktop() -> str:
    lines = []
    for item in sorted(_get_desktop().iterdir()):
        if item.name.startswith("."):
            continue
        try:
            lines.append(f"📁 {item.name}/ ({len(list(item.iterdir()))} items)" if item.is_dir() else f"📄 {item.name} ({_bytes(item.stat().st_size)})")
        except OSError:
            lines.append(f"📁 {item.name} (cannot be opened)")
    return "\n".join([f"Desktop ({len(lines)} items):", *lines]) if lines else "Desktop is empty."


def get_desktop_stats() -> str:
    desk = _get_desktop()
    files = [item for item in desk.iterdir() if item.is_file()]
    folders = sum(item.is_dir() for item in desk.iterdir())
    return f"Desktop stats ({_OS}):\n  Files   : {len(files)}\n  Folders : {folders}\n  Size    : {_bytes(sum(f.stat().st_size for f in files))}\n  Path    : {desk}"


# ── the tool ─────────────────────────────────────────────────────────────────
def _picture(params: dict, *names: str) -> str:
    """A picture by its path or its address, under whichever of these names the model has put it."""
    asked = next((said for name in names if (said := str(params.get(name) or "").strip())), "")
    return set_wallpaper_from_url(asked) if asked.lower().startswith(("http://", "https://")) else set_wallpaper(asked)


_ACTIONS = {
    "wallpaper": lambda p: _picture(p, "path", "image", "file", "source", "name", "url"),
    "wallpaper_url": lambda p: _picture(p, "url", "link", "path", "image", "source"),
    "current_wallpaper": lambda p: get_current_wallpaper(),
    "organize": lambda p: organize_desktop(p.get("mode") or "by_type"),
    "clean": lambda p: clean_desktop(),
    "list": lambda p: list_desktop(),
    "stats": lambda p: get_desktop_stats(),
}


def desktop_control(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "").lower().strip()
    if action not in _ACTIONS:
        said, all_ = action or str(params.get("task") or ""), ", ".join(_ACTIONS)
        near = difflib.get_close_matches(said.lower(), _ACTIONS, n=1)
        if near:
            return outcome.ask(_ME, f"'{said}' is not a desktop action - did you mean '{near[0]}'?", said=said)
        return outcome.failed(_ME, f"'{said}' is not something this tool does. It handles only: {all_}. For typing, clicking or keyboard shortcuts use "
                              "computer_control; for files use file_controller" if said else f"no action was given - choose one of: {all_}", said=said or None)
    print(f"[Desktop] {action}")
    try:
        return _ACTIONS[action](params)
    except Exception as exc:                                   # noqa: BLE001 - told, never thrown at the voice
        print(f"[Desktop] {action} olmadı: {exc}")
        return outcome.failed(_ME, str(exc), wanted=action)


TOOL = {
    "name": _ME,
    "description": (
        "The desktop itself: its wallpaper and the files lying on it. wallpaper (path) | wallpaper_url (url) | current_wallpaper | organize (into folders by "
        "type or by date) | clean (everything into one dated folder) | list | stats. The path has to be that of a picture that exists: take it as it is from the "
        "tool that made the picture, or find it first with file_controller (find). It can be undone, so set it without asking. Mouse, keys, screenshots and "
        "closing programs are computer_control, opening them open_app, other files file_controller. Go by the status: done was seen, unverified was asked for "
        "but could not be seen (say it that way), ask waits for the user."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": " | ".join(_ACTIONS), "enum": list(_ACTIONS)},
            "path": {"type": "STRING", "description": "wallpaper: the picture's full path; '~' may stand for the home folder"},
            "url": {"type": "STRING", "description": "wallpaper_url: the picture's address"},
            "mode": {"type": "STRING", "description": "organize: by_type | by_date"},
        },
        "required": ["action"],
    },
    "handler": desktop_control,
}
