"""Moves FRIDAY's own program folder while no FRIDAY runs, and opens her again.

core/one_home.py copies this file out of the folder and runs it with the computer's own Python: a program that runs inside a folder keeps
it from being moved. One rename, then a hidden link at the old place, so that shortcuts, "Windows ile başlat" and Chrome's extension find
it as before. When the folder is held by something, it stays whole where it is and FRIDAY opens from there. Standard library only.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def link(at: Path, to: Path) -> None:
    """What still asks for the old place finds the new one. Windows: a junction needs no administrator."""
    if sys.platform == "win32":
        import _winapi
        import ctypes
        _winapi.CreateJunction(str(to), str(at))
        ctypes.windll.kernel32.SetFileAttributesW(str(at), 0x2 | 0x4)       # hidden, system
    else:
        at.symlink_to(to, target_is_directory=True)


def move(old: Path, new: Path, seconds: float = 60) -> str:
    """'' when it stands at the new place, else why it stayed."""
    end, why = time.monotonic() + seconds, ""
    new.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            os.rename(old, new)
            break
        except OSError as exc:                                             # FRIDAY is still closing, or a window is open in it
            why = exc.strerror or type(exc).__name__
            if time.monotonic() >= end:
                return why
            time.sleep(0.5)
    try:
        link(old, new)
        return ""
    except OSError as exc:
        os.rename(new, old)
        return exc.strerror or type(exc).__name__


def run(old: Path, new: Path, note: Path, python: str, seconds: float = 60) -> str:
    """python: which one opens FRIDAY, as a path inside her folder ("" = none, the move alone)."""
    why = move(old, new, seconds)
    try:
        tries = json.loads(note.read_text(encoding="utf-8")).get("tries", 0)
    except (OSError, ValueError):
        tries = 0
    note.write_text(json.dumps({"tries": tries + 1, "why": why, "to": str(new), "said": False}, ensure_ascii=False), encoding="utf-8")
    at = old if why else new
    if python:
        subprocess.Popen([str(at / python), str(at / "main.py")], cwd=str(at), env=dict(os.environ, FRIDAY_PROGRAM_STAYS="1"),
                         creationflags=0x00000008 if os.name == "nt" else 0)
    return why


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
