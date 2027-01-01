"""One command for this computer: sound, brightness, theme, media keys, windows and tabs, Wi-Fi, Bluetooth, power.

What can be read back (sound, brightness, theme, radios) is read back and has an undo; the rest are keys for the window in front, and are told
as keys. Shutting down, sleeping and switching Wi-Fi off wait for the owner's yes. The words of the user are understood here, without a model.
"""
from __future__ import annotations

import ctypes
import difflib
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable, Optional

from core import confirm, outcome, this_pc
from core.lazyimport import LazyModule, installed
from core.swallowed import note as _swallowed
from core.undo import push_undo

_OS = platform.system()                                        # "Windows", "Darwin" or "Linux"
_PYAUTOGUI = installed("pyautogui")
_ME = "computer_settings"


def _set_up(module) -> None:
    module.FAILSAFE, module.PAUSE = True, 0.05


pyautogui = LazyModule("pyautogui", _set_up)


# ── small helpers ────────────────────────────────────────────────────────────
def _hidden() -> dict:
    return {"creationflags": 0x08000000} if _OS == "Windows" else {}        # no black window for a moment


def _ask(*command: str, timeout: float = 5) -> str:
    """What a program of this system answers; '' when it fails."""
    ran = subprocess.run(list(command), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **_hidden())
    return ran.stdout.strip() if ran.returncode == 0 else ""


def _apple(*lines: str, timeout: float = 20) -> str:
    return _ask("osascript", *(part for line in lines for part in ("-e", line)), timeout=timeout)


def _percent(value: float) -> int:
    return min(max(round(value), 0), 100)


def _number(value) -> Optional[int]:
    """The number in 40, "40%", "%40", "yüzde kırk", "sonuna kadar"; None without one."""
    if isinstance(value, (int, float)):
        return None if isinstance(value, bool) else round(value)
    if value is None:
        return None
    if digits := re.search(r"-?\d+(?:[.,]\d+)?", str(value)):
        return round(float(digits[0].replace(",", ".")))
    from core import turkish
    level = turkish.level(value)
    return level[0] if level else None


# ── sound ────────────────────────────────────────────────────────────────────
def _win_endpoint_volume():
    """The master volume of Windows. pycaw hands it over ready since 2025; before that it has to be opened."""
    from core import com_home
    com_home.ready()
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    speakers = AudioUtilities.GetSpeakers()
    if (ready := getattr(speakers, "EndpointVolume", None)) is not None:
        return ready
    from comtypes import CLSCTX_ALL
    opened = getattr(speakers, "_dev", speakers).Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return ctypes.cast(opened, ctypes.POINTER(IAudioEndpointVolume))


def _sink(what: str, *to: str) -> str:
    return _ask("pactl", f"{'set' if to else 'get'}-sink-{what}", "@DEFAULT_SINK@", *to)


def volume_get() -> Optional[int]:
    """0-100, or None when the system does not say."""
    try:
        if _OS == "Windows":
            return _percent(100 * _win_endpoint_volume().GetMasterVolumeLevelScalar())       # the number the slider shows, not decibels
        said = _apple("output volume of (get volume settings)") + "%" if _OS == "Darwin" else _sink("volume")
        level = re.search(r"(\d+)%", said)
        return _percent(int(level[1])) if level else None
    except Exception as exc:                                   # noqa: BLE001 - no sound card, or its tool is missing
        _swallowed(exc)
        return None


def volume_set(value: int) -> None:
    """To this level, and to be heard: a muted computer is unmuted, as its own keys do it."""
    level = _percent(int(value))
    if _OS == "Windows":
        try:
            sound = _win_endpoint_volume()
            sound.SetMasterVolumeLevelScalar(level / 100, None)
            if level and sound.GetMute():
                sound.SetMute(0, None)
        except Exception as exc:                               # noqa: BLE001
            print(f"[Settings] ses doğrudan ayarlanamadı, tuşlarla yapılıyor: {exc}")
            for key, times in (("volumedown", 50), ("volumeup", round(level / 2))):          # a press is two points
                for _ in range(times):
                    pyautogui.press(key)
    elif _OS == "Darwin":
        _apple(f"set volume output volume {level}", *(["set volume output muted false"] if level else []))
    else:
        _sink("volume", f"{level}%")
        if level:
            _sink("mute", "0")


def _volume_step(by: int) -> None:
    now = volume_get()
    if now is not None:
        volume_set(now + by)
    elif _OS == "Windows":
        for _ in range(max(round(abs(by) / 2), 1)):
            pyautogui.press("volumeup" if by > 0 else "volumedown")
    elif _OS == "Darwin":
        _apple(f"set volume output volume (output volume of (get volume settings) {by:+d})")
    else:
        _sink("volume", f"{by:+d}%")


def volume_up(step: int = 10) -> None:
    _volume_step(abs(int(step)))


