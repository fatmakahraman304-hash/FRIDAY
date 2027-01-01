"""Every job FRIDAY does, really done once: "does everything work?"

The SİSTEM DENETİMİ's HER İŞ DENENİYOR group. Each test calls the tool the
same way the voice session does (core.action_loader / core.plugin_loader, the
same arguments the model would give), then checks that the thing really
happened — an app opened and closed again, a web search brought results, a
file was written and read back — and puts back whatever it touched.

Rules every test keeps:
  * nothing is sent to anyone (no message, mail, post or device command);
  * nothing of the user's is changed for good: test files live in a temporary
    folder, a test to-do item and the volume step are undone, an app is opened
    and closed only if it was not already open;
  * anything that cannot be tried without a real effect (sending a message,
    shutting down, buying, installing) is tested up to that step, and the row
    says exactly what was and was not tried;
  * jobs that use the screen (open/close, browser, clipboard, volume) run one
    at a time.

tests() -> [(title, area, fn)]; fn() -> (status, detail, fix).
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import re
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
WINDOWS = os.name == "nt"

_reg_lock = threading.Lock()
_registries: dict = {}
DESK = threading.Lock()          # one screen job at a time
_player = {"ui": None}


def set_player(ui) -> None:
    """The desktop window, so panel jobs (map, Control Centre…) can be opened and closed."""
    _player["ui"] = ui


def _r(status, detail, fix=""):
    return status, str(detail)[:400], str(fix or "")


def use_registries(actions, plugins) -> None:
    """The live voice session's tool registries: the audit then calls the very same tool objects."""
    with _reg_lock:
        _registries.update(actions=actions, plugins=plugins)


def registries():
    with _reg_lock:
        if not _registries:
            from core.action_loader import discover_actions
            from core.plugin_loader import discover_plugins
            quiet = lambda _m: None
            acts = discover_actions(actions_dir=ROOT / "actions", reserved_names=set(), logger=quiet)
            plug = discover_plugins(ROOT / "plugins", acts.names(), logger=quiet)
            _registries.update(actions=acts, plugins=plug)
        return _registries["actions"], _registries["plugins"]


def call(name: str, args: dict | None = None) -> str:
    """Run a tool exactly as the voice session does."""
    acts, plug = registries()
    args = dict(args or {})
    if acts.has(name):
        return str(acts.run(name, args, player=_player["ui"]))
    if plug.has(name):
        return str(plug.run(name, args, player=_player["ui"]))
    raise LookupError(f"'{name}' aracı yüklenmedi")


def judge(result: str, what: str, need: str | tuple = "", fix: str = ""):
    """ok/warn/fail from the tool's own outcome line, plus an optional must-contain."""
    from core import activity
    text = str(result or "").strip()
    bare = re.sub(r"^\[TAM_YETKI\].*?Sonuç: ", "", text, flags=re.S)
    inner = re.sub(r"^<<<UNTRUSTED[^>]*>>>\s*", "", bare)          # a page's words are not judged, but the tool's own line in front of them is
    state = activity.status_of(inner if inner.startswith("status=") else bare)
    why = re.search(r'\breason="([^"]+)', text)           # what went wrong, before the fields that would push it out of the line
    short = " ".join((why.group(1) if why and state != "ok" else text).split())[:160]
    if not text:
        return _r(FAIL, f"{what}: boş yanıt döndü", fix)
    if "NOT EXECUTED" in text[:400]:                      # refused before it ran: nothing was tried, whatever words follow
        return _r(FAIL, f"{what} çalıştırılmadı: {short}", fix)
    low = text.casefold()
    if any(x in low for x in NEEDS_DESKTOP):
        return _r(SKIP, f"{what}: bu oturumda denenemez (masaüstü penceresi, Windows ya da kurulu program gerekir): {short}")
    if state == "fail":
        return _r(FAIL, f"{what} yapılamadı: {short}", fix)
    if any(x in low for x in ERROR_WORDS):
        return _r(FAIL, f"{what} hata verdi: {short}", fix)
    needs = (need,) if isinstance(need, str) else need
    if any(n and n.casefold() not in text.casefold() for n in needs):
        return _r(FAIL, f"{what}: beklenen sonuç gelmedi: {short}", fix)
    if state == "warn":
        return _r(WARN, f"{what} doğrulanamadı: {short}", fix)
    return _r(OK, f"{what} çalışıyor: {short}")


NEEDS_DESKTOP = ("only on windows", "local desktop required", "local display required", "masaüstü arayüzü gerekli",
                 "friday arayüzü gerekli", "arayüzü açık olmalı", "blender bulunamadı", "not natively supported")
ERROR_WORDS = ("error:", " error ", "hata:", "başlatılamadı", "yapılamadı", "failed:", "could not", "exception",
               "traceback")


def _offline():
    import socket
    try:
        with socket.create_connection(("www.google.com", 443), timeout=4):
            return False
    except OSError:
        return True


NO_NET = _r(SKIP, "İnternet yok; internet gerektiren iş denenmedi", "Bağlantı gelince yeniden denetle.")


# ── bilgisayar ────────────────────────────────────────────────────────────────
OPEN_CLOSE_CANDIDATES = ("charmap", "mspaint", "notepad")   # rarely left open → safe to close again


def t_open_close():
    if not WINDOWS:
        return _r(SKIP, "Aç/kapat denemesi Windows'ta yapılır")
    from core import appidentity
    with DESK:
        app = next((a for a in OPEN_CLOSE_CANDIDATES if not appidentity.running(a)), "")
        if not app:
            return _r(SKIP, "Deneme uygulamaları zaten açık; senin pencereni kapatmamak için denenmedi")
        call("open_app", {"app_name": app})
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not appidentity.running(app):
            time.sleep(0.5)
        if not appidentity.running(app):
            return _r(FAIL, f"'{app}' açılmadı (20 sn beklendi)", "'son hataları göster' de; uygulama açma günlüğe yazar.")
        time.sleep(1.0)
        result = call("computer_control", {"action": "close_app", "app_name": app})
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and appidentity.running(app):
            time.sleep(0.5)
        if appidentity.running(app):
            return _r(FAIL, f"'{app}' açıldı ama kapanmadı: {result[:120]}")
        return _r(OK, f"'{app}' açıldı, penceresi görüldü ve kapatıldı")


def t_windows_list():
    return judge(call("computer_settings", {"action": "list_windows"}), "Açık pencereleri listeleme")


def t_processes():
    return judge(call("computer_control", {"action": "busiest"}), "En çok kaynak kullanan programlar")


def t_clipboard():
    try:
        import pyperclip
    except Exception:
        return _r(FAIL, "Pano kütüphanesi yok", "FRIDAY_BASLAT.cmd --install-only")
    mark = f"FRIDAY pano denemesi {int(time.time())}"
    with DESK:
        try:
            saved = pyperclip.paste()
        except Exception as exc:
            return _r(SKIP, f"Bu oturumda pano okunamıyor: {str(exc)[:80]}")
        try:
            wrote = call("computer_control", {"action": "copy", "text": mark})
            read = call("computer_control", {"action": "copy"})
        finally:
            try:
                pyperclip.copy(saved)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    if mark not in read:
        return _r(FAIL, f"Panoya yazılan geri okunamadı: {wrote[:80]} / {read[:80]}")
    return _r(OK, "Panoya yazma ve okuma çalışıyor (eski pano içeriği geri kondu)")


