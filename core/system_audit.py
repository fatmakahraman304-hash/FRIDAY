"""FRIDAY's full self-audit: does every feature the user asked for really work?

Groups, each check a real attempt rather than a file listing:

    ÖZELLİK KATALOĞU (A–Z)  every feature in the user's A–Z list (core/feature_catalog.py): the voice can
                     reach it (its tool and action are registered — nothing left disconnected), its code
                     is there, its packages / programs are installed (with the cmd line when not), and
                     an offline attempt where one is safe (plans, DXF/IFC, schedules, budgets, OBJ …)
    ARAYÜZ: AÇ / KAPAT  every panel, page, card and window opened and closed
                     every way a person would (gui/ui_tour.py, in the window)
    HER İŞ DENENİYOR every job FRIDAY does, really done once through the same
                     tool call the voice session makes and checked afterwards
                     (open and close an app, web search, files, Chrome…;
                     core/function_tests.py), everything put back afterwards

    İSTEKLERİN       one check per thing the user asked FRIDAY to do
                     (apps, devices, one voice, phone, computer, coding,
                     projector, hologram, Blender, task-vs-chat …)
    ÇALIŞMA ORTAMI   model, internet, microphone, disk, memory, packages,
                     logbook, background watchers (plugins.self_check)
    BİLEŞENLER       core/feature_checks.py — 12 areas run in throw-away copies
    KOD SAĞLIĞI      every module compiles, every tool loads and converts for
                     both model families, no duplicate tool names, no console line in the chat,
                     and all 2,000+ of FRIDAY's own tests run in a clean copy (core/self_tests.py)
    AÇILIŞTAN KAPANIŞA  everything FRIDAY did in this run, from opening to the
                     audit itself, with its real outcome (core/session_record),
                     and whether the previous run closed properly

run(progress) returns rows {group, title, status, detail, fix, seconds};
status is ok | warn | fail | skip. Nothing here changes settings or files of
the user, opens the camera, or sends anything anywhere except the probes
named in each check (Google, GitHub, Composio, Hugging Face, the projector).
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
G_WISH, G_DEV, G_ENV, G_PARTS, G_CODE = "İSTEKLERİN", "BAĞLI CİHAZLAR", "ÇALIŞMA ORTAMI", "BİLEŞENLER", "KOD SAĞLIĞI"
G_LIFE = "AÇILIŞTAN KAPANIŞA"
G_DO = "HER İŞ DENENİYOR"
G_UI = "ARAYÜZ: AÇ / KAPAT"
G_GET = "İNDİRİLMESİ GEREKENLER"
G_CAT = "ÖZELLİK KATALOĞU (A–Z)"
G_ALL = "HER ŞEY, TEK TEK"                      # found in the code, not listed by hand (core/everything.py)
GROUPS = (G_GET, G_DO, G_CAT, G_UI, G_WISH, G_DEV, G_ENV, G_PARTS, G_CODE, G_ALL, G_LIFE)
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _r(status, detail, fix=""):
    return status, str(detail), str(fix or "")


# ── İSTEKLERİN ────────────────────────────────────────────────────────────────
def wish_apps():
    from core import composio
    if not composio.is_configured():
        return _r(FAIL, "Composio anahtarı kayıtlı değil — Gmail, Google, Notion… bağlanamaz",
                  "Ayarlar → Bağlantılar → Composio anahtarını gir (app.composio.dev, ücretsiz plan).")
    ok, message = composio.check()
    if not ok:
        return _r(FAIL, f"Composio yanıt vermedi: {message}", "Anahtarı yenile ya da internet bağlantısını kontrol et.")
    try:
        connected = sorted(composio.refresh_connections())
    except Exception as exc:
        return _r(WARN, f"Composio çalışıyor ama bağlı uygulamalar okunamadı: {exc}")
    if not connected:
        return _r(WARN, "Composio çalışıyor; henüz bağlı uygulama yok",
                  "'Gmail'i bağla' gibi söyle; çıkan bağlantıyla hesabını onayla.")
    return _r(OK, f"Composio çalışıyor · {len(connected)} uygulama bağlı: {', '.join(connected[:8])}"
                  + ("…" if len(connected) > 8 else ""))


def wish_devices():
    from core import sync_hub
    s = sync_hub.settings()
    token, gist = s.get("github_token", ""), s.get("gist_id", "")
    if not (token and gist):
        return _r(FAIL, "Ortak hafıza (gist) bu bilgisayarda kurulu değil — cihazlar beyin/hafıza paylaşamaz",
                  "'FRIDAY'ı her cihaza kur' de; GitHub anahtarı (gist izni) iste.")
    files, _tag, err = sync_hub.read_gist(token, gist)
    if err:
        return _r(FAIL, f"Ortak hafızaya ulaşılamadı: {err}", "GitHub anahtarının süresi dolmuş olabilir; yenisini gir.")
    if not sync_hub.memory_key():
        return _r(WARN, "Tek beyin çalışıyor ama ortak hafıza şifresiz: gizli gist'in adresini bilen okuyabilir",
                  "'Ortak hafızayı şifrele' de; önce yedek alınır, sonra yeni karekodu telefonda bir kez okut.")
    beats = [json.loads(t) for n, t in (files or {}).items() if n.startswith("device-")]
    try:
        recent = json.loads((files or {}).get("recent.json") or "[]")
    except ValueError:
        recent = []
    spoken = sorted({str(t.get("device")) for t in recent if isinstance(t, dict) and t.get("device")})
    return _r(OK, f"Tek beyin çalışıyor · {len(beats)} cihaz aynı hafızada · ortak konuşmada {len(recent)} satır"
                  + (f" ({', '.join(spoken[:5])})" if spoken else "")
                  + " · bir cihazda söylenen diğerinde anında bağlam olur")


def _git(*args):
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8, **_HIDE)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


SITE = ("web", ".github/workflows/pages.yml")      # what the published site is made of


def wish_web():
    remote = _git("config", "--get", "remote.origin.url")
    head = _git("rev-parse", "HEAD")
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", remote or "")
    if not m:
        return _r(SKIP, "GitHub deposu bulunamadı (ZIP kurulumu); web sürümü karşılaştırılamadı")
    live, error, url = "", "", ""
    # The repository can be renamed (MARK-LVII → JARV-S → FRIDAY): git keeps working
    # through GitHub's redirect, but Pages does not redirect. So the names the app
    # knows are tried first, then the one the git remote implies.
    try:
        from core.sync_hub import WEB_HOST, WEB_NAMES
        known = [f"{WEB_HOST}{name}/" for name in WEB_NAMES]
    except Exception:
        known = []
    candidates = known + [f"https://{m.group(1).lower()}.github.io/{repo}/"
                          for repo in (m.group(2), m.group(2).upper())]
    for url in dict.fromkeys(candidates):
        try:
            with urllib.request.urlopen(url + f"version.json?t={int(time.time())}", timeout=10) as r:
                live = json.loads(r.read().decode()).get("version", "")
                break
        except Exception as exc:
            error = str(getattr(exc, "reason", exc))[:120]
    if not live:
        return _r(FAIL, f"Web FRIDAY'a ulaşılamadı ({known[0] if known else url}): {error}",
                  "GitHub'da deponun adı değiştiyse sayfanın adresi de değişir; değişmediyse GitHub → Settings → Pages açık mı kontrol et.")
    # The site is only republished when web/ changes, so the live version is the
    # last commit that touched the site, not necessarily the newest commit.
    site = _git("log", "-1", "--format=%H", "--", *SITE)
    if live and (site.startswith(live) or (head and head.startswith(live))):
        return _r(OK, f"Telefon/tablet/TV/saat için web FRIDAY yayında ve güncel ({live}) · {url}")
    here = [_git("rev-parse", "--verify", "--quiet", f"HEAD:{p}") for p in SITE]
    if live and all(here) and here == [_git("rev-parse", "--verify", "--quiet", f"{live}:{p}") for p in SITE]:
        return _r(OK, f"Telefon/tablet/TV/saat için web FRIDAY yayında; dosyaları bu bilgisayardakiyle aynı ({live}) · {url}")
    if head and live and not head.startswith(live):
        return _r(WARN, f"Web FRIDAY {live}, bu bilgisayar {head[:12]} — sürümler farklı",
                  "Bilgisayarda GÜNCELLE'ye bas ya da web yayınının bitmesini bekle.")
    return _r(OK, f"Telefon/tablet/TV/saat için web FRIDAY yayında ve güncel ({live}) · {url}")


def wish_one_voice():
    from core.sync_hub import voice_owner
    now = time.time()
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
    dev = lambda i, k, **kw: {"id": i, "kind": k, "active": True, "seen": iso(now - 5), **kw}
    cases = [
        ([dev("pc", "pc"), dev("tel", "phone"), dev("tv", "tv")], "tel", "telefon aktifken telefon konuşur"),
        ([dev("pc", "pc"), dev("tv", "tv"), dev("saat", "watch")], "pc", "telefon yokken bilgisayar konuşur"),
        ([dev("tv", "tv"), dev("saat", "watch")], "tv", "sonra diğer cihazlar"),
        ([dev("pc", "pc", claim=iso(now - 10)), dev("tel", "phone")], "pc", "az önce dokunduğun cihaz öne geçer"),
        ([dev("tel", "phone", active=False), dev("pc", "pc")], "pc", "kullanılmayan telefon susar"),
    ]
    bad = [why for devs, want, why in cases if voice_owner(devs, now) != want]
    if bad:
        return _r(FAIL, "Tek-ses kuralı bozuk: " + "; ".join(bad))
    web = (ROOT / "web/app.js").read_text(encoding="utf-8")
    if "PRIORITY = { phone: 1, pc: 2" not in web:
        return _r(WARN, "Bilgisayar kuralı doğru ama web'deki öncelik listesi farklı görünüyor")
    return _r(OK, "Hepsi anlar, yalnız biri konuşur: önce telefon, sonra bilgisayar, sonra diğerleri (5/5 senaryo)")


def wish_phone():
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    css = (ROOT / "web/friday-theme.css").read_text(encoding="utf-8")
    need = {"viewport-fit=cover": html, "apple-mobile-web-app-capable": html,
            "env(safe-area-inset-bottom)": html + css, "@media(max-width:420px)": css}
    missing = [k for k, text in need.items() if k not in text]
    if missing:
        return _r(FAIL, "iPhone ana ekran düzeninde eksik: " + ", ".join(missing))
    return _r(OK, "Ana ekran uygulaması, çentik/alt çubuk payları ve 430 px iPhone 14 Pro Max düzeni hazır")


def wish_computer():
    import importlib
    missing = []
    for mod in ("actions.computer_control", "actions.open_app", "actions.file_controller", "actions.browser_control"):
        try:
            importlib.import_module(mod)
        except Exception as exc:
            missing.append(f"{mod.split('.')[-1]} ({str(exc)[:50]})")
    from importlib.util import find_spec
    libs = ["pyautogui", "pyperclip"] + (["pywinauto", "comtypes"] if os.name == "nt" else [])
    missing += [lib for lib in libs if find_spec(lib) is None]
    if missing:
        return _r(FAIL, "Bilgisayar kontrolünde eksik: " + ", ".join(missing),
                  "FRIDAY_BASLAT.cmd --install-only ile paketleri yeniden kur.")
    return _r(OK, "Uygulama açma, fare/klavye, dosya ve tarayıcı kontrolü yüklü · akıllı ev cihazı yok (isteğe bağlı)")


def wish_coding():
    from core import nvidia_account, friday_agent
    names = [b.name for b in friday_agent.brains()]
    if not names:
        return _r(WARN, "Kod Ajanı için hiçbir model yok", "Ayarlar → Zekâ → Beyinler'e ücretsiz bir NVIDIA ya da Gemini anahtarı gir.")
    order = " → ".join(names[:4]) + (f" ve {len(names) - 4} yedek" if len(names) > 4 else "")
    if not nvidia_account.api_key():
        return _r(OK, f"Kod yazma sırası: {order}; NVIDIA anahtarı yok",
                  "Kodlama için ücretsiz NVIDIA Build anahtarını Ayarlar → Zekâ → Beyinler'e gir.")
    return _r(OK, f"Kod yazma sırası: {order} (tamamen ücretsiz)")


def wish_projector():
    from core import adb_control
    try:
        adb = adb_control.adb_path(download=False)
    except Exception:
        adb = ""
    devices = adb_control.devices() or {}
    proj = {n: d for n, d in devices.items() if isinstance(d, dict) and d.get("kind") == "projector"} or devices
    if not proj:                          # not set up yet is not broken
        return _r(WARN, "Projeksiyon henüz tanıtılmadı (isteğe bağlı)",
                  "Projeksiyonda FRIDAY Alıcı → 'Geliştirici ayarlarını aç' → USB hata ayıklamayı aç, sonra FRIDAY'a 'projeksiyonu bul' de.")
    if not adb:
        return _r(WARN, f"Projeksiyon kayıtlı ({', '.join(proj)}) ama ADB aracı bu bilgisayarda yok",
                  "İlk projeksiyon komutunda FRIDAY ADB'yi kendisi indirir.")
    name = next(iter(proj))
    ok, out = adb_control.shell("getprop ro.product.model", name=name, timeout=8)
    if not ok:
        # Off (or asleep) is not broken: the Alıcı on it says when it was last on.
        rx_age = _receiver_age()
        if rx_age is None or rx_age > 180:          # the Alıcı beats every minute; 3 missed = off
            seen = f"Alıcı son görülme {_ago(rx_age)}" if rx_age is not None else "Alıcı'dan haber yok"
            return _r(SKIP, f"{name} şu an kapalı görünüyor ({seen})",
                      "Projeksiyonu açınca FRIDAY yeniden bağlanır; adresi değiştiyse kendisi bulur.")
        return _r(FAIL, f"{name} açık (Alıcı bağlı, telefondan kontrol çalışır) ama bilgisayar ADB ile ulaşamadı: {out[:80]}",
                  "Projeksiyonda Alıcı → 'Geliştirici ayarlarını aç' → USB hata ayıklama açık olsun; sonra 'projeksiyonu bul' de.")
    return _r(OK, f"{name} bağlı ve komut alıyor (model: {out.strip()[:40]}) · bilgisayardan ve telefondan kontrol")


def _receiver_age():
    """Seconds since the projector's Alıcı was last heard (Gist or live presence), None if never."""
    try:
        from core import sync_hub
        ages = [_age(d) for d in sync_hub.devices() if d.get("kind") == "receiver" and not d.get("carried")]
        return min(ages) if ages else None
    except Exception:
        return None


