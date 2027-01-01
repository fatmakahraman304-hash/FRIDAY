"""FRIDAY's logbook: everything printed, every traceback and every crash, kept on disk.

Before this the console was the only record — closed with the window, so "why did
it stop yesterday?" had no answer. `install()` (called first thing at startup)
tees stdout/stderr into a size-capped, rotating file with a timestamp on every
line, and records uncaught exceptions from any thread. `recent_errors()` reads
the problems back for the self check and for "son hataları göster".
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import re
import sys
import threading
import time
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
KEEP = 4
_lock = threading.Lock()
_installed = False
_file = None
_path: Path | None = None


from core.identity import data_home


def log_dir() -> Path:
    return data_home() / "logs"


def path() -> Path:
    return _path or (log_dir() / "friday.log")


def _rotate():
    """friday.log → friday.log.1 → … → friday.log.KEEP (the oldest is dropped) once it passes MAX_BYTES."""
    global _file
    p = path()
    try:
        if not p.exists() or p.stat().st_size <= MAX_BYTES:
            return
        if _file:
            _file.close()
        for i in range(KEEP - 1, 0, -1):
            src = p.with_suffix(f".log.{i}")
            if src.exists():
                os.replace(src, p.with_suffix(f".log.{i + 1}"))
        os.replace(p, p.with_suffix(".log.1"))
        _file = open(p, "a", encoding="utf-8", errors="replace")
    except OSError as _swallowed_exc:
        _swallowed(_swallowed_exc)


def write(text: str) -> None:
    """One or more lines into the logbook, each with its time."""
    if not text or _file is None:
        return
    from core.redact import clean
    text = clean(text)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with _lock:
        try:
            for line in text.splitlines():
                if line.strip():
                    _file.write(f"{stamp} {line}\n")
            _file.flush()
            _rotate()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    try:                                          # the opening-to-closing record (SİSTEM DENETİMİ)
        from core import session_record
        if text.startswith("ÇÖKME"):
            session_record.from_log(text.splitlines()[0] + " " + text.strip().splitlines()[-1])
        else:
            for line in text.splitlines():
                session_record.from_log(line)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


class _Tee:
    def __init__(self, stream):
        self._stream = stream
        self._buf = ""

    def write(self, s):
        try:
            if self._stream is not None:
                self._stream.write(s)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)  # a console that went away must not stop the log
        self._buf += s
        if "\n" in self._buf:
            done, self._buf = self._buf.rsplit("\n", 1)
            write(done)
        return len(s)

    def flush(self):
        try:
            if self._stream is not None:
                self._stream.flush()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def install(directory: Path | None = None) -> Path:
    """Start the logbook (idempotent). Safe to call before anything else."""
    global _installed, _file, _path
    if _installed:
        return path()
    d = Path(directory) if directory else log_dir()
    d.mkdir(parents=True, exist_ok=True)
    _path = d / "friday.log"
    _file = open(_path, "a", encoding="utf-8", errors="replace")
    _installed = True
    write(f"──────── FRIDAY başladı (Python {sys.version.split()[0]}, {sys.platform}) ────────")
    try:
        from core import session_record
        session_record.begin(d.parent / "sessions")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    sys.stdout = _Tee(sys.stdout)
    sys.stderr = _Tee(sys.stderr)
    old_hook = sys.excepthook

    def hook(etype, value, tb):
        import traceback
        write("ÇÖKME (yakalanmamış hata):\n" + "".join(traceback.format_exception(etype, value, tb)))
        try:
            old_hook(etype, value, tb)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    sys.excepthook = hook

    def thread_hook(args):
        import traceback
        write(f"ÇÖKME ({args.thread.name if args.thread else 'thread'}):\n"
              + "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
    threading.excepthook = thread_hook
    _watch_hard_crashes(d)
    return _path


_crash_file = None


def _watch_hard_crashes(d: Path) -> None:
    """A crash below Python (a graphics driver, Qt) ends FRIDAY without a line in any log. The place in the code goes to its own
    file at that moment; the next start moves it into the logbook. Windows also reports errors there that some program part
    handled itself, so it is only called a crash when that run did not end properly.

    Only the thread it happened in is written down (all_threads=False). Those handled errors come by the hundred while Skydive reads
    windows; with all threads, each of them made the recorder walk through the others' calls while they were running, and it read
    memory that was already freed: the recorder itself was the crash. tests/test_crash_record.py shows it on Windows."""
    global _crash_file
    import faulthandler
    file = d / "cokme.log"
    try:
        old = file.read_text(encoding="utf-8", errors="replace").strip() if file.exists() else ""
        if old:
            from core import session_record
            rows = session_record.previous_run()[1]
            if rows and not session_record.closed_properly(rows):
                write("ÇÖKME (önceki açılış, Python'un altında):\n" + old[-6000:])
        _crash_file = open(file, "w", encoding="utf-8")
        faulthandler.enable(file=_crash_file, all_threads=False)
    except (OSError, ValueError, RuntimeError) as _swallowed_exc:
        _swallowed(_swallowed_exc)


_PROBLEM = re.compile(r"(Traceback|Error\b|Exception|ÇÖKME|❌|failed|crashed|Hata|başarısız|yapılamadı|KÜRE: .*bitti)", re.I)
# also: a tool's spoken result echoed into the log ("📤 self_check → Günlükteki son hatalar…")
# mentions errors without being one — counting it made each audit find the previous one
_NOISE = re.compile(r"(DeprecationWarning|FutureWarning|ResourceWarning|📤)")
# good news that happens to contain the word: "yeni bir hata bulunmadı", "0 hata", "hatasız", "no errors"
_GOOD = re.compile(r"(hata\s+(bulunmadı|yok|çıkmadı|görülmedi)|\b0 hata|hatasız|no (new )?errors?|"
                   r"0 failed|without errors?|başarısız olan .{0,20}yok)", re.I)


def recent_errors(hours: float = 24.0, limit: int = 12) -> list[str]:
    """The last problems in the logbook (one line each, newest last), within `hours`."""
    files = [path().with_suffix(".log.1"), path()]
    since = time.time() - hours * 3600
    found = []
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if not _PROBLEM.search(line) or _NOISE.search(line) or _GOOD.search(line):
                continue
            try:
                ts = time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                continue
            if ts >= since:
                found.append(line[:300])
    out = []
    for line in found:                              # the same error twenty times is one error
        if not out or out[-1][20:] != line[20:]:
            out.append(line)
    return out[-limit:]