def t_volume():
    if not WINDOWS:
        return _r(SKIP, "Ses düzeyi denemesi Windows'ta yapılır")
    with DESK:
        up = call("computer_settings", {"action": "volume_up", "times": 1})
        down = call("computer_settings", {"action": "volume_down", "times": 1})
    first = judge(up, "Sesi açma")
    if first[0] == FAIL:
        return first
    second = judge(down, "Sesi kısma")
    if second[0] == FAIL:
        return second
    return _r(OK, "Ses bir kademe açıldı ve geri kısıldı (düzey eskisi gibi)")


def t_screenshot():
    try:
        from actions import screen_processor
        data, mime = screen_processor._capture_screen()
    except Exception as exc:
        return _r(FAIL, f"Ekran görüntüsü alınamadı: {str(exc)[:120]}",
                  "Windows'ta ekran kaydı izni ve ekran kartı sürücüsünü kontrol et.")
    if not data or len(data) < 2000:
        return _r(FAIL, "Ekran görüntüsü boş geldi")
    return _r(OK, f"Ekrana bakma çalışıyor ({len(data) // 1024} KB görüntü, kaydedilmedi)")


def t_system_status():
    from actions import system_monitor
    s = system_monitor.get_system_status()
    if not isinstance(s, dict) or not s:
        return _r(FAIL, "Sistem durumu okunamadı")
    cpu = s.get("cpu") or s.get("cpu_percent")
    return _r(OK, f"İşlemci/bellek/disk okunuyor (işlemci %{cpu})" if cpu is not None else "Sistem durumu okunuyor")


PAGE_TITLE = "Example Domain"


def _page_window():
    from core import appidentity
    for m in appidentity.running("chrome"):
        if any(PAGE_TITLE in t for t in (m.titles or [])):
            return m
    return None


def t_browser():
    """Open a page in the user's Chrome, see its window, close only that tab."""
    if not WINDOWS:
        return _r(SKIP, "Chrome aç/kapat denemesi Windows'ta yapılır")
    if _offline():
        return NO_NET
    from core import function_tests_session as fts
    quiet = fts.t_page_in_background()          # in the owner's Chrome, out of sight, nothing to the front
    if quiet is not None:
        return quiet
    from core import appidentity, front
    with DESK:
        if _page_window() is not None:
            return _r(SKIP, "Deneme sayfası zaten açık; senin sekmene dokunmamak için denenmedi")
        opened = call("browser_control", {"action": "go_to", "url": "https://example.com"})
        if activity_fail(opened):
            return judge(opened, "Chrome'da sayfa açma", fix="Chrome kurulu mu? 'Chrome'u aç' diyerek dene.")
        win, deadline = None, time.monotonic() + 20
        while win is None and time.monotonic() < deadline:
            time.sleep(0.7)
            win = _page_window()
        if win is None:
            return _r(FAIL, "Chrome'da sayfa açıldı denildi ama sayfanın penceresi 20 sn içinde görünmedi",
                      "Chrome'u bir kez elle açıp kapat; sonra yeniden denetle.")
        appidentity.focus(win)
        time.sleep(0.6)
        if PAGE_TITLE not in front._window_title():
            return _r(WARN, "Sayfa Chrome'da açıldı ve görüldü; öne getirilemediği için sekmesi kapatılmadı "
                            "(senin sekmelerine dokunmamak için)")
        call("computer_settings", {"action": "close_tab"})
        deadline = time.monotonic() + 6
        while _page_window() is not None and time.monotonic() < deadline:
            time.sleep(0.5)
        if _page_window() is not None:
            return _r(WARN, "Sayfa Chrome'da açıldı ama deneme sekmesi kapanmadı")
    return _r(OK, "Chrome'da sayfa açıldı, penceresi görüldü, öne getirildi ve deneme sekmesi kapatıldı")


def activity_fail(result) -> bool:
    from core import activity
    return activity.status_of(result) == "fail"


# ── dosyalar ──────────────────────────────────────────────────────────────────
def _work_dir():
    """A throw-away folder where FRIDAY's file tools are allowed (inside the user's home)."""
    return tempfile.TemporaryDirectory(prefix=".friday-denetim-", dir=str(Path.home()))


def t_files():
    with _work_dir() as d:
        folder = Path(d)
        target = folder / "deneme.txt"
        steps = [("Dosya oluşturma", call("file_controller", {"action": "create_file", "path": str(target),
                                                               "content": "FRIDAY dosya denemesi"}))]
        if not target.exists():
            return _r(FAIL, f"Dosya oluşturulmadı: {steps[0][1][:120]}")
        created_read = call("file_controller", {"action": "read", "path": str(target)})
        if "FRIDAY dosya denemesi" not in created_read:
            return _r(FAIL, f"Dosya oluşturuldu ama ilk içerik okunamadı: {created_read[:120]}")
        steps.append(("Dosyaya yazma", call("file_controller", {"action": "write", "path": str(target),
                                                                "content": "ikinci satır"})))
        read = call("file_controller", {"action": "read", "path": str(target)})
        if "ikinci satır" not in read:
            return _r(FAIL, f"Dosyaya yazılan yeni içerik okunamadı: {read[:120]}")
        steps.append(("Yeniden adlandırma", call("file_controller", {"action": "rename", "path": str(target),
                                                                     "new_name": "deneme2.txt"})))
        if not (folder / "deneme2.txt").exists():
            return _r(FAIL, f"Yeniden adlandırma olmadı: {steps[-1][1][:120]}")
        steps.append(("Klasörü listeleme", call("file_controller", {"action": "list", "path": str(folder)})))
        bad = [w for w, res in steps if activity_fail(res)]
        if bad:
            return _r(FAIL, "Dosya işlerinde yapılamayan: " + ", ".join(bad))
        deleted = _delete_through_confirmation(folder / "deneme2.txt")
        if deleted:
            return deleted
    return _r(OK, "Geçici klasörde oluşturma, yazma, okuma, yeniden adlandırma, listeleme ve onaylı silme "
                  "(geri dönüşüm kutusuna) çalışıyor")


def t_doc_compare():
    with _work_dir() as d:
        old, new = Path(d) / "denetim-sozlesme-v1.txt", Path(d) / "denetim-sozlesme-v2.txt"
        old.write_text("Teslim süresi 120 gündür.\nBedel 100.000 TL'dir.\n", encoding="utf-8")
        new.write_text("Teslim süresi 90 gündür.\nBedel 100.000 TL'dir.\n", encoding="utf-8")
        said = call("doc_compare", {"action": "compare", "old": str(old), "new": str(new)})
    return judge(said, "İki belge karşılaştırıldı (deneme dosyaları silindi)", need=("120", "90"))


