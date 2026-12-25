"""Trials: every remaining action of the assistant, studio, coding and messaging tools (see every.py)."""
from __future__ import annotations

import re
import threading
import time
import types
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, patch, picture, use


def _until(cond, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.03)
    return bool(cond())


@trial("routines_rest")
def _routines(tmp):
    from core.routines import desktop
    from core.trials.assistant import _engine, _Host
    eng = _engine(tmp, _Host())
    with patch.object(desktop, "_engine", eng):
        use("routines", {"action": "add", "kind": "say", "name": "Su", "text": "su iç", "time": "09:00"})
        need("Su" in use("routines", {"action": "list"}, Screen()), "rutin listede yok")
        use("routines", {"action": "update", "name": "Su", "time": "10:15"})
        at = time.localtime(next(r for r in eng.list() if r["name"] == "Su")["next_ts"])
        need((at.tm_hour, at.tm_min) == (10, 15), f"saat değişmedi: {at.tm_hour}:{at.tm_min}")
        use("routines", {"action": "remove", "name": "Su"})
        need(not [r for r in eng.list() if r["name"] == "Su"], "silinen rutin duruyor")
    return True, "listelendi, saati değişti, silindi"


@trial("agenda_rest", "sahte model")
def _agenda(tmp):
    """The week, finishing an item, one task's status and result, stopping a plan."""
    from datetime import date
    from core.tasks import desktop
    from core.tasks.engine import TaskEngine
    eng = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
    scr, today, bt = Screen(), date.today().isoformat(), "background_tasks"
    with patch.object(desktop, "_engine", eng):
        ident = re.search(r"ID (\w+)", use(bt, {"action": "agenda_add", "task": "Maket al", "day": today}, scr)).group(1)
        use(bt, {"action": "agenda_week", "day": today}, scr)
        need("1" in scr.shown[-1][1], f"haftalık durum boş: {scr.shown[-1]}")
        use(bt, {"action": "agenda_complete", "task_id": ident}, scr)
        use(bt, {"action": "agenda_week", "day": today}, scr)
        need(re.search(r"1.{0,20}1|100", scr.shown[-1][1].replace("\n", " ")), f"biten iş sayılmadı: {scr.shown[-1][1][:160]}")
        with approve(False) as asked:
            use(bt, {"action": "agenda_week_review", "day": today}, scr)
        need(asked and "sayı" in asked[0][1], "haftalık değerlendirme sorulmadan dışarı gidiyor")
        tid = re.search(r"t[0-9a-f]{10}", use(bt, {"action": "start", "task": "Yalıtımı araştır"}, scr)).group(0)
        need(tid in use(bt, {"action": "status", "task_id": tid}, scr) or "Yalıtım" in use(bt, {"action": "status", "task_id": tid}, scr), "görevin durumu okunmadı")
        early = use(bt, {"action": "result", "task_id": tid}, scr)
        need("not finished" in early, f"bitmemiş göreve sonuç verdi: {early[:120]}")
        made = use(bt, {"action": "plan", "task": "Kafe", "steps": [{"task": "Arsa"}, {"task": "Taslak"}]}, scr)
        pid = re.search(r"plan_id=\"?(\w+)", made).group(1)
        use(bt, {"action": "plan_cancel", "plan_id": pid}, scr)
        need("ancel" in use(bt, {"action": "plan_status", "plan_id": pid}, scr), "plan durmadı")
    return True, "hafta sayıldı, biten iş işaretlendi; bitmemiş göreve sonuç uydurmadı; plan durdu"


@trial("cognitive_rest", "sahte model")
def _cognitive(tmp):
    from core.tasks import desktop
    from core.tasks.engine import TaskEngine
    eng = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
    bt, scr = "background_tasks", Screen()
    with patch.object(desktop, "_engine", eng):
        flow = use(bt, {"action": "cognitive_start", "task": "Kafe", "nodes": [{"id": "a", "task": "İncele"}, {"id": "b", "task": "Özetle", "depends_on": ["a"]}]}, scr)
        wid = re.search(r"workflow_id=\"?(\w+)", flow).group(1)
        need(wid in use(bt, {"action": "cognitive_list"}, scr), "iş akışı listede yok")
        need("b · pending" in use(bt, {"action": "cognitive_status", "workflow_id": wid}, scr), "adımlar okunmadı")
        need("disabled in Settings" in use(bt, {"action": "cognitive_review", "workflow_id": wid}, scr), "ayar kapalıyken sonuçları modele gönderdi")
        revised = use(bt, {"action": "cognitive_revise", "workflow_id": wid, "node_id": "b", "task": "Tek sayfada özetle"}, scr)
        need("status=" in revised, f"değişiklik cevapsız: {revised[:100]}")
        use(bt, {"action": "cognitive_cancel", "workflow_id": wid}, scr)
        need("workflow_status=cancelled" in use(bt, {"action": "cognitive_status", "workflow_id": wid}, scr), "iş akışı durmadı")
        with patch("core.gemini.as_json", lambda *_a, **_k: None):
            need("valid task graph" in use(bt, {"action": "cognitive_auto", "task": "x", "goal": "Cephe seç"}, scr), "model plan vermeyince başladı")
    return True, "akış listelendi, adımları okundu, durduruldu"