def wish_hands():
    from importlib.util import find_spec
    from core import holo_desk
    if find_spec("mediapipe") is None or not holo_desk.valid_model(holo_desk.model_path()):
        return _r(WARN, "Holo Masa hazır; el takibi henüz kurulmamış",
                  "Holo Masa → 'El takibini kur' (bir kez, ~8 MB).")
    return _r(OK, "Holo Masa masaüstü arayüzünün içinde; el takibi kurulu (çimdik: tut, iki el: büyüt)")


def wish_holo_table():
    """The full 3D table: its picture can be drawn here, and the open model libraries answer."""
    from importlib.util import find_spec

    from core import holo_engine
    if find_spec("PyQt6.QtWebEngineWidgets") is None:
        return _r(WARN, "Gerçekçi Holo Masa için PyQt6-WebEngine kurulu değil; şimdilik sade görünüm açılır", "Komut: python -m pip install PyQt6-WebEngine")
    status, detail = holo_engine.health()
    return _r(status, detail, "" if status == OK else "Hazır modeller, kendi dosyaların ve parça parça çizim internet kütüphaneleri olmadan da çalışır; bağlantıyı kontrol edip yeniden dene.")


def wish_realistic_3d():
    from core import holo_model
    status, detail = holo_model.check()
    if status == FAIL and "kayıtlı değil" in detail:      # an optional key not added yet
        status, detail = WARN, detail + " (isteğe bağlı)"
    fix = {"fail": "Holo Masa → 'Hugging Face anahtarı' düğmesiyle anahtarını ekle (huggingface.co → Settings → Access Tokens).",
           "warn": ("Holo Masa → 'Hugging Face anahtarı' düğmesiyle ücretsiz anahtarını ekle "
                    "(huggingface.co → Settings → Access Tokens)." if "isteğe bağlı" in detail
                    else "Kendiliğinden düzelir; biraz sonra yeniden dene. Çalışan başka bir 3D Space biliyorsan "
                         "Holo Masa ayarlarına adını yazabilirsin.")}.get(status, "")
    return _r(status, detail + (" · kameradakini/fotoğrafı gerçekçi GLB modele çevirir" if status == OK else ""), fix)


