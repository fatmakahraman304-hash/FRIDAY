"""Windows on the desk: put one on a half or a quarter of a screen, two side by side, and keep a whole arrangement under a name.

"Blender'ı sola, Chrome'u sağa koy", "bu düzeni proje diye kaydet", "proje düzenimi aç". Only the user's own visible windows are touched;
nothing is closed. A kept arrangement remembers program, place and the place's screen, never the titles or what was open in them.
"""
from __future__ import annotations

import sys
import time

PLACES = {"left": (0, 0, .5, 1), "right": (.5, 0, 1, 1), "top": (0, 0, 1, .5), "bottom": (0, .5, 1, 1), "full": (0, 0, 1, 1), "top_left": (0, 0, .5, .5), "top_right": (.5, 0, 1, .5),
          "bottom_left": (0, .5, .5, 1), "bottom_right": (.5, .5, 1, 1), "left_wide": (0, 0, .66, 1), "right_narrow": (.66, 0, 1, 1), "center": (.15, .1, .85, .9)}
_WORDS = (("sol ust", "top_left"), ("sag ust", "top_right"), ("sol alt", "bottom_left"), ("sag alt", "bottom_right"), ("sol", "left"), ("sag", "right"), ("ust", "top"), ("alt", "bottom"),
          ("orta", "center"), ("tam", "full"), ("butun", "full"), ("buyut", "full"))
MOST = 20
_EXE = {"autocad": "acad", "word": "winword", "powerpoint": "powerpnt", "edge": "msedge", "vs code": "code", "vscode": "code", "visual studio code": "code", "dosya gezgini": "explorer", "gezgin": "explorer",
        "not defteri": "notepad", "3ds max": "3dsmax", "d5": "d5 render", "google chrome": "chrome", "tarayici": "chrome", "hesap makinesi": "calculatorapp", "paint": "mspaint"}


def place_of(said: str) -> str:
    from core.turkish import fold
    t = fold(said).replace("-", " ").replace("_", " ")
    key = "_".join(t.split())
    return key if key in PLACES else next((p for w, p in _WORDS if w in t), "")


# ── what Windows is asked ──────────────────────────────────────────────────
def screens() -> list[dict]:
    """The main one first, then from left to right."""
    import win32api
    rows = [win32api.GetMonitorInfo(m[0]) for m in win32api.EnumDisplayMonitors()]
    return sorted(rows, key=lambda m: (not m["Flags"] & 1, m["Work"][0], m["Work"][1]))


def windows() -> list[dict]:
    """The user's windows, front to back: handle, program, title, place, "normal" | "max" | "min"."""
    import os

    import psutil
    import win32con
    import win32gui
    import win32process
    out = []

    def each(h, _):
        if not win32gui.IsWindowVisible(h) or win32gui.GetWindow(h, win32con.GW_OWNER) or win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
            return
        title = win32gui.GetWindowText(h).strip()
        if not title or title in ("Program Manager", "Windows Input Experience") or _cloaked(h):
            return
        pid = win32process.GetWindowThreadProcessId(h)[1]
        if pid == os.getpid():
            return
        try:
            exe = psutil.Process(pid).exe()
        except psutil.Error:
            return
        show, where = win32gui.GetWindowPlacement(h)[1], win32gui.GetWindowPlacement(h)[4]
        state = {win32con.SW_SHOWMAXIMIZED: "max", win32con.SW_SHOWMINIMIZED: "min"}.get(show, "normal")
        out.append({"hwnd": h, "exe": exe, "title": title, "rect": tuple(where if state != "normal" else win32gui.GetWindowRect(h)), "state": state})
    win32gui.EnumWindows(each, None)
    return out


def _cloaked(h) -> bool:
    """A store app that sleeps has a window that is "visible" and yet nowhere."""
    try:
        import ctypes
        v = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(int(h), 14, ctypes.byref(v), 4)
        return bool(v.value)
    except (AttributeError, OSError, ImportError, ValueError):
        return False


def move(hwnd, box, state: str = "normal") -> None:
    import win32con
    import win32gui
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    x, y, r, b = map(int, box)
    win32gui.SetWindowPos(hwnd, 0, x, y, r - x, b - y, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    if state != "normal":
        win32gui.ShowWindow(hwnd, {"max": win32con.SW_MAXIMIZE, "min": win32con.SW_MINIMIZE}[state])


# ── one window ─────────────────────────────────────────────────────────────
def _name(exe: str) -> str:
    return exe.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]


def find(said: str, rows: list[dict]) -> list[dict]:
    """The windows meant, by the program's name or a piece of the title; the front one first."""
    from core import appidentity
    from core.turkish import alike, fold
    q = fold(said).removesuffix(".exe")
    if not q:
        return []
    launcher = _EXE.get(q) or fold(str(appidentity.launcher_name(said))).removesuffix(".exe")
    exact = [r for r in rows if fold(_name(r["exe"])) in (q, launcher)]
    return exact or [r for r in rows if q in fold(_name(r["exe"])) or alike(q, fold(_name(r["exe"])))] or [r for r in rows if len(q) > 2 and q in fold(r["title"])]


def box(screen: dict, place: str) -> tuple:
    left, top, right, bottom = screen["Work"]
    a, b, c, d = PLACES[place]
    w, h = right - left, bottom - top
    return left + round(w * a), top + round(h * b), left + round(w * c), top + round(h * d)


def _screen_of(rect, all_screens) -> int:
    x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    return next((i for i, s in enumerate(all_screens) if s["Work"][0] <= x < s["Work"][2] and s["Work"][1] <= y < s["Work"][3]), 0)