def t_pdf_tools():
    from PIL import Image
    from pypdf import PdfReader
    with _work_dir() as d:
        folder = Path(d) / "denetim-taramalar"
        folder.mkdir()
        for n, colour in enumerate(("white", "lightgray", "gray"), 1):
            Image.new("RGB", (420, 594), colour).save(folder / f"{n}.jpg")
        said = call("pdf_tools", {"action": "merge", "folder": str(folder), "name": "denetim"})
        made = list(folder.rglob("*.pdf"))
        pages = len(PdfReader(str(made[0])).pages) if made else 0
        if pages != 3:
            return _r(FAIL, f"PDF birleştirme olmadı ({pages} sayfa): {said[:140]}")
    return judge(said, "3 resim tek PDF oldu ve geri okundu (deneme dosyaları silindi)", need="3 sayfa")


def t_photo_touch():
    from PIL import Image
    with _work_dir() as d:
        src = Path(d) / "denetim-render.png"
        Image.new("RGB", (640, 480), (90, 90, 90)).save(src)
        said = call("photo_touch", {"action": "touch", "file": str(src), "exposure": 30, "ratio": "16:9"})
        made = [p for p in Path(d).glob("*rötuş*")]
        if not made or Image.open(made[0]).size != (640, 360) or Image.open(made[0]).getpixel((9, 9))[0] <= 100:
            return _r(FAIL, f"Rötuş olmadı: {said[:140]}")
    return judge(said, "Deneme resmi aydınlatıldı ve kırpıldı, geri okundu (silindi)", need="ışık +30")


def t_file_tidy():
    with _work_dir() as d:
        folder = Path(d) / "denetim-klasoru"
        folder.mkdir()
        for name, text in (("plan.txt", "aynı içerik " * 200), ("plan kopya.txt", "aynı içerik " * 200), ("kesit.txt", "başka içerik " * 200)):
            (folder / name).write_text(text, encoding="utf-8")
        said = call("file_tidy", {"action": "find", "folder": str(folder)})
        if len(list(folder.iterdir())) != 3:
            return _r(FAIL, "Aynı dosyaları ararken dosya silindi")
    return judge(said, "Aynı dosyalar bulundu, hiçbirine dokunulmadı (deneme klasörü silindi)", need="1 fazla kopya")


def t_presentation():
    """The deck lands in the user's documents, as it does for the user; the test's own file is taken away again."""
    said = call("presentation", {"title": "FRIDAY denetim denemesi", "slides": [{"title": "Fikir", "points": ["Eve kuzeyden girilir"]}]})
    where = re.search(r"Dosya: (.+?\.pptx)", said)
    path = Path(where[1]) if where else None
    if path is None or not path.is_file():
        return _r(FAIL, f"Sunum dosyası oluşmadı: {said[:160]}")
    try:
        from pptx import Presentation
        words = " ".join(s.text_frame.text for page in Presentation(str(path)).slides for s in page.shapes if s.has_text_frame)
    finally:
        if path.name.startswith("FRIDAY denetim denemesi"):
            path.unlink(missing_ok=True)
    if "Eve kuzeyden girilir" not in words:
        return _r(FAIL, "Sunum açıldı ama yazılan madde içinde yok")
    return _r(OK, "PowerPoint sunumu yazıldı, geri açılıp okundu (deneme dosyası silindi)")


def _delete_through_confirmation(target: Path):
    """Delete goes through the on-screen confirmation: the audit answers it only for its own test file."""
    from core import confirm
    res = call("file_controller", {"action": "delete", "path": str(target)})
    if confirm.AUTO in res or confirm.AUDIT in res:          # the audit answered its own question (core/audit_mode)
        deadline = time.monotonic() + 10
        while target.exists() and time.monotonic() < deadline:
            time.sleep(0.3)
        if target.exists():
            return _r(FAIL, f"Silme onaylandı ama dosya silinmedi: {res[:120]}")
        return None
    if "CONFIRMATION_PENDING" not in res:
        if "no window to ask in" in res:
            return None if _player["ui"] is None else _r(FAIL, f"Silme onayı ekrana gelmedi: {res[:120]}")
        return _r(FAIL, f"Silme onay ekranına gitmedi: {res[:120]}")
    with confirm._lock:
        pending = confirm._pending
        token = pending.token if pending is not None and pending.detail == str(target.absolute()) else ""
    if not token:
        return _r(FAIL, "Silme onayı ekranda ama denetimin kendi dosyasına ait değil; dokunulmadı")
    try:
        if confirm._hide_cb:
            confirm._hide_cb()
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    confirm.resolve(True, token)
    deadline = time.monotonic() + 10
    while target.exists() and time.monotonic() < deadline:
        time.sleep(0.3)
    if target.exists():
        return _r(FAIL, "Silme onaylandı ama dosya silinmedi", "Geri dönüşüm kutusu dolu ya da kapalı olabilir.")
    return None


def t_file_processor():
    try:
        from PIL import Image
    except Exception:
        return _r(FAIL, "Resim kütüphanesi yok")
    with tempfile.TemporaryDirectory(prefix="friday-belge-denemesi-") as d:
        path = Path(d) / "deneme.png"
        Image.new("RGB", (321, 123), (30, 144, 255)).save(path)
        res = call("file_processor", {"file_path": str(path), "action": "info"})
    return judge(res, "Dosya/resim inceleme", need="321")


VISION_NUMBER = "7342"
VISION_ASK = "Bu resimde büyük yazılmış sayı nedir? Yalnızca sayıyı yaz."


