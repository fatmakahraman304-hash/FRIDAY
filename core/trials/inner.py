"""Trials of what works without being asked: the parts nobody calls by name, so nobody notices when they stop.

Also FRIDAY's own surfaces: the phone panel's addresses, everything the window can show, and every setting that is kept.
"""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import threading
import time
import types
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Screen, patch, picture, use


def _until(cond, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.03)
    return bool(cond())


@trial("noticing")
def _noticing(tmp):
    """A stick is plugged in, the charger comes out, the net goes and returns, a download ends: each is noticed once."""
    from core import sentinel as s
    with patch.object(s, "RECENT_PATH", tmp / "son.json"):
        c = {"C:\\": {"label": "Windows", "total": 1}}
        usb = {**c, "E:\\": {"label": "KINGSTON", "total": 64 << 30}}
        need("KINGSTON" in s.diff_drives(c, usb)[0] and s.diff_drives(usb, usb) == [], "takılan bellek söylenmedi ya da iki kez söylendi")
        on, off = {"plugged": True, "percent": 80.0, "secsleft": -2}, {"plugged": False, "percent": 79.0, "secsleft": 7200}
        need(s.diff_power(on, off) and not s.diff_power(off, off), "şarj çıkınca söylenmedi")
        net = s.NetWatch()
        said = [net.feed(up, t) for up, t in ((True, 0), (False, 10), (True, 20), (False, 30), (False, 45), (True, 200), (True, 215))]
        need(not any(said[:6]) and "2 min" in said[6][0], f"kesinti yanlış söylendi: {said}")
        down = s.DownloadWatch({}, tmp)
        got = [down.feed({"set.zip": 5 << 20}), down.feed({"set.zip": 9 << 20}), down.feed({"set.zip": 9 << 20}), down.feed({"set.zip": 9 << 20})]
        need(sum(len(g) for g in got) == 1 and "set.zip" in str(got), f"inen dosya bir kez söylenmedi: {got}")
        need("KINGSTON" in use("awareness", {"action": "recent"}), "son fark ettikleri sorulunca yok")
        now = {"drives": c, "power": on, "online": True, "files": {}}
        with patch.object(s, "removable_drives", lambda: now["drives"]), patch.object(s, "power", lambda: now["power"]), patch.object(s, "online", lambda: now["online"]), \
                patch.object(s, "download_listing", lambda _f: now["files"]):
            watch, every = s.Sentinel(), {"usb": True, "power": True, "network": True, "downloads": True}
            quiet = watch.tick(0, every)
            now.update(drives=usb, power=off)
            both, after, hushed = watch.tick(5, every), watch.tick(10, every), s.Sentinel()
            now.update(drives=c)
            need(quiet == [] and len(both) == 2 and after == [] and hushed.tick(15, {**every, "usb": False}) == [], f"nöbetçi yanlış söyledi: {quiet} {both} {after}")
    return True, "bellek, şarj, 2 dakikalık kesinti ve inen dosya birer kez fark edildi"


@trial("own_repair")
def _own_repair(tmp):
    """The microphone that went silent, the tool that hangs, the call that was wrong: FRIDAY sees it and gets out of it herself."""
    from core import restart_manager as rm, selfheal, tool_lessons as tl, toolwait
    need(selfheal.mic_dead(0, True, 10) and not selfheal.mic_dead(9, True, 10) and selfheal.mic_dead(10, False, 10), "ölen mikrofonu anlamadı")
    late = []

    async def slow():
        t0 = time.monotonic()
        said = await toolwait.run("deneme", lambda: time.sleep(0.5) or "bitti", wait=0.1, on_late=lambda n, r: late.append((n, r)))
        took = time.monotonic() - t0
        await asyncio.sleep(0.8)
        return said, took
    said, took = asyncio.run(slow())
    need("STILL RUNNING" in said and took < 0.4 and late == [("deneme", "bitti")], f"yavaş araç konuşmayı tuttu ya da sonucu kayboldu: {took:.1f} {late}")
    with patch.object(tl, "PATH", tmp / "ders.json"):
        tl._last_fail.clear()
        tl.record("open_app", {"app_name": "spotfy"}, False, "failed", now=100)
        need(tl.record("open_app", {"app_name": "Spotify"}, True, "done", now=130) and "Spotify" in tl.hint("open_app", {"app_name": "spotfy"}), "yanlışından ders çıkarmadı")
    need(callable(rm.schedule_restart), "yeniden başlatma yolu yok")
    return True, "ölen mikrofonu anladı, takılan aracı bekletmeden sonucunu sonra söyledi, yanlışından ders çıkardı"


