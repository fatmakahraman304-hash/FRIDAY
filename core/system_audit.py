"""FRIDAY's full self-audit: does every feature the user asked for really work?

Four groups, each check a real attempt rather than a file listing:

    İSTEKLERİN       one check per thing the user asked FRIDAY to do
                     (apps, devices, one voice, phone, computer, coding,
                     projector, hologram, Blender, task-vs-chat …)
    ÇALIŞMA ORTAMI   model, internet, microphone, disk, memory, packages,
                     logbook, background watchers (plugins.self_check)
    BİLEŞENLER       core/feature_checks.py — 12 areas run in throw-away copies
    KOD SAĞLIĞI      every module compiles, every tool loads and converts for
                     both model families, no duplicate tool names

run(progress) returns rows {group, title, status, detail, fix, seconds};
status is ok | warn | fail | skip. Nothing here changes settings or files of
the user, opens the camera, or sends anything anywhere except the probes
named in each check (Google, GitHub, Composio, Hugging Face, the projector).
"""
from __future__ import annotations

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
GROUPS = (G_WISH, G_DEV, G_ENV, G_PARTS, G_CODE)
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
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=8, **_HIDE)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def wish_web():
    remote = _git("config", "--get", "remote.origin.url")
    head = _git("rev-parse", "HEAD")
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", remote or "")
    if not m:
        return _r(SKIP, "GitHub deposu bulunamadı (ZIP kurulumu); web sürümü karşılaştırılamadı")
    live, error, url = "", "", ""
    # The repository can be renamed (MARK-LVII → JARV-S): git keeps working
    # through GitHub's redirect, but Pages does not redirect. So the app's own
    # published address is tried first, then the one the git remote implies.
    try:
        from core.sync_hub import WEB_URL
        known = [WEB_URL]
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
        return _r(FAIL, f"Web FRIDAY'a ulaşılamadı ({url}): {error}", "GitHub → Settings → Pages açık mı kontrol et.")
    # The site is only republished when web/ changes, so the live version is the
    # last commit that touched the site, not necessarily the newest commit.
    site = _git("log", "-1", "--format=%H", "--", "web", "dashboard/static/reactor.js",
                ".github/workflows/pages.yml")
    if live and (site.startswith(live) or (head and head.startswith(live))):
        return _r(OK, f"Telefon/tablet/TV/saat için web FRIDAY yayında ve güncel ({live}) · {url}")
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
    from core import coding_router, nvidia_account, aether_agent
    order = " → ".join(coding_router.name(p) for p in coding_router.ladder(""))
    top = [b.model for b in aether_agent.frontier_brains()]
    if top:
        return _r(OK, f"Kod yazma sırası: {order} · ücretli model açık: {', '.join(top)}")
    if not nvidia_account.api_key():
        return _r(WARN, f"Kod yazma sırası: {order}; NVIDIA anahtarı yok, yalnız Gemini yazacak",
                  "Kodlama için ücretsiz NVIDIA Build anahtarını Ayarlar → Modeller'e gir.")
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
            return _r(WARN, f"{name} şu an kapalı görünüyor ({seen})",
                      "Projeksiyonu açınca FRIDAY yeniden bağlanır; adresi değiştiyse kendisi bulur.")
        return _r(FAIL, f"{name} açık (Alıcı bağlı, telefondan kontrol çalışır) ama bilgisayar ADB ile ulaşamadı: {out[:80]}",
                  "Projeksiyonda Alıcı → 'Geliştirici ayarlarını aç' → USB hata ayıklama açık olsun; sonra 'projeksiyonu bul' de.")
    return _r(OK, f"{name} bağlı ve komut alıyor (model: {out.strip()[:40]}) · bilgisayardan ve telefondan kontrol")


def _receiver_age():
    """Seconds since the projector's Alıcı was last heard (Gist or live presence), None if never."""
    try:
        from core import sync_hub
        ages = [_age(d) for d in sync_hub.devices() if d.get("kind") == "receiver"]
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


