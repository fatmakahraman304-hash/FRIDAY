"""Small state files that survive a power cut, a full disk and a half-written copy.

    read(path, default)   -> what is stored, of the same kind as `default`; a damaged file is set aside as
                             <name>.bozuk and the last good copy (<name>.bak) is used
    write(path, value)    -> True when it is on the disk. The new text is complete before it takes the old one's place,
                             so at any moment the file is either the old or the new one, never a piece of one.
    with changing(path):     reading, changing and writing as one step. The phone, the voice and a background job can all
                             add to the same list at the same moment; without this the last one writes over the others

Nothing here raises: a state file is never worth stopping FRIDAY for. What went wrong is noted once per file.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

_locks: dict[str, threading.Lock] = {}
_changes: dict[str, threading.RLock] = {}
_guard = threading.Lock()
_told: set[str] = set()


def _lock(path: Path) -> threading.Lock:
    with _guard:
        return _locks.setdefault(str(path), threading.Lock())


@contextmanager
def changing(path):
    """Hold this around read → change → write. Safe to nest; nothing slow (network, model) belongs inside."""
    with _guard:
        lock = _changes.setdefault(os.path.abspath(path), threading.RLock())
    with lock:
        yield


def _note(path: Path, what: str) -> None:
    """Once per file and problem: a full disk must not fill the log as well."""
    key = f"{path}|{what[:40]}"
    if key not in _told:
        _told.add(key)
        print(f"[Dosya] {path.name}: {what}")


def _parse(path: Path, kind: type):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, kind):
        raise ValueError(f"beklenen biçimde değil ({type(data).__name__})")
    return data


def read(path, default):
    path = Path(path)
    kind = type(default)
    try:
        return _parse(path, kind)
    except FileNotFoundError:
        return default                                       # never written, or removed on purpose
    except OSError as e:
        _note(path, f"okunamadı ({type(e).__name__})")       # locked for a moment: not damaged, nothing is moved
        return default
    except (ValueError, RecursionError) as e:
        with _lock(path):
            try:
                return _parse(path, kind)                    # another thread has just written it whole
            except (OSError, ValueError, RecursionError) as again:
                _note(path, f"bozuk ({type(again).__name__})")
            try:
                os.replace(path, path.with_name(path.name + ".bozuk"))
            except OSError:
                _note(path, "bozuk dosya kenara alınamadı")
            try:
                good = _parse(path.with_name(path.name + ".bak"), kind)
            except (OSError, ValueError, RecursionError):
                _note(path, f"bozuktu, yeniden başlandı ({type(e).__name__})")
                return default
        _note(path, "bozuktu, son sağlam kopyadan geri alındı")
        write(path, good)
        return good


def write(path, value, indent=1) -> bool:
    path = Path(path)
    text = json.dumps(value, ensure_ascii=False, indent=indent)
    with _lock(path):
        tmp = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=f".{path.name[:40]}-", suffix=".tmp", dir=path.parent)
            tmp = Path(name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            _keep_good_copy(path, text)
            _replace(tmp, path)
            tmp = None
            return True
        except OSError as e:                                 # disk full, read-only folder: the old file is still whole
            _note(path, f"kaydedilemedi ({e.strerror or type(e).__name__}); önceki hâli duruyor")
            return False
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    _note(path, "geçici dosya kaldırılamadı")


def put_text(path, text: str, encoding: str = "utf-8", newline: str | None = None) -> None:
    """Replace a file somebody may care about — the user's own, a project's — whole or not at all. Unlike write() it
    raises, so the caller says it did not happen; the old file is then as it was. (Opening a file to write empties it
    first: with a full disk that was the end of the old text.)"""
    path = Path(os.path.realpath(path))                      # through a link to the file itself, the link stays
    try:
        fd, name = tempfile.mkstemp(prefix=f".{path.name[:40]}-", suffix=".tmp", dir=path.parent)
    except PermissionError:                                  # a folder where nothing may be added, a file that may be changed
        if not path.exists():
            raise
        data = text.replace("\n", os.linesep if newline is None else newline or "\n").encode(encoding)
        old = path.read_bytes()
        try:
            path.write_bytes(data)
        except OSError:
            path.write_bytes(old)
            raise
        return
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            if not os.access(path, os.W_OK):
                raise PermissionError(13, "salt okunur dosya", str(path))
            shutil.copymode(path, tmp)
        elif os.name != "nt":
            mask = os.umask(0)
            os.umask(mask)
            tmp.chmod(0o666 & ~mask)                         # as an ordinary new file, not mkstemp's owner-only one
        with _lock(path):
            _replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _keep_good_copy(path: Path, new: str) -> None:
    """What is there now becomes <name>.bak — unless there is nothing, it is damaged, or it is the same."""
    if not path.exists():
        return
    try:
        old = path.read_bytes()
        json.loads(old)
        if old.decode("utf-8") != new:
            _swap_bytes(path.with_name(path.name + ".bak"), old)
    except (OSError, ValueError) as e:
        _note(path, f"yedeği alınamadı ({type(e).__name__})")


def _swap_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    _replace(tmp, path)


def _replace(src: Path, dst: Path) -> None:
    """os.replace, patient with Windows: a virus scanner or a reader may hold the file for a moment."""
    for wait in (0.02, 0.05, 0.1, 0.2, 0.4, None):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)