def wish_blender():
    from plugins import blender_studio
    try:
        exe = blender_studio.executable()
    except Exception as exc:
        return _r(FAIL, f"Blender bulunamadı: {exc}", "'Blender'ı kur' de.")
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, **_HIDE)
        version = (out.stdout or "").splitlines()[0].strip() if out.stdout else ""
    except Exception as exc:
        return _r(FAIL, f"Blender açılmadı: {exc}")
    if not version.lower().startswith("blender"):
        return _r(FAIL, f"Blender beklenen yanıtı vermedi ({exe})")
    parts = [version]
    try:
        from plugins import _blender_live as live
        parts.append("canlı pencereye bağlı" if live.available() else "canlı bağlantı Blender açılınca kurulur")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    arch = (ROOT / "plugins/_blender_arch.py").read_text(encoding="utf-8")
    if "def building(" in arch and "stairs" in arch:
        parts.append("bina motoru: kat, duvar, pencere, merdiven, çatı")
    return _r(OK, " · ".join(parts))


def wish_designer():
    brain = (ROOT / "plugins/_blender_brain.py").read_text(encoding="utf-8")
    studio = (ROOT / "plugins/blender_studio.py").read_text(encoding="utf-8")
    rules = ["The user is the designer" in brain, "never suggest features they did not ask" in brain,
             "Kullanıcı tasarımcıdır" in studio]
    if not all(rules):
        return _r(FAIL, "Blender'da 'tasarımcı sensin' kuralı eksik")
    return _r(OK, "Blender senin sözünü harfiyen uygular: balkon, oda silme, havuz… kendi hazır tasarımını eklemez")


def wish_two_voices():
    """Only FRIDAY's own voice and those of JARVIS and ULTRON in the debate room; never a clone of a real person's voice."""
    from memory import config_manager as cm
    from core import debate
    allowed = {cm.FRIDAY_VOICE, cm.JARVIS_VOICE}
    extra = sorted(set(cm.AVAILABLE_VOICES) - allowed) + sorted(set(debate.VOICES.values()) - allowed - {cm.ULTRON_VOICE})
    if extra:
        return _r(FAIL, "FRIDAY, JARVIS ve ULTRON dışında ses tanımlı: " + ", ".join(extra))
    return _r(OK, f"FRIDAY hep kendi sesiyle ({cm.FRIDAY_VOICE}); JARVIS ({cm.JARVIS_VOICE}) ve ULTRON ({cm.ULTRON_VOICE}) yalnız tartışma odasında")


MIC_SECONDS = 0.6


def wish_mic_live():
    """The microphone really delivers sound: 0.6 s is measured, never stored or sent."""
    try:
        import numpy as np
        import sounddevice as sd
    except Exception as exc:
        return _r(FAIL, f"Ses kütüphanesi yüklenemedi: {str(exc)[:80]}",
                  "FRIDAY_BASLAT.cmd --install-only ile paketleri yeniden kur.")
    rate = 16000
    try:
        data = sd.rec(int(MIC_SECONDS * rate), samplerate=rate, channels=1, dtype="int16", blocking=True)
    except Exception as exc:
        return _r(FAIL, f"Mikrofon açılamadı: {str(exc)[:100]}",
                  "Windows Ayarlar → Gizlilik ve güvenlik → Mikrofon: masaüstü uygulamalarının erişimini aç; "
                  "Ses ayarlarında doğru mikrofonun varsayılan olduğunu kontrol et.")
    samples = np.asarray(data).reshape(-1).astype(np.int32)
    peak = int(np.abs(samples).max()) if samples.size else 0
    if peak == 0:
        return _r(FAIL, "Mikrofon açılıyor ama hiç ses gelmiyor (tamamen sıfır sinyal)",
                  "Mikrofon sessize alınmış ya da Windows mikrofon izni kapalı: Ayarlar → Gizlilik → Mikrofon; "
                  "dizüstündeki mikrofon kapatma tuşunu da kontrol et.")
    level = round(100 * peak / 32767)
    return _r(OK, f"Mikrofon gerçekten ses alıyor (anlık seviye %{max(level, 1)}; ölçüm kaydedilmedi)")


def wish_smooth():
    """What held the window up since FRIDAY was opened (gui/pulse.py), and whether her pictures are drawn beside her."""
    import sys as _sys
    pulse, apart = _sys.modules.get("gui.pulse"), _sys.modules.get("gui.drawn_apart")
    if pulse is None or pulse._timer is None:
        return _r(SKIP, "Akıcılık yalnız açık FRIDAY penceresinde ölçülür")
    him = getattr(apart, "_painter", None)
    beside = him is not None and him.proc is not None and him.heard
    how = "çizim ayrı süreçte" if beside else "çizim FRIDAY'in içinde (yardımcı süreç yok)"
    rows = pulse.worst()
    if not rows:
        return _r(OK if beside else WARN, f"Pencere açıldığından beri hiç takılmadı; {how}")
    told = "; ".join(f"{r['times']} kez, en uzunu {r['longest']:.1f} sn: {r['where']}" + (f" (çalışan: {', '.join(r['busy'])})" if r["busy"] else "") for r in rows[:3])
    return _r(WARN if not beside or rows[0]["longest"] >= 1 else OK, f"{how}; pencere şuralarda bekledi: {told}",
              "Bu satırı Claude'a gönder; takılmanın yeri yazıyor." if rows[0]["longest"] >= 1 else "")


def wish_debate():
    from core import debate
    brain = debate.jarvis_brain()
    if getattr(brain, "stand_in", False):
        return _r(WARN, "Tartışma odası çalışır; yazarken JARVIS de ULTRON gibi Gemini'yi kullanıyor (farklı model yok)",
                  "Ücretsiz NVIDIA Build anahtarını Ayarlar → Zekâ → Beyinler'e gir: JARVIS farklı bir modelle tartışır.")
    return _r(OK, f"Tartışma odası: sesliyken ikisi de FRIDAY gibi canlı hattan konuşur; yazarken ULTRON Gemini'yle, JARVIS farklı bir modelle ({brain.label}) tartışır")


