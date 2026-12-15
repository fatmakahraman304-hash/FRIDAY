"""
İNDİRİLMESİ GEREKENLER — what this computer (and the phone, the projector) still needs, found by
looking, never installed by itself: each row says what is missing and the exact cmd line or link.

A command a row offers starts with "cmd› " in its fix; commands() gathers them, and
write_script() puts them in one .cmd file the user can run (or not) — nothing is run for them.
Paid programs are only ever links: buying is the user's decision.
"""
from __future__ import annotations

import importlib.metadata as md
import os
import re
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
CMD = "cmd› "
APK_URL = "https://github.com/fatmakahraman304-hash/JARV-S/releases/download/alici/aether-alici.apk"
APK_VERSION_URL = "https://github.com/fatmakahraman304-hash/JARV-S/releases/download/alici/alici-version.txt"
# FRIDAY cannot start without these; the rest switch off one feature each
CORE = {"pyqt6", "numpy", "google-genai", "sounddevice", "httpx", "requests", "pillow", "psutil", "playwright",
        "opencv-python", "cryptography", "fastapi", "uvicorn", "packaging", "certifi"}


def _r(status, detail, fix=""):
    return status, detail, fix


def console_python(exe: str = "") -> str:
    """The python that shows its work in a cmd window: pythonw.exe (FRIDAY runs windowless) prints
    nothing, so a pasted pip command would look like it did nothing. Use python.exe beside it."""
    exe = exe or sys.executable or "python"
    folder, name = os.path.split(exe)
    if name.lower() == "pythonw.exe":
        alt = os.path.join(folder, "python.exe")
        if os.path.exists(alt) or os.name != "nt":
            return alt
    return exe


def _pip() -> str:
    exe = console_python()
    return f'"{exe}" -m pip install' if " " in exe else f"{exe} -m pip install"