@trial("task_backup")
def _task_backup(tmp):
    """The encrypted copy of the task list: made, limited, listed, checked, and brought out only after a yes, into a folder apart."""
    from core.tasks import desktop
    from core.tasks.engine import TaskEngine
    eng = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
    eng.start("Cephe analizi")
    bt, scr = "background_tasks", Screen()
    with patch.object(desktop, "_engine", eng):
        for action, extra in (("task_checkpoint", {}), ("task_checkpoint", {}), ("task_checkpoint_limit", {"limit_mib": 64}), ("task_checkpoint_verify", {}), ("task_migration_preflight", {})):
            said = use(bt, {"action": action, **extra}, scr)
            need("status=done" in said, f"{action}: {said[:140]}")
        need("'id': 1" in use(bt, {"action": "task_checkpoint_history"}, scr), "kayıt geçmişi boş")
        n = len(scr.shown)
        with approve(False):
            use(bt, {"action": "task_checkpoint_recover"}, scr)
        need(len(scr.shown) == n, "onaysız çıkarıldı")
        with approve():
            use(bt, {"action": "task_checkpoint_recover"}, scr)
        out = Path(scr.shown[-1][1])
        need(out.is_dir() and any("Cephe analizi" in p.read_text(encoding="utf-8", errors="ignore") for p in out.rglob("*") if p.is_file()), f"kurtarılan kopyada görev yok: {out}")
    return True, "şifreli kayıt alındı, doğrulandı; onayla ayrı klasöre çıkarıldı, canlı görevlere dokunulmadı"


@trial("project_rest")
def _project(tmp):
    from core import project_memory as pm
    name = {"project": "Yamaç Evi"}
    with patch.object(pm, "ROOT", tmp / "Projeler", create=True):
        use("project_memory", {"action": "fact", "key": "arsa", "value": "500 m2", **name})
        need("500" in use("project_memory", {"action": "ask", "question": "arsa kaç metrekare", **name}), "bilgi hatırlanmadı")
        use("project_memory", {"action": "need", "items": "kesit, maket", **name})
        need("maket" in use("project_memory", {"action": "done", "items": "kesit", **name}), "eksik kalan söylenmedi")
        need("görünmüyor" in use("project_memory", {"action": "drop", "items": "maket", **name}), "çıkarılan madde duruyor")
        need("Yamaç Evi" in use("project_memory", {"action": "brief", **name}) and "Yamaç Evi" in use("project_memory", {"action": "list"}), "proje listede yok")
    need("kapalı" in use("project_memory", {"action": "reminders_off"}) and "açık" in use("project_memory", {"action": "reminders_on"}), "teslim hatırlatması açılıp kapanmadı")
    return True, "bilgi hatırlandı, eksik liste doğru azaldı, hatırlatma açılıp kapandı"


