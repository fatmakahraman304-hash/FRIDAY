"""FRIDAY's session record: everything it did from opening to closing.

One small JSON-lines file per run of the app (FRIDAY's data folder → sessions),
written as it
happens, so a crash loses nothing that came before it:

    açılış    from the first line of the logbook until the voice session is live
    çalışma   every tool call, spoken turn and command (core/activity), every
              notable line FRIDAY printed (microphone, speaker, briefing,
              reconnects, warnings) and every crash
    kapanış   from the window closing until the process exits

The SİSTEM DENETİMİ shows the current run line by line, and says whether the
previous run closed properly. Nothing here is sent anywhere; old runs are
pruned after KEEP_SESSIONS. Every public function is cheap and never raises.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import os
import re
import threading
import time
from pathlib import Path

DIR: Path | None = None           # FRIDAY's data folder / "sessions", resolved on first use
KEEP_SESSIONS = 20
MAX_EVENTS = 5000                 # per run; beyond it events are only counted
PHASES = ("açılış", "çalışma", "kapanış")

# Logbook lines that mean the voice session is live, i.e. opening is over.
_READY = re.compile(r"👂 Recv started|🎤 Mic stream open")
# Tool calls are recorded through core.activity with their real outcome; the
# printed echo of the same call would only repeat them.
_SKIP_LINE = re.compile(r"🔧|📤|📞|^\s*$")
_TAG = re.compile(r"^\[([^\]]{1,40})\]\s*(.*)$")
_FAIL = re.compile(r"❌|ÇÖKME|Traceback|\bfailed\b|başarısız|yapılamadı|açılamadı", re.I)
# The voice line closed by Google, or lost on a slow network, and taken up again by FRIDAY herself: routine, not a fault.
ROUTINE = re.compile(r"client inactivity|1008 None|keepalive ping timeout|1011 .*deadline|"
                     r"Deadline expired before operation could complete|1000 \(OK\)", re.I)
_WARN = re.compile(r"⚠|\bunavailable\b|not saved|cut short|reopening|yeniden açılıyor|kullanılamıyor", re.I)

_lock = threading.Lock()
_state = {"path": None, "phase": "açılış", "events": 0, "dropped": 0, "seq": 0, "started": 0.0, "ended": False,
          "last": ("", 0.0)}


def _now() -> float:
    return time.time()


def _dir() -> Path:
    global DIR
    if DIR is None:
        from core.identity import data_home
        DIR = Path(data_home()) / "sessions"
    return DIR


def begin(directory: Path | None = None) -> Path | None:
    """Start the record of this run (idempotent)."""
    global DIR
    with _lock:
        if _state["path"] is not None:
            return _state["path"]
        try:
            if directory is not None:
                DIR = Path(directory)
            _dir().mkdir(parents=True, exist_ok=True)
            started = _now()
            name = time.strftime("%Y%m%d-%H%M%S", time.localtime(started)) + f"-{os.getpid()}.jsonl"
            _state.update(path=DIR / name, phase="açılış", events=0, dropped=0, seq=0, started=started,
                          ended=False, last=("", 0.0))
        except Exception:
            return None
    _prune()
    event("system", "FRIDAY açılıyor", "ok", kind="start")
    return _state["path"]


def _prune() -> None:
    try:
        files = sorted(_dir().glob("*.jsonl"))
        for old in files[:-KEEP_SESSIONS]:
            try:
                old.unlink()
            except OSError as _swallowed_exc:
                _swallowed(_swallowed_exc)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


def phase(name: str) -> None:
    """Move to the next phase ('çalışma', 'kapanış'); never back."""
    if name not in PHASES:
        return
    with _lock:
        if PHASES.index(name) <= PHASES.index(_state["phase"]):
            return
        _state["phase"] = name
    event("system", {"çalışma": "Açılış tamamlandı · FRIDAY dinliyor",
                     "kapanış": "Pencere kapandı · kapanış başladı"}[name], "ok", kind="phase")


def event(node: str, text: str, status: str = "ok", kind: str = "event") -> None:
    """One thing FRIDAY did. status: ok | warn | fail | info."""
    try:
        from core.redact import clean
        text = clean(" ".join(str(text or "").split()))[:240]
        if not text:
            return
        with _lock:
            path = _state["path"]
            if path is None or _state["ended"]:
                return
            now = _now()
            if _state["last"][0] == text and now - _state["last"][1] < 2.0:
                return                                   # the same line twice in a row is one event
            _state["last"] = (text, now)
            if _state["events"] >= MAX_EVENTS and kind not in ("start", "end", "phase"):
                _state["dropped"] += 1
                return
            _state["seq"] += 1
            _state["events"] += 1
            row = {"n": _state["seq"], "t": round(now, 2), "phase": _state["phase"], "node": str(node or ""),
                   "status": status if status in ("ok", "warn", "fail", "info") else "ok", "text": text,
                   "kind": kind}
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


def from_log(line: str) -> None:
    """A line FRIDAY printed (via core.logbook): keep the meaningful ones."""
    try:
        line = str(line or "").strip()
        if not line or _SKIP_LINE.search(line):
            return
        if _READY.search(line):
            phase("çalışma")
        crash = line.startswith("ÇÖKME")
        m = _TAG.match(line)
        if not m and not crash:
            return                                       # tracebacks' inner lines, plain output
        text = line if crash else (m.group(2) if m.group(1) == "FRIDAY" else f"{m.group(1)}: {m.group(2)}")
        status = "fail" if crash or _FAIL.search(line) else "warn" if _WARN.search(line) else "ok"
        if status == "fail" and not crash and (ROUTINE.search(line) or "⚠" in line and "❌" not in line):
            status = "warn"                              # she marked it ⚠ herself: it went on another way
        if status == "fail" and m and m.group(1) == "FreeLLMAPI":
            status = "warn"                              # an optional helper: FRIDAY goes on with the other models
        event("log", text, status, kind="log")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


def end(exit_code: int = 0) -> None:
    """The process is about to exit on purpose."""
    phase("kapanış")
    with _lock:
        dropped = _state["dropped"]
    label = "yeniden başlatılıyor" if exit_code == 75 else "kapandı"
    extra = f" · {dropped} olay sayıldı ama yazılmadı" if dropped else ""
    event("system", f"FRIDAY düzgün {label}{extra}", "ok", kind="end")
    with _lock:
        _state["ended"] = True


# ── reading ───────────────────────────────────────────────────────────────────
def current_path() -> Path | None:
    return _state["path"]


def read(path: Path) -> list[dict]:
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                try:
                    out.append(json.loads(raw))
                except ValueError:
                    continue
    except OSError as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return out


def sessions() -> list[Path]:
    try:
        return sorted(_dir().glob("*.jsonl"))
    except Exception:
        return []


def this_run() -> tuple[Path | None, list[dict]]:
    """The running session if there is one, otherwise the newest on disk."""
    path = _state["path"]
    if path is None:
        found = sessions()
        path = found[-1] if found else None
    return path, (read(path) if path else [])


def previous_run() -> tuple[Path | None, list[dict]]:
    current = this_run()[0]
    older = [p for p in sessions() if p != current]
    if not older:
        return None, []
    return older[-1], read(older[-1])


def closed_properly(rows: list[dict]) -> bool:
    return any(r.get("kind") == "end" for r in rows)