@trial("learns_alone", "sahte model")
def _learns(_tmp):
    """From an ordinary conversation she files what is lasting, once, and never what a read page said about itself."""
    from memory import learner
    saved, asked = [], []
    learner._buf[:] = [("user", "kahveyi şekersiz içerim"), ("aether", "Tamam"), ("user", "ofisim ikinci katta"), ("user", "yarın görüşürüz")]
    with patch("memory.memory_manager.load_memory", return_value={"preferences": {"çay": {"value": "demli"}}}), patch("memory.memory_manager.update_memory", side_effect=saved.append), \
            patch("core.gemini.as_json", side_effect=lambda p, **_k: asked.append(p) or [{"category": "preferences", "key": "kahve", "value": "şekersiz"}, {"category": "preferences", "key": "çay", "value": "demli"}]):
        learner.run()
    need(saved == [{"preferences": {"kahve": {"value": "şekersiz"}}}], f"öğrendiği yanlış: {saved}")
    need("şekersiz" in str(asked) and not learner._buf, "konuşma modele gitmedi ya da ikinci kez okunacak")
    return True, "konuşmadan yalnız yeni bilgiyi kaydetti, bildiğini yeniden yazmadı"


@trial("plain_orders")
def _orders(_tmp):
    """Orders that must work even when the model does not: close, sleep, WhatsApp, calls, Blender; ordinary sentences are left alone."""
    from core import blender_commands as bc, live_facts as lf, snap_wake as sw, voice_commands as vc
    need(vc.is_close_command("Friday kapan") or vc.is_close_command("FRIDAY'i kapat") or vc.is_close_command("kendini kapat"), "kapanma sözü anlaşılmadı")
    need(not vc.is_close_command("kapıyı kapat") and not vc.is_close_command("Friday ışığı kapat"), "başka bir şeyi kapatma sözünde kendini kapatacaktı")
    need(sw.is_sleep_command("Friday, uyku moduna geç") and not sw.is_sleep_command("ben uyuyorum, sen çalış"), "uyku sözü yanlış anlaşıldı")
    need(vc.whatsapp_command("whatsapp takibini kapat") == "watch_off" and not vc.whatsapp_command("whatsapp'ı aç da bakalım kim yazmış diye konuşuyorduk"), "WhatsApp sözü yanlış anlaşıldı")
    need(vc.other_message_command("telegram takibini aç")[0] == "telegram", "Telegram sözü anlaşılmadı")
    need(vc.whatsapp_call_command("whatsapp aramalarına bakma") == "calls_off" and not vc.whatsapp_call_command("aramalarda ne buldun"), "arama sözü yanlış anlaşıldı")
    need(bc.scene_command("blender'da masa modelle")["action"] == "new" and bc.scene_command("blender nedir?") is None, "Blender isteği yanlış ayrıldı")
    need(lf.needs_fixture_lookup("Fenerin maçı ne zaman?") and not lf.needs_fixture_lookup("maç atmosferini anlat"), "canlı bilgi gereken soru ayrılmadı")
    need(lf.needs_live_lookup("Dolar bugün kaç lira?") and not any(lf.needs_live_lookup(t) for t in ("Bu hafta Ayşe ile toplantım var mı?", "En son kimden e-posta aldım?")), "sana ait soru arama motoruna gidecekti")
    import numpy as np
    ear = sw.SnapDetector(16000)
    ear.feed(np.zeros(16000, np.int16))
    need(not ear.feed((np.sin(np.arange(16000) / 8) * 9000).astype(np.int16)), "uzun sesi şıklatma sandı")
    return True, "kapan, uyu, WhatsApp, Telegram, arama ve Blender sözleri ayrıldı; benzeyen sıradan cümleler ayrılmadı"


