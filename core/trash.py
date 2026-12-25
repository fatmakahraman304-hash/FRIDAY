"""Back out of the recycle bin: "geri al" after a deletion really brings the file back.

send2trash puts a file in the bin but cannot take it out. Asking Windows' own window for it by name failed quietly: with
"hide extensions for known file types" on (the default) the bin calls "plan.pdf" just "plan". The bin itself is two
files beside each other, and one of them says where the other came from, so it is read from there.

    restore(original) -> the path where it stands again. Raises NotInBin with the reason.

Nothing is written over: when something stands at the old place, the file comes back beside it under a free name.
"""
from __future__ import annotations

import configparser
import os
import struct
import sys
from pathlib import Path
from urllib.parse import unquote


class NotInBin(Exception):
    pass


def _windows_record(info: Path) -> tuple[str, int] | None:
    """(where it came from, when) out of a $I file. Version 1 (Windows 7/8): a fixed 520-byte path; version 2: its length first."""
    raw = info.read_bytes()
    if len(raw) < 28:
        return None
    version, _size, when = struct.unpack_from("<qqq", raw)
    if version == 1:
        text = raw[24:24 + 520]
    elif version == 2:
        count = struct.unpack_from("<i", raw, 24)[0]
        if not 0 < count < 40000:
            return None
        text = raw[28:28 + 2 * count]
    else:
        return None
    return text.decode("utf-16-le", "replace").split("\0")[0], when


def _names(original: Path) -> set[str]:
    """The path as it was called and as the bin writes it: C:\\Users\\RUNNER~1 is C:\\Users\\runneradmin there, a linked folder is its target."""
    names = {str(original)}
    try:
        names.add(str(original.parent.resolve() / original.name))
    except OSError:                                           # the folder is gone too: its first name is all there is
        pass
    return {os.path.normcase(n) for n in names}


def _in_windows_bin(original: Path, bins: list[Path]) -> tuple[Path, Path] | None:
    """The newest ($R file, $I file) that came from this very path."""
    want, found = _names(original), []
    for place in bins:
        try:
            infos = list(place.glob("$I*"))
        except OSError:                                       # another account's bin
            continue
        for info in infos:
            try:
                got = _windows_record(info)
            except OSError:
                continue
            kept = info.with_name("$R" + info.name[2:])
            if got and os.path.normcase(got[0]) in want and os.path.lexists(kept):
                found.append((got[1], kept, info))
    return max(found)[1:] if found else None


def _windows_bins(original: Path) -> list[Path]:
    root = Path(original.anchor) / "$Recycle.Bin"
    try:
        return [p for p in root.iterdir() if p.is_dir()]
    except OSError:
        return []


def _in_desktop_bin(original: Path, home: Path) -> tuple[Path, Path] | None:
    """Linux: <bin>/info/<name>.trashinfo says where <bin>/files/<name> came from (freedesktop.org Trash)."""
    found = []
    for info in (home / "info").glob("*.trashinfo"):
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(info.read_text(encoding="utf-8"))
            came, when = unquote(parser["Trash Info"]["Path"]), parser["Trash Info"].get("DeletionDate", "")
        except (OSError, ValueError, KeyError, configparser.Error):
            continue
        kept = home / "files" / info.stem
        if came in _names(original) and os.path.lexists(kept):
            found.append((when, info.stat().st_mtime_ns, kept, info))
    return max(found)[2:] if found else None


def restore(original) -> Path:
    original = Path(original).absolute()
    if sys.platform == "win32":
        hit = _in_windows_bin(original, _windows_bins(original))
    elif sys.platform == "darwin":
        kept = Path.home() / ".Trash" / original.name
        hit = (kept, None) if os.path.lexists(kept) else None
    else:
        hit = _in_desktop_bin(original, Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash")
    if hit is None:
        raise NotInBin("çöp kutusunda bulunamadı; kutu boşaltılmış ya da dosya elle geri alınmış olabilir")
    kept, info = hit
    to, n = original, 2
    while os.path.lexists(to):
        to, n = original.with_name(f"{original.stem} ({n}){original.suffix}"), n + 1
    try:
        to.parent.mkdir(parents=True, exist_ok=True)
        os.replace(kept, to)
    except OSError as exc:
        raise NotInBin(f"kutudan çıkarılamadı ({exc.strerror or type(exc).__name__}); orada duruyor") from exc
    if info is not None:
        info.unlink(missing_ok=True)
    return to