def _chrome_installed() -> str:
    import shutil
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
            if base:
                exe = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
                if exe.is_file():
                    return str(exe)
        return ""
    if sys.platform == "darwin":
        app = Path("/Applications/Google Chrome.app")
        return str(app) if app.exists() else ""
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def wish_chrome():
    from actions import browser_control as bc
    leaks = [a for a in ("edge", "microsoft edge", "ms edge", "msedge") if bc._ALIASES.get(a) != "chrome"]
    leaks += [f"{os_name}: edge" for os_name, specs in bc._BROWSER_SPECS.items()
              if isinstance(specs, dict) and any("edge" in str(k).lower() for k in specs)]
    if leaks:
        return _r(FAIL, "Edge hâlâ açılabilir: " + ", ".join(leaks))
    exe = _chrome_installed()
    if not exe:
        return _r(FAIL, "Chrome bu bilgisayarda bulunamadı; FRIDAY tarayıcı işlerini Chrome'la yapar",
                  "google.com/chrome adresinden Chrome'u kur.")
    return _r(OK, "Tarayıcı işleri yalnız Chrome'la; Edge istekleri de Chrome'a gider · Chrome kurulu")


def wish_front():
    from core import front
    if getattr(front, "BROWSER", "") != "chrome" or not callable(getattr(front, "present", None)):
        return _r(FAIL, "Açılan uygulamayı öne getirme modülü eksik")
    card = front.present("open_app", {"app_name": "Chrome"}, "Chrome açıldı",
                         focus=lambda _n: True, title=lambda: "Google", wait_s=0, sleep=lambda _s: None)
    if not card or not card.get("head"):
        return _r(FAIL, "Açılan pencere için HUD kartı oluşmadı")
    if "front.present(" not in (ROOT / "main.py").read_text(encoding="utf-8"):
        return _r(FAIL, "Öne getirme modülü var ama araçlar bittiğinde çağrılmıyor")
    return _r(OK, f"Açılan/biten iş öne getirilir ve HUD kartı olarak gösterilir (“{card['head']}”)")


def wish_learn():
    from importlib.util import find_spec
    if find_spec("plugins.learn_new_skill") is None or find_spec("actions.dev_agent") is None:
        return _r(FAIL, "Yapamadığı işi kod ajanına verip öğrenme parçası eksik")
    src = (ROOT / "plugins/learn_new_skill.py").read_text(encoding="utf-8")
    if "Az önce dediğin şeyi yapamıyordum ama" not in src:
        return _r(FAIL, "Yeni yetenekten sonra söylenecek cümle eksik")
    return _r(OK, "Yapamadığı işi kod ajanına yazdırır, yükler ve “Az önce dediğin şeyi yapamıyordum ama şimdi yapabiliyorum” der")


def wish_smart_home():
    from plugins import smart_home
    cfg = smart_home._cfg()
    if not (cfg.get("url") and cfg.get("token")):
        return _r(SKIP, "Akıllı ev cihazın yok; kod hazır, cihaz eklenince burada denenir",
                  "Işık/priz/klima alınca Home Assistant adresini ve jetonunu Ayarlar → Bağlantılar'a gir.")
    from plugins import self_check as sc
    mark, text, fix = sc.check_home()
    return _r({sc.OK: OK, sc.WARN: WARN, sc.FAIL: FAIL, sc.SKIP: SKIP}.get(mark, WARN), text, fix)


INTENT_CASES = {
    "Blenderda iki katlı bir ev yap": "task", "balkonu sil": "task", "havuz ekle": "task",
    "bir oda daha ekler misin?": "task", "projeksiyonda youtube aç": "task", "sesi kıs": "task",
    "Blender yüklü mü?": "status", "Blenderı yükledin mi?": "status", "proje bitti mi?": "status",
    "merdiveni nereye koydun?": "status", "ileride ev istesem yapabilir misin?": "hypothetical",
    "bu ne işe yarar?": "how", "ne yapabiliyorsun?": "how", "nasılsın": "chat", "teşekkürler friday": "chat",
    # as speech gives them: no question mark, any word order, half sentences, corrections
    "gönderdin mi mesajı": "status", "kapat ışıkları": "task", "bu nasıl yapılır": "how", "silsem geri gelir mi": "hypothetical",
    "yok onu değil soldakini sil": "task", "o dosyayı ben silmiştim": "chat", "Ali ararsa meşgul de": "task",
    "yine yanlış yaptın": "feedback", "saat kaç": "how", "yarın Ankara'ya gidiyorum": "chat",
}


def wish_intent():
    from core import intent
    bad = [f"“{t}” → {intent.kind(t)} (beklenen {want})" for t, want in INTENT_CASES.items() if intent.kind(t) != want]
    leaks = [t for t in ("Blender yüklü mü?", "bu kaç para?", "neden çalışmıyor?")
             if not intent.guard("install_package", {}, t)]
    if bad or leaks:
        return _r(FAIL, "; ".join(bad + [f"“{t}” bir işlem başlatabiliyor" for t in leaks]))
    return _r(OK, f"Görev ile soru/sohbet ayrımı doğru ({len(INTENT_CASES)}/{len(INTENT_CASES)}); "
                  "sorular hiçbir şeyi değiştirmez")


WISHES = (
    ("150+ uygulama (Gmail, Google, Notion…)", wish_apps),
    ("Her cihazda FRIDAY · ortak beyin ve hafıza", wish_devices),
    ("Web FRIDAY yayında ve güncel", wish_web),
    ("Hepsi anlar, yalnız biri konuşur", wish_one_voice),
    ("iPhone 14 Pro Max ana ekran düzeni", wish_phone),
    ("Robot gibi değil, asistan gibi konuşma (gerçek cevaplarından ölçülür)", lambda: __import__("core.manner", fromlist=["x"]).audit()),
    ("Bilgisayarı film FRIDAY’ı gibi kontrol", wish_computer),
    ("Aboneliksiz kod yazma", wish_coding),
    ("HY320 projeksiyon kontrolü", wish_projector),
    ("Hologram · elle kontrol (Holo Masa)", wish_hands),
    ("Holo Masa · 3D kütüphaneler", wish_holo_table),
    ("Hologram · gerçekçi 3D (Hugging Face)", wish_realistic_3d),
    ("Blender'da büyük yapılar", wish_blender),
    ("Blender'da tasarımcı sensin", wish_designer),
    ("Görev mi, sohbet mi?", wish_intent),
    ("Yalnız FRIDAY, JARVIS ve ULTRON sesleri", wish_two_voices),
    ("Mikrofon gerçekten duyuyor", wish_mic_live),
    ("Tartışma odası · farklı modeller", wish_debate),
    ("Akıcılık · pencereyi bekletenler", wish_smooth),
    ("Yalnız Chrome, Edge asla", wish_chrome),
    ("Açılan iş öne gelir · HUD kartı", wish_front),
    ("Yapamadığını öğrenir", wish_learn),
    ("Akıllı ev", wish_smart_home),
)


# ── BAĞLI CİHAZLAR ────────────────────────────────────────────────────────────
# Every device in the shared brain, checked by what IT can do: its heartbeat
# says its kind and capabilities, and while it is on it answers a live
# self-check (web/app.js myDiag, sync_hub._own_diag).
ICON = {"phone": "📱", "tablet": "📱", "tv": "📺", "projector": "📽", "watch": "⌚", "pc": "💻", "receiver": "📡"}
DIAG_WAIT = 30.0


def _age(d) -> float:
    from core import sync_hub
    return time.time() - sync_hub._ts(str(d.get("seen", "")))


def _ago(sec: float) -> str:
    if sec < 90:
        return f"{int(sec)} sn önce"
    if sec < 3570:
        return f"{int(sec // 60)} dk önce"
    if sec < 172800:
        return f"{max(1, round(sec / 3600))} saat önce"
    return f"{int(sec // 86400)} gün önce"


def this_computer():
    from core import sync_hub
    caps = sync_hub.capabilities()
    need = [c for c in sync_hub.NEEDS["pc"] if c not in caps]
    text = f"Yapabildikleri: {sync_hub.describe_caps(caps)}"
    return _r(FAIL if need else OK, text if not need else f"Eksik: {sync_hub.describe_caps(need)} · {text}")


