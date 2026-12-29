"""One Blender project that goes on.

What the user says after a building stands is done to THAT scene: the parts that changed are replaced where they stand (merge_scene in
_blender_kit.py), in their open window when it shows the project, else in its file. Everything they moved, painted, added or deleted by hand stays.
No second window, no second file: the state before each change is kept in the project's `onceki` folder, and "geri al" brings it back.

    put(binary, source, built, request, picture) → what was done, one short sentence
    replace(binary, source, output, request)     → the same file, for a scene that is not one of FRIDAY's buildings
    show(binary, path)                           → the project on the screen, in the window that is already open where that loses nothing
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

KEEP = 12                                                      # states before a change, per project


def _live():
    from plugins import _blender_live
    return _blender_live


def opened() -> Path | None:
    """The file the connected Blender window shows; None when no window answers or it has no file."""
    live = _live()
    if not live.available():
        return None
    name = str(live.state().get("file") or "")
    return Path(name) if name else None


def same(a, b) -> bool:
    try:
        return bool(a and b) and Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def _steps(source: Path) -> list[Path]:
    keep = source.parent / "onceki"
    return sorted((p for p in keep.iterdir() if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name)) if keep.is_dir() else []


def in_window(back: bool = True) -> str:
    """"Geri al" / "yinele" in the open window; when the step was a change of the building, its plan goes with it."""
    live = _live()
    source = opened()
    words = str(live.last_change().get("request") or "")
    live.undo(redo=not back)
    step = _steps(source)[-1:] if source else []
    if step and (step[0] / "istek.txt").is_file() and (step[0] / "istek.txt").read_text(encoding="utf8") == words:
        plan = step[0] / ("plan.json" if back else "plan-sonra.json")
        if plan.is_file():
            shutil.copyfile(plan, source.parent / "plan.json")
        live.run("save_here()\n", words)
    return "Geri aldım." if back else "Yineledim."


def _before(source: Path) -> None:
    """The scene and its plan as they are now, kept beside the project."""
    keep = source.parent / "onceki"
    keep.mkdir(exist_ok=True)
    have = sorted(int(p.name) for p in keep.iterdir() if p.is_dir() and p.name.isdigit())
    at = keep / f"{(have[-1] if have else 0) + 1:03d}"
    at.mkdir()
    for name in (source.name, "plan.json"):
        if (source.parent / name).is_file():
            shutil.copy2(source.parent / name, at / name)
    for n in have[:max(0, len(have) - KEEP + 1)]:
        shutil.rmtree(keep / f"{n:03d}", ignore_errors=True)


def _undoable(source: Path, request: str, change, window: bool = False):
    """change() between two marks of the undo list; when it breaks off the files are put back. In the open window the step is the window's own."""
    from core import undo
    _before(source)
    snap = undo.Snapshot([source, source.parent / "plan.json"])
    try:
        out = change()
    except Exception:
        snap.restore()
        raise
    if window:
        step = _steps(source)[-1]
        (step / "istek.txt").write_text(request, encoding="utf8")
        shutil.copyfile(source.parent / "plan.json", step / "plan-sonra.json")
        snap.discard()
        undo.push_undo(f"Blender projesi: {request}", in_window)
    else:
        snap.commit(f"Blender projesi: {request}")
    return out


def _baseline(binary, source: Path) -> Path | None:
    """The scene as FRIDAY built it, for a project made before it kept marks: rebuilt from the plan it was built from."""
    from plugins import blender_studio as bs
    plan = source.parent / "plan.json"
    if not plan.is_file():
        return None
    folder = Path(tempfile.mkdtemp(prefix="temel-", dir=bs.ROOT))
    bs.building_project(binary, folder, "temel", plan=json.loads(plan.read_text(encoding="utf8")))
    return folder / "scene.blend"


def put(binary, source, built, request: str, picture: bool = False) -> str:
    """The building in `built` (a folder with scene.blend and plan.json) put into the project `source`."""
    from core import statefile
    from plugins import blender_studio as bs
    source, built = Path(source), Path(built)
    live = _live()
    window = same(opened(), source)
    trash = []

    def merge(base=None):
        code = f"merge_scene({str(built / 'scene.blend')!r}, base={str(base) if base else None!r}, picture={bool(picture)}, save={window})\n"
        if window:
            live.run(code, request)
            return live.last_change()
        work = Path(tempfile.mkdtemp(prefix="yerinde-", dir=bs.ROOT))
        trash.append(work)
        shutil.copyfile(built / "scene.blend", work / "yeni.blend")          # the job may read its own folder
        if base:
            shutil.copyfile(base, work / "temel.blend")
        code = f"merge_scene({str(work / 'yeni.blend')!r}, base={str(work / 'temel.blend') if base else None!r}, picture={bool(picture)})\n"
        bs.run_script(binary, source, work, code)
        if not (work / "scene.blend").is_file():
            raise ValueError("Blender değişikliği sahneye yazamadı")
        shutil.copyfile(work / "scene.blend", source.with_suffix(".yeni"))
        source.with_suffix(".yeni").replace(source)
        return {}

    def change():
        try:
            diff = merge()
        except ValueError as exc:
            if "FRIDAY_NO_MARKS" not in str(exc):
                raise
            base = _baseline(binary, source)
            if base is None:
                raise
            trash.append(base.parent)
            diff = merge(base)
        plan = json.loads((built / "plan.json").read_text(encoding="utf8"))
        if not statefile.write(source.parent / "plan.json", plan):
            raise OSError(f"bina planı kaydedilemedi: {source.parent}")
        return diff
    try:
        _undoable(source, request, change, window)
    finally:
        for f in trash:
            shutil.rmtree(f, ignore_errors=True)
    return "Açık Blender penceresinde, aynı projenin üstünde değiştirdim; elle yaptıkların duruyor." if window else \
        "Aynı projenin üstünde değiştirdim, yeni dosya açmadım; elle yaptıkların duruyor."


def replace(binary, source, output, request: str) -> Path:
    """A scene changed by a script: the change goes into the project's own file."""
    source, output = Path(source), Path(output)

    def change():
        shutil.copyfile(output, source.with_suffix(".yeni"))
        source.with_suffix(".yeni").replace(source)
    _undoable(source, request, change)
    return source


def show(binary, path) -> str:
    """The project on the screen. The window that is open is used when it is empty or shows a saved FRIDAY project; one with the user's own unsaved
    work is left alone."""
    from plugins import blender_studio as bs
    live = _live()
    path = Path(path)
    if live.available():
        st = live.state()
        now = str(st.get("file") or "")
        if same(now, path):
            return "Proje açık Blender penceresinde duruyor."
        own = bs.ROOT.resolve() in Path(now).resolve().parents if now else True
        if own and not st.get("dirty", True):
            try:
                live.open_file(str(path))
                return "Projeyi açık Blender penceresine getirdim."
            except ValueError as exc:
                print(f"[Blender] açık pencerede açılamadı: {exc}")
    subprocess.Popen([binary, "--disable-autoexec", str(path)], env=bs.blender_env())
    return "Blender'ı bu projeyle açıyorum."
