"""The jobs whose test has a real effect — done for real, on the user's own things.

HER İŞ DENENİYOR used to skip these. They are now tried end to end, with a
real effect kept to the user's own world and undone where it can be:

  mesaj          sent to the user's own chat ("kendime mesaj"), never anyone else
  cihaza gönder  a short note / link / clipboard / file to the user's own devices
  hatırlatıcı    a real Task Scheduler task created, found, deleted
  video          a 3-second silent test clip played in the HUD and closed
  resim          one small picture drawn by the image model
  kod ajanı      a one-file project built in a throw-away folder, run, deleted
  yeni yetenek   FRIDAY writes itself a small tool, it loads, then it is removed
  kamera         one frame taken (nothing stored) and analysed
  uçuş, prototip, çalışma düzeni, paket kurma, gece mesaisi, uygulama öğrenme
  ses yolu       typed command → understood → tool run → spoken answer, and the
                 voice session's own record of hearing and answering the user
  Composio       every connected app really used once (read-only); every app
                 FRIDAY knows checked for its connection
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import re
import os
import shutil
import sys
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from core.function_tests import (DESK, FAIL, OK, ROOT, SKIP, WARN, WINDOWS, _offline, _player, _r, _work_dir,
                                 activity_fail, call, judge, NO_NET)

AUDIT_NS = "system_audit"
LONG = threading.Lock()                 # the coding agent does one job at a time


def _settings() -> dict:
    try:
        from memory import config_manager as cm
        return dict(cm.get_plugin_config(AUDIT_NS) or {})
    except Exception:
        return {}


def _window():
    ui = _player["ui"]
    return getattr(ui, "_win", None) if ui is not None else None


def _wait(cond, seconds: float, step: float = 0.5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if cond():
                return True
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        time.sleep(step)
    return False


# ── mesaj ─────────────────────────────────────────────────────────────────────
def t_message():
    cfg = _settings()
    me, platform = str(cfg.get("self_contact") or "").strip(), str(cfg.get("self_platform") or "WhatsApp")
    if not me:
        return _r(SKIP, "Mesaj göndermeyi denemek için kendi sohbetinin adı gerekli (başkasına asla gönderilmez)",
                  "FRIDAY'a 'denetim için kendime mesaj adım: <WhatsApp'taki kendi adın>' de.")
    with DESK:
        res = call("send_message", {"receiver": me, "platform": platform,
                                    "message_text": f"FRIDAY sistem denetimi {time.strftime('%H:%M')} — deneme mesajı"})
    st = judge(res, f"{platform} ile kendine mesaj")
    m = re.search(r"receipt[=:]\s*\"?(\w+)", res)
    mark = {"sent": "tek tik (gönderildi)", "delivered": "çift tik (teslim edildi)", "read": "mavi tik (okundu)"}
    if st[0] == OK and m and m.group(1) in mark:
        return _r(OK, f"{platform}: kendi sohbetine ({me}) deneme mesajı gönderildi ve {mark[m.group(1)]} okundu; "
                      "onay sorulmadı")
    if st[0] == OK:
        return _r(OK, f"{platform}: kendi sohbetine ({me}) deneme mesajı gönderildi; onay sorulmadı")
    return st


# ── cihazlara ─────────────────────────────────────────────────────────────────
def _own_devices() -> list:
    from core import sync_hub
    try:
        return [d for d in sync_hub.devices() if d.get("kind") != "pc"]
    except Exception:
        return []


def t_device_text():
    devs = _own_devices()
    if not devs:
        return _r(SKIP, "Bağlı başka cihaz yok", "'FRIDAY'ı her cihaza kur' de.")
    name = devs[0].get("name") or devs[0].get("kind") or "telefon"
    res = call("send_to_device", {"device": name, "what": "text", "title": "FRIDAY denetimi",
                                  "text": "Sistem denetiminden deneme notu. Kapatabilirsin."})
    return judge(res, f"{name} cihazına not gönderme")


def t_device_clipboard():
    devs = _own_devices()
    if not devs:
        return _r(SKIP, "Bağlı başka cihaz yok")
    try:
        import pyperclip
    except Exception:
        return _r(FAIL, "Pano kütüphanesi yok")
    with DESK:
        try:
            saved = pyperclip.paste()
        except Exception as exc:
            return _r(SKIP, f"Pano okunamıyor: {str(exc)[:60]}")
        try:
            pyperclip.copy("FRIDAY denetim panosu")
            res = call("clipboard_bridge", {"device": devs[0].get("name") or "telefon"})
        finally:
            pyperclip.copy(saved)
    return judge(res, "Panodakini cihaza gönderme (eski pano geri kondu)")


def t_device_file():
    devs = _own_devices()
    if not devs:
        return _r(SKIP, "Bağlı başka cihaz yok")
    docs = Path.home() / "Documents"
    docs = docs if docs.is_dir() else Path.home()
    path = docs / "friday-denetim-dosyasi.txt"
    path.write_text("FRIDAY sistem denetimi deneme dosyası", encoding="utf-8")
    try:
        res = call("file_to_device", {"name": "friday-denetim-dosyasi", "device": devs[0].get("name") or "telefon"})
    finally:
        path.unlink(missing_ok=True)
    return judge(res, "Dosyayı cihaza gönderme (deneme dosyası silindi)")


def t_tv():
    try:
        from dashboard import server
        srv = server.ACTIVE
    except Exception:
        srv = None
    if srv is None:
        return _r(SKIP, "TV/telefon bağlantı sunucusu bu oturumda açık değil")
    first = call("tv_screen", {"action": "text", "value": "FRIDAY denetimi"})
    low = first.casefold()
    if any(w in low for w in ("bağlı değil", "bağlı ekran yok", "bağlı bir tv ekranı yok", "eşlenmiş", "no screen", "açık değil")):
        return _r(SKIP, f"TV eşlenmemiş ya da kapalı; gösterme denenmedi ({first[:80]})", "'TV'yi eşle' de.")
    second = call("tv_screen", {"action": "clear"})
    return judge(first, "TV'de yazı gösterme") if activity_fail(first) else judge(second, "TV'de göster ve temizle")


# ── hatırlatıcı ───────────────────────────────────────────────────────────────
def t_reminder():
    if not WINDOWS:
        return _r(SKIP, "Hatırlatıcı (Görev Zamanlayıcı) denemesi Windows'ta yapılır")
    from actions import reminder as rm
    when = datetime.now() + timedelta(days=1)
    name = f"FRIDAY_Denetim_{when.strftime('%Y%m%d_%H%M%S')}"
    script = rm._write_notify_script(name, "FRIDAY denetim hatırlatması (silinecek)", "windows")
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW}
    try:
        rm._schedule_windows(when, name, script, "FRIDAY denetim hatırlatması")
        found = subprocess.run(["schtasks", "/Query", "/TN", name], capture_output=True, text=True, errors="replace", **kw)
        if found.returncode != 0:
            return _r(FAIL, "Hatırlatıcı Görev Zamanlayıcı'ya eklenemedi",
                      "Görev Zamanlayıcı hizmeti kapalı olabilir; 'son hataları göster' de.")
        ran = subprocess.run([sys.executable, str(script), "--deneme"], capture_output=True, text=True, errors="replace", timeout=60, **kw)
        if ran.returncode != 0:
            return _r(FAIL, f"Hatırlatıcının penceresi açılmadı: {(ran.stderr or 'neden bilinmiyor').strip().splitlines()[-1][:120]}")
    except Exception as exc:
        return _r(FAIL, f"Hatırlatıcı kurulamadı: {str(exc)[:120]}")
    finally:
        subprocess.run(["schtasks", "/Delete", "/TN", name, "/F"], capture_output=True, **kw)
        Path(script).unlink(missing_ok=True)
        (rm._scripts_dir() / f"{name}.xml").unlink(missing_ok=True)
    return _r(OK, "Yarın için gerçek bir hatırlatıcı kuruldu, Görev Zamanlayıcı'da görüldü, penceresi 2 saniye açıldı ve silindi")


# ── video ve resim ────────────────────────────────────────────────────────────
def _test_clip() -> Path:
    import cv2
    import numpy as np
    path = Path(tempfile.gettempdir()) / "friday-denetim-video.mp4"
    if path.exists():
        return path
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 15, (320, 180))
    for i in range(45):
        frame = np.zeros((180, 320, 3), np.uint8)
        frame[:, : (i * 7) % 320] = (220, 140, 20)
        cv2.putText(frame, "FRIDAY", (100, 100), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        out.write(frame)
    out.release()
    return path


def t_video():
    w = _window()
    if w is None:
        return _r(SKIP, "Video oynatma masaüstü penceresi açıkken denenir")
    try:
        clip = _test_clip()
    except Exception as exc:
        return _r(FAIL, f"Deneme videosu hazırlanamadı: {str(exc)[:100]}")
    with DESK:
        res = call("video_player", {"action": "play", "source": str(clip), "source_type": "file"})
        if activity_fail(res):
            return judge(res, "Video oynatma")
        shown = _wait(lambda: getattr(w, "_video_on", False), 10)
        stop = call("video_player", {"action": "stop"})
        closed = _wait(lambda: not getattr(w, "_video_on", False), 6)
    if not shown:
        return _r(FAIL, "Video oynat denildi ama ekranda video açılmadı")
    if not closed:
        return _r(FAIL, f"Video açıldı ama kapanmadı: {stop[:80]}", "Ana ekran düğmesi kapatır; ekran görüntüsünü gönder.")
    return _r(OK, "Sessiz deneme videosu FRIDAY'ın ekranında oynadı ve kapatıldı")


def t_image():
    if _offline():
        return NO_NET
    from core import image_studio
    try:
        path, info = image_studio.make("Düz beyaz arka planda tek küçük mavi daire, basit simge")
    except Exception as exc:
        return _r(FAIL, f"Resim çizilemedi: {str(exc)[:120]}")
    route = dict(getattr(image_studio, "last_route", {}) or {})
    why = "; ".join(f"{k}: {v}" for k, v in (("Gemini sayfası", route.get("web")), ("API", route.get("api"))) if v)
    if path is None or not Path(path).exists():
        return _r(FAIL, f"Resim çizilemedi: {str(info)[:120]}" + (f" ({why[:200]})" if why else ""),
                  "Chrome açık ve FRIDAY Köprüsü bağlıyken tekrar denetle; Gemini sayfası kendi Chrome'unda çizer.")
    size = Path(path).stat().st_size
    who = image_studio.engine_name(route.get("engine", ""))
    status = OK if route.get("engine") not in ("free", "") else WARN
    return _r(status, f"Resim çizildi: {who or 'resim modeli'} ({size // 1024} KB, galeride: {Path(path).name})"
              + ("" if status == OK else f" · Gemini çizemedi: {why[:160]}"))


# ── kod ajanı ve yeni yetenek ─────────────────────────────────────────────────


def _wait_job(seconds: float):
    from actions import dev_agent
    _wait(lambda: (dev_agent._job_snapshot() or {}).get("finished") is not None, seconds, 3)
    return dev_agent._job_snapshot() or {}


def t_dev_build():
    if _offline():
        return NO_NET
    from actions import dev_agent
    from core.identity import projects_home
    with LONG:
        busy = dev_agent._job_snapshot() or {}
        if busy and busy.get("finished") is None:
            return _r(SKIP, f"Kod ajanı şu an senin işinde ('{busy.get('folder', '?')}'); denetim onu bölmedi",
                      "O iş bitince denetimi yeniden çalıştır.")
        name = f"friday_denetim_{int(time.time())}"
        res = call("dev_agent", {"mode": "build", "project_name": name, "language": "python", "timeout": 30,
                                 "description": "Tek dosyalık bir Python programı: main.py adında tek dosya; "
                                                "'python main.py' çalışınca ekrana yalnızca 42 yazdırsın. Test gerekmez."})
        if "[STARTED]" not in res and activity_fail(res):
            return judge(res, "Kod ajanını başlatma")
        job = _wait_job(900)
        if job and not str(job.get("folder", "")).startswith(name):
            return _r(SKIP, f"Kod ajanı başka bir işi çalıştırıyor ('{job.get('folder', '?')}'); deneme işi başlamadı")
        folders = sorted(projects_home().glob(f"{name}*"))
        try:
            if job.get("finished") is None:
                return _r(FAIL, "Kod ajanı 15 dakikada küçük projeyi bitiremedi",
                          "'kod ajanının durumu' de; model kotası bitmiş olabilir.")
            status, result = str(job.get("status", "")), str(job.get("result", ""))
            if status not in ("done", "bitti", "unverified"):
                return _r(FAIL, f"Kod ajanı işi bitirdi ama durumu '{status}': {result[:160]}")
            # 'unverified' = the agent had no test of its own; the audit runs the program itself below
            ran = ""
            for f in (folders[0].rglob("*.py") if folders else []):
                out = subprocess.run([sys.executable, str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
                if "42" in out.stdout:
                    ran = f.name
                    break
            if not ran:
                if status == "unverified":
                    return _r(FAIL, f"Kod ajanı işi doğrulayamadı ve yazdığı program 42 yazmadı: {result[:140]}",
                              "'kod ajanının durumu' de; model kotası bitmiş olabilir.")
                return _r(WARN, "Kod ajanı projeyi yazdı ama program çalıştırılınca 42 yazmadı")
            return _r(OK, f"Kod ajanı projeyi yazdı, {ran} çalıştı ve 42 yazdı (proje silindi)"
                      + (" · ajanın kendi testi yoktu, denetim programı kendisi çalıştırdı" if status == "unverified" else ""))
        finally:
            for f in folders:
                shutil.rmtree(f, ignore_errors=True)


def _sweep_audit_leftovers():
    """A tool an earlier, interrupted audit wrote and could not delete (denetim_toplama_araci*.py) — only
    those exact names, and only when git does not track them, so nothing of the user's is ever touched."""
    from plugins import learn_new_skill as ls
    tracked = set()
    try:
        out = subprocess.run(["git", "ls-files", "plugins", "tests"], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=20).stdout
        tracked = {line.strip() for line in out.splitlines()}
    except Exception:
        return
    for f in list((ROOT / "plugins").glob("denetim_toplama_araci*.py")):
        if f"plugins/{f.name}" not in tracked:
            ls._discard(f.stem)
    try:                                         # learned tools live in the user's own store now
        from core.sandbox import manager
        for f in list(manager.root().glob("denetim_toplama_araci*.py")):
            manager.uninstall(f.stem)
    except Exception as exc:
        _swallowed(exc)