@trial("architect_rest", "sahte model")
def _architect(tmp):
    """From the sample project: areas, a change, showing, opening, the final folder, Blender and AutoCAD, the AutoCAD question."""
    from core import arch_env
    from core.trials.studio import _plan
    from plugins import architect as ar
    scr, opened, built = Screen(), [], []

    def after(n):
        need(_until(lambda: len(scr.shown) > n and not ar._busy.locked(), 60), f"iş bitmedi: {ar._status}")
        return scr.shown[-1][1]
    with patch.object(ar, "ROOT", tmp / "Mimari"), patch.object(ar, "_open_file", lambda p: opened.append(p) or f"açılıyor: {p.name}"), \
            patch.object(ar, "open_in_autocad", lambda p: opened.append(p) or "AutoCAD'de açılıyor"), patch.object(ar, "to_dwg", lambda _p: None), \
            patch.object(ar, "open_in", lambda app, _f: opened.append(app) or f"{app} açılıyor"), patch.object(ar, "build_in_blender", lambda p, _pl: built.append(p) or "villa.blend"), \
            patch.object(ar, "latest_blender_plan", lambda: _plan()), patch.object(arch_env, "scan", lambda: {}), patch.object(arch_env, "report", lambda _s: "Blender var"), \
            patch("core.gemini.text", lambda *_a, **_k: "PLOT komutunu yaz"):
        use("architect", {"action": "sample"}, scr)
        need("m²" in use("architect", {"action": "areas"}, scr), "alanlar okunmadı")
        folder = ar.projects()[-1]
        need(folder.name in use("architect", {"action": "list"}, scr) and use("architect", {"action": "status"}, scr), "proje listede yok")
        need("ZEMİN KAT PLANI" in use("architect", {"action": "show", "which": "plan"}, scr), "plan gösterilmedi")
        said = use("architect", {"action": "show", "which": "kesitleri"}, scr)
        need("A-A KESİTİ" in said and "PLANI" not in said, f"kesit yerine başka pafta gösterildi: {said[:120]}")
        need("paftası yok" in use("architect", {"action": "show", "which": "merdiven detayı"}, scr), "olmayan pafta gösterildi denildi")
        need("dokunmadım" in use("architect", {"action": "edit", "request": "salonu büyüt", "project": "olmayan apartman"}, scr), "adı verilmeyen projeye dokunuldu")
        n = len(scr.shown)
        with patch.object(ar, "edit_project", lambda f, r: (f, _plan(), ar.draw(_plan(), f, ""))):
            use("architect", {"action": "edit", "request": "salonu büyüt"}, scr)
            need("salonu büyüt" in after(n), "değişiklik söylenmedi")
        need("taşınmadı" in use("architect", {"action": "final"}, scr) and (folder / "plan.json").is_file(), "son klasör hazırlanmadı")
        use("architect", {"action": "autocad"}, scr)
        use("architect", {"action": "open", "app": "revit"}, scr)
        need(len(opened) >= 2, f"program açılmadı: {opened}")
        n = len(scr.shown)
        use("architect", {"action": "blender"}, scr)
        after(n)
        need(built and "m²" in use("architect", {"action": "from_blender"}, scr), "Blender'dan çizim çıkmadı")
        need("PLOT" in use("architect", {"action": "acad", "request": "nasıl çıktı alırım"}, scr), "AutoCAD sorusu cevapsız")
        n = len(scr.shown)
        use("architect", {"action": "env"}, scr)
        need("Blender var" in after(n), "çalışma ortamı raporu yok")
    return True, "alanlar, değişiklik, gösterme, son klasör, AutoCAD, Blender ve ortam analizi"


@trial("blender_rest", "sahte Blender programı")
def _blender(tmp):
    from plugins import _blender_knowledge as know, blender_studio as bs
    calls, scr = [], Screen()

    def invoke(_b, source, folder, mode, *_a, **_k):
        calls.append(mode)
        if mode == "render":
            picture(Path(folder) / "render.png")
        return {"objects": ["Küp"], "blender": "5.0"}
    scene = tmp / "kup.blend"
    scene.write_bytes(b"BLENDER")
    with patch.object(bs, "ROOT", tmp / "B"), patch.object(bs, "executable", lambda: "blender"), patch.object(bs, "invoke", invoke), patch.object(bs, "ensure_live", lambda *_a, **_k: None), \
            patch.object(bs, "project_path", lambda _p: scene), patch.object(know, "ensure", lambda *_a, **_k: None), patch.object(know, "answer", lambda _q: "Işık için Sun ekle"), \
            patch.object(bs.subprocess, "Popen", lambda c, **_k: calls.append("open")), patch.object(bs, "study", lambda *_a: "ışığı çalıştım"):
        need(use("blender_studio", {"action": "status"}, scr), "durum boş")
        for action, extra, word in (("render", {}, "Görüntü hazır"), ("guide", {"request": "ışık nasıl eklenir"}, "Sun")):
            use("blender_studio", {"action": action, "project": "kup", **extra}, scr)
            need(_until(lambda w=word: w in str(scr.shown) + str(scr.logs) + str(scr.said) + bs._status and not bs._lock.locked(), 20), f"{action}: {bs._status}")
        for action in ("inspect", "knowledge", "study", "open"):
            use("blender_studio", {"action": action, "project": "kup", "request": "ışık", "topic": "ışık"}, scr)
            need(_until(lambda: not bs._lock.locked(), 20), f"{action} bitmedi")
            need("Error" not in bs._status, f"{action}: {bs._status[:160]}")
        with approve(False) as asked:
            use("blender_studio", {"action": "install"}, scr)
        need({"render", "open"} <= set(calls), f"Blender'a gidenler: {calls}")
    return True, f"görüntü alındı, soru cevaplandı, sahne okundu; kurulum {'soruldu' if asked else 'gerekmedi'}"


