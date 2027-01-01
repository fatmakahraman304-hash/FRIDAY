"""Taking back what FRIDAY changed. She does a thing at once and remembers how to reverse it, instead of asking before every step; only what cannot be
reversed is asked about (core/confirm.py).

A tool says how its change is undone, because only it knows:

    push_undo(f"ses → %{new}", lambda: set_volume(old))

Files are kept as exact copies on the disk, so they come back also after FRIDAY was closed:

    snap = Snapshot([plan, list])                # before the change
    …
    snap.commit("balkon kaldırıldı")

Nothing the user did in between is lost by it: a file he has worked on since is kept beside the old one, and one FRIDAY made is not deleted once he has used it.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from core.swallowed import note as _swallowed

MAX_DEPTH = 25                  # changes that are remembered: enough for a mistake seen the next morning
MAX_FILE = 200_000_000          # a larger file is not copied (the action then says it cannot be undone)
MAX_STORE = 1_000_000_000       # all restore points together; the oldest go first
STORE: Path | None = None       # None: beside FRIDAY's other data


@dataclass
class _Entry:
    label: str                      # what is said back to the user
    undo: Callable[[], str]         # does it, and says what came of it
    at: float = field(default_factory=time.time)
    spec: dict | None = None        # the same as data, for the ones that outlive the program


_stack: list[_Entry] = []           # the newest is last
_lock = threading.RLock()
_loaded = False


def _on_audit() -> bool:
    """The system audit tidies up after itself; its test files are not the user's last change."""
    try:
        from core import audit_mode
        return bool(audit_mode.on_audit_thread())
    except Exception as e:
        _swallowed(e)
        return False


def push_undo(label: str, undo_fn: Callable[[], str], spec: dict | None = None) -> None:
    """`label` has just happened and `undo_fn()` takes it back. A fault in here never reaches the action, which did succeed."""
    if _on_audit() or not callable(undo_fn):
        return
    with _lock:
        try:
            _load()
            _stack.append(_Entry(str(label)[:120], undo_fn, spec=spec))
            del _stack[:-MAX_DEPTH]
            if spec:
                _save()
        except Exception as exc:                            # noqa: BLE001
            print(f"[Geri al] '{label}' kaydedilemedi: {exc}")


def history() -> list[str]:
    """What can be taken back, the newest first."""
    with _lock:
        _load()
        return [entry.label for entry in reversed(_stack)]


def can_undo() -> bool:
    return bool(history())


def peek() -> str:
    """What `undo_last` would take back, "" when there is nothing."""
    return next(iter(history()), "")


def undo_last() -> str:
    """Take the newest change back. It leaves the list before it is tried: what could not be undone in a world that has moved on is not tried for ever,
    except a file that is only open somewhere."""
    with _lock:
        _load()
        if not _stack:
            return "There is nothing to undo. Only what was done here is remembered: files that were moved or written, and settings that were changed."
        entry = _stack.pop()
        if entry.spec:
            _save(keep=entry.spec)
    said, problem = "", None
    try:
        said = entry.undo() or ""
    except Exception as exc:                                # noqa: BLE001
        problem = exc
    if entry.spec:
        with _lock:
            if isinstance(problem, OSError):
                _stack.append(entry)
            _save()
    return f"Could not undo '{entry.label}': {problem}" if problem else f"Undone: {entry.label}. {said}".rstrip()


def undo_many(count: int) -> str:
    """The last `count` changes, newest first; stops at the first that will not go back."""
    out = []
    for _ in range(max(1, min(int(count or 1), MAX_DEPTH))):
        if out and not can_undo():
            break
        out.append(undo_last())
        if not out[-1].startswith("Undone"):
            break
    return "\n".join(out)


def clear() -> None:
    """Forget the stack and its restore points."""
    global _loaded
    with _lock:
        _stack.clear()
        _loaded = True
        _save()


# ── restore points on disk ───────────────────────────────────────────────────
def _store() -> Path:
    if STORE is not None:
        return Path(STORE)
    from core.identity import data_home
    return data_home() / "kayit-noktalari"


def _digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _blobs(spec: dict | None) -> set[str]:
    return {f["blob"] for f in (spec or {}).get("files", []) if f.get("blob")}