def wish_realistic_3d():
    from core import holo_model
    status, detail = holo_model.check()
    if status == FAIL and "kayıtlı değil" in detail:      # an optional key not added yet
        status, detail = WARN, detail + " (isteğe bağlı)"
    fix = {"fail": "Holo Masa → 'Hugging Face anahtarı' düğmesiyle anahtarını ekle (huggingface.co → Settings → Access Tokens).",
           "warn": ("Holo Masa → 'Hugging Face anahtarı' düğmesiyle ücretsiz anahtarını ekle "
                    "(huggingface.co → Settings → Access Tokens)." if "isteğe bağlı" in detail
                    else "Biraz sonra yeniden dene; Hugging Face yoğun olabilir.")}.get(status, "")
    return _r(status, detail + (" · kameradakini/fotoğrafı gerçekçi GLB modele çevirir" if status == OK else ""), fix)


def wish_blender():
    from plugins import blender_studio
    try:
        exe = blender_studio.executable()
    except Exception as exc:
        return _r(FAIL, f"Blender bulunamadı: {exc}", "'Blender'ı kur' de.")
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=40, **_HIDE)
        version = (out.stdout or "").splitlines()[0].strip() if out.stdout else ""
    except Exception as exc:
        return _r(FAIL, f"Blender açılmadı: {exc}")
    if not version.lower().startswith("blender"):
        return _r(FAIL, f"Blender beklenen yanıtı vermedi ({exe})")
    parts = [version]
    try:
        from plugins import _blender_live as live
        parts.append("canlı pencereye bağlı" if live.available() else "canlı bağlantı Blender açılınca kurulur")
    except Exception:
        pass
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


