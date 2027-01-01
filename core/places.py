"""Where the user's own folders really are, and which folder or file a spoken name means.

On Windows OneDrive often moves Desktop and Documents ("OneDrive\\Masaüstü"); the old "C:\\Users\\x\\Desktop" then stands
empty, and looking there finds nothing. And people say "masaüstü", "indirilenler", "villa projesi klasörü", "kat planı":
one reading of these for every tool.
"""
from __future__ import annotations

import os
import platform
import re
import time
from functools import lru_cache
from pathlib import Path

from core import turkish

# kind: (English name on disk, Windows' own id, XDG name, what people call it)
_KINDS = {
    "desktop": ("Desktop", "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "XDG_DESKTOP_DIR", ("desktop", "masaustu", "masa ustu")),
    "documents": ("Documents", "FDD39AD0-238F-46AF-ADB4-6C85480369C7", "XDG_DOCUMENTS_DIR", ("documents", "belgeler", "belgelerim", "dokumanlar", "my documents")),
    "downloads": ("Downloads", "374DE290-123F-4565-9164-39C4925E467B", "XDG_DOWNLOAD_DIR", ("downloads", "indirilenler", "indirmeler", "indirilen dosyalar")),
    "pictures": ("Pictures", "33E28130-4E1E-4676-835A-98395C3BC3BB", "XDG_PICTURES_DIR", ("pictures", "resimler", "resimlerim", "fotograflar", "gorseller")),
    "music": ("Music", "4BD8D571-6D19-48D3-BE97-422220080E43", "XDG_MUSIC_DIR", ("music", "muzik", "muzikler", "muziklerim")),
    "videos": ("Videos", "18989B1D-99B5-455B-841C-AB7C74E4DDFC", "XDG_VIDEOS_DIR", ("videos", "videolar", "videolarim")),
}
_PROFILE = "5E6C858F-0E22-4760-9AFE-EA3317B67173"
_NOT_THE_USERS = {"node_modules", "appdata", "__pycache__", "$recycle.bin", "windows", "programdata", "site-packages", "venv"}


@lru_cache(maxsize=16)
def _windows(folder_id: str) -> str:
    """Windows' own answer (it follows OneDrive and a move to another disk); "" when it gives none."""
    if platform.system() != "Windows":
        return ""
    try:
        import ctypes
        import uuid
        raw = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(folder_id).bytes_le)
        out = ctypes.c_wchar_p()
        ask = ctypes.windll.shell32.SHGetKnownFolderPath
        ask.argtypes, ask.restype = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)], ctypes.c_long
        got = str(out.value or "") if ask(ctypes.byref(raw), 0, None, ctypes.byref(out)) == 0 else ""
        ctypes.windll.ole32.CoTaskMemFree(out)
        return got
    except (AttributeError, OSError, ValueError, TypeError):
        return ""


def known(kind: str) -> Path:
    """The real Desktop, Documents, Downloads, Pictures, Music or Videos folder."""
    name, folder_id, xdg, _said = _KINDS[kind]
    home, system = Path.home(), platform.system()
    if system == "Windows" and _same(_windows(_PROFILE), home):           # another home (a trial's own folder) has its own Desktop
        got = _windows(folder_id)
        if got and Path(got).is_dir():
            return Path(got)
    if system == "Linux":
        got = os.environ.get(xdg, "")
        if got and Path(got).is_dir():
            return Path(got)
    if not (home / name).is_dir() and system == "Windows":
        for other in (home / "OneDrive" / name,):
            if other.is_dir():
                return other
    return home / name


def all_known() -> list[Path]:
    return [known(kind) for kind in _KINDS]


def _same(a, b) -> bool:
    try:
        return bool(a) and Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def kind_of(text: str) -> str:
    """"masaüstü" → desktop, "indirilenler klasörü" → downloads, "home" → home; "" for any other word."""
    said = turkish.fold(text).strip(" .\"'")
    for tail in (" klasoru", " klasorum", " klasorunde", " klasorune", " klasorundeki", " folder"):
        said = said.removesuffix(tail)
    if said in ("home", "ev", "kullanici", "kullanici klasoru", "~"):
        return "home"
    return next((kind for kind, (_n, _i, _x, words) in _KINDS.items() if said in words or any(turkish.alike(said, w) for w in words)), "")