def volume_down(step: int = 10) -> None:
    _volume_step(-abs(int(step)))


def mute_get() -> Optional[bool]:
    """Is the sound off? None when it cannot be known."""
    try:
        if _OS == "Windows":
            return _win_endpoint_volume().GetMute() == 1
        said = (_apple("output muted of (get volume settings)") if _OS == "Darwin" else _sink("mute")).lower().split()[-1:]
        return {"true": True, "yes": True, "false": False, "no": False}.get(*said) if said else None
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
        return None


def mute_set(muted: bool) -> None:
    """Silent or not, as asked. The key on the keyboard only turns it round, so it is the last resort."""
    if _OS == "Windows":
        try:
            _win_endpoint_volume().SetMute(int(bool(muted)), None)
        except Exception as exc:                               # noqa: BLE001
            print(f"[Settings] sessize alma doğrudan olmadı, tuşla yapılıyor: {exc}")
            pyautogui.press("volumemute")
    elif _OS == "Darwin":
        _apple(f"set volume output muted {str(bool(muted)).lower()}")
    else:
        _sink("mute", str(int(bool(muted))))


def volume_mute() -> None:
    mute_set(True)


def volume_unmute() -> None:
    mute_set(False)


def volume_toggle_mute() -> None:
    now = mute_get()
    if now is not None or _OS == "Darwin":
        mute_set(not now)
    elif _OS != "Windows":
        _sink("mute", "toggle")
    else:
        pyautogui.press("volumemute")


# ── brightness ───────────────────────────────────────────────────────────────
def _wmi(what: str) -> str:
    return _ask("powershell", "-NoProfile", "-Command", f"(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightness{what}")


def _xrandr() -> tuple[str, float]:
    """(the first screen that is plugged in, its brightness 0-1); ('', 1) without xrandr."""
    said = _ask("xrandr", "--verbose") if shutil.which("xrandr") else ""
    screen, level = re.search(r"^(\S+) connected", said, re.M), re.search(r"Brightness:\s*([\d.]+)", said)
    return screen[1] if screen else "", float(level[1]) if level else 1.0


def brightness_get() -> Optional[int]:
    """0-100, or None: a screen on a cable mostly does not say."""
    try:
        if _OS == "Windows":
            return _percent(int(_wmi(").CurrentBrightness").split()[0]))
        if _OS == "Linux" and shutil.which("brightnessctl"):
            return _percent(100 * int(_ask("brightnessctl", "get")) / int(_ask("brightnessctl", "max")))
        if _OS == "Linux":
            screen, level = _xrandr()
            return _percent(100 * level) if screen else None
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
    return None


def _brightness_keys(up: int) -> None:
    """The Mac takes no level, only its two keys; sixteen presses are the whole way."""
    _apple('tell application "System Events"', f"repeat {abs(up)} times", f"key code {144 if up > 0 else 145}", "end repeat", "end tell")


def brightness_set(value: int) -> None:
    level = _percent(int(value))
    if _OS == "Windows":
        _wmi(f"Methods).WmiSetBrightness(1, {level})")
    elif _OS == "Darwin":
        _brightness_keys(-16)
        if level >= 4:
            _brightness_keys(round(level / 6.25))
    elif shutil.which("brightnessctl"):
        _ask("brightnessctl", "set", f"{level}%")
    elif screen := _xrandr()[0]:
        _ask("xrandr", "--output", screen, "--brightness", f"{max(level / 100, 0.1):.2f}")           # darker than that cannot be seen any more


def _brightness_step(by: int) -> None:
    now = brightness_get()
    if now is not None:
        brightness_set(now + by)
    elif _OS == "Darwin":
        _brightness_keys((1 if by > 0 else -1) * max(round(abs(by) / 6.25), 1))


def brightness_up(step: int = 10) -> None:
    _brightness_step(abs(int(step)))


def brightness_down(step: int = 10) -> None:
    _brightness_step(-abs(int(step)))


# ── dark or light ────────────────────────────────────────────────────────────
_THEME_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_THEME_GNOME = ("org.gnome.desktop.interface", "color-scheme")
_THEME_MAC = 'tell app "System Events" to tell appearance preferences to '


def dark_mode_get() -> Optional[bool]:
    try:
        if _OS == "Windows":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME_KEY) as key:
                return not winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
        if _OS == "Darwin":
            return {"true": True, "false": False}.get(_apple(_THEME_MAC + "get dark mode"))
        said = _ask("gsettings", "get", *_THEME_GNOME)
        return "dark" in said if said else None
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[Settings] tema okunamadı: {exc}")
        return None


