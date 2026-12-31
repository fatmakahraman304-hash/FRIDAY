"""Steam and Epic: which games there are, installing and updating them, and doing that every night.

What is installed is read from the files the two programs keep themselves; what they should do is told through their own addresses (steam://…).
Whether a game is really downloading is Steam's to say, in the same files.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import string
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

if __name__ == "__main__":                                     # the nightly task starts this file by itself
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import is_linux, is_mac, is_windows
from core import this_pc
from core.swallowed import note as _swallowed

# How people call them, where the shop's own search would take another game or none.
_KNOWN = {said.strip(): (number, name) for line in """
578080 | PUBG: Battlegrounds | pubg, pubg battlegrounds, battlegrounds
271590 | Grand Theft Auto V | gta5, gta v, gta 5
730 | Counter-Strike 2 | cs2, csgo, cs go, counter strike 2, counter strike
570 | Dota 2 | dota2, dota
1091500 | Cyberpunk 2077 | cyberpunk
1172470 | Apex Legends | apex
440 | Team Fortress 2 | tf2
550 | Left 4 Dead 2 | l4d2
238960 | Path of Exile | poe
1063730 | New World: Aeternum | new world
252490 | Rust | rust
892970 | Valheim | valheim
1245620 | ELDEN RING | elden ring
945360 | Among Us | among us
1097150 | Fall Guys | fall guys
252950 | Rocket League | rocket league
230410 | Warframe | warframe
1085660 | Destiny 2 | destiny 2
236390 | War Thunder | war thunder
552990 | World of Warships | world of warships
""".strip().splitlines() for number, name, names in [[cell.strip() for cell in line.split("|")]] for said in (*names.split(","), name.lower())}

READY, WAITING, LOADING = {4}, {6, 516}, {1026}                # Steam's own "StateFlags"


# ── small helpers ────────────────────────────────────────────────────────────
def _tell(*command, **more) -> subprocess.CompletedProcess:
    hidden = {"creationflags": 0x08000000} if is_windows() else {}
    return subprocess.run([str(part) for part in command], capture_output=True, text=True, errors="replace", **hidden, **more)


def _first_there(paths: Iterable[Path]) -> Optional[Path]:
    return next((path for path in paths if path.exists()), None)


def _registry(program: str, value: str) -> list[str]:
    """What an installer has written down on Windows, wherever it has."""
    import winreg
    said = []
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\"), (winreg.HKEY_CURRENT_USER, "SOFTWARE\\")):
        try:
            with winreg.OpenKey(hive, key + program) as opened:
                said.append(str(winreg.QueryValueEx(opened, value)[0]))
        except OSError:
            continue
    return said


def _program_folders() -> list[Path]:
    return [Path(folder) for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA") if (folder := os.environ.get(name))]


def _runs(windows: str, mac: str, linux: str) -> bool:
    try:
        if is_windows():
            return windows.lower() in _tell("tasklist", "/FI", f"IMAGENAME eq {windows}").stdout.lower()
        return bool(_tell("pgrep", "-x", mac if is_mac() else linux).stdout.strip())
    except OSError as exc:
        _swallowed(exc)
        return False


def _names(games: list, most: int) -> str:
    named = [game["name"] if isinstance(game, dict) else game for game in games]
    return ", ".join(named[:most]) + (f" and {len(named) - most} more" if len(named) > most else "")


def _by_name(games: list[dict], name: str) -> list[dict]:
    return [game for game in games if name.lower() in game["name"].lower()]


# ── Steam: where it is and what it has ───────────────────────────────────────
def _find_steam_path() -> Optional[Path]:
    home = Path.home()
    if is_mac():
        return _first_there([home / "Library/Application Support/Steam", Path("/Applications/Steam.app/Contents/MacOS")])
    if is_linux():
        return _first_there([home / ".steam/steam", home / ".steam/root", home / ".local/share/Steam", Path("/usr/share/steam"), Path("/opt/steam")])
    places = [Path(said) for said in _registry(r"Valve\Steam", "InstallPath")] + [folder / "Steam" for folder in _program_folders()]
    places += [Path(f"{disk}:/Steam") for disk in "CDEF"]
    return next((place for place in places if (place / "steam.exe").exists()), None)


def _steam_exe(steam_path: Path) -> Path:
    return steam_path / "steam.exe" if is_windows() else Path("/Applications/Steam.app/Contents/MacOS/steam_osx") if is_mac() else steam_path / "steam.sh"


def _launch_steam_url(exe: Path, url: str) -> None:
    subprocess.Popen(["open", url] if is_mac() else ["xdg-open", url] if is_linux() else [str(exe), url])


def _get_steam_games(steam_path: Path) -> list[dict]:
    """Every installed game, on every disk Steam was given."""
    folders, listed = {steam_path / "steamapps"}, steam_path / "steamapps" / "libraryfolders.vdf"
    if listed.exists():
        for path in re.findall(r'"path"\s+"([^"]+)"', listed.read_text(encoding="utf-8", errors="ignore")):
            folders.add(Path(path.replace("\\\\", "/")) / "steamapps")
    games = {}
    for manifest in (file for folder in sorted(folders) for file in sorted(folder.glob("appmanifest_*.acf"))):
        try:
            said = dict(re.findall(r'"(appid|name|StateFlags|SizeOnDisk)"\s+"([^"]*)"', manifest.read_text(encoding="utf-8", errors="ignore")))
            games[said["appid"]] = {"id": said["appid"], "name": said["name"], "state": int(said.get("StateFlags") or 0), "size": int(said.get("SizeOnDisk") or 0)}
        except (OSError, KeyError, ValueError) as exc:         # one it is writing just now
            _swallowed(exc)
    return list(games.values())


def _is_steam_running() -> bool:
    return _runs("steam.exe", "steam_osx", "steam")


def _ensure_steam_running(steam_path: Path) -> bool:
    if _is_steam_running():
        return True
    exe = _steam_exe(steam_path)
    if not exe.exists():
        print(f"[GameUpdater] Steam bulunamadı: {exe}")
        return False
    print("[GameUpdater] Steam başlatılıyor")
    subprocess.Popen(["open", "-a", "Steam"] if is_mac() else [str(exe)])
    for _ in range(20):
        time.sleep(1)
        if _is_steam_running():
            time.sleep(4)                                      # its window comes a little later
            if is_windows() and _choose_first_player():
                time.sleep(2)
            return True
    print("[GameUpdater] Steam başlamadı")
    return False


def _choose_first_player() -> bool:
    """"Who is playing?" is a small window with a coloured picture for each account; the first of them is clicked. Without a picture nothing is."""
    try:
        import numpy as np
        import pyautogui
        import pygetwindow
        window = next((w for w in pygetwindow.getAllWindows() if "steam" in w.title.lower() and w.visible and 200 < w.width < 900 and w.height < 700), None)
        if window is None:
            return False
        seen = np.asarray(pyautogui.screenshot(region=(window.left, window.top, window.width, window.height)).convert("RGB")).astype(int)
        top, left = window.height // 3, window.width // 5
        middle = seen[top:window.height * 3 // 4, left:window.width * 4 // 5]
        colour = (middle.max(axis=2) > 60) & (middle.max(axis=2) - middle.min(axis=2) > 40)
        across = np.flatnonzero(colour.any(axis=0))
        if not len(across):
            return False
        first = across[across < across[0] + min(90, middle.shape[1] // 4)]
        down = np.flatnonzero(colour[:, first].any(axis=1))
        pyautogui.click(window.left + left + int(first.mean()), window.top + top + int(down.mean()))
        print("[GameUpdater] Steam'in ilk hesabı seçildi")
        return True
    except Exception as exc:                                   # noqa: BLE001 - then the user chooses
        print(f"[GameUpdater] Steam hesabı seçilemedi: {exc}")
        return False


def _search_steam_appid(game_name: str) -> tuple[Optional[str], Optional[str]]:
    """(number, name) of a game: from the library, from what people call it, or from the shop."""
    said, steam = game_name.lower().strip(), _find_steam_path()
    if steam and (here := _by_name(_get_steam_games(steam), said)):
        return here[0]["id"], here[0]["name"]
    if said in _KNOWN:
        return _KNOWN[said]
    if near := next((known for name, known in _KNOWN.items() if len(said) > 3 and (said in name or len(name) > 3 and re.search(rf"\b{re.escape(name)}\b", said))), None):
        return near
    try:
        from urllib.parse import quote
        from urllib.request import Request, urlopen
        ask = Request(f"https://store.steampowered.com/api/storesearch/?term={quote(game_name)}&l=english&cc=US", headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(ask, timeout=6) as answer:
            found = json.load(answer).get("items") or []
        if found:
            return str(found[0]["id"]), found[0]["name"]
    except Exception as exc:                                   # noqa: BLE001 - no internet, or the shop is down
        print(f"[GameUpdater] mağazada aranamadı: {exc}")
    return None, None


# ── Steam: updating and installing ───────────────────────────────────────────
def _update_steam_games(steam_path: Path, game_name: str = None) -> str:
    if not _ensure_steam_running(steam_path):
        return "Steam does not start."
    games = _get_steam_games(steam_path)
    if not games:
        return "There is no game in Steam here."
    wanted = _by_name(games, game_name) if game_name else games
    if not wanted:
        return f"Game '{game_name}' not found. Installed: {_names(games, 5)}."
    asked, failed = [], []
    for game in wanted:
        if game["state"] in READY | LOADING:
            continue
        try:
            _launch_steam_url(_steam_exe(steam_path), f"steam://update/{game['id']}")
            asked.append(game)
            time.sleep(0.3)
        except OSError as exc:
            failed.append(f"{game['name']}: {exc}")
    loading, ready = ([game for game in wanted if game["state"] in state] for state in (LOADING, READY))
    said = [asked and f"Update started for: {_names(asked, 3)}.", loading and f"Already updating: {_names(loading, 8)}.",
            ready and (f"{ready[0]['name']} is already up to date." if game_name else f"{len(ready)} game(s) already up to date."),
            failed and f"Errors: {'; '.join(failed)}."]
    return " ".join(part for part in said if part)


def _install_steam_game(steam_path: Path, game_name: str = None, app_id: str = None) -> str:
    if not _ensure_steam_running(steam_path):
        return "Steam does not start."
    if not (game_name or app_id):
        return "Which game? Say its name or its AppID."
    exe, games = _steam_exe(steam_path), _get_steam_games(steam_path)
    here = next(iter([game for game in games if game["id"] == str(app_id)] if app_id else _by_name(games, game_name)), None)
    if here:
        if here["state"] in WAITING:
            _launch_steam_url(exe, f"steam://update/{here['id']}")
            return f"'{here['name']}' has a pending update. Update started."
        how = "already installed and up to date" if here["state"] in READY else "currently downloading or updating" if here["state"] in LOADING else "already installed"
        return f"'{here['name']}' is {how}."
    if not app_id:
        app_id, found = _search_steam_appid(game_name)
        game_name = found or game_name
        if not app_id:
            return f"Could not find '{game_name}' on Steam. Try providing the AppID directly."
    named = game_name or str(app_id)
    try:
        _launch_steam_url(exe, f"steam://install/{app_id}")
    except OSError as exc:
        return f"Install failed: {exc}"
    if is_windows():
        threading.Thread(target=_handle_install_dialog, args=(named,), name="steam-install", daemon=True).start()
    return f"Install started for '{named}'. Steam will open the download dialog."


# Steam's install window, on Windows: the disk with the most room, then "Install". Read in English and Turkish.
_GO_ON = ["install", "yükle", "next", "ileri", "ok", "tamam"]


def _roomiest_disk() -> str:
    free = {}
    for disk in string.ascii_uppercase:
        try:
            free[disk] = shutil.disk_usage(f"{disk}:\\").free
        except OSError:
            continue
    return max(free, key=free.get, default="")


def _controls(window, kind: str = "") -> list:
    try:
        return list(window.descendants(control_type=kind) if kind else window.descendants())
    except Exception as exc:                                   # noqa: BLE001 - it has just closed
        _swallowed(exc)
        return []


def _select_drive_in_dialog(dialog, drive_letter: str) -> bool:
    disk = f"{drive_letter.upper()}:"
    for kind in ("ListItem", "RadioButton"):
        for row in _controls(dialog, kind):
            if disk in row.window_text().upper():
                row.click_input()
                return True
    for box in _controls(dialog, "ComboBox"):
        try:
            at = next((i for i, text in enumerate(box.texts()) if disk in text.upper()), None)
            if at is not None:
                box.select(at)
                return True
        except Exception as exc:                               # noqa: BLE001
            _swallowed(exc)
    return False


def _click_button(window, keywords: list[str]) -> bool:
    for button in _controls(window, "Button"):
        text = button.window_text().lower().strip()
        if text and any(re.search(rf"\b{re.escape(word)}\b", text) for word in keywords):
            button.click_input()
            return True
    return False


def _handle_install_dialog(game_name: str) -> str:
    by_hand = f"Please choose the disk and click Install in Steam for '{game_name}'."
    try:
        from core import com_home
        com_home.ready()
        from pywinauto import Desktop
        dialog, until = None, time.monotonic() + 20
        while dialog is None and time.monotonic() < until:
            time.sleep(0.5)
            for window in Desktop(backend="uia").windows(title_re=r"(?i).*(install|yükle|steam).*", visible_only=True):
                words = " ".join(control.window_text() for control in _controls(window)).upper()
                if window.rectangle().width() > 300 and re.search(r"\b[C-Z]:|INSTALL|YÜKLE", words):
                    dialog = window
                    break
        if dialog is None:
            said = by_hand
        else:
            dialog.set_focus()
            time.sleep(0.4)
            disk = _roomiest_disk()
            chosen = bool(disk) and _select_drive_in_dialog(dialog, disk)
            said = f"Clicked Install for '{game_name}' on {disk + ':' if chosen else 'the disk Steam had chosen'}." if _click_button(dialog, _GO_ON) else by_hand
    except Exception as exc:                                   # noqa: BLE001 - the window stays open for the user
        print(f"[GameUpdater] kurulum penceresi okunamadı: {exc}")
        said = by_hand
    print(f"[GameUpdater] {said}")
    return said


def _get_download_status(steam_path: Path) -> str:
    games = _get_steam_games(steam_path)
    loading, waiting = ([game for game in games if game["state"] in state] for state in (LOADING, WAITING))
    said = [f"Downloading: {_names(loading, 8)}." if loading else "", f"Pending updates: {_names(waiting, 5)}." if waiting else ""]
    return " ".join(filter(None, said)) or "No active downloads or pending updates."


def _watch_and_shutdown(steam_path: Path, speak=None, check_interval: int = 30, timeout_hours: int = 12) -> None:
    """Off when the download has ended. It waits two minutes for one to begin, and half a day for it to end."""
    say = speak or (lambda _text: None)

    def loading() -> list[dict]:
        return [game for game in _get_steam_games(steam_path) if game["state"] in LOADING]
    for _ in range(24):
        time.sleep(5)
        if now := loading():
            break
    else:
        return
    say(f"Download started for {_names(now, 5)}. I'll shut down when done.")
    until = time.monotonic() + timeout_hours * 3600
    while time.monotonic() < until:
        time.sleep(check_interval)
        if not loading():
            say("Download complete. Shutting down now.")
            time.sleep(5)
            this_pc.power_now("shutdown")
            return
    say("Download taking too long. Cancelling auto-shutdown.")


# ── Epic ─────────────────────────────────────────────────────────────────────
def _find_epic_exe() -> Optional[Path]:
    if is_mac():
        return _first_there([Path("/Applications/Epic Games Launcher.app/Contents/MacOS/EpicGamesLauncher")])
    if is_linux():
        return _first_there([Path.home() / ".local/bin/heroic", Path("/usr/bin/heroic")])
    exe = Path("Binaries", "Win64", "EpicGamesLauncher.exe")
    return _first_there([Path(said) / exe for said in _registry(r"EpicGames\EpicGamesLauncher", "AppDataPath")]
                        + [folder / name / "Portal" / exe for folder in _program_folders() for name in ("Epic Games/Launcher", "EpicGamesLauncher")])


def _epic_manifests_path() -> Optional[Path]:
    home = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) if is_windows() else Path.home() / "Library/Application Support"
    return None if is_linux() else _first_there([home / "Epic/EpicGamesLauncher/Data/Manifests"])


def _get_epic_games() -> list[dict]:
    folder, games = _epic_manifests_path(), []
    for item in sorted(folder.glob("*.item")) if folder else ():
        try:
            said = json.loads(item.read_text(encoding="utf-8"))
            if name := said.get("DisplayName") or said.get("AppName"):
                games.append({"id": said.get("AppName", ""), "name": name})
        except (OSError, ValueError) as exc:
            _swallowed(exc)
    return games


def _is_epic_running() -> bool:
    return _runs("EpicGamesLauncher.exe", "EpicGamesLauncher", "heroic")


def _update_epic_games(epic_exe: Path, game_name: str = None) -> str:
    """Epic updates a game when it is looked at, so each is shown to it; there is no "update" to ask for."""
    games = _get_epic_games()
    wanted = _by_name(games, game_name) if game_name else games[:10]
    if game_name and not wanted:
        return f"'{game_name}' not found in Epic."

    def show(game: dict) -> None:
        url = f"com.epicgames.launcher://apps/{game['id']}?action=launch&silent=true"
        subprocess.Popen(["open", url] if is_mac() else [str(epic_exe), url])
    try:
        if game_name:
            show(wanted[0])
            return f"Opened Epic for '{wanted[0]['name']}'."
        if is_windows() and _is_epic_running():
            for game in wanted:
                show(game)
                time.sleep(0.5)
            return f"Triggered update check for {len(wanted)} Epic game(s)."
        subprocess.Popen(["open", "-a", "Epic Games Launcher"] if is_mac() else [str(epic_exe)])
        return "Epic Games Launcher opened." + (f" {len(games)} game(s) will be checked." if games else "")
    except OSError as exc:
        return f"Epic launch failed: {exc}"


# ── every night ──────────────────────────────────────────────────────────────
TASK, LABEL = "FRIDAY_GameUpdater", "com.friday.gameupdater"
TASKS = (TASK, "AETHER_GameUpdater")                           # the second: made by a version before the rename
LABELS = (LABEL, "com.aether.gameupdater")
_COMMAND = (sys.executable, str(Path(__file__).resolve()), "--scheduled")


def _set(at: str, ran: subprocess.CompletedProcess) -> str:
    return f"Daily game update scheduled at {at}." if ran.returncode == 0 else f"Scheduling failed: {ran.stderr.strip()}"


def _schedule_windows(hour: int, minute: int) -> str:
    _cancel_windows()
    at = f"{hour:02d}:{minute:02d}"
    return _set(at, _tell("schtasks", "/Create", "/TN", TASK, "/TR", '"{}" "{}" {}'.format(*_COMMAND), "/SC", "DAILY", "/ST", at, "/F"))


def _cancel_windows() -> bool:
    return 0 in [_tell("schtasks", "/Delete", "/TN", task, "/F").returncode for task in TASKS]


def _agent(label: str) -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"


def _schedule_mac(hour: int, minute: int) -> str:
    import plistlib
    _cancel_mac()
    _agent(LABEL).parent.mkdir(parents=True, exist_ok=True)
    _agent(LABEL).write_bytes(plistlib.dumps({"Label": LABEL, "ProgramArguments": list(_COMMAND), "StartCalendarInterval": {"Hour": hour, "Minute": minute}, "RunAtLoad": False}))
    return _set(f"{hour:02d}:{minute:02d}", _tell("launchctl", "load", _agent(LABEL)))


def _cancel_mac() -> bool:
    there = [_agent(label) for label in LABELS if _agent(label).exists()]
    for file in there:
        _tell("launchctl", "unload", file)
        file.unlink()
    return bool(there)


def _cron() -> tuple[list[str], list[str]]:
    """(this program's lines, everybody else's)."""
    lines = _tell("crontab", "-l").stdout.splitlines()
    ours = [line for line in lines if any(task in line for task in TASKS) or _COMMAND[1] in line]
    return ours, [line for line in lines if line not in ours]


def _write_cron(lines: list[str]) -> subprocess.CompletedProcess:
    return _tell("crontab", "-", input="".join(line + "\n" for line in lines))


def _schedule_linux(hour: int, minute: int) -> str:
    return _set(f"{hour:02d}:{minute:02d}", _write_cron([*_cron()[1], f"{minute} {hour} * * * {' '.join(_COMMAND)}  # {TASK}"]))


def _cancel_linux() -> bool:
    ours, others = _cron()
    return bool(ours) and _write_cron(others).returncode == 0


def _schedule_daily_update(hour: int = 3, minute: int = 0) -> str:
    return (_schedule_windows if is_windows() else _schedule_mac if is_mac() else _schedule_linux)(hour, minute)


def _cancel_scheduled_update() -> str:
    gone = (_cancel_windows if is_windows() else _cancel_mac if is_mac() else _cancel_linux)()
    return "Scheduled update cancelled." if gone else "No scheduled update found."


def _get_schedule_status() -> str:
    if is_mac():
        there = any(_agent(label).exists() for label in LABELS)
        return "Game update is scheduled." if there else "No game update is planned."
    if is_linux():
        ours = _cron()[0]
        return f"Game update is scheduled: {ours[0].split('#')[0].strip()}" if ours else "No game update is planned."
    for task in TASKS:
        asked = _tell("schtasks", "/Query", "/TN", task, "/FO", "LIST")
        if asked.returncode == 0:
            when = next((line.strip() for line in asked.stdout.splitlines() if re.search(r"\d{1,2}[:.]\d{2}", line)), "")
            return f"Game update scheduled. {when}".strip()
    return "No game update is planned."


# ── the tool ─────────────────────────────────────────────────────────────────
def _list(where: str, games: list[dict]) -> str:
    return f"{where} ({len(games)} games): {_names(games, 8)}." if games else f"{where}: No games found."


def _steam(action: str, name: Optional[str], app_id: Optional[str], off: bool, speak) -> str:
    steam = _find_steam_path()
    if not steam:
        return "Steam: Not installed."
    if action == "list":
        return _list("Steam", _get_steam_games(steam))
    if action == "download_status":
        return _get_download_status(steam)
    if app_id or name and not _by_name(_get_steam_games(steam), name):
        said = _install_steam_game(steam, game_name=name, app_id=app_id)
    elif action == "install" and not name:
        return "Steam: Please specify a game name to install."
    else:
        said = _update_steam_games(steam, game_name=name)
    if off:
        threading.Thread(target=_watch_and_shutdown, args=(steam, speak), name="game-shutdown", daemon=True).start()
        said += " Auto-shutdown enabled."
    return f"Steam: {said}"


def _epic(action: str, name: Optional[str]) -> str:
    if is_linux():
        return "Epic: Not natively supported on Linux. Use Heroic Launcher."
    if action == "list":
        return _list("Epic", _get_epic_games())
    if action == "download_status":
        return "Epic download status not available directly."
    exe = _find_epic_exe()
    return f"Epic: {_update_epic_games(exe, game_name=name)}" if exe else "Epic: Not installed."


def game_updater(parameters: dict, player=None, speak=None) -> str:
    asked = parameters or {}

    def text(key: str, default: str = "") -> str:
        return str(asked.get(key) or default).strip()
    action, platform = text("action", "update").lower(), text("platform", "both").lower()
    if action == "schedule":
        hour, minute = (int(asked.get(key) if asked.get(key) is not None else default) for key, default in (("hour", 3), ("minute", 0)))
        return _schedule_daily_update(hour, minute) if 0 <= hour < 24 and 0 <= minute < 60 else "Scheduling failed: that is not a time of the day."
    if action in ("cancel_schedule", "schedule_status"):
        return _cancel_scheduled_update() if action == "cancel_schedule" else _get_schedule_status()
    if action not in ("update", "install", "list", "download_status"):
        return f"Unknown action: '{action}'."
    name, app_id = text("game_name") or None, text("app_id") or None
    said = []
    if platform in ("steam", "both"):
        said.append(_steam(action, name, app_id, text("shutdown_when_done").lower() == "true", speak))
    if platform in ("epic", "both") and not (platform == "both" and (app_id or name and not _by_name(_get_epic_games(), name))):
        said.append(_epic(action, name))                       # a game that is asked for by name and is not Epic's has been Steam's to do
    out = " | ".join(said) or "Nothing to do."
    if action in ("update", "install"):
        if player:
            player.write_log(f"🎮 Oyun güncelleme: {out[:100]}")
        if speak:
            speak(out)
    return out


def _field(kind: str, said: str) -> dict:
    return {"type": kind, "description": said}


TOOL = {
    "name": "game_updater",
    "description": (
        "Everything about Steam and Epic games: installing, downloading and updating them, which are installed, how a download is going, updating them every "
        "night. Any request about a game on Steam or Epic comes straight here, never to browser_control or web_search."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": _field("STRING", "update | install | list | download_status | schedule | cancel_schedule | schedule_status (update)"),
            "platform": _field("STRING", "steam | epic | both (both)"),
            "game_name": _field("STRING", "The game's name, a part of it is enough"),
            "app_id": _field("STRING", "install: Steam's number of the game, when known"),
            "hour": _field("INTEGER", "schedule: the hour, 0-23 (3)"),
            "minute": _field("INTEGER", "schedule: the minute, 0-59 (0)"),
            "shutdown_when_done": _field("BOOLEAN", "Switch the computer off when the download has ended"),
        },
        "required": [],
    },
    "handler": game_updater,
}


if __name__ == "__main__" and "--scheduled" in sys.argv:
    print(f"[GameUpdater] {datetime.now():%H:%M} {game_updater({'action': 'update'})}")
