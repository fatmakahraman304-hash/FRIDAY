"""The December 2026 additions, tried for real in HER İŞ DENENİYOR.

  kendi Chrome'un   the FRIDAY Köprüsü extension opens a page in the owner's own
                    Chrome (a minimised window of its own), reads it and closes it
  Gemini            opens in the owner's Chrome, signed in, prompt box ready
  Arena             the design site opens in the owner's Chrome, signed in
  FreeLLMAPI        the local router answers with its model list
  GÜNCELLE onayı    the saved GitHub key is still accepted (read-only check)
  fare / klavye     hold, drag, modifier clicks, shortcuts: present and nothing left held
  akıcı ekran       one screen frame grabbed (nothing stored)
  Tam Yetki         money is never auto-approved; the audit itself always asks
  web / oyun        an existing site is served by the preview server, an existing
                    game is played headless for a few seconds
  arayüz            the arc reactor core is on the HUD; FRIDAY's face draws, talks and blinks

Nothing here sends anything to anyone, buys, installs or deletes.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import shutil
import time
import urllib.request

from core.function_tests import FAIL, OK, SKIP, WARN, _offline, _player, _r, NO_NET

AUDIT_JOB = "denetim"


def _bridge_or_reason():
    """(bridge, '') when the owner's Chrome can be used, else (None, why)."""
    try:
        from core import chrome_bridge
    except Exception as exc:
        return None, f"Chrome köprüsü yüklenemedi: {str(exc)[:80]}"
    why = chrome_bridge.why_not()
    if why:
        return None, why
    return chrome_bridge.Bridge.get(), ""


def own_only() -> bool:
    try:
        from core import chrome_bridge
        return chrome_bridge.own_only()
    except Exception as e:
        _swallowed(e)
        return True


SEPARATE_CHROME_OFF = ("FRIDAY'in ayrı Chrome penceresi kapalı: her şey senin Chrome'unda yapılıyor "
                       "(aşağıdaki 'kendi Chrome'un' satırlarına bak)")


# ── kendi Chrome'un ──────────────────────────────────────────────────────────
def t_own_chrome():
    """A page opened in the owner's Chrome through the extension, read, its window closed."""
    from core import chrome_bridge, web_studio
    bridge, why = _bridge_or_reason()
    if bridge is None:
        return _r(WARN, why, "Chrome'u aç; chrome://extensions sayfasında FRIDAY Köprüsü açık olsun.")
    have, shipped = bridge.version or "?", chrome_bridge.shipped_version()
    # a throw-away page beside the user's sites, served by the same preview server
    # (url_for serves Documents/FRIDAY), so an open site preview keeps working
    d = web_studio.GAMES_ROOT.parent / "_denetim" / "kopru"
    text = ""
    try:
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text("<!doctype html><meta charset=\"utf-8\"><title>FRIDAY denetim</title>"
                                      "<p>FRIDAY köprü denetimi tamam</p>", "utf-8")
        bridge.call("open", 60, job=AUDIT_JOB, url=web_studio.url_for(d))
        got = bridge.call("page_text", 20, job=AUDIT_JOB) or {}
        text = str(got.get("text", "") if isinstance(got, dict) else got)
    except Exception as exc:
        return _r(FAIL, f"Kendi Chrome'unda sayfa açılamadı: {str(exc)[:160]}")
    finally:
        try:
            bridge.call("close", 10, job=AUDIT_JOB)
        except Exception as e:
            _swallowed(e)
        shutil.rmtree(d.parent, ignore_errors=True)      # only the audit's own folder
    if "köprü denetimi tamam" not in text:
        return _r(FAIL, f"Sayfa kendi Chrome'unda açıldı ama okunamadı ({text[:80]!r})")
    notes = []
    if shipped and have != shipped:
        notes.append(f"uzantı {have}, FRIDAY'deki {shipped}: kendini yenilemesi bekleniyor")
    if not own_only():
        notes.append("'yalnız kendi Chrome'um' ayarı kapalı: köprü yoksa ayrı FRIDAY penceresi açılabilir")
    status = WARN if notes else OK
    return _r(status, f"Kendi Chrome'unda küçültülmüş pencerede sayfa açıldı, okundu ve kapandı (uzantı {have})"
              + (" · " + " · ".join(notes) if notes else "; ayrı FRIDAY penceresi kullanılmıyor"))


