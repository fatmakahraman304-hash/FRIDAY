"""
Two chores nobody does by hand: files that are there more than once, and a folder full of "IMG_4411 (2).jpg".

Copies are the same byte for byte, never merely alike. Which one stays is decided the same way each time, and it is
read again right before the others go to the recycle bin. Renaming is shown first and can be undone as a whole.
"""
from __future__ import annotations

import hashlib
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from core.swallowed import note as _swallowed

MOST_FILES, SMALLEST = 60_000, 1024
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "appdata", ".venv", "venv", "site-packages"}
_AWAY = 0x400000 | 0x1000                                                # a cloud file: reading it would download it
_COPY = re.compile(r"\(\d+\)|\bkopya|\bcopy\b|\bkopyası\b| - kopya", re.I)
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_DEVICE = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")


class TidyError(ValueError):
    """Said to the user as it is."""


def digest(path: Path, first: int = 0) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        if first:
            h.update(f.read(first))
        else:
            while block := f.read(1 << 20):
                h.update(block)
    return h.hexdigest()


def _keep_first(p: Path):
    """The one that stays: without '(1)' or 'kopya' in its name, then the older, then the shorter path."""
    return bool(_COPY.search(p.stem)), p.stat().st_mtime, len(str(p)), str(p)


def duplicates(folder: Path) -> tuple[list[list[Path]], int]:
    """([[the one that stays, copy, copy …]], files looked at), the most wasteful group first."""
    by_size, seen, looked = defaultdict(list), set(), 0
    for here, dirs, names in os.walk(folder, onerror=_swallowed):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".") and not (Path(here) / d).is_symlink()]
        for name in names:
            p = Path(here) / name
            try:
                st = p.stat()
                if p.is_symlink() or st.st_size < SMALLEST or getattr(st, "st_file_attributes", 0) & _AWAY:
                    continue
            except OSError:
                continue
            looked += 1
            if looked > MOST_FILES:
                raise TidyError("klasörde çok fazla dosya var; içinden bir klasör seç")
            if st.st_ino and (st.st_dev, st.st_ino) in seen:              # one file under two names: nothing to win
                continue
            seen.add((st.st_dev, st.st_ino))
            by_size[st.st_size].append(p)
    groups = []
    for size, same in by_size.items():
        for first in (65536, 0) if size > 65536 else (0,):
            heads = defaultdict(list)
            for p in same:
                try:
                    heads[digest(p, first)].append(p)
                except OSError as exc:
                    _swallowed(exc)
            same = [p for g in heads.values() if len(g) > 1 for p in g]
        groups += [sorted(g, key=_keep_first) for g in heads.values() if len(g) > 1]
    return sorted(groups, key=lambda g: -g[0].stat().st_size * (len(g) - 1)), looked


def wasted(groups: list[list[Path]]) -> int:
    return sum(g[0].stat().st_size * (len(g) - 1) for g in groups if g[0].exists())


def bin_copies(groups: list[list[Path]], trash) -> tuple[list[Path], list[str]]:
    """(sent to the bin, left with the reason). The one that stays is read again before each of its copies goes."""
    gone, left = [], []
    for keep, *copies in groups:
        for p in copies:
            try:
                if not keep.is_file() or os.path.samefile(keep, p) or digest(keep) != digest(p):
                    left.append(f"{p.name} (artık aynı değil)")
                    continue
                trash(str(p))
                gone.append(p) if not p.exists() else left.append(f"{p.name} (silinemedi)")
            except Exception as exc:
                left.append(f"{p.name} ({type(exc).__name__})")
    return gone, left


def natural(path: Path):
    return [(0, int(t), "") if t.isdecimal() else (1, 0, t.casefold()) for t in re.split(r"(\d+)", path.name) if t]


def new_names(folder: Path, pattern: str = "", find: str = "", replace: str = "", kind: str = "") -> list[tuple[Path, Path]]:
    """[(now, then)] for the files of one folder. pattern: 'Villa {n}', 'Şantiye {tarih} {n}', '{ad} rev2'."""
    kinds = {"resim": {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tif", ".tiff"}, "pdf": {".pdf"}}.get(kind.casefold())
    ext = "." + kind.casefold().lstrip(".") if kind and not kinds else ""
    files = sorted((p for p in folder.iterdir() if p.is_file() and not p.is_symlink() and not p.name.startswith((".", "~$")) and p.name.casefold() != "desktop.ini"
                    and (p.suffix.lower() in kinds if kinds else not ext or p.suffix.casefold() == ext)), key=natural)
    if not files:
        raise TidyError("bu klasörde böyle dosya yok")
    if not pattern and not find:
        raise TidyError("yeni ad nasıl olsun? Örneğin 'Villa {n}'")
    if pattern and not re.search(r"\{(n|ad)\}", pattern):
        pattern += " {n}"
    width, want = max(2, len(str(len(files)))), []
    for i, p in enumerate(files, 1):
        stem = p.stem
        if pattern:
            values = {"n": str(i).zfill(width), "ad": p.stem, "tarih": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")}
            stem = re.sub(r"\{(n|ad|tarih)\}", lambda m: values[m[1]], pattern)
        if find:
            stem = re.sub(re.escape(find), lambda _m: replace, stem, flags=re.I)
        stem = " ".join(_BAD.sub(" ", stem).split()).strip(" .")[:150]
        if not stem or _DEVICE.fullmatch(stem):
            raise TidyError(f"{p.name} için geçerli bir ad çıkmıyor")
        want.append((p, stem))
    moving = [(p, stem) for p, stem in want if stem + p.suffix != p.name]
    taken, out = {p.name.casefold() for p in folder.iterdir()} - {p.name.casefold() for p, _s in moving}, []
    for p, stem in moving:
        name, n = stem + p.suffix, 2
        while name.casefold() in taken:
            name, n = f"{stem} ({n}){p.suffix}", n + 1
        taken.add(name.casefold())
        if name != p.name:
            out.append((p, p.with_name(name)))
    return out


def rename(pairs: list[tuple[Path, Path]]) -> list[tuple[Path, Path]]:
    """All of them or none: when one will not go, those before it get their names back. The steps taken, for undo: when
    a new name is still the old name of another file ('02' becomes '01'), all of them step aside first."""
    old = {a.name.casefold() for a, _b in pairs}
    steps = pairs
    if any(b.name.casefold() in old for _a, b in pairs):
        aside = [a.with_name(f"~friday {i} {a.name}") for i, (a, _b) in enumerate(pairs)]
        steps = [(a, t) for (a, _b), t in zip(pairs, aside)] + [(t, b) for (_a, b), t in zip(pairs, aside)]
    done = []
    try:
        for a, b in steps:
            if b.exists():
                raise TidyError(f"{b.name} adında bir dosya zaten var")
            os.rename(a, b)
            done.append((a, b))
    except (OSError, TidyError) as exc:
        for x, y in reversed(done):
            os.rename(y, x)
        raise TidyError(str(exc) if isinstance(exc, TidyError) else f"{a.name} başka bir programda açık olabilir; hiçbirini değiştirmedim") from None
    return done
