"""Files and folders by voice: listing, reading, writing, moving, copying, renaming, finding, and into the recycle bin.

Only what is the user's own is reached (his folders, wherever Windows has put them). Nothing is written over, nothing is deleted for good, and what was
changed can be taken back.
"""
from __future__ import annotations

import functools
import os
import shutil
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, Optional

from core import identity as home_of_friday, places, turkish
from core.lazyimport import LazyModule, installed
from core.statefile import put_text
from core.undo import Snapshot, push_moves, push_trash, push_undo

_SEND2TRASH = installed("send2trash")
send2trash = LazyModule("send2trash")
_SAFE_ROOTS: list[Path] = [Path.home()]
SEARCH_S = 12.0                                                # seconds a look through the folders may take


class _No(Exception):
    """Why this is not done, said to the user."""


def _tells(trouble: str):
    """A step whose errors become a sentence."""
    def around(work: Callable[..., str]) -> Callable[..., str]:
        @functools.wraps(work)
        def step(*args, **how) -> str:
            try:
                return work(*args, **how)
            except _No as why:
                return str(why)
            except PermissionError as exc:
                return f"Permission denied: {exc.filename or (args[0] if args else '')}"
            except Exception as exc:                           # noqa: BLE001
                return f"{trouble}: {exc}"
        return step
    return around


# ── where ────────────────────────────────────────────────────────────────────
def _is_safe_path(target: Path) -> bool:
    """Is it the user's own? His known folders count wherever they stand (Documents may be on D:)."""
    roots = _SAFE_ROOTS if _SAFE_ROOTS != [Path.home()] else [*_SAFE_ROOTS, *places.all_known()]
    try:
        path = target.resolve()
        return any(path.is_relative_to(root.resolve()) for root in roots)
    except (OSError, RuntimeError, ValueError):
        return False


def _get_desktop() -> Path:
    return places.known("desktop")


def _get_downloads() -> Path:
    return places.known("downloads")


def _get_documents() -> Path:
    """The folder that holds "FRIDAY", where her own results go."""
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
        return places.known("documents")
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

def _safe(path: Path, what: str = "") -> Path:
    if not _is_safe_path(path):
        raise _No(f"Access denied{what}: {path}")
    return path


def _found(path: str, name: str, missing: str, sure: bool = False) -> Path:
    target, why = _target(path, name, sure=sure)
    if target is None:
        raise _No(why.replace("File not found", missing))
    return target


def _folder(path: str) -> Path:
    folder = _safe(_resolve_path(path))
    if not folder.exists():
        raise _No(f"Path not found: {path}")
    return folder


def _new_file(path: str, name: str, ask: str) -> Path:
    """The file to write, its folder made."""
    base = _resolve_path(path)
    if not name and base.is_dir():
        raise _No(f"status=failed No file name was given: ask {ask}.")
    target = _safe(base / name if name else base)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _put(target: Path, write: Callable[[], None], label: str) -> bool:
    """Write it, whole or not at all, with the old text kept for undo. False: too large to keep, so it cannot be undone."""
    before = Snapshot([target])
    try:
        write()
    except Exception:
        before.discard()
        raise
    if before.skipped:
        return False
    before.commit(label)
    return True