def t_page_in_background():
    """example.com in a minimised window of its own in the owner's Chrome, read, closed — or None
    when the bridge is not there (the caller then uses the older, visible way)."""
    bridge, _why = _bridge_or_reason()
    if bridge is None:
        return None
    job = "denetim-sayfa"
    try:
        bridge.call("open", 60, job=job, url="https://example.com")
        got = bridge.call("url", 10, job=job) or {}
    except Exception as exc:
        return _r(FAIL, f"Chrome'da sayfa açılamadı: {str(exc)[:120]}")
    finally:
        try:
            bridge.call("close", 10, job=job)
        except Exception as e:
            _swallowed(e)
    if "Example Domain" not in str(got.get("title", "")):
        return _r(FAIL, f"Sayfa açıldı ama başlığı okunamadı ({str(got)[:80]})")
    return _r(OK, "Chrome'unda arka planda (küçültülmüş ayrı pencerede) sayfa açıldı, okundu ve penceresi kapatıldı; "
                  "senin sekmelerine dokunulmadı")


def _gemini_state():
    import asyncio
    from core import gemini_web
    drv = gemini_web.GeminiBridge.get()

    async def go():
        await drv._goto(gemini_web.account_url(0))
        await asyncio.sleep(5)
        return await drv.state()
    try:
        return asyncio.run(go())
    finally:
        try:
            drv.bridge.call("close", 10, job=drv.JOB)
        except Exception as e:
            _swallowed(e)


def t_gemini_own():
    """Gemini in the owner's Chrome: signed in, prompt box ready — nothing generated."""
    if _offline():
        return NO_NET
    bridge, why = _bridge_or_reason()
    if bridge is None:
        return _r(WARN, "Gemini denenemedi: " + why, "Chrome'u aç; FRIDAY Köprüsü uzantısı açık olsun.")
    from core import gemini_web
    try:
        state = _gemini_state()
    except Exception as exc:
        return _r(FAIL, f"Gemini kendi Chrome'unda açılamadı: {str(exc)[:160]}")
    if state.get("captcha") or state.get("login"):
        return _r(WARN, "Gemini kendi Chrome'unda açıldı ama Google girişi istiyor",
                  "Chrome'unda gemini.google.com'a bir kez giriş yap.")
    if not state.get("editor"):
        return _r(WARN, "Gemini kendi Chrome'unda açıldı ama yazı kutusu bulunamadı (sayfa değişmiş olabilir)",
                  "Ekran görüntüsünü gönder; Gemini sürücüsü yeni sayfaya uyarlanır.")
    return _r(OK, "Gemini kendi Chrome'unda açıldı, oturum açık, yazı kutusu hazır (hiçbir şey üretilmedi); "
              + gemini_web.summary())


def t_arena():
    """Arena (web and game design) in the owner's Chrome: opens, signed in, prompt box — nothing sent."""
    if _offline():
        return NO_NET
    bridge, why = _bridge_or_reason()
    if bridge is None:
        return _r(WARN, "Arena denenemedi: " + why)
    from core import arena_web
    if not arena_web.available():
        return _r(WARN, "Arena için uzantı eski; kendini yenileyince hazır olur")
    a = arena_web.Arena()
    try:
        a.call("open", 60, url=a.home + "/code")
        time.sleep(6)
        st = a.state()
    except Exception as exc:
        return _r(FAIL, f"Arena kendi Chrome'unda açılamadı: {str(exc)[:160]}")
    finally:
        try:
            a.call("close", 10)
        except Exception as e:
            _swallowed(e)
    if st.get("captcha") or st.get("login"):
        return _r(WARN, "Arena açıldı ama giriş / doğrulama istiyor; tasarımlarda FRIDAY pencereyi öne getirip bekler",
                  "Chrome'unda arena.ai'ye bir kez giriş yap.")
    if not st.get("editor"):
        return _r(WARN, "Arena açıldı ama yazı kutusu bulunamadı (sayfa değişmiş olabilir); tasarımlar Gemini'yle yapılır",
                  "Arena sayfasının ekran görüntüsünü gönder; sürücü uyarlanır.")
    return _r(OK, "Arena (Code) kendi Chrome'unda açıldı, yazı kutusu hazır: site ve oyun tasarımları buradan "
                  "(hiçbir şey gönderilmedi)")