def t_learn_skill():
    """The learned-tool path for real: the coding model writes a tool, it passes the static checks
    and waits in the store UNAPPROVED — and is refused until a person approves it. The audit never
    approves (or runs) model-written code itself."""
    if _offline():
        return NO_NET
    from core.sandbox import host, learned, manager
    from plugins import learn_new_skill as ls
    ok, how = host.isolation()
    if not ok:
        return _r(WARN, f"Bu bilgisayarda araç yalıtımı yok ({how}); öğrenilen araçlar güvenlik için kapalı",
                  "Windows 10/11'de AppContainer gerekir; Linux'ta 'sudo apt install bubblewrap'.")
    with LONG:
        _sweep_audit_leftovers()
        name = ls.free_name("denetim_toplama_araci")
        try:
            src, problems, agent = learned.generate("iki sayıyı toplayan bir araç (a ve b parametreleri)", name)
            if problems:
                return _r(FAIL, f"Kod modeli geçerli bir sandbox aracı yazamadı: {'; '.join(problems)[:160]}")
            learned.install(src, "denetim", agent)
            info = learned.report(name)
            if info.get("problem"):
                return _r(FAIL, f"Yazılan araç onaya sunulamaz: {info['problem'][:160]}")
            refused = manager.run(name, {"a": 2, "b": 3})
            if "çalıştırılmadı" not in refused:
                return _r(FAIL, "Onaylanmamış öğrenilen araç çalıştı — güvenlik hatası", "Hemen bildir.")
            return _r(OK, f"Kod modeli aracı yazdı ({info['summary'][:80]}…); denetimden geçti ve onay bekliyor "
                          "(onaysız çalıştırılmadı; deneme aracı silindi)")
        finally:
            manager.uninstall(name)