def dark_mode_set(dark: bool) -> None:
    if _OS == "Windows":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME_KEY, 0, winreg.KEY_SET_VALUE) as key:
            for whose in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(key, whose, 0, winreg.REG_DWORD, int(not dark))
    elif _OS == "Darwin":
        _apple(f"{_THEME_MAC}set dark mode to {str(bool(dark)).lower()}")
    else:
        _ask("gsettings", "set", *_THEME_GNOME, "'prefer-dark'" if dark else "'default'")


def dark_mode() -> None:
    dark_mode_set(not dark_mode_get())


# ── keys for the window in front ─────────────────────────────────────────────
# the action(s) | keys on Windows and Linux | on the Mac ("=": the same with command for ctrl)
_SHORTCUTS = """
close_window, close_tab | ctrl+w | =
full_screen, fullscreen | f11 | ctrl+command+f
switch_window | alt+tab | command+tab
focus_search | ctrl+l | =
pause_video, play_pause | space | space
refresh_page, reload | f5 | command+r
new_tab | ctrl+t | =
next_tab | ctrl+tab | command+shift+bracketright
prev_tab | ctrl+shift+tab | command+shift+bracketleft
go_back | alt+left | command+left
go_forward | alt+right | command+right
zoom_in | ctrl+equal | =
zoom_out | ctrl+minus | =
zoom_reset | ctrl+0 | =
find_on_page | ctrl+f | =
scroll_top | ctrl+home | command+up
scroll_bottom | ctrl+end | command+down
page_up | pageup | pageup
page_down | pagedown | pagedown
copy | ctrl+c | =
paste | ctrl+v | =
cut | ctrl+x | =
undo | ctrl+z | =
redo | ctrl+y | command+shift+z
select_all | ctrl+a | =
save | ctrl+s | =
enter | enter | enter
escape | escape | escape
minimize | win+down | command+m
maximize | win+up | ctrl+command+f
snap_left | win+left | ctrl+option+left
snap_right | win+right | ctrl+option+right
show_desktop | win+d | fn+f11
task_manager | ctrl+shift+esc |
open_settings | win+i |
file_explorer | win+e |
open_run | win+r |
"""


def _keys(line: str) -> tuple[list[str], str, str]:
    names, here, mac = (cell.strip() for cell in line.split("|"))
    return [name.strip() for name in names.split(",")], here, here.replace("ctrl", "command") if mac == "=" else mac


_KEYS = {name: (here, mac) for names, here, mac in map(_keys, _SHORTCUTS.strip().splitlines()) for name in names}

# Where the keys above are missing or mean something else, a program of that system does it: (the first one installed is taken).
_PROGRAMS = {
    ("task_manager", "Darwin"): (["open", "-a", "Activity Monitor"],),
    ("task_manager", "Linux"): (["gnome-system-monitor"], ["xfce4-taskmanager"], ["htop"]),
    ("open_settings", "Darwin"): (["open", "-a", "System Preferences"],),
    ("open_settings", "Linux"): (["gnome-control-center"], ["xfce4-settings-manager"], ["kcmshell5"]),
    ("maximize", "Linux"): (["wmctrl", "-r", ":ACTIVE:", "-b", "add,maximized_vert,maximized_horz"],),
    ("snap_left", "Linux"): (["wmctrl", "-r", ":ACTIVE:", "-e", "0,0,0,960,1080"],),
    ("snap_right", "Linux"): (["wmctrl", "-r", ":ACTIVE:", "-e", "0,960,0,960,1080"],),
}


def _shortcut(name: str) -> None:
    if command := next((c for c in _PROGRAMS.get((name, _OS), ()) if shutil.which(c[0])), None):
        subprocess.Popen(command)
        return
    if name == "file_explorer" and _OS != "Windows":
        from core import open_page
        open_page.path(Path.home())
        return
    keys = _KEYS[name][_OS == "Darwin"].split("+")
    if _OS == "Linux":
        keys = ["super" if key == "win" else key for key in keys]
    if keys != [""]:
        pyautogui.press(keys[0]) if len(keys) == 1 else pyautogui.hotkey(*keys)


def _media(key: str, word: str) -> None:
    """The media keys reach whatever plays, wherever its window is. On Linux the players are asked themselves."""
    if _OS == "Linux" and shutil.which("playerctl"):
        _ask("playerctl", word)
    else:
        pyautogui.press(key)


def media_play_pause() -> None:
    _media("playpause", "play-pause")


def media_next() -> None:
    _media("nexttrack", "next")


def media_previous() -> None:
    _media("prevtrack", "previous")


def media_stop() -> None:
    _media("stop", "stop")


SEEK_PER_PRESS = 5                                             # seconds an arrow key moves YouTube and most players of the web


def _wheel(notches: int) -> None:
    pyautogui.scroll(notches * 120 if _OS == "Windows" else notches)        # Windows counts a notch as 120


