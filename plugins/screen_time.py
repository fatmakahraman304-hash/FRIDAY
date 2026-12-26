"""Ekran süresi: bilgisayarda hangi uygulamada ne kadar zaman geçti.
Açınca her 30 saniyede öndeki uygulamaya bakar; yalnız bu bilgisayarda tutulur."""
from __future__ import annotations

import sys
import threading
import time
from datetime import date, timedelta

from plugins import _pc_kit as kit

PLUGIN = {
    "name": "screen_time",
    "description": (
        "Bilgisayarda ekran süresi: 'ekran süremi takip et', 'bugün bilgisayarda ne kadar zaman geçirdim', "
        "'en çok hangi uygulamayı kullandım', 'bu hafta', 'Blender'da kaç saat çalıştım' (app), 'takibi kapat'. action: start | report | stop | limit. "
        "period: today | yesterday | week | month. 'YouTube'a / Steam'e günde 1 saat sınır koy' → limit (app, minutes; 0 = kaldır): dolunca bir kez söylenir, hiçbir şey kapatılmaz. Veriler yalnız bu bilgisayarda kalır."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "start | report | stop | limit"},
        "app": {"type": "STRING", "description": "Yalnız bu program"},
        "minutes": {"type": "NUMBER", "description": "limit: günde kaç dakika"},
        "period": {"type": "STRING", "description": "today | yesterday | week | month"},
    }, "required": ["action"]},
}

FILE = "screen_time.json"
STEP = 30
IDLE_LIMIT = 300            # no input this long: not counted
_state = {"on": False}

NAMES = {"chrome": "Chrome", "firefox": "Firefox", "code": "VS Code", "explorer": "Dosya Gezgini",
         "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "spotify": "Spotify", "discord": "Discord",
         "whatsapp": "WhatsApp", "steam": "Steam", "python": "FRIDAY", "pythonw": "FRIDAY", "blender": "Blender",
         "obs64": "OBS", "vlc": "VLC", "teams": "Teams", "ms-teams": "Teams", "notepad": "Not Defteri"}


def app_label(proc: str) -> str:
    base = (proc or "").rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
    base = base[:-4] if base.lower().endswith(".exe") else base
    return NAMES.get(base.lower(), base[:1].upper() + base[1:] if base else "Bilinmeyen")


def add_sample(data: dict, day: str, app: str, seconds: int) -> dict:
    d = data.setdefault(day, {})
    d[app] = d.get(app, 0) + seconds
    for k in sorted(data)[:-60]:          # keep 60 days
        data.pop(k, None)
    return data


def _app_in(data: dict, said: str) -> str:
    from core.turkish import find, fold
    names = list(dict.fromkeys(a for d in data.values() if isinstance(d, dict) for a in d))
    return next((n for n in names if fold(n) == fold(said)), None) or next(iter(find(said, names)), "")


def app_text(data: dict, said: str, today: date | None = None) -> str:
    """One program: today, the last seven days with the busiest one, and the seven before them."""
    today, app = today or date.today(), _app_in(data, said)
    if not app:
        return f"{said} için kayıt yok."

    def on(d):
        return (data.get(d.isoformat()) or {}).get(app, 0)
    week = [(today - timedelta(days=i), on(today - timedelta(days=i))) for i in range(7)]
    total, before = sum(s for _d, s in week), sum(on(today - timedelta(days=i)) for i in range(7, 14))
    best = max(week, key=lambda x: x[1])
    from core.open_data import DAYS_TR
    text = f"{app}: bugün {kit.fmt_minutes(on(today) / 60)}, son 7 günde {kit.fmt_minutes(total / 60)}"
    text += f" (en çok {DAYS_TR[best[0].weekday()]}, {kit.fmt_minutes(best[1] / 60)})" if best[1] else ""
    return text + (f"; önceki 7 günde {kit.fmt_minutes(before / 60)}." if before else ".")


def passed(data: dict, limits: dict, told: set, today: str) -> list[str]:
    """The programs whose limit for the day has just been reached; each once a day."""
    out = []
    for app, minutes in limits.items():
        used = (data.get(today) or {}).get(app, 0) / 60
        if minutes and used >= minutes and (today, app) not in told:
            told.add((today, app))
            out.append(f"{app} için koyduğun günlük {kit.fmt_minutes(minutes)} doldu.")
    return out


def report_text(data: dict, period: str, today: date | None = None) -> str:
    today = today or date.today()
    if period == "yesterday":
        days, label = [today - timedelta(days=1)], "Dün"
    elif period == "week":
        days, label = [today - timedelta(days=i) for i in range(7)], "Son 7 günde"
    elif period == "month":
        days, label = [today - timedelta(days=i) for i in range(30)], "Son 30 günde"
    else:
        days, label = [today], "Bugün"
    tot: dict[str, int] = {}
    for d in days:
        for app, s in (data.get(d.isoformat()) or {}).items():
            tot[app] = tot.get(app, 0) + s
    total = sum(tot.values())
    if not total:
        return f"{label} için kayıt yok" + ("" if _state["on"] else " (takip kapalı; 'ekran süremi takip et' de)") + "."
    top = sorted(tot.items(), key=lambda kv: -kv[1])[:4]
    parts = ", ".join(f"{a} {kit.fmt_minutes(s / 60)}" for a, s in top)
    more = ""
    if len(days) > 1:
        used = sum(1 for d in days if data.get(d.isoformat()))
        before = sum(s for d in days for s in (data.get((d - timedelta(days=len(days))).isoformat()) or {}).values())
        more = f" Günde ortalama {kit.fmt_minutes(total / 60 / max(1, used))}" + (f", önceki {len(days)} güne göre %{abs(round((total / before - 1) * 100))} {'fazla' if total > before else 'az'}" if before else "") + "."
    return f"{label} bilgisayarda {kit.fmt_minutes(total / 60)} aktiftin. En çok: {parts}." + more


