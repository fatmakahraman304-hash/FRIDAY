"""Archives: what is in them, and everything out of them into a folder of its own, under the names their writer gave.

    entries(path, password="")       -> [Entry(name, size, folder, locked), …]
    unpack(path, folder, password="") -> how many files; the folder must be empty or not there yet

A zip made by Windows here keeps its names in the letters of old DOS: read as the standard says, "Ödev çizimi" comes out as "ôdev ‡izimi".
.zip, .tar and packed single files are opened here; .7z, .rar and zips with the newer lock by 7-Zip, WinRAR or the tar of Windows, whichever is
there. Nothing lands outside the folder: a name that tries to is a reason to refuse the whole archive.
"""
from __future__ import annotations

import bz2
import gzip
import lzma
import os
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path
from typing import NamedTuple

from core.swallowed import note as _swallowed

MOST_BYTES, MOST_FILES = 50 * 1024 ** 3, 200_000
_BLOCK = 1024 * 1024


class ArchiveError(ValueError):
    """The sentence is for the user."""


class NeedsPassword(ArchiveError):
    def __init__(self, wrong: bool = False):
        super().__init__("arşivin parolası bu değil" if wrong else "arşiv parolalı; parolasını söylersen açarım")


class Entry(NamedTuple):
    name: str                         # with "/" between folders
    size: int
    folder: bool
    locked: bool


# ── names ────────────────────────────────────────────────────────────────────
def _reads_well(text: str) -> int:
    """How much this looks like names people give: letters of the languages around here, not frames and mathematical signs."""
    return sum(2 if c in "çğıöşüÇĞİÖŞÜ" else 1 if c.isalpha() and ord(c) < 0x250 else 0 if c in "–—’‘“”°²³·€£§ " else -3 for c in text if ord(c) > 127)


def _names(infos: list) -> list[str]:
    raw, out = {}, []
    for k, i in enumerate(infos):
        name = i.filename
        at = 0
        while at + 4 <= len(i.extra):                                  # some writers give the true name beside the old one
            kind, size = struct.unpack_from("<HH", i.extra, at)
            if kind == 0x7075 and size > 5:
                try:
                    name = i.extra[at + 9:at + 4 + size].decode("utf-8")
                    raw[k] = None
                except UnicodeDecodeError as exc:
                    _swallowed(exc)
            at += 4 + size
        if k not in raw and not i.flag_bits & 0x800 and not name.isascii():
            try:
                raw[k] = i.orig_filename.encode("cp437")
            except UnicodeEncodeError:
                raw[k] = None
        out.append(name)
    old = {k: b for k, b in raw.items() if b is not None}
    if old:
        for code in ("utf-8", *sorted(("cp857", "cp1254", "cp437"), key=lambda c: -_reads_well(b"\n".join(old.values()).decode(c, "replace")))):
            try:
                for k, b in old.items():
                    out[k] = b.decode(code)
                break
            except UnicodeDecodeError:
                continue
    return [n.replace("\\", "/") for n in out]


_RESERVED = re.compile(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)")


def _place(name: str) -> str:
    """A path that can stand under the folder on Windows too; raises for one that leads out of it."""
    parts = []
    for part in name.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ArchiveError(f"içinde klasörün dışına çıkmaya çalışan bir ad var ({name[:60]}); güvenli olmadığı için hiç açmadım")
        if not parts and re.fullmatch(r"[A-Za-z]:", part):
            continue
        part = re.sub(r'[<>:"|?*\x00-\x1f]', "_", part.encode("utf-8", "replace").decode("utf-8")).rstrip(" .") or "_"
        parts.append(("_" + part if _RESERVED.match(part) else part)[:180])
    return "/".join(parts)