def sleep_display() -> None:
    if _OS == "Windows":
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)        # to all windows: the monitor off
    else:
        _ask(*(("pmset", "displaysleepnow") if _OS == "Darwin" else ("xset", "dpms", "force", "off")))


def _radio(action: str, value) -> str:
    """Wi-Fi or Bluetooth on or off, as asked; without a word for which, the other than now. "Wi-Fi'yi aç" while it is on does nothing:
    a bare toggle would have switched it off, and FRIDAY's own connection with it."""
    from core import radios
    kind = radios.BLUETOOTH if "bluetooth" in action else radios.WIFI
    name, word = radios.NAMES[kind], str(value if value is not None else "").strip().casefold()
    try:
        now = radios.get(kind)
    except Exception as exc:
        return outcome.failed("computer_settings", str(exc), wanted=action)
    if word == "status":
        return outcome.done("computer_settings", wanted=action, **{kind: "on" if now else "off"}, verified=True)
    want = True if word in ("on", "true", "1", "yes", "aç", "ac", "açık", "acik") else False if word in ("off", "false", "0", "no", "kapat", "kapalı", "kapali") else not now
    if want == now:
        return outcome.done("computer_settings", wanted=action, already="on" if now else "off", verified=True)

    def switch() -> str:
        try:
            after = radios.put(kind, want)
        except Exception as exc:
            return outcome.failed("computer_settings", str(exc), wanted=action)
        if after != want:
            return outcome.failed("computer_settings", f"{name} still reads {'on' if after else 'off'} - Windows did not accept the change", wanted=action)
        if kind == radios.BLUETOOTH:
            push_undo(f"{name} {'on' if want else 'off'}", lambda: (radios.put(kind, now), f"{name} back as it was.")[1])
        return outcome.done("computer_settings", wanted=action, **{kind: "on" if want else "off"}, verified=True)
    if kind == radios.BLUETOOTH or want:
        return switch()
    if confirm.pending_title():
        return outcome.ask("computer_settings", "there is already a confirmation waiting on screen - the user has to answer that one first", wanted=action)
    title, detail = _WIFI_OFF
    return confirm.request(key="toggle_wifi", title=title, detail=detail, run=switch)

# ── every action by its name ─────────────────────────────────────────────────
ACTION_MAP: dict[str, Callable] = {
    **{name: (lambda name=name: _shortcut(name)) for name in _KEYS},
    "volume_up": volume_up, "volume_down": volume_down, "brightness_up": brightness_up, "brightness_down": brightness_down,
    "mute": volume_mute, "unmute": volume_unmute, "toggle_mute": volume_toggle_mute, "dark_mode": dark_mode,
    "media_play_pause": media_play_pause, "media_stop": media_stop, **dict.fromkeys(("media_next", "next_track"), media_next),
    **dict.fromkeys(("media_previous", "previous_track"), media_previous), **dict.fromkeys(("sleep_display", "screen_off"), sleep_display),
    "lock_screen": this_pc.lock,
}

_WIFI_OFF = ("Wi-Fi kapatılsın mı?", "Wi-Fi kapanırsa FRIDAY'in bağlantısı kesilir; yeniden sesle açamaz.")

RADIOS = {"toggle_wifi", "toggle_bluetooth"}
_POWER = {"shutdown", "restart", "sleep", "cancel_shutdown"}
_WIFI = {"wifi_status", "wifi_list", "wifi_connect"}
_SEEK = {"seek_forward": 1, "fast_forward": 1, "seek_backward": -1, "rewind": -1}
_LEVEL = {"volume_set": "volume", "set_volume": "volume", "brightness_set": "brightness", "set_brightness": "brightness"}
_RELOAD = {"reload_n", "refresh_n", "reload_page_n"}
_REPEATABLE = {"zoom_in", "zoom_out", "next_tab", "prev_tab", "go_back", "go_forward", "page_up", "page_down", "undo", "redo", "enter", "escape",
               "close_tab", "new_tab", "media_next", "media_previous"}                               # worth doing three times when asked so

# Done by another tool, under the name it may be asked for here.
_ELSEWHERE = {
    "screenshot": lambda p, v: {"action": "screenshot"},
    "type_text": lambda p, v: {"action": "type", "text": str(v or p.get("text") or "")},
    "press_key": lambda p, v: {"action": "press", "key": str(v or p.get("key") or "")},
    "close_app": lambda p, v: {"action": "close_app", "app_name": str(v or p.get("app_name") or "")},
}
KNOWN = {*ACTION_MAP, *RADIOS, *_POWER, *_WIFI, *_SEEK, *_LEVEL, *_RELOAD, *_ELSEWHERE, "list_windows", "scroll_up", "scroll_down"}