@trial("photo_cad_rest", "sahte Photoshop ve AutoCAD")
def _photo(tmp):
    from core import com_apps
    from plugins import autocad_live as al, photoshop as ps
    img, sent, ran = picture(tmp / "cephe.png"), [], []
    with patch.object(ps, "open_photo", lambda p: sent.append(p) or "Photoshop'ta açtım"), patch.object(ps, "status", lambda: "Photoshop açık: a.psd"), \
            patch("core.gemini.text", lambda *_a, **_k: "Filter > Camera Raw"):
        use("photoshop", {"action": "open", "path": str(img)}, Screen())
        need(sent == [str(img)] and "açık" in use("photoshop", {"action": "status"}, Screen()), f"fotoğraf gitmedi: {sent}")
        need("Camera Raw" in use("photoshop", {"action": "guide", "request": "renk nasıl düzeltilir"}, Screen()), "soru cevapsız")
    doc = Mock(ModelSpace=Mock(Count=3), Layers=Mock(Count=0))
    doc.Name = "ev.dwg"
    with patch.object(com_apps, "with_app", lambda _p, go, **_k: go(Mock())), patch.object(al, "_doc", lambda *_a, **_k: doc), patch.object(al, "status", lambda: "AutoCAD açık"), \
            patch.object(al, "_send", lambda _d, c: ran.append(c)), patch.object(al, "plan_command", lambda *_a: {"lines": ["_LINE 0,0 5,0 "], "explain": "çizgi"}), \
            patch.object(al.time, "sleep", lambda _s: None):
        need("açık" in use("autocad_live", {"action": "status"}, Screen()), "AutoCAD durumu yok")
        with approve():
            said = use("autocad_live", {"action": "command", "request": "5 metre çizgi çiz"}, Screen())
        need(any("LINE" in str(c) for c in ran), f"komut gitmedi: {said[:160]} {ran}")
    return True, "fotoğraf gönderildi, soru cevaplandı, AutoCAD'e çizgi komutu gitti"


@trial("coding_rest", "sahte model ve kod ajanı")
def _coding(tmp):
    """An existing file is changed and backed by its old self; the coding agent is asked, asked how it goes, and resumed."""
    from actions import code_helper as ch, dev_agent as da
    from plugins import github_develop as gd
    f = tmp / "hesap.py"
    f.write_text("print(1)\n", encoding="utf-8")
    model = Mock(generate_content=lambda *_a, **_k: types.SimpleNamespace(text="print(2)\n"))
    with patch.object(ch, "_get_gemini", lambda *_a, **_k: model):
        need("print(2)" in use("code_helper", {"action": "explain", "file_path": str(f)}, Screen()), "açıklama gelmedi")
        with approve():
            use("code_helper", {"action": "edit", "file_path": str(f), "description": "2 yazsın"}, Screen())
            need(f.read_text(encoding="utf-8").strip() == "print(2)", "dosya değişmedi")
            said = use("code_helper", {"action": "auto", "description": "bu kodu açıkla", "file_path": str(f)}, Screen())
            need(said and "Unknown" not in said, f"kendisi seçemedi: {said[:100]}")
            with patch.object(ch, "_run_file", lambda *_a: "2"), patch.object(ch, "run_asked", lambda *_a: "2"):
                built = use("code_helper", {"action": "build", "description": "2 yazdır", "output_path": str(tmp / "yeni.py")}, Screen())
        need((tmp / "yeni.py").is_file(), f"yeni program yazılmadı: {built[:120]}")
    started = []
    with patch.object(da, "_start_improve", lambda folder, d, **_k: started.append(("improve", folder, d)) or "başladı"), \
            patch.object(da, "_start_build", lambda d, *_a, **_k: started.append(("build", d)) or "başladı"), patch.object(da, "_start_resume", lambda n, **_k: started.append(("resume", n)) or "sürüyor"):
        use("dev_agent", {"mode": "improve", "folder": str(tmp), "description": "test ekle"}, Screen())
        use("dev_agent", {"mode": "build", "description": "hesap makinesi"}, Screen())
        use("dev_agent", {"mode": "resume", "project_name": "hesap"}, Screen())
        need("Tell me" in use("dev_agent", {"mode": "improve", "folder": str(tmp)}, Screen()), "ne yapılacağı söylenmeden başladı")
        need(use("dev_agent", {"mode": "status"}, Screen()), "ajanın durumu boş")
    need([s[0] for s in started] == ["improve", "build", "resume"], f"ajana gidenler: {started}")
    done = []
    with patch.object(gd, "workflow", lambda m, *_a: done.append(m) or "tamam"), approve() as asked:
        for mode in ("inspect", "sync"):
            use("github_develop", {"mode": mode}, Screen())
            need(_until(lambda: not gd._LOCK.locked()), f"{mode} bitmedi")
        need(done == ["inspect", "sync"], f"GitHub işleri: {done}")
        need("tarif et" in use("github_develop", {"mode": "self_edit"}, Screen()), "boş istekle kendini değiştirmeye kalktı")
        need("belirt" in use("github_develop", {"mode": "self_release"}, Screen()) and not asked, "neyi yayınlayacağı belli değilken onay istedi")
    return True, "dosya değişti, ajan yeni işe, geliştirmeye ve yarım işe doğru başladı; boş istekle yayın onayı istemedi"