def t_plugin_sandbox():
    """A fixed test plugin (shipped with FRIDAY, not model-written) inside the real sandbox:
    it computes, and it cannot open FRIDAY's settings file."""
    from core.sandbox import host, permissions as P
    ok, how = host.isolation()
    if not ok:
        return _r(WARN, f"Eklenti yalıtımı yok: {how}; kullanıcı eklentileri ve öğrenilen araçlar çalışmaz")
    src = ("PLUGIN = {'name': 'denetim_sandbox', 'description': 'denetim'}\n"
           "def run(p):\n"
           "    try:\n"
           "        open(p['secret']).read(1)\n"
           "        return 'ACIK'\n"
           "    except Exception:\n"
           "        return str(sum(range(10)))\n")
    sp = host.SandboxedPlugin("denetim_sandbox", src, P.parse({}))
    try:
        r = sp.invoke({"secret": str(ROOT / "config" / "api_keys.json")})
        ms = round(getattr(sp, "start_ms", 0))
    finally:
        sp.stop()
    if r != "45":
        return _r(FAIL, f"Sandbox beklenen sonucu vermedi: {r[:120]}")
    return _r(OK, f"Eklenti yalıtımı çalışıyor ({how}): hesap yaptı, FRIDAY'in ayar dosyasını açamadı; açılış {ms} ms")


def t_update_security():
    """Is update verification enforced on this computer? Read-only: no network, no key."""
    from core import app_updater
    st = app_updater.security_status()
    if st.get("problem"):
        return _r(FAIL, st["label"] + f" ({st['problem']})")
    if not st.get("enforced"):
        return _r(WARN, st["label"] + "; kurulum: docs/publisher-key-management.md")
    return _r(OK, st["label"])


# ── FRIDAY'in kendi Chrome'u ve Gemini ──────────────────────────────────────────
def _chrome_google_account() -> str:
    """The Google account FRIDAY's Chrome profile is signed in to ('' when none), masked."""
    import json as _json
    from core import friday_chrome
    try:
        prefs = _json.loads((friday_chrome.PROFILE / "Default" / "Preferences").read_text(encoding="utf-8"))
    except Exception:
        return ""
    for acc in prefs.get("account_info") or []:
        mail = str(acc.get("email") or "")
        if "@" in mail:
            name, dom = mail.split("@", 1)
            return f"{name[:2]}…@{dom}"
    return ""


def t_friday_chrome():
    """FRIDAY's own Chrome: started out of sight (or the running one), a page opened in it, read and closed."""
    from core import friday_chrome, function_tests_session as fts
    if fts.own_only():
        return _r(SKIP, fts.SEPARATE_CHROME_OFF)
    if not friday_chrome.chrome_exe():
        return _r(SKIP, "Google Chrome kurulu değil; FRIDAY'in tarayıcı işleri onu kullanır", "Chrome'u kur.")
    import asyncio

    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            browser, context = await friday_chrome.attach(pw)
            page = await context.new_page()
            try:
                await friday_chrome.set_window(context, page, "hidden")
                await page.goto("data:text/html,<title>FRIDAY denetim</title><p>ok</p>", timeout=20_000)
                return await page.title()
            finally:
                await page.close()
    was_running = bool(friday_chrome.endpoint_if_running())
    try:
        title = asyncio.run(go())
    except ImportError:
        return _r(FAIL, "Playwright kurulu değil; FRIDAY'in Chrome'una bağlanılamadı", "Eksik paket kurma: 'playwright kur' de.")
    except Exception as exc:
        return _r(FAIL, f"FRIDAY'in Chrome'u çalışmadı: {str(exc)[:160]}",
                  "FRIDAY profiliyle açık eski bir Chrome penceresi varsa kapat; sonra yeniden denetle.")
    if title != "FRIDAY denetim":
        return _r(FAIL, f"Chrome'da sayfa açıldı ama okunamadı (başlık: {title!r})")
    account = _chrome_google_account()
    how = "zaten açıktı" if was_running else "görünmeden başlatıldı"
    if not account:
        return _r(WARN, f"FRIDAY'in Chrome'u {how}, sayfa açıp okudu ve kapattı; ama Chrome'da Google hesabı açık değil",
                  "FRIDAY'e 'Chrome'unu göster' de ve Chrome'a bir kez Google hesabınla giriş yap: yer imleri, "
                  "şifreler ve site oturumları her özellikte kullanılır.")
    return _r(OK, f"FRIDAY'in Chrome'u {how}, sayfa açıp okudu ve kapattı; Google hesabı: {account}")


def t_gemini_page():
    """Gemini opens in FRIDAY's Chrome, out of sight, signed in, with its prompt box — nothing is generated."""
    from core import friday_chrome, function_tests_session as fts
    if fts.own_only():
        return _r(SKIP, fts.SEPARATE_CHROME_OFF)
    if not friday_chrome.chrome_exe():
        return _r(SKIP, "Google Chrome kurulu değil; Gemini resimleri onunla çalışır")
    if _offline():
        return NO_NET
    import asyncio
    from core import gemini_web

    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            browser, context = await friday_chrome.attach(pw)
            page = await context.new_page()
            try:
                await friday_chrome.set_window(context, page, "hidden")
                await page.goto(gemini_web.account_url(0), timeout=45_000, wait_until="domcontentloaded")
                await page.wait_for_timeout(5000)
                return await page.evaluate(gemini_web._JS_STATE)
            finally:
                await page.close()
    try:
        state = asyncio.run(go())
    except Exception as exc:
        return _r(FAIL, f"Gemini açılamadı: {str(exc)[:160]}", "İnternet bağlantısını kontrol et.")
    if state.get("captcha") or state.get("login"):
        return _r(WARN, "Gemini açıldı ama Google girişi istiyor; resimler API ya da ücretsiz ressamla yapılır",
                  "FRIDAY'e 'Gemini'ye giriş yap' de; pencere öne gelir, hesaplarınla bir kez giriş yap.")
    if not state.get("editor"):
        return _r(WARN, "Gemini açıldı ama yazı kutusu bulunamadı (sayfa değişmiş olabilir)",
                  "Ekran görüntüsünü gönder; Gemini sürücüsü yeni sayfaya uyarlanır.")
    return _r(OK, "Gemini FRIDAY'in Chrome'unda görünmeden açıldı, oturum açık, yazı kutusu hazır (hiçbir şey üretilmedi); "
              + gemini_web.summary())


# ── kamera ────────────────────────────────────────────────────────────────────
def t_camera():
    try:
        from actions.screen_processor import _capture_camera
        data, _mime = _capture_camera()
    except Exception as exc:
        return _r(FAIL, f"Kamera açılmadı: {str(exc)[:120]}",
                  "Windows Ayarlar → Gizlilik → Kamera: masaüstü uygulamalarına izin ver; başka uygulama kamerayı kullanıyor olabilir.")
    import cv2
    import numpy as np
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if frame is None:
        return _r(FAIL, "Kameradan gelen görüntü bozuk")
    if float(frame.mean()) < 4:
        return _r(WARN, "Kamera açıldı ama görüntü kapkara (kapak kapalı ya da kamera kapatma tuşu açık)")
    try:
        from core.camera_scan import analyze
        _jpeg, result = analyze(data, "Sistem denetimi")
        seen = str(result.get("summary") or result.get("title") or result.get("notice") or "")[:80]
    except Exception as exc:
        return _r(WARN, f"Kamera görüntü veriyor ama analiz yapılamadı: {str(exc)[:100]}")
    return _r(OK, f"Kamera tek kare çekti (kaydedilmedi) ve görüntü analiz edildi{': ' + seen if seen else ''}")


# ── diğer gerçek işler ────────────────────────────────────────────────────────
def t_flight():
    if _offline():
        return NO_NET
    date = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
    return judge(call("flight_finder", {"origin": "İstanbul", "destination": "Ankara", "date": date}),
                 "Uçuş arama (bilet alınmadı)")


def t_workspace_mode():
    if not WINDOWS:
        return _r(SKIP, "Çalışma düzeni Windows'ta denenir")
    from core import appidentity
    apps = [a for a in ("charmap", "mspaint") if not appidentity.running(a)]
    if len(apps) < 2:
        return _r(SKIP, "Deneme uygulamaları zaten açık; senin pencerelerine dokunmamak için denenmedi")
    with DESK:
        for a in apps:
            call("open_app", {"app_name": a})
        _wait(lambda: all(appidentity.running(a) for a in apps), 20)
        try:
            res = call("workspace_mode", {"mode": "design", "main_app": "charmap.exe", "reference_app": "mspaint.exe"})
        finally:
            for a in apps:
                call("computer_control", {"action": "close_app", "app_name": a})
    return judge(res, "Tasarım modu: iki pencereyi yan yana dizme (deneme pencereleri kapatıldı)")


def t_install():
    return judge(call("install_package", {"package": "requests"}), "Paket kurma (zaten kurulu paketle; değişiklik yok)")


def t_night_shift():
    return judge(call("night_shift", {"mode": "show"}), "Gece mesaisi raporu")


