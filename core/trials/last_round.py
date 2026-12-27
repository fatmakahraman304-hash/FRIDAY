"""Trials of the everyday tools that learned something in the last round: each through the tool itself."""
from __future__ import annotations

import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from core.trials import need
from core.trials._kit import Screen, patch, use
from core.trials.deep import _until, trial


@trial("deadline_moved", "yazıp ertelemek")
def _deadline(_tmp):
    from core import deadlines as dl
    day = date.today() + timedelta(days=20)
    use("deadlines", {"action": "add", "name": "deneme köşkü", "date": day.isoformat()})
    said = use("deadlines", {"action": "move", "name": "deneme köşkü", "days": 7})
    need("7 gün ertelendi" in said and dl.say_day(day + timedelta(days=7)) in said, f"ertelemedi: {said}")
    back = use("deadlines", {"action": "move", "name": "köşkü", "days": -500})
    need("geçmiş bir gün" in back and dl.say_day(day + timedelta(days=7)) in back, f"geçmişe aldı: {back}")
    need("listeden çıktı" in use("deadlines", {"action": "remove", "name": "deneme köşkü"}), "çıkarmadı")
    need("deneme köşkü" not in use("deadlines", {"action": "list"}), "çıkardığı hâlâ listede")
    return True, "teslimi bir hafta erteledi, geçmişe almadı, sonra listeden çıkardı"


@trial("survey_materials", "iki odanın ölçüsü")
def _materials(_tmp):
    use("survey", {"action": "add", "project": "Deneme ev", "room": "Salon", "width": 5, "length": 4, "height": 3, "openings": 6})
    use("survey", {"action": "add", "project": "Deneme ev", "room": "Oda", "width": 3, "length": 4, "height": 3})
    try:
        said = use("survey", {"action": "materials", "project": "Deneme ev"})
        # walls 18 x 3 - 6 + 14 x 3 = 90 m2, two coats, 10 m2 a litre; floor 32 + 10 %; skirting 32 + 5 %
        need("90 m², 2 kat → 18 litre" in said and "35,2 m²" in said and "34 m" in said, f"hesap yanlış: {said}")
        need("Oda için kapı ve pencere alanı girilmemiş" in said, f"eksik boşluğu söylemedi: {said}")
        need("48 m², 1 kat → 4 litre" in use("survey", {"action": "materials", "project": "Deneme ev", "room": "salon", "coats": 1, "cover": 12}), "yalnız salonu hesaplamadı")
    finally:
        for room in ("Salon", "Oda"):
            use("survey", {"action": "remove", "project": "Deneme ev", "room": room})
    return True, "iki odanın boyasını, seramiğini ve süpürgeliğini buldu; kapısı girilmemiş odayı söyledi"


@trial("backup_changes", "geçici klasör")
def _changes(tmp):
    from core import folder_backup as fb
    box = Path(tmp) / "villa deneme"
    box.mkdir()
    for name, text in (("plan.txt", "eski plan"), ("kesit.txt", "kesit"), ("not.txt", "aynı")):
        (box / name).write_text(text, encoding="utf-8")
    with patch.object(fb, "home", lambda: Path(tmp) / "yedek"), patch.object(fb, "_path", lambda: Path(tmp) / "y.json"), patch("plugins.my_documents._folder", lambda _t: box), \
            patch("actions.file_controller._SAFE_ROOTS", [Path(tmp)]):
        use("folder_backup", {"action": "now", "folder": str(box)})
        still = use("folder_backup", {"action": "changes", "folder": str(box)})
        need("değişen bir şey yok" in still, f"değişmemiş klasörü değişmiş saydı: {still}")
        (box / "plan.txt").write_text("yeni plan", encoding="utf-8")
        later = time.time() + 60
        for name in ("plan.txt", "not.txt"):                        # not.txt is only touched: its words are the same
            os.utime(box / name, (later, later))
        (box / "kesit.txt").unlink()
        (box / "çatı.txt").write_text("çatı", encoding="utf-8")
        said = use("folder_backup", {"action": "changes", "folder": str(box)})
    need("Değişen: 1 — plan.txt" in said and "Yeni: 1 — çatı.txt" in said and "Artık olmayan: 1 — kesit.txt" in said, f"farkı bulamadı: {said}")
    return True, "yedeğe göre değişen, yeni ve silinen dosyayı buldu; yalnız dokunulmuşu değişmiş saymadı"


@trial("focus_week", "örnek odak kaydı")
def _focus(_tmp):
    from plugins import focus_mode as fm
    now = datetime(2026, 12, 23, 15, 0).timestamp()                  # a Wednesday
    hour = 3600
    log = [{"start": now - 7 * 24 * hour, "end": now - 7 * 24 * hour + hour, "task": "eski"},
           {"task": "villa", "spans": [[now - 25 * hour, now - 24 * hour], [now - 23.5 * hour, now - 22.5 * hour]]},
           {"task": "rapor", "spans": [[now - hour / 2, now + hour / 2]]}]
    with patch.object(fm.kit, "load", lambda _n: {"log": log}), patch.object(fm.time, "time", lambda: now):
        said = use("focus_mode", {"action": "stats"})
    need("2 sa 30 dk çalıştın" in said and "bugün 30 dk" in said and "villa 2 sa" in said and "eski" not in said, f"hafta yanlış: {said}")
    phases = fm.plan(50, 10, 2, 0.0)
    need(fm._spans(50, phases) == [[0.0, 3000.0], [3600.0, 6600.0]], "molayı çalışma saydı")
    return True, "haftanın odak süresini işlere göre verdi; mola ve geçen hafta sayılmadı"


