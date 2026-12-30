"""Small state files that survive a power cut, a full disk and a half-written copy.

    read(path, default)   -> what is stored, of the same kind as `default`; a damaged file is set aside as
                             <name>.bozuk and the last good copy (<name>.bak) is used
    write(path, value)    -> True when it is on the disk. The new text is complete before it takes the old one's place,
                             so at any moment the file is either the old or the new one, never a piece of one.
    read(path, default, like)   also gives every field the kind `like` shows (see fit); a row that is worthless is left out
    with changing(path):     reading, changing and writing as one step. The phone, the voice and a background job can all
                             add to the same list at the same moment; without this the last one writes over the others

Nothing here raises: a state file is never worth stopping FRIDAY for. What went wrong is noted once per file.
"""
from __future__ import annotations

import copy
import json
import math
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


class Must:
    """A field a row is worthless without: a timer without its end, a card without its question."""

    def __init__(self, like):
        self.like = like


class Maybe:
    """A field that may be missing, and then stays missing; one of another kind counts as missing too (a battery of null is not 0 %)."""

    def __init__(self, like):
        self.like = like


_BIG = {float: 3.2e10, int: 10 ** 15}                        # a moment past the year 2984 stops Windows' own clock functions


def _start(like):
    like = like.like if isinstance(like, (Must, Maybe)) else like
    if isinstance(like, dict):
        return {k: _start(v) for k, v in like.items() if k != "*" and not isinstance(v, Maybe)}
    return [] if isinstance(like, list) else like


def _fit(value, like) -> tuple:
    if isinstance(like, (Must, Maybe)):
        like = like.like
    if like is None:
        return value, True
    if isinstance(like, dict):
        if not isinstance(value, dict):
            return _start(like), False
        out, good = dict(value), True
        for key, kind in like.items():
            if key == "*":
                rows = {k: _fit(v, kind) for k, v in value.items() if k not in like}
                out = {**{k: out[k] for k in like if k in out}, **{k: v for k, (v, ok) in rows.items() if ok}}
            elif key in value:
                out[key], ok = _fit(value[key], kind)
                if not ok and isinstance(kind, Maybe):
                    del out[key]
                good = good and (not isinstance(kind, Must) or (ok and out[key] not in ("", None)))
            elif isinstance(kind, Must):
                good = False
            elif not isinstance(kind, Maybe):
                out[key] = _start(kind)
        return out, good
    if isinstance(like, list):
        if not isinstance(value, list):
            return [], False
        return [v for v, ok in (_fit(x, like[0]) for x in value) if ok] if like else value, True
    if isinstance(like, bool):
        return (value, True) if isinstance(value, bool) else (like, False)
    if isinstance(like, str):
        return (value, True) if isinstance(value, str) else (str(value), True) if isinstance(value, (int, float)) and not isinstance(value, bool) else (like, False)
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return like, False
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > _BIG[type(like)]:
        return like, False
    return (int(value) if isinstance(like, int) else value), True


def fit(value, like):
    """What was stored, in the form `like` shows: a field of another kind gets the one in `like`, a missing one too, a row
    without what it Must have is left out; what `like` does not speak of stays as it is. An older version, a hand edit or
    another device may have written something else, and one odd row must not close the whole list.

        {"items": [{"day": Must(""), "kurus": Must(0), "what": ""}], "limits": {"*": 0}}      "*": whatever the keys are called
    """
    return copy.deepcopy(_fit(value, like)[0])


def read(path, default, like=None):
    data = _read(path, default)
    if like is None or data is default:
        return data if like is None else fit(data, like)
    right = fit(data, like)
    if isinstance(data, list) and len(right) < len(data):
        _note(Path(path), f"{len(data) - len(right)} kayıt okunamadı, listeye alınmadı")
    return right


def _read(path, default):
    path = Path(path)
    kind = type(default)
    try:
        return _parse(path, kind)
    except FileNotFoundError:
        return default                                       # never written, or removed on purpose
    except OSError as e:                                     # Windows: just being replaced, or a virus scanner looks at it. An empty
        for wait in (.01, .03, .1, .3):                      # answer here is written back by whoever wanted to add a line
            time.sleep(wait)
            try:
                return _parse(path, kind)
            except FileNotFoundError:
                return default
            except (OSError, ValueError, RecursionError):
                continue
        _note(path, f"okunamadı ({type(e).__name__})")       # still locked: not damaged, nothing is moved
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