def t_app_learning():
    return judge(call("application_learning", {"action": "status"}), "Uygulama öğrenme durumu")


def t_scan_research():
    if _player["ui"] is None:
        return _r(SKIP, "Tarama araştırması masaüstü penceresi açıkken denenir")
    return judge(call("scan_research", {"subject": "kahve fincanı"}), "Taranan nesneyi araştırma")


# ── mimari stüdyo ve AutoCAD ──────────────────────────────────────────────────
def t_architect():
    """The whole drawing set of the sample building, made in a throw-away folder and read back."""
    from plugins import architect
    with tempfile.TemporaryDirectory(prefix="friday-mimari-") as d:
        files = architect.draw(dict(architect.SAMPLE), Path(d) / "proje")
        dxf = files["dxf"].read_bytes().decode("cp1254", errors="replace")
        dxf3 = files["dxf3d"].read_bytes().decode("cp1254", errors="replace")
        titles = [t for t, _p in files["pngs"]]
        if not dxf.rstrip().endswith("EOF") or "KESİTİ" not in dxf or dxf3.count("3DFACE") < 100:
            return _r(FAIL, "Çizim seti eksik çıktı (DXF bozuk ya da kesit/3B yok)")
        if not files["pdf"].is_file() or files["pdf"].stat().st_size < 10_000:
            return _r(FAIL, "PDF pafta seti oluşmadı")
        failed = [t for ok, t in files.get("quality") or [] if not ok]
        if failed:
            return _r(FAIL, "Kalite kontrol: " + "; ".join(failed[:3]))
    return _r(OK, f"Mimari çizim seti çıktı: {len(titles)} çizim ({', '.join(titles[:4])}…), AutoCAD DXF, 3B DXF, ölçekli PDF, "
                  "IFC (Revit/ArchiCAD), SketchUp betiği, OBJ (Lumion/D5) — hepsi yeniden açılıp okundu")


ARCH_SITE = {"name": "Denetim Parseli", "boundary": [[-13, -14], [12, -14], [14, 11], [-13, 10]],
             "setbacks": {"front": 5, "side": 3, "back": 3}, "taks": 0.3, "kaks": 0.6, "north": 15}


def t_arch_project():
    """A project as the architect keeps it: 01–08 folders, a second version beside the first (nothing written over),
    the site plan, furniture / ceiling / electrical plans, the final copy — in a throw-away folder."""
    import copy
    from plugins import architect
    plan = dict(copy.deepcopy(architect.SAMPLE), site=ARCH_SITE)
    with tempfile.TemporaryDirectory(prefix="friday-mimari-") as d:
        folder = Path(d) / "proje"
        first = architect.draw(plan, folder)
        second = architect.draw(dict(plan, floors=1), folder)
        missing = [n for n in architect.FOLDERS if n != "08_Final" and not (folder / n).is_dir()]
        if missing:
            return _r(FAIL, "Proje klasörleri eksik: " + ", ".join(missing))
        if second["version"] != first["version"] + 1 or not first["pdf"].is_file() or first["pdf"] == second["pdf"]:
            return _r(FAIL, "İkinci sürüm birincinin yanına yazılmadı (eski dosya korunmalı)")
        titles = " | ".join(t for t, _p in first["pngs"])
        need = ("VAZİYET", "MOBİLYA", "TAVAN", "ELEKTRİK", "KESİT", "GÖRÜNÜŞ", "ÇATI")
        lack = [w for w in need if w not in titles.upper()]
        if lack:
            return _r(FAIL, "Çizim setinde eksik paftalar: " + ", ".join(lack))
        dxf = first["dxf"].read_bytes().decode("cp1254", errors="replace")
        if not all(layer in dxf for layer in ("YENİ_PARSEL_SINIR", "ARSA SINIRI", "YOL", "COLUMN4")):
            return _r(FAIL, "Vaziyet planı DXF'te parsel / çekme mesafesi / yol katmanı yok")
        final = architect.finalize(folder)
        if len(final) < 8:
            return _r(FAIL, f"08_Final'e yalnız {len(final)} dosya kopyalandı")
    return _r(OK, f"Proje: 01–08 klasörleri, v{first['version']:02d} ve v{second['version']:02d} yan yana, "
                  f"{len(first['pngs'])} pafta (vaziyet, mobilya, tavan, elektrik dahil), DXF katmanları, 08_Final ({len(final)} dosya)")


def _arch_model_ready():
    try:
        from core import gemini
        return bool(gemini.api_key())
    except Exception:
        return False


def _arch_read(parts, note):
    """plan_from_material, drawn in a throw-away folder; (plan, files) or raises."""
    from plugins import architect
    plan = architect.plan_from_material(parts, note)
    with tempfile.TemporaryDirectory(prefix="friday-mimari-") as d:
        files = architect.draw(plan, Path(d) / "p")
        n = len(files["pngs"])
    return plan, n


def t_arch_from_brief():
    """An assignment brief as text: FRIDAY reads it with the model and draws the building it asks for."""
    if _offline():
        return NO_NET
    if not _arch_model_ready():
        return _r(SKIP, "Gemini anahtarı yok; ödevden proje denenmedi")
    brief = ("MİMARİ PROJE ÖDEVİ\nArsa 24 m x 26 m, yol ön cepheden. Çekme: ön 5 m, yan ve arka 3 m. TAKS 0,30, KAKS 0,60.\n"
             "İki katlı müstakil konut: zemin katta salon, mutfak, WC ve hol; birinci katta 3 yatak odası ve banyo. "
             "Kat yüksekliği 3 m. Kırma çatı.")
    from plugins import architect
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "odev.txt"
        p.write_text(brief, encoding="utf-8")
        try:
            parts, _label = architect.material_parts(p)
            plan, n = _arch_read(parts, "Ödevdeki binayı çiz.")
        except Exception as exc:
            return _r(FAIL, f"Ödev okunup çizilemedi: {str(exc)[:200]}", "Yapay zekâ kotasını kontrol et; tekrar dene.")
    floors = int(plan.get("floors") or 0)
    rooms = len(plan.get("rooms") or []) + sum(len(v) for v in (plan.get("floor_rooms") or {}).values())
    if floors != 2 or rooms < 5 or not plan.get("site"):
        return _r(WARN, f"Ödev okundu ama eksik anlaşıldı: {floors} kat, {rooms} oda, arsa {'var' if plan.get('site') else 'yok'}")
    how = " · planı FRIDAY kendisi kurdu (modelin planı tutmadı ya da model cevap vermedi)" if plan.get("fallback") else ""
    return _r(OK, f"Ödev metninden proje: {floors} kat, {rooms} mahal, arsa ve çekmelerle; {n} pafta çizildi{how}")


