import os
import time
import unicodedata
import shutil
import platform
from pathlib import Path
from datetime import datetime

try:
    import send2trash
    _SEND2TRASH = True
except ImportError:
    _SEND2TRASH = False

from core import places, turkish
from core.statefile import put_text
from core.undo import Snapshot, push_moves, push_trash, push_undo

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"

def _undo_create(target: Path):
    """Reverse of a create: remove what we made — and only if we still made it.

    Deliberately refuses to touch a directory that has since been filled: the
    undo for 'create a folder' is not 'delete whatever ended up in it'."""
    def _fn():
        if not target.exists():
            return f"'{target.name}' is already gone."
        if target.is_dir():
            if any(target.iterdir()):
                return (f"'{target.name}' is not empty any more — "
                        f"leaving it alone rather than deleting your files.")
            target.rmdir()
        else:
            target.unlink()
        return f"Removed '{target.name}'."
    return _fn


_SAFE_ROOTS: list[Path] = [
    Path.home(),
]

def _is_safe_path(target: Path) -> bool:
    """Is the given path inside _SAFE_ROOTS? If not, reject the operation."""
    try:
        resolved = target.resolve()
        return any(
            resolved == root.resolve() or resolved.is_relative_to(root.resolve())
            for root in (_SAFE_ROOTS if _SAFE_ROOTS != [Path.home()] else [*_SAFE_ROOTS, *places.all_known()])      # Documents may stand on D:
        )
    except Exception:
        return False

def _get_desktop() -> Path:
    return places.known("desktop")

def _get_downloads() -> Path:
    return places.known("downloads")

def _get_documents() -> Path:
    """Where FRIDAY's own results go too: the Documents folder already holding "FRIDAY", else the real one (OneDrive moves it)."""
    return places.ours().parent

def _get_pictures() -> Path:
    return places.known("pictures")

def _get_music() -> Path:
    return places.known("music")

def _get_videos() -> Path:
    return places.known("videos")


def _shortcut(text: str) -> Path | None:
    kind = places.kind_of(text)
    if kind == "documents":
        return places.known("documents") if places.known("documents").is_dir() else _get_documents()
    make = {"desktop": _get_desktop, "downloads": _get_downloads, "pictures": _get_pictures, "music": _get_music, "videos": _get_videos, "home": Path.home}.get(kind)
    return make() if make else None


def _resolve_path(raw: str) -> Path:
    """"masaüstü", "indirilenler/teslim", an absolute path, or a folder's own name ("Villa Projesi") inside the user's folders."""
    raw = str(raw or "").replace("\x00", "").strip().strip('"').strip("'")
    whole = _shortcut(raw)
    if whole:
        return whole
    # "desktop/notes/a.md": a shortcut followed by a sub-path. Without this the whole string would be read against the
    # program's own folder: an "Access denied", or worse a silent write into a stray "desktop" folder there.
    head, sep, rest = raw.replace("\\", "/").partition("/")
    base = _shortcut(head) if sep and head else None
    if base:
        return base / rest.strip("/") if rest.strip("/") else base
    p = Path(raw).expanduser()
    if raw and not p.is_absolute():
        hit, _more = places.folder(raw)
        if hit:
            return hit
    return p


def _target(path: str, name: str, sure: bool = False) -> tuple[Path | None, str]:
    """(the existing file or folder meant, "") or (None, what to say). The ending may be left out ("not" → not.txt).
    sure: it will be moved, renamed or deleted, so a name that is only similar is asked about, not used."""
    name = str(name or "").strip().strip('"')
    base = _resolve_path(path)
    exact = (base / name) if name else base
    if not _is_safe_path(exact) and (exact.is_absolute() and (name or Path(str(path)).is_absolute() or base.is_absolute())):
        return None, f"Access denied: {exact}"
    if exact.exists():
        return exact, ""
    where = base if name and base.is_dir() else None
    want = name or str(path)
    hit, more = places.file(want, where)
    if hit is None and not more and where:                       # not in that folder: perhaps in another one of theirs
        hit, more = places.file(want)
    if hit is None and not more and not Path(want).suffix:
        hit, more = places.folder(want)
    found = [h for h in ([hit] if hit else more) if _is_safe_path(h)]
    if len(found) == 1 and (not sure or turkish.fold(found[0].stem) == turkish.fold(Path(want).stem) and found[0].parent == (where or found[0].parent)):
        return found[0], ""
    if found:
        return None, "Not found under that exact name. Ask which one is meant: " + "; ".join(f"{h.name} — {h.parent}" for h in found)
    return None, f"File not found: {Path(want).name}"


