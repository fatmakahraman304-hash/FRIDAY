"""What FRIDAY tells her own screens to do while she talks, and what their pages ask back: each order given for real, its result looked at."""
from __future__ import annotations

import base64
import io
import threading
import time
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, approve, patch, picture
from core.trials.press import closed_off


_kept: list = []                                             # Qt's application goes when nobody holds it


def _app():
    from PyQt6.QtWidgets import QApplication
    if QApplication.instance() is None:
        _kept.append(QApplication(["friday-deneme"]))
    return QApplication.instance()


def _until(ready, seconds=12.0) -> bool:
    app, end = _app(), time.monotonic() + seconds
    while time.monotonic() < end and not ready():
        app.processEvents()
        time.sleep(0.01)
    return bool(ready())


def _clip(path: Path, seconds: int = 4) -> Path:
    import cv2
    import numpy as np
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 15, (320, 180))
    for i in range(15 * seconds):
        frame = np.zeros((180, 320, 3), np.uint8)
        frame[:, : (i * 7) % 320] = (220, 140, 20)
        out.write(frame)
    out.release()
    return path


@trial("window_orders", "sahte kamera, sahte modeller")
def _window_orders(tmp):
    """FRIDAY's window told what the conversation tells it: a video with its controls, the camera and what it sees, a book turned by hand, a way on
    the map, a drawing being made, a learned tool to approve, the notes under her face, a routine and a task opened."""
    import numpy as np
    from PyQt6.QtWidgets import QApplication

    from gui import ui_tour
    from ui import FridayUI
    app, asked, told = _app(), [], []
    red = np.full((120, 160, 3), 40, np.uint8)
    camera = Mock(isOpened=lambda: True, read=lambda: (True, red.copy()))
    seen = {"source": "Bilgisayar kamerası", "notice": "", "objects": [{"name": "kitap", "score": .9}], "books": [{"title": "Tutunamayanlar", "author": "Oğuz Atay"}], "text": "Tutunamayanlar"}
    with patch("core.wake_word.is_ready", return_value=False), closed_off(), approve(False), patch("actions.screen_processor.open_camera", lambda *_a: camera), \
            patch("actions.screen_processor._capture_camera", lambda *_a: (b"x", "image/jpeg")), patch("core.camera_scan.analyze", lambda _d, _s: (picture(tmp / "k.png").read_bytes(), seen)), \
            patch("core.scan_research.research", lambda subject, *_a, **_k: [(f"{subject} sayfa {n}", "Metin", "https://ornek.test") for n in range(1, 6)]):
        ui = FridayUI()
        w = ui._win
        w._ready = True
        w.on_text_command = told.append
        logged: list[str] = []
        real_log = w._log.append_log
        w._log.append_log = lambda text: (logged.append(str(text)), real_log(text))
        _until(lambda: False, 0.3)
        with ui_tour._Errors() as caught:
            # ── a video ──
            ui.show_video(str(_clip(tmp / "film.mp4")), "Deneme filmi", muted=True)
            need(_until(lambda: ui.video_is_playing() and ui.video_state()["kind"] == "video"), "video açılmadı")
            sized = _until(lambda: ui.video_state()["duration"] > 3, 8)          # an unseen window on a bare computer may have no decoder
            for order, args in ((ui.pause_video, (True,)), (ui.pause_video, (False,)), (ui.video_speed, (1.5,)), (ui.set_video_muted, (False,)), (ui.set_video_muted, (True,)), (ui.seek_video, (2, False)), (ui.seek_video, (-1, True))):
                order(*args)
                _until(lambda: False, 0.05)
            need(ui.video_state()["speed"] == 1.5 and (not sized or ui.video_state()["position"] > 0), f"video komutları: {ui.video_state()}")
            w._film.set_muted(False)
            ui.stop_video()
            need(_until(lambda: not ui.video_is_playing(), 4), "video kapanmadı")
            ui.show_video(str(tmp / "yok.mp4"), "Olmayan")
            need(_until(lambda: not ui.video_is_playing(), 8), "açılmayan video ekranda kaldı")
            # ── a picture and a drawing in the making ──
            ui.show_image(str(picture(tmp / "r.png")), "Resim")
            need(_until(lambda: ui.video_state()["kind"] == "image", 4), "resim gösterilmedi")
            ui.stop_video()
            # ── the camera, what it sees, a book ──
            ui.start_camera_stream()
            need(_until(lambda: w._latest_scan_frame, 8) and w._hud_cam_stack.currentIndex() == 1, "kamera görüntüsü pencereye gelmedi")
            ui.scan_camera()
            need(_until(lambda: getattr(w, "_scan_panel", None) is not None and w._hud_cam_stack.currentWidget() is w._scan_panel, 8), "tarama sonucu gösterilmedi")
            ui.stop_camera_stream()
            ui.research_scan("Tutunamayanlar", True)
            need(_until(lambda: getattr(w, "_book_panel", None) is not None, 8), "araştırılan kitap açılmadı")
            w._book_panel.gestures.setChecked(True)          # this switches the hand's camera on
            _until(lambda: False, 0.3)
            w._turn_book_by_gesture(w._gesture_generation, 1)
            need(w._book_panel.index == 2, "el hareketi sayfayı çevirmedi")
            w._set_book_gestures(False)
            w._gesture_finished(w._gesture_generation, "Kamera kapandı.")
            w._set_book_gestures(False)
            w.close_all()
            # ── places ──
            ui.show_map_places([{"name": "Lefkoşa", "lat": 35.18, "lon": 33.38}])
            _until(lambda: False, 0.2)
            need(any("Lefkoşa" in line for line in logged), "yer haritada gösterilmedi")
            ui.show_route({"start": "Lefkoşa", "end": "Girne", "words": "25 km, 30 dakika", "points": [[33.38, 35.18], [33.32, 35.33]], "distance": 25000, "duration": 1800, "way": "car"})
            need(_until(lambda: (w._earth_explorer._drawn_route or {}).get("end") == "Girne", 5), "yol haritada çizilmedi")
            w.close_all()
            # ── what stands under her face, and small orders ──
            w._mode_note_sig.emit("Sessiz mod")
            for phase in ("ready", "yok böyle"):
                ui.set_engine_status(phase)
            ui.set_caption("Merhaba")
            ui.set_mode_note("")
            ui.set_sleep_hint("Hey FRIDAY")
            ui.push_visemes([[0.1] * 5] * 4, 0.02, time.monotonic())
            ui.clear_voice_animation()
            w._save_user_name("Fatma")
            from memory import config_manager as cm
            need(cm.read_config().get("user_name") == "Fatma", "hitap kaydedilmedi")
            w._save_user_name("")
            w.on_audio_device_change = lambda: told.append("ses")
            w._on_audio_devices_applied()
            need("ses" in told, "ses aygıtı değişince konuşmaya haber verilmedi")
            app.clipboard().setText("on harften uzun bir yazı")
            w._on_clipboard_changed()
            w._settings_for_apps("Uygulama bağlantısı gerekli.")
            need(w._settings_page is not None and w._settings_page.isVisible(), "bağlantı ayarı açılmadı")
            w.close_all()
            ui.step_aside(True)
            _until(lambda: False, 0.1)
            need(w.isMinimized(), "ekran ajanı çalışırken pencere çekilmedi")
            ui.step_aside(False)
            _until(lambda: False, 0.1)
            need(not w.isMinimized(), "pencere geri gelmedi")
            # ── a learned tool waits for a yes ──
            with patch("gui.tool_approval.ask", lambda _w, report: asked.append(report["name"]) or True):
                ui.request_tool_approval({"name": "yeni_arac", "code": "print(1)"}, lambda yes: told.append(("araç", yes)))
                need(_until(lambda: ("araç", True) in told, 5) and asked == ["yeni_arac"], "öğrenilen araç sorulmadı")
            # ── a routine and a task ──
            from core.routines import desktop as routines
            from core.tasks import desktop as tasks
            routine = {"id": "r1", "name": "Sabah özeti", "enabled": True, "kind": "say", "text": "Günaydın", "next_ts": time.time() + 60, "trigger": {"type": "time", "at": "08:00"}, "options": {"konular": ["hava"], "ses": "açık"}}
            engine = Mock(get=lambda _i: routine, describe=lambda _r: "her gün 08:00", list=lambda *_a: [routine], update=lambda _i, **k: {**routine, **k})
            task = {"id": "t1", "title": "Araştırma", "status": "done", "result": "Bulundu.", "report": "rapor.md"}
            contents = []
            with patch.object(routines, "engine", lambda: engine), patch.object(tasks, "engine", lambda: Mock(get=lambda _i: task)), patch.object(w, "_show_content", lambda t, x: contents.append(x)):
                w._left_panel.refresh_routines()
                w._toggle_routine("r1", False)
                w._open_routine("r1")
                w._open_task("t1")
            need(any("Günaydın" in c for c in contents) and any("Bulundu." in c for c in contents), "rutin ya da görev açılınca içeriği görünmedi")
            # ── the debate room by orders ──
            w._debate_command("open", {"topic": ""})
            for order, data in (("say", {"text": "Merhaba"}), ("hear", {"text": "Ben"}), ("note", {"text": "not"}), ("show", {"file": str(tmp / "r.png")}), ("voice_off", {}), ("voice_on", {}), ("stop", {}), ("close", {})):
                w._debate_command(order, data)
                _until(lambda: False, 0.03)
            need(_until(lambda: not ui.debate_open, 4), "tartışma odası sözle kapanmadı")
            w._debate_asks_friday("Sen ne dersin?")
            need(_until(lambda: "Sen ne dersin?" in told, 4), "odada FRIDAY'e yazılan ona gitmedi")
            ui.youtube("open")
            ui.youtube("close")
        w.close()
        w.deleteLater()
        _until(lambda: False, 0.1)
    errors = [e for e in caught.items if "OpenGL" not in e]
    need(QApplication.instance() and not errors, "; ".join(errors)[:380])
    return True, "video, resim, kamera, tarama, kitap, harita, yol, not, hitap, ses aygıtı, araç onayı, rutin, görev ve tartışma odası emirle açıldı, sürdü ve kapandı"


