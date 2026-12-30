"""Everything of FRIDAY's on this computer stands in one folder: ~/FRIDAY.

What she makes lies in it under its own name (Blender, Mimari, Oyunlar, YouTube, Resimler, Projeler …). What she needs herself — memory,
reminders, extensions, records, the Android key — is in `.sistem` there; her file searches never look into it.

Older versions kept these in ten places. `gather()` runs once at start-up, before anything is open, and moves each of them with one
rename: whole or not at all. A hidden link stays where it was, so that written-down paths, reminders set in Windows and a return to an
older version keep working. A folder that cannot be moved now (a file in it is open) is used where it is and tried at the next start:
core/identity.py always prefers an old folder that is still a real one, so nothing is ever in two places.

Not moved: the program itself, the trust store of the updater, and what lies in OneDrive (moving it out would delete it from the cloud).
Standard library only: it runs before FRIDAY's other modules may load.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from core import identity

NOTE = "tasindi.json"
GUIDE = "NE NEREDE.txt"
_GUIDE = """FRIDAY'in bu bilgisayardaki her şeyi bu klasörde.

Buradaki klasörler onun yaptıkları: çizimler, videolar, oyunlar, siteler, resimler, projeler, yedekler.
İstediğini açar, kopyalar, silersin.

.sistem    FRIDAY'in kendi hafızası, hatırlatıcıları, eklentileri ve kayıtları. DOKUNMA, silersen unutur.
           İçindeki "imza" klasörü Android uygulamasının anahtarıdır: kaybolursa yenisi yapılamaz, yedeğini al, kimseye verme.

FRIDAY'in programı burada değil, kurduğun klasördedir. O klasörün yerini ve adını değiştirme: Chrome köprüsü ve kısayollar orayı arar.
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
    if identity.usual_base():
        found = [(system / "veri", identity.OLD_DATA()), (system / "kod-ajani", (base / "FRIDAY-KodAjani",)), (system / "kayitlar", identity.OLD_LOGS())] + found
    return found


def _in_onedrive(path: Path) -> bool:
    roots = [os.environ.get(k) for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    real = os.path.normcase(os.path.realpath(path))
    return "onedrive" in real.lower().split(os.sep) or any(r and real.startswith(os.path.normcase(os.path.realpath(r)) + os.sep) for r in roots)


def _link(at: Path, to: Path) -> None:
    """What still asks for the old place finds the new one. Windows: a junction needs no administrator."""
    if sys.platform == "win32":
        import _winapi
        import ctypes
        _winapi.CreateJunction(str(to), str(at))
        ctypes.windll.kernel32.SetFileAttributesW(str(at), 0x2 | 0x4)       # hidden, system
    else:
        at.symlink_to(to, target_is_directory=True)


def _unlink(at: Path) -> None:
    if at.is_symlink():
        at.unlink()
    elif at.is_junction():
        at.rmdir()                                                         # the link alone, never what it points to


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
        _link(old, new)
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
        moved, stayed = [], []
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


def take_note() -> str:
    """What was gathered at this start, said once."""
    path = identity.system_home() / NOTE
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        path.unlink()
    except (OSError, ValueError):
        return ""
    rest = f" Yerinde kalan: {'; '.join(got['stayed'])}." if got.get("stayed") else ""
    return f"Dağınık {len(got['moved'])} klasörü tek yerde topladım: {identity.home()}. Neyin ne olduğu oradaki '{GUIDE}' dosyasında.{rest}"