def _taken(dst: Path) -> str:
    return (f"status=failed '{dst.name}' already exists in {dst.parent.name}/, so nothing was moved or copied: it would have been overwritten. "
            "Ask whether to give the new one another name.")


def _format_size(b: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} TB"

def _safe_trash(target: Path) -> str:

    if not _SEND2TRASH:
        return (
            "send2trash is not installed. "
            "Run: pip install send2trash — "
            "Permanent deletion is disabled for safety."
        )
    send2trash.send2trash(str(target))
    return f"Moved to Trash: {target.name}"


def list_files(path: str = "desktop", show_hidden: bool = False) -> str:
    try:
        target = _resolve_path(path)
        if not _is_safe_path(target):
            return f"Access denied: {target}"
        if not target.exists():
            hit, more = places.folder(path)
            if hit is None:
                return (f"Path not found: {path}. " + ("Which one: " + "; ".join(str(m) for m in more) if more else "Ask where it is.")).strip()
            target = hit
        if not target.is_dir():
            return f"Not a directory: {target}"

        items = []
        for item in sorted(target.iterdir()):
            if not show_hidden and item.name.startswith("."):
                continue
            if item.is_dir():
                items.append(f"📁 {item.name}/")
            else:
                try:
                    size = _format_size(item.stat().st_size)
                except OSError:
                    size = "?"
                items.append(f"📄 {item.name} ({size})")
        if len(items) > 150:
            items = items[:150] + [f"… and {len(items) - 150} more"]

        if not items:
            return f"Directory is empty: {target.name}/"

        return f"Contents of {target.name}/ ({len(items)} items):\n" + "\n".join(items)

    except PermissionError:
        return f"Permission denied: {path}"
    except Exception as e:
        return f"Error listing files: {e}"


def create_file(path: str, name: str = "", content: str = "") -> str:
    try:
        base   = _resolve_path(path)
        target = (base / name) if name else base
        if not name and target.is_dir():
            return "status=failed No file name was given: ask what the file should be called."
        if not _is_safe_path(target):
            return f"Access denied: {target}"
        target.parent.mkdir(parents=True, exist_ok=True)
        snap = Snapshot([target])
        try:
            put_text(target, content)           # whole or not at all: a full disk must not cost the old text
        except Exception:
            snap.discard()
            raise
        snap.commit(f"created {target.name}")
        return f"File created: {target.name}"
    except Exception as e:
        return f"Could not create file: {e}"


def create_folder(path: str, name: str = "") -> str:
    try:
        base   = _resolve_path(path)
        target = (base / name) if name else base
        if not _is_safe_path(target):
            return f"Access denied: {target}"
        already = target.is_dir()
        if target.exists():
            return f"Folder already exists: {target.name}" if already else f"Could not create folder: a file called {target.name} is already there. Ask for another name."
        target.mkdir(parents=True, exist_ok=True)
        # Only offer to undo a folder we actually made. "mkdir -p" on something
        # that was already there is not a change, and undoing it would delete a
        # directory the user has had for years.
        if not already:
            push_undo(f"created folder {target.name}", _undo_create(target))
        return f"Folder created: {target.name}"
    except Exception as e:
        return f"Could not create folder: {e}"


def delete_file(path: str, name: str = "") -> str:
    try:
        target, why = _target(path, name, sure=True)
        if target is None:
            return why.replace("File not found", "Not found")

        # Safe-directory check — protect critical user folders
        protected = {
            _get_desktop(), _get_downloads(), _get_documents(),
            _get_pictures(), _get_music(), _get_videos(), Path.home()
        }
        if target.resolve() in {p.resolve() for p in protected}:
            return f"Protected directory, cannot delete: {target.name}"

        from core import confirm
        target = target.absolute()
        original = target.resolve(strict=True)
        identity = target.lstat()

        def trash_confirmed_target():
            if (not _is_safe_path(target) or target.resolve(strict=True) != original
                    or not os.path.samestat(identity, target.lstat())):
                return "failed — Onay beklenirken hedef değişti."
            result = _safe_trash(target)
            if result.startswith("Moved to Trash") and not os.path.lexists(target):
                push_trash(f"deleted {target.name}", [target])
                return f"done — {result}"
            return f"unverified — {result}"

        return confirm.request("delete-file", "Geri dönüşüm kutusuna taşı",
                               str(target), trash_confirmed_target)

    except PermissionError:
        return f"Permission denied: {path}"
    except Exception as e:
        return f"Could not delete: {e}"


