"""Trials of the files that no other trial ever ran — found by measuring (core/audit_cover.py), not by remembering."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import io
import json
import re
import sys
import time
import types
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, patch, picture, server, use


def _raises(kind, fn, *a, **k) -> str:
    try:
        fn(*a, **k)
    except kind as exc:
        return str(exc) or type(exc).__name__
    raise AssertionError(f"{getattr(fn, '__name__', fn)} kabul etti: {str(a)[:80]}")


@trial("no_such_step", "sahte pencere")
def _no_such_step(_tmp):
    """Every tool, asked for a step it does not have: nothing starts, no question is put to the user, nothing is said to be done."""
    from core import audit_cover
    from core import feature_catalog as fc
    says_done = re.compile(r"status=(?:done|started|unverified)|\[STARTED\]|\b(?:başladı|başlattım|başlıyor|açıyorum|açılıyor|kapatılıyor|kaydettim|yazıldı|silindi|gönderildi|durdurdum|kuruldu)\b", re.I)
    wrong, n = [], 0
    with approve(False) as asked:
        for name, text in sorted(fc.declarations().items()):
            if not text.lstrip().startswith("{"):                     # the conversation's own tools (undo, save_memory …) are not run through the registry
                continue
            props = (json.loads(text).get("parameters") or {}).get("properties") or {}
            key = next((k for k in audit_cover._ACTION_KEYS if k in props and k != "view"), "")
            if not key:
                continue
            before = len(asked)
            said = use(name, {key: "olmayan_adim"}, Screen())
            n += 1
            if says_done.search(said) or len(asked) > before:
                wrong.append(f"{name}: {said[:90] if len(asked) == before else 'onay sordu: ' + asked[-1][0]}")
    need(not wrong, f"olmayan adımla iş başladı: {'; '.join(wrong)[:600]}")
    return True, f"{n} araca olmayan bir adım söylendi; hiçbiri iş başlatmadı, yaptım demedi"


@trial("every_page", "ekransız pencere")
def _pages(tmp):
    """Every button and voice command that opens something in FRIDAY's window: it opens, without an error, and Home closes it."""
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from gui import ui_tour
    from gui.window import MainWindow
    app = QApplication.instance() or QApplication(["friday-deneme"])
    wrong, n = [], 0
    with patch("core.wake_word.is_ready", return_value=False):
        w = MainWindow("")
        w._ready = True
        w.resize(1366, 728)                                          # a common laptop's screen, less its task bar
        w.show()
        ui_tour.pump(0.3)
        for title, opener, *_ in ui_tour.entries(w, False):
            w.close_all()
            ui_tour.pump(0.05)
            before = ui_tour.snapshot(w)
            asked = []

            def dialog(asked=asked):                         # a window that waits for an answer: seen, and closed with it
                m = QApplication.activeModalWidget()
                if m is not None and not asked:
                    asked.append(m)
                    m.close()
            timer = QTimer()
            timer.timeout.connect(dialog)
            timer.start(150)
            with ui_tour._Errors() as caught:
                opener()
                ui_tour.pump(0.25)
            timer.stop()
            errors = [e for e in caught.items if "OpenGL" not in e]
            if errors or not asked and not ui_tour.changes(before, ui_tour.snapshot(w)):
                wrong.append(f"{title}: {errors[0][:100] if errors else 'açılmadı'}")
            elif not asked and (tight := ui_tour.cut_words(w)):
                ui_tour.pump(0.5)                                    # still growing to its size?
                tight = [t for t in ui_tour.cut_words(w) if t in tight]
                if tight:
                    wrong.append(f"{title}: sığmayan yazı: {', '.join(tight[:3])}")
            ui_tour.reset(w, before)
            n += 1
        w.close()
        w.deleteLater()
        ui_tour.pump(0.1)
    need(app and n > 24 and not wrong, "; ".join(wrong)[:380] or f"yalnız {n} sayfa")
    return True, f"{n} düğme ve sesli komut açıldı, hata vermedi, yazıları sığdı, kapandı"