@trial("right_skill")
def _skill(_tmp):
    """Of the thousand built-in skills the fitting ones reach the model for each request, and small talk gets none forced on it."""
    from core import integrated_capabilities as ic
    got = {n: [ic.catalog()[0][i][0] for i in ic.resolve(q)] for n, q in (("bütçe", "aylık bütçemi planla"), ("prova", "sunumumu prova edelim"))}
    need(all(got.values()), f"uygun yetenek bulunamadı: {got}")
    need(got["bütçe"] != got["prova"], "her isteğe aynı yetenek")
    need(ic.guidance(ic.resolve("aylık bütçemi planla")) and ic.MARKER in ic.system_block(), "yetenek modele yazılmadı")
    return True, f"iki farklı istekte farklı yetenekler ({len(ic.catalog()[0])} içinden)"


@trial("lips")
def _lips(_tmp):
    """The face's mouth follows Turkish words and the sound's own loudness; silence closes it."""
    from core import viseme as v
    shapes = [s for s, _d in v.text_to_visemes("Merhaba, şöyle büyük bir ev")]
    need(len(shapes) > 12 and len(set(shapes)) >= 5, f"ağız şekilleri az: {shapes}")
    stream = v.VisemeStream()
    stream.feed_text("Merhaba büyük ev")
    loud = stream.frames([(0.6, 0.5, 0.0)] * 30, 0.04)
    quiet = stream.frames([(0.0, 0.0, 0.0)] * 5, 0.04)
    need(len({round(o, 2) for _l, o, _w in loud}) >= 4 and quiet[-1] == (0.0, 0.0, 0.0), f"ağız sözle oynamadı ya da susunca kapanmadı: {loud[:4]}")
    return True, f"cümlede {len(set(shapes))} ayrı ağız şekli; ses susunca ağız kapandı"


@trial("face_drawn")
def _face(_tmp):
    """The hologram face, its finish and the portrait are really drawn, without a graphics card."""
    import numpy as np
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import QApplication

    from core import avatar
    app = QApplication.instance() or QApplication(["friday-deneme"])
    if importlib.util.find_spec("core.friday_face"):              # the face that is a set of pictures is read on a thread of its own
        importlib.import_module("core.friday_face").Art.get(wait=True)
    face, shots = avatar.HoloAvatar(), []
    face.style = "projection"                                    # the drawing for a computer without a usable graphics card
    for mouth in (0.0, 0.8):
        face._mouth = mouth
        img = QImage(360, 360, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("#05080d"))
        p = QPainter(img)
        try:
            face.paint(p, 180, 180, 130, QColor("#38e1ff"), QColor("#ffb43b"), QColor("#05080d"))
        finally:
            p.end()
        shots.append(np.frombuffer(img.constBits().asstring(img.sizeInBytes()), np.uint8).astype(int))
    need(app and (shots[0] > 60).sum() > 4000, "yüz boş çizildi")
    need((shots[0] != shots[1]).sum() > 50, "konuşurken ağız oynamadı")
    return True, "yüz ekran kartı olmadan dolu çizildi, ağız açılınca resim değişti"