def move_file(path: str, name: str = "", destination: str = "") -> str:
    try:
        src, why = _target(path, name, sure=True)
        dst    = _resolve_path(destination) if destination else None

        if src is None:
            return why.replace("File not found", "Source not found")
        if dst is None:
            return "No destination specified."
        if not _is_safe_path(src):
            return f"Access denied (source): {src}"
        if not _is_safe_path(dst):
            return f"Access denied (destination): {dst}"

        if dst.is_dir():
            dst = dst / src.name
        elif not dst.suffix and src.is_file() and not dst.exists() and not Path(str(destination)).is_absolute() and not places.kind_of(str(destination).replace("\\", "/").partition("/")[0]):
            return f"Destination folder not found: {destination}. Ask where it is, or whether to make it."
        if dst.exists() and not (src.exists() and dst.samefile(src)):
            return _taken(dst)

        dst.parent.mkdir(parents=True, exist_ok=True)
        origin = src.resolve()
        shutil.move(str(src), str(dst))
        push_moves(f"moved {origin.name} to {dst.parent.name}/", [(origin, dst.resolve())])
        return f"Moved: {src.name} → {dst.parent.name}/"

    except Exception as e:
        return f"Could not move: {e}"


def copy_file(path: str, name: str = "", destination: str = "") -> str:
    try:
        src, why = _target(path, name)
        dst  = _resolve_path(destination) if destination else None

        if src is None:
            return why.replace("File not found", "Source not found")
        if dst is None:
            return "No destination specified."
        if not _is_safe_path(src):
            return f"Access denied (source): {src}"
        if not _is_safe_path(dst):
            return f"Access denied (destination): {dst}"

        if dst.is_dir():
            dst = dst / src.name
        elif not dst.suffix and src.is_file() and not dst.exists() and not Path(str(destination)).is_absolute() and not places.kind_of(str(destination).replace("\\", "/").partition("/")[0]):
            return f"Destination folder not found: {destination}. Ask where it is, or whether to make it."
        if dst.exists() and not (src.exists() and dst.samefile(src)):
            return _taken(dst)

        dst.parent.mkdir(parents=True, exist_ok=True)

        if src.is_dir():
            shutil.copytree(str(src), str(dst))
        else:
            shutil.copy2(str(src), str(dst))

        # The undo for a copy is deleting the copy — never the original.
        _copy = dst.resolve()
        def _undo_copy():
            if not _copy.exists():
                return f"The copy '{_copy.name}' is already gone."
            if _copy.is_dir():
                shutil.rmtree(_copy)
            else:
                _copy.unlink()
            return f"Removed the copy in {_copy.parent.name}/."
        push_undo(f"copied {src.name} to {dst.parent.name}/", _undo_copy)

        return f"Copied: {src.name} → {dst.parent.name}/"

    except Exception as e:
        return f"Could not copy: {e}"


def rename_file(path: str, name: str = "", new_name: str = "") -> str:
    try:
        target, why = _target(path, name, sure=True)
        if target is None:
            return why.replace("File not found", "Not found")
        if not new_name:
            return "No new name provided."
        new_name = str(new_name).strip()
        if any(c in new_name for c in '/\\:*?"<>|') or new_name in (".", ".."):
            return "status=failed A file name cannot hold / \\ : * ? \" < > | — ask for another name."
        if target.is_file() and target.suffix and not new_name.lower().endswith(target.suffix.lower()) and Path(new_name).suffix.lower() not in _KNOWN_ENDINGS:
            new_name += target.suffix                    # "adını notlarım yap": it stays a .txt, or nothing opens it any more

        new_path = target.parent / new_name
        if new_path.exists() and not new_path.samefile(target):
            return f"A file named '{new_name}' already exists here."

        old_path = target.resolve()
        target.rename(new_path)
        push_moves(f"renamed {old_path.name} to {new_name}", [(old_path, new_path.resolve())])
        return f"Renamed: {target.name} → {new_name}"

    except Exception as e:
        return f"Could not rename: {e}"


