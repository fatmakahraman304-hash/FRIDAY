"""Everything of FRIDAY's on this computer stands in one folder: ~/FRIDAY.

What she makes lies in it under its own name (Blender, Mimari, Oyunlar, YouTube, Resimler, Projeler …). What she needs herself — memory,
reminders, extensions, records, the Android key — is in `.sistem` there; her file searches never look into it.

Older versions kept these in ten places. `gather()` runs once at start-up, before anything is open, and moves each of them with one
rename: whole or not at all. A hidden link stays where it was, so that written-down paths, reminders set in Windows and a return to an
older version keep working. A folder that cannot be moved now (a file in it is open) is used where it is and tried at the next start:
core/identity.py always prefers an old folder that is still a real one, so nothing is ever in two places.

Two things take a second start. What lies in OneDrive may be in the cloud only: `fetch_cloud()` copies it while FRIDAY is open, and the
next start changes over, rewrites the paths she had written down and puts the old folder in the recycle bin (no link: OneDrive would send
everything up again). The program's own folder goes to `.sistem/program` by core/move_program.py, once its version has proved itself.
Standard library only: it runs before FRIDAY's other modules may load.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from core import identity
from core.move_program import link

NOTE = "tasindi.json"
GUIDE = "NE NEREDE.txt"
_GUIDE = """FRIDAY'in bu bilgisayardaki her şeyi bu klasörde.

Buradaki klasörler onun yaptıkları: çizimler, videolar, oyunlar, siteler, resimler, projeler, yedekler.
İstediğini açar, kopyalar, silersin.

.sistem    FRIDAY'in kendi hafızası, hatırlatıcıları, eklentileri ve kayıtları. DOKUNMA, silersen unutur.
           İçindeki "imza" klasörü Android uygulamasının anahtarıdır: kaybolursa yenisi yapılamaz, yedeğini al, kimseye verme.