@trial("looks")
def _looks(_tmp):
    """Each core recolours the open window, the opening ends by itself at a touch, and the settings list the panels."""
    from PyQt6.QtWidgets import QAbstractButton, QApplication

    from core import look
    from gui import theme, ui_tour
    from gui.window import MainWindow
    from memory import config_manager as cm
    app = QApplication.instance() or QApplication(["friday-deneme"])
    was = cm.get_core_style()
    with patch("core.wake_word.is_ready", return_value=False), patch.object(MainWindow, "_check_config", lambda self: True):
        w = MainWindow("")
        w.resize(1366, 768)
        w.show()
        w._open_settings_page()
        page, wrong = w._settings_page, []
        for kind in look.NAMES:
            w._set_core(kind)
            ui_tour.pump(0.1)
            if look.WINDOW[kind]["PRI"].lower() not in page.styleSheet().lower() or w.hud._reactor.kind != kind or cm.get_core_style() != kind:
                wrong.append(look.NAMES[kind])
        w._set_core(was)
        names = {b.accessibleName() for b in page.findChildren(QAbstractButton)}
        missing = {"Çizimler", "Kod Ajanı", "Tartışma odası", "Sistem kartı", "Holo masa", "Skydive", "Kamera"} - names
        w._play_opening()
        began = w.hud.opening() and not w._dock.isVisible()
        w.hud.end_opening()
        ended = w._dock.isVisible()
        w.close()
        w.deleteLater()
        ui_tour.pump(0.1)
    theme.wear_core(was)
    need(app and not wrong, f"renk geçmedi: {', '.join(wrong)}")
    need(not missing, f"ayarlarda eksik: {', '.join(sorted(missing))}")
    need(began and ended, "açılış başlamadı ya da bitince düğmeler gelmedi")
    return True, "üç çekirdek de açık pencereyi boyadı ve kaydedildi; açılış başladı, bitti; paneller ayarlarda"


@trial("drawings_panel")
def _drawings(tmp):
    """The panel lists a project and shows its latest sheets."""
    from PyQt6.QtGui import QImage
    from PyQt6.QtWidgets import QApplication

    from gui.drawings_page import DrawingsPage
    from plugins import architect
    app = QApplication.instance() or QApplication(["friday-deneme"])
    home = Path(tmp) / "Mimari"
    folder = home / "20261226-1200-deneme"
    (folder / "07_Sunum").mkdir(parents=True)
    (folder / "plan.json").write_text(json.dumps({"name": "Deneme evi"}), encoding="utf-8")
    for version in (1, 2):
        img = QImage(200, 140, QImage.Format.Format_RGB32)
        img.fill(0xFFFFFF)
        img.save(str(folder / "07_Sunum" / f"deneme_20261226_v{version:02d}_01-zemin-kat.png"))
    with patch.object(architect, "ROOT", home):
        page = DrawingsPage()
        page.refresh()
        got = page.projects.count(), page.strip.count(), page.heading.text()
        page.deleteLater()
    need(app and got == (1, 1, "Deneme evi"), f"liste yanlış: {got}")
    return True, "proje adıyla listelendi, yalnız son sürümün paftası gösterildi"


@trial("cards")
def _cards(_tmp):
    """What a tool does appears as a card, once per call, with how it ended."""
    from core import hud_cards as hc
    start = hc.card_for("open_app", {"app_name": "Blender"}, "start", "", "1")
    ends = {said: hc.card_for("open_app", {"app_name": "Blender"}, "end", said, "1") for said in ("Blender açıldı.", "status=failed: bulunamadı", "STILL RUNNING")}
    need(start["id"] == "1" and start["state"] == "running" and "Blender" in start["detail"], f"başlangıç kartı yanlış: {start}")
    need([c["state"] for c in ends.values()] == ["ok", "fail", "waiting"], f"bitiş kartı yanlış: {ends}")
    from actions import computer_settings as cs                   # the card shows what the computer says, not what was asked for
    for says, shown in ((55, 55), (None, 40)):
        with patch.object(cs, "volume_get", lambda says=says: says):
            card = hc.card_for("computer_settings", {"action": "volume_set", "value": 40}, "end", "Volume set to 40%")
        need(card["value"] == shown, f"ses göstergesi yanlış: {card}")
    need(hc.log_cards("sıradan bir satır") == [], "her satıra kart çıkıyor")
    return True, "başlayan iş kartı aynı kartta bitti, olmadı ve sürüyor olarak döndü"