def requirements(path: Path | None = None) -> list:
    """[(requirement, problem)] for every line of requirements.txt that applies to this system and is
    missing ("eksik") or at a version outside its bounds ("sürüm X")."""
    from packaging.requirements import Requirement
    out = []
    for raw in (path or ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = raw.split(" #")[0].split("\t#")[0].strip()
        if not line or line.startswith(("#", "-")):
            continue
        try:
            req = Requirement(line)
        except Exception:
            continue
        if req.marker is not None and not req.marker.evaluate():
            continue
        try:
            have = md.version(req.name)
        except md.PackageNotFoundError:
            out.append((req, "eksik"))
            continue
        if req.specifier and not req.specifier.contains(have, prereleases=True):
            out.append((req, f"sürüm {have}"))
    return out


def check_packages():
    try:
        bad = requirements()
    except Exception as exc:
        return _r(WARN, f"requirements.txt okunamadı: {exc}")
    if not bad:
        return _r(OK, "requirements.txt'teki bütün Python paketleri kurulu ve sürümleri uygun")
    names = [f"{r.name} ({why})" for r, why in bad]
    core = [r for r, _ in bad if r.name.lower() in CORE]
    specs = " ".join(f'"{r.name}{r.specifier}"' if r.specifier else r.name for r, _ in bad)
    fix = (f"{CMD}{_pip()} -U {specs}\n"
           f"(ya da hepsi birden: {_pip()} -r \"{ROOT / 'requirements.txt'}\")")
    return _r(FAIL if core else WARN, f"{len(bad)} paket eksik ya da uyumsuz: " + ", ".join(names[:12])
              + ("" if core else " — her biri yalnız bir özelliği kapatır"), fix)


def check_chrome():
    from core.system_audit import _chrome_installed
    if _chrome_installed():
        return _r(OK, "Google Chrome kurulu (FRIDAY'in tarayıcı işleri, Gemini resimleri)")
    return _r(FAIL, "Google Chrome yok: web ajanı, Gemini resimleri ve tarayıcı işleri çalışmaz",
              f"{CMD}winget install -e --id Google.Chrome\nya da: https://www.google.com/chrome/")


def check_git():
    if shutil.which("git"):
        return _r(OK, "Git kurulu (FRIDAY'in güncellemeleri)")
    return _r(WARN, "Git yok: FRIDAY kendini güncelleyemez", f"{CMD}winget install -e --id Git.Git")


def check_blender():
    try:
        from plugins import blender_studio
        return _r(OK, f"Blender kurulu: {blender_studio.executable()}")
    except Exception:
        return _r(WARN, "Blender yok: 3B bina, mobilya ve çevre çalışmaz",
                  f"{CMD}winget install -e --id BlenderFoundation.Blender\nya da: https://www.blender.org/download/")


def check_ffmpeg():
    if shutil.which("ffmpeg"):
        return _r(OK, "ffmpeg kurulu (ses ve video dönüştürme)")
    return _r(SKIP, "ffmpeg yok — yalnız ses dosyası dönüştürmede gerekir (isteğe bağlı)", f"{CMD}winget install -e --id Gyan.FFmpeg")


def check_wake_word():
    try:
        from memory import config_manager as cm
        on = cm.get_wake_word_enabled()
    except Exception:
        on = False
    from core import wake_word
    if wake_word.is_ready():
        return _r(OK, "Bilgisayarda 'Hey FRIDAY' modeli kurulu")
    if not on:
        return _r(SKIP, "'Hey FRIDAY' (bilgisayarda uyandırma kelimesi) kapalı; açarsan ~40 MB model iner",
                  "Ayarlar → Ses ve mikrofon → uyandırma kelimesi")
    return _r(WARN, "'Hey FRIDAY' açık ama çevrimdışı ses modeli kurulu değil",
              f"{CMD}{_pip()} vosk\nSonra Ayarlar → Ses ve mikrofon → uyandırma kelimesini kapatıp aç (model kendisi iner).")


def _published_apk() -> int:
    try:
        with urllib.request.urlopen(APK_VERSION_URL, timeout=15) as r:
            return int((r.read(32) or b"0").decode("ascii", "ignore").strip() or 0)
    except Exception:
        return 0


def check_phone_app():
    from core import sync_hub
    phones = [d for d in sync_hub.devices() if d.get("kind") == "phone"]
    app = [d for d in phones if "android_app" in (d.get("caps") or [])]
    if not phones:
        return _r(SKIP, "Bağlı telefon yok", f"Android telefona FRIDAY uygulaması: {APK_URL}")
    if not app:
        return _r(WARN, f"{phones[0].get('name', 'Telefon')} FRIDAY'i tarayıcıda çalıştırıyor; uygulama (APK) kurulu değil",
                  f"Telefonda bu bağlantıyı aç ve kur: {APK_URL}")
    d = app[0]
    codes = [int(c[4:]) for c in d.get("caps") or [] if re.fullmatch(r"apk_\d+", str(c))]
    have, latest = (codes[0] if codes else 0), _published_apk()
    if not latest:
        return _r(SKIP, f"{d.get('name')}: uygulama kurulu (yayındaki sürüm okunamadı)")
    if not have:
        return _r(WARN, f"{d.get('name')}: uygulama sürümünü bildirmiyor (eski sürüm)", f"Telefonda güncelle: {APK_URL}")
    if have < latest:
        return _r(WARN, f"{d.get('name')}: FRIDAY uygulaması eski (kurulu {have}, yayında {latest})",
                  f"Telefonda bu bağlantıyı aç ve üstüne kur: {APK_URL}")
    return _r(OK, f"{d.get('name')}: FRIDAY uygulaması güncel (sürüm {have})")


def check_receiver():
    try:
        from core import adb_control
        devs = adb_control.devices() or {}
    except Exception:
        devs = {}
    if not devs:
        return _r(SKIP, "Projeksiyon / TV tanıtılmadı")
    name = next(iter(devs))
    try:
        have, latest = adb_control.receiver_versions(name)
    except Exception as exc:
        return _r(WARN, f"{name}: Alıcı sürümü okunamadı ({str(exc)[:80]})")
    if not have:
        return _r(WARN, f"{name}: FRIDAY Alıcı kurulu değil ya da projeksiyona ulaşılamadı", "FRIDAY'e 'Alıcıyı projeksiyona kur' de.")
    if latest and have < latest:
        return _r(WARN, f"{name}: FRIDAY Alıcı eski (kurulu {have}, yayında {latest})", "FRIDAY'e 'Alıcıyı projeksiyona kur' de.")
    return _r(OK, f"{name}: FRIDAY Alıcı güncel (sürüm {have})")


OPTIONAL = (
    ("Holo Masa el takibi (MediaPipe)", "mediapipe", '"mediapipe>=0.10.31,<0.11"', "elle kontrol edilen hologram"),
    ("Bilgisayarda konuşmayı anlama (Whisper)", "faster_whisper", f'-r "{ROOT / "requirements-transcription.txt"}"',
     "internetsiz konuşma tanıma"),
    ("Bilgisayarda FRIDAY sesi (Piper)", "piper", "piper-tts", "internetsiz ses"),
    ("Tablo analizi (pandas)", "pandas", "pandas", "Excel/CSV analizi"),
)


def optional(title, module, spec, what):
    def run():
        from importlib.util import find_spec
        if find_spec(module) is not None:
            return _r(OK, f"Kurulu: {what}")
        return _r(SKIP, f"İsteğe bağlı, kurulu değil — {what} için", f"{CMD}{_pip()} {spec}")
    return run


DESIGN_LINKS = {
    "autocad": "https://www.autodesk.com/products/autocad/free-trial",
    "revit": "https://www.autodesk.com/products/revit/free-trial",
    "sketchup": "https://www.sketchup.com/try-sketchup",
    "archicad": "https://graphisoft.com/try-archicad",
    "lumion": "https://lumion.com/try",
    "d5": "https://www.d5render.com/download",
    "photoshop": "https://www.adobe.com/products/photoshop/free-trial-download.html",
}


def design_programs():
    """One row: which design programs are here; the missing ones as official links (paid: the user decides)."""
    try:
        from core import arch_env
        found = arch_env.scan()
    except Exception as exc:
        return _r(SKIP, f"Program taraması yapılamadı: {str(exc)[:80]}")
    if not (found.get("_system") or {}).get("windows", os.name == "nt"):
        return _r(SKIP, "Program taraması Windows'ta yapılır")
    have = [v["title"] for k, v in found.items() if not k.startswith("_") and v.get("installed")]
    missing = [(found[k]["title"], url) for k, url in DESIGN_LINKS.items() if k in found and not found[k].get("installed")]
    if not missing:
        return _r(OK, "Bütün mimarlık programları kurulu: " + ", ".join(have))
    return _r(SKIP, ("Kurulu: " + ", ".join(have) + ". " if have else "") +
              "İsteğe bağlı (ücretli olabilir; FRIDAY yine DXF/IFC/OBJ/PDF üretir): " + ", ".join(t for t, _ in missing),
              "\n".join(f"{t}: {u}" for t, u in missing))


def items():
    rows = [("Python paketleri (requirements.txt)", check_packages), ("Google Chrome", check_chrome), ("Git", check_git),
            ("Blender", check_blender), ("Telefondaki FRIDAY uygulaması (APK) sürümü", check_phone_app),
            ("Projeksiyondaki FRIDAY Alıcı sürümü", check_receiver), ("Bilgisayarda 'Hey FRIDAY' modeli", check_wake_word),
            ("Mimarlık programları", design_programs), ("ffmpeg", check_ffmpeg)]
    rows += [(t, optional(t, m, s, w)) for t, m, s, w in OPTIONAL]
    return rows


def commands(rows, include_optional: bool = False) -> list[str]:
    """The cmd lines of the rows that need something (optional ones only when asked)."""
    out = []
    for r in rows:
        if r.get("status") == OK or (r.get("status") == SKIP and not include_optional):
            continue
        for line in str(r.get("fix") or "").splitlines():
            i = line.find(CMD)
            if i >= 0:
                cmd = line[i + len(CMD):].strip()
                if cmd and cmd not in out:
                    out.append(cmd)
    return out


def links(rows) -> list[str]:
    out = []
    for r in rows:
        if r.get("status") in (WARN, FAIL):
            for url in re.findall(r"https://\S+", str(r.get("fix") or "")):
                if url not in out:
                    out.append(url)
    return out


def script_path() -> Path:
    return Path.home() / "FRIDAY" / "eksikleri_kur.cmd"


def write_script(rows) -> Path | None:
    """A .cmd with the missing things' install lines; the user runs it if they want. None when nothing is missing."""
    cmds = commands(rows)
    if not cmds:
        return None
    path = script_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    body = ["@echo off", "chcp 65001 >nul", "echo FRIDAY - eksikleri kurma (sistem denetiminin buldugu)", "echo."]
    for c in cmds:
        body += [f"echo ^> {c.replace('>', '^>').replace('<', '^<').replace('|', '^|').replace('&', '^&')}", c, "echo."]
    for url in links(rows):
        body.append(f"echo Elle indirilecek: {url}")
    body += ["echo.", "echo Bitti. FRIDAY'i yeniden baslat ve denetimi tekrar calistir.", "pause"]
    path.write_text("\r\n".join(body) + "\r\n", encoding="utf-8")
    return path