# ── modeller ve güncelleme ──────────────────────────────────────────────────
def t_freellmapi():
    """The local FreeLLMAPI router: running and listing models."""
    from core import freellmapi
    base = freellmapi.base_url("")
    started = ""
    if not freellmapi.running(base):
        started = freellmapi.start(wait=30)       # closed: FRIDAY opens the desktop app itself
        base = freellmapi.base_url("")
    try:
        with urllib.request.urlopen(base + "/models", timeout=8) as r:
            data = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return _r(OK, f"FreeLLMAPI çalışıyor ({base}); model listesi anahtar istiyor — FRIDAY kayıtlı anahtarla kullanır")
        return _r(WARN, f"FreeLLMAPI cevap verdi ama hata: {exc.code}")
    except Exception:
        return _r(WARN, f"FreeLLMAPI çalışmıyor ({base}; açmayı denedim: {started or '—'}); FRIDAY diğer ücretsiz modellere geçiyor",
                  "FreeLLMAPI programını bir kez elle aç ve FRIDAY açıkken çalışır bırak: FRIDAY programın yerini "
                  "öğrenir, bundan sonra kapalıysa kendisi açar.")
    n = len(data.get("data") or [])
    note = " · FRIDAY kapalı olduğunu görüp kendisi başlattı" if started.startswith("başlatıldı") else ""
    exe = freellmapi.remember()
    if exe and not started:
        note += " · programın yeri hatırlandı; kapanırsa FRIDAY kendisi açar"
    return _r(OK, f"FreeLLMAPI çalışıyor ({base}): {n} model; FRIDAY'in hızlı/akıllı/kod sıralarında ilk sırada" + note)