@trial("photos_read", "sahte model")
def _photos(tmp):
    """The camera's photo: turned the right way, without the place it was taken; books on a shelf; the coffee cup."""
    from PIL import Image

    from core import bookshelf as bs, camera_photo as cp
    from dashboard import coffee_fortune as cf
    im = Image.new("RGB", (400, 200), (90, 60, 30))
    exif = im.getexif()
    exif[274], exif[271] = 6, "GizliTelefon"                       # lying on its side; the maker's name
    raw = io.BytesIO()
    im.save(raw, "JPEG", exif=exif)
    clean = cp.prepare_photo(raw.getvalue())
    need(Image.open(io.BytesIO(clean)).size == (200, 400) and b"GizliTelefon" not in clean, "fotoğraf yan kaldı ya da içindeki kişisel bilgi silinmedi")
    for bad in (b"GIF89a", b"x" * (cp.MAX_PHOTO_BYTES + 1)):
        try:
            cp.prepare_photo(bad)
            took = True
        except cp.InvalidPhoto:
            took = False
        need(not took, "geçersiz fotoğraf kabul edildi")
    books = [{"title": "Mimarlık Tarihi", "author": "A", "box": [0, 500, 1000, 700]}, {"title": "Kesit", "author": "B", "box": [0, 100, 1000, 300]}]
    with patch("core.gemini.as_json", lambda *_a, **_k: books):
        found = bs.scan(clean)
    need([b["title"] for b in found] == ["Kesit", "Mimarlık Tarihi"] and bs.match(found, "mimarlık tarihi") == 1 and bs.match(found, "yemek kitabı") == -1, f"raf yanlış okundu: {found}")
    from contextlib import nullcontext
    model = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=lambda **_k: types.SimpleNamespace(text="Fincanda bir kuş var.")))
    with patch("core.gemini.client", lambda **_k: nullcontext(model)), patch("core.gemini.api_key", lambda **_k: "x"):
        need("kuş" in cf.read_fortune(clean), "fal okunmadı")
    return True, "fotoğraf düzeltildi, konum ve telefon bilgisi silindi; raftaki kitaplar ve fincan okundu"


@trial("phone_push")
def _push(_tmp):
    """A notification for a closed page: only that phone can open it, and the signature on it is ours."""
    import os

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from core import webpush as wp
    phone = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    body = wp.encrypt("Teslime 1 gün kaldı".encode(), wp.b64u(phone), wp.b64u(os.urandom(16)))
    need(b"Teslim" not in body and len(body) > 100, "bildirim açık yazı gidiyor")
    priv, pub = wp.new_keys()
    head = wp.vapid_header("https://ornek.test/x", priv, pub)
    need(f"k={pub}" in head and priv not in head, "imza eksik ya da gizli anahtar gidiyor")
    need(wp.send({"endpoint": "http://x"}, {}, priv, pub) == (False, 0), "geçersiz telefon kaydına gönderdi")
    return True, "bildirim yalnız o telefonun açabileceği biçimde şifrelendi ve imzalandı"


