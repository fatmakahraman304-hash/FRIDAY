"""The architect's working environment, looked at rather than assumed.

scan() finds which design programs are installed on this computer (Windows registry + the usual
install folders), whether they are running, how FRIDAY can drive each one, and what is missing;
report(scan()) is the written analysis in Turkish under the seven headings the architect asked for.
Nothing is installed, bought or switched on here — only looked at.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import re
import socket
import subprocess
from pathlib import Path

# how FRIDAY works with each program; "live" says what really runs today, "files" what it opens
PROGRAMS = {
    "autocad": {
        "title": "AutoCAD", "exe": ["acad.exe"], "folders": [r"Autodesk\AutoCAD*"], "reg": r"^AutoCAD( |$)",
        "progid": "AutoCAD.Application", "process": "acad.exe",
        "live": "Canlı: COM ile çizim, 3B katı model, her komut (autocad_live); DWG'ye çevirme accoreconsole ile.",
        "files": ["DXF", "DWG", "PDF"],
        "needs": "Yok — kuruluysa doğrudan çalışır.",
    },
    "revit": {
        "title": "Autodesk Revit", "exe": ["Revit.exe"], "folders": [r"Autodesk\Revit *"], "reg": r"^(Autodesk )?Revit \d{4}",
        "process": "Revit.exe",
        "live": "Dosya ile: FRIDAY IFC4 BIM modeli yazar (kat seviyeleri, duvar, boşluklu kapı/pencere, döşeme, çatı, "
                "merdiven, mahaller ve alanları); Revit'te Dosya → Aç → IFC. Canlı kontrol için Revit eklentisi gerekir.",
        "files": ["IFC (açılır)", "DXF/DWG (bağlanır)"],
        "needs": "Canlı kontrol: Revit API eklentisi (pyRevit ya da FRIDAY eklentisi) — kurulmadı, onayınla kurulur.",
        "addins": [r"Autodesk\Revit\Addins"],
    },
    "sketchup": {
        "title": "SketchUp", "exe": ["SketchUp.exe"], "folders": [r"SketchUp\SketchUp *"], "reg": r"^SketchUp( |$)",
        "process": "SketchUp.exe",
        "live": "Betik ile: FRIDAY binayı kuran bir Ruby betiği yazar ve SketchUp'ı -RubyStartup ile o betikle açar "
                "(gruplar, etiketler, malzemeler, tek geri alma adımı, .skp olarak kaydeder).",
        "files": ["SKP (SketchUp kaydeder)", "OBJ (içe aktarılır)", "DXF/DWG (içe aktarılır)", "IFC (Pro)"],
        "needs": "Yok — kuruluysa doğrudan çalışır.",
    },
    "archicad": {
        "title": "Graphisoft ArchiCAD", "exe": ["Archicad.exe", "ARCHICAD.exe"], "folders": [r"Graphisoft\Archicad *",
                                                                                         r"Graphisoft\ARCHICAD *"],
        "reg": r"^Archicad|^ARCHICAD", "process": "Archicad.exe", "api_port": 19723,
        "live": "Dosya ile: IFC4 modeli ArchiCAD'de açılır. ArchiCAD açıkken JSON/Python API portu bulunursa "
                "FRIDAY onu da görür.",
        "files": ["IFC (açılır)", "DXF/DWG (açılır)"],
        "needs": "Canlı kontrol: ArchiCAD'in Python/JSON arayüzü (ArchiCAD açıkken kendiliğinden dinler).",
    },
    "lumion": {
        "title": "Lumion", "exe": ["Lumion.exe"], "folders": [r"Lumion *", r"Act-3D\Lumion *"], "reg": r"^Lumion",
        "process": "Lumion.exe",
        "live": "Dosya ile: FRIDAY malzemeleri ayrılmış OBJ modeli hazırlar; Lumion'da İçe aktar → model. Lumion'un "
                "dışarıdan komut alan bir arayüzü yok; sahne, ışık ve render içeride ya da ekran kontrolüyle yapılır.",
        "files": ["OBJ", "DAE/FBX/SKP (içe aktarılır)"],
        "needs": "Otomatik render için: ekran kontrolü izni (FRIDAY'in fare/klavye kullanması).",
    },
    "d5": {
        "title": "D5 Render", "exe": ["D5 Render.exe", "D5Render.exe", "D5.exe"], "folders": [r"D5 Render*"],
        "reg": r"^D5 Render", "process": "D5 Render.exe",
        "live": "Dosya ile: OBJ modeli D5'te İçe aktar ile açılır; D5'in dışarıdan komut arayüzü yok, render içeride "
                "ya da ekran kontrolüyle.",
        "files": ["OBJ", "FBX/SKP (içe aktarılır)"],
        "needs": "Otomatik render için: ekran kontrolü izni.",
    },
    "photoshop": {
        "title": "Adobe Photoshop", "exe": ["Photoshop.exe"], "folders": [r"Adobe\Adobe Photoshop*"],
        "reg": r"^Adobe Photoshop", "progid": "Photoshop.Application", "process": "Photoshop.exe",
        "live": "Canlı: COM ile belge açma, script ile düzenleme (sil, ekle, ayar, yazı), görüntü modeliyle yeni "
                "katman, kaydetme (photoshop).",
        "files": ["PSD", "PNG", "JPG"],
        "needs": "Yok — kuruluysa doğrudan çalışır.",
    },
    "blender": {
        "title": "Blender", "exe": ["blender.exe"], "folders": [r"Blender Foundation\Blender*"], "reg": r"^Blender",
        "process": "blender.exe",
        "live": "Canlı: bina, iç mekan, malzeme, ışık, render ve animasyon Python ile (blender_studio); açık Blender'a "
                "eklentiyle canlı bağlanır.",
        "files": ["BLEND", "PNG", "MP4", "GLB/FBX/OBJ"],
        "needs": "Yok — kuruluysa doğrudan çalışır.",
    },
}

FORMATS = [
    ("DXF", "2B çizim seti ve 3B model — her CAD programı açar", True),
    ("DWG", "AutoCAD kuruluysa onun konsoluyla DXF'ten çevrilir", None),
    ("PDF", "A3 paftalar, antetli", True),
    ("PNG / JPG", "her çizimin görüntüsü", True),
    ("IFC (IFC4)", "BIM modeli: Revit, ArchiCAD, SketchUp Pro, BIM görüntüleyiciler", True),
    ("OBJ + MTL", "malzemeli 3B model: Lumion, D5, SketchUp, 3ds Max, Twinmotion", True),
    ("RB → SKP", "SketchUp Ruby betiği; SketchUp kuruluysa .skp olarak kaydedilir", None),
    ("BLEND / GLB", "Blender sahnesi ve dışa aktarımı (Blender kuruluysa)", None),
    ("RVT", "Revit'in kendi dosyası yalnızca Revit içinde kaydedilir (IFC'yi açıp kaydet)", False),
]


def _windows() -> bool:
    return os.name == "nt"


def registry_programs() -> list[dict]:
    """Installed programs from the uninstall keys: [{name, version, location}]."""
    if not _windows():
        return []
    try:
        import winreg
    except ImportError:
        return []
    out = []
    roots = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
    for hive, path in roots:
        try:
            key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        for i in range(winreg.QueryInfoKey(key)[0]):
            try:
                sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                name = winreg.QueryValueEx(sub, "DisplayName")[0]
            except OSError:
                continue

            def val(k):
                try:
                    return str(winreg.QueryValueEx(sub, k)[0])
                except OSError:
                    return ""
            out.append({"name": str(name), "version": val("DisplayVersion"), "location": val("InstallLocation")})
    return out


def _com_registered(progid: str) -> bool:
    if not _windows() or not progid:
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid))
        return True
    except OSError:
        return False


def running_processes() -> set[str]:
    try:
        if _windows():
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace", timeout=15,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            return {line.split('","')[0].strip('"').lower() for line in out.splitlines() if line}
        out = subprocess.run(["ps", "-A", "-o", "comm="], capture_output=True, text=True, errors="replace", timeout=15).stdout
        return {Path(line.strip()).name.lower() for line in out.splitlines() if line.strip()}
    except Exception:
        return set()


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False


def _program_dirs() -> list[Path]:
    seen = []
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA"):
        v = os.environ.get(var)
        if v and Path(v) not in seen:
            seen.append(Path(v))
    if _windows():
        for d in (Path(r"C:\Program Files"), Path(r"C:\Program Files (x86)")):
            if d not in seen:
                seen.append(d)
    return seen


def find_exe(spec: dict) -> Path | None:
    for base in _program_dirs():
        for pattern in spec["folders"]:
            try:
                for folder in sorted(base.glob(pattern), reverse=True):
                    for exe in spec["exe"]:
                        if (folder / exe).is_file():
                            return folder / exe
            except OSError:
                continue
    return None


def scan(registry=None, processes=None, exe_finder=None, com_check=None, port_check=None) -> dict:
    """{key: {title, installed, version, path, running, com, api, live, files, needs}} + "_system" facts."""
    registry = registry_programs() if registry is None else registry
    processes = running_processes() if processes is None else processes
    exe_finder = exe_finder or find_exe
    com_check = com_check or _com_registered
    port_check = port_check or _port_open
    out = {}
    for key, spec in PROGRAMS.items():
        hits = [r for r in registry if re.search(spec["reg"], r["name"], re.I)]
        exe = exe_finder(spec)
        if exe is None:
            for r in hits:
                loc = Path(r["location"]) if r.get("location") else None
                for name in spec["exe"]:
                    if loc and (loc / name).is_file():
                        exe = loc / name
        if key == "autocad" and exe is None:
            try:
                from plugins.architect import autocad_paths
                exe = autocad_paths().get("acad")
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        if key == "blender" and exe is None:
            try:
                from plugins import blender_studio
                exe = Path(blender_studio.executable())
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        versions = sorted({r["version"] or r["name"] for r in hits}, reverse=True)
        out[key] = {
            "title": spec["title"], "installed": bool(exe or hits), "path": str(exe) if exe else "",
            "versions": versions[:3], "running": spec.get("process", "").lower() in processes,
            "com": com_check(spec.get("progid", "")) if spec.get("progid") else None,
            "api": port_check(spec["api_port"]) if spec.get("api_port") else None,
            "live": spec["live"], "files": spec["files"], "needs": spec["needs"],
        }
    out["_system"] = system_facts()
    return out


def system_facts() -> dict:
    from core.identity import artifact_home
    facts = {"windows": _windows(), "projects": str(artifact_home(Path.home()) / "Mimari")}
    try:
        import win32com.client  # noqa: F401
        facts["pywin32"] = True
    except Exception:
        facts["pywin32"] = False
    from core.lazyimport import installed
    facts["screen"] = installed("pyautogui") and (Path(__file__).parent.parent / "actions" / "computer_control.py").is_file()
    return facts


def _state(p: dict) -> str:
    if not p["installed"]:
        return "kurulu değil"
    bits = ["kurulu"]
    if p["versions"]:
        bits.append(", ".join(p["versions"][:2]))
    if p["running"]:
        bits.append("şu an açık")
    if p.get("com"):
        bits.append("COM kayıtlı")
    if p.get("api"):
        bits.append("API portu dinliyor")
    return " · ".join(bits)


def report(found: dict) -> str:
    sysf = found.get("_system", {})
    progs = {k: v for k, v in found.items() if not k.startswith("_")}
    live = [p for k, p in progs.items() if p["installed"] and k in ("autocad", "photoshop", "blender", "sketchup")]
    files_only = [p for k, p in progs.items() if p["installed"] and k not in ("autocad", "photoshop", "blender", "sketchup")]
    missing = [p for p in progs.values() if not p["installed"]]
    L = ["MİMARİ ÇALIŞMA ORTAMI ANALİZİ", ""]
    L += ["1. Bilgisayar ve dosya yönetimi",
          f"- İşletim sistemi: {'Windows' if sysf.get('windows') else 'Windows değil (canlı program kontrolü yalnızca Windows’ta)'}",
          f"- Proje klasörü: {sysf.get('projects')} — her proje 01_Referanslar … 08_Final düzeninde, dosya adlarında "
          "proje, tarih ve sürüm; eski sürümler silinmez, üzerine yazılmaz.",
          f"- Programları COM ile yönetme (pywin32): {'var' if sysf.get('pywin32') else 'yok'}",
          f"- Ekran görüntüsü, fare ve klavye kontrolü: {'var' if sysf.get('screen') else 'yok'}",
          "- Dosya açma, kopyalama, sürümleme, PDF/PNG/DXF/IFC/OBJ yazma: var", ""]
    L += ["2. Kontrol edebildiğim programlar"]
    L += [f"- {p['title']} ({_state(p)}): {p['live']}" for p in live] or ["- Kurulu ve doğrudan kontrol edilebilen "
                                                                          "program bulunamadı."]
    L += ["", "3. Doğrudan kontrol edemediğim programlar"]
    L += [f"- {p['title']} ({_state(p)}): {p['live']}" for p in files_only]
    L += [f"- {p['title']}: kurulu değil." for p in missing]
    L += ["", "4. Gerekli API ve entegrasyonlar"]
    for p in progs.values():
        L.append(f"- {p['title']}: {p['needs']}")
    L += ["", "5. Otomatik çizim ve modelleme için kurulması gerekenler"]
    need = [p for p in progs.values() if not p["installed"] and p["title"] in ("AutoCAD", "SketchUp", "Blender")]
    L += [f"- {p['title']} (kurulu değil): kurulursa FRIDAY onu doğrudan kullanır." for p in need]
    if not sysf.get("pywin32"):
        L.append("- pywin32 (requirements.txt içinde): AutoCAD ve Photoshop'un canlı kontrolü için.")
    L.append("- Revit için canlı eklenti ve ArchiCAD için Python arayüzü isteğe bağlı; IFC ile bugün çalışır.")
    L.append("- Hiçbir şey kendiliğinden kurulmaz; kurulum ya da satın alma senin onayınla yapılır.")
    L += ["", "6. Üretebildiğim dosya biçimleri"]
    for name, what, ok in FORMATS:
        mark = "✓" if ok else ("koşullu" if ok is None else "✗")
        L.append(f"- {name} [{mark}]: {what}")
    L += ["", "7. Tam otomatik çalışma için eksik izin ve bağlantılar"]
    gaps = []
    if not sysf.get("windows"):
        gaps.append("Program kontrolü Windows gerektirir.")
    for k in ("lumion", "d5"):
        if progs[k]["installed"]:
            gaps.append(f"{progs[k]['title']}: render ve sahne düzeni için ekran kontrolü izni.")
    if progs["revit"]["installed"]:
        gaps.append("Revit: canlı model düzenleme için Revit eklentisi (onayınla kurulur).")
    if progs["archicad"]["installed"] and not progs["archicad"].get("api"):
        gaps.append("ArchiCAD: Python/JSON arayüzü şu an dinlemiyor (ArchiCAD açık değil ya da arayüz kapalı).")
    gaps.append("Dışarıya dosya gönderme, silme, satın alma, lisans ve sistem ayarları her seferinde onayınla.")
    L += [f"- {g}" for g in gaps]
    return "\n".join(L)