@trial("studio_rest", "sahte pencere")
def _studio(tmp):
    """Videos, sites and pictures already made: how it goes, the list, showing, the folder, the other design, sending."""
    from core import gemini_web, sync_hub, video_studio as vs, web_studio as ws
    from plugins import gallery as gl, video_studio as pv
    scr, w = Screen(), Mock()
    made = tmp / "Video"
    made.mkdir()
    (made / "kup.mp4").write_bytes(b"x")
    with patch.object(vs, "HOME", made), patch.object(pv, "_videos", lambda: [made / "kup.mp4"]), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"):
        need("kup.mp4" in use("video_studio", {"action": "list"}, scr) and use("video_studio", {"action": "status"}, scr), "video listede yok")
        use("video_studio", {"action": "show"}, w)
        need(w.show_video.called, "video oynamadı")
        need(str(made) in use("video_studio", {"action": "folder"}, scr) and "zaten" in use("video_studio", {"action": "setup"}, scr), "klasör ya da kurulum durumu yanlış")
    site = ws.ROOT / "deneme2"
    site.mkdir(parents=True, exist_ok=True)
    (site / "index.html").write_text("<!doctype html><html><head><title>x</title></head><body>x</body></html>", encoding="utf-8")
    need("ikinci" in use("web_studio", {"action": "other", "site": "deneme2"}, scr), "olmayan ikinci tasarımı gösterdi")
    with patch.object(ws, "arena_info", lambda _d: {"previews": {"A": "https://a.test", "B": "https://b.test"}}):
        need("ikinci modelin" in use("web_studio", {"action": "other", "site": "deneme2"}, scr), "ikinci tasarım gösterilmedi")
    need("deneme2" in use("web_studio", {"action": "folder", "site": "deneme2"}, scr) and use("web_studio", {"action": "status"}, scr), "klasör ya da durum yok")
    items, sent, seen = [{"prompt": "taş ev", "url": "https://ornek.test/1.jpg", "from": "Telefon", "ts": "2026-12-20T10:00"}], [], []
    with patch.object(sync_hub, "gallery", lambda: items), patch.object(sync_hub, "send_to_device", lambda d, i: sent.append((d, i["url"])) or (True, "gönderdim")), \
            patch.object(gl, "_show", lambda g, _p: seen.append(g["url"])):
        use("gallery", {"action": "send", "query": "taş", "device": "telefon"}, scr)
        use("gallery", {"action": "show", "query": "taş"}, scr)
        need(_until(lambda: seen) and sent == [("telefon", "https://ornek.test/1.jpg")], f"resim gitmedi: {sent} {seen}")
    drv = Mock(busy=threading.Semaphore(1), call=lambda *_a: ["a", "b"])
    saved = []
    with patch.object(gemini_web, "driver", lambda: drv), patch.object(gemini_web, "set_accounts", saved.append):
        use("gemini_accounts", {"action": "login"}, scr)
        use("gemini_accounts", {"action": "hide"}, scr)
        use("gemini_accounts", {"action": "scan"}, scr)
        need(drv.show_window.called and drv.hide.called and _until(lambda: saved == [["a", "b"]]), f"hesaplar taranmadı: {saved}")
    return True, "videolar ve siteler gösterildi, resim telefona gitti, Gemini hesapları tarandı"