@trial("kept_apart")
def _kept(tmp):
    """Two writers never mix, a key is not written in the clear on Windows, a foreign tool file is not run, a retired service stays out."""
    from core import office_text, retired_providers as rp, shipped_code as sc, tls
    from memory import secret_storage as ss
    from memory.process_lock import FileRLock
    f = tmp / "sayac.json"
    f.write_text("0", encoding="utf-8")

    lock = tmp / "sayac.lock"

    def add():
        guard = FileRLock(lambda: lock)                           # each its own handle, like two programs
        for _ in range(25):
            with guard:
                f.write_text(str(int(f.read_text(encoding="utf-8")) + 1), encoding="utf-8")
    ts = [threading.Thread(target=add) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    need(f.read_text(encoding="utf-8") == "100", f"aynı anda yazınca kayboldu: {f.read_text(encoding="utf-8")}")
    data = {ss.MARKER: dict(ss.POLICY), "gemini_api_key": "gizli-anahtar", "voice": "Kore"}
    if ss.available():
        kept = json.dumps(ss.encode(data))
        need("gizli-anahtar" not in kept and "Kore" in kept and ss.decode(ss.encode(data))["gemini_api_key"] == "gizli-anahtar", "anahtar düz yazı duruyor ya da geri açılmıyor")
    plain = {"gemini_api_key": "x"}
    need(ss.decode(dict(plain)) == plain and ss.encode(dict(plain)) == plain, "eski düz kayıt okunamadı")
    (tmp / "_shipped.txt").write_text("iyi.py\n", encoding="utf-8")
    for n in ("iyi.py", "yabanci.py"):
        (tmp / n).write_text("", encoding="utf-8")
    need([p.name for p in sc.strays(tmp)] == ["yabanci.py"], "dışarıdan gelen araç dosyası fark edilmedi")
    need(rp.is_retired_provider("x", {"base_url": "https://api.abacus.ai/v1"}) and not rp.is_retired_provider("openai"), "kaldırılan servis ayrılmadı")
    need(office_text.printable({"a": "ka\x0cpı"}) == {"a": "kapı"}, "görünmeyen karakter Word'e gidecekti")
    need(tls.context().check_hostname, "bağlantıda karşı tarafın kimliği denetlenmiyor")
    return True, f"100 eşzamanlı yazma eksiksiz; anahtar {'korumalı' if ss.available() else 'koruması yalnız Windows\'ta'}; yabancı araç dosyası ve kaldırılan servis dışarıda"


@trial("studio_desk")
def _desk(tmp):
    """The thinking studio's own notes: kept, changed with the old one still there, exported, brought into another copy once."""
    from core import studio_templates as st
    from core.studio_workspace import Workspace
    a, b = Workspace(tmp / "a.sqlite3"), Workspace(tmp / "b.sqlite3")
    rid = a.save(kind="idea", title="Avlu fikri", body="önce", project="Ev")
    a.save(kind="idea", title="Avlu fikri", body="sonra", project="Ev", record_id=rid)
    need(a.versions(rid)[0]["body"] == "önce" and a.list("avlu")[0]["body"] == "sonra", "eski hâli kaybolmuş")
    a.save(kind="task", title="Kesit", due="2026-01-01", project="Ev")
    need(a.task_overview("Ev", "2026-02-01")[0]["overdue"] == 1, "gecikmiş iş sayılmadı")
    need(b.import_backup(a.export()) == 2 and b.import_backup(a.export()) == 0, "yedek eksik ya da iki kez geldi")
    need(all(st.draft(n)["body"] for n in st.FIELDS), "boş şablon var")
    return True, f"fikir, sürümü, gecikmiş iş ve yedek doğru; {len(st.FIELDS)} şablon dolu"


@trial("paid_brains", "anahtar yok")
def _frontier(_tmp):
    """OpenAI and Anthropic stay off until the owner gives a key, and a missing key is said, not hidden."""
    from core import frontier as fr, hardware_privacy as hp
    need(not fr.enabled({}) and fr.rungs({}) == (), "anahtar yokken ücretli model açık")
    given = {"openai_api_key": "deneme"}
    need(fr.enabled(given) and not fr.enabled({**given, "use_frontier": False}) and not fr.enabled({**given, "frontier_for_thinking": False}), "verilen anahtar kullanılmıyor ya da kapatılınca da açık")
    with patch.object(hp, "model_sharing_enabled", lambda: False):
        need("42" not in hp.system_status_result({"cpu_percent": 42, "user": "gizli"}, Screen()), "izin yokken bilgisayar bilgisi modele gitti")
    with patch.object(hp, "model_sharing_enabled", lambda: True):
        said = hp.system_status_result({"cpu_percent": 42, "user": "gizli"}, Screen())
        need("42" in said and "gizli" not in said, "izinle yalnız işlemci/bellek gitmeliydi")
    return True, "ücretli modeller anahtarsız kapalı; bilgisayarın bilgisi izinsiz modele gitmiyor"


@trial("panel_live")
def _panel(tmp):
    """The phone panel's own addresses, over the real network layer: strangers are refused at each, the paired phone is served."""
    import socket

    import httpx
    import uvicorn

    from core import remote_control
    from dashboard import server as srv
    panel = srv.DashboardServer()
    panel._uploads_dir = tmp / "yuklenen"
    panel._uploads_dir.mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    uv, woke, did, updated = uvicorn.Server(uvicorn.Config(panel.app, host="127.0.0.1", port=port, log_level="error")), [], [], []
    panel._wake_callback, panel._update_callback = lambda: woke.append(1), lambda: updated.append(1)

    async def main():
        panel._loop = asyncio.get_running_loop()
        await uv.serve()
    t = threading.Thread(target=lambda: asyncio.run(main()), daemon=True)
    t.start()
    try:
        need(_until(lambda: uv.started, 15), "panel açılmadı")
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=15) as web, \
                patch.object(remote_control, "perform", lambda a, n=1: did.append((a, n)) or (True, "oldu", {})):
            for page in ("/", "/login", "/tv", "/assets/reactor.js", "/assets/stark.js", "/assets/friday-theme.css", "/assets/denetim.html", "/api/info"):
                need(web.get(page).status_code == 200, f"{page} açılmıyor")
            need(web.get("/assets/api_keys.json").status_code == 404, "panel başka dosya veriyor")
            closed = [("POST", p) for p in ("/api/command", "/api/quick", "/api/update", "/api/wake", "/api/selftest", "/api/revoke-devices", "/api/screen/pair", "/api/screen/send", "/api/screen/remove",
                                            "/api/screen/open-local", "/api/coffee-fortune", "/api/camera-scan", "/api/upload")] + [("GET", "/api/devices"), ("GET", "/api/files"), ("GET", "/api/task-status")]
            leaks = [p for m, p in closed if web.request(m, p, **({"json": {}} if m == "POST" else {})).status_code not in (401, 403, 422)]
            need(not leaks, f"eşleşmeden cevap veren adres: {leaks}")
            need(web.post("/login", json={"pin": "YANLIS"}).status_code == 401, "yanlış kodla girildi")
            key = panel.new_key()
            got = web.post("/login", json={"pin": key}).json()
            need(got["ok"] and web.post("/login", json={"pin": key}).status_code == 401, "kod ikinci kez kullanılabildi")
            me = {"Authorization": "Bearer " + got["token"]}
            need(web.post("/api/command", json={"text": "saat kaç"}, headers=me).json()["ok"] and _until(lambda: panel._command_queue.qsize() == 1), "telefonun sözü FRIDAY'e ulaşmadı")
            web.post("/api/quick", json={"action": "volume_up", "times": 2}, headers=me)
            need(web.post("/api/quick", json={"action": "format"}, headers=me).status_code == 400 and did == [("volume_up", 2)], f"hızlı komut: {did}")
            web.post("/api/wake", headers=me)
            web.post("/api/update", headers=me)
            need(woke and updated and web.get("/api/devices", headers=me).status_code == 200, "uyandırma, güncelleme ya da cihaz listesi çalışmadı")
            code = web.post("/api/screen/hello", json={"name": "Salon TV"}).json()
            pin = code.get("code") or code.get("pin") or ""
            need(web.post("/api/screen/pair", json={"code": "000", "name": "x"}, headers=me).status_code == 400, "yanlış TV kodu kabul edildi")
            paired = web.post("/api/screen/pair", json={"code": pin, "name": "Salon TV"}, headers=me).json()
            need(paired.get("ok"), f"TV eşleşmedi: {paired}")
            back = web.post("/api/device-login", json={"device_token": got["device_token"]}).json()
            need(back["ok"], "tanıdık telefon geri gelemedi")
            web.post("/api/revoke-devices", headers=me)
            need(web.post("/api/device-login", json={"device_token": got["device_token"]}).status_code == 401, "çıkarılan telefon yine girebildi")
    finally:
        uv.should_exit = True
        t.join(10)
    return True, f"{len(closed)} adres yabancıya kapalı; eşleşen telefonla komut, TV eşleştirme, güncelleme ve çıkarma çalıştı"