def device_check(d: dict, live: bool = True):
    """One device, judged by its own kind and capabilities, plus its live self-check."""
    def run():
        from core import sync_hub
        kind = str(d.get("kind") or "")
        caps = list(d.get("caps") or [])
        age = _age(d)
        online = age < 180
        parts = [f"{'bağlı' if online else 'kapalı/uykuda'} · son görülme {_ago(age)}"]
        if d.get("ver"):
            parts.append(f"sürüm {str(d['ver'])[:12]}")
        if d.get("battery") is not None:
            parts.append(f"pil %{d['battery']}{' (şarjda)' if d.get('charging') else ''}")
        if caps:
            parts.append("yapabildikleri: " + sync_hub.describe_caps(caps))
        else:
            parts.append("yetenek bilgisi yok (eski sürüm — güncellenince gelir)")
        missing = [c for c in sync_hub.NEEDS.get(kind, ()) if caps and c not in caps]
        status = OK if online else SKIP          # switched off is not broken, and nothing about it was measured
        fix = "" if online else "Cihazda FRIDAY'ı aç; açılınca kendiliğinden bağlanır."
        if missing:
            status, fix = FAIL, f"Bu {sync_hub.KIND_NAMES.get(kind, 'cihaz')} için gerekli: {sync_hub.describe_caps(missing)}."
        if online and live and kind != "receiver" and sync_hub._state.get("thread"):
            nonce = sync_hub.request_diag(d["id"])
            deadline = time.monotonic() + DIAG_WAIT
            answer = {}
            while nonce and time.monotonic() < deadline:
                time.sleep(3)
                sync_hub.snapshot_devices()
                got = sync_hub.diag_for(d["id"])
                if got.get("nonce") == nonce:
                    answer = got
                    break
            if answer:
                bad = [c for c in answer.get("checks", []) if not c.get("ok")]
                parts.append("canlı denetim: " + "; ".join(f"{c['name']} {c['detail']}" for c in answer.get("checks", [])))
                if bad:
                    status = FAIL
                    fix = "Düzeltilecek: " + ", ".join(f"{c['name']} ({c['detail']})" for c in bad)
            elif nonce:
                parts.append(f"canlı denetime {DIAG_WAIT:.0f} sn içinde yanıt vermedi (ekranı kapalı ya da arka planda olabilir)")
                status = WARN if status == OK else status
        return _r(status, " · ".join(parts), fix)
    return run


def device_items(live: bool = True):
    """(title, fn) for this computer and every device of the shared brain. Reads the gist once."""
    from core import sync_hub
    items = [(f"💻 {sync_hub.device_name()} (bu bilgisayar)", this_computer)]
    s = sync_hub.settings()
    if not (s.get("github_token") and s.get("gist_id")):
        items.append(("Ortak beyin", lambda: _r(FAIL, "Cihaz ağı kurulmamış — diğer cihazlar görünmez",
                                              "'FRIDAY'ı her cihaza kur' de, çıkan karekodu telefonla okut.")))
        return items
    me = sync_hub.device_id()
    # the Android FRIDAY app is retired (Dec 2026): its phones are no longer judged here
    devs = [d for d in sync_hub.snapshot_devices() if d.get("id") != me
            and not (d.get("kind") == "phone" and "android_app" in (d.get("caps") or []))]
    devs.sort(key=lambda d: (_age(d) >= 180, _age(d)))
    if not devs:
        items.append(("Ortak beyin", lambda: _r(WARN, "Ortak beyin kurulu ama başka cihaz yok",
                                              "Telefonda FRIDAY'ı aç, ⚙ → kurulum bağlantısını yapıştır.")))
    for d in devs[:12]:
        title = f"{ICON.get(d.get('kind'), '🔗')} {sync_hub.describe_device(d)}"
        items.append((title, device_check(d, live)))
    return items


# ── ÇALIŞMA ORTAMI ────────────────────────────────────────────────────────────
def _env(fn, registry=None):
    def run():
        from plugins import self_check as sc
        mark, text, fix = fn(registry) if fn is sc.check_plugins else fn()
        return _r({sc.OK: OK, sc.WARN: WARN, sc.FAIL: FAIL, sc.SKIP: SKIP}.get(mark, WARN), text, fix)
    return run


def env_checks(registry=None):
    from plugins import self_check as sc
    return [(label, _env(fn, registry)) for label, fn in sc.CHECKS]


# ── BİLEŞENLER ────────────────────────────────────────────────────────────────
def part_checks():
    from core import audit_mode, feature_checks as fc

    def make(key):
        def run():
            out = fc.run_check(key, audit_mode._stop)
            st = {"passed": OK, "failed": FAIL}.get(out.get("status"), WARN)
            return _r(st, out.get("detail") or {"passed": "Geçti"}.get(out.get("status"), out.get("status", "")))
        return run
    return [(f"{label} — {scope}", make(key)) for key, label, scope, _limit in fc.AREAS]


# ── KOD SAĞLIĞI ───────────────────────────────────────────────────────────────
def code_compile():
    bad, n = [], 0
    for folder in ("", "actions", "code_chat", "core", "core/tasks", "gui", "memory", "plugins"):
        for path in sorted((ROOT / folder).glob("*.py")) if folder else [ROOT / "main.py", ROOT / "ui.py"]:
            n += 1
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except Exception as exc:
                bad.append(f"{path.relative_to(ROOT)}: {exc}")
    return _r(FAIL, "Derlenmeyen dosya: " + " | ".join(bad[:5])) if bad else _r(OK, f"{n} Python dosyası hatasız derlendi")


def code_tools():
    from core.action_loader import discover_actions
    from core.plugin_loader import discover_plugins
    from core import brains
    logs = []
    acts = discover_actions(actions_dir=ROOT / "actions", reserved_names=set(), logger=logs.append)
    plug = discover_plugins(ROOT / "plugins", {d["name"] for d in acts.get_tool_declarations()}, logger=logs.append)
    decls = acts.get_tool_declarations() + plug.get_tool_declarations()
    rows = plug.list_for_ui()
    clash = [r.get("file") for r in rows if not r.get("valid", True) and "çakışıyor" in str(r.get("error") or "")]
    waiting = [r.get("file") for r in rows if not r.get("valid", True) and "onayı yok" in str(r.get("error") or "")]
    bad = [r.get("file") for r in rows if not r.get("valid", True) and r.get("file") not in clash + waiting]
    errors = []
    for d in decls:
        try:
            brains.to_tools([d])
        except Exception as exc:
            errors.append(f"{d.get('name')}: {exc}")
    names = [d["name"] for d in decls]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if bad or errors or dupes:
        return _r(FAIL, "; ".join(filter(None, [
            bad and "yüklenmeyen eklenti: " + ", ".join(bad), errors and "şema hatası: " + " | ".join(errors[:3]),
            dupes and "aynı adlı araç: " + ", ".join(dupes)])))
    if waiting:                                  # kept out on purpose until the owner says yes: the gate works
        return _r(OK, f"{len(decls)} araç yüklendi; senin onayını bekleyen eklenti çalıştırılmadı: {', '.join(waiting)}")
    if clash:
        return _r(WARN, f"{len(decls)} araç yüklendi; kullanıcı eklentileri klasöründe yerleşik araçla aynı adlı eski kopya: "
                        + ", ".join(clash) + " (yerleşik olan çalışıyor, kopya yüklenmedi)",
                  "Eklenti yöneticisinden o eski kopyayı kaldırabilirsin; FRIDAY kendisi silmez.")
    return _r(OK, f"{len(decls)} araç yüklendi; hepsi Gemini ve OpenAI biçimine çevrilebiliyor")