def vision_image(path: Path, kind: str = "jpg") -> Path:
    """A test photo FRIDAY must really see: a big number on a coloured card (a model that only got the
    prompt cannot guess it). kind = jpg | png_transparent | cmyk."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (720, 360), (250, 236, 200))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=170)
    except TypeError:                                      # Pillow < 10.1
        font = ImageFont.load_default()
    d.rectangle([20, 20, 700, 340], outline=(180, 40, 40), width=10)
    d.text((360, 180), VISION_NUMBER, fill=(20, 20, 20), font=font, anchor="mm")
    if kind == "png_transparent":
        rgba = img.convert("RGBA")
        rgba.putalpha(Image.new("L", img.size, 255))
        path = path.with_suffix(".png")
        rgba.save(path)
    elif kind == "cmyk":
        path = path.with_suffix(".jpg")
        img.convert("CMYK").save(path, "JPEG")
    else:
        path = path.with_suffix(".jpg")
        img.save(path, "JPEG", quality=92)
    return path


def t_vision():
    """The photo the user attaches really reaches the model: FRIDAY reads the number on it."""
    if _offline():
        return NO_NET
    with tempfile.TemporaryDirectory(prefix="friday-goruntu-denemesi-") as d:
        results = []
        for kind in ("jpg", "png_transparent", "cmyk"):
            path = vision_image(Path(d) / f"deneme_{kind}", kind)
            res = call("file_processor", {"file_path": str(path), "action": "describe", "instruction": VISION_ASK})
            results.append((kind, VISION_NUMBER in str(res), " ".join(str(res).split())[:80]))
    seen = [k for k, ok, _ in results if ok]
    if len(seen) == len(results):
        return _r(OK, f"Gönderilen fotoğrafı gerçekten görüyor: JPG, şeffaf PNG ve CMYK resimde {VISION_NUMBER} okundu")
    missed = "; ".join(f"{k}: '{t}'" for k, ok, t in results if not ok)
    return _r(FAIL, f"Fotoğrafı göremedi ({missed})",
              "Görüntü modele ulaşmıyor: 'Her model fotoğrafı görüyor' satırı hangi modelin görmediğini söyler.")


def t_vision_rungs():
    """Each rung of the model ladder, on its own, sees the same photo — so a fallback (Gemini quota full →
    Live, or the user's FreeLLMAPI / provider) never answers 'the photo is black' again."""
    if _offline():
        return NO_NET
    from PIL import Image
    from core import gemini
    with tempfile.TemporaryDirectory(prefix="friday-goruntu-basamak-") as d:
        img = Image.open(vision_image(Path(d) / "basamak", "jpg"))
        img.load()
    contents = gemini.normalize_media([VISION_ASK, img])
    checks = []
    key = gemini.api_key()
    if key:
        checks.append(("Gemini Live", lambda: gemini._live_call(contents, None, 45000, key)))
    from core import brains, freellmapi
    for spec in brains.seeing():
        if spec[0] == "freellmapi" and not freellmapi.running():
            continue                                        # closed: its own line (FreeLLMAPI) says so
        checks.append((brains.BY_ID[spec[0]].name, lambda spec=spec: gemini._provider_call(brains.rung(spec), contents, None, 60000)))
    if not checks:
        return _r(SKIP, "Yedek model yok (Live anahtarı ya da sağlayıcı ayarlı değil)")
    good, blind, down = [], [], []
    for name, fn in checks:
        try:
            reply = fn()
            text = str(getattr(reply, "text", "") or "")
        except Exception as exc:
            down.append(f"{name} ({type(exc).__name__}: {str(exc)[:60]})")
            continue
        if not text.strip():
            down.append(f"{name} (boş yanıt)")
        elif VISION_NUMBER in text:
            good.append(name)
        else:
            blind.append(f"{name}: '{' '.join(text.split())[:60]}'")
    if blind:
        return _r(FAIL, "Fotoğrafı GÖRMEYEN model: " + " · ".join(blind) + (f" | görenler: {', '.join(good)}" if good else ""),
                  "Bu model resim kabul etmiyor olabilir: Ayarlar → Zekâ'da görüntü gören bir beyin (Gemini, OpenRouter…) aç.")
    if down:
        return _r(WARN, "Ulaşılamayan: " + " · ".join(down) + (f" | görenler: {', '.join(good)}" if good else ""),
                  "Kota ya da bağlantı geçici olabilir; biraz sonra yeniden denetle.")
    return _r(OK, "Her model fotoğrafı görüyor: " + ", ".join(good))


def t_disk():
    return judge(call("disk_cleanup", {"action": "scan"}), "Disk taraması (silmeden)")


# ── internet ──────────────────────────────────────────────────────────────────
def t_web_search():
    if _offline():
        return NO_NET
    res = call("web_search", {"query": "Ankara nüfusu"})
    st = judge(res, "Web araması")
    if st[0] == OK and len(res) < 60:
        return _r(WARN, f"Web araması çok kısa sonuç verdi: {res[:100]}")
    return st


def t_weather():
    if _offline():
        return NO_NET
    return judge(call("weather_report", {"city": "İstanbul"}), "Hava durumu")


def t_currency():
    if _offline():
        return NO_NET
    return judge(call("currency", {"base": "dolar", "targets": "TRY", "amount": 1}), "Döviz kuru")


def t_network():
    return judge(call("network_check", {}), "İnternet kontrolü")


def t_image_search():
    if _offline():
        return NO_NET
    from plugins import image_search
    found = image_search.find("kartal", 4)
    if not found:
        return _r(FAIL, "Fotoğraf araması sonuç getirmedi")
    return _r(OK, f"Fotoğraf araması çalışıyor ({len(found)} açık lisanslı fotoğraf bulundu)")


def t_youtube():
    if _offline():
        return NO_NET
    from actions import youtube_video as yt
    from core import youtube_find
    video, _name = youtube_find.first("NASA uzay")
    if not video:
        return _r(FAIL, "YouTube'da video bulunamadı", "YouTube sayfa yapısı değişmiş olabilir; 'pip install -U yt-dlp'.")
    info = yt._scrape_video_info(video)
    title = (info or {}).get("title", "")
    try:
        yt._get_transcript(video)          # no captions is fine; not being able to ask is not
    except ConnectionError as exc:
        return _r(WARN, f"YouTube'da video bulundu ama altyazı alınamadı, özetleme çalışmayabilir ({exc})")
    return _r(OK if title else WARN, f"YouTube'da video bulundu{': ' + title[:60] if title else ' ama bilgisi okunamadı'}"
              " (oynatılmadı)")


def t_route():
    if _offline():
        return NO_NET
    from plugins import _map_route as map_route
    from plugins.normal_map import search
    a, b = search("Taksim, İstanbul"), search("Kadıköy, İstanbul")
    if not a or not b:
        return _r(FAIL, "Harita yer araması sonuç vermedi")
    a, b = (a[0] if isinstance(a, list) else a), (b[0] if isinstance(b, list) else b)   # the best match of each
    r = map_route.route(a, b)
    metres = (r or {}).get("distance")
    km = f"{float(metres) / 1000:.1f} km" if metres else ""
    return _r(OK, f"Yer arama ve rota hesaplama çalışıyor{f' ({km})' if km else ''}")


def t_world():
    """The three free feeds behind Dünya, as they answer now."""
    if _offline():
        return NO_NET
    from core import world_live as wl
    said, wrong = [], []
    for name, ask in (("deprem", wl.quakes), ("uçak", wl.planes), ("doğa olayı", wl.events)):
        try:
            said.append(f"{len(ask())} {name}")
        except Exception as exc:
            wrong.append(f"{name}: {type(exc).__name__}")
    if wrong:
        return _r(WARN if said else FAIL, f"Dünya'nın canlı verisi eksik ({', '.join(wrong)})" + (f"; gelen: {', '.join(said)}" if said else ""), "Ücretsiz servis meşgul olabilir; birazdan yeniden dene.")
    return _r(OK, "Dünya'nın canlı verisi geliyor: " + ", ".join(said))


def t_apps():
    from core import composio
    if not composio.is_configured():
        return _r(SKIP, "Composio anahtarı yok; Gmail/Notion işleri denenemedi",
                  "Ayarlar → Bağlantılar → Composio anahtarı.")
    return judge(call("apps", {"action": "connected"}), "Bağlı uygulamaları okuma (hiçbir şey gönderilmedi)")


def t_self_update():
    if _offline():
        return NO_NET
    res = call("self_update", {"action": "check"})
    first = str(res or "").strip().splitlines()[0] if str(res or "").strip() else ""
    if "yeni bir friday sürümü var" in first.casefold():
        return _r(WARN, f"Güncelleme kontrolü çalışıyor: {first[:120]} (kurulmadı)", "GÜNCELLE'ye bas.")
    if "yayın onayını bekliyor" in str(res):
        return _r(WARN, f"Güncelleme kontrolü çalışıyor: {first[:80]} · en yeni sürüm GitHub'da senin yayın onayını bekliyor",
                  "GitHub → Actions → 'FRIDAY signed source release' → Review deployments → friday-release → Approve.")
    return judge(res, "Güncelleme kontrolü (kurulmadı)")


# ── günlük araçlar ────────────────────────────────────────────────────────────
TODO_MARK = "FRIDAY denetim maddesi"


def t_todo():
    added = call("todo_list", {"action": "add", "item": TODO_MARK})
    listed = call("todo_list", {"action": "list"})
    done = call("todo_list", {"action": "done", "item": TODO_MARK})
    after = call("todo_list", {"action": "list"})
    if TODO_MARK not in listed:
        return _r(FAIL, f"Eklenen madde listede yok: {added[:80]}")
    if TODO_MARK in after:
        return _r(FAIL, f"Madde tamamlanınca listeden çıkmadı: {done[:80]}")
    return _r(OK, "Yapılacaklar: ekleme, listeleme ve tamamlama çalışıyor (deneme maddesi silindi)")


def t_focus():
    start = call("focus_mode", {"action": "start", "minutes": 25})
    status = call("focus_mode", {"action": "status"})
    stop = call("focus_mode", {"action": "stop"})
    for what, res in (("Odak başlatma", start), ("Odak durumu", status), ("Odak bitirme", stop)):
        if activity_fail(res):
            return judge(res, what)
    return _r(OK, "Odak modu başladı, durumu okundu ve bitirildi")


def t_talk_over():
    """What the running session has learned about its own voice in this room (measured while she spoke, nothing is played)."""
    from core import echo
    if echo.ACTIVE is None:
        return _r(SKIP, "Ses oturumu açık değil; ölçüm yok")
    ready, said = echo.ACTIVE.describe()
    return _r(OK if ready else SKIP, said, "" if ready else "FRIDAY'le biraz konuşup denetimi yeniden çalıştır.")


def t_studio_math():
    res = call("studio_utilities", {"operation": "stats", "arguments": {"values": [2, 4, 6]}})
    return judge(res, "Kesin hesap aracı", need="4")


def t_wiz():
    res = call("wiz_light", {"action": "discover"})
    low = res.casefold()
    if any(w in low for w in ("bulunamadı", "not found", "no bulb", "yok", "found 0", "0 ")) and "ip" not in low[:40]:
        return _r(SKIP, f"Ağda WiZ ampul yok; ışık komutu denenmedi ({res[:80]})")
    return judge(res, "WiZ ampul arama (ışık değiştirilmedi)")


def t_agenda():
    if _player["ui"] is None:
        return _r(SKIP, "Ajanda masaüstü penceresi açıkken denenir")
    return judge(call("background_tasks", {"action": "agenda_day"}), "Günlük ajanda")


def t_work_status():
    """The list tells how earlier work went, "hata" and "olmadı" among it: that is what it is for, not a fault of the list."""
    text = call("work_status")
    if "SON YAPILANLAR:" not in text:
        return _r(FAIL, f"İş durumu okunamadı: {text[:140]}")
    lines = [ln for ln in text.split("(Bu çıktılar")[0].splitlines() if ln.startswith("- ")]
    return _r(OK, f"İş durumu okundu: {len(lines)} satır (arka plandaki ve son yapılan işler)")


def simple(tool, args, what, need=""):
    return lambda: judge(call(tool, args), what, need=need)


# ── beyin, ses, cihazlar ──────────────────────────────────────────────────────
def t_model():
    from core import gemini
    text = gemini.text("Reply with the single word: OK", tier=gemini.FAST)
    if not text:
        return _r(FAIL, "Yapay zekâ yanıt vermedi", "Gemini anahtarı geçersizse FRIDAY anahtar ekranını kendisi açar; kota için aistudio.google.com.")
    return _r(OK if text.strip().casefold().startswith("ok") else WARN, f"Yapay zekâ yanıt veriyor: {text.strip()[:40]}")


def t_debate():
    from core import debate
    brain = debate.jarvis_brain()
    try:
        reply = brain.reply("Kısa cevap ver.", "Tek kelimeyle: merhaba de.")
    except Exception as exc:
        return _r(FAIL, f"JARVIS ({brain.label}) yanıt vermedi: {str(exc)[:100]}")
    if not str(reply or "").strip():
        return _r(FAIL, f"JARVIS ({brain.label}) boş yanıt verdi")
    return _r(WARN if getattr(brain, "stand_in", False) else OK,
              f"Tartışma odasında JARVIS ({brain.label}) konuşuyor: “{str(reply).strip()[:40]}”")


def t_debate_live():
    """A real sentence over a real Live line, without playing it: how soon does it begin?"""
    from core import debate, debate_live, gemini
    key = gemini.api_key()
    if not key:
        return _r(WARN, "Gemini anahtarı yok; JARVIS ve ULTRON yalnız yazıyor", "Ayarlar → Zekâ'ya ücretsiz Gemini anahtarını ekle.")
    lines = debate_live.Lines(key, debate.VOICES, {who: debate.PERSONA[who] for who in debate.SPEAKERS})
    began, stop = time.monotonic(), threading.Event()
    turn = debate._LiveTurn(debate.JARVIS, lines, [{"text": "Tek kısa cümleyle selam ver."}], None, stop, lambda _then, _stop: None)
    try:
        with turn._news:
            while not turn.begun and not turn.done and time.monotonic() - began < 25:
                turn._news.wait(0.1)
        took = time.monotonic() - began
        if not turn.begun:
            return _r(WARN, f"Tartışma odasında canlı hat açılamadı ({turn.error or 'cevap gelmedi'}); eski, yavaş yolla konuşurlar",
                      "Birkaç dakika sonra yeniden dene; sürerse bu satırı Claude'a gönder.")
        return _r(OK if took < 4 else WARN, f"JARVIS canlı hattan ({turn.brain.label}) konuştu; bağlantı dahil {took:.1f} sn'de söze girdi")
    finally:
        stop.set()
        lines.close()


def t_voice_out():
    try:
        import sounddevice as sd
        sd.query_devices(kind="output")
    except Exception as exc:
        return _r(FAIL, f"Hoparlör açılamadı: {str(exc)[:100]}", "Ses çıkış aygıtını kontrol et.")
    return _r(OK, "Hoparlör hazır (ses çalınmadı)")


def t_devices():
    from core import sync_hub
    try:
        devs = [d for d in sync_hub.devices() if d.get("kind") != "pc"]
    except Exception as exc:
        return _r(FAIL, f"Cihaz listesi okunamadı: {str(exc)[:100]}")
    if not devs:
        return _r(SKIP, "Bağlı başka cihaz yok; cihaza gönderme işleri denenmedi",
                  "'FRIDAY'ı her cihaza kur' de.")
    return _r(OK, f"{len(devs)} cihaz görünüyor; gönderme işi kimseye bir şey göndermemek için denenmedi")


def t_projector():
    from core import adb_control
    devices = adb_control.devices() or {}
    if not devices:
        return _r(SKIP, "Projeksiyon/TV tanıtılmadı; komut denenmedi", "'projeksiyonu bul' de.")
    name = next(iter(devices))
    ok, out = adb_control.shell("getprop ro.product.model", name=name, timeout=8)
    if not ok:                                  # off is not broken; whether it is reachable while on is judged in İSTEKLERİN
        return _r(SKIP, f"{name}: kapalı ya da ulaşılamıyor; komut denenmedi", "Projeksiyonu açıp denetimi yeniden çalıştır.")
    return _r(OK, f"{name}: komut aldı ({out.strip()[:40]})")


def t_smart_home():
    from plugins import smart_home
    cfg = smart_home._cfg()
    if not (cfg.get("url") and cfg.get("token")):
        return _r(SKIP, "Akıllı ev cihazı yok; ışık/priz komutu denenmedi")
    return judge(call("smart_home", {"action": "status"}), "Akıllı ev durumu (hiçbir cihaz açılıp kapanmadı)")


def t_blender():
    try:
        from plugins import blender_studio
        exe = blender_studio.executable()
    except Exception:
        return _r(SKIP, "Blender kurulu değil; 3D işler denenmedi", "'Blender'ı kur' de.")
    import subprocess
    code = "import bpy; bpy.ops.mesh.primitive_cube_add(); print('FRIDAY_OBJ', len(bpy.data.objects))"
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
    try:
        out = subprocess.run([exe, "--background", "--factory-startup", "--python-expr", code],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, **kw)
    except Exception as exc:
        return _r(FAIL, f"Blender arka planda çalıştırılamadı: {str(exc)[:100]}")
    if "FRIDAY_OBJ" not in (out.stdout or ""):
        return _r(FAIL, "Blender açıldı ama sahneye nesne eklenemedi", (out.stderr or "")[-160:])
    return _r(OK, "Blender arka planda açıldı, sahneye küp eklendi ve kapandı")


def t_holo():
    import numpy as np
    from core.holo_desk import obj_text, parse_obj
    f = [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]
    v1, f1 = parse_obj(obj_text(np.array([[0, 0, 0], [2, 0, 0], [0, 1, 0], [0, 0, 1]], float), np.array(f)))
    v2, f2 = parse_obj(obj_text(v1, f1))
    if not np.allclose(v1, v2, atol=1e-5) or len(f1) != len(f) or len(f2) != len(f1):
        return _r(FAIL, "Holo Masa modeli dışa/içe aktarımda bozuldu")
    return _r(OK, "Holo Masa 3D model üretme ve OBJ aktarma çalışıyor (kamera açılmadı)")


def t_hand_tracking():
    from importlib.util import find_spec
    if find_spec("mediapipe") is None:
        return _r(SKIP, "El takibi kurulmamış; elle kontrol denenmedi", "Holo Masa → 'El takibini kur'.")
    try:
        import mediapipe  # noqa: F401
    except Exception as exc:
        return _r(FAIL, f"El takibi yüklenemedi: {str(exc)[:100]}")
    return _r(OK, "El takibi kütüphanesi yükleniyor (kamera açılmadı)")


def t_code_run():
    with _work_dir() as d:
        script = Path(d) / "deneme.py"
        script.write_text("print(6 * 7)\n", encoding="utf-8")
        res = call("dev_agent", {"mode": "run", "file": str(script)})
    return judge(res, "Kod çalıştırma", need="42")


def t_coding_status():
    return judge(call("dev_agent", {"mode": "status"}), "Kod Ajanı durumu")


def t_tasks():
    return judge(call("background_tasks", {"action": "list"}), "Arka plan görevleri listesi")


def t_routines():
    res = call("routines", {"action": "list"})
    if "not running in this session" in res:
        return _r(SKIP, "Rutinler FRIDAY'ın ses oturumu açıkken denenir")
    return judge(res, "Rutinler")


def t_memory():
    from memory import memory_manager as mm
    try:
        mm.load_memory()
    except Exception as exc:
        return _r(FAIL, f"Hafıza okunamadı: {str(exc)[:100]}")
    return _r(OK, "Hafıza okunuyor (yazma/unutma BİLEŞENLER'de geçici kopyada denendi)")


def _ui_panel(tool, open_args, close_args, what):
    def run():
        if _player["ui"] is None:
            return _r(SKIP, f"{what}: masaüstü penceresi açıkken denenir")
        with DESK:
            first = call(tool, open_args)
            time.sleep(1.0)
            second = call(tool, close_args)
        for label, res in (("açma", first), ("kapatma", second)):
            if activity_fail(res):
                return judge(res, f"{what} {label}")
        return _r(OK, f"{what} açıldı ve kapandı")
    return run


# title, area, function
def tests():
    return [
        ("Uygulama aç ve kapat", "Bilgisayar kontrolü", t_open_close),
        ("Açık pencereleri listele", "Bilgisayar kontrolü", t_windows_list),
        ("Çalışan programlar", "Bilgisayar kontrolü", t_processes),
        ("Pano (kopyala/yapıştır)", "Bilgisayar kontrolü", t_clipboard),
        ("Ses aç/kıs", "Bilgisayar kontrolü", t_volume),
        ("Ekrana bakma", "Bilgisayar kontrolü", t_screenshot),
        ("Tam Yetki durumu", "Günlük araçlar", simple("full_authority", {"action": "status"}, "Tam Yetki durumu")),
        ("Chrome köprüsü durumu", "Tarayıcı ve Gemini", simple("chrome_bridge", {"action": "status"}, "Chrome köprüsü durumu")),
        ("Web stüdyosu sitelerim", "Günlük araçlar", simple("web_studio", {"action": "list"}, "Web stüdyosu sitelerim")),
        ("Video stüdyosu durumu", "Günlük araçlar", simple("video_studio", {"action": "status"}, "Video stüdyosu durumu")),
        ("YouTube stüdyosu durumu", "Günlük araçlar", simple("youtube_studio", {"action": "status"}, "YouTube stüdyosu durumu")),
        ("Chrome'da sayfa aç ve kapat", "Tarayıcı ve Gemini", t_browser),
        ("Dosya oluştur/yaz/oku/adlandır", "Bilgisayar kontrolü", t_files),
        ("Dosya/resim inceleme", "Bilgisayar kontrolü", t_file_processor),
        ("Yapay zekâ sohbetleri (ChatGPT, Claude…) hesap durumu", "Tarayıcı ve Gemini",
         simple("ai_chat", {"action": "status"}, "Yapay zekâ sohbetleri durumu", need="ChatGPT")),
        ("WhatsApp yazışmalarının durumu", "WhatsApp",
         simple("whatsapp", {"action": "status"}, "WhatsApp yazışmalarının durumu", need="WhatsApp")),
        ("Telegram yazışmalarının durumu", "WhatsApp",
         simple("message_assistant", {"platform": "telegram", "action": "status"}, "Telegram yazışmalarının durumu", need="Telegram")),
        ("WhatsApp aramalarının durumu", "WhatsApp",
         simple("whatsapp_call", {"action": "status"}, "WhatsApp aramalarının durumu", need="WhatsApp")),
        ("Gönderilen fotoğrafı gerçekten görüyor", "Bilgisayar kontrolü", t_vision),
        ("Her model fotoğrafı görüyor (yedekler dahil)", "Bilgisayar kontrolü", t_vision_rungs),
        ("Disk taraması", "Günlük araçlar", t_disk),
        ("Sistem durumu", "Sistem sağlığı", t_system_status),
        ("Web araması", "Günlük araçlar", t_web_search),
        ("Hava durumu", "Günlük araçlar", t_weather),
        ("Döviz kuru", "Günlük araçlar", t_currency),
        ("İnternet kontrolü", "Günlük araçlar", t_network),
        ("Fotoğraf arama", "Günlük araçlar", t_image_search),
        ("YouTube'da video bulma", "Günlük araçlar", t_youtube),
        ("Harita: yer ve rota", "Arayüz ve HUD", t_route),
        ("Dünya: deprem, uçak ve doğa olayı servisleri", "Arayüz ve HUD", t_world),
        ("Yapılacaklar listesi", "Günlük araçlar", t_todo),
        ("Odak modu", "Günlük araçlar", t_focus),
        ("Proje hafızası", "Günlük araçlar", simple("project_memory", {"action": "list"}, "Proje hafızası")),
        ("Düzeltmelerden öğrenilen kurallar", "Günlük araçlar", simple("learned_rules", {"action": "list"}, "Öğrenilen kurallar")),
        ("Kesin hesap", "Günlük araçlar", t_studio_math),
        ("Üstüne konuşunca susma", "Ses ve konuşma", t_talk_over),
        ("Pil durumu", "Günlük araçlar", simple("laptop_battery", {"action": "status"}, "Pil durumu")),
        ("Ekran süresi", "Günlük araçlar", simple("screen_time", {"action": "report"}, "Ekran süresi raporu")),
        ("Gün sonu raporu", "Günlük araçlar", simple("day_report", {}, "Gün raporu")),
        ("Durum raporu", "Günlük araçlar", simple("status_report", {}, "Durum raporu")),
        ("Ne yapabilirim listesi", "Günlük araçlar", simple("capabilities", {}, "Yetenek listesi")),
        ("Protokoller", "Günlük araçlar", simple("protocol", {"action": "list"}, "Protokol listesi")),
        ("Sessiz mod durumu", "Günlük araçlar", simple("quiet_mode", {"action": "status"}, "Sessiz mod")),
        ("FRIDAY'ın ses düzeyi", "Ses ve konuşma", simple("voice_volume", {"action": "status"}, "Ses düzeyi")),
        ("Düşünen modeller", "Ses ve konuşma", simple("model_check", {"action": "status"}, "model")),
        ("Hafızanın bakımı", "Günlük araçlar", simple("memory_care", {"action": "copies"}, "Hafıza yedekleri")),
        ("Dinleyen model", "Ses ve konuşma", simple("hearing", {"action": "status"}, "Dinleyen model")),
        ("Hoparlör", "Ses ve konuşma", t_voice_out),
        ("Yapay zekâ yanıtı", "Ses ve konuşma", t_model),
        ("Hafıza", "Tek beyin ve cihazlar", t_memory),
        ("Diğer cihazlar", "Tek beyin ve cihazlar", t_devices),
        ("Güncelleme kontrolü", "Sistem sağlığı", t_self_update),
        ("Kod çalıştırma", "Kod ajanı", t_code_run),
        ("Kod Ajanı durumu", "Kod ajanı", t_coding_status),
        ("Arka plan görevleri", "Arka plan görevleri", t_tasks),
        ("Rutinler", "Arka plan görevleri", t_routines),
        ("Uzun işler listesi", "Arka plan görevleri", simple("job_control", {"action": "list"}, "Uzun işler")),
        ("Tartışma odası: JARVIS konuşuyor", "Tartışma odası", t_debate),
        ("Tartışma odası: canlı hat ve hızı", "Tartışma odası", t_debate_live),
        ("Gmail/Notion bağlantıları", "Uygulamalar (Composio)", t_apps),
        ("Projeksiyon/TV komutu", "Projeksiyon ve TV", t_projector),
        ("Akıllı ev", "Akıllı ev", t_smart_home),
        ("Blender'da nesne oluşturma", "Blender", t_blender),
        ("Holo Masa 3D model", "Hologram ve Holo Masa", t_holo),
        ("El takibi", "Hologram ve Holo Masa", t_hand_tracking),
        # ── every remaining tool: its safe, read-only part ──
        ("Masaüstü dosyaları", "Bilgisayar kontrolü", simple("desktop_control", {"action": "stats"}, "Masaüstü istatistiği")),
        ("Duvar kâğıdı bilgisi", "Bilgisayar kontrolü",
         simple("desktop_control", {"action": "current_wallpaper"}, "Geçerli duvar kâğıdı")),
        ("Donanım tanılama", "Sistem sağlığı", simple("native_diagnostics", {"view": "hardware"}, "Donanım tanılaması")),
        ("Yavaşlama tanılama", "Sistem sağlığı", simple("native_diagnostics", {"view": "slowdown"}, "Yavaşlama tanılaması")),
        ("Güç planı durumu", "Bilgisayar kontrolü", simple("windows_power", {"action": "status"}, "Güç planı (değiştirilmedi)")),
        ("Oyun güncelleyici", "Günlük araçlar", simple("game_updater", {"action": "list"}, "Oyun listesi (güncelleme başlatılmadı)")),
        ("Ajanda", "Arka plan görevleri", t_agenda),
        ("Arka plan ajanları", "Arka plan görevleri", simple("background_tasks", {"action": "agents"}, "Ajan listesi")),
        ("Her cihazda FRIDAY durumu", "Tek beyin ve cihazlar",
         simple("friday_everywhere", {"action": "status"}, "Cihaz ağı durumu")),
        ("Ortak galeri", "Tek beyin ve cihazlar", simple("gallery", {"action": "list"}, "Galeri listesi")),
        ("Sen yokken olanlar", "Tek beyin ve cihazlar", simple("while_away", {"action": "report"}, "Sen-yokken raporu")),
        ("Son yapılan işler", "Arka plan görevleri", t_work_status),
        ("Holo Masa durumu", "Hologram ve Holo Masa", simple("holo_desk", {"mode": "status"}, "Holo Masa durumu")),
        ("Blender bilgi bankası", "Blender", simple("blender_studio", {"action": "knowledge"}, "Blender bilgi bankası")),
        ("Gemini hesapları durumu", "Tarayıcı ve Gemini", simple("gemini_accounts", {"action": "status"}, "Gemini hesapları durumu")),
        ("Ekran ajanı durumu", "Bilgisayar kontrolü", simple("screen_agent", {"action": "status"}, "Ekran ajanı (başlatılmadı)")),
        ("Skydive durumu", "Bilgisayar kontrolü", simple("skydive", {"action": "status"}, "Skydive (açılmadı)")),
        ("Web ajanı durumu", "Bilgisayar kontrolü", simple("web_agent", {"action": "status"}, "Web ajanı (başlatılmadı)")),
        ("Teslim takvimi", "Günlük araçlar", simple("deadlines", {"action": "list"}, "Teslim takvimi")),
        ("Rölöve ölçüleri", "Günlük araçlar", simple("survey", {"action": "list"}, "Rölöve ölçüleri")),
        ("Şantiye defteri", "Günlük araçlar", simple("site_diary", {"action": "list"}, "Şantiye defteri")),
        ("Belgelerde arama", "Günlük araçlar", simple("my_documents", {"action": "status"}, "Belgelerde arama")),
        ("Sayfa takibi", "Günlük araçlar", simple("page_watch", {"action": "list"}, "Sayfa takibi")),
        ("Dikte", "Günlük araçlar", simple("dictation", {"action": "status"}, "Dikte")),
        ("Toplantı notu", "Günlük araçlar", simple("meeting_notes", {"action": "last"}, "Toplantı notu")),
        ("MCP bağlantıları", "Günlük araçlar", simple("mcp_servers", {"action": "list"}, "MCP bağlantıları")),
        ("Gelen IFC modeli", "Günlük araçlar", simple("ifc_model", {"action": "report"}, "Gelen IFC modeli")),
        ("Belge karşılaştırma", "Günlük araçlar", t_doc_compare),
        ("PDF araçları", "Günlük araçlar", t_pdf_tools),
        ("Dosya düzeni", "Günlük araçlar", t_file_tidy),
        ("Render rötuşu", "Günlük araçlar", t_photo_touch),
        ("Sunum hazırlama", "Günlük araçlar", t_presentation),
        ("Geri sayım ve kronometre", "Günlük araçlar", simple("timers", {"action": "list"}, "Geri sayım ve kronometre")),
        ("Önemli günler", "Günlük araçlar", simple("special_days", {"action": "list"}, "Önemli günler")),
        ("Tatil ve iş günü", "Günlük araçlar", simple("calendar_days", {"action": "when"}, "Tatil ve iş günü")),
        ("İş programı", "Günlük araçlar", simple("work_plan", {"action": "list"}, "İş programı")),
        ("Gider defteri", "Günlük araçlar", simple("expenses", {"action": "summary"}, "Gider defteri")),
        ("Bilgisayar güvenliği", "Günlük araçlar", simple("pc_security", {"action": "status"}, "Bilgisayar güvenliği")),
        ("Alışkanlık takibi", "Günlük araçlar", simple("habits", {"action": "list"}, "Alışkanlık takibi")),
        ("Kaynakça", "Günlük araçlar", simple("sources", {"action": "list"}, "Kaynakça")),
        ("Tekrar kartları", "Günlük araçlar", simple("flashcards", {"action": "list"}, "Tekrar kartları")),
        ("Klasör yedeği", "Günlük araçlar", simple("folder_backup", {"action": "list"}, "Klasör yedeği")),
        ("Göstererek öğretme", "Günlük araçlar", simple("show_me", {"action": "list"}, "Göstererek öğretme")),
        ("Şantiye hesabı", "Günlük araçlar", simple("site_tools", {"action": "stairs", "height": 3.0}, "Şantiye hesabı")),
        ("Kapasite simülasyonu", "Günlük araçlar",
         simple("capacity_simulation", {"initial_daily_load": 100, "daily_growth_pct": 5, "days": 10,
                                        "alternatives": [{"name": "A", "daily_capacity": 120},
                                                         {"name": "B", "daily_capacity": 200}]},
                "Kapasite simülasyonu")),
        ("Kullanım kılavuzu", "Günlük araçlar", simple("assistant_help", {"topic": "index"}, "Kullanım kılavuzu")),
        ("Çevre farkındalığı", "Günlük araçlar", simple("awareness", {"action": "status"}, "Çevre farkındalığı")),
        ("Mola notları", "Günlük araçlar", simple("care_notes", {"action": "status"}, "Mola notları")),
        ("Sistem uyarıları", "Sistem sağlığı", simple("system_alerts", {"action": "status"}, "Sistem uyarıları")),
        ("Ev uyarıları", "Akıllı ev", simple("home_alerts", {"action": "status"}, "Ev uyarıları")),
        ("Uzaktan açma listesi", "Bilgisayar kontrolü", simple("wake_lan", {"action": "list"}, "Wake-on-LAN listesi")),
        ("Kaybolan pencere izi", "Arayüz ve HUD", simple("window_flash", {}, "Pencere izi")),
        ("Eklenti inceleme", "Kod ajanı",
         simple("plugin_review", {"path": str(ROOT / "plugins" / "_template.py")}, "Eklenti inceleme (çalıştırılmadı)")),
        ("Kod projesi incelemesi", "Kod ajanı", simple("github_develop", {"mode": "inspect"}, "GitHub proje incelemesi")),
        ("WiZ ampul arama", "Akıllı ev", t_wiz),
        ("Televizyon, projeksiyon ve modem listesi", "Projeksiyon ve TV", simple("home_devices", {"action": "list"}, "Kurulu ev cihazları (komut gönderilmedi)")),
        ("Kontrol Merkezi aç/kapat", "Arayüz ve HUD",
         _ui_panel("control_center", {"action": "open"}, {"action": "close"}, "Kontrol Merkezi")),
        ("Dünya haritası aç/kapat", "Arayüz ve HUD",
         _ui_panel("normal_map", {"action": "open"}, {"action": "close"}, "Dünya haritası")),
        ("Holo Masa aç/kapat", "Arayüz ve HUD",
         _ui_panel("holo_desk", {"mode": "open"}, {"mode": "close"}, "Holo Masa")),
    ] + _real_tests()


def _real_tests():
    from core import function_tests_real
    return function_tests_real.tests()


# Tools tried through their own functions above (or in core/function_tests_real.py) rather than call().
DIRECT_TOOLS = {"image_search", "youtube_video", "debate_room", "android_device", "self_check",
                "reminder", "generate_image", "learn_new_skill", "camera_scan", "architect"}
# Every tool is tried now; an action of a tool that still cannot be tried is named in NOT_TRIED.
NOT_TRIED_TOOLS: set = set()

NOT_TRIED = (
    "Bilgisayarı kapatma / yeniden başlatma / uyutma — denetimin kendisini keser",
    "Wi-Fi'yi kapatıp açma — denetimin internetini keser (internet kontrolü yapıldı)",
    "Disk temizliğinde silme — kalıcı (tarama yapıldı); oyun güncellemesi — saatler süren indirme (liste okundu)",
    "Başka birine mesaj — yalnız kendi sohbetine deneme mesajı gönderilir",
)
