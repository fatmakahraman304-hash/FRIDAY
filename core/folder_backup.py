"""
Copies of a project folder as it was on a day: "villa klasörünü yedekle", "her gün yedekle", "dünkü hâlini geri getir".

A backup is one zip with every file in it, read back whole before it counts. Restoring never writes over the folder: the old state
is put beside it. A copy on the same disk does not survive that disk, and FRIDAY says so.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from core.swallowed import note as _swallowed

KEEP_AUTO = 10                         # of the daily ones; those the user asked for are never removed
MOST_BYTES, MOST_FILES = 40 * 1024 ** 3, 200_000
SPARE = 1024 ** 3                      # left free on the disk
DAY_H = 20.0
SKIP_DIRS = {"node_modules", "__pycache__", ".venv", "venv", "$recycle.bin", "system volume information"}
PACKED = {".jpg", ".jpeg", ".png", ".webp", ".zip", ".7z", ".rar", ".mp4", ".mov", ".mkv", ".mp3", ".pdf", ".docx", ".xlsx", ".pptx", ".skp", ".glb"}
_AWAY = 0x400000 | 0x1000              # a cloud file that is not on this disk
AUTO = " oto"
WHOSE = "klasör.txt"                   # beside the backups: which folder they are of
_lock = threading.Lock()
_running = threading.Event()


class BackupError(ValueError):
    """Said to the user as it is."""


def _path():
    from core.identity import data_home
    return data_home() / "folder_backup.json"


def watched() -> list[dict]:
    from core import statefile
    return statefile.read(_path(), [], [{"folder": statefile.Must(""), "to": "", "tried": statefile.Maybe(0.0), "failed": statefile.Maybe("")}])


def _save(items: list[dict]) -> None:
    from core import statefile
    if not statefile.write(_path(), items):
        raise BackupError("yedek listesi yazılamadı")


def home() -> Path:
    from actions.file_controller import _get_documents
    return _get_documents() / "FRIDAY" / "Yedekler"


def store(folder: Path, to: Path | None = None) -> Path:
    """Where this folder's backups are; two folders of the same name do not share one."""
    mark = hashlib.sha256(os.path.normcase(str(folder.resolve())).encode("utf-8", "replace")).hexdigest()[:6]
    return (to / "FRIDAY Yedekleri" if to else home()) / f"{folder.name[:60]} {mark}"


def files_of(folder: Path, leave: tuple[Path, ...] = ()) -> tuple[list[tuple[str, Path, os.stat_result]], list[str]]:
    """([(name inside, path, stat)], [what is not taken]) — links are not followed, the backups themselves are not backed up."""
    out, missed = [], []
    leave = tuple(p.resolve() for p in leave if p)

    def lost(exc):
        missed.append(Path(getattr(exc, "filename", "") or "?").name)
    for here, dirs, names in os.walk(folder, onerror=lost):
        at = Path(here)
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS and not (at / d).is_symlink() and (at / d).resolve() not in leave)
        for name in sorted(names):
            p = at / name
            if name.startswith("~$") or name.endswith((".tmp", ".part")) or p.is_symlink():
                continue
            try:
                st = p.stat()
            except OSError:
                missed.append(name)
                continue
            if getattr(st, "st_file_attributes", 0) & _AWAY:
                missed.append(name)
                continue
            out.append((p.relative_to(folder).as_posix(), p, st))
            if len(out) > MOST_FILES:
                raise BackupError("klasörde çok fazla dosya var; içinden bir klasör seç")
    return out, missed


def _mark(files) -> str:
    h = hashlib.sha256()
    for rel, _p, st in files:
        h.update(f"{rel}\0{st.st_size}\0{st.st_mtime_ns}\n".encode("utf-8", "surrogatepass"))
    return h.hexdigest()


def backups(folder: Path, to: Path | None = None) -> list[Path]:
    """Newest first."""
    found = {p for place in {store(folder), store(folder, to)} if place.is_dir() for p in place.glob("*.zip")}
    return sorted(found, key=lambda p: p.name, reverse=True)


def known(name: str) -> list[Path]:
    """Folders with a backup by this name, there or not: a deleted folder is when a backup is wanted most."""
    q, found = name.casefold().strip().rstrip("\\/"), []
    places = {home(), *(Path(w["to"]) / "FRIDAY Yedekleri" for w in watched() if w.get("to"))}
    for note in (n for p in places if p.is_dir() for n in p.glob(f"*/{WHOSE}")):
        try:
            folder = Path(note.read_text(encoding="utf-8").strip())
        except (OSError, UnicodeDecodeError):
            continue
        if q and q in (str(folder).casefold(), folder.name.casefold()) and folder not in found:
            found.append(folder)
    return found