@trial("everywhere_rest", "sahte GitHub")
def _everywhere(_tmp):
    from core import memory_vault, sync_hub
    scr, removed, updated = Screen(), [], []
    key = memory_vault.new_key()
    import sys
    clip = types.ModuleType("pyperclip")
    clip.paste = lambda: "KURTARMA-KODU"
    clip.copy = lambda _t: None
    with patch.object(sync_hub, "settings", lambda: {"github_token": "x", "gist_id": "g1"}), patch.object(sync_hub, "remove_devices", lambda n, stale_only: removed.append((n, stale_only)) or (1, "1 cihaz kaldırıldı.")), \
            patch.object(sync_hub, "request_update_all", lambda: updated.append(1) or True), patch.object(sync_hub, "memory_key", lambda: key), \
            patch.object(sync_hub, "restore_memory", lambda t: (True, f"açıldı {len(t)}")), patch.dict(sys.modules, {"pyperclip": clip}):
        use("friday_everywhere", {"action": "remove_devices", "devices": ["eski tablet"]}, scr)
        use("friday_everywhere", {"action": "update_all"}, Mock())
        need(removed == [(["eski tablet"], False)] and updated, f"cihaz kaldırma / güncelleme: {removed} {updated}")
        said = use("friday_everywhere", {"action": "recovery"}, scr)
        code = memory_vault.recovery_code(key)
        need(code in scr.shown[-1][1] and code not in said, "kurtarma kodu gösterilmedi ya da konuşmaya yazıldı")
        with approve(False) as asked:
            use("friday_everywhere", {"action": "restore"}, scr)
        need(asked and "KURTARMA-KODU" not in str(asked), "geri getirme sorulmadı ya da kod göründü")
        with approve():
            need("açıldı" in use("friday_everywhere", {"action": "restore"}, scr), "geri getirme çalışmadı")
    return True, "eski cihaz kaldırıldı, güncelleme gitti; kurtarma kodu yalnız ekranda, konuşmada değil"


@trial("messages_rest", "sahte WhatsApp ve Telegram")
def _messages(tmp):
    """The messaging tools as they are spoken to: nobody named, nothing running, stopping, forgetting, contacts."""
    from core import whatsapp_chat, whatsapp_contacts as book
    from plugins import message_assistant as ma
    job = {"name": "Deneme Kişi", "state": "talking", "summary": "randevu", "auto": True}

    class Me:
        app, tool = "WhatsApp", "whatsapp"

        def __init__(self):
            self.jobs, self.did, self.driver = [job], [], Mock()

        def status(self):
            return "takip açık"

        def watch(self, on):
            self.did.append(("watch", on))

        def stop(self, j):
            self.did.append(("stop", j["name"]))
            j["state"] = whatsapp_chat.ENDED

        def forget(self, n):
            self.did.append(("forget", n))

        def job(self, n):
            return job if "deneme" in n.lower() and job["state"] != whatsapp_chat.ENDED else None

        def tell(self, j, m):
            self.did.append(("tell", m))
    me = Me()
    with patch.object(whatsapp_chat, "get", lambda *_a: me), patch.object(book, "FILE", tmp / "rehber.json"), patch("core.provenance.answered_since_read", lambda: True):
        vcf = tmp / "r.vcf"
        vcf.write_text("BEGIN:VCARD\nFN:Deneme Kişi\nTEL:0533 000 00 01\nEND:VCARD\n", "utf-8")
        need("1 kişi" in use("whatsapp", {"action": "import_contacts", "path": str(vcf)}, Screen()), "rehber dosyası okunmadı")
        need("1" in use("whatsapp", {"action": "contacts"}, Screen()), "rehber özeti boş")
        for tool, extra in (("whatsapp", {}), ("message_assistant", {"platform": "telegram"})):
            job["state"] = "talking"
            me.did.clear()
            need("takip" in use(tool, {"action": "status", **extra}, Screen()), f"{tool}: durum")
            need("Kim?" in use(tool, {"action": "tell", "message": "x", **extra}, Screen()), f"{tool}: kişi söylenmeden yazdı")
            need("NOT EXECUTED" not in use(tool, {"action": "tell", "name": "deneme", "message": "yarın üçte", **extra}, Screen()), f"{tool}: iletmedi")
            use(tool, {"action": "stop", "name": "deneme", **extra}, Screen())
            use(tool, {"action": "forget", "name": "Deneme Kişi", **extra}, Screen())
            use(tool, {"action": "watch_off", **extra}, Screen())
            use(tool, {"action": "watch_on", **extra}, Screen())
            need(_until(lambda: ("watch", True) in me.did), f"{tool}: takip açılmadı: {me.did}")
            need([d for d in me.did if d[0] != "watch"] == [("tell", "yarın üçte"), ("stop", "Deneme Kişi"), ("stop", "Deneme Kişi"), ("forget", "Deneme Kişi")] and ("watch", False) in me.did, f"{tool}: {me.did}")
        asked = []
        with patch("plugins.whatsapp._take_over", lambda _m, _p, name, goal, _w: asked.append((name, goal)) or "soruldu"):
            use("message_assistant", {"action": "take_over", "platform": "telegram", "name": "Deneme", "goal": "randevu"}, Screen())
        need(asked == [("Deneme", "randevu")], f"devralma: {asked}")
    need("yasak" in use("message_assistant", {"action": "status", "platform": "discord"}), "Discord'da yazmaya kalktı")
    with patch("core.chrome_bridge.available", lambda: False):
        need(use("message_assistant", {"action": "learn", "platform": "instagram"}), "sayfa öğrenme cevap vermedi")
    need(ma.platform_of("telegram") == "telegram", "uygulama adı tanınmadı")
    return True, "WhatsApp ve Telegram: ilet, bırak, unut, takip; kişi söylenmeden yazmadı; Discord'u reddetti"