def t_release_token():
    """The GitHub key that GÜNCELLE uses to approve signing: saved and accepted (read-only)."""
    from core import release_approval
    tok = release_approval.token()
    if not tok:
        return _r(SKIP, "GÜNCELLE onay anahtarı kayıtlı değil; ilk güncellemede sorulur")
    if _offline():
        return NO_NET
    req = urllib.request.Request("https://api.github.com/rate_limit",
                                 headers={"Authorization": f"Bearer {tok}", "User-Agent": "Friday-Audit"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            core_limit = (json.loads(r.read() or b"{}").get("resources") or {}).get("core") or {}
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            return _r(WARN, "GÜNCELLE onay anahtarı GitHub'da geçersiz ya da süresi dolmuş",
                      "GÜNCELLE'ye basınca yeni anahtar sorulur.")
        return _r(WARN, f"GitHub anahtarı denetlenemedi ({exc.code})")
    except Exception as exc:
        return _r(WARN, f"GitHub'a ulaşılamadı ({str(exc)[:80]})")
    return _r(OK, f"GÜNCELLE onay anahtarı geçerli: imzalamayı FRIDAY'den onaylarsın; saatlik sınır "
                  f"{core_limit.get('limit', '?')} (kalan {core_limit.get('remaining', '?')})")


# ── bilgisayar kontrolü ─────────────────────────────────────────────────────
def t_input_ops():
    """Hold, drag, modifier clicks, held keys, shortcuts: all there, nothing left held down."""
    from core import screenact, screen_agent
    need = ("mouse_down", "mouse_up", "modifier_click", "hold_key", "drag", "right_click", "double_click", "press")
    missing = [n for n in need if not callable(getattr(screenact, n, None))]
    if missing:
        return _r(FAIL, "Eksik fare/klavye işleri: " + ", ".join(missing))
    acts = set(screen_agent.ACTIONS)
    want = {"mouse_down", "mouse_up", "modifier_click", "hold_key", "triple_click", "middle_click"}
    if not want <= acts:
        return _r(FAIL, "Ekran ajanı bazı işleri bilmiyor: " + ", ".join(sorted(want - acts)))
    try:
        screenact.release_all()
        left = screenact.held()
    except Exception as exc:
        return _r(FAIL, f"Basılı tuşları bırakma çalışmadı: {str(exc)[:100]}")
    if any(left.values()) if isinstance(left, dict) else left:
        return _r(WARN, f"Basılı kalan tuş/fare var: {left}")
    ok, why = screenact.available()
    return _r(OK if ok else WARN,
              f"Fare: basılı tut, sürükle, sağ/orta/üçlü tık, Ctrl/Shift+tık; klavye: basılı tutma ve "
              f"{len(screen_agent.SHORTCUTS)} kısayol hazır; hiçbir tuş basılı kalmadı"
              + ("" if ok else f" · şu an kullanılamıyor: {why}"))


def t_screen_stream():
    """The fluid screen agent's live view: one frame grabbed, nothing stored."""
    from core import screen_stream, screen_agent
    try:
        t0 = time.monotonic()
        frame = screen_stream.default_grab()
        ms = int((time.monotonic() - t0) * 1000)
    except Exception as exc:
        return _r(FAIL, f"Canlı ekran görüntüsü alınamadı: {str(exc)[:120]}")
    if frame is None:
        return _r(SKIP, "Bu oturumda ekran yok; canlı ekran denenmedi")
    return _r(OK, f"Akıcı ekran modu hazır: canlı kare {ms} ms'de alındı (kaydedilmedi); bir bakışta "
                  f"{screen_agent.FLUID_BATCH} adım")


def t_full_authority():
    """Tam Yetki: off or on, money is never auto-approved and the audit always asks."""
    from core import full_authority as fa
    if not fa.money("kartımla 500 TL öde"):
        return _r(FAIL, "Tam Yetki para işini tanımadı (ödeme otomatik onaylanabilirdi)")
    with fa.suspended():
        if fa.allows("hud", "bilgisayarı kapat"):
            return _r(FAIL, "Denetim sırasında Tam Yetki soruları kendisi onayladı")
    state = "açık" if fa.enabled() else "kapalı"
    return _r(OK, f"Tam Yetki {state}; para ve ödeme hiçbir zaman otomatik onaylanmaz, denetim sırasında her şey sorulur")


# ── web / oyun stüdyosu ─────────────────────────────────────────────────────
def t_site_preview():
    """An existing site served by the local preview server."""
    from code_chat import arena
    from core import web_studio
    sites = [d for d in web_studio.list_sites() if (arena.home(d) / "index.html").is_file()]
    if not sites:
        return _r(SKIP, "Dosyaları bu bilgisayarda olan bir site yok; önizleme denenmedi", "FRIDAY'e 'bana bir web sitesi tasarla' de.")
    d = sites[0]
    try:
        url = web_studio.url_for(arena.home(d))
        with urllib.request.urlopen(url, timeout=10) as r:
            body = r.read(200_000).decode("utf-8", "ignore")
    except Exception as exc:
        return _r(FAIL, f"'{d.name}' önizlemesi açılamadı: {str(exc)[:120]}")
    if "<" not in body:
        return _r(FAIL, f"'{d.name}' önizlemesi boş geldi")
    who = " (Arena)" if arena.designs(d) else ""
    return _r(OK, f"Site önizlemesi çalışıyor: '{d.name}'{who} yerel sunucudan açıldı ({len(body) // 1024 or 1} KB)")


def t_game_play():
    """An existing game played headless for a few seconds: it draws, moves, takes keys, no errors."""
    from code_chat import arena
    from core import web_studio
    games = web_studio.list_sites(games=True)
    if not games:
        return _r(SKIP, "Henüz oyun yapılmadı; oynatma denenmedi", "FRIDAY'e 'bana bir oyun yap' de.")
    d = games[0]
    index = arena.home(d) / "index.html"
    if not index.exists():
        return _r(SKIP, f"'{d.name}' oyununun dosyası bu bilgisayarda değil")
    problems, note = web_studio.game_check(index)
    if note and not problems:
        return _r(SKIP, f"'{d.name}': {note}")
    if problems:
        return _r(WARN, f"'{d.name}' oyununda sorun: " + "; ".join(problems[:3]),
                  "FRIDAY'e 'oyunu düzelt' de.")
    return _r(OK, f"'{d.name}' oyunu görünmez tarayıcıda oynatıldı: çiziyor, hareket ediyor, tuşlara cevap veriyor, hata yok")


# ── arayüz ──────────────────────────────────────────────────────────────────
def t_reactor():
    """The arc reactor core is on the HUD, with live processor/memory arcs (read only)."""
    try:
        from gui.hud import HudCanvas
        from gui.reactor import ArcReactor
    except Exception as exc:
        return _r(FAIL, f"Ark reaktörü yüklenemedi: {str(exc)[:100]}")
    ui = _player.get("ui")
    win = getattr(ui, "_win", None) if ui is not None else None
    if win is None:
        return _r(SKIP, "Pencere yok; arayüz denenmedi")
    huds = win.findChildren(HudCanvas)
    if not huds or not isinstance(getattr(huds[0], "_reactor", None), ArcReactor):
        return _r(FAIL, "HUD'da ark reaktörü bulunamadı")
    extra = " · TAM YETKİ işareti hazır" if hasattr(huds[0], "_paint_authority") else ""
    return _r(OK, "Ark reaktörü HUD'da: mavi çekirdek, işlemci/bellek halkaları, ses spektrumu, "
                  "petek + veri akışı arka planı" + extra)


def t_face():
    """FRIDAY's face is drawn off screen: talking and blinking must change the picture."""
    try:
        from PyQt6.QtGui import QImage, QPainter
        from core.friday_face import Art, Face
        if Art.get(wait=True) is None:
            return _r(FAIL, f"FRIDAY'in yüzü yüklenemedi: {Art._error[:120]}", "FRIDAY'i GÜNCELLE'den yeniden güncelle.")
        face, seen = Face(), []
        for mouth, open_ in ((0.0, 1.0), (0.9, 1.0), (0.0, 0.0)):
            image = QImage(320, 280, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = QPainter(image)
            try:
                face.paint(p, 160, 140, 270, mouth=mouth, open_=open_, t=1.0)
                face.paint(p, 160, 140, 270, mouth=mouth, open_=open_, t=2.0)
            finally:
                p.end()
            seen.append(bytes(image.constBits().asarray(image.sizeInBytes())))
    except Exception as exc:
        return _r(FAIL, f"FRIDAY'in yüzü çizilemedi: {str(exc)[:120]}")
    if len(set(seen)) != 3:
        return _r(FAIL, "FRIDAY'in yüzü çiziliyor ama ağzı ya da gözleri hareket etmiyor")
    return _r(OK, "FRIDAY'in yüzü çiziliyor; konuşunca dudakları, göz kırpınca göz kapakları hareket ediyor")


# ── WhatsApp ────────────────────────────────────────────────────────────────
def t_whatsapp_app():
    """WhatsApp Desktop is installed (FRIDAY sends and reads through it)."""
    import os
    import subprocess
    if os.name != "nt":
        return _r(SKIP, "WhatsApp Masaüstü denetimi Windows'ta yapılır")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-AppxPackage -Name '*WhatsApp*' | Select-Object -First 1).Version"],
                             capture_output=True, text=True, errors="replace", timeout=25, creationflags=0x08000000).stdout.strip()
    except Exception as exc:
        return _r(WARN, f"WhatsApp kurulumu okunamadı: {str(exc)[:80]}")
    if not out:
        return _r(FAIL, "WhatsApp Masaüstü kurulu değil; FRIDAY WhatsApp'tan mesaj gönderemez",
                  "Microsoft Store'dan WhatsApp'ı kur (ücretsiz) ve telefonunla bir kez eşle.")
    return _r(OK, f"WhatsApp Masaüstü kurulu (sürüm {out})")


def t_whatsapp_self():
    """Who 'kendime' is in WhatsApp: the audit sends its test message only there."""
    from core import audit_mode
    me = audit_mode._self_contact()
    if not me:
        return _r(WARN, "WhatsApp'taki kendi sohbetinin adı kayıtlı değil; mesaj denemesi yapılamıyor",
                  "FRIDAY'e 'denetim için kendime mesaj adım: <WhatsApp'taki kendi adın>' de.")
    return _r(OK, f"Denetim WhatsApp'ta yalnız kendi sohbetine ({me}) yazar; başkasına asla göndermez, onay da sormaz")


def t_whatsapp_web():
    """WhatsApp Web in the owner's Chrome is signed in and its chat list can be read. Opens no chat, writes nothing."""
    from core import chrome_bridge, whatsapp_web
    if not chrome_bridge.available():
        return _r(SKIP, "Chrome'daki FRIDAY Köprüsü bağlı değil; WhatsApp yazışması denenemedi")
    wa, reused = whatsapp_web.WhatsApp(), True
    try:
        reused = bool((wa._call("wa_open", 60) or {}).get("reused"))
        wa.ready()
        n = len(wa.chats())
    except Exception as exc:
        return _r(WARN, f"WhatsApp Web kullanılamıyor: {str(exc)[:200]}", "Chrome'da web.whatsapp.com'u açıp karekodu telefonunla okut.")
    finally:
        if not reused:
            try:
                chrome_bridge.Bridge.get().call("close", 10, job="whatsapp")
            except Exception as exc:
                _swallowed(exc)
    return _r(OK if n else WARN, f"WhatsApp Web açık, {n} sohbet görünüyor (hiçbiri açılmadı)" if n else "sohbet listesi okunamadı")


def tests():
    return [
        ("WhatsApp Web: yazışma ve rehber için oturum", "WhatsApp", t_whatsapp_web),
        ("WhatsApp Masaüstü kurulu", "WhatsApp", t_whatsapp_app),
        ("WhatsApp: kendi sohbetin", "WhatsApp", t_whatsapp_self),
        ("Kendi Chrome'unda sayfa aç, oku, kapat (köprü)", "Tarayıcı ve Gemini", t_own_chrome),
        ("Gemini kendi Chrome'unda (oturum, yazı kutusu)", "Tarayıcı ve Gemini", t_gemini_own),
        ("Arena kendi Chrome'unda (site / oyun tasarımı)", "Tarayıcı ve Gemini", t_arena),
        ("FreeLLMAPI (ücretsiz model yönlendirici)", "Sistem sağlığı", t_freellmapi),
        ("GÜNCELLE'den imza onayı (GitHub anahtarı)", "Sistem sağlığı", t_release_token),
        ("Fare ve klavye: basılı tut, sürükle, kısayollar", "Bilgisayar kontrolü", t_input_ops),
        ("Akıcı ekran modu (canlı görüntü)", "Bilgisayar kontrolü", t_screen_stream),
        ("Tam Yetki koruması (para asla otomatik değil)", "Bilgisayar kontrolü", t_full_authority),
        ("Web stüdyosu önizlemesi", "Arayüz ve HUD", t_site_preview),
        ("Oyun stüdyosu: oyunu oynatma", "Arayüz ve HUD", t_game_play),
        ("Ark reaktörü arayüzü", "Arayüz ve HUD", t_reactor),
        ("FRIDAY'in yüzü: konuşma ve göz kırpma", "Arayüz ve HUD", t_face),
    ]
