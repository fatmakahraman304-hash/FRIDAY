"""FRIDAY checks itself: "kendini kontrol et", "bir sorun var mı?", "neden çalışmıyor?".

Every check really tries the thing (reaches the model, opens the network, finds
the microphone …), each within a few seconds, all at once; the report says what
works, what does not, and the concrete fix for each problem.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import re

import concurrent.futures as cf
import importlib.util
import json
import os
import shutil
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PLUGIN = {
    "name": "self_check",
    "description": (
        "FRIDAY checks itself end to end: the AI model and API key, internet, microphone and speakers, disk space, "
        "memory file, plugins, Blender and its live link, key packages, recent errors, background watchers, smart home — each really tested, with a fix for "
        "every problem. Use for 'kendini kontrol et', 'sistem kontrolü', 'bir sorun var mı?', 'neden çalışmıyor?'; "
        "action=errors for 'son hataları göster', 'neden kapandı?', 'dün ne hata oldu?'."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "check (default) | errors — the last problems from FRIDAY's logbook "
                                                    "('son hataları göster', 'neden kapandı?') | full — the full SİSTEM DENETİMİ "
                                                    "page: every feature the user asked for really tried, with a percentage per feature area "
                                                    "('bütün özelliklerini denetle', 'her şey çalışıyor mu', 'sistem denetimini aç', "
                                                    "'özellikler yüzde kaç hazır', 'hangi özellik yüzde kaç')"},
        "self_contact": {"type": "STRING", "description": "Only to save, when the user says it: the name of THEIR OWN chat "
                                                          "(their own contact / 'Kayıtlı Mesajlar') the audit may send its "
                                                          "test message to ('denetim için kendime mesaj adım: Murat'). Never "
                                                          "another person."},
        "self_platform": {"type": "STRING", "description": "With self_contact: WhatsApp (default) or Telegram"},
    }},
}

OK, WARN, FAIL, SKIP = "✅", "⚠️", "❌", "⏭"


def check_model():
    from core import brains, gemini
    from memory.config_manager import get_gemini_key
    key = get_gemini_key() or os.environ.get("GEMINI_API_KEY", "")
    if not key and not brains.specs("fast"):
        return FAIL, "Yapay zekâ anahtarı yok", "FRIDAY'ı yeniden aç: açılışta Gemini anahtarı ekranı gelir (anahtar: aistudio.google.com)."
    t0 = time.monotonic()
    text = gemini.text("Reply with the single word: OK", tier=gemini.FAST, key=key)
    if text and text.strip().casefold() == "ok":
        return OK, f"Yapay zekâ yanıt veriyor ({(time.monotonic() - t0) * 1000:.0f} ms)", ""
    return FAIL, "Model kontrol yanıtı doğrulanamadı", "Ayarlarda seçili modelin bağlantısını, erişim bilgilerini ve kotasını kontrol et."


def check_internet():
    for host in ("generativelanguage.googleapis.com", "www.google.com"):
        try:
            with socket.create_connection((host, 443), timeout=4):
                return OK, "İnternet bağlantısı var", ""
        except OSError:
            continue
    return FAIL, "İnternete ulaşılamıyor", "Wi-Fi / kablo bağlantısını ve güvenlik duvarını kontrol et."


def check_audio():
    try:
        import sounddevice as sd
    except Exception as exc:
        return FAIL, "Ses sistemi yüklenemedi", f"Ses kütüphanesi (PortAudio) eksik: {str(exc)[:80]}"
    try:
        devs = sd.query_devices()
        ins = [d for d in devs if d.get("max_input_channels", 0) > 0]
        outs = [d for d in devs if d.get("max_output_channels", 0) > 0]
    except Exception as exc:
        return FAIL, "Ses aygıtları okunamadı", str(exc)[:120]
    if not ins:
        return FAIL, "Mikrofon bulunamadı", "Mikrofonu tak ya da Windows Ayarlar → Gizlilik → Mikrofon iznini aç."
    if not outs:
        return FAIL, "Hoparlör bulunamadı", "Ses çıkış aygıtını kontrol et."
    try:
        di, do = sd.default.device
        name_in = sd.query_devices(di)["name"] if di is not None and di >= 0 else ins[0]["name"]
        name_out = sd.query_devices(do)["name"] if do is not None and do >= 0 else outs[0]["name"]
    except Exception:
        name_in, name_out = ins[0]["name"], outs[0]["name"]
    return OK, f"Mikrofon: {name_in}; hoparlör: {name_out}", ""


def check_disk():
    free = shutil.disk_usage(ROOT).free / (1 << 30)
    if free < 2:
        return FAIL, f"Diskte çok az yer kaldı ({free:.1f} GB)", "Gereksiz dosyaları sil; 'diski temizle' diyebilirsin."
    if free < 10:
        return WARN, f"Disk yeri azalıyor ({free:.1f} GB)", "Yakında yer açmak iyi olur."
    return OK, f"Diskte {free:.0f} GB boş yer var", ""


def check_memory():
    from memory import memory_manager as mm
    try:
        if mm.MEMORY_PATH.exists():
            data = json.loads(mm.MEMORY_PATH.read_text(encoding="utf-8"))
            n = sum(len(v) for v in data.values() if isinstance(v, dict))
            from memory import memory_copies
            backup = f"{len(memory_copies.days())} günlük yedeği var" if memory_copies.days() else "yedeği var" if mm.BACKUP_PATH.exists() else "henüz yedeği yok (ilk kayıtta oluşur)"
            return OK, f"Hafıza sağlam: {n} bilgi, {backup}", ""
        return OK, "Hafıza henüz boş", ""
    except Exception as exc:
        return WARN, f"Hafıza dosyası okunamadı ({str(exc)[:60]})", "Hafıza klasöründeki ana dosyayı ve varsa yedek kopyayı kontrol et."


def check_plugins(registry=None):
    if registry is None:
        count = sum(1 for f in (ROOT / "plugins").glob("*.py") if not f.name.startswith("_"))
        return OK, f"{count} eklenti dosyası bulundu. Yükleme durumu masaüstü oturumunda denetlenir.", ""
    records = registry()
    # a user plugin nobody has approved yet is kept out on purpose: that is the gate working
    invalid = [r for r in records if not r["valid"] and "onayı yok" not in str(r.get("error") or "")]
    clash = [r for r in invalid if "çakışıyor" in str(r.get("error") or "")]
    if clash and len(clash) == len(invalid):
        names = ", ".join(r["file"] for r in clash[:5])
        return WARN, (f"Kullanıcı eklentileri klasöründe yerleşik araçla aynı adlı eski kopya: {names} "
                      "(yerleşik olan çalışıyor)"), "Eklenti yöneticisinden o eski kopyayı kaldırabilirsin."
    if invalid:
        names = ", ".join(r["file"] for r in invalid[:5])
        return WARN, f"{len(invalid)} eklenti yüklenemedi: {names}", "Ayrıntılar için eklenti yöneticisini aç."
    active = sum(1 for r in records if r["enabled"])
    return OK, f"{len(records)} eklenti yüklendi, {active} tanesi etkin", ""


def check_blender():
    try:
        from plugins import blender_studio
        exe = blender_studio.executable()
    except Exception:
        return WARN, "Blender bulunamadı", "İstersen 'Blender'ı kur' de."
    parts = [f"Blender bulundu"]
    try:
        from plugins import _blender_live as live
        parts.append("açık pencereye bağlı" if live.available() else "canlı bağlantı yok (Blender kapalı olabilir)")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        from plugins import _blender_knowledge as know
        parts.append("bilgi bankası hazır" if know.API.is_file() else "bilgi bankası ilk komutta kurulacak")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return OK, "; ".join(parts) + f" ({Path(exe).name})", ""


def check_packages():
    need = {"PyQt6": "PyQt6", "google.genai": "google-genai", "numpy": "numpy", "cv2": "opencv-python",
            "PIL": "pillow", "psutil": "psutil"}
    missing = [pkg for mod, pkg in need.items() if importlib.util.find_spec(mod.split(".")[0]) is None
               or (mod == "google.genai" and importlib.util.find_spec("google.genai") is None)]
    py = f"Python {sys.version_info.major}.{sys.version_info.minor}"
    if missing:
        return FAIL, f"{py}; eksik paketler: {', '.join(missing)}", f"Komut satırında: pip install {' '.join(missing)}"
    return OK, f"{py}; temel paketler tam", ""


NET_BLIP = re.compile(r"gaierror|getaddrinfo failed|Name or service not known|timed out|Temporary failure in name"
                      r"|ConnectionResetError|WinError 100(?:53|54|60)|RemoteDisconnected|Network is unreachable|No route to host"
                      r"|\bConnectError|\bConnectTimeout|\bReadTimeout|\bWriteTimeout|All connection attempts failed", re.I)


# The voice session being closed by Google after a quiet spell (1008 "client inactivity",
# 1011 deadline, a keepalive timeout) is routine: FRIDAY reconnects by herself.
from core.session_record import ROUTINE as SESSION_RESTART      # noqa: E402


def check_errors():
    from core import logbook
    # The window closing under the microphone loop is a shutdown, not a fault
    # (it was logged as one before that was fixed); it does not count.
    errs = [e for e in logbook.recent_errors(hours=24, limit=20)
            if "has been deleted" not in e]
    # A dropped internet connection (DNS lookup failed, timed out) is the network, not FRIDAY;
    # it is counted separately so a real fault is not lost among them.
    net = [e for e in errs if NET_BLIP.search(e)]
    restarts = [e for e in errs if SESSION_RESTART.search(e)]
    errs = [e for e in errs if not NET_BLIP.search(e) and not SESSION_RESTART.search(e)][-5:]
    if not errs:
        notes = []
        if net:
            notes.append(f"{len(net)} kısa internet kesintisi")
        if restarts:
            notes.append(f"{len(restarts)} kez ses oturumu kapanıp kendiliğinden yenilendi")
        if notes:
            return OK, "FRIDAY hatası yok; son 24 saatte " + ", ".join(notes), ""
        return OK, "Son 24 saatte kayda geçen hata yok", ""
    crashes = [e for e in errs if "ÇÖKME" in e]
    last = errs[-1][20:140]
    return (FAIL if crashes else WARN), f"Son 24 saatte {len(errs)} hata kaydı; en sonuncusu: {last}", \
        "Ayrıntı için 'son hataları göster' de."


NAMES = {"away": "siz-yokken takibi", "vigil": "mola notları", "sentinel": "çevre farkındalığı",
         "say_queue": "konuşma sırası"}


def check_watchers():
    from core import heartbeat
    st = heartbeat.status()
    started = {k: v for k, v in st.items() if v["age"] is not None or not v["ok"]}
    if not started:
        return OK, "Arka plan görevleri henüz başlamadı (oturum yeni ya da bağlı değil)", ""
    bad = [f"{NAMES.get(k, k)} ({v['why']})" for k, v in st.items() if not v["ok"]]
    if bad:
        return FAIL, "Duran arka plan görevi: " + ", ".join(bad), \
            "FRIDAY'ı yeniden başlat; tekrar ederse 'son hataları göster' de."
    return OK, f"{len(started)} arka plan görevi çalışıyor", ""


def check_home():
    from plugins import smart_home
    cfg = smart_home._cfg()
    if not (cfg.get("url") and cfg.get("token")):
        # No smart-home device is not a fault and not a success either: it is skipped,
        # so it neither lowers nor fakes the smart-home score.
        return SKIP, "Akıllı ev bağlı değil (isteğe bağlı; cihaz kurulunca denetlenir)", ""
    try:
        n = len(smart_home._states())
        return OK, f"Home Assistant bağlı, {n} cihaz/sensör", ""
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code == 401:
            return FAIL, "Home Assistant jetonu reddedildi", "Ayarlar → Bağlantılar → Akıllı ev: yeni jeton yapıştır."
        return FAIL, f"Home Assistant'a ulaşılamıyor ({str(getattr(exc, 'reason', exc))[:60]})", \
            "Home Assistant açık mı, bilgisayar aynı ağda mı?"


def openings(limit: int = 10) -> tuple[list[float], int]:
    """(seconds from the first line to "listening", newest first, for the runs that got there; how many of the runs before this one died)."""
    from core import session_record as sr
    now, took, died = sr.this_run()[0], [], 0
    for path in reversed(sr.sessions()[-limit:]):
        rows = sr.read(path)
        start = next((r["t"] for r in rows if r.get("kind") == "start"), None)
        ready = next((r["t"] for r in rows if r.get("kind") == "phase" and r.get("phase") == "çalışma"), None)
        if start is not None and ready is not None:
            took.append(ready - start)
        if path != now and rows and not sr.closed_properly(rows):
            died += 1
    return took, died


def check_opening():
    from core import app_updater, boot_watch
    if boot_watch.SAFE:
        return WARN, "Güvenli açılıştayım: son iki açılış yarıda kalmıştı", "Kapatıp aç; yine olursa 'son hataları göster' de."
    if (app_updater.ROOT / ".aether-update.lock").exists():
        return WARN, "Yarım kalmış bir güncelleme kaydı var", "FRIDAY'ı kapatıp aç; kendisi toparlar."
    took, died = openings()
    if died >= 3:
        return WARN, f"Son açılışların {died} tanesi düzgün kapanmadan bitmiş", "'Son hataları göster' de; elektrik kesintisi ya da görev yöneticisiyle kapatma da böyle görünür."
    if not took:
        return OK, "Açılış süresi henüz ölçülmedi", ""
    usual = sorted(took[1:])[len(took[1:]) // 2] if len(took) > 3 else 0
    if usual and took[0] > max(20, usual * 2.5):
        return WARN, f"Açılış yavaşladı: {took[0]:.0f} saniye (genelde {usual:.0f})", "İnternet yavaş olabilir ya da bilgisayar yeni açılmıştır; sürerse söyle."
    return OK, f"Açılış {took[0]:.0f} saniyede dinlemeye geçiyor", ""


CHECKS = (("Yapay zekâ", check_model), ("İnternet", check_internet), ("Ses", check_audio), ("Disk", check_disk),
          ("Hafıza", check_memory), ("Eklentiler", check_plugins), ("Blender", check_blender), ("Paketler", check_packages),
          ("Hata kaydı", check_errors), ("Arka plan", check_watchers), ("Akıllı ev", check_home), ("Açılış", check_opening))


def run_checks(timeout: float = 12.0, registry=None) -> list[tuple[str, str, str, str]]:
    out = []
    pool = cf.ThreadPoolExecutor(max_workers=len(CHECKS))       # not a `with`: a hung check must not be waited for
    futs = {(pool.submit(fn, registry) if fn is check_plugins else pool.submit(fn)): label for label, fn in CHECKS}
    done, _pending = cf.wait(futs, timeout=timeout)
    for fut, label in futs.items():
        if fut in done:
            try:
                mark, text, fix = fut.result()
            except Exception as exc:
                mark, text, fix = WARN, f"kontrol edilemedi ({str(exc)[:80]})", ""
        else:
            mark, text, fix = WARN, "zamanında yanıt vermedi", "Biraz sonra tekrar dene."
        out.append((label, mark, text, fix))
    pool.shutdown(wait=False, cancel_futures=True)
    order = [label for label, _ in CHECKS]
    return sorted(out, key=lambda r: order.index(r[0]))


def errors_report() -> str:
    from core import logbook
    errs = logbook.recent_errors(hours=72, limit=20)
    if not errs:
        return f"Son 3 günde günlükte hata yok. (Günlük: {logbook.path()})"
    return (f"Günlükteki son hatalar (en yenisi en altta; dosya: {logbook.path()}):\n" + "\n".join(errs) +
            "\n(Kullanıcıya teknik ayrıntıya boğmadan anlat: ne bozuldu, ne zaman, büyük ihtimalle neden, ne yapılmalı.)")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        action = str((parameters or {}).get("action") or "").lower()
        contact = str((parameters or {}).get("self_contact") or "").strip()
        if contact:
            from memory import config_manager as cm
            platform = str((parameters or {}).get("self_platform") or "WhatsApp").strip() or "WhatsApp"
            cm.save_plugin_config("system_audit", {"self_contact": contact[:80], "self_platform": platform[:20]})
            return (f"Kaydedildi: sistem denetimi deneme mesajını yalnız {platform}'taki kendi sohbetine "
                    f"('{contact[:80]}') gönderecek.")
        if action == "full":
            if player is not None and hasattr(player, "show_audit"):
                player.show_audit(True)
                return ("[started] Sistem denetimi ekranda başladı: istediği her özellik, çalışma ortamı, 12 bileşen ve bütün kod "
                        "deneniyor. Kullanıcıya sonuçların ekranda tek tek geldiğini, kırmızı satırların altında çözümün yazdığını söyle.")
            from core import system_audit
            return system_audit.report(system_audit.run(registry=getattr(player, "get_plugins", None)))
        if action == "errors":
            report = errors_report()
            if player is not None and hasattr(player, "show_content"):
                player.show_content("FRIDAY günlüğü — son hatalar", report)
            return report
        rows = run_checks(registry=getattr(player, "get_plugins", None))
        lines = [f"{mark} {label}: {text}" + (f"\n    → {fix}" if fix else "") for label, mark, text, fix in rows]
        bad = [r for r in rows if r[1] in (WARN, FAIL)]
        head = "Denetlenen bileşenlerde sorun bulunmadı." if not bad else f"{len(bad)} konuda sorun var."
        report = head + "\n" + "\n".join(lines)
        if player is not None and hasattr(player, "show_content"):
            player.show_content("FRIDAY öz-denetim", report)
        return report + "\n(Kullanıcıya kısaca söyle: önce sorunları ve çözümlerini, sonra hangi kontrollerin başarılı olduğunu belirt.)"
    except Exception as exc:
        return f"Öz-denetim yapılamadı: {exc}"