@trial("everything_shown")
def _shown(tmp):
    """Each thing FRIDAY's window can be told to show is shown with sample content, without an error, and goes away again."""
    from PyQt6.QtWidgets import QApplication

    from gui import ui_tour
    from ui import FridayUI
    app = QApplication.instance() or QApplication(["friday-deneme"])
    pic = picture(tmp / "resim.png")
    jpg = tmp / "resim.jpg"
    from PIL import Image
    Image.open(pic).convert("RGB").save(jpg)
    html = tmp / "sayfa.html"
    html.write_text("<!doctype html><title>x</title><p>deneme</p>", encoding="utf-8")
    calls = (("show_content", ("BAŞLIK", "metin")), ("show_image", (str(pic), "Resim")), ("show_chess", (True,)), ("show_control_center", (True,)), ("show_audit", (False,)),
             ("show_world_map", (True,)), ("show_ar", ({"pages": [[{"title": "Kart", "body": "x", "meta": ""}]], "camera": False},)),
             ("show_quiz", ("Deneme", [{"question": "2+2?", "options": ["3", "4"], "answer": "4"}])),
             ("show_review", ("İnceleme", "özet", [{"heading": "Not", "detail": "x", "severity": "note", "quote": "", "suggestion": ""}])),
             ("show_confirm", ("Onay", "deneme", "jeton")), ("show_camera_frame", (jpg.read_bytes(),)), ("show_prototype", ("<p>deneme</p>",)),
             ("code_chat", ("open",)),
             ("show_hud", ({"id": "1", "kind": "action", "title": "DENEME", "state": "running", "icon": "◎", "detail": "x"},)),
             ("agent_overlay", ("status", {"text": "çalışıyorum"})), ("agent_overlay", ("hide",)))
    wrong = []
    with patch("core.wake_word.is_ready", return_value=False):
        ui = FridayUI("")                                     # the whole of it, as it starts at home
        w = ui._win
        need(w.isVisible(), "pencere açılmadı")
        w._ready = True
        ui_tour.pump(0.3)
        for name, args in calls:
            base = ui_tour.snapshot(w)
            with ui_tour._Errors() as caught:
                getattr(ui, name)(*args)
                ui_tour.pump(0.25)
            errors = [e for e in caught.items if "OpenGL" not in e]
            if errors:
                wrong.append(f"{name}: {errors[0][:120]}")
            elif name not in ("show_hud", "agent_overlay", "show_camera_frame") and not ui_tour.changes(base, ui_tour.snapshot(w)):
                wrong.append(f"{name}: hiçbir şey görünmedi")
            ui.hide_quiz()
            w.close_all()
            ui_tour.pump(0.1)
        w.close()
        w.deleteLater()
        ui_tour.pump(0.1)
    need(app and not wrong, "; ".join(wrong)[:380])
    return True, f"{len(calls)} gösterme isteği hatasız açıldı ve kapandı"