@trial("side_panels", "ekransız pencere")
def _side(tmp):
    """The panels that open on their own: the read book, the scan result, the code hologram, a tool waiting for a yes, a web page."""
    from PyQt6.QtWidgets import QApplication, QWidget

    from gui import ui_tour
    app = QApplication.instance() or QApplication(["friday-deneme"])
    host = QWidget()
    host.resize(1280, 800)
    host.show()
    with ui_tour._Errors() as caught:
        from PIL import Image

        from gui import tool_approval
        from gui.agent_overlay import AgentOverlay
        from gui.book_panel import BookPanel
        from gui.code_holo import CodeHolo
        from gui.scan_panel import ScanPanel
        from gui.studio_workspace import WorkspaceDialog
        from gui.web_panel import WebPanel
        jpg = tmp / "x.jpg"
        Image.open(picture(tmp / "x.png")).convert("RGB").save(jpg)
        scan, book, code = ScanPanel(host), BookPanel(host), CodeHolo(host)
        scan.show_scan(jpg.read_bytes(), {"source": "kamera", "summary": "Bir maket", "details": ["Ahşap"], "qr": ["https://ornek.test"], "books": [{"title": "Kesit", "author": "B"}], "notice": ""})
        book.show_pages("Kesit", [(f"Sayfa {n}", "metin", "https://ornek.test") for n in range(6)])
        first = book.index
        book.turn(1)
        moved = book.index
        book.turn(-1)
        need((first, moved, book.index) == (0, 2, 0), "kitabın sayfası çevrilmedi")
        for e in ({"type": "start", "module": "kahve"}, {"type": "plan", "steps": ["yaz", "dene"]}, {"type": "write", "path": "a.py", "content": "x = 1\ny = 2\n"}, {"type": "run", "command": "test"},
                  {"type": "run_result", "command": "test", "code": 0}, {"type": "finish"}):
            code.on_event(e)
        need(code.state["phase"] == "done" and "a.py" in code.state["done"], "kod hologramı işi bitmiş göstermedi")
        ring = AgentOverlay()
        ring.status("Menüyü açıyorum", "2. adım", ["aç", "seç"], 1)
        ring.ring("click")
        desk, web = WorkspaceDialog(host), WebPanel(host)
        web.show_url("about:blank", "Deneme")
        for w in (scan, book, code, ring, desk, web):
            w.resize(900, 600)
            w.show()
            ui_tour.pump(0.1)
            need(not w.grab().isNull(), f"{type(w).__name__} çizilmedi")
        said = tool_approval.text({"name": "kur_bak", "agent": "FRIDAY kod modeli", "request": "doların kuru", "description": "Kur okur", "risks": ["ağ"], "flags": ["ağ"], "problems": [], "problem": "", "summary": "", "version": 1,
                                   "permissions": {}, "sha256": "ab" * 32, "learned": True, "hosts": []})
        need("kur_bak" in said, "araç onayında aracın adı yok")
        web.clear()
        for w in (scan, book, code, ring, desk, web, host):
            w.hide()
            w.deleteLater()
        ui_tour.pump(0.1)
    errors = [e for e in caught.items if "OpenGL" not in e]
    need(app and not errors, str(errors)[:300])
    return True, "tarama, kitap, kod hologramı, ekran ajanı ve çalışma alanı çizildi; araç onayı ne istediğini yazdı"


@trial("second_voice", "sahte servis")
def _second(_tmp):
    """The second way to talk (own model + speech) and every provider card: FRIDAY's own 100-point check of them, in this copy."""
    from providers import _tests
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        bad = asyncio.run(_tests.main())
    need(not bad and _tests._ok > 80, f"{_tests._fail} başarısız: {_tests._failures[:3]}")
    return True, f"ikinci ses motorunda ve sağlayıcılarda {_tests._ok} kontrol geçti"