@trial("calls_rest", "sahte arama masası")
def _calls(_tmp):
    from core import whatsapp_call as wc
    did = []

    class Desk:
        on = groups = False
        talk = True
        line = Mock(press=lambda what: did.append(what) or {"ok": True}, prepare=lambda *_a: did.append("prepare"))

        def __init__(self):
            self._busy = threading.Lock()

        def status(self):
            return "kapalı"

        def going_on(self):
            return []

        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            return lambda *a, **_k: did.append((name, *a)) or True
    desk = Desk()
    with patch.object(wc, "get", lambda *_a: desk), patch("core.provenance.answered_since_read", lambda: True):
        for action, extra in (("status", {}), ("decline", {}), ("hangup", {}), ("take", {}), ("listen", {}), ("listen", {"message": "kulaklıktan"}), ("listen_off", {}), ("tell", {"message": "yarın gelsin"}), ("calls_off", {})):
            said = use("whatsapp_call", {"action": action, **extra}, Screen())
            need("hata" not in said and "NOT EXECUTED" not in said, f"{action}: {said}")
        need({("hang_up",), ("hand_over",), ("set_listen", "speaker"), ("set_listen", "headset"), ("set_listen", ""), ("tell", "yarın gelsin"), ("set_on", False), "decline"} <= set(did), f"eksik: {did}")
        n = len(did)
        with approve(False) as asked:
            use("whatsapp_call", {"action": "calls_on"}, Screen())
            use("whatsapp_call", {"action": "call", "name": "Olmayan Kişi"}, Screen())
        need(asked and len(did) == n, "onaysız aramaya başladı ya da aramaları açtı")
        need("Kimi" in use("whatsapp_call", {"action": "call"}, Screen()), "kimse söylenmeden aradı")
        need("Which group" in use("whatsapp_call", {"action": "join"}, Screen()), "grup söylenmeden katıldı")
        use("whatsapp_call", {"action": "answer"}, Screen())
        need(_until(lambda: ("answer",) in did), "aramayı açmadı")
    return True, "aç, reddet, kapat, devret, dinle, ilet; arama yapmak ve aramalara bakmak onaysız başlamadı"


@trial("screen_rest", "sahte pencere")
def _screen(_tmp):
    """The remaining buttons of the picture-in-picture windows: HUD pages, the video, the debate room."""
    got = []
    w = Mock(ar_command=got.append, video_is_playing=lambda: True, video_state=lambda: {"kind": "video", "position": 30.0, "duration": 100.0, "paused": False},
             debate=lambda a, _p=None: got.append(f"d:{a}"), debate_open=True)
    for action in ("prev", "close", "rescan"):
        use("ar_hud", {"action": action}, w)
    use("ar_hud", {"action": "pick", "pick": "Sinan", "title": "Sinan"}, w)
    need({"prev", "close", "rescan"} <= {str(g) for g in got}, f"HUD düğmeleri: {got}")
    for action in ("forward", "unmute", "stop"):
        use("video_player", {"action": action, "seconds": 10}, w)
    need(w.seek_video.called and w.set_video_muted.call_args.args == (False,) and w.stop_video.called, "video ilerlemedi, sesi açılmadı ya da kapanmadı")
    use("video_player", {"action": "play", "source": "https://ornek.test/a.mp4"}, w)
    for action in ("say", "continue", "stop", "voice_on", "voice_off", "close"):
        use("debate_room", {"action": action, "text": "bence ahşap", "topic": "ahşap"}, w)
    need(len([g for g in got if str(g).startswith("d:")]) >= 5, f"oda komutları: {got}")
    use("holo_desk", {"mode": "status"}, w)
    return True, "HUD sayfaları, video ilerletme ve kapatma, tartışma odasının altı komutu"