def _active_app() -> str:
    if sys.platform == "win32":
        try:
            import win32gui, win32process, psutil
            _, pid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())
            return psutil.Process(pid).name()
        except Exception:
            return ""
    if sys.platform == "darwin":
        try:
            import subprocess
            return subprocess.run(["osascript", "-e", 'tell application "System Events" to get name of first process whose frontmost is true'],
                                  capture_output=True, text=True, errors="replace", timeout=3).stdout.strip()
        except Exception:
            return ""
    try:
        import subprocess, psutil
        pid = subprocess.run(["xdotool", "getactivewindow", "getwindowpid"], capture_output=True, text=True, errors="replace", timeout=3).stdout.strip()
        return psutil.Process(int(pid)).name() if pid else ""
    except Exception:
        return ""


def _idle_seconds() -> float:
    if sys.platform == "win32":
        try:
            import ctypes

            class LII(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            li = LII(); li.cbSize = ctypes.sizeof(LII)
            ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
            return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0
        except Exception:
            return 0.0
    return 0.0


def _start() -> None:
    """One counter at a time: turned off and on again within a step, the old one must not count beside the new one."""
    _state["on"], _state["run"] = True, object()
    threading.Thread(target=_loop, args=(_state["run"],), daemon=True, name="screen-time").start()


def _loop(mine) -> None:
    data = kit.load(FILE)
    n = 0
    while _state["on"] and _state.get("run") is mine:
        time.sleep(STEP)
        if _state.get("run") is not mine:
            return                                          # the newer one owns the file now
        if not _state["on"]:
            break                                           # turned off while it waited: that step is not counted
        try:
            if _idle_seconds() > IDLE_LIMIT:
                continue
            proc = _active_app()
            if proc:
                add_sample(data, date.today().isoformat(), app_label(proc), STEP)
                n += 1
                for line in passed(data, _limits(), _told, date.today().isoformat()):
                    kit.say_soon(line, "screen_time")
                if n % 4 == 0:
                    kit.save(FILE, data)
        except Exception as exc:
            kit.out(f"[screen_time] {exc}")
    kit.save(FILE, data)


_told: set = set()


def _limits() -> dict:
    kept = kit.load("pc_extras.json").get("screen_limits")
    return {a: m for a, m in kept.items() if isinstance(m, (int, float)) and m > 0} if isinstance(kept, dict) else {}


def _set_limit(p: dict) -> str:
    said = str(p.get("app") or "").strip()[:60]
    if not said:
        now = _limits()
        return "Günlük sınırlar: " + ", ".join(f"{a} {kit.fmt_minutes(m)}" for a, m in now.items()) + "." if now else "Hangi program için, günde kaç dakika?"
    try:
        minutes = float(p.get("minutes"))
    except (TypeError, ValueError):
        return "Günde kaç dakika?"
    app = _app_in(kit.load(FILE), said) or app_label(said)
    with kit.changing("pc_extras.json"):
        cfg = kit.load("pc_extras.json")
        limits = {**(cfg.get("screen_limits") if isinstance(cfg.get("screen_limits"), dict) else {})}
        if minutes > 0:
            limits[app] = min(1440, minutes)
        else:
            limits.pop(app, None)
        cfg["screen_limits"] = limits
        kit.save("pc_extras.json", cfg)
    if minutes <= 0:
        return f"{app} için sınır kalktı."
    if not _state["on"]:
        _start()
        _keep(True)
    return f"{app} için günde {kit.fmt_minutes(min(1440, minutes))}; dolunca bir kez söylerim, kapatmam."


def _keep(on: bool) -> None:
    with kit.changing("pc_extras.json"):
        cfg = kit.load("pc_extras.json")
        cfg["screen_time"] = on
        kit.save("pc_extras.json", cfg)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = parameters or {}
        act = str(p.get("action") or "report").lower()
        if act == "start":
            if not _state["on"]:
                _start()
                _keep(True)
            return "Ekran süreni takip ediyorum (her 30 saniyede öndeki uygulama; veriler bu bilgisayarda kalır)."
        if act == "stop":
            _state["on"] = False
            _keep(False)
            return "Ekran süresi takibi kapatıldı."
        if act == "limit":
            return _set_limit(p)
        if str(p.get("app") or "").strip():
            return app_text(kit.load(FILE), str(p["app"]).strip()[:60])
        return report_text(kit.load(FILE), str(p.get("period") or "today").lower())
    except Exception as exc:
        return f"Ekran süresi okunamadı: {exc}"


# Turned on before: keep counting after a restart.
if kit.load("pc_extras.json").get("screen_time") and not _state["on"]:
    _start()
