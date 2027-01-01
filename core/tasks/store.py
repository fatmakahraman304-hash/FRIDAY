"""Background tasks on the disk.

`<id>.json` is the task: what it is and how far it has come; the window reads it often. `<id>.turns.json` is its talk with the model, which only the
worker reads (a research has one for each question, `<id>.<key>.turns.json`), and `<id>/` its folder. A file is always written beside the old one and then
put in its place, so a power cut leaves the old one whole.
"""
from __future__ import annotations

import copy
import json
import os
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

_MAX_EVENTS, _KEEP_FINISHED = 200, 100


def new_id() -> str:
    return time.strftime("t%m%d") + secrets.token_hex(3)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)      # one for each writer: two would cut each other's off
    try:
        with open(handle, "w", encoding="utf-8") as file:
            file.write(text)
        for pause in (0.05, 0.1, 0.15, 0.2, None):
            try:
                os.replace(name, path)
                break
            except PermissionError:                            # Windows: a virus scanner is looking into it just now
                if pause is None:
                    raise
                time.sleep(pause)
    finally:
        Path(name).unlink(missing_ok=True)


def read_json(path: Path, default):
    """What stands in the file; `default` when it is not there or is no JSON."""
    try:
        written = path.read_bytes()
        return json.loads(written.decode("utf-8"))
    except (OSError, ValueError):
        return default


class TaskStore:
    """What it gives out are copies; a task is changed with `update` or `mutate` only."""

    def __init__(self, root: Path, *, encrypted_records=False):
        self.root, self.encrypted_records = Path(root), encrypted_records
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock, self._tasks, self._records = threading.RLock(), {}, None
        if encrypted_records:
            from core.tasks.encrypted_records import EncryptedRecords
            self._records = EncryptedRecords(self.root)
        elif os.path.lexists(self.root / "_live_records"):
            raise RuntimeError("Encrypted task root requires explicit encrypted mode")
        try:
            for path in self.record_paths(self.root, "*.json"):
                task = None if path.name.endswith(".turns.json") else self.read_record(path, None)
                if isinstance(task, dict) and task.get("id"):
                    self._tasks[task["id"]] = task
        except Exception:
            self.close()
            raise

    # ── the files, plain or encrypted ────────────────────────────────────────
    def read_record(self, path, default):
        with self._lock:
            return self._records.read(path, default) if self._records else read_json(path, default)

    def write_record(self, path, data):
        with self._lock:
            (self._records.write if self._records else write_json)(path, data)

    def record_paths(self, folder, pattern):
        with self._lock:
            return self._records.paths(folder, pattern) if self._records else list(Path(folder).glob(pattern))

    def record_exists(self, path):
        with self._lock:
            return self._records.exists(path) if self._records else Path(path).exists()

    def close(self):
        with self._lock:
            if self._records:
                self._records.close()

    def _path(self, tid: str, *more: str) -> Path:
        return self.root / ".".join([tid, *filter(None, more), "json"])

    def workdir(self, tid: str) -> Path:
        return self.root / tid

    # ── tasks ────────────────────────────────────────────────────────────────
    def _keep(self, task: dict) -> dict:
        task = json.loads(json.dumps(task))                    # as it will come back from the disk
        self.write_record(self._path(task["id"]), task)        # first the disk: if that fails, nothing has changed
        self._tasks[task["id"]] = task
        return copy.deepcopy(task)

    def create(self, task: dict) -> dict:
        with self._lock:
            kept = self._keep(task)
            self._prune()
            return kept

    def get(self, tid: str) -> dict | None:
        with self._lock:
            return copy.deepcopy(self._tasks.get(str(tid or "")))

    def all(self) -> list[dict]:
        """The oldest first."""
        with self._lock:
            return sorted(copy.deepcopy(list(self._tasks.values())), key=lambda task: task.get("created", 0))

    def mutate(self, tid: str, change) -> dict | None:
        """`change(task)` alters it in place; nobody else comes between reading and writing."""
        with self._lock:
            task = self.get(tid)
            if task is None:
                return None
            change(task)
            if task.get("events"):
                task["events"] = task["events"][-_MAX_EVENTS:]
            return self._keep(task)

    def update(self, tid: str, **fields) -> dict | None:
        return self.mutate(tid, lambda task: task.update(fields))

    # ── the talk with the model ──────────────────────────────────────────────
    def load_turns(self, tid: str, key: str = "") -> list:
        turns = self.read_record(self._path(tid, key, "turns"), [])
        return turns if isinstance(turns, list) else []

    def save_turns(self, tid: str, turns: list, key: str = "") -> None:
        self.write_record(self._path(tid, key, "turns"), turns)

    def _prune(self) -> None:
        """The last hundred finished ones are kept; their reports stay in any case. Encrypted ones are never removed by themselves."""
        if self.encrypted_records:
            return
        finished = [task["id"] for task in self.all() if task.get("status") in ("done", "failed", "cancelled")]
        for tid in finished[:-_KEEP_FINISHED]:
            del self._tasks[tid]
            for path in (self._path(tid), *self.root.glob(f"{tid}.*turns.json")):
                try:
                    path.unlink()
                except OSError as exc:
                    _swallowed(exc)
            shutil.rmtree(self.workdir(tid), ignore_errors=True)
