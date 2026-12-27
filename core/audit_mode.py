"""core/audit_mode.py — the system audit runs on its own: no questions, nothing left open.

NO QUESTIONS
    While the audit runs, a question raised BY THE AUDIT never reaches the HUD.
    It is answered here, at once:

      yes  for the audit's own test things — its throw-away file into the
           recycle bin, a package that is already installed, one camera frame
           (not stored), a message to the owner's OWN chat, code run in the
           audit's own throw-away project, clicks on its own test windows;
      no   for everything else — shutdown/restart/sleep, sending to anyone
           else, publishing, installing something new, sharing, money.

    A question raised by the OWNER while the audit runs (another thread) is
    asked as usual: only audit threads are answered here.

NOTHING LEFT OPEN
    `snapshot()` before the audit and `tidy(snap)` after it close what the
    audit opened: FRIDAY's windows in the owner's Chrome (köprü), programs the
    audit started (its test apps, FRIDAY's own child programs), folder windows
    it opened, and — through the window — every panel except the audit page.
    Nothing that was open before the audit is touched.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import re
import tempfile
import threading
import time
from pathlib import Path

_lock = threading.Lock()
_depth = [0]
_threads: set[int] = set()
_log: list[str] = []
AUDIT_THREADS = ("friday-audit", "friday-system-audit")


# ── Durdur ───────────────────────────────────────────────────────────────────
_stop = threading.Event()


class Stopped(Exception):
    """The owner pressed Durdur while this was running."""


def begin() -> None:
    _stop.clear()


def stop() -> None:
    _stop.set()


def stopping() -> bool:
    return _stop.is_set()


def _end(proc) -> None:
    """The process and everything it started."""
    try:
        import psutil
        family = psutil.Process(proc.pid).children(recursive=True)
    except Exception:                                       # noqa: BLE001 - it is gone already
        family = []
    proc.kill()
    for one in family:
        try:
            one.kill()
        except Exception as exc:                            # noqa: BLE001 - gone in between
            _swallowed(exc)
    proc.wait(10)


# The parts that are tried in a process of their own must not take the graphics card or the computer from the owner.
LIGHT = {"CUDA_VISIBLE_DEVICES": "-1", "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu", "QT_QUICK_BACKEND": "software"}


def child(cmd, *, timeout: float, env: dict | None = None, **kw):
    """subprocess.run for the audit: gives way to other programs, stays off the graphics card, and ends at once on Durdur.
    Raises Stopped, or subprocess.TimeoutExpired like subprocess.run."""
    import subprocess
    if stopping():
        raise Stopped
    env = {**(os.environ if env is None else env)}
    for name, value in LIGHT.items():
        env.setdefault(name, value)
    if os.name == "nt":
        kw["creationflags"] = kw.get("creationflags", 0) | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    if kw.pop("capture_output", False):
        kw.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc = subprocess.Popen(cmd, env=env, **kw)
    end = time.monotonic() + timeout
    while True:
        try:
            out, err = proc.communicate(timeout=.3)
            return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
        except subprocess.TimeoutExpired:
            if stopping() or time.monotonic() > end:
                _end(proc)
                proc.communicate()
                if stopping():
                    raise Stopped from None
                raise subprocess.TimeoutExpired(cmd, timeout) from None


class running:
    """`with audit_mode.running():` around the whole audit (core/system_audit.run)."""

    def __enter__(self):
        with _lock:
            _depth[0] += 1
            _threads.add(threading.get_ident())
        return self

    def __exit__(self, *exc):
        with _lock:
            _depth[0] = max(0, _depth[0] - 1)
            if not _depth[0]:
                _threads.clear()
        return False


def active() -> bool:
    return _depth[0] > 0


def on_audit_thread() -> bool:
    if not active():
        return False
    t = threading.current_thread()
    return t.ident in _threads or t.name.startswith(AUDIT_THREADS)


def is_audit_thing(key: str, detail: str) -> bool:
    """A question from another thread (the coding agent's job, say) that is plainly about the
    audit's own throw-away things — its project folder, its temp file."""
    return active() and str(key) in ("delete-file", "dev-agent-run") and _own_path(detail)


def answers() -> list[str]:
    """What the audit answered by itself (for the report)."""
    with _lock:
        return list(_log)


def _note(text: str) -> None:
    with _lock:
        _log.append(text)
        del _log[:-200]


# ── the answer ──────────────────────────────────────────────────────────────
_TEMP_MARKS = ("friday-", "friday_denetim", "denetim")


def _own_path(text: str) -> bool:
    """A path the audit made itself: in the temp folder, or named friday-…/denetim."""
    tmp = str(Path(tempfile.gettempdir()).resolve()).lower()
    for line in str(text or "").splitlines() + [str(text or "")]:
        s = line.split(":", 1)[1].strip() if line.lower().startswith(("klasör:", "folder:")) else line.strip()
        low = s.lower()
        if not low:
            continue
        if low.startswith(tmp) or any(m in low for m in _TEMP_MARKS):
            return True
    return False


def _self_contact() -> str:
    try:
        from memory import config_manager as cm
        return str((cm.get_plugin_config("system_audit") or {}).get("self_contact") or "").strip()
    except Exception as e:
        _swallowed(e)
        return ""


def _installed(detail: str) -> bool:
    m = re.search(r"kurulacak:\s*([A-Za-z0-9_.\-]+)", str(detail or ""))
    if not m:
        return False
    try:
        from importlib import metadata
        metadata.version(m.group(1))
        return True
    except Exception:
        return False


_YES_ALWAYS = {"camera_scan", "task_checkpoint_recover", "monitor_fixture"}
_YES_ON_OWN_WINDOWS = {"screen_agent", "web_agent", "browser_input", "desktop_input"}


def decide(key: str, title: str, detail: str, risk=None) -> tuple[bool, str]:
    """(yes?, why) for a question the audit itself raised."""
    from core import action_risk
    text = f"{title}\n{detail}"
    if (risk is not None and risk.kind == action_risk.MONEY) or action_risk.money_text(text):
        return False, "para işi — denetim asla onaylamaz"
    if risk is not None and risk.kind == action_risk.SECRET:
        return False, "gizli bilgi — denetim asla yazmaz"
    key = str(key or "")
    if key in _YES_ALWAYS:
        return True, "denetimin kendi deneme işi"
    if key == "delete-file":
        return (True, "denetimin kendi geçici dosyası") if _own_path(detail) else (False, "senin dosyan — dokunulmadı")
    if key == "install-package":
        return (True, "zaten kurulu paket (değişiklik yok)") if _installed(detail) else (False, "yeni kurulum — sorulmadan yapılmaz")
    if key == "dev-agent-run":
        return (True, "denetimin kendi deneme projesi") if _own_path(detail) else (False, "denetim projesi değil")
    if key == "code-run":                                     # the file's place decides, not what is written in it
        return (True, "denetimin kendi deneme programı") if _own_path(detail.split("\n")[0].removeprefix("Dosya: ")) else (False, "senin programın")
    if key == "send_message":
        me = _self_contact().casefold()
        m = re.search(r"Alıcı:\s*(.+)", str(detail or ""))
        who = (m.group(1).strip().casefold() if m else "")
        return (True, "senin kendi sohbetin") if me and who == me else (False, "başkasına mesaj — asla gönderilmez")
    if key in _YES_ON_OWN_WINDOWS:
        if risk is not None and risk.kind in (action_risk.DELETE, action_risk.OUTBOUND):
            return False, "geri alınamaz adım — denetimde yapılmaz"
        if re.search(r"kapat|yeniden başlat|uyku|oturumu kapat|sil|satın|öde|gönder|yayınla|shutdown|restart|delete",
                     text, re.I):
            return False, "geri alınamaz adım — denetimde yapılmaz"
        return True, "denetimin kendi deneme penceresi"
    return False, "denetimde yapılmaz (geri alınamaz ya da senin işin)"


# ── closing what the audit opened ───────────────────────────────────────────
TEST_APPS = {"charmap.exe", "mspaint.exe", "notepad.exe", "calc.exe", "calculatorapp.exe", "blender.exe",
             "acad.exe", "photoshop.exe", "systemsettings.exe", "taskmgr.exe", "whatsapp.exe", "whatsapp.root.exe", "wmplayer.exe",
             "microsoft.media.player.exe", "photos.exe", "snippingtool.exe", "write.exe", "wordpad.exe"}
# FRIDAY's own helpers that must keep running even if the audit started them
KEEP = {"python.exe", "pythonw.exe", "py.exe", "conhost.exe", "qtwebengineprocess.exe", "adb.exe",
        "friday.exe", "openconsole.exe", "windowsterminal.exe"}
FOLDER_MARKS = ("friday", "denetim", "masaüstü", "desktop", "indirilenler", "downloads", "belgeler", "documents",
                "resimler", "pictures")
BRIDGE_JOBS = ("denetim", "denetim-sayfa", "gemini", "arena")

_ui_tidy = [None]          # set by the audit page: closes every panel but itself (Qt thread)


def bind_ui(fn) -> None:
    _ui_tidy[0] = fn


def _windows() -> dict[int, tuple[int, str]]:
    """Visible top-level windows: hwnd → (pid, title). Windows only."""
    if os.name != "nt":
        return {}
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        out: dict[int, tuple[int, str]] = {}
        proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def visit(hwnd, _l):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                out[int(hwnd)] = (int(pid.value), buf.value)
            return True
        user32.EnumWindows(proc(visit), 0)
        return out
    except Exception as e:
        _swallowed(e)
        return {}


def _close_window(hwnd: int) -> None:
    try:
        import ctypes
        ctypes.WinDLL("user32").PostMessageW(hwnd, 0x0010, 0, 0)       # WM_CLOSE: the polite way
    except Exception as e:
        _swallowed(e)


def snapshot() -> dict:
    try:
        import psutil
        pids = {p.pid: p.info.get("create_time") for p in psutil.process_iter(["create_time"])}
    except Exception as e:
        _swallowed(e)
        pids = {}
    with _lock:
        _log.clear()
    return {"t": time.time(), "pids": pids, "hwnds": set(_windows())}


def _descendants() -> set[int]:
    try:
        import psutil
        return {c.pid for c in psutil.Process(os.getpid()).children(recursive=True)}
    except Exception as e:
        _swallowed(e)
        return set()


def _close_bridge_windows() -> int:
    try:
        from core import chrome_bridge
        if not chrome_bridge.available():
            return 0
        b = chrome_bridge.Bridge.get()
    except Exception as e:
        _swallowed(e)
        return 0
    n = 0
    for job in BRIDGE_JOBS:
        try:
            b.call("close", 8, job=job)
            n += 1
        except Exception as e:
            _swallowed(e)          # that window was not open
    return n


def tidy(snap: dict, wait: float = 4.0) -> dict:
    """Close what the audit opened. Returns one report row."""
    closed, failed = [], []
    start = float(snap.get("t") or time.time())
    before = dict(snap.get("pids") or {})               # number -> when it was born: Windows gives a number out again
    # 1. FRIDAY's windows in the owner's Chrome
    _close_bridge_windows()
    # 2. FRIDAY's panels, except the audit page itself
    fn = _ui_tidy[0]
    if fn is not None:
        try:
            for name in fn() or []:
                closed.append(name)
        except Exception as e:
            _swallowed(e)
    # 3. programs the audit started
    try:
        import psutil
        mine = _descendants()
        targets = []
        for p in psutil.process_iter(["pid", "name", "create_time"]):
            info = p.info
            name = str(info.get("name") or "").lower()
            born = info.get("create_time") or 0
            if (info["pid"] in before and before[info["pid"]] in (born, None)) or born < start - 1 or name in KEEP:
                continue
            if info["pid"] in mine or name in TEST_APPS:
                targets.append(p)
        wins = _windows()
        for p in targets:
            for hwnd, (pid, _t) in wins.items():
                if pid == p.pid:
                    _close_window(hwnd)
        _gone, alive = psutil.wait_procs(targets, timeout=wait)
        for p in alive:
            try:
                p.terminate()
            except Exception as e:
                _swallowed(e)
        _gone2, still = psutil.wait_procs(alive, timeout=3)
        for p in targets:
            label = str(p.info.get("name") or p.pid)
            (failed if p in still else closed).append(label)
    except Exception as e:
        _swallowed(e)
    # 4. folder windows it opened
    try:
        import psutil
        for hwnd, (pid, title) in _windows().items():
            if hwnd in snap.get("hwnds", set()):
                continue
            try:
                pname = psutil.Process(pid).name().lower()
            except Exception:
                continue
            if pname == "explorer.exe" and any(m in title.lower() for m in FOLDER_MARKS):
                _close_window(hwnd)
                closed.append(f"klasör: {title}")
    except Exception as e:
        _swallowed(e)
    asked = answers()
    names = sorted(set(closed))
    detail = (f"Denetimin açtığı {len(names)} şey kapatıldı" + (f": {', '.join(names[:12])}" if names else "")
              if names else "Denetimden açık kalan bir şey yok")
    if asked:
        detail += f" · onay sormadan kendisi cevapladı: {len(asked)} soru ({'; '.join(asked[:4])})"
    if failed:
        return {"status": "warn", "detail": detail + f" · kapanmayan: {', '.join(sorted(set(failed)))}",
                "fix": "Kalanları elle kapat; bir sonraki denetim yine dener."}
    return {"status": "ok", "detail": detail, "fix": ""}