# ── what was meant ───────────────────────────────────────────────────────────
# What is said in Turkish: every word-beginning of a row must be there. The first row that fits wins, so the narrower ones come first.
_TURKISH = (
    ("toggle_wifi", ("wifi",)), ("toggle_wifi", ("wi-fi",)), ("toggle_bluetooth", ("bluetooth",)), ("toggle_bluetooth", ("blutut",)),
    ("mute", ("ses", "kapat")), ("mute", ("ses", "kes")), ("mute", ("sustur",)), ("mute", ("sessiz",)),
    ("volume_down", ("ses", "kis")), ("volume_down", ("ses", "azalt")), ("volume_down", ("ses", "dusur")), ("volume_down", ("ses", "alcalt")),
    ("volume_up", ("ses", "yukselt")), ("volume_up", ("ses", "artir")), ("volume_up", ("ses", "arttir")), ("unmute", ("ses", "geri")), ("volume_up", ("ses", "ac")),
    ("brightness_down", ("parlak", "kis")), ("brightness_down", ("parlak", "azalt")), ("brightness_down", ("parlak", "dusur")), ("brightness_down", ("ekran", "karart")),
    ("brightness_up", ("parlak", "artir")), ("brightness_up", ("parlak", "arttir")), ("brightness_up", ("parlak", "yukselt")), ("brightness_up", ("parlak", "ac")),
    ("screenshot", ("ekran", "goruntu")), ("full_screen", ("tam", "ekran")), ("lock_screen", ("kilitle",)), ("sleep_display", ("ekran", "kapat")), ("sleep_display", ("ekran", "sondur")),
    ("restart", ("yeniden", "baslat", "bilgisayar")), ("shutdown", ("bilgisayar", "kapat")), ("show_desktop", ("masaustu",)),
    ("new_tab", ("yeni", "sekme")), ("close_tab", ("sekme", "kapat")), ("next_tab", ("sonraki", "sekme")), ("prev_tab", ("onceki", "sekme")),
    ("media_next", ("sonraki", "sark")), ("media_next", ("sonraki", "parca")), ("media_previous", ("onceki", "sark")), ("media_previous", ("onceki", "parca")),
    ("media_play_pause", ("muzig", "durdur")), ("media_play_pause", ("muzik", "durdur")), ("media_play_pause", ("duraklat",)), ("media_play_pause", ("muzig", "devam")),
    ("close_window", ("pencere", "kapat")), ("minimize", ("kucult",)), ("snap_left", ("pencere", "sol")), ("snap_right", ("pencere", "sag")), ("maximize", ("pencere", "buyut")),
    ("zoom_in", ("yakinlas",)), ("zoom_out", ("uzaklas",)), ("zoom_in", ("buyut",)), ("undo", ("geri", "al")), ("redo", ("yinele",)), ("copy", ("kopyala",)), ("paste", ("yapistir",)),
    ("select_all", ("tumunu", "sec")), ("select_all", ("hepsini", "sec")), ("save", ("kaydet",)), ("dark_mode", ("karanlik", "mod")), ("dark_mode", ("koyu",)), ("dark_mode", ("acik", "tema")),
    ("dark_mode", ("aydinlik",)), ("task_manager", ("gorev", "yonetici")), ("file_explorer", ("dosya", "gezgin")),
    ("open_settings", ("ayarlar",)), ("refresh_page", ("sayfa", "yenile")), ("refresh_page", ("yenile",)), ("scroll_bottom", ("en", "alta")), ("scroll_top", ("en", "uste")),
    ("scroll_down", ("asagi",)), ("scroll_up", ("yukari",)), ("go_back", ("geri",)), ("go_forward", ("ileri", "git")),
)


def _turkish_action(description: str) -> dict | None:
    from core import turkish
    words = re.findall(r"[a-z0-9%-]+", turkish.fold(description))
    if any(re.fullmatch(r"(?:kapat|kis|ac|kilitle|baslat|durdur|yukselt|artir|azalt|sil|kaydet)m[ae](?:yin|sin)?", w) for w in words):
        return {"action": "", "value": None}                        # "sesi kapatma": the opposite of the word it begins with
    fits = lambda stems: all(any(w.startswith(s) for w in words) for s in stems)                  # noqa: E731
    level, action = _number(description), next((a for a, stems in _TURKISH if fits(stems)), "")
    to = bool((turkish.level(description) or (0, False))[1])                  # "yirmiye kıs" ends at 20, "yirmi kıs" goes down by 20
    by = not to and any(fits((w,)) for w in ("artir", "arttir", "yukselt"))   # "by 20", not "to 20"
    if to and level is not None and action in ("volume_down", "brightness_down"):
        action = ""
    if fits(("ses",)) and level is not None and action in ("", "volume_up", "unmute") and not by:
        return {"action": "volume_set", "value": max(0, min(100, level))}                          # "sesi kırk yap", "sesi 40'a aç"
    if fits(("parlak",)) and level is not None and action in ("", "brightness_up") and not by:
        return {"action": "brightness_set", "value": max(0, min(100, level))}
    if action == "dark_mode":
        return {"action": action, "value": "off" if fits(("acik",)) or fits(("aydinlik",)) or fits(("kapat",)) else "on"}
    if action in RADIOS:
        asks = any(re.fullmatch(r"m[iu](?:yd[iu]|ym[iu]s)?", w) for w in words)                     # "wifi açık mı"
        return {"action": action, "value": "status" if asks else "off" if fits(("kapa",)) or "off" in words else "on" if fits(("ac",)) or "on" in words else None}
    return {"action": action, "value": level} if action else None