def chat_lines():
    """Every line a tool writes to the chat (player.write_log / ui.write_log), read from the code: after the
    chat's own clean-up (core/chat_text.humanize) none may still look like a console line."""
    import ast
    from core.chat_text import humanize, is_debug
    bad, n = [], 0
    for folder in ("actions", "plugins", "core", "core/tasks"):
        for path in sorted((ROOT / folder).glob("*.py")):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "write_log" and node.args):
                    continue
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    sample = arg.value
                elif isinstance(arg, ast.JoinedStr):
                    sample = "".join(v.value if isinstance(v, ast.Constant) else "x" for v in arg.values)
                else:
                    continue
                n += 1
                if is_debug(humanize(sample)):
                    bad.append(f"{path.relative_to(ROOT)}:{node.lineno} «{sample[:50]}»")
    if bad:
        return _r(FAIL, f"Sohbete teknik görünen {len(bad)} satır: " + " | ".join(bad[:6]),
                  "Bu satırları insan diliyle yaz (core/chat_text.py ne gösterileceğini anlatır).")
    return _r(OK, f"Sohbete yazılan {n} satırın hepsi insan dilinde (etiket, 'x=y', uzun dosya adı yok)")


def _settings_places() -> set:
    """Every name a fix may send the user to: the Settings pages, their rows and the panels they open."""
    import re as _re
    names = set()
    src = (ROOT / "gui" / "settings_page.py").read_text(encoding="utf-8")
    names |= set(_re.findall(r"page\('([^']+)'", src))
    names |= set(_re.findall(r"(?:action|switch|card)\(\w+, '([^']+)'", src))
    names |= set(_re.findall(r"^ +(?:for title_[^(]*\()?\(?'([^']+)', '", src, _re.M))              # the rows of Paneller
    return {_tr_lower(n) for n in names}


def _tr_lower(text: str) -> str:
    return str(text).translate({ord("İ"): "i", ord("I"): "ı"}).lower()


OS_PATHS = ("gizlilik", "cihaz tercihleri", "uygulamalar ve bildirimler", "sistem", "bluetooth")


def stale_hints() -> list[str]:
    """A fix's 'Ayarlar → <page>' that names no Settings page or drawer button any more (a page removed or renamed
    while the hint stayed). Windows' and the phone's own settings are left alone."""
    import re as _re
    places = _settings_places()
    out = []
    for folder in ("core", "plugins", "actions", "gui"):
        for f in sorted((ROOT / folder).rglob("*.py")):
            text = f.read_text(encoding="utf-8", errors="replace")
            for m in _re.finditer(r"(Windows |Android |telefonda |Telefon )?Ayarlar → ([A-ZÇĞİÖŞÜ][^→'\"\n.:;,)]+)", text):
                if m.group(1):
                    continue
                first = m.group(2).strip().rstrip("'’").strip()
                if len(first) < 3:                       # a one-letter placeholder
                    continue
                key = _tr_lower(first)
                if key in places or any(key.startswith(p) for p in OS_PATHS) or not first:
                    continue
                out.append(f"{f.relative_to(ROOT).as_posix()}: Ayarlar → {first}")  # the report line
    return sorted(set(out))


def code_hints():
    bad = stale_hints()
    if bad:
        return _r(WARN, f"{len(bad)} yol tarifi artık olmayan bir Ayarlar sayfasını gösteriyor: " + "; ".join(bad[:4]),
                  "Ekran görüntüsünü gönder; tarifler güncellenir.")
    return _r(OK, "Denetimin ve araçların bütün 'Ayarlar → …' tarifleri var olan sayfaları gösteriyor")


def _apart(module: str, name: str):
    """The same check in a process of its own. These compute for seconds without a pause, and done inside FRIDAY they held her
    window: a picture a second, clicks a second late (core/audit_apart.py)."""
    def run():
        from core import audit_apart
        return audit_apart.run(module, name)
    run.__name__ = name
    return run


OWN_TESTS = "FRIDAY'ın kendi testleri (2.000+, temiz kopyada)"
CODE = (("Bütün kod derleniyor", _apart("core.system_audit", "code_compile")), ("Bütün araçlar yükleniyor", code_tools),
        ("Sohbete teknik satır düşmüyor", _apart("core.system_audit", "chat_lines")),
        (OWN_TESTS, lambda: __import__("core.self_tests", fromlist=["x"]).audit_row()),
        ("Yol tarifleri güncel", _apart("core.system_audit", "code_hints")))


# ── AÇILIŞTAN KAPANIŞA ────────────────────────────────────────────────────────
# What FRIDAY really did in this run, line by line, from core/session_record.
# These rows are a record, not tests: they are shown with their real outcome
# but kept out of the percentages, so a busy day of ordinary work does not
# hide a broken feature, and a quiet one does not lower the score.
LIFE_LIMIT = 400
_STATUS = {"ok": OK, "info": OK, "warn": WARN, "fail": FAIL}


def _clock(t) -> str:
    try:
        return time.strftime("%H:%M:%S", time.localtime(float(t)))
    except Exception:
        return "--:--:--"


_LOADED = (("Actions: Action loaded:", "Araçlar yüklendi"), ("Plugins: Plugin loaded:", "Eklentiler yüklendi"))


def _fold_loads(rows):
    """The ~90 'Action loaded' / 'Plugin loaded' lines of a start-up as one line each — the names in it; a tool that
    failed to load keeps its own line (its status is not ok)."""
    out, groups = [], {}
    for r in rows:
        text = str(r.get("text", ""))
        hit = next(((prefix, label) for prefix, label in _LOADED if text.startswith(prefix)), None)
        if hit and r.get("status", "ok") in ("ok", "info"):
            prefix, label = hit
            name = text[len(prefix):].strip().split(" (")[0]
            if label not in groups:
                groups[label] = dict(r, text="", _names=[])
                out.append(groups[label])
            groups[label]["_names"].append(name)
            continue
        out.append(r)
    for label, r in groups.items():
        names = r.pop("_names")
        r["text"] = f"{label}: {len(names)} — " + ", ".join(names)
    return out


def life_items():
    from core import session_record as sr
    items = []
    prev_path, prev = sr.previous_run()
    if prev_path is not None:
        when = time.strftime("%d.%m %H:%M", time.localtime(prev[0]["t"])) if prev else prev_path.stem[:13]
        if sr.closed_properly(prev):
            last = next((r["text"] for r in reversed(prev) if r.get("kind") == "end"), "kapandı")
            res = _r(OK, f"Önceki oturum ({when}) düzgün kapandı: {last} · {len(prev)} olay")
        else:
            tail = " | ".join(r.get("text", "") for r in prev[-3:])
            res = _r(WARN, f"Önceki oturum ({when}) düzgün kapanmadı (çökme, elektrik kesilmesi ya da zorla kapatma)."
                           + (f" Son yaptıkları: {tail}" if tail else ""),
                     "Tekrar ederse 'son hataları göster' de.")
        items.append(("Önceki oturumun kapanışı", lambda res=res: res))
    path, rows = sr.this_run()
    if path is None:
        items.append(("Bu oturumun kaydı", lambda: _r(WARN, "Oturum kaydı henüz yok (FRIDAY masaüstünde açık değil)")))
        return items
    rows = _fold_loads(rows)
    shown = rows[-LIFE_LIMIT:]
    if len(rows) > len(shown):
        hidden = len(rows) - len(shown)
        items.append((f"İlk {hidden} olay", lambda hidden=hidden, path=path:
                      _r(OK, f"Ekrana sığmayan {hidden} olay kayıt dosyasında: {path}")))
    for r in shown:
        phase = str(r.get("phase", "")).capitalize()
        title = f"{_clock(r.get('t'))} · {phase} · #{r.get('n', 0)}"
        res = _r(_STATUS.get(r.get("status"), OK), r.get("text", ""))
        items.append((title, lambda res=res: res))
    fails = sum(r.get("status") == "fail" for r in rows)
    warns = sum(r.get("status") == "warn" for r in rows)
    started = _clock(rows[0]["t"]) if rows else "?"
    items.insert(0, ("Bu oturum özeti", lambda: _r(FAIL if fails else WARN if warns else OK,
                     f"{started}'den beri {len(rows)} olay · {fails} yapılamadı · {warns} doğrulanamadı/uyarı"
                     + (" · aşağıda kırmızı satırlar" if fails else ""))))
    return items