def put(app: str, place: str, screen: int = 0) -> str:
    """screen: 1 = main, 2 = the next; 0 = the one it is on."""
    rows, on = windows(), screens()
    hit = find(app, rows)
    if not hit:
        return f"Açık bir “{app}” penceresi bulamadım."
    if screen > len(on):
        return f"{screen}. ekran yok; bağlı ekran sayısı {len(on)}."
    w = hit[0]
    here = on[screen - 1] if screen else on[_screen_of(w["rect"], on)]
    move(w["hwnd"], box(here, place), "max" if place == "full" else "normal")
    return f"{_name(w['exe'])} yerleşti."


def beside(first: str, second: str) -> str:
    """Two programs: on two screens when there are two, else next to each other."""
    rows, on = windows(), screens()
    a = find(first, rows)
    b = [w for w in find(second, rows) if not a or w["hwnd"] != a[0]["hwnd"]]
    lost = [n for n, w in ((first, a), (second, b)) if not w]
    if lost:
        return f"Açık değil: {', '.join(lost)}. Açayım mı?"
    if len(on) > 1:
        move(a[0]["hwnd"], on[0]["Work"], "max")
        move(b[0]["hwnd"], on[1]["Work"], "max")
        return f"{_name(a[0]['exe'])} ana ekrana, {_name(b[0]['exe'])} ikinci ekrana yerleşti."
    move(a[0]["hwnd"], box(on[0], "left"))
    move(b[0]["hwnd"], box(on[0], "right"))
    return f"{_name(a[0]['exe'])} sola, {_name(b[0]['exe'])} sağa yerleşti."


# ── a whole arrangement ────────────────────────────────────────────────────
def _path():
    from core.identity import data_home
    return data_home() / "pencere_duzenleri.json"


def kept() -> dict:
    from core import statefile
    must = statefile.Must
    return statefile.read(_path(), {}, {"*": [{"exe": must(""), "state": "normal", "screen": 0, "box": must([0.0])}]})


def _write(data: dict) -> None:
    from core import statefile
    if not statefile.write(_path(), data):
        raise OSError("düzen yazılamadı")


def _known(name: str, data: dict) -> str:
    from core.turkish import find as near, fold
    return next((n for n in data if fold(n) == fold(name)), None) or next(iter(near(name, list(data))), "")


def save(name: str) -> str:
    on, rows, seen = screens(), windows(), []
    for w in rows:
        i = _screen_of(w["rect"], on)
        left, top, right, bottom = on[i]["Work"]
        x, y, r, b = w["rect"]
        # as shares of the screen: another monitor or another scale puts it in the same place
        share = [round((x - left) / (right - left), 4), round((y - top) / (bottom - top), 4), round((r - left) / (right - left), 4), round((b - top) / (bottom - top), 4)]
        seen.append({"exe": w["exe"], "state": w["state"], "screen": i, "box": share})
    if not seen:
        return "Kaydedilecek açık pencere yok."
    data = kept()
    name = _known(name, data) or " ".join(name.split())[:40]
    if name not in data and len(data) >= MOST:
        return f"En çok {MOST} düzen tutabilirim; birini sil."
    data[name] = seen
    _write(data)
    return f"“{name}” düzeni kaydedildi: {', '.join(dict.fromkeys(_name(w['exe']) for w in seen))}."


def _start(exe: str) -> bool:
    import os
    from pathlib import Path
    if not Path(exe).is_file():
        return False
    try:
        os.startfile(exe)
        return True
    except OSError:
        return False


def restore(name: str, open_missing: bool = True, wait: float = 15.0) -> str:
    data = kept()
    known = _known(name, data) if name else next(iter(data), "") if len(data) == 1 else ""
    if not known:
        return ("Kayıtlı düzenler: " + ", ".join(data) + ". Hangisi?") if data else "Kayıtlı düzen yok. Pencereleri yerleştirip “bu düzeni kaydet” demen yeter."
    on, want = screens(), list(data[known])
    used, missing = set(), []

    def pass_over(rows):
        left = []
        for w in reversed(want):                              # the back one first, so that the front one ends in front
            hit = next((r for r in rows if r["hwnd"] not in used and r["exe"].casefold() == w["exe"].casefold()), None)
            if hit is None:
                left.insert(0, w)
                continue
            used.add(hit["hwnd"])
            screen = on[w["screen"]] if w["screen"] < len(on) else on[0]
            (l, t, r, b), (x, y, x2, y2) = screen["Work"], (w["box"] + [0, 0, 1, 1])[:4]
            move(hit["hwnd"], (l + (r - l) * x, t + (b - t) * y, l + (r - l) * x2, t + (b - t) * y2), w["state"])
        return left
    want = pass_over(windows())
    opened = [e for e in dict.fromkeys(w["exe"] for w in want) if open_missing and _start(e)]
    end = time.monotonic() + wait
    while opened and want and time.monotonic() < end:
        time.sleep(0.5)
        want = pass_over(windows())
        if not any(w["exe"] in opened for w in want):
            break
    missing = list(dict.fromkeys(_name(w["exe"]) for w in want))
    return f"“{known}” düzeni kuruldu: {len(used)} pencere yerleşti." + (f" Yerleşmeyen: {', '.join(missing)}." if missing else "")


def forget(name: str) -> str:
    data = kept()
    known = _known(name, data)
    if not known:
        return "Bu adla düzen yok."
    data.pop(known)
    _write(data)
    return f"“{known}” düzeni silindi."


def here() -> bool:
    return sys.platform == "win32"
