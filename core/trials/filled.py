"""The screens with something in them, the audit's own page, the shared memory between two devices and the YouTube channel's own orders."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import patch, picture, server
from core.trials.orders import _app, _until
from core.trials.press import closed_off, press_all, touch_all


@trial("audit_screen", "birkaç satırlık küçük denetim")
def _audit_screen(tmp):
    """The audit's own page: it starts, shows each row as it comes, is stopped half way, starts again, and gives its report and its install lines."""
    from PyQt6.QtGui import QGuiApplication

    from core import audit_mode, chrome_bridge, downloads, system_audit as sa
    from gui import ui_tour
    from gui.audit_page import AuditPage
    _app()
    go, woken = threading.Event(), []

    def slow():
        go.wait(8)
        return "ok", "bitti", ""
    items = [(sa.G_CODE, "Birinci", lambda: ("ok", "iyi", "")), (sa.G_ENV, "İkinci", lambda: ("warn", "Eksik: paket", "cmd› py -m pip install paket")), (sa.G_DO, "Üçüncü", lambda: ("fail", "olmadı", "yeniden dene")), (sa.G_DO, "Yavaş", slow)]
    with patch.object(sa, "plan", lambda *_a, **_k: list(items)), patch.object(chrome_bridge, "ensure", lambda *_a: woken.append(1)), patch.object(audit_mode, "snapshot", lambda: {}), patch.object(audit_mode, "tidy", lambda _s: {"status": "ok", "detail": "temiz", "fix": ""}), \
            patch.object(downloads, "write_script", lambda _r: str(tmp / "kur.cmd")), closed_off(), ui_tour._Errors() as caught:
        page = AuditPage()
        page.resize(1100, 700)
        page.show()
        page.toggle()
        need(page.running() and _until(lambda: sum(r["status"] != "run" for r in page.rows.values()) >= 3, 15), "satırlar geldikçe görünmedi")
        page.toggle()                                        # stop
        go.set()
        need(_until(lambda: not page.running(), 15) and _until(lambda: page.run_btn.isEnabled(), 5), "durdurulunca durmadı")
        page.start()
        need(_until(lambda: not page.running(), 20) and _until(lambda: any(r["title"] == "Yavaş" and r["status"] == "ok" for r in page.results), 5), "yeniden başlayınca bitmedi")
        need(len(woken) == 2, "kapalı Chrome denetimden önce açılmadı")
        page.copy_report()
        need("Üçüncü" in QGuiApplication.clipboard().text(), "rapor kopyalanmadı")
        page.copy_downloads()
        need("pip install paket" in QGuiApplication.clipboard().text(), "kurulum satırları kopyalanmadı")
        page._on_device("new", {"id": "tel", "name": "Telefon", "kind": "phone", "seen": ""})
        page._on_device("offline", {"id": "tel", "name": "Telefon", "kind": "phone"})
        n, bad = press_all(lambda: page, 20, skip=("Başlat", "BAŞLAT", "Yeniden"))
        need(not bad, "; ".join(bad))
        page.close()
        page.deleteLater()
        _until(lambda: False, 0.1)
    errors = [e for e in caught.items if "OpenGL" not in e]
    need(not errors, "; ".join(errors)[:300])
    return True, "başladı, satırlar geldikçe göründü, yarıda durdu, yeniden başlayıp bitti; raporu ve kurulum satırlarını verdi"