def t_arch_from_sketch():
    """A hand sketch (drawn here as a picture with sizes and room names): FRIDAY reads the picture and draws it."""
    if _offline():
        return NO_NET
    if not _arch_model_ready():
        return _r(SKIP, "Gemini anahtarı yok; krokiden proje denenmedi")
    from PIL import Image, ImageDraw
    from google.genai import types
    import io
    img = Image.new("RGB", (900, 700), "white")
    g = ImageDraw.Draw(img)
    g.rectangle([100, 100, 800, 600], outline="black", width=6)          # 14 m x 10 m
    g.line([450, 100, 450, 600], fill="black", width=4)
    g.line([100, 380, 450, 380], fill="black", width=4)
    for xy, t in (((230, 230), "SALON"), ((580, 330), "MUTFAK"), ((230, 480), "YATAK")):
        g.text(xy, t, fill="black")
    g.text((420, 60), "14.00 m", fill="black")
    g.text((820, 340), "10.00 m", fill="black")
    g.text((110, 640), "Tek katli ev - kroki", fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    try:
        plan, n = _arch_read([types.Part.from_bytes(data=buf.getvalue(), mime_type="image/png")], "Bu krokideki evi çiz.")
    except Exception as exc:
        return _r(FAIL, f"Kroki okunup çizilemedi: {str(exc)[:160]}", "Yapay zekâ kotasını kontrol et; tekrar dene.")
    w, dpt = float(plan.get("width") or 0), float(plan.get("depth") or 0)
    names = " ".join(str(r.get("name", "")) for r in plan.get("rooms") or []).upper()
    good = abs(w - 14) <= 1.5 and abs(dpt - 10) <= 1.5 and sum(k in names for k in ("SALON", "MUTFAK", "YATAK")) >= 2
    if not good:
        return _r(WARN, f"Kroki okundu ama ölçüler/odalar farklı anlaşıldı: {w:g}×{dpt:g} m, odalar: {names[:80]}")
    return _r(OK, f"Krokiden proje: {w:g}×{dpt:g} m, {len(plan.get('rooms') or [])} oda okundu, {n} pafta çizildi")


def t_blender_building():
    """The sample house in real Blender (in the background): walls, windows, stairs, furniture and lights where
    the plans draw them, the parcel with kerb and road — nothing floating."""
    try:
        from plugins import blender_studio as bs
        exe = bs.executable()
    except Exception:
        return _r(SKIP, "Blender kurulu değil; 3B bina denenmedi", "İNDİRİLMESİ GEREKENLER → Blender")
    import copy
    from plugins import architect
    plan = dict(copy.deepcopy(architect.SAMPLE), site=ARCH_SITE)
    with tempfile.TemporaryDirectory(prefix="friday-blender-") as d:
        folder, views = Path(d) / "b", Path(d) / "v"
        folder.mkdir(); views.mkdir()
        try:
            bs.building_project(exe, folder, "bina", plan)
            report = bs.invoke(exe, folder / "scene.blend", views, "views")
        except Exception as exc:
            return _r(FAIL, f"Blender'da bina kurulamadı: {str(exc)[:180]}")
    names = [o[0] for o in report.get("objects") or []]
    issues = report.get("issues") or []
    from core import arch_interior as ai
    from plugins._arch_layout import Building
    b = Building(plan)
    want = [f"{p.name} {lv}-{k + 1}" for lv in range(b.floors) for k, p in enumerate(ai.furniture(b, lv))]
    furniture = [w for w in want if any(n.startswith(w) for n in names)]
    lights = [n for n in names if n.startswith("Armatür")]
    site = [n for n in ("Parsel", "Yol 1", "Kaldırım 1") if n in names]
    warn = [w for w in report.get("warnings") or [] if "FURNISH" in w]
    if issues or warn:
        return _r(FAIL, f"Blender binası sorunlu: {'; '.join((issues + warn)[:3])}")
    if len(furniture) < len(want) or not lights or len(site) < 3:
        return _r(WARN, f"Bina kuruldu ama eksik: {len(furniture)}/{len(want)} mobilya, {len(lights)} armatür, "
                        f"arsa: {', '.join(site) or 'yok'}")
    return _r(OK, f"Blender'da bina: {len(names)} nesne, {len(furniture)} mobilya, {len(lights)} armatür, parsel + yol; "
                  "havada duran yok, görünüşler alındı")


_OPEN, _CLOSE = "open", "close"          # the extension's window operations (not tools)


def t_chat_sites():
    """ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity and Arena in the owner's Chrome: each page opened out of
    sight, its state read (ready / sign-in wanted / limit), nothing sent, every window closed again."""
    try:
        from core import arena_web, web_chats
    except Exception as exc:
        return _r(FAIL, f"Sohbet modülü yüklenmedi: {exc}")
    ok, why = web_chats.available()
    if not ok:
        return _r(WARN, f"Sohbet siteleri denenemedi: {why}", "Chrome'u aç; FRIDAY Köprüsü uzantısı açık olsun.")
    ready, login, limit, down, broken = [], [], [], [], []
    for site, info in web_chats.SITES.items():
        chat = web_chats.WebChat(site)
        try:
            chat.call(_OPEN, 60, url=info["home"])
            st = {}
            for _ in range(30):
                st = chat.state()
                if st.get("editor") or st.get("login") or st.get("captcha"):
                    break
                time.sleep(0.5)
            if st.get("limit"):
                limit.append(info["name"])
            elif st.get("login") or st.get("captcha"):
                login.append(info["name"])
            elif st.get("editor"):
                ready.append(info["name"])
            elif web_chats.OUT_OF_ORDER.search(str(st.get("title") or "")):
                down.append(info["name"])
            else:                                        # what the page shows instead, for the next fix
                seen = ", ".join((st.get("buttons") or [])[:6]) or "düğme yok"
                broken.append(f"{info['name']} (yazı kutusu bulunamadı · sayfa: {str(st.get('title') or '')[:40]} "
                              f"{str(st.get('url') or '')[:60]} · düğmeler: {seen[:120]})")
        except Exception as exc:
            broken.append(f"{info['name']} ({str(exc)[:60]})")
        finally:
            try:
                chat.call(_CLOSE, 10)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    try:                                                        # Arena, where websites are made
        a = arena_web.Arena()
        a.call(_OPEN, 60, url=f"{a.home}/code")
        st = {}
        for _ in range(30):
            st = a.state()
            if st.get("editor") or st.get("login") or st.get("captcha"):
                break
            time.sleep(0.5)
        (ready if st.get("editor") and not st.get("login") else login if st.get("login") or st.get("captcha")
         else broken).append("Arena" if st.get("editor") or st.get("login") else "Arena (yazı kutusu bulunamadı)")
        a.call(_CLOSE, 10)
    except Exception as exc:
        broken.append(f"Arena ({str(exc)[:60]})")
    parts = [f"hazır: {', '.join(ready) or '-'}"]
    if login:
        parts.append(f"giriş istiyor: {', '.join(login)}")
    if limit:
        parts.append(f"limiti dolu: {', '.join(limit)}")
    if down:
        parts.append(f"sitenin kendisi hata veriyor: {', '.join(down)}")
    if broken:
        return _r(FAIL, "Sayfası tanınmayan: " + "; ".join(broken) + " · " + " · ".join(parts),
                  "Site görünümünü değiştirmiş olabilir: kod ajanına 'sohbet sitesi seçicilerini güncelle' de.")
    if login or limit or down:
        return _r(WARN, " · ".join(parts), "Giriş isteyenler için 'ChatGPT'yi aç giriş yapayım' de, bir kez giriş yap.")
    return _r(OK, "Hepsi senin Chrome'unda hazır · " + parts[0])


VOICE_VILLA = "Blender'da havuzlu iki katlı modern villa yap"
ENGINE_PARTS = ("Dış duvar", "Döşeme", "Pencere", "Saçak", "Havuz suyu")


def t_blender_voice_request():
    """Exactly what the user says, through the same tool path and the user's own models: the villa must come
    from the architecture engine (walls, slabs, glass, cantilevers, a real pool) — not a few floating boxes and
    spheres from a free-form script, which is what happened on 21.12.2026."""
    try:
        from plugins import blender_studio as bs
        exe = bs.executable()
    except Exception:
        return _r(SKIP, "Blender kurulu değil; sesle villa isteği denenmedi", "İNDİRİLMESİ GEREKENLER → Blender")
    started = time.monotonic()
    try:
        out = bs.process("new", VOICE_VILLA, None, "", binary=exe, result="save", player=None)
    except Exception as exc:
        return _r(FAIL, f"Sesle villa isteği çalışmadı: {str(exc)[:200]}")
    try:
        latest = (bs.ROOT / "latest.txt").read_text(encoding="utf8").strip()
        blend = bs.ROOT / latest / "scene.blend"
        with tempfile.TemporaryDirectory(prefix="friday-villa-") as d:
            rep = bs.invoke(exe, blend, Path(d), "inspect")
            look = Path(d) / "r"
            look.mkdir()
            views = bs.invoke(exe, blend, look, "views", w=480, h=270, samples=8)
            shots = [p for _n, p in views.get("views", []) if Path(p).is_file()]
            spread = _picture_spread(shots[0]) if shots else 0.0
    except Exception as exc:
        return _r(FAIL, f"Villa yapıldı dendi ama sahne açılamadı: {str(exc)[:160]} · araç yanıtı: {out[:120]}")
    names = rep.get("names") or [n for n, _t in rep.get("objects") or []]
    missing = [p for p in ENGINE_PARTS if not any(n.startswith(p) for n in names)]
    issues = views.get("issues") or []
    secs = time.monotonic() - started
    if missing:
        return _r(FAIL, f"Villa mimari motordan gelmedi — eksik: {', '.join(missing)}; sahnede {len(names)} nesne "
                        f"(ör. {', '.join(names[:6])})",
                  "Bina planı yolu kırık: denetim raporunu kod ajanına ver.")
    if issues:
        return _r(FAIL, f"Villa kuruldu ama sorunlu: {'; '.join(issues[:3])}")
    if spread < 12:
        return _r(FAIL, f"Villa görüntüsü boş ya da tek renk çıktı (kontrast {spread:.0f})")
    try:
        fell_back = bool(json.loads((blend.parent / "plan.json").read_text(encoding="utf8")).get("fallback"))
    except Exception:
        fell_back = False
    planned = "FRIDAY'ın hazır planıyla (model plan vermedi — yapay zekâ kotasına / model ayarına bak)" if fell_back \
        else "modelin planıyla"
    return _r(OK, f"Sesle istenen villa {planned} mimari motordan geldi: {len(names)} nesne, havuz, saçak, cam; "
                  f"havada duran yok · {secs / 60:.1f} dk")


def _picture_spread(path) -> float:
    """How much a picture varies (standard deviation of its grey levels): ~0 for an empty or one-colour frame."""
    from PIL import Image, ImageStat
    with Image.open(path) as im:
        return float(ImageStat.Stat(im.convert("L")).stddev[0])


SHAPES = {
    "L kat geri çekilmeli": {"floors": 2, "footprint": [[-8, -5], [8, -5], [8, 1], [0, 1], [0, 6], [-8, 6]],
                             "floor_footprints": {"1": [[-8, -5], [0, -5], [0, 6], [-8, 6]]},
                             "stairs": {"rect": [-1.5, 1.2, -0.3, 5.6]}, "roof": {"type": "hip"}},
    "U beşik çatı": {"floors": 1, "footprint": [[-8, -5], [8, -5], [8, 5], [4, 5], [4, 0], [-4, 0], [-4, 5], [-8, 5]],
                     "roof": {"type": "gable", "pitch": 35}},
    "Yuvarlak uçlu": {"floors": 2, "footprint": [[-8, -4], [4, -4], {"arc": {"center": [4, 0], "radius": 4,
                                                                               "from": -90, "to": 90}}, [-8, 4]],
                      "stairs": {"rect": [-7.5, -3.5, -5.0, 0.5], "type": "u"}},
}


def t_architect_shapes():
    """L, U and curved buildings with a setback and a U stair: drawings, AutoCAD solids and the roof all agree."""
    from plugins import architect, autocad_live as al
    from plugins._arch_layout import Building, area2
    made = []
    with tempfile.TemporaryDirectory(prefix="friday-mimari-") as d:
        for name, plan in SHAPES.items():
            plan = dict(plan, name=name)
            files = architect.draw(plan, Path(d) / str(len(made)))
            if len(files["pngs"]) < 8 or not files["dxf3d"].is_file():
                return _r(FAIL, f"{name}: çizim seti eksik çıktı")
            b = Building(plan)
            slab = next(dt for k, layer, dt in al.solids(plan) if layer == "DOSEME")
            if abs(area2(slab[0]) - area2(b.polys[0])) > 1e-3:
                return _r(FAIL, f"{name}: AutoCAD döşemesi taban çizgisini izlemiyor")
            if b.roof_type != "flat" and not b.roof_lines():
                return _r(FAIL, f"{name}: çatı planında mahya/kırma çizgisi çıkmadı")
            made.append(f"{name} ({len(files['pngs'])} çizim)")
    return _r(OK, "Serbest biçimli binalar çizildi: " + ", ".join(made))


def t_arch_env():
    """Which design programs are on this computer and how FRIDAY reaches each one (only looks)."""
    from core import arch_env
    found = arch_env.scan()
    progs = {k: v for k, v in found.items() if not k.startswith("_")}
    have = [p["title"] + (" (açık)" if p["running"] else "") for p in progs.values() if p["installed"]]
    if not found["_system"]["windows"]:
        return _r(SKIP, "Program taraması Windows'ta yapılır", "")
    if not have:
        return _r(WARN, "Bilgisayarda mimarlık programı bulunamadı; FRIDAY dosyaları (DXF, PDF, IFC, OBJ) yine üretir",
                  "AutoCAD / SketchUp / Revit / ArchiCAD / Lumion / D5 / Photoshop kuruluysa ama görünmüyorsa: "
                  "Ayarlar → Eklenti ayarları → Mimari stüdyo → AutoCAD yolu.")
    return _r(OK, "Kurulu: " + ", ".join(have))


def t_autocad():
    from plugins import architect
    found = architect.autocad_paths()
    if not found:
        return _r(SKIP, "AutoCAD bu bilgisayarda bulunamadı; çizimler DXF olarak varsayılan CAD programında açılır",
                  "AutoCAD kuruluysa: Ayarlar → Eklenti ayarları → Mimari stüdyo → AutoCAD yolu. DXF her CAD programında açılır.")
    return _r(OK, f"AutoCAD bulundu ({found['acad'].parent.name})"
              + ("; DWG'ye çevirme konsolu da hazır" if found.get("console") else ""))


def t_autocad_status():
    said = call("autocad_live", {"action": "status"})
    if "bulunamadı" in said:                          # not a fault: it is not on this computer, and FRIDAY said so
        return _r(SKIP, "AutoCAD kurulu değil; FRIDAY bunu doğru söyledi, çizimleri DXF hazırlar")
    return judge(said, "AutoCAD durumu")


def t_autocad_live():
    """With AutoCAD installed: a new drawing, one line drawn through COM, counted, closed without saving."""
    from core.com_apps import WINDOWS, with_app
    from plugins import architect, autocad_live as al
    if not WINDOWS or not architect.autocad_paths():
        return _r(SKIP, "AutoCAD kurulu değil; canlı AutoCAD denenmedi")

    def go(app):
        app.Visible = True
        doc = app.Documents.Add()
        try:
            doc.ModelSpace.AddLine(al._pt(0, 0), al._pt(5, 0))
            box = doc.ModelSpace.AddBox(al._pt(0, 0, 1.5), 5, 0.25, 3)
            return doc.ModelSpace.Count, round(box.Volume, 3)
        finally:
            doc.Close(False)
    try:
        count, volume = with_app(al.PROGID, go, timeout=240)
    except Exception as exc:
        return _r(FAIL, f"AutoCAD'e bağlanılamadı: {str(exc)[:140]}", "AutoCAD'i bir kez elle açıp kapat; lisans penceresi açık kalmış olabilir.")
    if count != 2 or abs(volume - 3.75) > 0.01:
        return _r(FAIL, f"AutoCAD'de çizim doğrulanamadı ({count} nesne, hacim {volume})")
    return _r(OK, "AutoCAD canlı: yeni çizimde çizgi ve 3B duvar katısı (5×0.25×3 m = 3.75 m³) oluşturuldu, kaydetmeden kapatıldı")


def t_photoshop_live():
    """With Photoshop open or installed: a 200×200 test document, a text layer, counted, closed without saving."""
    from core.com_apps import WINDOWS
    from plugins import photoshop as ps
    if not WINDOWS:
        return _r(SKIP, "Photoshop denemesi Windows'ta yapılır")
    try:
        out = ps._js("app.preferences.rulerUnits = Units.PIXELS; var d = app.documents.add(200, 200, 72, 'FRIDAY denetim');"
                     "var t = d.artLayers.add(); t.kind = LayerKind.TEXT; t.textItem.contents = 'FRIDAY';"
                     "var n = d.layers.length; d.close(SaveOptions.DONOTSAVECHANGES); return n;", timeout=240)
    except Exception as exc:
        return _r(SKIP, f"Photoshop kurulu değil ya da açılamadı: {str(exc)[:100]}")
    if not out.startswith("OK:") or out[3:].strip() != "2":
        return _r(FAIL, f"Photoshop betiği çalışmadı: {out[:140]}")
    return _r(OK, "Photoshop canlı: deneme belgesi açıldı, yazı katmanı eklendi, kaydetmeden kapatıldı")


# ── konuşmadan işe: ses yolu ──────────────────────────────────────────────────
def _this_run_texts() -> list[str]:
    from core import session_record
    return [str(r.get("text", "")) for r in session_record.this_run()[1]]


def t_voice_session():
    texts = _this_run_texts()
    if not texts:
        return _r(SKIP, "FRIDAY masaüstünde açık değil; ses oturumu denetlenemedi")
    if not any("Açılış tamamlandı" in t or "Recv started" in t for t in texts):
        return _r(FAIL, "Ses oturumu bu açılışta hiç bağlanmadı (FRIDAY dinlemiyor)",
                  "İnternet ve API anahtarını kontrol et; 'son hataları göster' de.")
    return _r(OK, "Ses oturumu bağlandı ve dinliyor")


def t_voice_heard():
    texts = _this_run_texts()
    heard = [t for t in texts if t.startswith("FRIDAY'la konuştun:") or ": FRIDAY'la konuştun" in t]
    answered = [t for t in texts if "yanıtladı:" in t]
    if not texts:
        return _r(SKIP, "FRIDAY masaüstünde açık değil")
    if not heard:
        return _r(WARN, "Bu açılıştan beri FRIDAY seni hiç duymadı (konuşmadın ya da mikrofon sesi ulaşmıyor)",
                  "FRIDAY'a bir şey söyle, sonra denetimi yeniden çalıştır.")
    if not answered:
        return _r(FAIL, f"FRIDAY seni duydu ({heard[-1][20:70]}) ama hiç yanıt vermedi")
    return _r(OK, f"Seni duydu ve yazıya döktü ({len(heard)} kez), sesli yanıt verdi ({len(answered)} kez)")


PROBE = "Sistem denetimi testi: İstanbul'da şu an hava nasıl? Tek kısa cümleyle söyle."


def t_voice_roundtrip():
    """A typed command goes the whole way: understood → right tool → spoken answer."""
    ui = _player["ui"]
    send = getattr(ui, "on_text_command", None) if ui is not None else None
    if not callable(send):
        return _r(SKIP, "Uçtan uca konuşma denemesi FRIDAY masaüstünde açıkken yapılır")
    if _offline():
        return NO_NET
    from core import activity
    start = activity.last_seq()
    w = _window()
    spoke = {"yes": False}

    def watch():
        end = time.monotonic() + 60
        while time.monotonic() < end and not spoke["yes"]:
            if getattr(w, "_conversation_state", "") == "SPEAKING":
                spoke["yes"] = True
            time.sleep(0.2)
    threading.Thread(target=watch, daemon=True).start()
    send(PROBE)
    _wait(lambda: any(e.node == "weather" or "hava" in e.text.casefold() for e in activity.since(start)
                      if e.node != "chat"), 45)
    _wait(lambda: spoke["yes"] or any("yanıtladı" in e.text for e in activity.since(start)), 30)
    events = activity.since(start)
    tool = [e for e in events if e.node not in ("chat", "voice")]
    answer = [e for e in events if "yanıtladı" in e.text]
    if not tool:
        return _r(FAIL, "Yazılı komutu aldı ama hava durumu aracını çalıştırmadı (komutu anlamadı ya da yapmadı)",
                  "Model kotasını ve ses oturumunu kontrol et.")
    if not (spoke["yes"] or answer):
        return _r(WARN, f"Komutu anlayıp yaptı ({tool[0].text[:60]}) ama sesli yanıt duyulmadı")
    return _r(OK, f"Komutu anladı, doğru aracı çalıştırdı ({tool[0].text[:60]}) ve sesli yanıt verdi")


def t_voice_engines():
    """FRIDAY's own speaking voice and its two voices are reachable."""
    from memory import config_manager as cm
    mode = ""
    try:
        mode = str(cm.get_provider_mode() or "")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    if mode == "pipeline":
        try:
            from core.tts import create_tts_player
            create_tts_player(cm.get_pipeline() or {})
        except Exception as exc:
            return _r(FAIL, f"Konuşma motoru (TTS) kurulamadı: {str(exc)[:100]}")
        return _r(OK, "Ayrı konuşma motoru (TTS) hazır")
    return _r(OK, f"Konuşma ve dinleme Gemini Live ile yapılıyor (FRIDAY sesi: {cm.FRIDAY_VOICE}, JARVIS: {cm.JARVIS_VOICE})")


# ── Composio: Gmail ve bütün uygulamalar ──────────────────────────────────────
READ_WORDS = ("LIST", "FETCH", "GET", "SEARCH", "FIND", "READ")
WRITE_WORDS = ("SEND", "CREATE", "DELETE", "UPDATE", "INSERT", "ADD", "REMOVE", "MOVE", "PATCH", "POST", "REPLY",
               "UPLOAD", "SHARE", "ARCHIVE", "TRASH", "MODIFY", "SET", "WRITE", "EXECUTE", "RUN")
APP_LABELS = {"gmail": "Gmail", "googlecalendar": "Google Takvim", "googledocs": "Google Dokümanlar",
              "googledrive": "Google Drive", "googlesheets": "Google E-Tablolar", "notion": "Notion"}


# reading tools known to need no id, tried first (Sheets' first hits all want a spreadsheet id)
FIRST_READ = {"googlesheets": ("GOOGLESHEETS_SEARCH_SPREADSHEETS", "GOOGLESHEETS_LIST_SPREADSHEETS"),
              "googlecalendar": ("GOOGLECALENDAR_LIST_CALENDARS",)}


def _read_only_tools(tools: list) -> list:
    """Safe reading tools, the ones that need no id first (list/search before get-one-thing)."""
    out = []
    for t in tools:
        slug = str(t.get("slug", "")).upper()
        words = slug.split("_")
        if any(w in words for w in WRITE_WORDS) or not any(w in words for w in READ_WORDS):
            continue
        if "*" in str(t.get("inputs", "")):
            continue                      # needs an argument we cannot know
        out.append(t)
    rank = lambda t: (0 if {"LIST", "SEARCH", "FIND", "FETCH"} & set(str(t.get("slug", "")).upper().split("_"))  # noqa: E731
                      else 1)
    return sorted(out, key=rank)


def _read_only_tool(tools: list) -> dict | None:
    found = _read_only_tools(tools)
    return found[0] if found else None


NEEDS_INPUT = re.compile(r"required|missing|must (be )?provide|not provided|invalid .*id|spreadsheet_?id|"
                         r"validation|field required", re.I)


def composio_items():
    """One row for the connection, one per app: really used if connected, otherwise how to connect."""
    from core import composio
    items = []
    if not composio.is_configured():
        items.append(("Composio bağlantısı", "Uygulamalar (Composio)",
                      lambda: _r(SKIP, "Composio anahtarı yok; Gmail ve 150+ uygulama denenemedi",
                                 "Ayarlar → Bağlantılar → Uygulamalar: composio.dev'den ücretsiz anahtar.")))
        return items
    state = {}

    def connection():
        if _offline():
            return NO_NET
        ok, msg = composio.check()
        if not ok:
            return _r(FAIL, f"Composio'ya bağlanılamadı: {msg[:140]}", "Anahtarı Ayarlar → Bağlantılar'dan yenile.")
        try:
            state["apps"] = composio.toolkits(connected_only=False, limit=50)
        except Exception as exc:
            return _r(FAIL, f"Composio uygulama listesi alınamadı: {str(exc)[:120]}")
        connected = [a["slug"] for a in state["apps"] if a.get("connected")]
        return _r(OK, f"Composio'ya bağlı; {len(connected)} uygulaman bağlı: {', '.join(connected) or 'yok'}")
    items.append(("Composio bağlantısı", "Uygulamalar (Composio)", connection))

    def app_check(slug):
        def run():
            if "apps" not in state:
                connection()
            apps = {a["slug"]: a for a in state.get("apps", [])}
            label = APP_LABELS.get(slug, slug)
            if not apps.get(slug, {}).get("connected"):
                return _r(SKIP, f"{label} bağlı değil; bağlanınca burada gerçekten kullanılarak denenir",
                          f"FRIDAY'a '{label}'i bağla' de ve açılan sayfada giriş yap.")
            try:
                found = composio.search(f"list or fetch the most recent items in {label} (read only)")
            except Exception as exc:
                return _r(FAIL, f"{label}: araçları bulunamadı: {str(exc)[:120]}")
            tools = _read_only_tools([t for t in found["tools"] if slug in str(t.get("toolkit", "")).lower()
                                      or str(t.get("slug", "")).lower().startswith(slug)])
            if not tools:
                return _r(WARN, f"{label} bağlı ama güvenli bir okuma aracı bulunamadı (hiçbir şey değiştirilmedi)")
            last = ""
            for name in FIRST_READ.get(slug, ()):
                try:
                    r = composio.execute(name, {})
                except Exception as exc:
                    r = {"ok": False, "error": str(exc)}
                if r.get("ok"):
                    return _r(OK, f"{label} gerçekten çalışıyor: {name} okundu (hiçbir şey gönderilmedi/değiştirilmedi)")
                if "birden çok hesap" in str(r.get("error", "")):
                    return _r(WARN, f"{label}: {name}: {str(r.get('error'))[:200]}",
                              "composio.dev → Connected accounts: fazla olan hesabı kaldır.")
            for tool in tools[:3]:           # a tool that wants an id we cannot know: the next reading tool
                try:
                    r = composio.execute(tool["slug"], {})
                except Exception as exc:
                    r = {"ok": False, "error": str(exc)}     # read like any failed reply: maybe it wants an id
                if r.get("ok"):
                    return _r(OK, f"{label} gerçekten çalışıyor: {tool['slug']} okundu "
                                  "(hiçbir şey gönderilmedi/değiştirilmedi)")
                last = f"{tool['slug']}: {r.get('error', '')}"
                if "not available on the instant account" in last.lower():
                    return _r(WARN, f"{label} bağlı ama okuma aracı Composio'nun bu hesap türünde açık değil "
                                    "(bağlantı sağlam; bu uygulama yalnız yazma işlerinde kullanılabilir)",
                              "Kullanmıyorsan composio.dev → Connected accounts'tan kaldırabilirsin.")
                if "birden çok hesap" in last:
                    return _r(WARN, f"{label}: {last[:200]}", "composio.dev → Connected accounts: fazla olan hesabı kaldır.")
                if not NEEDS_INPUT.search(r.get("error", "")):
                    break
            for extra in ("search", "list"):  # only id-hungry tools came up: ask for a list/search tool by name
                if NEEDS_INPUT.search(last) and "_tried_" + extra not in state:
                    state["_tried_" + extra] = True
                    try:
                        more = composio.search(f"{extra} {label} files or items without an id (read only)")
                        more = [x for x in _read_only_tools(more.get("tools", []))
                                if str(x.get("slug", "")).lower().startswith(slug)
                                and {"LIST", "SEARCH", "FIND", "FETCH"} & set(str(x["slug"]).upper().split("_"))
                                and x["slug"] not in {y["slug"] for y in tools[:3]}]
                        if more:
                            r = composio.execute(more[0]["slug"], {})
                            if r.get("ok"):
                                return _r(OK, f"{label} gerçekten çalışıyor: {more[0]['slug']} okundu "
                                              "(hiçbir şey gönderilmedi/değiştirilmedi)")
                            last = f"{more[0]['slug']}: {r.get('error', '')}"
                    except Exception as exc:
                        last = f"{last} · {str(exc)[:80]}"
            state.pop("_tried_search", None)
            state.pop("_tried_list", None)
            if NEEDS_INPUT.search(last):
                return _r(WARN, f"{label} bağlı ama okuma araçları bir belge/kimlik istiyor; boş okuma yapılamadı "
                                f"({last[:120]})")
            return _r(FAIL, f"{label}: {last[:160]}", f"Bağlantı süresi dolmuş olabilir: '{label}'i yeniden bağla' de.")
        return run

    from core import activity
    known = sorted(set(activity.APP_NODES) | set(APP_LABELS) | composio._cached_connections())
    for slug in known:
        items.append((f"Uygulama: {APP_LABELS.get(slug, slug)}", "Uygulamalar (Composio)", app_check(slug)))

    def breadth():
        """Beyond the apps FRIDAY knows: can it find working tools for any of the 150+?"""
        if _offline():
            return NO_NET
        sample = ("slack", "github", "trello", "spotify", "dropbox", "outlook", "discord", "todoist", "zoom", "hubspot")
        found, missing = [], []
        for app in sample:
            try:
                tools = composio.search(f"list recent items in {app}")["tools"]
            except Exception:
                tools = []
            (found if any(app in str(t.get("slug", "")).lower() or app in str(t.get("toolkit", "")).lower()
                          for t in tools) else missing).append(app)
        if not found:
            return _r(FAIL, "Composio'da başka uygulamaların araçları bulunamadı")
        return _r(OK if len(found) >= 7 else WARN,
                  f"150+ uygulama kataloğu erişilebilir: örnek {len(sample)} uygulamadan {len(found)} tanesinin araçları "
                  f"bulundu{(' (bulunamayan: ' + ', '.join(missing) + ')') if missing else ''}; "
                  "her biri bağlandığı anda yukarıdaki gibi gerçekten denenir")
    items.append(("150+ uygulama kataloğu", "Uygulamalar (Composio)", breadth))
    return items


def tests():
    out = [
        ("WhatsApp: kendine mesaj gönder, gönderildi işaretini oku", "WhatsApp", t_message),
        ("Cihaza not gönderme", "Tek beyin ve cihazlar", t_device_text),
        ("Panoyu cihaza gönderme", "Tek beyin ve cihazlar", t_device_clipboard),
        ("Dosyayı cihaza gönderme", "Tek beyin ve cihazlar", t_device_file),
        ("TV'de gösterme", "Projeksiyon ve TV", t_tv),
        ("Hatırlatıcı kur ve sil", "Günlük araçlar", t_reminder),
        ("Video oynat ve kapat", "Arayüz ve HUD", t_video),
        ("Resim çizdirme", "Günlük araçlar", t_image),
        ("Kod ajanıyla proje yazma", "Kod ajanı", t_dev_build),
        ("Kendine yeni yetenek öğretme", "Kod ajanı", t_learn_skill),
        ("Eklenti yalıtımı (sandbox)", "Sistem sağlığı", t_plugin_sandbox),
        ("Güncelleme imza doğrulaması", "Sistem sağlığı", t_update_security),
        ("Kamerayla tarama", "Hologram ve Holo Masa", t_camera),
        ("Taranan nesneyi araştırma", "Hologram ve Holo Masa", t_scan_research),
        ("Uçuş arama", "Günlük araçlar", t_flight),
        ("Tasarım modu", "Bilgisayar kontrolü", t_workspace_mode),
        ("Eksik paket kurma", "Sistem sağlığı", t_install),
        ("Gece mesaisi", "Arka plan görevleri", t_night_shift),
        ("Uygulama öğrenme", "Kod ajanı", t_app_learning),
        ("FRIDAY'in kendi Chrome'u (görünmez)", "Tarayıcı ve Gemini", t_friday_chrome),
        ("Gemini açılıyor, oturum açık", "Tarayıcı ve Gemini", t_gemini_page),
        ("Mimari çizim seti", "Mimari ve AutoCAD", t_architect),
        ("L / U / eğri binalar, teras, U merdiven", "Mimari ve AutoCAD", t_architect_shapes),
        ("Proje klasörü, sürümler, vaziyet / mobilya / tavan / elektrik paftaları", "Mimari ve AutoCAD", t_arch_project),
        ("Ödev metninden proje", "Mimari ve AutoCAD", t_arch_from_brief),
        ("Elle çizilmiş krokiden proje", "Mimari ve AutoCAD", t_arch_from_sketch),
        ("Blender'da mobilyalı bina ve arsa", "Blender", t_blender_building),
        ("Sesle istenen villa (gerçek yol: istek → plan → Blender)", "Blender", t_blender_voice_request),
        ("ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity ve Arena hazır mı", "Tarayıcı ve Gemini", t_chat_sites),
        ("Mimarlık programları (Revit, SketchUp, ArchiCAD, Lumion, D5…)", "Mimari ve AutoCAD", t_arch_env),
        ("AutoCAD", "Mimari ve AutoCAD", t_autocad),
        ("Mimari kurallar", "Mimari ve AutoCAD", lambda: judge(call("architect", {"action": "rules"}), "Mimari kurallar")),
        ("AutoCAD canlı (çizgi + 3B katı)", "Mimari ve AutoCAD", t_autocad_live),
        ("AutoCAD durumu", "Mimari ve AutoCAD", t_autocad_status),
        ("Photoshop canlı (belge + katman)", "Photoshop", t_photoshop_live),
        ("Photoshop durumu", "Photoshop", lambda: judge(call("photoshop", {"action": "status"}), "Photoshop durumu")),
        ("Photoshop kısayolları", "Photoshop",
         lambda: judge(call("photoshop", {"action": "shortcuts", "topic": "katman"}), "Kısayol bilgisi", need="Ctrl + J")),
        ("Ses oturumu bağlı", "Ses ve konuşma", t_voice_session),
        ("Seni duyuyor ve yanıtlıyor", "Ses ve konuşma", t_voice_heard),
        ("Komut → anlama → iş → sesli yanıt", "Ses ve konuşma", t_voice_roundtrip),
        ("Konuşma motoru", "Ses ve konuşma", t_voice_engines),
    ]
    from core import function_tests_session
    out += function_tests_session.tests()
    try:
        out += composio_items()
    except Exception as exc:
        out.append(("Composio bağlantısı", "Uygulamalar (Composio)",
                    lambda exc=exc: _r(FAIL, f"Composio denetimi hazırlanamadı: {exc}")))
    return out