_ENGLISH = {said.strip(): action for action, all_said in {
    "volume_up": "louder, raise volume, turn it up, increase volume", "volume_down": "quieter, lower volume, turn it down, decrease volume",
    "mute": "silence, sound off, no sound", "unmute": "sound on", "brightness_up": "brighter, raise brightness, increase brightness",
    "brightness_down": "dimmer, dim, lower brightness, decrease brightness", "close_window": "close this, close it", "full_screen": "maximise screen",
    "show_desktop": "minimise everything, go to desktop", "lock_screen": "lock, lock the pc, lock computer",
    "sleep_display": "screen off, turn off the screen, display off", "dark_mode": "night mode, light mode, toggle theme",
    "toggle_wifi": "wifi, wi-fi, internet off, internet on", "task_manager": "processes, task list", "screenshot": "capture screen, take a screenshot, snip",
    "refresh_page": "refresh, reload page", "new_tab": "open a tab, open new tab", "shutdown": "power off, turn off the computer, switch off the pc",
    "restart": "reboot, restart the pc", "media_next": "next song, next track, skip song", "media_previous": "previous song, previous track",
}.items() for said in all_said.split(",")}


def _name(text: str) -> str:
    return re.sub(r"[\s-]+", "_", (text or "").strip().lower())


def _detect_action(description: str) -> dict:
    """{"action", "value"} for what was said, "" when it is none of these: a name, Turkish, English, and at last something spelled nearly so."""
    said, name = (description or "").strip(), _name(description)

    def is_(action: str = "", value=None) -> dict:
        return {"action": action, "value": value}
    if not name or name in KNOWN:
        return is_(name)
    if (turkish_ := _turkish_action(said)) is not None:
        return turkish_
    low = said.lower()
    level = re.search(r"\d{1,3}", low)
    if level and re.search(r"volume|sound|\bses|lautstärke|громкость", low):
        return is_("volume_set", _percent(int(level[0])))
    for phrase, action in _ENGLISH.items():
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", low):
            way = re.search(r"\b(on|off)\b", low) if action in RADIOS else None
            return is_(action, way and way[1])
    near = difflib.get_close_matches(name, sorted(KNOWN), n=1, cutoff=0.72)
    inside = [action for action in sorted(KNOWN, key=len, reverse=True) if len(action) > 4 and (action in name or name in action)]
    return is_(next(iter(near + inside), ""))


def _suggest(said: str) -> str:
    near = difflib.get_close_matches(_name(said), sorted(ACTION_MAP), n=5, cutoff=0.3) or sorted(ACTION_MAP)[:12]
    return outcome.ask(_ME, f"'{said}' does not match any computer action - the closest are: {', '.join(near)}. Which was meant?", said=said)


# ── doing it ─────────────────────────────────────────────────────────────────
def _gauge(kind: str) -> tuple[Callable, Callable, str]:
    """(read it, put it, its name) for what can be read back and undone."""
    return {"volume": (volume_get, volume_set, "Volume"), "brightness": (brightness_get, brightness_set, "Brightness"),
            "mute": (mute_get, mute_set, "Sound"), "theme": (dark_mode_get, dark_mode_set, "Theme")}[kind]


def _can_undo(kind: str, what: str, before) -> None:
    """The value it had is what undo puts back; without one there is nothing to put back."""
    if before is not None:
        put, name = _gauge(kind)[1:]
        back = f"{name} back to {before}%." if kind in ("volume", "brightness") else f"{name} back as it was."
        push_undo(what, lambda: (put(before), back)[1])


def _to_level(action: str, value) -> str:
    kind, level = _LEVEL[action], _number(value)
    if level is None:
        return outcome.ask(_ME, "what level should the volume be, from 0 to 100?" if kind == "volume" else "what brightness, from 0 to 100?", wanted=f"{kind}_set")
    level, (read, put, _) = _percent(level), _gauge(kind)
    before = read()
    try:
        put(level)
    except Exception as exc:                                   # noqa: BLE001
        return outcome.failed(_ME, f"the {kind} could not be set: {exc}", wanted=action)
    _can_undo(kind, f"{kind} {before}% → {level}%", before)
    now = read()
    if now is not None:
        return outcome.done(_ME, wanted=action, **{kind: now}, verified=True)
    why = ("this system does not report its volume, so the new level could not be read back" if kind == "volume" else
           "this display does not report its brightness, so the new level could not be read back - an external monitor usually cannot be set from the computer at all")
    return outcome.unverified(_ME, why, wanted=action, asked=level)