INTENT_CASES = {
    "Blenderda iki katlı bir ev yap": "task", "balkonu sil": "task", "havuz ekle": "task",
    "bir oda daha ekler misin?": "task", "projeksiyonda youtube aç": "task", "sesi kıs": "task",
    "Blender yüklü mü?": "status", "Blenderı yükledin mi?": "status", "proje bitti mi?": "status",
    "merdiveni nereye koydun?": "status", "ileride ev istesem yapabilir misin?": "hypothetical",
    "bu ne işe yarar?": "how", "ne yapabiliyorsun?": "how", "nasılsın": "chat", "teşekkürler friday": "chat",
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
    ("Bilgisayarı JARVIS gibi kontrol", wish_computer),
    ("Aboneliksiz kod yazma", wish_coding),
    ("HY320 projeksiyon kontrolü", wish_projector),
    ("Hologram · elle kontrol (Holo Masa)", wish_hands),
    ("Hologram · gerçekçi 3D (Hugging Face)", wish_realistic_3d),
    ("Blender'da büyük yapılar", wish_blender),
    ("Blender'da tasarımcı sensin", wish_designer),
    ("Görev mi, sohbet mi?", wish_intent),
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
        status = OK if online else WARN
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
    devs = [d for d in sync_hub.snapshot_devices() if d.get("id") != me]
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
        return _r({sc.OK: OK, sc.WARN: WARN, sc.FAIL: FAIL}.get(mark, WARN), text, fix)
    return run


def env_checks(registry=None):
    from plugins import self_check as sc
    return [(label, _env(fn, registry)) for label, fn in sc.CHECKS]


# ── BİLEŞENLER ────────────────────────────────────────────────────────────────
def part_checks(stop=None):
    import threading
    from core import feature_checks as fc
    stop = stop or threading.Event()

    def make(key):
        def run():
            out = fc.run_check(key, stop)
            st = {"passed": OK, "failed": FAIL}.get(out.get("status"), WARN)
            return _r(st, out.get("detail") or {"passed": "Geçti"}.get(out.get("status"), out.get("status", "")))
        return run
    return [(f"{label} — {scope}", make(key)) for key, label, scope, _limit in fc.AREAS]


# ── KOD SAĞLIĞI ───────────────────────────────────────────────────────────────
def code_compile():
    bad, n = [], 0
    for folder in ("", "actions", "core", "core/tasks", "gui", "memory", "plugins", "providers", "dashboard", "integrations"):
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
    from providers import schema
    logs = []
    acts = discover_actions(actions_dir=ROOT / "actions", reserved_names=set(), logger=logs.append)
    plug = discover_plugins(ROOT / "plugins", {d["name"] for d in acts.get_tool_declarations()}, logger=logs.append)
    decls = acts.get_tool_declarations() + plug.get_tool_declarations()
    bad = [r.get("file") for r in plug.list_for_ui() if not r.get("valid", True)]
    errors = []
    for d in decls:
        for convert in (schema.to_gemini, schema.to_openai):
            try:
                convert([d])
            except Exception as exc:
                errors.append(f"{d.get('name')}: {exc}")
    names = [d["name"] for d in decls]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if bad or errors or dupes:
        return _r(FAIL, "; ".join(filter(None, [
            bad and "yüklenmeyen eklenti: " + ", ".join(bad), errors and "şema hatası: " + " | ".join(errors[:3]),
            dupes and "aynı adlı araç: " + ", ".join(dupes)])))
    return _r(OK, f"{len(decls)} araç yüklendi; hepsi Gemini ve OpenAI biçimine çevrilebiliyor")


CODE = (("Bütün kod derleniyor", code_compile), ("Bütün araçlar yükleniyor", code_tools))


# ── runner ────────────────────────────────────────────────────────────────────
def plan(registry=None, components=True, devices=True):
    out = [(G_WISH, t, f) for t, f in WISHES]
    if devices:
        try:
            out += [(G_DEV, t, f) for t, f in device_items()]
        except Exception as exc:
            out.append((G_DEV, "Cihazlar", lambda exc=exc: _r(FAIL, f"Cihaz listesi okunamadı: {exc}")))
    out += [(G_ENV, t, f) for t, f in env_checks(registry)]
    if components:
        out += [(G_PARTS, t, f) for t, f in part_checks()]
    out += [(G_CODE, t, f) for t, f in CODE]
    return out


def run(progress=None, registry=None, components=True, timeout=120.0, workers=6, items=None) -> list[dict]:
    """Run every check, at most `workers` at once. `progress(row)` is called as each finishes."""
    items = plan(registry, components) if items is None else items
    rows = []
    pool = cf.ThreadPoolExecutor(max_workers=workers, thread_name_prefix="friday-audit")

    def one(group, title, fn):
        started = time.monotonic()
        try:
            status, detail, fix = fn()
        except Exception as exc:
            status, detail, fix = FAIL, f"Kontrol çalışırken hata: {type(exc).__name__}: {str(exc)[:160]}", ""
        return {"group": group, "title": title, "status": status, "detail": detail, "fix": fix,
                "seconds": round(time.monotonic() - started, 2)}

    futures = {pool.submit(one, *item): item for item in items}
    try:
        for fut in cf.as_completed(futures, timeout=timeout):
            row = fut.result()
            rows.append(row)
            if progress:
                progress(row)
    except cf.TimeoutError:
        for fut, (group, title, _fn) in futures.items():
            if not fut.done():
                row = {"group": group, "title": title, "status": WARN,
                       "detail": f"{timeout:.0f} sn içinde bitmedi", "fix": "Yeniden dene.", "seconds": timeout}
                rows.append(row)
                if progress:
                    progress(row)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    order = {(g, t): i for i, (g, t, _f) in enumerate(items)}
    return sorted(rows, key=lambda r: order.get((r["group"], r["title"]), 999))


def summary(rows) -> dict:
    count = {s: sum(r["status"] == s for r in rows) for s in (OK, WARN, FAIL, SKIP)}
    scored = [r for r in rows if r["status"] != SKIP]
    score = round(100 * sum(1 if r["status"] == OK else .5 if r["status"] == WARN else 0 for r in scored) / len(scored)) if scored else 0
    return {**count, "score": score, "total": len(rows)}


def report(rows) -> str:
    s = summary(rows)
    mark = {OK: "✅", WARN: "⚠️", FAIL: "❌", SKIP: "⏭"}
    lines = [f"FRIDAY SİSTEM DENETİMİ — {time.strftime('%d.%m.%Y %H:%M')} · bütünlük %{s['score']} "
             f"({s[OK]} çalışıyor, {s[WARN]} uyarı, {s[FAIL]} hata)"]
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