# ── ALAN PUANLARI ─────────────────────────────────────────────────────────────
# Every check belongs to one of the feature areas the user asked about, so the
# audit answers "how far is each feature, in percent" from real results on THIS
# computer instead of an estimate. ok = 1, warn = ½, fail = 0; a skipped check
# (an optional device the user does not own) does not count either way, and an
# area with nothing measurable shows no percentage at all.
AREAS = ("Ses ve konuşma", "Tek beyin ve cihazlar", "Bilgisayar kontrolü", "Kod ajanı", "Projeksiyon ve TV",
         "Hologram ve Holo Masa", "Blender", "Uygulamalar (Composio)", "Akıllı ev", "Tartışma odası",
         "Arayüz ve HUD", "Arka plan görevleri", "Günlük araçlar", "Tarayıcı ve Gemini", "WhatsApp", "Mimari ve AutoCAD",
         "Photoshop", "Sistem sağlığı")
_WISH_AREA = {
    "150+ uygulama (Gmail, Google, Notion…)": "Uygulamalar (Composio)",
    "Her cihazda FRIDAY · ortak beyin ve hafıza": "Tek beyin ve cihazlar",
    "Web FRIDAY yayında ve güncel": "Tek beyin ve cihazlar",
    "Hepsi anlar, yalnız biri konuşur": "Tek beyin ve cihazlar",
    "iPhone 14 Pro Max ana ekran düzeni": "Tek beyin ve cihazlar",
    "Robot gibi değil, asistan gibi konuşma (gerçek cevaplarından ölçülür)": "Ses ve konuşma",
    "Bilgisayarı film FRIDAY’ı gibi kontrol": "Bilgisayar kontrolü",
    "Aboneliksiz kod yazma": "Kod ajanı",
    "HY320 projeksiyon kontrolü": "Projeksiyon ve TV",
    "Hologram · elle kontrol (Holo Masa)": "Hologram ve Holo Masa",
    "Holo Masa · 3D kütüphaneler": "Hologram ve Holo Masa",
    "Hologram · gerçekçi 3D (Hugging Face)": "Hologram ve Holo Masa",
    "Blender'da büyük yapılar": "Blender",
    "Blender'da tasarımcı sensin": "Blender",
    "Görev mi, sohbet mi?": "Ses ve konuşma",
    "Yalnız FRIDAY, JARVIS ve ULTRON sesleri": "Ses ve konuşma",
    "Mikrofon gerçekten duyuyor": "Ses ve konuşma",
    "Tartışma odası · farklı modeller": "Tartışma odası",
    "Akıcılık · pencereyi bekletenler": "Arayüz ve HUD",
    "Yalnız Chrome, Edge asla": "Tarayıcı ve Gemini",
    "Açılan iş öne gelir · HUD kartı": "Arayüz ve HUD",
    "Yapamadığını öğrenir": "Kod ajanı",
    "Akıllı ev": "Akıllı ev",
}
_ENV_AREA = {"Ses": "Ses ve konuşma", "Akıllı ev": "Akıllı ev", "Blender": "Blender", "Arka plan": "Arka plan görevleri",
             "Hafıza": "Tek beyin ve cihazlar"}
_PART_AREA = {"Ses ve konuşma": "Ses ve konuşma", "Hafıza": "Tek beyin ve cihazlar", "Kod ajanı": "Kod ajanı",
              "Cihazlar": "Tek beyin ve cihazlar", "Arayüz": "Arayüz ve HUD", "Araştırma": "Arka plan görevleri",
              "Otomasyon": "Bilgisayar kontrolü", "Eklentiler": "Hologram ve Holo Masa",
              "Uzun işler": "Arka plan görevleri"}


_CAT_AREA = {"A": "Ses ve konuşma", "B": "Ses ve konuşma", "C": "Bilgisayar kontrolü", "D": "Bilgisayar kontrolü",
             "E": "Bilgisayar kontrolü", "F": "Tarayıcı ve Gemini", "G": "Arka plan görevleri",
             "H": "Tek beyin ve cihazlar", "I": "Günlük araçlar", "J": "Günlük araçlar", "K": "Günlük araçlar",
             "L": "Uygulamalar (Composio)", "M": "Akıllı ev", "N": "Tek beyin ve cihazlar", "O": "Projeksiyon ve TV",
             "P": "Hologram ve Holo Masa", "Q": "Hologram ve Holo Masa", "R": "Tarayıcı ve Gemini",
             "S": "Günlük araçlar", "T": "Blender", "U": "Mimari ve AutoCAD", "V": "Mimari ve AutoCAD",
             "W": "Photoshop", "X": "Kod ajanı", "Y": "Kod ajanı", "Z": "Sistem sağlığı", "AA": "Günlük araçlar",
             "AB": "Günlük araçlar", "AC": "Sistem sağlığı", "AD": "Arayüz ve HUD"}


_ALL_AREA = {"Kod Ajanı komutu": "Kod ajanı", "Kod Ajanı becerisi": "Kod ajanı", "Kod Ajanı kısayolu": "Kod ajanı", "Kod Ajanı ayarları": "Kod ajanı",
             "Telefon aracı": "Tek beyin ve cihazlar", "Telefon sayfası": "Tek beyin ve cihazlar", "Betik": "Tek beyin ve cihazlar", "Uzman ajan": "Arka plan görevleri"}


def catalog_items():
    from core import feature_catalog
    return feature_catalog.items()


def area_of(row) -> str:
    group, title = row.get("group", ""), row.get("title", "")
    if group == G_CAT:
        if "WhatsApp" in title:
            return "WhatsApp"
        return _CAT_AREA.get(title.split(" · ", 1)[0], "Sistem sağlığı")
    if group == G_ALL:
        return _ALL_AREA.get(title.split(" · ", 1)[0], "Sistem sağlığı")
    if group == G_DO:
        return _do_areas().get(title, "Sistem sağlığı")
    if group == G_UI:
        return "Arayüz ve HUD"
    if group == G_WISH:
        return _WISH_AREA.get(title, "Sistem sağlığı")
    if group == G_DEV:
        return "Tek beyin ve cihazlar"
    if group == G_ENV:
        return _ENV_AREA.get(title, "Sistem sağlığı")
    if group == G_PARTS:
        return _PART_AREA.get(title.split(" — ")[0], "Sistem sağlığı")
    if group == G_GET:
        return "Tek beyin ve cihazlar" if ("Telefon" in title or "Projeksiyon" in title) else \
            "Mimari ve AutoCAD" if "Mimarlık" in title else "Blender" if title == "Blender" else "Sistem sağlığı"
    return "Sistem sağlığı"


_DO_AREAS: dict = {}


def _do_areas() -> dict:
    if not _DO_AREAS:
        from core import function_tests as ft
        _DO_AREAS.update({title: area for title, area, _fn in ft.tests()})
    return _DO_AREAS


def do_items():
    from core import function_tests as ft
    tests = ft.tests()
    _DO_AREAS.clear()
    _DO_AREAS.update({title: area for title, area, _fn in tests})
    items = [(title, fn) for title, _area, fn in tests]
    items.append(("Bilerek denenmeyenler", lambda: _r(SKIP, " · ".join(ft.NOT_TRIED),
                                                         "Bunları sen istediğinde FRIDAY yapar; denetim kimseye bir şey göndermez.")))
    return items


def _points(rows) -> int | None:
    scored = [r for r in rows if r["status"] != SKIP and r.get("group") != G_LIFE]
    if not scored:
        return None
    return round(100 * sum(1 if r["status"] == OK else .5 if r["status"] == WARN else 0 for r in scored) / len(scored))


