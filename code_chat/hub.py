"""The conversations open in this process, shared by the screen (Qt thread) and FRIDAY's voice (worker threads).

One place holds them, so a job asked for by voice is the very conversation seen on the screen: it can be read, approved,
stopped and continued there.
"""
from __future__ import annotations

import threading
from pathlib import Path

from code_chat import engine
from core.swallowed import note as _swallowed

_lock = threading.RLock()
_live: dict[str, engine.Session] = {}
_listeners: list = []             # fn(session, kind, data), on the worker's thread
current = {"id": ""}              # the conversation on the screen


def listen(fn) -> None:
    with _lock:
        if fn not in _listeners:
            _listeners.append(fn)


def unlisten(fn) -> None:
    with _lock:
        if fn in _listeners:
            _listeners.remove(fn)


def adopt(s: engine.Session) -> engine.Session:
    def tell(kind, data):
        with _lock:
            audience = list(_listeners)
        for fn in audience:
            try:
                fn(s, kind, data)
            except Exception as exc:                         # noqa: BLE001 - a window that is gone must not stop the work
                _swallowed(exc)
    with _lock:
        s.on_event = tell
        _live[s.id] = s
    return s


def start(folder, store=None, brains=None) -> engine.Session:
    return adopt(engine.Session(folder, None, store, brains))


def open_path(path, brains=None) -> engine.Session:
    path = Path(path)
    with _lock:
        return _live.get(path.stem) or adopt(engine.Session.load(path, None, brains))


def get(session_id: str) -> engine.Session | None:
    return _live.get(session_id)


def forget(session_id: str) -> None:
    with _lock:
        _live.pop(session_id, None)


def for_folder(folder, store=None, brains=None) -> engine.Session:
    """The latest conversation about this folder, or a new one."""
    folder = Path(folder).resolve()
    with _lock:
        mine = [s for s in _live.values() if s.folder == folder and (store is None or s.store == Path(store))]
        if mine:
            return max(mine, key=lambda s: s.updated)
        for row in engine.sessions(store):
            if Path(row["folder"]) == folder:
                try:
                    return open_path(row["path"], brains)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    _swallowed(exc)
        return start(folder, store, brains)


def busy() -> list[engine.Session]:
    with _lock:
        return [s for s in _live.values() if s.busy]


def stop_all() -> list[str]:
    """Stop every running conversation; the names of what was stopped."""
    out = []
    for s in busy():
        s.stop()
        out.append(s.folder.name)
    return out
