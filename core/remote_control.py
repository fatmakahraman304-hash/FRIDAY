"""
core/remote_control.py — the quick buttons other devices press on this computer (they arrive through core/sync_hub.py).

Volume, media keys, lock and a screenshot, done directly rather than through
the language model: a button pressed on the phone should act at once and the
same way every time. No Qt here (this runs on the sync thread),
and nothing raises — every action returns (ok, message).
"""

from __future__ import annotations
from core.swallowed import note as _swallowed

import base64
import io
import subprocess


def _log(msg: str) -> None:
    """print() that cannot fail (cp1252 consoles, pythonw without a console)."""
    try:
        print(msg)
    except Exception:
        try:
            print(str(msg).encode("ascii", "replace").decode("ascii"))
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

# action -> (what does it in actions/computer_settings.py, Turkish label)
_BUTTONS = {
    "volume_up": ("volume_up", "Ses açıldı"),
    "volume_down": ("volume_down", "Ses kısıldı"),
    "mute": ("volume_toggle_mute", "Ses kapatıldı/açıldı"),
    "play_pause": ("media_play_pause", "Oynat / duraklat"),
    "next": ("media_next", "Sonraki parça"),
    "prev": ("media_previous", "Önceki parça"),
}

ACTIONS = tuple(_BUTTONS) + ("lock", "screenshot")
VOLUME_STEP = 2                                                  # points a press, as the keyboard's own key


def screenshot_jpeg(max_side: int = 1600, quality: int = 70) -> bytes | None:
    """The primary screen as JPEG bytes, or None."""
    try:
        from core import this_pc
        img = this_pc.picture()
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        return buf.getvalue()
    except Exception as exc:
        _log(f"[Remote] screenshot: {exc}")
        return None


def perform(action: str, times: int = 1) -> tuple[bool, str, dict]:
    """Do one quick action. Returns (ok, message, extra)."""
    action = str(action or "").strip()
    times = max(1, min(int(times or 1), 10))
    if action in _BUTTONS:
        name, label = _BUTTONS[action]
        from actions import computer_settings
        do = getattr(computer_settings, name)
        try:
            do(times * VOLUME_STEP) if name in ("volume_up", "volume_down") else do()
        except Exception as exc:
            _log(f"[Remote] {action}: {exc}")
            return False, "Tuşa basılamadı", {}
        return True, label, {}
    if action == "lock":
        from core import this_pc
        ok = this_pc.lock()
        return ok, ("Bilgisayar kilitlendi" if ok else "Kilitlenemedi"), {}
    if action == "screenshot":
        data = screenshot_jpeg()
        if not data:
            return False, "Ekran görüntüsü alınamadı", {}
        return True, "Ekran görüntüsü", {"image": "data:image/jpeg;base64," + base64.b64encode(data).decode()}
    return False, "Bilinmeyen komut", {}


def open_screen_page(url: str, monitor: int = 0) -> tuple[bool, str]:
    """Open the FRIDAY screen page full-screen on this computer — on the TV if
    one is plugged in. monitor: 0 = the last connected display (usually the TV),
    1 = the primary one."""
    left = top = 0
    try:
        import mss
        with mss.mss() as sct:
            mons = sct.monitors[1:]
        if mons:
            m = mons[-1] if monitor == 0 else mons[min(monitor, len(mons)) - 1]
            left, top = int(m["left"]), int(m["top"])
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    flags = [f"--app={url}", "--start-fullscreen", f"--window-position={left},{top}",
             "--autoplay-policy=no-user-gesture-required", "--new-window"]
    from core import friday_chrome, open_page
    exe = friday_chrome.chrome_exe()
    if exe:
        try:
            subprocess.Popen([exe, *flags])
            return True, "Ekran sayfası açıldı"
        except OSError as exc:
            _log(f"[Remote] {exe}: {exc}")
    if open_page.page(url):
        return True, "Ekran sayfası tarayıcıda açıldı (tam ekran için F11)"
    return False, "Tarayıcı açılamadı"