def _save(keep: dict | None = None) -> None:
    """Write the list and drop copies nothing points at (`keep`: one being restored right now)."""
    try:
        root = _store()
        entries = [{"label": e.label, "at": e.at, "spec": e.spec} for e in _stack if e.spec]
        if not entries and not root.is_dir():
            return
        root.mkdir(parents=True, exist_ok=True)

        def size(spec):
            return sum((root / b).stat().st_size for b in _blobs(spec) if (root / b).is_file())
        total = sum(size(e["spec"]) for e in entries)
        while len(entries) > 1 and total > MAX_STORE:
            old = entries.pop(0)
            total -= size(old["spec"])
            _stack[:] = [e for e in _stack if e.spec is not old["spec"]]
        tmp = root / f"liste-{uuid.uuid4().hex}.tmp"
        tmp.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, root / "liste.json")
        used = _blobs(keep).union(*(_blobs(e["spec"]) for e in entries), _pending)
        for blob in root.glob("*.kopya"):
            if blob.name not in used:
                blob.unlink(missing_ok=True)
    except OSError as e:
        print(f"[Undo] restore points not saved: {e}")


def _load() -> None:
    """The changes of earlier runs, oldest first. Once per process."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        rows = json.loads((_store() / "liste.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    except (OSError, ValueError) as e:
        print(f"[Undo] restore points not read: {e}")
        return
    old = []
    for r in rows if isinstance(rows, list) else []:
        spec = r.get("spec") if isinstance(r, dict) else None
        if isinstance(spec, dict) and spec.get("kind") in ("files", "move", "trash"):
            old.append(_Entry(label=str(r.get("label", "")), undo=lambda s=spec: reverse(s),
                              at=float(r.get("at") or 0), spec=spec))
    _stack[:0] = old[-MAX_DEPTH:]


_pending: set[str] = set()       # copies taken whose change is not committed yet


class Snapshot:
    """The files an action is about to change, copied byte for byte before it does."""

    def __init__(self, paths):
        self.files, self.skipped = [], []
        root = _store()
        for p in paths:
            p = Path(p).absolute()
            blob = None
            if p.is_file():
                try:
                    if p.stat().st_size > MAX_FILE:
                        raise OSError("too large to copy")
                    root.mkdir(parents=True, exist_ok=True)
                    blob = f"{uuid.uuid4().hex}.kopya"
                    with _lock:
                        _pending.add(blob)
                    shutil.copy2(p, root / blob)
                except OSError as e:
                    _swallowed(e)
                    with _lock:
                        _pending.discard(blob)
                    self.skipped.append(p.name)
                    continue
            elif p.exists():
                continue                                   # a folder: nothing to copy
            self.files.append({"path": str(p), "blob": blob})

    def discard(self) -> None:
        """The change did not happen: drop the copies."""
        with _lock:
            for f in self.files:
                _pending.discard(f["blob"])
                if f["blob"]:
                    (_store() / f["blob"]).unlink(missing_ok=True)

    def restore(self) -> None:
        """The change broke off half way: put the files back now."""
        for f in self.files:
            f["after"] = _digest(Path(f["path"]))
        try:
            reverse({"kind": "files", "files": self.files})
        finally:
            self.discard()

    def commit(self, label: str) -> bool:
        """The change is done: put it on the undo list. False when a file could not be copied."""
        if self.skipped or not self.files or _on_audit():
            self.discard()
            return False
        for f in self.files:
            f["after"] = _digest(Path(f["path"]))
        spec = {"kind": "files", "files": self.files}
        with _lock:
            push_undo(label, lambda: reverse(spec), spec)
            for f in self.files:
                _pending.discard(f["blob"])
        return True


def push_moves(label: str, pairs) -> None:
    """Files that were moved or renamed: [(where it was, where it is now)]."""
    spec = {"kind": "move", "pairs": [[str(a), str(b)] for a, b in pairs]}
    push_undo(label, lambda: reverse(spec), spec)


def push_trash(label: str, paths) -> None:
    """Files that went to the recycle bin; "geri al" takes them out again (core/trash.py)."""
    spec = {"kind": "trash", "paths": [str(p) for p in paths]}
    push_undo(label, lambda: reverse(spec), spec)


def _beside(path: Path, tag: str) -> Path:
    n, out = 2, path.with_name(f"{path.stem} ({tag}){path.suffix}")
    while out.exists():
        out = path.with_name(f"{path.stem} ({tag} {n}){path.suffix}")
        n += 1
    return out


def reverse(spec: dict) -> str:
    """Carry out a saved reversal and say what came of it, file by file."""
    if spec["kind"] == "trash":
        from core import trash
        back, left = [], []
        for p in map(Path, spec["paths"]):
            try:
                at = trash.restore(p)
                back.append(p.name if at.name == p.name else f"{p.name} (something else stands there now, so it is called '{at.name}')")
            except trash.NotInBin as exc:
                left.append(f"'{p.name}': {exc}")
        if not back:
            raise RuntimeError("; ".join(left[:3]))
        return f"Back from the recycle bin: {', '.join(back[:5])}" + (f" and {len(back) - 5} more" if len(back) > 5 else "") + "." + (" But: " + "; ".join(left[:3]) + "." if left else "")
    if spec["kind"] == "move":
        back, left = [], []
        for origin, now in ((Path(a), Path(b)) for a, b in reversed(spec["pairs"])):
            if not now.exists():
                left.append(f"'{now.name}' is no longer there")
            elif origin.exists():
                left.append(f"'{origin.name}' already exists in {origin.parent.name}/, so it was not overwritten")
            else:
                origin.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(now), str(origin))
                back.append(origin.name)
        if not back and left:
            raise RuntimeError("; ".join(left[:5]))
        for folder in {Path(b).parent for _a, b in spec["pairs"]} if len(spec["pairs"]) > 1 else ():
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()                             # a folder the organising made, empty again
        return f"{len(back)} item(s) moved back." + (" But: " + "; ".join(left[:5]) + "." if left else "")

    missing = [f["path"] for f in spec["files"] if f["blob"] and not (_store() / f["blob"]).is_file()]
    if missing:
        raise RuntimeError(f"the saved copy of '{Path(missing[0]).name}' is gone; nothing was changed")
    out = []
    for f in spec["files"]:
        path, now = Path(f["path"]), _digest(Path(f["path"]))
        touched = now is not None and now != f.get("after")
        if f["blob"] is None:
            if now is None:
                out.append(f"'{path.name}' is already gone")
            elif touched:
                out.append(f"'{path.name}' was changed since, so it was NOT deleted")
            else:
                path.unlink()
                out.append(f"'{path.name}' removed (it did not exist before)")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if touched:
            kept = _beside(path, "geri almadan önce")
            shutil.copy2(path, kept)
            out.append(f"your later version kept as '{kept.name}'")
        tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        shutil.copy2(_store() / f["blob"], tmp)
        os.replace(tmp, path)
        out.append(f"'{path.name}' restored")
    return "; ".join(out) + "."


# ── settings a tool changed ──────────────────────────────────────────────────
# Tools whose settings are the user's own choices. Others keep bookkeeping there (paths found, limits
# reached), and "geri al" must never land on that instead of the user's last real change.
SETTINGS_TOOLS = frozenset({"architect", "awareness", "care_notes", "home_alerts", "project_memory",
                            "self_update", "system_alerts", "voice_volume", "while_away"})


def settings_state() -> dict:
    """The tools' settings now (kept in memory only: they may hold keys)."""
    import copy
    from memory.config_manager import load_api_keys
    return copy.deepcopy(load_api_keys().get("plugin_config") or {})


def settings_commit(tool: str, before: dict) -> bool:
    """If the tool just changed settings, make exactly those values reversible."""
    now = settings_state()
    gone = object()
    diff = []
    for space in set(before) | set(now):
        a, b = before.get(space) or {}, now.get(space) or {}
        if isinstance(a, dict) and isinstance(b, dict):
            diff += [(space, k, a.get(k, gone)) for k in set(a) | set(b) if a.get(k, gone) != b.get(k, gone)]
    if not diff:
        return False

    def back() -> str:
        from memory.config_manager import update_config
        cur = settings_state()
        for space, key, value in diff:
            if value is gone:
                (cur.get(space) or {}).pop(key, None)
            else:
                cur.setdefault(space, {})[key] = value
        update_config(plugin_config=cur)
        return "Setting(s) back as before: " + ", ".join(f"{s}.{k}" for s, k, _v in diff[:6])
    push_undo(f"{tool} settings", back)
    return True