def _by_a_step(action: str, value) -> str:
    kind = action.partition("_")[0]
    read, step = _gauge(kind)[0], min(max(abs(_number(value) or 0) or 10, 1), 100)
    before = read()
    ACTION_MAP[action](step)
    now = read()
    if before is None or now is None:
        return outcome.unverified(_ME, f"this system does not report its {kind}, so the change could not be read back", wanted=action)
    _can_undo(kind, f"{kind} ({action})", before)
    if now == before:
        return outcome.unverified(_ME, f"the {kind} still reads {now}% - it may already have been at the limit, or this system may not have accepted the change",
                                  wanted=action, value=now)
    return outcome.done(_ME, wanted=action, **{kind: now}, changed_by=step, verified=True)


def _mute(action: str) -> str:
    before = mute_get()
    ACTION_MAP[action]()
    now = mute_get()
    _can_undo("mute", f"sound ({action})", before)
    if now is None:
        return outcome.unverified(_ME, "this system does not report whether its sound is muted, so the change could not be read back", wanted=action)
    if now != {"mute": True, "unmute": False}.get(action, now if before is None else not before):
        return outcome.unverified(_ME, f"the sound still reads {'muted' if now else 'not muted'}", wanted=action, muted=now)
    return outcome.done(_ME, wanted=action, muted=now, verified=True)


def _theme(value) -> str:
    want, before = str(value).strip().lower() not in ("off", "light", "false", "0", "kapat", "kapali", "kapalı", "açık", "acik"), dark_mode_get()
    named = "dark" if want else "light"
    if before == want:
        return outcome.done(_ME, wanted="dark_mode", already=named, verified=True)
    dark_mode_set(want)
    now = dark_mode_get()
    if now != want:
        return outcome.unverified(_ME, "the theme could not be read back" if now is None else "the theme still reads as before", wanted="dark_mode")
    _can_undo("theme", "theme changed", bool(before))
    return outcome.done(_ME, wanted="dark_mode", theme=named, verified=True)