@trial("meetings_found", "iki örnek toplantı dosyası")
def _meetings(tmp):
    from core import meeting
    from plugins import meeting_notes as mn
    folder = Path(tmp) / "Toplantilar"
    base = {"summary": "Konuşuldu.", "questions": [], "tasks": [], "dropped": 0}
    meeting.write_docx({"name": "", "start": datetime(2026, 11, 3, 10).timestamp(), "lines": [["10:01", "kalıbı cuma günü kuruyoruz"]],
                        "result": {**base, "title": "Şantiye", "decisions": [{"text": "Kalıp cuma kurulacak", "quote": "kalıbı cuma günü kuruyoruz"}]}}, folder)
    meeting.write_docx({"name": "", "start": datetime(2026, 12, 1, 10).timestamp(), "lines": [["10:01", "bütçe aynı kalsın"]], "result": {**base, "title": "Bütçe", "decisions": []}}, folder)
    with patch.object(mn, "_folder", lambda: folder):
        said = use("meeting_notes", {"action": "find", "text": "kalıp"})
        need("03.11.2026" in said and "Kalıp cuma kurulacak" in said and "01.12.2026" not in said, f"toplantıyı bulamadı: {said}")
        need("geçmiyor" in use("meeting_notes", {"action": "find", "text": "asansör"}), "olmayan sözü buldu")
    return True, "kalıbın konuşulduğu toplantıyı günüyle buldu; geçmeyen sözü uydurmadı"


@trial("leaving_home", "örnek ev")
def _home(_tmp):
    from plugins import smart_home as sh

    def e(i, state, name, **a):
        return {"entity_id": i, "state": state, "attributes": {"friendly_name": name, **a}}
    house = [e("light.salon", "on", "Salon ışığı"), e("light.oda", "off", "Oda ışığı"), e("binary_sensor.balkon", "on", "Balkon kapısı", device_class="door"),
             e("lock.dis", "unlocked", "Dış kapı"), e("climate.klima", "cool", "Klima"), e("binary_sensor.mutfak", "unavailable", "Mutfak penceresi", device_class="window")]
    sent = []
    with patch.object(sh, "_states", lambda *_a: house), patch.object(sh, "_call", lambda *a, **_k: sent.append(a)):
        said = use("smart_home", {"action": "check"})
    need(all(w in said for w in ("Balkon kapısı", "Kilitli olmayan: Dış kapı", "Yanan ışık: Salon ışığı", "Klima")) and "Oda ışığı" not in said, f"evi eksik saydı: {said}")
    need("durumu bilinmeyen: Mutfak penceresi" in said and not sent, f"bilinmeyeni söylemedi ya da bir şeye dokundu: {said} {sent}")
    need("algılayıcısı bağlı değil" in sh.left_open([house[1]]), "algılayıcı yokken kapıları kapalı sandı")
    return True, "evden çıkarken açık kalanı, kilitsiz kapıyı ve cevap vermeyeni söyledi; hiçbirine dokunmadı"


@trial("real_shadows", "Blender'a giden iş")
def _shadows(tmp):
    from PIL import Image

    import zoneinfo

    from plugins import _blender_knowledge as know, blender_studio as bs, site_tools as st
    asked = []

    def invoke(_b, _s, folder, mode, *_a, **k):
        asked.append((mode, k["suns"]))
        out = []
        for n, (label, _h, _c) in enumerate(k["suns"]):
            for view in ("top", "side"):
                path = Path(folder) / f"{n}{view}.png"
                Image.new("RGB", (64, 64), "white").save(path)
                out.append([label, view, str(path)])
        return {"shadows": out}
    scene = Path(tmp) / "scene.blend"
    scene.write_bytes(b"BLENDER")
    (Path(tmp) / "plan.json").write_text('{"site": {"north": 30}}', encoding="utf-8")
    scr = Screen()
    with patch.object(bs, "ROOT", Path(tmp) / "Blender"), patch.object(bs, "executable", lambda: "blender"), patch.object(bs, "invoke", invoke), \
            patch.object(bs, "ensure_live", lambda *_a, **_k: None), patch.object(bs, "project_path", lambda _p: scene), patch.object(know, "ensure", lambda *_a, **_k: None):
        use("blender_studio", {"action": "shadows", "project": "villa", "city": "Gazimağusa", "day": "2026-12-21", "hours": "12, 21"}, scr)
        need(_until(lambda: "golge.png" in bs._status and not bs._lock.locked(), 20), f"gölge işi bitmedi: {bs._status}")
    said = bs._status
    path = next((Path(tmp) / "Blender").glob("*/golge.png"))
    (_l, height, turned), = asked[0][1]
    need(asked[0][0] == "shadows" and 30.5 < height < 31.8 and 200 < turned < 220, f"güneş yanlış: {asked}")          # noon: about 184 degrees, and 30 for the site
    need("21:00 saatinde güneş yok" in said and Image.open(path).size[0] == 480, f"gece saatini çizdi: {said}")
    with patch.object(zoneinfo, "ZoneInfo", side_effect=zoneinfo.ZoneInfoNotFoundError):          # Windows: no list of zones
        own = [st._zone("Gazimağusa"), st._zone("Ankara")]
    turns = [datetime(2026, m, d, h, tzinfo=own[0]).utcoffset().seconds // 3600 for m, d, h in ((3, 29, 2), (3, 29, 4), (10, 25, 2), (10, 25, 4))]
    need(turns == [2, 3, 3, 2] and datetime(2026, 1, 5, tzinfo=own[1]).utcoffset() == timedelta(hours=3), f"yaz saati yanlış: {turns}")
    return True, "21 Aralık öğleninin güneşini arsanın kuzeyine göre çevirip Blender'a verdi; gece saatini söyledi"