def _letters(raw: bytes) -> str:
    """What another program printed. The tar of Windows writes names in the letters of the computer's language, not in UTF-8:
    on a Turkish one "Ödev çizimi" was read as "?dev ?izimi"."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        codes = ("mbcs", "oem", "cp1254") if os.name == "nt" else ("cp1254", "cp857")
        return max((raw.decode(c, "replace") for c in codes), key=_reads_well)


def _litter(name: str) -> bool:
    return name.startswith("__MACOSX/") or name.rsplit("/", 1)[-1] in (".DS_Store", "Thumbs.db", "desktop.ini")


# ── the other programs ───────────────────────────────────────────────────────
def tool() -> tuple[str, str] | None:
    """("7z" | "unrar" | "tar", its path) of a program on this computer that opens what Python does not."""
    homes = [Path(os.environ[k]) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432") if os.environ.get(k)]
    for kind, names, places in (("7z", ("7z", "7zz"), [h / "7-Zip" / "7z.exe" for h in homes]), ("unrar", ("unrar",), [h / "WinRAR" / "UnRAR.exe" for h in homes]),
                                ("tar", ("bsdtar",), [Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "tar.exe"] if os.name == "nt" else [])):
        found = next((w for n in names if (w := shutil.which(n))), None) or next((str(p) for p in places if p.is_file()), None)
        if found:
            return kind, found
    return None


STILL = 120.0                      # nothing written for this long: a damaged archive some programs turn over for ever


def _weight(folder: Path) -> tuple[int, int]:
    n = size = 0
    for here, _dirs, names in os.walk(folder):
        for name in names:
            try:
                size += os.lstat(os.path.join(here, name)).st_size
                n += 1
            except OSError as exc:
                _swallowed(exc)
    return n, size


def _ask(args: list, timeout: float = 1800, growing: Path | None = None) -> str:
    """What the program said. It is ended when it takes too long, or when the folder it unpacks into stops growing."""
    from core.media import _end
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=out, stderr=err, **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
        begun = moved = looked = time.monotonic()
        last, every = None, min(5.0, STILL / 4)
        try:
            while True:
                try:
                    p.wait(.5)
                    break
                except subprocess.TimeoutExpired:
                    now = time.monotonic()
                if now - begun > timeout:
                    raise ArchiveError("açması çok uzun sürdü; vazgeçtim. Arşiv bozuk olabilir" if timeout < 1800 else "açması yarım saati geçti; vazgeçtim")
                if growing is not None and now - looked >= every:
                    looked, seen = now, _weight(growing)
                    every = max(every, 10 * (time.monotonic() - now))              # a folder of many files is not weighed all the time
                    if seen != last:
                        last, moved = seen, now
                    elif now - moved >= STILL:
                        raise ArchiveError("açarken takılıp kaldı; arşiv bozuk ya da yarım inmiş")
        finally:
            if p.poll() is None:
                _end(p)
                try:
                    p.wait(10)                                          # its files are free again once it is really gone
                except subprocess.TimeoutExpired as exc:
                    _swallowed(exc)
        said_out, said_err = (f.seek(0) or f.read() for f in (out, err))
    said = _letters(said_out) + "\n" + _letters(said_err)
    if p.returncode not in (0,) or re.search(r"(?i)wrong password|incorrect password|encrypted", said_err.decode("utf-8", "replace")):
        if re.search(r"(?i)password|passphrase|encrypted", said):
            raise NeedsPassword(any(str(a).startswith("-p") and len(str(a)) > 2 and str(a) != "-p-" for a in args))
        raise ArchiveError("arşiv bozuk, yarım inmiş ya da bu bilgisayardaki programın bilmediği türden")
    return said


def _by_tool(path: Path) -> tuple[str, str]:
    got = tool()
    if got is None or got[0] == "unrar" and path.suffix.lower() != ".rar":
        raise ArchiveError(f"{path.suffix} arşivi için 7-Zip gerekiyor. Kurmak için: winget install --id 7zip.7zip -e")
    return got


def _listed(path: Path, password: str) -> list[Entry]:
    kind, exe = _by_tool(path)
    out: list[Entry] = []
    if kind == "7z":
        said = _ask([exe, "l", "-slt", "-ba", "-sccUTF-8", f"-p{password}", "--", str(path)], 120)
        for block in re.split(r"\r?\n(?=Path = )", said):
            f = dict(m.groups() for m in re.finditer(r"(?m)^(Path|Size|Folder|Attributes|Encrypted) = ?(.*?)\r?$", block))
            if f.get("Path"):
                size = f.get("Size", "")
                out.append(Entry(f["Path"].replace("\\", "/"), int(size) if size.isdigit() else 0, f.get("Folder") == "+" or f.get("Attributes", "").startswith("D"), f.get("Encrypted") == "+"))
    elif kind == "unrar":
        said = _ask([exe, "lt", "-scf", f"-p{password or '-'}", "--", str(path)], 120)
        for block in re.split(r"\r?\n\s*\r?\n", said):
            f = dict(m.groups() for m in re.finditer(r"(?m)^\s*(Name|Type|Size|Flags): (.*?)\r?$", block))
            if f.get("Name") and f.get("Type"):
                out.append(Entry(f["Name"].replace("\\", "/"), int(f["Size"]) if f.get("Size", "").isdigit() else 0, f["Type"] == "Directory", "encrypted" in f.get("Flags", "")))
    else:
        said = _ask([exe, "-tvf", str(path)], 120)
        for line in said.splitlines():
            m = re.match(r"([-dlhbcps])\S{9}\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\S+\s+\S+\s+(.+)", line)
            if m:
                out.append(Entry(re.sub(r" (?:->|link to) .*$", "", m[3]) if m[1] in "lh" else m[3], int(m[2]), m[1] == "d", False))
    if len(out) > MOST_FILES:
        raise ArchiveError(f"içinde {len(out)} dosya var; olağan bir arşiv değil")
    return out


def _unpacked(path: Path, folder: Path, password: str) -> None:
    kind, exe = _by_tool(path)
    if kind == "7z":
        _ask([exe, "x", "-y", "-snl-", "-sccUTF-8", f"-p{password}", f"-o{folder}", "--", str(path)], growing=folder)
    elif kind == "unrar":
        _ask([exe, "x", "-y", "-ol-", f"-p{password or '-'}", "--", str(path), str(folder) + os.sep], growing=folder)
    else:
        _ask([exe, "-xf", str(path), "-C", str(folder)], growing=folder)


# ── the two questions ────────────────────────────────────────────────────────
_SINGLE = {b"\x1f\x8b": gzip.open, b"BZ": bz2.open, b"\xfd7": lzma.open}


def _kind(path: Path) -> str:
    """zip, tar, single (one packed file) or other, by what is in it."""
    if zipfile.is_zipfile(path):
        return "zip"
    with open(path, "rb") as f:
        head = f.read(300)
    if head[:6] in (b"7z\xbc\xaf\x27\x1c",) or head[:4] == b"Rar!":
        return "other"
    try:
        with tarfile.open(path) as t:
            if t.next() is not None or head[:2] not in _SINGLE:        # a packed file of zeros looks like an empty tar
                return "tar"
    except tarfile.TarError:
        pass  # no tar: what else it may be is asked below
    except Exception as exc:                                           # damaged so that the question itself fails
        _swallowed(exc)
    if head[:2] in _SINGLE:
        return "single"
    if head[:2] == b"PK":
        raise ArchiveError("arşivin sonu yok; inmesi yarım kalmış. Yeniden indirip dene")
    return "other"


def _plain_errors(work):
    import functools

    @functools.wraps(work)
    def told(path, *args, **kwargs):
        try:
            return work(Path(path), *args, **kwargs)
        except (ArchiveError, FileNotFoundError, PermissionError):
            raise
        except OSError as exc:
            _swallowed(exc)
            raise ArchiveError("diskte yer kalmadı" if exc.errno == 28 else "arşiv bozuk ya da yarım inmiş") from None
        except Exception as exc:
            _swallowed(exc)
            raise ArchiveError("arşiv bozuk ya da yarım inmiş") from None
    return told


@_plain_errors
def entries(path, password: str = "") -> list[Entry]:
    kind = _kind(path)
    if kind == "zip":
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            return [Entry(n, i.file_size, i.is_dir() or n.endswith("/"), bool(i.flag_bits & 1)) for n, i in zip(_names(infos), infos)]
    if kind == "tar":
        with tarfile.open(path) as t:
            return [Entry(_tar_name(m.name), m.size, m.isdir(), False) for m in t.getmembers()]
    if kind == "single":
        return [Entry(_single_name(path), 0, False, False)]
    return _listed(path, password)


def _tar_name(name: str) -> str:
    if any(0xDC80 <= ord(c) <= 0xDCFF for c in name):                  # bytes that are no UTF-8
        raw = name.encode("utf-8", "surrogateescape")
        name = max((raw.decode(c, "replace") for c in ("cp1254", "cp857")), key=_reads_well)
    return name


def _single_name(path: Path) -> str:
    return _place(path.stem) or "dosya"


@_plain_errors
def unpack(path, folder, password: str = "") -> int:
    """All of it, or nothing: into a folder beside the last one first, which gets its name when the work is done."""
    folder = Path(folder)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ArchiveError(f"{folder.name} klasörü dolu")
    kind = _kind(path)
    inside = entries(path, password)
    size = sum(e.size for e in inside)
    folder.parent.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder.parent).free
    if size > free * 0.9 or size > MOST_BYTES or len(inside) > MOST_FILES:
        raise ArchiveError(f"açılınca {size / 1024 ** 3:.1f} GB ve {len(inside)} dosya oluyor; yer yok ya da olağan bir arşiv değil (not enough room)")
    if any(e.locked for e in inside) and not password:
        raise NeedsPassword()
    for e in inside:
        _place(e.name)                                                 # refuses before anything is written
    work = Path(tempfile.mkdtemp(prefix=".friday-ac-", dir=folder.parent))
    try:
        n = {"zip": _zip, "tar": _tar, "single": _one}.get(kind, _others)(path, work, password, min(int(free * 0.9), MOST_BYTES))
        if folder.exists():
            folder.rmdir()
        for k in range(20):                                            # a virus scanner may hold a new file for a moment
            try:
                work.replace(folder)
                break
            except PermissionError:
                if k == 19:
                    raise
                time.sleep(0.25)
        return n
    finally:
        shutil.rmtree(work, ignore_errors=True)


class _Room:
    """Counts what is really written: an archive may lie about its sizes."""

    def __init__(self, most: int):
        self.left = most

    def copy(self, src, dst) -> None:
        while block := src.read(_BLOCK):
            self.left -= len(block)
            if self.left < 0:
                raise ArchiveError("açılınca söylediğinden çok daha büyük çıkıyor; durdurdum")
            dst.write(block)


def _free(work: Path, name: str, taken: set) -> Path:
    """A place nothing in this archive has yet; Windows takes "Plan.txt" and "plan.txt" for one file."""
    base, n = name, 2
    while name.casefold() in taken:
        head, dot, tail = base.rpartition(".")
        name = f"{head} ({n}).{tail}" if dot and "/" not in tail else f"{base} ({n})"
        n += 1
    taken.add(name.casefold())
    out = work / name
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _zip(path: Path, work: Path, password: str, most: int) -> int:
    room, taken, n = _Room(most), set(), 0
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        if any(i.compress_type == 99 for i in infos) or any(i.compress_type not in (0, 8, 12, 14) for i in infos):
            return _others(path, work, password, most)                 # the newer lock, or a way of packing Python does not know
        for name, i in zip(_names(infos), infos):
            place = _place(name)
            if not place or _litter(name):
                continue
            if i.is_dir() or name.endswith("/"):
                (work / place).mkdir(parents=True, exist_ok=True)
                continue
            if i.create_system == 3 and i.external_attr >> 28 == 0xA:  # a link: here it would only be a file with a path in it
                continue
            out = _free(work, place, taken)
            try:
                with z.open(i, pwd=password.encode("utf-8") if i.flag_bits & 1 else None) as src, open(out, "wb") as dst:
                    room.copy(src, dst)
            except RuntimeError as exc:
                if "password" in str(exc).lower():
                    raise NeedsPassword(bool(password)) from None
                raise
            try:
                when = time.mktime((*i.date_time, 0, 0, -1))
                os.utime(out, (when, when))
            except (OverflowError, ValueError, OSError) as exc:
                _swallowed(exc)
            n += 1
    return n


def _tar(path: Path, work: Path, _password: str, most: int) -> int:
    room, taken, n = _Room(most), set(), 0
    with tarfile.open(path) as t:
        for m in t:
            place = _place(_tar_name(m.name))                          # refuses what leads out
            if not place or _litter(m.name):
                continue
            if m.isdir():
                (work / place).mkdir(parents=True, exist_ok=True)
            elif m.isfile() or m.islnk():
                src = t.extractfile(m)
                if src is None:
                    continue
                out = _free(work, place, taken)
                with src, open(out, "wb") as dst:
                    room.copy(src, dst)
                try:
                    os.utime(out, (m.mtime, m.mtime))
                except (OverflowError, ValueError, OSError) as exc:
                    _swallowed(exc)
                n += 1
    return n


def _one(path: Path, work: Path, _password: str, most: int) -> int:
    with open(path, "rb") as f:
        head = f.read(2)
    with _SINGLE[head](path, "rb") as src, open(work / _single_name(path), "wb") as dst:
        _Room(most).copy(src, dst)
    return 1


def _others(path: Path, work: Path, password: str, most: int) -> int:
    _unpacked(path, work, password)
    n, size, root = 0, 0, work.resolve()
    for here, dirs, names in os.walk(work):
        for name in [*names, *[d for d in dirs if (Path(here) / d).is_symlink()]]:
            p = Path(here) / name
            if p.is_symlink():
                p.unlink()
                continue
            if not p.resolve().is_relative_to(root):
                raise ArchiveError("içinde klasörün dışına çıkmaya çalışan bir dosya var; güvenli olmadığı için açmadım")
            n, size = n + 1, size + p.stat().st_size
    if size > most:
        raise ArchiveError("açılınca söylediğinden çok daha büyük çıkıyor; sildim")
    if not n and any(not e.folder and e.size for e in _listed(path, password)):
        raise NeedsPassword(bool(password))
    return n