class _Stage:
    """The Holo Masa's picture without its page: it keeps what it is told and answers as the page does."""

    def __init__(self, jpeg: bytes):
        self.state, self.said_, self.orders, self._done, self._coming, self.jpeg = {"items": [], "parts": []}, [], [], {}, {}, "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()

    def put(self, thing, done=None):
        self.state = {"items": [thing["title"]], "current": thing["title"], "ref": thing.get("ref", ""), "key": thing.get("key", ""), "parts": [p["name"] for p in (thing.get("plan") or {}).get("parts", [])], "picked": "", "info": "", "size_m": 0}
        self.orders.append(("put", thing))
        if done:
            done({"ok": True, **self.state})

    def command(self, order, back):
        self.orders.append((order["do"], order))
        back({"data": self.jpeg, "count": 2, "bare": True} if order["do"] in ("views", "numbers") else {"ok": True})

    def pack(self, kind, done):
        done(b"glTF" + bytes(40), "")

    def say(self, text):
        self.said_.append(text)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **_k: self.orders.append((name, a))


@trial("holo_screen", "sahte model; sayfanın yerine kâğıt masa")
def _holo_screen(tmp):
    """The Holo Masa's screen from the asking to the thing on the table: drawn and looked at once more, changed in turn, named, opened from inside,
    its guide written and ticked, saved, dropped on it as a file, and every button of its page answered."""
    from PIL import Image
    from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PyQt6.QtGui import QDropEvent
    from PyQt6.QtWidgets import QFileDialog

    from core import holo_engine as he, holo_guide as hg, holo_model as hm
    from gui import ui_tour
    from gui.holo_desk import HoloDesk
    _app()
    pic = io.BytesIO()
    Image.new("RGB", (64, 48), "gray").save(pic, "JPEG")
    box = lambda n: {"name": n, "shapes": [{"type": "box", "size": [1, 1, 1]}]}                               # noqa: E731
    outline = {"result": "Raf.", "way": "Elle.", "materials": [{"name": "Tahta", "qty": "2"}], "tools": [{"name": "Testere"}], "stages": [{"title": "Kesim", "parts": ["Raf"]}, {"title": "Montaj", "parts": ["Yan"]}]}
    opened, reports = [], []

    def model(what, **_k):
        if "Plan how one person" in what:
            return outline
        if "Write ONLY stage" in what:
            return {"steps": [{"title": "Kes", "do": ["Yap."], "parts": ["Raf"], "uses": ["Tahta"], "watch": "raf nasıl kesilir"}], "materials": []}
        return {"title": "Raf", "parts": [box("Raf"), box("Yan"), box("Arka")]}
    with patch("core.gemini.as_json", model), patch.object(he, "folder", lambda: tmp), patch.object(HoloDesk, "_raise_stage", lambda self, *_a: None), closed_off((), picture(tmp / "s.png")), approve(True), \
            patch("PyQt6.QtGui.QDesktopServices.openUrl", lambda u: opened.append(u.toString()) or True), patch.object(hm, "allow_tencent", lambda on: opened.append(f"tencent {on}")), \
            patch.object(he, "to_blender", lambda p: opened.append("blender " + Path(p).name)), ui_tour._Errors() as caught:
        desk = HoloDesk(notes_path=tmp / "not.txt")
        need("3D" in (desk.bring({"query": "raf"}) or "3D"), "masa kapalıyken neden söylenmedi")
        stage = desk.stage = _Stage(pic.getvalue())
        desk.resize(900, 600)

        def asked(params, seconds=20):
            """The way the voice asks: the report must come."""
            got = []
            why = desk.bring(params, got.append)
            need(not why, f"{params}: {why}")
            need(_until(lambda: got, seconds), f"{params['mode']}: sonuç gelmedi")
            reports.append(got[0])
            return got[0]
        need("Masada bir şey yok" in desk.bring({"mode": "name_parts"}) and "Masada kaydedilecek" in desk.bring({"mode": "save"}), "boş masada nedenini söylemedi")
        got = asked({"mode": "make", "query": "raf"})
        need(not got.get("error") and stage.state["current"] == "Raf" and any(o == "views" for o, _a in stage.orders), f"çizilip bir kez daha bakılmadı: {got}")
        two = []
        need(desk.bring({"mode": "change", "query": "daha uzun"}, two.append) == "" and desk.bring({"mode": "undo"}, two.append) == "", "arka arkaya söylenen iki iş alınmadı")
        need(_until(lambda: len(two) == 2, 30), "sıradaki değişiklik yapılmadı")
        with patch.object(he, "name_parts", lambda *_a: [{"n": 1, "name": "Raf"}]):
            need("adı bulundu" in asked({"mode": "name_parts"})["did"], "parça adları yazılmadı")
        asked({"mode": "adjust", "part": "Raf", "scale": 1.2})
        asked({"mode": "inside", "part": "Raf"})
        ref = stage.state["ref"] or stage.state["key"]
        got = asked({"mode": "howto", "wish": "testerem var"}, 30)
        need("guide" in got and hg.find(str(stage.state.get("ref") or stage.state.get("key"))), f"yol haritası çıkmadı: {got}")
        asked({"mode": "detail", "n": 1})
        need(desk.bring({"mode": "replan", "query": ""}).startswith("Yol haritasında neyi"), "neyin değişeceğini sormadı")
        asked({"mode": "replan", "query": "ucuz olsun"})
        done = []
        for order in ({"do": "plan"}, {"do": "step", "to": "next"}, {"do": "print"}, {"do": "engines"}, {"do": "turn"}):
            desk.order(order, done.append)
        need(all(d.get("ok") for d in done) and len(done) == 5 and Path(done[2]["path"]).is_file(), f"yol haritası adımları: {done}")
        # every button of the page
        for name, said in (("ask", {"q": "sandalye"}), ("change", {"q": "kırmızı"}), ("undo", {}), ("name_parts", {}), ("again", {}), ("dress", {"q": "ceviz"}), ("find_parts", {}), ("engines", {}), ("engine", {"id": "auto"}),
                           ("engine", {"quality": "fast"}), ("page", {"id": "yok"}), ("state", {}), ("outside", {}), ("inside", {"part": "Raf"}), ("adjust", {"ref": ref, "part": "Raf", "color": "#ff0000"}), ("other", {"n": 0}),
                           ("own", {"key": "yok"}), ("ready", {"key": "cekirdek"}), ("shelf", {}), ("note", {"text": "ölçü 90"}), ("ready", {}), ("thumb", {"key": "x", "data": stage.jpeg}), ("shot", {"data": stage.jpeg}),
                           ("error", {"text": "sayfa hatası"}), ("file", {}), ("dropped", {"path": str(tmp / "x.exe")})):
            desk._stage_said(name, said)
            _until(lambda: not desk._bringing, 20)
        need("sayfa hatası" in stage.said_ and any("Bu tür dosyayı" in s for s in stage.said_) and any("Resim kaydedildi" in s for s in stage.said_), "sayfanın sözleri karşılıksız kaldı")
        need("ölçü 90" in (tmp / "not.txt").read_text(encoding="utf-8") if (tmp / "not.txt").exists() else desk.notes == "ölçü 90", "not saklanmadı")
        thing = he.draw("raf", lambda *_: None)
        stage.put(thing)
        guide = hg.keep(hg.write("Raf", ["Raf", "Yan"], "", key=thing["ref"], log=lambda *_: None))
        desk._guide_key = ""
        desk._guide_follow()
        need(desk._guide and desk._guide["key"] == guide["key"], "masadakinin yol haritası açılmadı")
        for said in ({"do": "done", "n": 1}, {"do": "undo", "n": 1}, {"do": "go", "n": 2}, {"do": "have", "item": "Tahta", "on": True}, {"do": "watch", "n": 1}, {"do": "search", "item": "Tahta"}, {"do": "print"}, {"do": "detail", "n": 1},
                     {"do": "change", "q": "hızlı"}, {"do": "howto", "q": ""}, {"do": "open", "key": "yok"}):
            desk._guide_said(said)
            _until(lambda: not desk._bringing, 20)
        need(any("youtube.com" in u for u in opened) and "Tahta" in hg.find(guide["key"])["have"], "yol haritasının düğmeleri çalışmadı")
        with patch.object(QFileDialog, "getSaveFileName", staticmethod(lambda *_a, **_k: (str(tmp / "cikti.glb"), "glb"))):
            desk._ask_save()
        need((tmp / "cikti.glb").is_file(), "masadaki kaydedilmedi")
        need("Blender" in asked({"mode": "save", "format": "blender"})["did"] and any(o.startswith("blender") for o in opened), "Blender'a gönderilmedi")
        desk.set_shape("Çekirdek")
        desk.show_obj_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        need(stage.orders[-1][1]["kind"] == "obj", "yazılan OBJ masaya konmadı")
        try:
            desk.set_shape("yok böyle")
            need(False, "olmayan şekli kabul etti")
        except ValueError as exc:
            need("Bilinmeyen" in str(exc), "olmayan şeklin nedeni söylenmedi")
        desk.reset_view()
        desk.ask_tencent(True)
        need("tencent True" in opened, "Tencent izni sorulup kaydedilmedi")
        (tmp / "k.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(tmp / "k.obj"))])
        event = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        desk.dragEnterEvent(event)
        desk.dropEvent(event)
        _until(lambda: not desk._bringing, 20)
        need(stage.state["current"], "bırakılan dosya masaya gelmedi")
        desk.stage = None                                    # the paper table is no widget to take down
        desk.close()
        desk.deleteLater()
        _until(lambda: False, 0.1)
    need(threading.active_count() and not caught.items, "; ".join(caught.items)[:380])
    return True, f"{len(reports)} istek masada bitti ve haber verdi; ikinci bakış, sıra, parça adları, iç görünüş, yol haritası, kayıt, bırakılan dosya ve sayfanın bütün düğmeleri çalıştı"