_KNOWN_ENDINGS = frozenset((".txt .md .csv .json .xml .html .htm .css .js .py .pdf .doc .docx .rtf .odt .xls .xlsx .ppt .pptx .jpg .jpeg .png .gif .bmp .webp .tif .tiff .svg .heic .mp3 .wav .m4a "
                             ".ogg .flac .mp4 .mov .avi .mkv .webm .zip .rar .7z .dwg .dxf .dwf .rvt .rfa .ifc .skp .3dm .3ds .max .blend .obj .fbx .stl .glb .psd .ai .indd .exe .msi .lnk").split())


def _words_of(target: Path) -> str:
    """What is written in the file: also inside a PDF, Word, Excel or PowerPoint, and in an old Turkish encoding."""
    from core import library
    if target.suffix.lower() in library.KINDS - {".txt", ".md", ".csv", ".html", ".htm"}:
        return "\n".join(text for _place, text in library.read(target))
    with target.open("rb") as f:
        head = f.read(2048)
    if b"\0" in head and head[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return f"'{target.name}' is not a text file ({target.suffix or 'no ending'}); its words cannot be read this way."
    return places.read_text(target)


def read_file(path: str, name: str = "", max_chars: int = 4000) -> str:
    try:
        target, why = _target(path, name)
        if target is None:
            return why
        if not target.is_file():
            return f"Not a file: {target.name}"
        from core.file_health import problem
        if spoilt := problem(target):
            return f"failed: {spoilt}"

        content = _words_of(target)
        if len(content) > max_chars:
            content = content[:max_chars] + f"\n\n[Truncated — {len(content)} total chars]"
        return content

    except Exception as e:
        return f"Could not read file: {e}"


_NOT_TEXT = {".docx", ".doc", ".xlsx", ".xls", ".xlsm", ".pptx", ".ppt", ".pdf", ".odt", ".ods", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".zip", ".rar", ".7z", ".mp3", ".wav",
             ".mp4", ".mov", ".dwg", ".skp", ".rvt", ".ifcx", ".blend", ".3dm", ".exe", ".dll", ".db", ".sqlite"}


def write_file(path: str, name: str = "", content: str = "",
               append: bool = False) -> str:
    try:
        base   = _resolve_path(path)
        target = (base / name) if name else base
        if not name and target.is_dir():
            return "status=failed No file name was given: ask which file to write to."
        if not _is_safe_path(target):
            return f"Access denied: {target}"
        if target.suffix.lower() in _NOT_TEXT:
            return (f"status=failed {target.name} düz yazı dosyası değil; içine yazı yazmak dosyayı bozar. Ona dokunmadım. "
                    "Word, Excel, PDF ya da sunu için onu hazırlayan aracı kullan.")
        target.parent.mkdir(parents=True, exist_ok=True)

        snap = Snapshot([target])          # the exact bytes, whatever kind of file it is
        try:
            if append and target.exists():
                places.add_text(target, content)
            else:
                put_text(target, content)
        except Exception:
            snap.discard()
            raise

        action = "Appended to" if append else "Written to"
        if not snap.skipped:
            snap.commit(f"wrote to {target.name}")
            return f"{action}: {target.name}"
        return (f"{action}: {target.name}. "
                f"(Too large to keep a copy of the old contents, so this one "
                f"cannot be undone.)")
    except Exception as e:
        return f"Could not write file: {e}"


SEARCH_S = 12.0
_NOT_THE_USERS = {"node_modules", "appdata", "__pycache__", "$recycle.bin", "windows", "programdata", "site-packages", "venv"}


def _said(text: str) -> str:
    """A name the way it is said: "İÇ MEKÂN", "iç mekan" and "ic mekan" are the same file."""
    text = unicodedata.normalize("NFKD", str(text or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i"))
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def find_files(name: str = "", extension: str = "",
               path: str = "home", max_results: int = 20) -> str:
    try:
        search_path = _resolve_path(path)
        if not _is_safe_path(search_path):
            return f"Access denied: {search_path}"
        if not search_path.exists():
            return f"Search path not found: {path}"

        found, cut = [], False
        ends = time.monotonic() + SEARCH_S            # by time, not by a count of folders: 500 folders are one office project
        want, ext = _said(name), extension.lower().lstrip(".")
        words = [_stem(w) for w in want.replace("_", " ").replace("-", " ").split()]
        for folder, dirs, names in os.walk(search_path):
            dirs[:] = [d for d in dirs if d.lower() not in _NOT_THE_USERS and not d.startswith(".")]
            above = _said(str(Path(folder).relative_to(search_path))) if words else ""
            for item in names:
                if ext and not item.lower().endswith("." + ext):
                    continue
                low = _said(item)
                # the words as they stand, then every word in the name, then "villa planı": some in the folder's name
                rank = 0 if want in low else 1 if all(w in low for w in words) else 2 if any(w in low for w in words) and all(w in low or w in above for w in words) else None
                if rank is None:
                    continue
                full = Path(folder) / item
                try:
                    st = full.stat()
                except OSError:
                    continue                          # gone or locked meanwhile: the others still count
                found.append((rank, -st.st_mtime, item, st.st_size, folder))
            if time.monotonic() > ends:
                cut = True
                break
        found.sort()
        best = [f for f in found if f[0] == found[0][0]] if words else found
        rest = f" I stopped after {SEARCH_S:.0f} s, so not everything was looked at: say this, and ask for a narrower folder." if cut else ""
        if not found:
            query = name or extension or "files"
            return f"No {query} found in {search_path.name}/" + (" so far." + rest if cut else "")
        more = f"\n({len(best) - max_results} more; the newest are shown)" if len(best) > max_results else ""
        return f"Found {len(best)} file(s):\n" + "\n".join(f"📄 {item} ({_format_size(size)}) — {folder}" for _r, _t, item, size, folder in best[:max_results]) + more + (
            ("\n" + rest.strip()) if cut else "")

    except Exception as e:
        return f"Search error: {e}"


def recent_files(when: str = "", path: str = "home", extension: str = "", count: int = 10, now: float | None = None) -> str:
    """"dün indirdiğim PDF", "son kaydettiğim dosya", "bu hafta üstünde çalıştığım çizimler": by when a file was last written."""
    from datetime import date, datetime, timedelta

    from core.turkish import day, fold
    try:
        root = _resolve_path(path)
        if not _is_safe_path(root):
            return f"Access denied: {root}"
        if not root.exists():
            return f"Path not found: {path}"
        t, today = fold(when), date.today()
        if not t or t in ("son", "en son", "last", "latest"):
            low, high = 0.0, float("inf")
        elif "hafta" in t or "week" in t or "ay" in t.split() or "month" in t:
            span = 30 if "ay" in t.split() or "month" in t else 7
            low, high = datetime.combine(today - timedelta(days=span * (2 if "gecen" in t or "last" in t else 1)), datetime.min.time()).timestamp(), float("inf")
        else:
            d = {"today": today, "yesterday": today - timedelta(days=1)}.get(t) or day(when, today, past=True)
            if d is None:
                return f"I did not understand the day \"{when}\"; ask the user which day."
            low = datetime.combine(d, datetime.min.time()).timestamp()
            high = low + 86400
        kinds = {e.strip().lower().lstrip(".") for e in str(extension or "").replace(";", ",").split(",") if e.strip()}
        rows, ends, cut = [], time.monotonic() + SEARCH_S, False
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in _NOT_THE_USERS and not d.startswith(".")]
            for item in names:
                if item.startswith((".", "~$")) or item.lower() in ("desktop.ini", "thumbs.db") or item.lower().endswith((".tmp", ".crdownload", ".part", ".lnk", ".dwl", ".dwl2", ".bak")):
                    continue
                if kinds and item.lower().rsplit(".", 1)[-1] not in kinds:
                    continue
                try:
                    st = os.stat(os.path.join(folder, item))
                except OSError:
                    continue
                # a download keeps the writer's date; when it came here is its birth on Windows
                at = max(st.st_mtime, st.st_ctime) if os.name == "nt" else st.st_mtime
                if low <= at < high:
                    rows.append((at, item, st.st_size, folder))
            if time.monotonic() > ends:
                cut = True
                break
        rows.sort(reverse=True)
        if not rows:
            return "No such file in that time." + (" I could not look everywhere in time: say so." if cut else "")
        lines = [f"📄 {item} ({_format_size(size)}), {datetime.fromtimestamp(at):%d.%m.%Y %H:%M} — {folder}" for at, item, size, folder in rows[:max(1, min(count, 50))]]
        return f"{len(rows)} file(s), newest first:\n" + "\n".join(lines) + ("\nNot every folder could be looked at in time: say so." if cut else "")
    except Exception as e:
        return f"Search error: {e}"


def _stem(word: str) -> str:
    """"planı", "kesitleri" → plan, kesit: enough of the word to find it in a name."""
    for tail in ("lerini", "larini", "leri", "lari", "sini", "nin", "nun", "ini", "unu", "ler", "lar", "si", "su", "yi", "yu", "in", "un", "i", "u"):
        if word.endswith(tail) and len(word) - len(tail) >= 4:
            return word[:-len(tail)]
    return word


def get_largest_files(path: str = "downloads", count: int = 10) -> str:
    count = min(count, 50)  # maksimum 50
    try:
        search_path = _resolve_path(path)
        if not _is_safe_path(search_path):
            return f"Access denied: {search_path}"
        if not search_path.exists():
            return f"Path not found: {path}"

        files, ends, cut = [], time.monotonic() + SEARCH_S, False
        for folder, dirs, names in os.walk(search_path):
            dirs[:] = [d for d in dirs if d.lower() not in _NOT_THE_USERS]
            for item in names:
                try:
                    files.append(((Path(folder) / item).stat().st_size, Path(folder) / item))
                except OSError:
                    continue
            if time.monotonic() > ends:
                cut = True
                break

        files.sort(reverse=True)
        top = files[:count]

        if not top:
            return "No files found."

        lines = [f"Top {len(top)} largest files in {search_path.name}/:"]
        for size, f in top:
            lines.append(f"  {_format_size(size):>10}  {f.name}  ({f.parent})")
        if cut:
            lines.append(f"(I stopped after {SEARCH_S:.0f} s: not every folder was looked at. Say so.)")

        return "\n".join(lines)

    except Exception as e:
        return f"Error: {e}"


def get_disk_usage(path: str = "home") -> str:
    try:
        target = _resolve_path(path)
        usage  = shutil.disk_usage(target)
        pct    = usage.used / usage.total * 100
        return (
            f"Disk usage ({target}):\n"
            f"  Total : {_format_size(usage.total)}\n"
            f"  Used  : {_format_size(usage.used)} ({pct:.1f}%)\n"
            f"  Free  : {_format_size(usage.free)}"
        )
    except Exception as e:
        return f"Could not get disk usage: {e}"


def organize_desktop() -> str:
    type_map = {
        "Images":    {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico", ".heic"},
        "Documents": {".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx",
                      ".ppt", ".pptx", ".csv", ".odt", ".ods", ".odp"},
        "Videos":    {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v"},
        "Music":     {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"},
        "Archives":  {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
        "Code":      {".py", ".js", ".ts", ".html", ".css", ".json", ".xml",
                      ".cpp", ".java", ".cs", ".go", ".rs", ".sh"},
    }

    desktop = _get_desktop()
    moved, skipped = [], []
    journal: list[tuple[Path, Path]] = []   # (where it was, where it went)

    try:
        for item in desktop.iterdir():
            # Leave folders, hidden files and organize-folders untouched
            if item.is_dir() or item.name.startswith("."):
                continue
            if item.name in {k for k in type_map}:
                continue

            ext        = item.suffix.lower()
            target_dir = desktop / "Others"
            for folder, exts in type_map.items():
                if ext in exts:
                    target_dir = desktop / folder
                    break

            target_dir.mkdir(exist_ok=True)
            new_path = target_dir / item.name

            if new_path.exists():
                skipped.append(item.name)
                continue

            origin = item.resolve()
            shutil.move(str(item), str(new_path))
            journal.append((origin, new_path.resolve()))
            moved.append(f"{item.name} → {target_dir.name}/")

        # One command, dozens of moves — so one undo that reverses all of them.
        # Without this, "organize my desktop" is the single least reversible
        # thing the assistant can do to a person's files, and it was completely
        # ungated.
        if journal:
            push_moves(f"organized the desktop ({len(journal)} files)", journal)

        result = f"Desktop organized: {len(moved)} files moved."
        if moved:
            preview = moved[:8]
            result += "\n" + "\n".join(preview)
            if len(moved) > 8:
                result += f"\n... and {len(moved) - 8} more."
        if skipped:
            result += f"\n{len(skipped)} file(s) skipped (name conflict)."
        return result

    except Exception as e:
        return f"Could not organize desktop: {e}"


def get_file_info(path: str, name: str = "") -> str:
    try:
        target, why = _target(path, name)
        if target is None:
            return why.replace("File not found", "Not found")

        stat = target.stat()
        info = {
            "Name":      target.name,
            "Type":      "Folder" if target.is_dir() else "File",
            "Size":      _format_size(stat.st_size),
            "Location":  str(target.parent),
            "Created":   datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M"),
            "Modified":  datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            "Extension": target.suffix or "—",
        }
        if target.is_dir():
            size, count, ends = 0, 0, time.monotonic() + SEARCH_S
            for folder, _dirs, names in os.walk(target):
                for n in names:
                    try:
                        size, count = size + (Path(folder) / n).stat().st_size, count + 1
                    except OSError:
                        continue
                if time.monotonic() > ends:
                    break
            info["Size"] = f"{_format_size(size)} in {count} files" + (" so far (not finished counting)" if time.monotonic() > ends else "")
        return "\n".join(f"  {k}: {v}" for k, v in info.items())

    except Exception as e:
        return f"Could not get file info: {e}"

def file_controller(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params = parameters or {}
    action = params.get("action", "").lower().strip()
    path   = params.get("path") or ("home" if action == "find" else "desktop")     # "planı bul": anywhere in the user's folders
    name   = params.get("name", "")

    if player:
        print(f"[File] {action} {name or path}")  # terminal, not the HUD

    try:
        if action == "list":
            return list_files(path)

        elif action == "create_file":
            return create_file(path, name=name, content=params.get("content", ""))

        elif action == "create_folder":
            return create_folder(path, name=name)

        elif action == "delete":
            return delete_file(path, name=name)

        elif action == "move":
            return move_file(path, name=name, destination=params.get("destination", ""))

        elif action == "copy":
            return copy_file(path, name=name, destination=params.get("destination", ""))

        elif action == "rename":
            return rename_file(path, name=name, new_name=params.get("new_name", ""))

        elif action == "read":
            from core import outcome
            return outcome.untrusted("file", read_file(path, name=name))       # whoever wrote the file is not the user speaking

        elif action == "write":
            return write_file(
                path, name=name,
                content=params.get("content", ""),
                append=params.get("append", False)
            )

        elif action == "find":
            return find_files(
                name=name or params.get("name", ""),
                extension=params.get("extension", ""),
                path=path,
                max_results=min(int(params.get("max_results", 20)), 50),
            )

        elif action == "recent":
            return recent_files(str(params.get("when") or ""), params.get("path") or "home", str(params.get("extension") or ""), int(params.get("count") or 10))

        elif action == "largest":
            return get_largest_files(
                path=path,
                count=int(params.get("count", 10)),
            )

        elif action == "disk_usage":
            return get_disk_usage(path)

        elif action == "organize_desktop":
            return organize_desktop()

        elif action == "info":
            return get_file_info(path, name=name)

        else:
            return f"Unknown action: '{action}'"

    except Exception as e:
        return f"File controller error ({action}): {e}"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "file_controller",
    "description": "Manages files and folders: list, create, delete, move, copy, rename, read, write, find, disk usage. 'Dün indirdiğim PDF', 'son kaydettiğim dosya' → recent (when, path, extension).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "list | create_file | create_folder | delete | move | copy | rename | read | write | find | recent | largest | disk_usage | organize_desktop | info"
            },
            "path": {
                "type": "STRING",
                "description": "Folder: desktop, downloads, documents, home, a full path, or a folder's own name (Villa Projesi). find: leave empty to look everywhere"
            },
            "destination": {
                "type": "STRING",
                "description": "move/copy: the folder to put it in (same forms as path)"
            },
            "new_name": {
                "type": "STRING",
                "description": "New name for rename"
            },
            "content": {
                "type": "STRING",
                "description": "Content for create_file/write"
            },
            "name": {
                "type": "STRING",
                "description": "File name; its ending may be left out"
            },
            "extension": {
                "type": "STRING",
                "description": "File extension to search (e.g. .pdf)"
            },
            "count": {
                "type": "INTEGER",
                "description": "Number of results for largest / recent"
            },
            "when": {
                "type": "STRING",
                "description": "recent: söylendiği gibi: bugün, dün, cuma, bu hafta, 24 Aralık; boş = en yeniler"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": file_controller,
}