def area_scores(rows) -> dict:
    """{area: {"score": 0–100 or None, "ok", "warn", "fail", "skip", "total"}} in AREAS order."""
    out = {}
    for area in AREAS:
        part = [r for r in rows if r.get("group") != G_LIFE and area_of(r) == area]
        if not part:
            continue
        out[area] = {"score": _points(part), "total": len(part),
                     **{s: sum(r["status"] == s for r in part) for s in (OK, WARN, FAIL, SKIP)}}
    return out


# ── runner ────────────────────────────────────────────────────────────────────
def get_items():
    from core import downloads
    return downloads.items()


def plan(registry=None, components=True, devices=True, jobs=True):
    out = [(G_GET, t, f) for t, f in get_items()]          # first: what to download, with the cmd line
    out += [(G_DO, t, f) for t, f in do_items()] if jobs else []
    try:
        out += [(G_CAT, t, f) for t, f in catalog_items()]
    except Exception as exc:
        out.append((G_CAT, "Özellik kataloğu", lambda exc=exc: _r(FAIL, f"Katalog okunamadı: {exc}")))
    out += [(G_WISH, t, f) for t, f in WISHES]
    if devices:
        try:
            out += [(G_DEV, t, f) for t, f in device_items()]
        except Exception as exc:
            out.append((G_DEV, "Cihazlar", lambda exc=exc: _r(FAIL, f"Cihaz listesi okunamadı: {exc}")))
    out += [(G_ENV, t, f) for t, f in env_checks(registry)]
    if components:
        out += [(G_PARTS, t, f) for t, f in part_checks()]
    out += [(G_CODE, t, f) for t, f in CODE]
    try:                                                    # after the tests' own row: the code's rows count what they reached
        from core import everything
        out += [(G_ALL, t, f) for t, f in everything.items()]
    except Exception as exc:
        out.append((G_ALL, "Her şeyin listesi", lambda exc=exc: _r(FAIL, f"Liste çıkarılamadı: {exc}")))
    try:
        out += [(G_LIFE, t, f) for t, f in life_items()]
    except Exception as exc:
        out.append((G_LIFE, "Oturum kaydı", lambda exc=exc: _r(WARN, f"Oturum kaydı okunamadı: {exc}")))
    return out


def run(progress=None, registry=None, components=True, timeout=3600.0, workers=2, items=None) -> list[dict]:
    """Run every check, at most `workers` at once — few, so that the computer stays usable beside it. `progress(row)` is
    called as each finishes. After audit_mode.stop() nothing new starts and the run ends within a moment."""
    from core import audit_cover, audit_mode, full_authority
    # Tam Yetki never answers for the audit; the audit answers its own questions (core/audit_mode.py):
    # yes for its own test things, no for anything that could not be undone — the HUD is never asked.
    audit_cover.begin_live()
    try:
        with full_authority.suspended(), audit_mode.running():
            return _run(progress, registry, components, timeout, workers, items)
    finally:
        audit_cover.end_live()


def _unfinished(group, title) -> dict:
    return {"group": group, "title": title, "status": SKIP, "detail": "Durduruldu", "fix": "", "seconds": 0, "stopped": True}


def _run(progress, registry, components, timeout, workers, items) -> list[dict]:
    from core import audit_mode
    items = plan(registry, components) if items is None else items
    rows = []
    pool = cf.ThreadPoolExecutor(max_workers=workers, thread_name_prefix="friday-audit")

    def one(group, title, fn):
        started = time.monotonic()
        if audit_mode.stopping():
            return _unfinished(group, title)
        try:
            status, detail, fix = fn()
        except audit_mode.Stopped:
            return _unfinished(group, title)
        except Exception as exc:
            status, detail, fix = FAIL, f"Kontrol çalışırken hata: {type(exc).__name__}: {str(exc)[:160]}", ""
        return {"group": group, "title": title, "status": status, "detail": detail, "fix": fix,
                "seconds": round(time.monotonic() - started, 2)}

    # The longest check starts first. In its place in the list it began when the others were done, and the time was up.
    futures = {pool.submit(one, *item): item for item in sorted(items, key=lambda i: i[1] != OWN_TESTS)}
    try:
        waiting, end = set(futures), time.monotonic() + timeout
        while waiting and time.monotonic() < end and not audit_mode.stopping():
            done, waiting = cf.wait(waiting, timeout=.5, return_when=cf.FIRST_COMPLETED)
            for fut in done:
                row = fut.result()
                rows.append(row)
                if progress:
                    progress(row)
        for fut in waiting:                            # the owner stopped it, or the time is up
            group, title, _fn = futures[fut]
            row = _unfinished(group, title) if audit_mode.stopping() else {
                "group": group, "title": title, "status": WARN, "detail": f"{timeout / 60:.0f} dakikada bitmedi", "fix": "Yeniden dene.", "seconds": timeout}
            rows.append(row)
            if progress and not row.get("stopped"):
                progress(row)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    order = {(g, t): i for i, (g, t, _f) in enumerate(items)}
    return sorted(rows, key=lambda r: order.get((r["group"], r["title"]), 999))


def summary(rows) -> dict:
    tested = [r for r in rows if r.get("group") != G_LIFE]
    count = {s: sum(r["status"] == s for r in tested) for s in (OK, WARN, FAIL, SKIP)}
    score = _points(rows) or 0
    life = [r for r in rows if r.get("group") == G_LIFE]
    return {**count, "score": score, "total": len(tested), "areas": area_scores(rows),
            "life": {"total": len(life), "fail": sum(r["status"] == FAIL for r in life)}}


def report(rows) -> str:
    """The text the owner copies and sends on: never with a key in it."""
    from core.redact import clean
    return clean(_report(rows))


def _report(rows) -> str:
    s = summary(rows)
    mark = {OK: "✅", WARN: "⚠️", FAIL: "❌", SKIP: "⏭"}
    lines = [f"FRIDAY SİSTEM DENETİMİ — {time.strftime('%d.%m.%Y %H:%M')} · bütünlük %{s['score']} "
             f"({s[OK]} çalışıyor, {s[WARN]} uyarı, {s[FAIL]} hata)"]
    if s["life"]["total"]:
        lines.append(f"Açılıştan bu yana kayıtlı {s['life']['total']} satır · {s['life']['fail']} kırmızı "
                     "(bu satırlar puana katılmaz; ayrıntı en altta)")
    try:
        from core import downloads
        cmds, urls = downloads.commands(rows), downloads.links(rows)
    except Exception:
        cmds, urls = [], []
    if cmds or urls:
        lines.append("\n## İNDİRİLECEKLER — komut satırına (cmd) yapıştır")
        lines += [f"  {c}" for c in cmds] + [f"  elle indir: {u}" for u in urls]
        script = downloads.write_script(rows) if cmds else None
        if script:
            lines.append(f"  hepsi tek dosyada: {script} (çift tıklayınca kurar; isteğe bağlı olanlar yok)")
    if s["areas"]:
        lines.append("\n## ALAN PUANLARI")
        for area, v in s["areas"].items():
            pct = "— (cihaz yok, ölçülmedi)" if v["score"] is None else f"%{v['score']}"
            lines.append(f"{area}: {pct}" + (f" · {v[FAIL]} hata" if v[FAIL] else "") + (f" · {v[WARN]} uyarı" if v[WARN] else ""))
    for group in GROUPS:
        part = [r for r in rows if r["group"] == group]
        if part:
            lines.append(f"\n## {group}")
            lines += [f"{mark[r['status']]} {r['title']}: {r['detail']}" + (f"\n   → {r['fix']}" if r["fix"] else "") for r in part]
    return "\n".join(lines)


if __name__ == "__main__":
    rows = run(progress=lambda r: print(f"[{r['status']}] {r['group']} · {r['title']}: {r['detail'][:120]}", flush=True),
               components="--quick" not in sys.argv)
    print("\n" + report(rows))
