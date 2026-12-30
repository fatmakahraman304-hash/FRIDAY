"""A file of the owner's by its name, looked for where people keep files."""
from __future__ import annotations

import os
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", "__pycache__", "AppData", ".venv", "venv"}


def roots() -> list[Path]:
    from core import places
    home = Path.home()
    out = []
    for p in (*(places.known(k) for k in ("desktop", "downloads", "documents", "pictures")),
              *(home / sub for sub in ("Desktop", "Masaüstü", "Downloads", "İndirilenler", "Documents", "Belgeler", "Pictures", "Resimler", "OneDrive/Desktop", "OneDrive/Masaüstü"))):
        if p.is_dir() and p not in out:
            out.append(p)
    return out


def find_file(name: str, where: list[Path], depth: int = 2) -> Path | None:
    """Exact name first, then the newest file whose name contains every word."""
    from core import places
    from core.turkish import fold
    q = fold(name)
    if not q:
        return None
    direct = places.path(name)                    # "masaüstü/plan.pdf" as well as a full path
    if direct.is_absolute():
        if direct.is_file():
            return direct
        q = fold(direct.name)
    words = [w for w in q.replace("_", " ").replace("-", " ").split() if w]
    exact, partial = [], []
    for root in where:
        base = len(root.parts)
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            if len(Path(dirpath).parts) - base >= depth:
                dirs[:] = []
            for f in files:
                fl = fold(f)
                p = Path(dirpath) / f
                if fl == q or Path(fl).stem == q:
                    exact.append(p)
                elif all(w in fl for w in words):
                    partial.append(p)
    pool = exact or partial
    if not pool:
        return None
    return max(pool, key=lambda p: p.stat().st_mtime)