def shortcut(text: str) -> Path | None:
    kind = kind_of(text)
    return Path.home() if kind == "home" else known(kind) if kind else None


def path(text: str) -> Path:
    """A path the way it was given: absolute, "masaüstü/teslim/plan.pdf", or a shortcut."""
    raw = str(text or "").replace("\x00", "").strip().strip("\"'")
    whole = shortcut(raw)
    if whole:
        return whole
    head, sep, rest = raw.replace("\\", "/").partition("/")
    base = shortcut(head) if sep and head else None
    if base:
        return base / rest.strip("/") if rest.strip("/") else base
    return Path(raw).expanduser()


def _bases() -> list[Path]:
    out = []
    for kind in ("documents", "desktop", "downloads", "pictures"):
        p = known(kind)
        if p.is_dir() and p not in out:
            out.append(p)
    return out + ([ours()] if ours().is_dir() and ours().parent not in out else [])


def _tree(bases, depth: int, seconds: float):
    """(folder, its folders, its files), nearest first, until the time is up."""
    ends = time.monotonic() + seconds
    level = [Path(b) for b in bases]
    for _ in range(depth + 1):
        below = []
        for folder in level:
            if time.monotonic() > ends:
                return
            try:
                with os.scandir(folder) as it:
                    rows = [(e.name, e.is_dir(follow_symlinks=False)) for e in it if not e.is_junction()]
            except OSError:
                continue
            dirs = sorted(n for n, d in rows if d and n.lower() not in _NOT_THE_USERS and not n.startswith((".", "$")))
            yield folder, dirs, sorted(n for n, d in rows if not d)
            below += [folder / d for d in dirs]
        level = below


def folder(name: str, depth: int = 3, seconds: float = 4.0) -> tuple[Path | None, list[Path]]:
    """(the folder meant, []) or (None, the ones it could be). "villa projesi" is found inside Documents, Desktop, Downloads."""
    p = path(name)
    if p.is_absolute():
        return (p, []) if p.is_dir() else (None, [])
    said = turkish.fold(name)
    for tail in (" klasoru", " klasorunde", " klasorune", " klasor", " folder"):
        said = said.removesuffix(tail)
    if not said or said == "." or "/" in said or "\\" in said:
        hit = next((b / p for b in (*_bases(), Path.home()) if str(p) not in (".", "") and (b / p).is_dir()), None)
        return hit, []
    exact, near = [], []
    for at, dirs, _files in _tree(_bases(), depth, seconds):
        for d in dirs:
            if turkish.fold(d) == said:
                exact.append(at / d)
            elif turkish.find(said, [d]):
                near.append(at / d)
        if exact:
            break
    pool = exact or near
    if len(pool) == 1:
        return pool[0], []
    return (None, pool[:6])


_NO_NAME = {"dosya", "belge", "evrak", "olan", "bir", "su", "bu", "o", "benim", "bizim", "adli", "isimli", "icindeki", "klasoru", "klasorundeki", "klasorundaki", "ve", "ile"}
_ORDER = {"birinci": "1", "ikinci": "2", "ucuncu": "3", "dorduncu": "4", "besinci": "5", "altinci": "6"}


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\s_\-.,()\[\]]+", turkish.fold(text)) if t]


def _asked(name: str) -> tuple[list[str], bool]:
    """(the words that name it without their endings, was the newest one meant?): "villa projesindeki planın son hali" → villa, projesi, plani + newest."""
    t = re.sub(r"['’][^\W\d]+", "", turkish.fold(name))
    newest = bool(re.search(r"\b(?:en son|son hali\w*|en (?:yeni|guncel)\w*(?: hal\w*| surum\w*)?|son indir\w*|son kaydet\w*)\b", t))
    t = re.sub(r"\b(?:en son|son hali\w*|en (?:yeni|guncel)\w*(?: hal\w*| surum\w*)?|(?:son )?(?:indir|kaydet)dig\w*)\b", " ", t)
    words = [_ORDER.get(w, w) for w in (re.sub(r"(?<=\w{3})n?d[ae]ki$", "", w) for w in _tokens(t))]
    return [w for w in words if w not in _NO_NAME and not any(turkish.alike(w, x) for x in ("dosya", "belge", "klasor"))], newest