@trial("openai_voice", "sahte OpenAI bağlantısı")
def _openai(_tmp):
    """The optional OpenAI voice: off without consent, a sentence said is sent once, the answer's sound and words come back, tools stay shut."""
    from providers import realtime_apps as ra, realtime_phone_reply as pr, realtime_recall as rr, realtime_settings as rs, realtime_tools as rt
    from providers.engine_realtime import RealtimeEngine
    from providers.realtime_local_turns import END_FRAMES, FRAME_BYTES, START_FRAMES, LocalTurns
    from providers.realtime_session import RealtimeSession
    need(not rs.validate_settings({"api_key": "x", "cloud_consent": True})["microphone"], "mikrofon izinsiz açık")
    _raises((ValueError, RuntimeError), rs.validate_settings, {"api_key": "x"})

    class Socket:
        def __init__(self, events):
            self.events, self.sent, self.closed = deque([{"type": "session.updated"}, *events]), [], False

        async def recv(self):
            return json.dumps(self.events.popleft())

        async def send(self, raw):
            self.sent.append(json.loads(raw))

        async def close(self):
            self.closed = True
    sound = base64.b64encode(b"\x01\x00" * 10).decode()
    ws = Socket([{"type": "response.created", "response": {"id": "r1"}}, {"type": "response.output_audio.delta", "response_id": "r1", "delta": sound},
                 {"type": "response.output_audio_transcript.done", "response_id": "r1", "transcript": "Merhaba patron"},
                 {"type": "response.done", "response": {"id": "r1", "status": "completed"}}])

    async def talk():
        session = RealtimeSession(ws)
        await session.start()
        engine, got = RealtimeEngine(session, lambda *_: None), []
        await engine.send_client_content(turns={"parts": [{"text": "Selam"}]})
        await asyncio.wait_for(engine._gen, 5)
        async with contextlib.aclosing(engine.receive()) as stream:
            async for m in stream:
                got.append(m)
                if m.server_content and m.server_content.turn_complete:
                    break
        await engine.close()
        return got
    got = asyncio.run(talk())
    need(any(m.data for m in got) and "Merhaba patron" in str([m.server_content for m in got]) and ws.closed, "ses ya da söz gelmedi")
    need(sum(e["type"] == "response.create" for e in ws.sent) == 1 and "Selam" in str(ws.sent), "söz gitmedi ya da iki kez gitti")
    voice, still, ear = b"\x00\x10" * (FRAME_BYTES // 2), b"\0" * FRAME_BYTES, LocalTurns()
    need(list(ear.feed(still * 50)) == [] and len(list(ear.feed(voice * START_FRAMES + still * END_FRAMES))) == 1, "sözün bittiğini anlamadı")
    need(json.loads(rr.phone_payload("Merhaba"))["historical_records"] == "", "telefona geçmiş sızdı")
    need(rt.declaration() and rt.app_declaration() and pr.reply_message(b"\x01\x00" * 400), "telefon cevabı ya da araç tanımı boş")
    need("NOT EXECUTED" in ra.launch("cmd /c del"), "izin listesinde olmayan programı açtı")
    return True, "izinsiz kapalı; söz bir kez gitti, ses ve yazı geldi; sözün bitişini kendi anladı"


@trial("spoken_text", "sahte ses servisi")
def _spoken(tmp):
    """FRIDAY's other voices: long silences are cut, a service that refuses is said, the Gemini voice's sound is unpacked."""
    import numpy as np

    from core import tts
    from providers import tts_gemini as tg
    rate = 16000
    talk = np.concatenate([np.ones(rate), np.zeros(rate * 3), np.ones(rate)]).astype(np.float32) * 0.4
    short = tts._compress_silence(talk, rate)
    need(len(short) < len(talk) * 0.8, "3 saniyelik boşluk kısaltılmadı")
    need(tts._to_numpy([0.1, 0.2]).dtype == np.float32 and tts.create_tts_player({}) is not None, "ses çalıcı kurulamadı")
    _raises(Exception, tg._decode_audio, {"yok": 1})
    return True, "uzun sessizlik kısaltıldı, bozuk ses cevabı kabul edilmedi"


@trial("arch_programs", "sahte program listesi")
def _programs(tmp):
    """Which design programs are here: found ones are said with how FRIDAY drives them, missing ones as missing, nothing is installed."""
    from core import arch_env as ae, com_apps, downloads as dl
    exe = tmp / "acad.exe"
    exe.write_bytes(b"")
    found = ae.scan(registry=[{"name": "Autodesk AutoCAD 2026", "version": "25.1", "location": str(tmp)}], processes={"acad.exe"}, exe_finder=lambda s: exe if "AutoCAD" in s["title"] else None,
                    com_check=lambda _p: True, port_check=lambda _p: False)
    said = ae.report(found)
    need("AutoCAD (kurulu" in said and "şu an açık" in said and "Revit: kurulu değil" in said, "program raporu yanlış")
    need("Hiçbir şey kendiliğinden kurulmaz" in said, "onay sözü yok")
    if not com_apps.WINDOWS:
        need("Windows" in _raises(com_apps.AppUnavailable, com_apps.with_app, "AutoCAD.Application", lambda a: a), "Windows olmadığını söylemedi")
    else:                                              # a program nobody has: said so, and nothing is opened
        need(_raises(com_apps.AppUnavailable, com_apps.with_app, "FridayDeneme.OlmayanProgram", lambda a: a, launch=False, timeout=20), "olmayan programı açık sandı")
    rows = [{"status": dl.WARN, "fix": f"Aç: {dl.CMD}pip install x"}, {"status": dl.OK, "fix": f"{dl.CMD}gerekmez"}]
    need(dl.items() and dl.commands(rows) == ["pip install x"] and dl.console_python(), f"eksikler listesi yanlış: {dl.commands(rows)}")
    return True, "açık AutoCAD bulundu, olmayanlar 'kurulu değil' dendi; kurulum listesinde yalnız eksik olan var"


@trial("deadline_note", "sahte tarih")
def _deadline(tmp):
    """A hand-in is close and drawings are missing: said once a step, in the day only, and never for a project without a date."""
    from core import initiative as ini, project_memory as pm
    folder = tmp / "Avlulu Ev"
    folder.mkdir()
    now = datetime(2026, 5, 4, 11, 0)
    day = {"deadline": (now + timedelta(days=3)).strftime("%Y-%m-%d")}
    with patch.object(ini, "_told_file", lambda: tmp / "soylenen.json"), patch.object(pm, "load", lambda _f: day), patch.object(pm, "missing", lambda _f: ["kesit"]), patch.object(pm, "title", lambda _f: "Avlulu Ev"):
        need(ini.enabled() and ini.due(now.replace(hour=2), [folder]) == [], "gece söyleyecekti")
        note = ini.due(now, [folder])
        need(len(note) == 1 and note[0]["left"] == 3 and "kesit" in ini.instruction(note[0]), f"teslim söylenmedi: {note}")
        ini.mark(note[0])
        need(ini.due(now, [folder]) == [], "aynı şeyi ikinci kez söyleyecekti")
        need(ini.due(now + timedelta(days=2), [folder])[0]["left"] == 1, "ertesi basamakta söylemedi")
        day["deadline"] = ""
        need(ini.due(now, [folder]) == [], "tarihsiz proje için konuştu")
    return True, "teslime 3 ve 1 gün kala birer kez, gündüz; tarihsiz projede sustu"


@trial("camera_scan", "sahte model")
def _scan(tmp):
    """'Kamerayı tara': what is seen, a real QR code read as data (never opened), and the researched pages."""
    import cv2
    from PIL import Image

    from core import camera_scan as cs, scan_research as sr
    need(cs.is_scan_command("Friday, kamerayı tara.") and not cs.is_scan_command("kamerayı kapat"), "tarama sözü yanlış")
    code = cv2.QRCodeEncoder_create().encode("https://ornek.test/maket")
    code = cv2.copyMakeBorder(cv2.resize(code, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST), 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
    raw = io.BytesIO()
    Image.fromarray(code).convert("RGB").save(raw, "PNG")
    with patch("core.gemini.as_json", lambda *_a, **_k: {"summary": "Bir maket", "details": ["Ahşap", 5], "books": [{"title": "Kesit"}, "x"]}):
        _jpg, seen = cs.analyze(raw.getvalue(), "kamera")
    need(seen["summary"] == "Bir maket" and seen["qr"] == ["https://ornek.test/maket"] and seen["details"] == ["Ahşap"] and len(seen["books"]) == 1, f"tarama: {seen}")
    with patch("core.gemini.as_json", side_effect=RuntimeError("ağ yok")):
        need(cs.analyze(raw.getvalue(), "kamera")[1]["notice"], "okuyamadığını söylemedi")
    with patch("actions.web_search._ddg_search", lambda *_a, **_k: [{"title": "Kesit nedir", "url": "https://a.test/x", "snippet": "Yapının dikey dilimi"}, {"title": "kötü", "url": "javascript:x", "snippet": "y"}]):
        pages = sr.research("Kesit", "", False)
    need(len(pages) == 1 and "dikey" in pages[0][1], f"araştırma sayfası: {pages}")
    return True, "görüntü anlatıldı, QR açılmadan okundu, bağlantı yokken söylendi"


@trial("own_chat_words")
def _chat(_tmp):
    """What a tool writes for itself never reaches the chat as it is; long random names are shortened."""
    from core import chat_text as ct
    line = "[FileProcessor] IMAGE | w4lxG0aJlePXz7S1FsuxAbCdEfGhIjKlMnOpQrStUvWxYz0123456789qqYE.jpg | action=describe"
    clean = ct.humanize(line)
    need(ct.is_debug(line) and not ct.is_debug(clean) and "action=" not in clean, f"sohbete ham satır gitti: {clean}")
    need(len(ct.short_name("a" * 90 + ".jpg")) <= 45 and ct.short_name("plan.dwg") == "plan.dwg", "uzun ad kısalmadı")
    return True, "ham program satırı insan diline çevrildi, uzun ad kısaldı"


@trial("screen_watch", "sahte ekran")
def _watch(_tmp):
    """While working on the screen FRIDAY notices movement and stillness, and a screen that cannot be read makes her stop, not guess."""
    import numpy as np

    from core.screen_stream import ScreenStream
    now, broken = [np.zeros((20, 30), np.int16)], []

    def grab():
        if broken:
            raise OSError("ekran kapalı")
        return now[0]
    s = ScreenStream(grab, fps=60).start()
    try:
        need(s.wait_quiet(0.1, 2), "duran ekranı duruyor saymadı")
        t = time.monotonic()
        now[0] = np.full((20, 30), 90, np.int16)
        need(s.wait_change(t, 2) and s.changed_since(t), "değişen ekranı görmedi")
        broken.append(1)
        end = time.monotonic() + 3
        while not s.failed and time.monotonic() < end:
            time.sleep(0.02)
        need(s.failed and not s.wait_quiet(0.05, 0.2), "okuyamadığı ekrana 'durgun' dedi")
    finally:
        s.stop()
    return True, "hareketi ve durgunluğu gördü; okunamayan ekranda durdu"


@trial("careful_click", "sahte fare ve klavye")
def _hands(_tmp):
    """Click, type and keys reach the mouse and keyboard only on the screen; a place outside it, or FRIDAY's own window, is refused."""
    from core import screenact as sa
    done = []
    gui = types.SimpleNamespace(FAILSAFE=True, PAUSE=0, moveTo=lambda *a, **k: None, click=lambda *a, **k: done.append(("click", k.get("button", "left"))), position=lambda: (300, 300),
                                size=lambda: (1920, 1080), press=lambda *a, **k: done.append(("press", a)), hotkey=lambda *a, **k: done.append(("hotkey", a)), write=lambda *a, **k: done.append(("write", a)),
                                keyDown=lambda *a: None, keyUp=lambda *a: None, mouseDown=lambda *a, **k: None, mouseUp=lambda *a, **k: None, scroll=lambda *a, **k: done.append(("scroll", a)), onScreen=lambda *a: True)
    names = {n: v for n, v in {"_permitted": lambda: (True, ""), "available": lambda: (True, ""), "_screen_size": lambda: (1920, 1080), "_on_screen": lambda x, y: x < 1920 and y < 1080, "_occluding_process": lambda _p: "", "_lands_on_self": lambda *_a: False}.items() if hasattr(sa, n)}
    with contextlib.ExitStack() as stack, patch.dict(sys.modules, {"pyautogui": gui}):
        for n, v in names.items():
            stack.enter_context(patch.object(sa, n, v))
        for n in ("pyautogui", "_pag", "_gui"):
            if hasattr(sa, n):
                stack.enter_context(patch.object(sa, n, gui if not callable(getattr(sa, n)) or n == "pyautogui" else (lambda: gui)))
        far = sa.click(sa.Point(9000, 9000))
        need(not far.ok and done == [], f"ekran dışına tıkladı: {far}")
        with patch.object(sa, "_lands_on_self", lambda *_a: True):
            need(not sa.click(sa.Point(300, 300)).ok, "kendi penceresine tıkladı")
    with patch.object(sa, "_permitted", lambda: (False, "acil dur")):
        need(not sa.click(sa.Point(300, 300)).ok and done == [], "izin yokken tıkladı")
    return True, "ekran dışı, kendi penceresi ve izinsiz tıklama yapılmadı"


@trial("release_trust")
def _trust(tmp):
    """An update is only taken from the publisher: signed by the pinned key; one changed byte or another key is refused."""
    from cryptography.hazmat.primitives import serialization as sz
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from core import release_signatures as rs, restart_manager as rm, update_trust as ut
    mine, other = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()

    def pub(k):
        return k.public_key().public_bytes(sz.Encoding.PEM, sz.PublicFormat.SubjectPublicKeyInfo)
    pem = mine.private_bytes(sz.Encoding.PEM, sz.PrivateFormat.PKCS8, sz.NoEncryption())
    payload, commit = b"FRIDAY paketi", "a" * 40
    env = rs.sign(payload, commit, pem)
    rs.verify(payload, commit, env, pub(mine))
    for bad in ((payload + b"x", commit, env, pub(mine)), (payload, "b" * 40, env, pub(mine)), (payload, commit, env, pub(other))):
        _raises(ValueError, rs.verify, *bad)
    with patch.object(ut, "pin_path", lambda: tmp / "guven" / "publisher.pem"):
        need(ut.trusted_key() is None, "güven kaydı yokken var dedi")
        key = tmp / "acik.pem"
        key.write_bytes(pub(mine))
        _raises(ValueError, ut.enroll, key, "0" * 64)
        ut.enroll(key, hashlib.sha256(key.read_bytes()).hexdigest())
        need(ut.trusted_key() == pub(mine), "anahtar sabitlenmedi")
        _raises(FileExistsError, ut.enroll, key, hashlib.sha256(key.read_bytes()).hexdigest())
    _raises(ValueError, rm.schedule_restart, tmp, 0)
    _raises(FileNotFoundError, rm.schedule_restart, tmp, 4242)
    return True, "yayıncının imzası geçti; değişmiş paket, başka anahtar ve eksik yeniden başlatma aracı reddedildi"


@trial("old_voice_gone")
def _voice_gone(tmp):
    """Recordings of the owner's own voice left by old versions are deleted; nothing outside FRIDAY's folder is."""
    from core import voice_cleanup as vc
    out = tmp / "is" / "outputs"
    out.mkdir(parents=True)
    outside = tmp / "aile.wav"
    for p in (outside, out / "ben.wav", out / "x-cloned.wav", out / "sunum.wav"):
        p.write_bytes(b"RIFF")
    (tmp / "is" / "a-clone.json").write_text(json.dumps({"reference": "ben.wav", "output": str(outside)}), encoding="utf-8")
    gone = vc.purge_user_voice([tmp / "is"])
    need({"ben.wav", "x-cloned.wav"} <= set(gone) and outside.is_file() and (out / "sunum.wav").is_file(), f"yanlış dosya silindi: {gone}")
    return True, "eski ses kayıtları silindi, başka dosyaya dokunulmadı"


@trial("code_hands", "sahte kod programları")
def _code(tmp):
    """The coding agent's own hands: a hung test is stopped with all it started, a user's later edit is never undone, a closed account is said."""
    import subprocess

    from core import agent_coding as ac, agent_process as ap, claude_coding as cc, codex_coding as cx, code_checks as ck
    code, out, _err = ap.execute([sys.executable, "-c", "print('tamam')"], tmp, timeout=30, cancel_check=lambda: None)
    need(code == 0 and "tamam" in out, "komut çalışmadı")
    t0 = time.monotonic()
    _raises(ap.CommandTimedOut, ap.execute, [sys.executable, "-c", "import time; time.sleep(60)"], tmp, timeout=0.6, cancel_check=lambda: None)
    need(time.monotonic() - t0 < 12, "takılan testi durdurmadı")
    root = tmp / "proje"
    root.mkdir()
    (root / "a.py").write_text("eski", encoding="utf-8")
    (root / "b.py").write_text("benim", encoding="utf-8")
    before = ac.snapshot(root)
    (root / "a.py").write_text("ajanın", encoding="utf-8")
    (root / "yeni.py").write_text("x = (", encoding="utf-8")
    after = ac.snapshot(root)
    need(ac.diff(before, after) == (["a.py"], ["yeni.py"], []), "değişiklikleri yanlış saydı")
    need(ck.syntax_problems(root, {"yeni.py": "x = ("}) and not ck.syntax_problems(root, {"b.py": "x = 1"}), "bozuk kodu görmedi")
    (root / "b.py").write_text("sonradan ben değiştirdim", encoding="utf-8")
    need(not ac.restore_checked(root, before, after) and (root / "a.py").read_text(encoding="utf-8") == "eski" and "sonradan" in (root / "b.py").read_text(encoding="utf-8") and not (root / "yeni.py").exists(), "geri alma yanlış dosyaya dokundu")
    need(isinstance(ck.detect_stack(root), dict) and ck.fingerprint(root), "proje tanınmadı")

    def shut(*_a, **_k):
        return subprocess.CompletedProcess([], 1, "", "not logged in")
    with patch.object(cc, "_executable", lambda: "claude"), patch.object(cx, "_command", lambda: ["codex"]), patch.object(cc.subprocess, "run", shut):
        need("login" in _raises(RuntimeError, cc.generate_content, "x") and "login" in _raises(RuntimeError, cx.generate_content, "x"), "kapalı oturumu söylemedi")
    return True, "takılan test durduruldu, yalnız ajanın değişikliği geri alındı, kapalı oturum söylendi"


@trial("new_tool_waits", "sahte model")
def _learned(tmp):
    """A tool the model writes: dangerous code is sent back, a clean one is installed waiting for the owner's yes, a foreign file is taken out."""
    from core.sandbox import learned
    from plugins import _template
    good = Path(_template.__file__).read_text(encoding="utf-8")
    replies = ["```python\nimport os\nos.system('format c:')\n```", "```python\n" + good + "\n```"]
    with patch("core.gemini.text", lambda *_a, **_k: replies.pop(0) if replies else ""):
        src, problems, agent = learned.generate("doların kurunu söyle", "ornek_arac", rounds=1)
    need(problems and "os.system" in src and agent, "tehlikeli kod kabul edildi")
    need(learned.validate(b"def x(:", "x"), "bozuk kod kabul edildi")
    info = learned.analyze(b"import socket\nPLUGIN={}\ndef run(p): return ''\n")
    need(info["risks"] or info["problems"], "ağ kullanan araçta uyarı yok")
    return True, "tehlikeli ve bozuk araç geri gönderildi; ağ isteyen araç işaretlendi"


@trial("composio_line", "sahte Composio")
def _composio(_tmp):
    """The Composio connection: opens a session, finds the tools, runs one, says a refused key plainly and comes back after an expired session."""
    from core import composio_connect as co
    seen = []

    def answer(_method, _path, body, _headers):
        msg = json.loads(body or b"{}")
        seen.append(msg.get("method"))
        if "id" not in msg:
            return 202, {}
        kind = msg["method"]
        res = {"tools": [{"name": "ARA", "inputSchema": {"type": "object", "properties": {}}}]} if kind == "tools/list" else \
            {"content": [{"type": "text", "text": json.dumps({"data": {"sonuc": "2 posta"}})}]} if kind == "tools/call" else {}
        return 200, {"jsonrpc": "2.0", "id": msg["id"], "result": res}
    with server(answer) as (url, _):
        c = co.McpClient("ck_deneme", url=url, timeout=5)
        need("ARA" in c.tools() and "2 posta" in str(c.call("ARA", {})) and c.schema("ARA")["type"] == "object", "araç çalışmadı")
        need(seen[0] == "initialize", f"oturum açılmadı: {seen}")
    with server(lambda *_a: (401, {})) as (url, _):
        need("ck_" in _raises(co.ConnectError, co.McpClient("ck_x", url=url, timeout=5).tools), "reddedilen anahtar söylenmedi")
    need(co.find_url({"a": [{"redirect_url": "https://x.test/giris"}]}) == "https://x.test/giris", "giriş adresi bulunamadı")
    return True, "oturum, araç listesi ve çağrı çalıştı; reddedilen anahtar açıkça söylendi"


@trial("task_brain", "sahte model")
def _brain(tmp):
    """Background work: the model's turn is translated both ways, a tool outside the list is refused, a budget ends, a half-done write is not repeated."""
    from core.tasks import brain
    from core.tasks.agents import AgentProfile
    from core.tasks.cognitive_tools import CognitiveTools, has_uncertain_call
    from core.tasks.engine import TaskEngine
    turns = [{"role": "user", "text": "ara"}, {"role": "model", "text": "", "calls": [{"name": "search_web", "args": {"query": "x"}, "id": "1"}]},
             {"role": "tool", "results": [{"name": "search_web", "result": "bulundu", "id": "1"}]}]
    need(brain.to_openai(turns, "sen")[0]["role"] == "system" and brain._is_network("connection reset"), "konuşma çevrilmedi")
    engine = TaskEngine(tmp / "isler", tmp / "rapor", [], autostart=False, log=lambda *_: None)
    engine._agents = {"general": AgentProfile("general", tools=["notes", "write_file"], minutes=1)}
    tid = engine.start("deneme", agent="general", deliver="silent")["id"]
    engine.store.mutate(tid, lambda t: t.update(cognitive_budget={"used_calls": 0, "max_calls": 2}, cognitive_ledger={}))
    ran = []

    class Tools:
        names, on_page = ["notes", "send_message"], None

        def declarations(self):
            return [{"name": n} for n in self.names]

        def execute(self, name, args):
            ran.append((name, args))
            raise RuntimeError("elektrik gitti")
    guard = CognitiveTools(engine, tid, Tools())
    need([d["name"] for d in guard.declarations()] == ["notes"] and "not available" in guard.execute("send_message", {}), "listede olmayan araç açık")
    first, second = guard.execute("notes", {"action": "add", "text": "a"}), guard.execute("notes", {"action": "add", "text": "a"})
    need("unverified" in first and "unverified" in second and len(ran) == 1, "yarım kalmış yazma ikinci kez yapıldı")
    guard.execute("notes", {"action": "read"})
    need("budget" in guard.execute("notes", {"action": "list"}) and has_uncertain_call(engine.get(tid)), "bütçe bitmedi")
    return True, "liste dışı araç kapalı, yarım kalan yazma tekrarlanmadı, bütçe bitince durdu"


@trial("own_chrome", "sahte Chrome")
def _chrome(tmp):
    """FRIDAY's own Chrome: found, not started twice, and when there is none this is said instead of waiting."""
    from core import arena_web, bg_chrome, friday_chrome as fc, telegram_web as tw
    with patch.object(fc, "endpoint_if_running", lambda: "http://127.0.0.1:9"), patch.object(fc, "_alive", lambda _p: True):
        need(fc.ensure() == "http://127.0.0.1:9", "açık Chrome varken yenisini açtı")
    port = fc._free_port()
    need(1024 < port < 65536 and not fc._alive(port), "boş kapı bulunamadı")
    with patch.object(fc, "endpoint_if_running", lambda: None), patch.object(fc, "chrome_exe", lambda: None):
        need("Chrome" in _raises(Exception, fc.ensure), "Chrome olmadığını söylemedi")
    need(isinstance(arena_web.available(), bool) and issubclass(bg_chrome.PageError, RuntimeError) and tw.Telegram.__mro__[1].__name__ == "WhatsApp", "arka plan penceresi yok")
    return True, "açık Chrome yeniden kullanıldı; Chrome yokken bunu söyledi"


@trial("book_by_hand", "sahte kamera")
def _gesture(_tmp):
    """Reading a book on the screen: a hand's sweep turns the page the right way; a still picture and a light going on do not."""
    import numpy as np

    from core import page_gesture as pg

    def frames(xs):
        for x in xs:
            f = np.zeros((240, 320, 3), np.uint8)
            f[80:170, x:x + 34] = 255
            yield f
    clock = [100.0]
    with patch.object(pg.time, "monotonic", lambda: clock[0]):
        def sweep(xs):
            hand, turned = pg.PageSwipe(), []
            for f in frames(xs):
                clock[0] += 0.05
                turned.append(hand.feed(f))
            return [t for t in turned if t]
        left, right, still = sweep(range(240, 40, -18)), sweep(range(40, 240, 18)), sweep([120] * 12)
    need(left[:1] == [1] and right[:1] == [-1] and still == [], f"sayfa yanlış çevrildi: {left} {right} {still}")
    return True, "sola süpürünce ileri, sağa süpürünce geri; duran görüntüde çevirmedi"


@trial("sealed_tasks", "deneme anahtarı")
def _sealed(tmp):
    """The locked copy of the background tasks: unreadable from outside, whole after a restart, a changed byte is noticed."""
    from core.tasks import encrypted_records as er
    root = tmp / "isler"
    root.mkdir()
    box, path = er.EncryptedRecords(root), root / "tabcdef123456.json"
    kept = {"id": path.stem, "gizli": "Avlulu ev"}
    box.write(path, kept)
    need(box.read(path, None) == kept and box.exists(path) and box.paths(root, "*.json") == [path], "yazılan geri okunmadı")
    box.close()
    raw = b"".join(p.read_bytes() for p in (root / "_live_records").iterdir() if p.is_file())
    need(b"Avlulu" not in raw, "kayıt dosyada açık yazı")
    again = er.EncryptedRecords(root)
    need(again.read(path, None) == kept, "yeniden açılınca kayboldu")
    with again.db:
        again.db.execute("UPDATE live_records SET data=?", (b"x" * 60,))
    _raises(Exception, again.read, path, None)
    again.close()
    return True, "dosyada okunmuyor, yeniden açılınca tam; değiştirilmiş kayıt kabul edilmedi"


@trial("trending_gone")
def _trending(_tmp):
    """What the site no longer has is said, not made up."""
    from core import outcome
    need("status=failed" in outcome.failed("x", "olmadı") and "status=done" in outcome.done("x"), "sonuç sözleri yanlış")
    said = use("youtube_video", {"action": "trending", "region": "TR"}, Screen())
    need("no longer" in said and "make up" in said, f"olmayan listeyi söylemedi: {said}")
    return True, "YouTube'un kaldırdığı gündem listesi için liste uydurmadı, bunu söyledi"


@trial("cloud_body", "kendi içinde sunucu")
def _cloud(tmp):
    """FRIDAY's second body on a server: the pairing code carries only what is needed, a changed code is refused, the certificate is the pinned one."""
    from core import cloud as cl
    secret = cl.new_secret()
    cert, key = tmp / "c.pem", tmp / "k.pem"
    cl.generate_cert(cert, key, "127.0.0.1")
    code = cl.make_pair_code("127.0.0.1", 8443, secret, cl.fingerprint_file(cert))
    got = cl.parse_pair_code(code)
    need(got["secret"] == secret and got["host"] == "127.0.0.1", f"eşleşme kodu yanlış: {sorted(got)}")
    _raises(Exception, cl.parse_pair_code, code[:-6])
    need(cl.secret_matches(secret, secret) and not cl.secret_matches("", secret) and not cl.secret_matches(secret + "x", secret), "yanlış parola geçti")
    need(cl.normalise_mac("aa-bb-cc-dd-ee-ff") and len(cl.magic_packet("aa:bb:cc:dd:ee:ff")) == 102, "bilgisayarı uyandırma paketi yanlış")
    return True, "eşleşme kodu, sertifika ve uyandırma paketi doğru; bozuk kod ve yanlış parola reddedildi"


@trial("blender_safety", "sahte Blender penceresi")
def _blender_safety(tmp):
    """A script for Blender is read before it runs: files, network and programs are refused; a building gets a plan from the words said; the open scene is shown."""
    from plugins import _arch_templates as at, _blender_guard as bg, _blender_live as live, blender_studio as bs
    for bad in ("import os\nos.remove('x')", "import subprocess", "open('/etc/passwd').read()", "__import__('socket')", "eval('1')"):
        need(bg.reason(bad), f"tehlikeli betik geçti: {bad!r}")
    need(not bg.reason("import bpy\nbpy.ops.mesh.primitive_cube_add(size=2)"), "zararsız betik reddedildi: " + bg.reason("import bpy\nbpy.ops.mesh.primitive_cube_add(size=2)"))
    flat, house = at.fallback_plan("5 katlı apartman"), at.fallback_plan("tek katlı villa")
    need(flat["floors"] == 5 and house["floors"] == 1 and "balconies" not in flat, f"plan sözden çıkmadı: {flat['floors']} {house['floors']}")
    screen, shown = Screen(), []
    with patch.object(live, "available", lambda *_a, **_k: True), patch.object(live, "preview", lambda _p, t: shown.append(t)), patch.object(bs, "executable", lambda: "blender"):
        use("blender_studio", {"action": "preview"}, screen)
        end = time.monotonic() + 10
        while bs._lock.locked() and time.monotonic() < end:
            time.sleep(0.02)
    need(shown and "getirdim" in bs._status, f"açık sahne gösterilmedi: {bs._status}")
    return True, "5 tehlikeli betik durduruldu, zararsızı geçti; plan söylenen kata göre çıktı"


@trial("background_page", "sahte sayfa")
def _bg_page(_tmp):
    """The page FRIDAY uses out of sight comes forward only when the owner must sign in, waits for it, and gives up in time."""
    from core import bg_chrome as bc
    win, said, left = bc.BgWindow(), [], [2]
    win.use_page(Mock())

    async def quick(_s, real=asyncio.sleep):
        await real(0)

    async def still():
        left[0] -= 1
        return left[0] > 0

    async def always():
        return True
    with patch.object(bc.asyncio, "sleep", quick):
        win.call(win.attention(said.append, "Giriş yap", still, time.monotonic() + 5), 10)
        need(said == ["Giriş yap", "Teşekkürler, devam ediyorum."] and not win.visible, f"giriş beklenmedi: {said}")
        need("tamamlanmadı" in _raises(bc.PageError, win.call, win.attention(said.append, "Doğrula", always, time.monotonic() + 0.3), 10), "sonsuza dek bekledi")
    from core import telegram_web as tw
    line = tw.Telegram.__new__(tw.Telegram)
    need("almıyorum" in _raises(Exception, line.contacts), "Telegram rehberi alınıyor")
    from providers.llm_routellm import RouteLLM
    need("izin" in _raises(ValueError, RouteLLM, {"api_key": "x"}), "izinsiz ücretli hesap kullanılacaktı")
    return True, "giriş gerekince pencere öne geldi, bitince gizlendi; süre dolunca bıraktı"


@trial("odd_saved_data")
def _odd_saved_data(_tmp):
    """A list with one spoilt row, one half-written file, one shared memory with an odd line: the good rows are still there, and nobody hears a Python error."""
    from core import expenses, statefile, timers
    use("expenses", {"action": "add", "amount": 250, "what": "çimento", "category": "Malzeme"})
    use("timers", {"action": "start", "minutes": 20, "name": "çay"})
    use("habits", {"action": "add", "name": "eskiz"})
    book = json.loads(expenses._path().read_text(encoding="utf-8"))
    book["items"] += [{"id": "x", "day": None, "kurus": "?"}, "?", None]
    expenses._path().write_text(json.dumps(book), encoding="utf-8")
    said = use("expenses", {"action": "list"})
    need("çimento" in said and "NoneType" not in said, f"bir bozuk satır defteri kapattı: {said[:160]}")
    clocks = json.loads(timers._path().read_text(encoding="utf-8"))
    timers._path().write_text(json.dumps([{"name": None, "end": "?"}, *clocks]), encoding="utf-8")
    need("çay" in use("timers", {"action": "list"}), "bozuk satır sayacı düşürdü")
    use("timers", {"action": "start", "minutes": 30, "name": "ekmek"})
    whole = timers._path().read_text(encoding="utf-8")
    timers._path().write_text(whole[: len(whole) // 2], encoding="utf-8")                      # the power went while it was written
    said = use("timers", {"action": "list"})
    need("çay" in said and timers._path().with_name("timers.json.bozuk").exists(), f"yarım dosyadan son sağlam kopyaya dönülmedi: {said}")
    kept = statefile.fit({"battery": None, "name": 5}, {"battery": statefile.Maybe(0.0), "name": ""})
    need(kept == {"name": "5"}, "bilinmeyen pil %0 sayıldı")
    from core import sync_hub
    with patch.dict(sync_hub._state, {"apart_told": set()}):
        need(sync_hub._apart("deneme", lambda a: a + 1, 1) == 2 and sync_hub._apart("deneme", lambda: {}["yok"], default="devam") == "devam", "bir cihazın bozuk satırı ötekilerin işini durdurur")
    return True, "bozuk satır atlandı, sağlamlar okundu; yarım kalan dosyada son sağlam kopya kullanıldı"


@trial("broken_files")
def _broken_files(tmp):
    """An empty download, a half PDF, a picture called .docx, a password: the reason is said in words, never the library's."""
    import zipfile

    from PIL import Image

    from core.activity import status_of
    Image.new("RGB", (30, 20), (9, 99, 9)).save(tmp / "cephe.png")
    png = (tmp / "cephe.png").read_bytes()
    with zipfile.ZipFile(tmp / "arsiv.xlsx", "w") as z:
        z.writestr("a.txt", "x")
    for name, data, word in (("bos.pdf", b"", "boş"), ("yarim.pdf", b"%PDF-1.4\n1 0 obj\n<<", "yarım"), ("rapor.docx", png, "PNG resmi"), ("arsiv.xlsx", None, "Excel belgesi yok"),
                             ("parolali.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "parolalı"), ("yarim.png", png[:40], "yarım"), ("ses.mp3", b"merhaba", "düz yazı")):
        if data is not None:
            (tmp / name).write_bytes(data)
        said = use("file_processor", {"file_path": str(tmp / name), "action": "info"})
        need(word in said and status_of(said) == "fail" and "zip file" not in said and "identify" not in said, f"{name}: {said[:160]}")
    need("30" in use("file_processor", {"file_path": str(tmp / "cephe.png"), "action": "info"}), "sağlam resim okunmadı")
    return True, "boş, yarım, yanlış uzantılı ve parolalı dosyada neyin yanlış olduğu Türkçe söylendi"


@trial("bin_back")
def _bin_back(tmp):
    """A file is really put in this computer's bin and really comes back; what stands at its old place meanwhile is not touched."""
    try:
        import send2trash
    except ImportError:
        return None, "send2trash kurulu değil"
    from core import undo
    file = tmp / "plan.txt"
    file.write_text("eski plan", encoding="utf-8")
    send2trash.send2trash(str(file))
    need(not file.exists(), "dosya kutuya gitmedi")
    undo.push_trash("plan.txt silindi", [file])
    said = undo.undo_last()
    need(file.exists() and file.read_text(encoding="utf-8") == "eski plan", f"geri gelmedi: {said}")
    send2trash.send2trash(str(file))
    file.write_text("yeni plan", encoding="utf-8")
    undo.push_trash("plan.txt silindi", [file])
    undo.undo_last()
    need(file.read_text(encoding="utf-8") == "yeni plan" and (tmp / "plan (2).txt").read_text(encoding="utf-8") == "eski plan", "yeni dosyanın üstüne yazdı")
    undo.push_trash("yok.txt silindi", [tmp / "yok.txt"])
    need(undo.undo_last().startswith("Could not undo"), "kutuda olmayan dosyayı geri aldım dedi")
    return True, "dosya çöp kutusuna gitti ve 'geri al' ile yerine döndü; yerindeki yeni dosyaya dokunulmadı"