@trial("words_rest", "sahte servisler")
def _words(tmp):
    """Lists, looking up and small orders nobody had tried."""
    from core import composio, web_chats
    from actions import web_search as ws, youtube_video as yt
    from plugins import wake_lan as wl
    with patch.object(composio, "is_configured", lambda: True), patch.object(composio, "search", lambda q: {"tools": [{"slug": "GMAIL_FETCH", "toolkit": "gmail", "description": q, "inputs": "q"}], "connections": [], "guidance": ""}), \
            patch.object(composio, "toolkits", lambda **_k: [{"slug": "gmail", "connected": True}]):
        need("GMAIL_FETCH" in use("apps", {"action": "search", "use_case": "mail oku"}) and "gmail" in use("apps", {"action": "connected"}), "uygulama araması boş")
    with patch.object(web_chats, "open_window", lambda s: f"{s} açıldı"):
        need("grok açıldı" in use("ai_chat", {"action": "open", "site": "grok"}), "sohbet penceresi açılmadı")
    with patch.object(ws, "_ddg_search", lambda q, max_results=6: [{"title": q, "snippet": "s", "url": "https://kaynak.test/a", "date": ""}]):
        need("kaynak.test" in use("web_search", {"query": "gazbeton", "mode": "search"}), "düz arama kaynaksız")
    with patch.object(yt, "_scrape_video_info", lambda _i: {"title": "Boğaz", "channel": "K", "views": "10"}):
        need("Boğaz" in use("youtube_video", {"action": "get_info", "url": "https://youtu.be/abcdefghijk"}, Screen()), "video bilgisi okunmadı")
    need(use("youtube_video", {"action": "trending"}, Screen()), "gündem sorusu cevapsız")
    with patch.object(wl, "send", lambda *_a: None):
        use("wake_lan", {"action": "save", "name": "atölye", "mac": "aa-bb-cc-dd-ee-01"})
        need("atölye" in use("wake_lan", {"action": "list"}), "bilgisayar listede yok")
        use("wake_lan", {"action": "forget", "name": "atölye"})
        need("atölye" not in use("wake_lan", {"action": "list"}), "unutulan bilgisayar duruyor")
    use("protocol", {"action": "save", "name": "deneme", "steps": ["Saat kaç"]})
    need("deneme" in use("protocol", {"action": "list"}), "protokol listede yok")
    use("protocol", {"action": "delete", "name": "deneme"})
    use("todo_list", {"action": "add", "item": "çimento"})
    use("todo_list", {"action": "clear_done"})
    need("çimento" in use("todo_list", {"action": "list"}), "açık madde silindi")
    use("todo_list", {"action": "clear"})
    need("çimento" not in use("todo_list", {"action": "list"}), "liste boşalmadı")
    need("Henüz MCP" in use("mcp_servers", {"action": "tools"}), "MCP araç listesi cevapsız")
    for action, extra, word in (("resolve", {"query": "bütçe"}, "CAPABILITIES"), ("list", {}, "/ 1000"), ("status", {}, "açık"), ("guide", {"number": 1}, "")):
        need(word in use("thinking_studio", {"action": action, **extra}), f"yetenek kataloğu {action}")
    need("1." in use("core_modes", {"action": "list"}) and use("core_modes", {"action": "guide", "mode": "Planlama"}), "çekirdek alan anlatılmadı")
    with patch("plugins.chrome_bridge.open_setup", lambda *_a: None, create=True):
        need("uzant" in use("chrome_bridge", {"action": "setup"}), "köprü kurulumu anlatılmadı")
    scr = Screen()
    for view in ("hardware", "memory_processes", "slowdown", "startup", "focus"):
        said = use("native_diagnostics", {"view": view}, scr)
        need("status=done" in said or "Windows desktop required" in said, f"{view}: {said[:120]}")
    use("self_check", {"action": "errors"}, scr)
    use("self_check", {"action": "check"}, scr)
    return True, "uygulama araması, sohbet penceresi, video bilgisi, listeler, tanılama görünümleri"