def file(name: str, where: Path | None = None, depth: int = 4, seconds: float = 5.0) -> tuple[Path | None, list[Path]]:
    """(the file meant, []) or (None, the ones it could be). The ending may be left out; every said word must be in the name
    or in the folders it stands in."""
    p = path(name)
    if p.is_absolute():
        if p.is_file():
            return p, []
        where, name = where or (p.parent if p.parent.is_dir() else None), p.name
        depth = 0 if where == p.parent else depth
    said = turkish.fold(name)
    words = said.replace("_", " ").replace("-", " ").split()
    if not words:
        return None, []
    exact, stem, near = [], [], []
    for at, _dirs, files in _tree([where] if where else _bases(), depth, seconds):
        for f in files:
            low = turkish.fold(f)
            if low == said:
                exact.append(at / f)
            elif turkish.fold(Path(f).stem) == said:
                stem.append(at / f)
            elif all(w in low.replace("_", " ").replace("-", " ") for w in words):
                near.append(at / f)
        if exact:
            break
    pool = exact or stem or near
    if not pool:                                          # with its endings, or with the folder it stands in: "villa projesindeki kesiti"
        bases, (words, newest) = [where] if where else _bases(), _asked(name)
        fits = lambda ws, ts: bool(ws) and all(any(turkish.alike(w, t) for t in ts) for w in ws)                       # noqa: E731
        for at, _dirs, files in _tree(bases, depth, seconds) if words else ():
            above = _tokens(" ".join(next((at.relative_to(b).parts for b in bases if at.is_relative_to(b)), ())))
            pool += [at / f for f in files if fits(words, _tokens(f) + above) and any(turkish.alike(w, t) for w in words for t in _tokens(f))]
        if newest and pool:
            pool = [max(pool, key=lambda q: q.stat().st_mtime if q.exists() else 0)]
    if len(pool) > 1:                                     # "kat planı pdf" is "Kat Planı.pdf", not "kat planı v2.pdf"
        whole = [p for p in pool if sorted(_tokens(p.name)) == sorted(_tokens(name))]
        pool = whole if len(whole) == 1 else pool
    if len(pool) == 1:
        return pool[0], []
    return None, sorted(pool, key=lambda q: -q.stat().st_mtime if q.exists() else 0)[:6]


def ours() -> Path:
    """The folder FRIDAY's own results go into: ~/FRIDAY, or the older one in Documents while it could not be moved (core/one_home.py)."""
    from core.identity import linked, works_home
    cloud = known("documents") / "FRIDAY"                        # OneDrive has moved Documents: results made there stay there
    return cloud if cloud.is_dir() and not linked(cloud) else works_home()


def read_text(p: Path) -> str:
    """A text file's words, also when an older Turkish program wrote it (Windows-1254): letters are not dropped."""
    raw = Path(p).read_bytes()
    kind = encoding_of(raw)
    return raw.decode("utf-8-sig" if kind == "utf-8" else kind, errors="replace")


def encoding_of(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1254"


def add_text(p: Path, content: str) -> None:
    """Words on their own new line at the end of a text file, in the file's own encoding; two encodings in one file
    are unreadable. A letter the old encoding does not have turns the whole file into UTF-8."""
    from core.statefile import put_text
    raw = Path(p).read_bytes()
    kind, text = encoding_of(raw), read_text(p)
    if text and not text.endswith("\n") and content[:1].strip():                        # a space in front: the last line goes on
        content = "\n" + content
    if "\r\n" in text:
        content = content.replace("\r\n", "\n").replace("\n", "\r\n")
    try:
        content.encode(kind)
    except UnicodeEncodeError:
        kind = "utf-8"
    put_text(p, text + content, encoding="utf-8-sig" if raw[:3] == b"\xef\xbb\xbf" else kind, newline="\n")
