"""Disk temizliği: geçici dosyaların ne kadar yer kapladığını söyler; onay
verilirse 2 günden eski geçici dosyaları siler."""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import sys
import tempfile
import time
from pathlib import Path

from plugins import _pc_kit as kit

PLUGIN = {
    "name": "disk_cleanup",
    "description": (
        "Disk temizliği: 'diskte ne kadar yer var', 'gereksiz dosyaları temizle', 'geçici dosyaları sil'. "
        "'Yer nereye gitti', 'en büyük klasörler' → where. action: scan (ne kadar yer açılabilir, boş alan) | where | clean (2 günden eski geçici dosyaları siler). "
        "clean için onay ekranda sorulur."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "scan | where | clean"},
    }, "required": ["action"]},
}

MIN_AGE = 2 * 86400
MAX_FILES = 50_000


def temp_dirs() -> list[Path]:
    out = {Path(tempfile.gettempdir())}
    if sys.platform == "win32":
        for env in ("TEMP", "TMP"):
            if os.environ.get(env):
                out.add(Path(os.environ[env]))
        win = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp"
        out.add(win)
    return [p for p in out if p.is_dir()]


def old_files(root: Path, now: float, min_age: float = MIN_AGE) -> list[tuple[Path, int]]:
    found = []
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            p = Path(dirpath) / f
            try:
                st = p.stat()
            except OSError:
                continue
            if now - max(st.st_mtime, st.st_atime) >= min_age:
                found.append((p, st.st_size))
                if len(found) >= MAX_FILES:
                    return found
    return found


def where(root: Path, seconds: float = 20.0) -> tuple[dict[Path, int], bool]:
    """What the folders right under `root` hold, all told; (sizes, finished in time?)."""
    end, out = time.monotonic() + seconds, {}
    whole = True

    def size(folder: str) -> int:
        nonlocal whole
        total, todo = 0, [folder]
        while todo:
            if time.monotonic() > end:
                whole = False
                break
            try:
                with os.scandir(todo.pop()) as it:
                    for e in it:
                        try:
                            if e.is_symlink() or (hasattr(e, "is_junction") and e.is_junction()):
                                continue
                            if e.is_dir(follow_symlinks=False):
                                todo.append(e.path)
                            else:
                                total += e.stat(follow_symlinks=False).st_size
                        except OSError:
                            continue
            except OSError:
                continue
        return total
    try:
        for e in list(os.scandir(root)):
            if e.is_dir(follow_symlinks=False) and not e.is_symlink():
                out[Path(e.path)] = size(e.path)
    except OSError as exc:
        _swallowed(exc)
    return out, whole


NAMES = {"Downloads": "İndirilenler", "Documents": "Belgeler", "Desktop": "Masaüstü", "Pictures": "Resimler", "Videos": "Videolar", "Music": "Müzik", "AppData": "program verileri (AppData)"}


def where_text(root: Path, now: float) -> str:
    sizes, whole = where(root)
    top = [(p, n) for p, n in sorted(sizes.items(), key=lambda t: -t[1])[:6] if n > 50 * 2**20]
    text = free_text() + (" En çok yer tutanlar: " + ", ".join(f"{NAMES.get(p.name, p.name)} {kit.human_size(n)}" for p, n in top) + "." if top else " Büyük bir klasör yok.")
    down = root / "Downloads"
    if down.is_dir():
        old = [(f, s) for f, s in old_files(down, now, 90 * 86400)]
        if sum(s for _f, s in old) > 100 * 2**20:
            text += f" İndirilenler'de üç aydır açılmamış {len(old)} dosya var, {kit.human_size(sum(s for _f, s in old))}; istersen bakıp ayıklayalım."
    return text + ("" if whole else " Tarama 20 saniyede bitmedi; sayılar en az bu kadar.")


def free_text() -> str:
    import shutil
    total, _used, free = shutil.disk_usage(Path.home().anchor or "/")
    return f"Ana diskte {kit.human_size(free)} boş ({round(free / total * 100)}%)."


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = parameters or {}
        act = str(p.get("action") or "scan").lower()
        now = time.time()
        if act == "where":
            return where_text(Path.home(), now)
        files = [x for d in temp_dirs() for x in old_files(d, now)]
        size = sum(s for _, s in files)
        if act != "clean":
            return f"{free_text()} Geçici dosyalarda {len(files)} eski dosya, {kit.human_size(size)} temizlenebilir. Silmemi ister misin?"
        if not files:
            return f"{free_text()} Silinecek eski geçici dosya yok."
        from core import action_risk, confirm
        detail = f"{len(files)} eski geçici dosya, {kit.human_size(size)}. Kalıcı olarak silinir."
        return confirm.request("disk-cleanup", "Geçici dosyalar silinsin mi?", detail, lambda: _clean(files, player),
                               risk=action_risk.Risk(action_risk.DELETE, detail))
    except Exception as exc:
        return f"Disk temizliği yapılamadı: {exc}"


def _clean(files, player) -> str:
    """Delete exactly the files that were counted and shown."""
    try:
        freed = n = 0
        for f, s in files:
            try:
                f.unlink()
                freed += s; n += 1
            except OSError as _swallowed_exc:
                _swallowed(_swallowed_exc)  # in use: skipped
        kit.log(player, f"Disk temizliği: {n} dosya, {kit.human_size(freed)}")
        return f"{n} geçici dosya silindi, {kit.human_size(freed)} yer açıldı (kullanımdaki {len(files) - n} dosyaya dokunmadım). {free_text()}"
    except Exception as exc:
        return f"Disk temizliği yapılamadı: {exc}"