def _comment(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            return z.comment.decode("ascii", "ignore")
    except (OSError, zipfile.BadZipFile):
        return ""


def when(path: Path) -> str:
    m = re.match(r"(\d{4})-(\d\d)-(\d\d) (\d\d)(\d\d)", path.name)
    return f"{m[3]}.{m[2]}.{m[1]} {m[4]}:{m[5]}" if m else path.stem


def make(folder: Path, to: Path | None = None, auto: bool = False, stop=None) -> dict:
    """{"path", "files", "bytes", "missed", "same"}: `same` when nothing changed since the last one and none was written."""
    if not folder.is_dir():
        raise BackupError(f"{folder.name} klasörü yok")
    if to and not to.is_dir():
        raise BackupError(f"yedeğin konacağı yer ({to}) şu an yok; disk takılı mı")
    place = store(folder, to)
    if to and to.resolve().is_relative_to(folder.resolve()):
        raise BackupError("yedek, yedeklenen klasörün içine konmaz")
    files, missed = files_of(folder, (home(), place.parent))
    if not files:
        raise BackupError(f"{folder.name} içinde yedeklenecek dosya yok")
    total, mark = sum(st.st_size for _r, _p, st in files), _mark(files)
    last = next(iter(sorted(place.glob("*.zip"), key=lambda p: p.name, reverse=True)), None) if place.is_dir() else None
    if last and not missed and _comment(last) == mark:
        return {"path": last, "files": len(files), "bytes": last.stat().st_size, "missed": [], "same": True}
    if total > MOST_BYTES:
        raise BackupError(f"{folder.name} çok büyük ({total / 1024 ** 3:.0f} GB); içinden bir klasör seç")
    place.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(place).free < total + SPARE:
        raise BackupError(f"diskte yer az: {total / 1024 ** 3:.1f} GB gerekiyor")
    (place / WHOSE).write_text(str(folder), encoding="utf-8")
    stem = datetime.now().strftime("%Y-%m-%d %H%M%S") + (AUTO if auto else "")
    out = place / f"{stem}.zip"
    part, taken = out.with_suffix(".part"), 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
            for rel, p, _st in files:
                if stop is not None and stop.is_set():
                    raise BackupError("yedek durduruldu")
                try:
                    with open(p, "rb"):                              # open in another program: known before its place in the zip is begun
                        pass
                    z.write(p, rel, zipfile.ZIP_STORED if p.suffix.lower() in PACKED else zipfile.ZIP_DEFLATED)
                    taken += 1
                except OSError as exc:
                    if isinstance(exc, OSError) and exc.errno == 28:
                        raise BackupError("disk doldu") from None
                    if z.fp is None or (z.filelist and z.filelist[-1].filename == rel):
                        raise BackupError(f"{p.name} okunurken koptu") from None
                    missed.append(p.name)
            z.comment = (mark if not missed else "eksik").encode("ascii")
        if not taken:
            raise BackupError("dosyaların hiçbiri okunamadı")
        with zipfile.ZipFile(part) as z:
            bad = z.testzip()
            if bad or len(z.namelist()) != taken:
                raise BackupError("yazılan yedek geri okunamadı; bırakmadım")
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    if auto:
        for old in [p for p in sorted(place.glob(f"*{AUTO}.zip"), reverse=True)][KEEP_AUTO:]:
            try:
                old.unlink()
            except OSError as exc:
                _swallowed(exc)
    return {"path": out, "files": taken, "bytes": out.stat().st_size, "missed": missed, "same": False}


def choose(items: list[Path], day: str = "") -> Path | None:
    """The newest one, or the newest of a day ('2026-12-20'), or the last before it when that day has none."""
    if not day:
        return items[0] if items else None
    return next((p for p in items if p.name[:10] <= day), None)


def changes(folder: Path, backup: Path) -> dict:
    """What the folder has now against that backup: {"new", "gone", "changed"}, names inside the folder. Same size and day = not read again."""
    import zlib
    files, missed = files_of(folder, (home(), backup.parent.parent))
    now = {rel: (p, st) for rel, p, st in files}
    with zipfile.ZipFile(backup) as z:
        then = {i.filename: i for i in z.infolist() if not i.is_dir()}
    changed = []
    for rel in sorted(now.keys() & then.keys()):
        (p, st), old = now[rel], then[rel]
        if st.st_size == old.file_size:
            try:
                if abs(time.mktime((*old.date_time, 0, 0, -1)) - st.st_mtime) <= 2:      # a zip keeps every second second
                    continue
                crc = 0
                with p.open("rb") as f:
                    while part := f.read(1 << 20):
                        crc = zlib.crc32(part, crc)
                if crc == old.CRC:
                    continue
            except (OSError, ValueError, OverflowError) as exc:
                _swallowed(exc)
        changed.append(rel)
    return {"new": sorted(now.keys() - then.keys()), "gone": sorted(r for r in then.keys() - now.keys() if r.rsplit("/", 1)[-1] not in missed), "changed": changed}


def restore(folder: Path, backup: Path, only: str = "") -> tuple[Path, int]:
    """Beside the folder, never into it. `only`: a file (or part of its name) instead of everything."""
    from core.library import fold
    with zipfile.ZipFile(backup) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if only:
            q = fold(only)
            exact = [i for i in infos if fold(i.filename.rsplit("/", 1)[-1]) == q or fold(i.filename) == q]
            infos = exact or [i for i in infos if q in fold(i.filename.rsplit("/", 1)[-1])]
            if not infos:
                raise BackupError(f"bu yedekte '{only[:60]}' diye bir dosya yok")
        base = folder.with_name(f"{folder.name} (yedek {backup.name[:15]})")
        n, target = 2, base
        while target.exists():
            target, n = folder.with_name(f"{base.name} {n}"), n + 1
        if shutil.disk_usage(folder.parent if folder.parent.is_dir() else Path.home()).free < sum(i.file_size for i in infos) + SPARE:
            raise BackupError("diskte yer az")
        target.mkdir(parents=True)
        root = target.resolve()
        for i in infos:
            if not (root / i.filename).resolve().is_relative_to(root):
                raise BackupError("yedek dosyası bozuk")
            got = Path(z.extract(i, target))
            try:                                                 # the day it was last worked on, not today
                stamp = time.mktime((*i.date_time, 0, 0, -1))
                os.utime(got, (stamp, stamp))
            except (OSError, ValueError, OverflowError) as exc:
                _swallowed(exc)
        return target, len(infos)


def same_disk(folder: Path, place: Path) -> bool:
    try:
        while not place.exists():
            place = place.parent
        return folder.stat().st_dev == place.stat().st_dev
    except OSError:
        return True


# ── every day ─────────────────────────────────────────────────────────────────
def watch(folder: Path, to: Path | None = None) -> None:
    with _lock:
        rest = [w for w in watched() if Path(w["folder"]) != folder]
        _save([*rest, {"folder": str(folder), "to": str(to) if to else "", "tried": 0.0, "failed": ""}])


def unwatch(folder: Path) -> bool:
    with _lock:
        items = watched()
        rest = [w for w in items if Path(w["folder"]) != folder]
        if len(rest) != len(items):
            _save(rest)
        return len(rest) != len(items)


def due(now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    return [w for w in watched() if not 0 <= now - float(w.get("tried") or 0) < DAY_H * 3600]


def round_(now: float | None = None) -> list[str]:
    """The daily ones whose time it is. What is said aloud: only a failure, and the same one only once."""
    now, told = time.time() if now is None else now, []
    for w in due(now):
        folder, why = Path(w["folder"]), ""
        try:
            got = make(folder, Path(w["to"]) if w.get("to") else None, auto=True)
            if not got["same"]:
                print(f"[Yedek] {folder.name}: {got['files']} dosya, {len(got['missed'])} eksik")
        except Exception as exc:
            why = str(exc)[:160] if isinstance(exc, BackupError) else type(exc).__name__
        with _lock:
            items = watched()
            for x in items:
                if x["folder"] == w["folder"]:
                    if why and why != x.get("failed"):
                        told.append(f"{folder.name} klasörünün günlük yedeği alınamadı: {why}.")
                    x["tried"], x["failed"] = now, why
            _save(items)
    return told


def start(say) -> bool:
    from core import hold
    if _running.is_set() or hold.on() or not due():
        return False
    _running.set()

    def work():
        try:
            for text in round_():
                say(f"[BACKUP_FAILED] {text} Tell the user in one short sentence and offer to look into it. No tools unless they ask.")
        except Exception as exc:
            print(f"[Yedek] {exc}")
        finally:
            _running.clear()
    threading.Thread(target=work, daemon=True, name="friday-folder-backup").start()
    return True