@trial("filled_screens", "örnek video, görev, rutin ve ayarlar")
def _filled_screens(tmp):
    """Screens that are empty on a new computer, with something in them: every button of the YouTube screen with films, two channels and a watched
    film; the rows of routines and tasks; a file dropped; the plugins' own settings and the sound devices; Skydive's card moved by hand."""
    from PyQt6.QtCore import QEvent, QMimeData, QPointF, Qt, QUrl
    from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QWidget

    from core import audio_devices, youtube_channel as yc, youtube_film as yf, youtube_watch as yw
    from core.trials.studio import _channels_vault
    from gui import overlays, skydive as sky, ui_tour, widgets
    from gui.youtube_page import YoutubePage
    from memory import config_manager as cm
    from plugins import youtube_studio as ys
    _app()
    film = tmp / "YouTube" / "volkan"
    film.mkdir(parents=True)
    (film / "video.mp4").write_bytes(b"x" * 99)
    pic = picture(film / "kapak.jpg")
    (film / "film.json").write_text(json.dumps({"scenes": [{"lines": [{"name": "Ada", "text": "Merhaba."}]}]}), encoding="utf-8")
    cfg, ran, vid = _channels_vault(), [], "abcdefghijk"
    row = {"folder": str(film), "title": "Volkan", "description": "Açıklama", "tags": [], "category": "27", "format": "", "tall": True, "kids": False, "realistic": False, "at": time.time(), "id": "", "privacy": "", "sent": 0.0, "views": 0, "made": {}}
    shelf = tmp / "izlenen"
    shelf.mkdir()
    seen = {"summary": "Yanardağ anlatılıyor.", "hook": "Patladı!", "scenes": [{"at": "0:00", "to": "0:05", "seen": "dağ", "camera": "yakın"}], "transcript": [{"at": "0:00", "text": "Bak."}]}
    (shelf / f"{vid}.json").write_text(json.dumps({"film": {"id": vid, "title": "Örnek film", "channel": "Kanal", "views": 1200, "seconds": 60, "public": True}, "seen": seen, "at": time.time()}), encoding="utf-8")
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch("memory.config_manager.get_plugin_config", lambda _n: dict(cfg)), patch("memory.config_manager.save_plugin_config", lambda _n, v: cfg.update(v)), \
            patch.object(yw, "shelf", lambda: shelf), patch.object(ys, "run", lambda p, *_a, **_k: ran.append(p) or "[STARTED] Başladı."), patch.object(yc, "_call", lambda *_a, **_k: {"items": []}), closed_off((), pic), ui_tour._Errors() as caught:
        ys._change(lambda b: b["films"].append(row))
        page = YoutubePage()
        page.resize(1200, 800)
        page.show()
        page.show_film(str(film))
        wrong, n = [], 0
        for i in range(page.pages.count()):
            def again(i=i):
                page.go(i)
                return page
            got, bad = press_all(again, 30, pump=0.02)
            more, worse = touch_all(again, 15)
            n, wrong = n + got + more, wrong + bad + worse
        need(not wrong, "YouTube: " + "; ".join(wrong)[:300])
        page.go(0)
        page.show_film(str(film))
        page.change.setText("müziği kıs")
        page._change()
        need(_until(lambda: any(p.get("action") == "change" and p.get("folder") == str(film) for p in ran), 5), "videodaki değişiklik istenmedi")
        page._show_watched(vid)
        page._use_style()
        page._copy_all()
        need(page.like == vid, "izlenen video örnek alınmadı")
        page._fill_library()
        page._open_film(page.films.item(0))
        need(page._film["title"] == "Volkan", "kütüphanedeki video açılmadı")
        page._fill_race()
        need(len(page.race_rows) == 2, f"iki kanal yarışta görünmedi: {len(page.race_rows)}")
        page._race()
        for _n, topic, _k in page.race_rows:
            topic.setText("volkan")
        page._race()
        need(_until(lambda: any(p.get("lanes", "").count("=") >= 2 for p in ran), 5), "yarış başlamadı")
        page.close()
        page.deleteLater()

        # ── rows, the drop zone ──
        host = QWidget()
        host.resize(500, 400)
        host.show()
        clicked = []
        routine, task = widgets.RoutineRow(host), widgets.TaskRow(host)
        routine.set_routine({"id": "r", "name": "Sabah özeti", "enabled": True, "next_ts": time.time(), "trigger": {"type": "time"}, "when": "her gün 08:00"})
        routine.clicked.connect(clicked.append)
        routine.toggled.connect(lambda i, on: clicked.append((i, on)))
        for status in ("running", "scheduled", "waiting_quota", "queued", "done", "failed", "cancelled"):
            task.set_task({"id": "t", "title": "Araştırma", "status": status, "used": {"seconds": 60, "rounds": 1}, "budget": {"minutes": 10}, "not_before": time.time(), "events": []})
            task.repaint()
        task.clicked.connect(clicked.append)
        for w, y in ((routine, 0), (task, 60)):
            w.setGeometry(0, y, 400, w.height())
            w.show()
            w.repaint()
        zone = widgets.FileDropZone(host)
        zone.setGeometry(0, 140, 400, 46)
        zone.show()
        zone.file_selected.connect(clicked.append)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(pic))])
        zone.dragEnterEvent(QDragEnterEvent(QPointF(5, 5).toPoint(), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        zone.repaint()
        zone.dragLeaveEvent(None)
        zone.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        need(Path(zone.current_file()) == pic, "bırakılan dosya alınmadı")
        bad = touch_all(lambda: host, 15)[1]
        zone.clear_file()
        need(not bad and "r" in clicked and "t" in clicked and zone.current_file() is None, f"satıra basınca açılmadı: {bad} {clicked}")

        # ── the plugins' settings, the switches, the sound devices ──
        tried = []
        with patch.object(cm, "save_plugin_config", lambda ns, v: tried.append((ns, v))):
            form = overlays.PluginSettingsOverlay([{"namespace": "yazici", "title": "Yazıcı", "values": {"ad": "Ender"}, "fields": [{"key": "ad", "label": "Ad"}, {"key": "sifre", "type": "password"}, {"key": "tur", "type": "choice", "options": ["PLA", "ABS"]},
                                                    {"key": "acik", "type": "toggle"}], "action": {"label": "Dene", "run": lambda v: (True, f"{v['ad']} hazır")}}], host)
            form.resize(480, 380)
            form.show()
            need(not press_all(lambda: form, 15, skip=("KAPAT",))[1], "eklenti ayarları")
            form._run_action("yazici")
            need(_until(lambda: "Ender hazır" in form._status_labels["yazici"].text(), 5) and any(v.get("ad") == "Ender" for _n, v in tried), "eklenti ayarı denenmedi ya da saklanmadı")
        plugins = overlays.PluginManagerOverlay([{"name": "habits", "valid": True, "description": "Alışkanlık", "file": "habits.py", "error": "", "enabled": True}, {"name": "bozuk", "valid": False, "description": "", "file": "bozuk.py", "error": "yazım hatası", "enabled": False}], host)
        plugins.resize(480, 380)
        plugins.show()
        was = cm.get_plugin_enabled("habits")
        need(not press_all(lambda: plugins, 15, skip=("KAPAT",))[1], "eklenti listesi")
        cm.save_plugin_enabled("habits", was)
        levels = []
        with patch.object(audio_devices, "set_output_volume", lambda v, d="": levels.append(v) or True), patch.object(audio_devices, "get_output_volume", lambda *_a: 40):
            sound = overlays.AudioDeviceOverlay(host)
            sound.resize(480, 380)
            sound.show()
            sound._vol.setValue(55)
            sound._apply_volume()
            need(_until(lambda: levels == [55] or 55 in levels, 5), "ses düzeyi verilmedi")
            sound._volume_follows_device()
            need(sound._vol.value() == 40, "seçilen aygıtın düzeyi gösterilmedi")
            need(not press_all(lambda: sound, 20, skip=("KAPAT",))[1], "ses aygıtları")
            _until(lambda: sound._active is None, 6)
        # ── Skydive's card, moved by hand, with a picture on it ──
        card = sky.SkyCard()
        card.show()
        card.show_picture({"path": str(pic), "under": "Volkan", "more": True})
        need(card.under.isVisible() and "Volkan" in card.under.text(), "karttaki resim gösterilmedi")
        at = card.pos()
        ui_tour.pump(0.05)
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=card.rect().center())
        spot = QPointF(card.mapToGlobal(card.rect().center())) + QPointF(30, 20)
        card.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(40, 40), spot, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        need(card.pos() != at, "kart elle taşınmadı")
        QTest.mouseRelease(card, Qt.MouseButton.LeftButton)
        card.close()
        for w in (card, host):
            w.close()
            w.deleteLater()
        _until(lambda: False, 0.1)
    errors = [e for e in caught.items if "OpenGL" not in e]
    need(not errors, "; ".join(errors)[:300])
    return True, f"dolu YouTube ekranında {n} düğme ve kutu, rutin ve görev satırları, bırakılan dosya, eklenti ayarları, ses aygıtları ve Skydive kartı çalıştı"


@trial("one_brain_live", "sahte GitHub ve bildirim sunucusu")
def _one_brain_live(_tmp):
    """The shared memory while it runs: made, joined, a note goes up and a phone's note comes down, this computer says it is here and that it leaves; the hourly limit slows it."""
    from core import sync_hub as sh
    store, said = {}, []

    def answer(method, path, body, _h):
        if path.startswith("/bildirim"):
            if method == "POST":
                said.append(json.loads(body))
                return 200, {}
            return 200, "\n".join([json.dumps({"event": "open"}), json.dumps({"event": "message", "message": json.dumps({"id": "tel", "name": "Telefon", "kind": "phone", "t": "here"})})]) + "\n"
        if method == "POST":
            store.update({n: f["content"] for n, f in json.loads(body)["files"].items()})
            return 201, {"id": "ortak"}
        if method == "PATCH":
            for n, f in json.loads(body)["files"].items():
                store.pop(n, None) if f is None else store.__setitem__(n, f["content"])
            return 200, {}
        if method == "DELETE":
            return 204, ""
        return 200, {"id": "ortak", "files": {n: {"filename": n, "content": t, "truncated": False, "size": len(t)} for n, t in store.items()}}
    conf, before = {}, {k: v.copy() if isinstance(v, (list, dict, set)) else v for k, v in sh._state.items()}
    with server(answer) as (url, _seen), patch.object(sh, "API", url), patch.object(sh, "PRESENCE_ROOT", url + "/bildirim/"), patch.object(sh, "settings", lambda: dict(conf)), patch.object(sh, "memory_key", lambda *_a: ""), \
            patch.object(sh, "POLL_SECONDS", 0.2), patch.object(sh, "IDLE_POLL_SECONDS", 0.2):
        need(not sh.start(lambda _t: None) and sh._state["status"] == "kurulmadı", "kurulmadan çalıştı")
        gid, why = sh.create_gist("anahtar")
        need(gid == "ortak" and not why and "memory.json" in store, f"ortak hafıza kurulmadı: {why}")
        conf.update(github_token="anahtar", gist_id=gid)
        store["device-tel.json"] = json.dumps({"id": "tel", "name": "Telefon", "kind": "phone", "seen": sh._now(), "commands": True, "active": False, "claim": "", "caps": ["mic"]})
        need(sh.start(lambda _t: None), f"başlamadı: {sh._state['status']}")
        try:
            need(_until(lambda: any(n.startswith("device-") and n != "device-tel.json" for n in store), 25), f"laptop kendini yazmadı: {sh._state['status']}")
            need(_until(lambda: any(d.get("id") == "tel" for d in sh._state["devices"]), 15), "telefon görünmedi")
            need(any(d.get("id") == "tel" for d in sh.snapshot_devices()), "denetim cihazları okuyamadı")
            sh.set_active(True)
            sh.claim()
            need(_until(lambda: said, 10), "burada olduğunu duyurmadı")
            need(sh.request_update_all() and "update.json" in store, "öteki cihazlara güncelleme gitmedi")
            for hook, fn in ((sh.on_update, lambda: None), (sh.on_owner_change, lambda *_a: None), (sh.on_item, lambda *_a: None)):
                hook(fn)
            usual = sh._poll_delay()
            sh._state["rate_reset"] = time.time() + 300
            need(sh._limited() and sh._poll_delay() > 200 > usual, "saatlik sınırda beklemedi")
            sh._state["rate_reset"] = 0
            sh.say_goodbye()
            mine = json.loads(next(t for n, t in store.items() if n.startswith("device-") and n != "device-tel.json"))
            need(mine["active"] is False, "kapanırken öteki cihazlara söylemedi")
        finally:
            sh.stop()
            _until(lambda: not sh._state["thread"].is_alive(), 10)
            journal = sh._state.get("journal")
            if journal is not None:
                journal.close()
            sh._state.update({k: v for k, v in before.items() if k != "stop"})          # "stop" stays set, so that the trial's own threads end
    return True, "ortak hafıza kuruldu, laptop ve telefon birbirini gördü, güncelleme duyuruldu, sınırda yavaşladı, kapanırken haber verdi"


@trial("channel_orders", "sahte YouTube")
def _channel_orders(_tmp):
    """What the YouTube channel is told, word by word: a film renamed without losing the rest, hidden, put in a list, answered, removed; the channel's own page dressed; nothing said to be done that YouTube did not take over."""
    from core import youtube_channel as yc
    video = {"id": "V", "snippet": {"title": "Eski", "description": "Uzun açıklama", "tags": ["a"], "categoryId": "27"}, "status": {"privacyStatus": "public", "embeddable": True, "license": "youtube"}, "statistics": {"viewCount": "7"}, "contentDetails": {"duration": "PT1M"}}
    lists, sent = [], []
    channel = {"id": "UC1", "snippet": {"title": "Deneme", "customUrl": "@deneme"}, "brandingSettings": {"channel": {"title": "Deneme", "country": "TR"}, "image": {}}}
    there = [True]

    def call(method, path, params=None, body=None, **_k):
        sent.append((method, path, body))
        if path == "videos" and method == "PUT":
            for key in ("snippet", "status"):
                if key in body:
                    video[key] = dict(body[key])             # YouTube forgets what is not sent again
            return {}
        if path == "videos" and method == "DELETE":
            there[0] = False
            return {}
        if path == "videos":
            return {"items": [video] if there[0] else []}
        if path == "playlists":
            if method == "POST":
                lists.append({"id": "L", "snippet": {"title": body["snippet"]["title"]}, "contentDetails": {"itemCount": 0}})
                return {"id": "L"}
            return {"items": lists}
        if path == "playlistItems":
            if method == "POST":
                lists[0]["films"] = [body["snippet"]["resourceId"]["videoId"]]
                return {}
            return {"items": [{"id": "x"}] if params.get("videoId") and lists and lists[0].get("films") else [] if params.get("videoId") else [{"contentDetails": {"videoId": "V"}}]}
        if path == "channels":
            if method == "PUT":
                channel["brandingSettings"]["channel"] = {k: v for k, v in body["brandingSettings"]["channel"].items() if k != "keywords"}          # it did not take the keywords
                return {}
            return {"items": [channel]}
        return {"id": "C2"} if path == "comments" else {}
    with patch.object(yc, "_call", call):
        got = yc.edit("V", title="Yeni başlık")
        need(got["title"] == "Yeni başlık" and got["description"] == "Uzun açıklama" and got["tags"] == ["a"], f"başlık değişirken öteki yazılar silindi: {got}")
        yc.set_privacy("V", "private")
        need(video["status"]["privacyStatus"] == "private" and video["status"]["embeddable"] is True, f"görünürlük değişirken öteki ayar kayboldu: {video['status']}")
        need([f["id"] for f in yc.films()] == ["V"] and yc.opens("V") == "", "kanaldaki videolar okunmadı")
        need(yc.new_playlist("Volkanlar") == "L" and yc.playlists()[0]["title"] == "Volkanlar", "liste açılmadı")
        yc.into_playlist("L", "V")
        before = len(sent)
        yc.into_playlist("L", "V")
        need(sum(m == "POST" for m, _p, _b in sent[before:]) == 0, "aynı video listeye iki kez kondu")
        need(yc.reply("C1", "Teşekkürler") == "C2", "yoruma cevap gitmedi")
        took = yc.dress(description="Yanardağlar", keywords=["volkan"], country="TR")
        need("hakkında yazısı" in took and "anahtar kelimeler" not in took, f"YouTube'un almadığını aldı dedi: {took}")
        need(yc.delete("V") and not yc.films(), "silinen video duruyor")
        try:
            yc.set_privacy("V", "public")
            need(False, "olmayan videoyu değiştirdim dedi")
        except yc.ChannelError as exc:
            need("bulunamadı" in str(exc), "nedeni söylenmedi")
    return True, "başlık değişince açıklama kaldı; gizlendi, listeye bir kez kondu, yorum yanıtlandı, kanal yazısı değişti, YouTube'un almadığı söylenmedi, silindi"
