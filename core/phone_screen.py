"""The screen under the owner's finger: what the phone sees of this computer and what it touches (web/laptop.js).

Used by gui/line_page.py, the process of the direct line, and by core/phone_panel.py when there is only the slow way. It carries out
what a finger did on the phone and nothing else; there is no model in between. No Qt here.
"""
from __future__ import annotations

import io
import time

from core.swallowed import note as _swallowed

KEYS = {"enter", "esc", "tab", "backspace", "delete", "space", "up", "down", "left", "right", "home", "end", "pageup", "pagedown", "win",
        "f5", "f11", "alt+tab", "alt+f4", "ctrl+c", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+y", "ctrl+a", "ctrl+s", "ctrl+w", "ctrl+t", "win+d", "shift+tab"}
WIDTHS = (480, 1920)


def _gui():
    try:
        import pyautogui
    except SystemExit as exc:                        # its helper leaves this way where Python came without tkinter
        raise RuntimeError(f"fare ve klavye kullanılamıyor: {exc}") from None
    pyautogui.PAUSE = 0
    pyautogui.FAILSAFE = False                       # the corner stop is for FRIDAY's own agents; a finger may touch the Start button
    return pyautogui


def ready() -> None:
    """Everything the first look and the first touch need, loaded."""
    for name in ("mss", "PIL.Image", "PIL.JpegImagePlugin", "core.screenact"):
        try:
            __import__(name)
        except Exception as exc:                     # noqa: BLE001 - said when it is really needed
            _swallowed(exc)
    try:
        _gui()
    except Exception as exc:                         # noqa: BLE001
        _swallowed(exc)


def _monitor(sct, number: int) -> dict:
    mons = sct.monitors[1:] or sct.monitors
    return mons[number] if 0 <= number < len(mons) else mons[0]


def monitors() -> int:
    import mss
    with mss.mss() as sct:
        return max(1, len(sct.monitors) - 1)


class Eye:
    """Pictures of one screen. `look` gives (jpeg, about) or (None, about) when nothing has changed since the last one."""

    def __init__(self, number: int = 0, width: int = 1280, quality: int = 58):
        import mss
        self._sct = mss.mss()
        self.number, self.width, self.quality = int(number), max(WIDTHS[0], min(int(width), WIDTHS[1])), max(25, min(int(quality), 85))
        self._last = None

    def look(self, always: bool = False) -> tuple[bytes | None, dict]:
        from PIL import Image
        mon = _monitor(self._sct, self.number)
        raw = self._sct.grab(mon)
        about = {"w": mon["width"], "h": mon["height"], "at": _pointer(mon)}
        now = hash(bytes(raw.bgra))
        if now == self._last and not always:
            return None, about
        self._last = now
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        if img.width > self.width:
            img = img.resize((self.width, round(img.height * self.width / img.width)), Image.Resampling.BILINEAR)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=self.quality)
        return out.getvalue(), about

    def close(self) -> None:
        self._sct.close()


def _pointer(mon: dict) -> list[float]:
    try:
        x, y = _gui().position()
    except Exception:                                # noqa: BLE001 - a locked screen has no pointer
        return []
    fx, fy = (x - mon["left"]) / mon["width"], (y - mon["top"]) / mon["height"]
    return [round(fx, 4), round(fy, 4)] if 0 <= fx <= 1 and 0 <= fy <= 1 else []


def _number(v, low: float, high: float) -> float:
    n = float(v)
    if n != n:
        raise ValueError("sayı değil")
    return max(low, min(n, high))


def touch(op: str, a: dict) -> dict:
    """One thing the finger did. Raises ValueError for what there is no such thing as."""
    name = str(a.get("name") or "").lower()
    if op == "key" and name not in KEYS:
        raise ValueError("böyle bir tuş yok")
    g = _gui()
    if op in ("tap", "double", "right", "down", "up", "move"):
        import mss
        with mss.mss() as sct:
            mon = _monitor(sct, int(a.get("screen") or 0))
        x = mon["left"] + min(mon["width"] - 1, round(_number(a.get("x"), 0, 1) * mon["width"]))
        y = mon["top"] + min(mon["height"] - 1, round(_number(a.get("y"), 0, 1) * mon["height"]))
        if op == "double":
            g.click(x, y, clicks=2, interval=0.06)
        elif op in ("tap", "right"):
            g.click(x, y, button="right" if op == "right" else "left")
        else:
            g.moveTo(x, y)
            if op != "move":
                (g.mouseDown if op == "down" else g.mouseUp)()
    elif op == "by":                                 # the phone as a touchpad
        g.moveRel(round(_number(a.get("x"), -2000, 2000)), round(_number(a.get("y"), -2000, 2000)))
    elif op == "press":                              # a click where the pointer stands
        g.click(clicks=2 if a.get("twice") else 1, interval=0.06, button="right" if a.get("right") else "left")
    elif op == "scroll":
        g.scroll(round(_number(a.get("by"), -2400, 2400)))
    elif op == "key":
        g.hotkey(*name.split("+"))
    elif op == "type":
        from core import screenact                   # characters, not keys: Turkish letters and @ come out right on every layout
        how, why = screenact._deliver_text(str(a.get("text") or "")[:4000])
        if why:
            raise ValueError(f"yazılamadı: {why}")
        if a.get("enter"):
            time.sleep(0.05)
            g.press("enter")
    else:
        raise ValueError("bilinmeyen dokunuş")
    return {}