FRIDAY'in programı da .sistem içindedir ("program"). Eski yerlerde gizli birer bağlantı durur; kısayollar ve Chrome köprüsü onlarla çalışır.
"""


def places() -> list[tuple[Path, tuple[Path, ...]]]:
    """(where it belongs, where older versions kept it: the first one that is there is the one in use)."""
    home, system, base = Path.home(), identity.system_home(), identity.local_base()
    found = [
        (system / "hatirlaticilar", identity.OLD_REMINDERS()), (system / "eklentiler", identity.OLD_PLUGINS()),
        (system / "gelistirme", identity.OLD_WORKSPACES()), (system / "imza", (home / "FRIDAY-imza",)),
        (identity.home() / "Projeler", identity.OLD_PROJECTS()), (identity.home() / "Resimler", identity.OLD_PICTURES()),
        (identity.home(), (home / "Documents" / identity.LEGACY_RESULTS,)), (identity.home(), (home / "Documents" / "FRIDAY",)), (identity.home(), (home / identity.LEGACY_RESULTS,)),
    ]
    if identity.usual_trust():
        found.append((system / "guncelleme-guven", identity.OLD_TRUST()))
    if identity.usual_base():
        found = [(system / "veri", identity.OLD_DATA()), (system / "kod-ajani", (base / "FRIDAY-KodAjani",)), (system / "kayitlar", identity.OLD_LOGS())] + found
    return found


def _in_onedrive(path: Path) -> bool:
    roots = [os.environ.get(k) for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    real = os.path.normcase(os.path.realpath(path))
    return "onedrive" in real.lower().split(os.sep) or any(r and real.startswith(os.path.normcase(os.path.realpath(r)) + os.sep) for r in roots)


def _free(path: Path) -> Path:
    n = 2
    while path.exists():
        path = path.with_name(f"{path.stem.rsplit(' (', 1)[0]} ({n}){path.suffix}")
        n += 1
    return path


def _into(old: Path, new: Path, done: list) -> None:
    """Everything of `old` into `new`; done: what was moved, for the way back. Nothing is ever written over."""
    if not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True)
        os.rename(old, new)
        done.append((old, new))
        return
    for child in sorted(old.iterdir()):
        to = new / child.name
        if child.is_dir() and not identity.linked(child) and to.is_dir() and not identity.linked(to):
            _into(child, to, done)
        else:
            to = _free(to) if to.exists() else to
            os.rename(child, to)
            done.append((child, to))
    old.rmdir()
    done.append((old, None))


def _back(done: list) -> None:
    for old, new in reversed(done):
        if new is None:
            old.mkdir(exist_ok=True)
        else:
            os.rename(new, old)


def move(old: Path, new: Path) -> str:
    """'' when it stands at the new place, else why it stayed whole at the old one."""
    if _in_onedrive(old):
        return "OneDrive'da"
    done: list = []
    try:
        _into(old, new, done)
        link(old, new)
        return ""
    except OSError as exc:
        _back(done)
        return f"{type(exc).__name__}: {exc.strerror or ''}".strip()


def _hide_empty_parent(old: Path) -> None:
    """The old hidden folders held only these: with nothing but links left in them they need not be seen."""
    folder = old.parent
    if sys.platform == "win32" and folder.name in (identity.LEGACY_HOME_DIR, ".friday") and all(identity.linked(p) for p in folder.iterdir()):
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(folder), 0x2)


def gather() -> list[str]:
    """Moves what still stands elsewhere. → names of what was moved. Never raises: FRIDAY opens either way."""
    try:
        if (identity.home() / "core" / "identity.py").is_file():           # the program itself was installed there
            return []
        moved, stayed = _from_cloud(), []
        for new, olds in places():
            old = next((o for o in olds if o.is_dir() and not identity.linked(o)), None)
            if old is None:
                continue
            why = move(old, new)
            if why:
                stayed.append(f"{old.name}: {why}")
                if new.name == "veri":                                     # held open: another FRIDAY runs, or is just closing
                    break
            else:
                moved.append(old.name)
                _hide_empty_parent(old)
        if moved:
            system = identity.system_home()
            system.mkdir(parents=True, exist_ok=True)
            (identity.home() / GUIDE).write_text(_GUIDE, encoding="utf-8")
            (system / NOTE).write_text(json.dumps({"at": time.time(), "moved": moved, "stayed": stayed}, ensure_ascii=False), encoding="utf-8")
        return moved
    except Exception as exc:                                               # noqa: BLE001 - tidying never keeps FRIDAY closed
        if sys.stderr is not None:
            print(f"one home: {type(exc).__name__}", file=sys.stderr)
        return []


# ── out of OneDrive ──────────────────────────────────────────────────────────
def _cloud() -> tuple[Path, Path] | None:
    """(FRIDAY's results in OneDrive, where their copy is gathered)."""
    from core import places as known
    old = known.known("documents") / "FRIDAY"
    return (old, identity.system_home() / "buluttan") if old.is_dir() and not identity.linked(old) and _in_onedrive(old) else None


def _missing(old: Path, copy: Path) -> list[tuple[Path, Path, int]]:
    """What the copy does not have as it is now."""
    out = []
    for file in old.rglob("*"):
        if file.is_file():
            to, now = copy / file.relative_to(old), file.stat()
            if not to.is_file() or (to.stat().st_size, int(to.stat().st_mtime)) != (now.st_size, int(now.st_mtime)):
                out.append((file, to, now.st_size))
    return out


def _bring(rows) -> None:
    for file, to, size in rows:
        to.parent.mkdir(parents=True, exist_ok=True)
        half = to.with_name(to.name + ".yarim")
        shutil.copy2(file, half)                                           # reading it fetches what is in the cloud only
        if half.stat().st_size != size:
            raise OSError(f"{file.name} eksik geldi")
        os.replace(half, to)


def fetch_cloud() -> bool:
    """While FRIDAY is open: a full copy of what lies in OneDrive. True when the next start can change over."""
    at = _cloud()
    if at is None:
        return False
    rows = _missing(*at)
    at[1].parent.mkdir(parents=True, exist_ok=True)
    if sum(r[2] for r in rows) * 1.1 > shutil.disk_usage(at[1].parent).free:
        return False
    _bring(rows)
    at[1].mkdir(parents=True, exist_ok=True)
    return not _missing(*at)


def _from_cloud() -> list[str]:
    """At start-up, with the copy there: the change-over. What was changed since is copied too; a long rest waits for another time."""
    at = _cloud() if identity.usual_base() else None
    if at is None or not at[1].is_dir():
        return []
    old, copy = at
    try:
        rows = _missing(old, copy)
        if sum(r[2] for r in rows) > 200_000_000:
            return []
        _bring(rows)
        aside = _free(old.with_name("FRIDAY (tasindi)"))
        os.rename(old, aside)
    except OSError:                                                        # a file in it is open: nothing was changed
        return []
    try:
        _into(copy, identity.home(), [])
    except OSError:
        os.rename(aside, old)
        return []
    _rewrite(old, identity.home())
    (identity.system_home() / "buluttan-eski.txt").write_text(str(aside), encoding="utf-8")
    return ["OneDrive"]


def _rewrite(old: Path, new: Path) -> None:
    """Paths written down in FRIDAY's own records."""
    root = Path(__file__).resolve().parent.parent
    pairs = [(json.dumps(str(old), ensure_ascii=a)[1:-1], json.dumps(str(new), ensure_ascii=a)[1:-1]) for a in (True, False)] + [(old.as_posix(), new.as_posix())]
    for folder in (identity.data_home(), root / "config", root / "memory"):
        for file in folder.rglob("*.json") if folder.is_dir() else ():
            try:
                text = put = file.read_text(encoding="utf-8")
                for was, now in pairs:
                    for end in ("\\", "/", '"'):
                        put = put.replace(was + end, now + end)
                if put != text:
                    half = file.with_name(file.name + ".yarim")
                    half.write_text(put, encoding="utf-8")
                    os.replace(half, file)
            except (OSError, ValueError):
                continue


def after_opening() -> None:
    """In the background once the window is there: fetch what is in OneDrive, and put what was replaced in the recycle bin."""
    left = identity.system_home() / "buluttan-eski.txt"
    if left.is_file():
        aside = Path(left.read_text(encoding="utf-8"))
        if aside.is_dir() and aside.name.startswith("FRIDAY (tasindi"):
            import send2trash
            send2trash.send2trash(str(aside))
        left.unlink()
    if identity.usual_base():
        fetch_cloud()


# ── the program's own folder ─────────────────────────────────────────────────
def _program_note() -> Path:
    return identity.system_home() / "program-tasima.json"


def _tried() -> dict:
    try:
        got = json.loads(_program_note().read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def settle(root: Path) -> bool:
    """True: this FRIDAY closes now, her folder is moved and she opens again from there. Only an installed, proven version, five tries."""
    from core import boot_watch
    root, new = Path(root).resolve(), identity.system_home() / "program"
    system = identity.system_home()
    if sys.platform != "win32" or os.environ.get("FRIDAY_PROGRAM_STAYS") or os.environ.get("CI") or os.environ.get("FRIDAY_RESTART_RECEIPT"):
        return False
    if new.exists() or not identity.usual_base() or not (system / "veri").is_dir() or identity.data_home() != system / "veri":
        return False
    if root.is_relative_to(identity.home()) or root.is_relative_to(Path(tempfile.gettempdir()).resolve()) or identity.home().resolve().is_relative_to(root):
        return False
    if any(root.is_relative_to(p) for p in identity.OLD_WORKSPACES()) or _in_onedrive(root) or not (root / ".venv" / "Scripts" / "pythonw.exe").is_file():
        return False
    if (root / ".aether-update.lock").exists() or boot_watch.unproven(root) or int(_tried().get("tries") or 0) >= 5:
        return False
    python = Path(getattr(sys, "_base_executable", "") or "")
    if not python.is_file() or python.resolve().is_relative_to(root):
        return False
    try:
        tool = Path(tempfile.mkdtemp(prefix="friday-tasi-")) / "move_program.py"
        shutil.copy2(root / "core" / "move_program.py", tool)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "__PYVENV"))}
        subprocess.Popen([str(python), "-I", str(tool), str(root), str(new), str(_program_note()), r".venv\Scripts\pythonw.exe"],
                         cwd=str(tool.parent), env=env, creationflags=0x00000008 | 0x00000200)
    except OSError:
        return False
    boot_watch.closed(root)
    return True


def _program_said() -> str:
    got = _tried()
    if not got or got.get("said"):
        return ""
    _program_note().write_text(json.dumps({**got, "said": True}, ensure_ascii=False), encoding="utf-8")
    if not got.get("why"):
        return f"Programım da artık tek klasörde: {got.get('to')}. Eski yerindeki gizli bağlantıyla kısayolların çalışmaya devam eder."
    return f"Programımın klasörünü taşıyamadım ({got['why']}); eski yerinden açıldım. O klasörde açık pencere ya da terminal varsa kapat, sonraki açılışta yeniden denerim."


def take_note() -> str:
    """What was gathered at this start, said once."""
    path, program = identity.system_home() / NOTE, _program_said()
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        path.unlink()
    except (OSError, ValueError):
        return program
    rest = f" Yerinde kalan: {'; '.join(got['stayed'])}." if got.get("stayed") else ""
    return f"Dağınık {len(got['moved'])} klasörü tek yerde topladım: {identity.home()}. Neyin ne olduğu oradaki '{GUIDE}' dosyasında.{rest} {program}".rstrip()