def _played() -> Optional[float]:
    """Where the player on Linux is, in seconds."""
    try:
        return float(_ask("playerctl", "position"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _seek(action: str, value) -> str:
    seconds, way = max(abs(_number(value) or 0) or 10, 1), _SEEK[action]
    if _OS == "Linux" and shutil.which("playerctl"):
        before = _played()
        _ask("playerctl", "position", f"{seconds}{'+' if way > 0 else '-'}")
        after = _played()
        if before is not None and after is not None and abs(after - before - way * seconds) <= 3:
            return outcome.done(_ME, wanted=action, seconds=seconds, position=round(after), verified=True)
    presses = min(max(round(seconds / SEEK_PER_PRESS), 1), 120)
    for _ in range(presses):
        pyautogui.press("right" if way > 0 else "left")
    return outcome.unverified(_ME, f"sent {presses} arrow-key presses to the window in front - most web players move {SEEK_PER_PRESS} seconds a press, but players "
                              "differ and none reports its position. If the video is on the assistant's own display, use video_player action='seek' instead, "
                              "which is exact", wanted=action, seconds=seconds)


def _scroll(action: str, value) -> str:
    notches = abs(_number(value) or 0) or 5
    notches = min(max(round(notches / 120) if notches > 60 else notches, 1), 60)          # a very large number is in Windows' own unit
    _wheel(notches if action == "scroll_up" else -notches)
    return outcome.done(_ME, wanted=action, notches=notches)


def _press(action: str, value, times) -> str:
    """The rest: keys for the window in front, some of them more than once."""
    count = min(max(_number(times) or _number(value) or 1, 1), 20) if action in _REPEATABLE else 1
    for left in reversed(range(count)):
        ACTION_MAP[action]()
        if left:
            time.sleep(0.08)
    if action == "dark_mode":
        push_undo("dark mode toggled", lambda: (dark_mode(), "Theme switched back.")[1])
    return outcome.done(_ME, wanted=action, times=count if count > 1 else None)


def _do(action: str, value, params: dict) -> str:
    if action in _LEVEL:
        return _to_level(action, value)
    if action in ("volume_up", "volume_down", "brightness_up", "brightness_down"):
        return _by_a_step(action, value)
    if action in ("mute", "unmute", "toggle_mute"):
        return _mute(action)
    if action in _SEEK:
        return _seek(action, value)
    if action in ("scroll_up", "scroll_down"):
        return _scroll(action, value)
    if action in _RELOAD:
        times = max(_number(value) or 1, 1)
        for _ in range(times):
            ACTION_MAP["refresh_page"]()
            time.sleep(0.8)
        return outcome.done(_ME, wanted=action, times=times)
    if action == "dark_mode" and str(value or "").strip():
        return _theme(value)
    if action in ("minimize", "maximize") and str(value or "").strip():
        there = this_pc.show_window(str(value), action)
        return outcome.done(_ME, wanted=action, window=str(value)) if there else outcome.failed(_ME, "no open window has that title", wanted=action, window=str(value))
    return _press(action, value, params.get("times"))


def computer_settings(parameters: dict = None, player=None) -> str:
    if not _PYAUTOGUI:
        return outcome.failed(_ME, "pyautogui is not installed, so the keyboard cannot be driven - run: pip install pyautogui")
    params = parameters or {}
    said, value = (str(params.get(key) or "").strip() for key in ("action", "description")), params.get("value")
    named, described = said
    action = _name(named)
    if action not in KNOWN:                                    # the user's own words, wherever the model has put them
        meant = _detect_action(named.replace("_", " ") or described)
        action, value = meant["action"], meant["value"] if value is None else value
        if not action:
            return _suggest(named or described)
    print(f"[Settings] {action}: {'…' if action in _ELSEWHERE else value} ({_OS})")

    if action in RADIOS:
        return _radio(action, value)
    if action in _POWER:
        return this_pc.power("cancel" if action == "cancel_shutdown" else action, _number(value) or 0)
    if action in _WIFI:
        return this_pc.wifi(action.removeprefix("wifi_"), str(value or "").strip(), str(params.get("password") or ""))
    if action == "list_windows":
        return this_pc.window_list()
    if action in _ELSEWHERE:
        from actions.computer_control import computer_control
        return computer_control(_ELSEWHERE[action](params, value), player)
    try:
        return _do(action, value, params)
    except Exception as exc:                                   # noqa: BLE001 - told, never thrown at the voice
        print(f"[Settings] {action} olmadı: {exc}")
        return outcome.failed(_ME, f"it failed: {exc}", wanted=action)


_OFFERED = """volume_set volume_up volume_down mute unmute toggle_mute brightness_set brightness_up brightness_down sleep_display media_play_pause
media_next media_previous media_stop seek_forward seek_backward pause_video close_window full_screen minimize maximize snap_left snap_right
switch_window show_desktop task_manager focus_search refresh_page close_tab new_tab next_tab prev_tab go_back go_forward zoom_in zoom_out zoom_reset
find_on_page scroll_up scroll_down scroll_top scroll_bottom page_up page_down copy paste cut undo redo select_all save enter escape lock_screen
open_settings file_explorer open_run dark_mode toggle_wifi toggle_bluetooth wifi_status wifi_list wifi_connect list_windows restart shutdown sleep
cancel_shutdown"""

TOOL = {
    "name": _ME,
    "description": (
        "One command for this computer: sound and mute, brightness, dark or light theme, media keys (play/pause, next, previous, seek), windows, browser tabs, "
        "zoom, scrolling, common shortcuts, lock, Wi-Fi and Bluetooth on or off, the Wi-Fi networks and joining one, shutdown or restart (also in N minutes, "
        "and calling it off), sleep. Typing words, pressing a named key, screenshots, the clipboard and closing a program belong to computer_control. "
        "A level the user names is volume_set or brightness_set with that number ('sesi 100 yap', 'sonuna kadar' = 100, 'yarıya' = 50); an amount to change "
        "by is the _up or _down action with the amount (no amount = 10); never reach a level by repeating up or down. `times` repeats a key (zoom_in, "
        "next_tab, go_back, undo...). Media keys reach the player without its window; seek_forward and seek_backward take seconds and act on the window in "
        "front (a video on the assistant's own display is video_player's). restart, shutdown, sleep and switching Wi-Fi off only put a question on the "
        "user's screen: never say they are done. Sound, brightness and theme can be taken back with the `undo` tool."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "One of: " + " | ".join(_OFFERED.split())},
            "description": {"type": "STRING", "description": "Only when no action fits: what the user said."},
            "value": {"type": "STRING", "description": (
                "volume_set, brightness_set: the level 0-100. The _up and _down actions: how much (10). seek: seconds. scroll: notches of the wheel. "
                "dark_mode: on | off (light). toggle_wifi, toggle_bluetooth: on | off | status. shutdown, restart: in how many minutes (now). "
                "wifi_connect: the network's name. minimize, maximize: a word of the window's title (none: the window in front).")},
            "password": {"type": "STRING", "description": "wifi_connect: the password of a new network"},
            "times": {"type": "INTEGER", "description": "How often to press a repeatable key (1)."},
        },
        "required": [],
    },
    "handler": computer_settings,
}
