"""Only one FRIDAY runs on this computer.

Nothing kept a second one from opening: a double click too many, or a start while the one before was still closing, left two or five
of them running. Each heard the question and each answered it, and closing one left the others talking.

The one that runs holds a lock the system gives back when it ends, however it ends. A second start asks it to come forward and goes;
when the one that runs does not answer (it hangs, or its window is gone), it is ended and the new one takes its place.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

OPENING = 150.0              # an opening may take this long before it counts as stuck
ANSWER = 20.0                # and an open one has this long to come forward
_held = None                 # the lock, for as long as this process lives


def _folder() -> Path:
    from core.identity import data_home
    return Path(data_home())


def _state() -> Path:
    return _folder() / "tek-friday.json"


def _call() -> Path:
    return _folder() / "tek-friday.goster"


def _take() -> bool:
    global _held
    from memory.process_lock import FileRLock
    lock = FileRLock(lambda: _folder() / "tek-friday.lock", timeout=0)
    try:
        lock.__enter__()
    except TimeoutError:
        return False
    _held = lock
    return True


def stage(name: str) -> None:
    """opening | open | closing: written by the one that runs."""
    if _held is None:
        return
    try:
        _state().write_text(json.dumps({"pid": os.getpid(), "stage": name, "at": time.time()}), encoding="utf-8")
    except OSError as exc:
        _swallowed(exc)


def _holder() -> dict:
    try:
        got = json.loads(_state().read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def called() -> bool:
    """Has another start asked this one to come forward? Asked by the window, a few times a second."""
    try:
        _call().unlink()
        return True
    except OSError:
        return False


def _touch_call(write: bool) -> None:
    """Ask, or take the question away. Several starts do this in the same moment, and Windows gives the file to one of them only: that is no
    reason to open a second FRIDAY (it was taken for a disk that cannot be written to, and one more opened, 31.12.2026)."""
    for i in range(12):
        try:
            _call().write_text(str(os.getpid()), encoding="utf-8") if write else _call().unlink(missing_ok=True)
            return
        except PermissionError as exc:
            if write and _call().exists():
                return                                         # another start is asking just now: one question is enough
            if i == 11:
                _swallowed(exc)
            time.sleep(0.05)
        except OSError as exc:
            _swallowed(exc)
            return


def enter(root) -> bool:
    """True: this is the only FRIDAY. False: another one runs and has been asked to come forward; this one goes."""
    try:
        if _take():
            _touch_call(False)
            stage("opening")
            return True
        _touch_call(True)
        if sys.platform == "win32" and _holder().get("pid"):   # only the program the owner just started may hand the front to another
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(int(_holder()["pid"]))
        began = time.monotonic()
        while True:
            time.sleep(0.2)
            if _take():                                        # it was closing: this is the one now
                _touch_call(False)
                stage("opening")
                return True
            if not _call().exists():
                return False                                   # it came forward
            it = _holder()
            if it.get("stage") == "opening" and time.time() - float(it.get("at") or 0) < OPENING:
                return False                                   # its window is on its way
            if time.monotonic() - began >= ANSWER:
                break
        if (Path(root) / ".friday-update.lock").exists():
            return False                                       # it is replacing its own files: never cut short
        print("[FRIDAY] Açık görünen FRIDAY cevap vermiyor; kapatılıp yenisi açılıyor.")
        _end(int(it.get("pid") or 0))
        for _ in range(50):
            if _take():
                _touch_call(False)
                stage("opening")
                return True
            time.sleep(0.2)
        return False
    except OSError as exc:                                     # a disk that cannot be written to never keeps FRIDAY closed
        _swallowed(exc)
        return True


def _is_friday(process) -> bool:
    """A Python that runs main.py: nothing else is ever ended here."""
    line = process.cmdline()
    return "python" in process.name().lower() and any(Path(part).name.lower() == "main.py" for part in line[1:])


def _end(pid: int) -> bool:
    import psutil
    try:
        process = psutil.Process(pid)
        if pid == os.getpid() or not _is_friday(process):
            return False
        for one in (*process.children(recursive=True), process) if sys.platform == "win32" else (process,):
            if one is process or "python" in one.name().lower():       # the programs it opened for the owner stay open
                try:
                    one.kill()
                except psutil.NoSuchProcess:                       # it went with the one before
                    continue
        try:
            process.wait(5)
        except psutil.TimeoutExpired:
            return process.status() == psutil.STATUS_ZOMBIE       # dead; whoever started it has not looked yet
        return True
    except psutil.NoSuchProcess:
        return False
    except (psutil.Error, OSError, ValueError) as exc:
        _swallowed(exc)
        return False


def end_the_others(root) -> int:
    """FRIDAYs of an older version, which know nothing of the lock and went on running without a window. → how many were ended."""
    import psutil
    if _held is None:
        return 0
    root, own = Path(root).resolve(), {os.getpid()}
    try:
        own |= {p.pid for p in psutil.Process().parents()}             # Windows: the .venv's own python is our parent
    except psutil.Error as exc:
        _swallowed(exc)
    ended = 0
    for process in psutil.process_iter(["name"]):
        try:
            if process.pid in own or "python" not in (process.info["name"] or "").lower() or not _is_friday(process):
                continue
            if Path(process.cwd()).resolve() == root and process.create_time() < psutil.Process().create_time():
                ended += _end(process.pid)
        except (psutil.Error, OSError):
            continue
    return ended


def end_the_others_soon(root, say) -> None:
    def go():
        n = end_the_others(root)
        if n:
            say(f"SYS: Arka planda açık kalmış {n} eski FRIDAY kapatıldı; aynı soruya birden çok ses bundan geliyordu.")
    threading.Thread(target=go, daemon=True, name="one-friday").start()
