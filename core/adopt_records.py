"""The updater's records, kept under FRIDAY's own name.

An update is always finished by the version that began it, and that one may have written its records beside the program under another
name. They are known by their form (`.<word>-update.json`, `.<word>-backups` …), never by the word. Their content stays as it is:
which files were installed, with which digest, which backup belongs to them. Standard library only; runs before anything is loaded.
An update writes files in the order of their names: this one stands before core/app_updater.py on purpose, which needs it when it was
stopped in between.
"""
import os
import re
from pathlib import Path

OURS = "friday"
_RECORD = re.compile(r"\.([a-z]+)-(update-history\.json|update\.json|update\.guard|update\.lock|backups)")
_STEP = re.compile(rb"[A-Z]+(/[0-9] (?:checking|applying|git\n|zip\n|rollback\n))")
# The lock goes last: while it is there under its old name, a start that was cut off here begins again where it stopped.
_ORDER = ("backups", "update.json", "update-history.json", "update.guard", "update.lock")


def _still_working(guard: Path) -> bool:
    """Is another program updating at this moment? The kernel holds its lock, and lets go when it ends."""
    with guard.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
    return False


def _take(old: Path, new: Path, what: str) -> None:
    if what == "update.guard":
        old.unlink()                                       # empty: only its lock meant something
    elif what == "backups" and new.is_dir():
        for folder in sorted(old.iterdir()):
            if not (new / folder.name).exists():
                os.rename(folder, new / folder.name)
        if not any(old.iterdir()):
            old.rmdir()
    elif what == "update.lock" and not new.exists():
        half = new.with_name(new.name + ".tmp")
        half.write_bytes(_STEP.sub(OURS.upper().encode() + rb"\1", old.read_bytes(), count=1))
        os.replace(half, new)
        old.unlink()
    elif what.endswith(".json"):                           # both there: the version before this one was put back once and updated again
        if not new.exists() or old.stat().st_mtime_ns > new.stat().st_mtime_ns:
            os.replace(old, new)
        else:
            old.unlink()
    elif not new.exists():
        os.rename(old, new)


def records(root, *, held=False) -> list[str]:
    """→ what was taken over. Raises RuntimeError while another version is still at work here.
    held: it is this very program that holds the lock (a stopped update is being recovered); then the guard waits for the next start."""
    root = Path(root)
    found = []
    for entry in os.scandir(root):
        match = _RECORD.fullmatch(entry.name)
        if match and match[1] != OURS and not entry.is_symlink() and not (held and match[2] == "update.guard"):
            found.append((_ORDER.index(match[2]), match[2], Path(entry.path)))
    if any(what == "update.guard" and _still_working(path) for _, what, path in found):
        raise RuntimeError("Başka bir güncelleme hâlâ çalışıyor. Bitince FRIDAY'i yeniden aç.")
    for _, what, path in sorted(found):
        _take(path, root / f".{OURS}-{what}", what)
    return [path.name for _, _, path in sorted(found)]