@trial("settings_kept")
def _settings(_tmp):
    """Every setting with its own switch is changed, read back from the disk, and put back."""
    from memory import config_manager as cm
    pairs = {n[4:]: "save_" + n[4:] for n in dir(cm) if n.startswith("get_") and hasattr(cm, "save_" + n[4:])}
    new = {"hud_style": None, "input_device": "Deneme Mikrofon", "output_device": "Deneme Hoparlör", "provider_mode": None, "sidecar_provider": "gemini"}
    done, wrong = [], []
    for what, setter in sorted(pairs.items()):
        read, write = getattr(cm, "get_" + what), getattr(cm, setter)
        if what in ("voice", "plugin_config", "plugin_enabled", "provider_config", "pipeline"):
            continue
        before = read()
        value = (not before) if isinstance(before, bool) else new.get(what)
        if value is None:
            continue
        write(value)
        if read() != value:
            wrong.append(f"{what}: {read()!r}")
        write(before)
        if read() != before:
            wrong.append(f"{what} geri dönmedi: {read()!r}")
        done.append(what)
    cm.save_plugin_config("deneme", {"a": 1})
    cm.save_plugin_config("deneme", {"b": 2})
    need(cm.get_plugin_config("deneme") == {"a": 1, "b": 2}, f"eklenti ayarı eskisini sildi: {cm.get_plugin_config('deneme')}")
    cm.save_plugin_enabled("chess", False)
    need(not cm.get_plugin_enabled("chess") and "disabled" in use("chess", {"action": "status"}), "kapatılan eklenti çalıştı")
    cm.save_plugin_enabled("chess", True)
    need(not wrong and len(done) >= 6, f"{wrong} · denenen: {done}")
    return True, f"{len(done)} ayar değişti, diskten okundu, geri alındı; kapatılan eklenti çalışmadı"