def _format_size(b: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    while b >= 1024 and len(units) > 1:
        b, units = b / 1024, units[1:]
    return f"{b:.1f} {units[0]}"


def _files(root: Path, hidden: bool = True) -> Iterator[tuple[str, str, Optional[os.stat_result]]]:
    """(folder, name, its state) of every file below, and at the end ("", "", None) when the time was over before all were seen."""
    until = time.monotonic() + SEARCH_S
    for folder, folders, names in os.walk(root):
        folders[:] = [one for one in folders if one.lower() not in _NOT_THE_USERS and (hidden or not one.startswith("."))]
        for name in names:
            try:
                yield folder, name, os.stat(os.path.join(folder, name))
            except OSError:                                    # gone meanwhile, or locked
                continue
        if time.monotonic() > until:
            yield "", "", None
            return


# ── looking ──────────────────────────────────────────────────────────────────
@_tells("Error listing files")
def list_files(path: str = "desktop", show_hidden: bool = False) -> str:
    target = _safe(_resolve_path(path))
    if not target.exists():
        target, others = places.folder(path)
        if target is None:
            raise _No(f"Path not found: {path}. " + ("Which one: " + "; ".join(map(str, others)) if others else "Ask where it is."))
    if not target.is_dir():
        raise _No(f"Not a directory: {target}")
    rows = []
    for item in sorted(target.iterdir()):
        if item.name.startswith(".") and not show_hidden:
            continue
        try:
            rows.append(f"📁 {item.name}/" if item.is_dir() else f"📄 {item.name} ({_format_size(item.stat().st_size)})")
        except OSError:
            rows.append(f"📄 {item.name} (?)")
    if not rows:
        return f"Directory is empty: {target.name}/"
    more = [f"… and {len(rows) - 150} more"] if len(rows) > 150 else []
    return "\n".join((f"Contents of {target.name}/ ({len(rows)} items):", *rows[:150], *more))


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

@_tells("Could not read file")
def read_file(path: str, name: str = "", max_chars: int = 4000) -> str:
    from core.file_health import problem
    target = _found(path, name, "File not found")
    if not target.is_file():
        raise _No(f"Not a file: {target.name}")
    if spoilt := problem(target):
        raise _No(f"failed: {spoilt}")
    text = _words_of(target)
    return text if len(text) <= max_chars else f"{text[:max_chars]}\n\n[Truncated — {len(text)} total chars]"


_NOT_THE_USERS = {"node_modules", "appdata", "__pycache__", "$recycle.bin", "windows", "programdata", "site-packages", "venv"}


def _said(text: str) -> str:
    """A name the way it is said: "İÇ MEKÂN", "iç mekan" and "ic mekan" are the same file."""
    text = unicodedata.normalize("NFKD", str(text or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i"))
    return "".join(c for c in text if not unicodedata.combining(c)).strip()

@_tells("Search error")
def find_files(name: str = "", extension: str = "", path: str = "home", max_results: int = 20) -> str:
    """By name, best first: the words as they stand in it, then all of them somewhere in it, then some of them in its folder's name
    ("villa planı"). Of the same rank the newest first."""
    root = _folder(path)
    want, ending = _said(name), "." + extension.lower().lstrip(".") if extension else ""
    words, hits, cut = [_stem(word) for word in want.replace("_", " ").replace("-", " ").split()], [], False
    for folder, file, state in _files(root, hidden=False):
        if state is None:
            cut = True
            break
        if not file.lower().endswith(ending):
            continue
        low = _said(file)
        above = _said(str(Path(folder).relative_to(root))) if words else ""
        fits = (want in low, all(word in low for word in words), any(word in low for word in words) and all(word in low or word in above for word in words))
        if any(fits):
            hits.append((fits.index(True), -state.st_mtime, file, state.st_size, folder))
    hits.sort()
    best = [hit for hit in hits if hit[0] == hits[0][0]] if words else hits
    rest = f"I stopped after {SEARCH_S:.0f} s, so not everything was looked at: say this, and ask for a narrower folder." if cut else ""
    if not best:
        return f"No {name or extension or 'files'} found in {root.name}/" + (f" so far. {rest}" if cut else "")
    rows = [f"📄 {file} ({_format_size(size)}) — {folder}" for _rank, _time, file, size, folder in best[:max_results]]
    more = [f"({len(best) - max_results} more; the newest are shown)"] if len(best) > max_results else []
    return "\n".join((f"Found {len(best)} file(s):", *rows, *more, *filter(None, (rest,))))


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

@_tells("Error")
def get_largest_files(path: str = "downloads", count: int = 10) -> str:
    root, sizes, cut = _folder(path), [], False
    for folder, file, state in _files(root):
        if state is None:
            cut = True
        else:
            sizes.append((state.st_size, file, folder))
    top = sorted(sizes, reverse=True)[:min(count, 50)]
    if not top:
        return "No files found."
    rows = [f"  {_format_size(size):>10}  {file}  ({folder})" for size, file, folder in top]
    late = [f"(I stopped after {SEARCH_S:.0f} s: not every folder was looked at. Say so.)"] if cut else []
    return "\n".join((f"Top {len(top)} largest files in {root.name}/:", *rows, *late))


@_tells("Could not get disk usage")
def get_disk_usage(path: str = "home") -> str:
    target = _resolve_path(path)
    total, used, free = shutil.disk_usage(target)
    return f"Disk usage ({target}):\n  Total : {_format_size(total)}\n  Used  : {_format_size(used)} ({100 * used / total:.1f}%)\n  Free  : {_format_size(free)}"


@_tells("Could not get file info")
def get_file_info(path: str, name: str = "") -> str:
    target = _found(path, name, "Not found")
    state, folder = target.stat(), target.is_dir()
    size = _format_size(state.st_size)
    if folder:
        seen = [state.st_size if state else None for _folder_, _file, state in _files(target)]
        inside = [n for n in seen if n is not None]
        size = f"{_format_size(sum(inside))} in {len(inside)} files" + " so far (not finished counting)" * (len(inside) < len(seen))
    facts = {"Name": target.name, "Type": "Folder" if folder else "File", "Size": size, "Location": target.parent,
             **{key: f"{datetime.fromtimestamp(at):%Y-%m-%d %H:%M}" for key, at in (("Created", state.st_ctime), ("Modified", state.st_mtime))}, "Extension": target.suffix or "—"}
    return "\n".join(f"  {key}: {value}" for key, value in facts.items())


# ── making and writing ───────────────────────────────────────────────────────
@_tells("Could not create file")
def create_file(path: str, name: str = "", content: str = "") -> str:
    target = _new_file(path, name, "what the file should be called")
    _put(target, lambda: put_text(target, content), f"created {target.name}")
    return f"File created: {target.name}"


def _undo_create(target: Path) -> Callable[[], str]:
    """Takes what was made away again; a folder only while nothing has been put into it."""
    def back() -> str:
        if not target.exists():
            return f"'{target.name}' is already gone."
        if target.is_file():
            target.unlink()
        elif any(target.iterdir()):
            return f"'{target.name}' is not empty any more — leaving it alone rather than deleting your files."
        else:
            target.rmdir()
        return f"Removed '{target.name}'."
    return back


@_tells("Could not create folder")
def create_folder(path: str, name: str = "") -> str:
    base = _resolve_path(path)
    target = _safe(base / name if name else base)
    if target.is_dir():
        return f"Folder already exists: {target.name}"
    if target.exists():
        raise _No(f"Could not create folder: a file called {target.name} is already there. Ask for another name.")
    target.mkdir(parents=True)
    push_undo(f"created folder {target.name}", _undo_create(target))
    return f"Folder created: {target.name}"


_NOT_TEXT = {".docx", ".doc", ".xlsx", ".xls", ".xlsm", ".pptx", ".ppt", ".pdf", ".odt", ".ods", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".zip", ".rar", ".7z", ".mp3", ".wav",
             ".mp4", ".mov", ".dwg", ".skp", ".rvt", ".ifcx", ".blend", ".3dm", ".exe", ".dll", ".db", ".sqlite"}

@_tells("Could not write file")
def write_file(path: str, name: str = "", content: str = "", append: bool = False) -> str:
    target = _new_file(path, name, "which file to write to")
    if target.suffix.lower() in _NOT_TEXT:
        raise _No(f"status=failed {target.name} düz yazı dosyası değil; içine yazı yazmak dosyayı bozar. Ona dokunmadım. Word, Excel, PDF ya da sunu için onu hazırlayan aracı kullan.")
    write = places.add_text if append and target.exists() else put_text
    kept = _put(target, lambda: write(target, content), f"wrote to {target.name}")
    done = f"{'Appended to' if append else 'Written to'}: {target.name}"
    return done if kept else f"{done}. (Too large to keep a copy of the old contents, so this one cannot be undone.)"


# ── moving, copying, renaming ────────────────────────────────────────────────
def _from_to(path: str, name: str, destination: str, sure: bool) -> tuple[Path, Path]:
    """(what is moved or copied, where it will stand). Nothing that is there already is written over."""
    source = _safe(_found(path, name, "Source not found", sure=sure), " (source)")
    if not destination:
        raise _No("No destination specified.")
    there = _safe(_resolve_path(destination), " (destination)")
    if there.is_dir():
        there = there / source.name
    elif source.is_file() and not there.suffix and not there.exists() and not Path(str(destination)).is_absolute() and \
            not places.kind_of(str(destination).replace("\\", "/").partition("/")[0]):
        raise _No(f"Destination folder not found: {destination}. Ask where it is, or whether to make it.")
    if there.exists() and not there.samefile(source):
        raise _No(_taken(there))
    there.parent.mkdir(parents=True, exist_ok=True)
    return source, there


@_tells("Could not move")
def move_file(path: str, name: str = "", destination: str = "") -> str:
    source, there = _from_to(path, name, destination, sure=True)
    was = source.resolve()
    shutil.move(str(source), str(there))
    push_moves(f"moved {was.name} to {there.parent.name}/", [(was, there.resolve())])
    return f"Moved: {source.name} → {there.parent.name}/"


@_tells("Could not copy")
def copy_file(path: str, name: str = "", destination: str = "") -> str:
    source, there = _from_to(path, name, destination, sure=False)
    (shutil.copytree if source.is_dir() else shutil.copy2)(str(source), str(there))
    made = there.resolve()

    def back() -> str:                                         # the copy goes, never what it was made of
        if not made.exists():
            return f"The copy '{made.name}' is already gone."
        shutil.rmtree(made) if made.is_dir() else made.unlink()
        return f"Removed the copy in {made.parent.name}/."
    push_undo(f"copied {source.name} to {there.parent.name}/", back)
    return f"Copied: {source.name} → {there.parent.name}/"


@_tells("Could not rename")
def rename_file(path: str, name: str = "", new_name: str = "") -> str:
    target, new = _found(path, name, "Not found", sure=True), str(new_name or "").strip()
    if not new:
        raise _No("No new name provided.")
    if set(new) & set('/\\:*?"<>|') or new in (".", ".."):
        raise _No("status=failed A file name cannot hold / \\ : * ? \" < > | — ask for another name.")
    if target.is_file() and target.suffix and Path(new).suffix.lower() not in {target.suffix.lower(), *_KNOWN_ENDINGS}:
        new += target.suffix                                   # "adını notlarım yap": it stays a .txt, or nothing opens it any more
    there = target.with_name(new)
    if there.exists() and not there.samefile(target):
        raise _No(f"A file named '{new}' already exists here.")
    was = target.resolve()
    target.rename(there)
    push_moves(f"renamed {was.name} to {new}", [(was, there.resolve())])
    return f"Renamed: {target.name} → {new}"


# ── into the recycle bin ─────────────────────────────────────────────────────
def _safe_trash(target: Path) -> str:
    if not _SEND2TRASH:
        return "send2trash is not installed. Run: pip install send2trash — Permanent deletion is disabled for safety."
    send2trash.send2trash(str(target))
    return f"Moved to Trash: {target.name}"


@_tells("Could not delete")
def delete_file(path: str, name: str = "") -> str:
    from core import confirm
    target = _found(path, name, "Not found", sure=True).absolute()
    whole, kept = target.resolve(strict=True), target.lstat()
    its_own = [_get_desktop(), _get_downloads(), places.known("documents"), places.ours(), home_of_friday.system_home(), _get_pictures(), _get_music(), _get_videos(), Path.home()]
    if whole in {folder.resolve() for folder in its_own}:
        raise _No(f"Protected directory, cannot delete: {target.name}")

    def do() -> str:
        if not _is_safe_path(target) or target.resolve(strict=True) != whole or not os.path.samestat(kept, target.lstat()):
            return "failed — Onay beklenirken hedef değişti."
        said = _safe_trash(target)
        if not said.startswith("Moved to Trash") or os.path.lexists(target):
            return f"unverified — {said}"
        push_trash(f"deleted {target.name}", [target])
        return f"done — {said}"
    return confirm.request("delete-file", "Geri dönüşüm kutusuna taşı", str(target), do)


# ── the tool ─────────────────────────────────────────────────────────────────
def _read_for_model(path: str, p: dict) -> str:
    from core import outcome
    return outcome.untrusted("file", read_file(path, p["name"]))      # whoever wrote the file is not the user speaking


_ACTIONS: dict[str, Callable[[str, dict], str]] = {
    "list": lambda path, p: list_files(path),
    "create_file": lambda path, p: create_file(path, p["name"], p.get("content") or ""),
    "create_folder": lambda path, p: create_folder(path, p["name"]),
    "delete": lambda path, p: delete_file(path, p["name"]),
    "move": lambda path, p: move_file(path, p["name"], p.get("destination") or ""),
    "copy": lambda path, p: copy_file(path, p["name"], p.get("destination") or ""),
    "rename": lambda path, p: rename_file(path, p["name"], p.get("new_name") or ""),
    "read": _read_for_model,
    "write": lambda path, p: write_file(path, p["name"], p.get("content") or "", bool(p.get("append"))),
    "find": lambda path, p: find_files(p["name"], p.get("extension") or "", path, min(int(p.get("max_results") or 20), 50)),
    "recent": lambda path, p: recent_files(str(p.get("when") or ""), p.get("path") or "home", str(p.get("extension") or ""), int(p.get("count") or 10)),
    "largest": lambda path, p: get_largest_files(path, int(p.get("count") or 10)),
    "disk_usage": lambda path, p: get_disk_usage(path),
    "info": lambda path, p: get_file_info(path, p["name"]),
}


def file_controller(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    params = {**(parameters or {}), "name": str((parameters or {}).get("name") or "")}
    action = str(params.get("action") or "").lower().strip()
    path = params.get("path") or ("home" if action == "find" else "desktop")      # "planı bul": anywhere in the user's folders
    if action not in _ACTIONS:
        return f"Unknown action: '{action}'"
    print(f"[File] {action} {params['name'] or path}")
    try:
        return _ACTIONS[action](path, params)
    except Exception as exc:                                   # noqa: BLE001
        return f"File controller error ({action}): {exc}"


def _said_as(what: str, kind: str = "STRING") -> dict:
    return {"type": kind, "description": what}


TOOL = {
    "name": "file_controller",
    "description": "Files and folders: listing, making, deleting (to the recycle bin), moving, copying, renaming, reading, writing, finding, how full the disk is. 'Dün indirdiğim PDF', 'son "
                   "kaydettiğim dosya' → recent (when, path, extension).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": _said_as(" | ".join(_ACTIONS)),
            "path": _said_as("The folder: desktop, downloads, documents, home, a full path, or its own name (Villa Projesi). find: leave it out to look everywhere"),
            "name": _said_as("The file's name; its ending may be left out"),
            "destination": _said_as("move, copy: into which folder (said like path)"),
            "new_name": _said_as("rename: the new name"),
            "content": _said_as("create_file, write: what is to stand in it"),
            "extension": _said_as("find, recent: only this ending (.pdf)"),
            "count": _said_as("largest, recent: how many", "INTEGER"),
            "when": _said_as("recent: söylendiği gibi: bugün, dün, cuma, bu hafta, 24 Aralık; boş = en yeniler"),
        },
        "required": ["action"],
    },
    "handler": file_controller,
}
