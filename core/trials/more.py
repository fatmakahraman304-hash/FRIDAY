"""Trials of what the everyday tools have learned since: each through the tool itself, services by stand-in answers."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from core.trials import need
from core.trials._kit import patch, use
from core.trials.deep import trial


def _sky(days=7, **over):
    base = {"temperature_2m": 15, "precipitation_probability": 5, "precipitation": 0, "weather_code": 1, "wind_speed_10m": 12, "wind_gusts_10m": 20, "relative_humidity_2m": 60}
    start = datetime.combine(date.today(), datetime.min.time())
    out = {"time": [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(24 * days)]}
    out.update({k: [over[k](h // 24, h % 24) if k in over else v for h in range(24 * days)] for k, v in base.items()})
    return {"hourly": out}


@trial("hours", "örnek hava verisi")
def _hours(_tmp):
    from core import hours, open_data
    js = _sky(precipitation_probability=lambda d, h: 90 if d == 1 else 5, precipitation=lambda d, h: 2 if d == 1 else 0, weather_code=lambda d, h: 63 if d == 1 else 1)
    with patch.object(open_data, "geocode", lambda c: {"lat": 35.1, "lon": 33.9, "name": c}), patch.object(open_data, "_get", lambda *_a, **_k: js):
        noon = use("weather_report", {"city": "Mağusa", "time": "yarın öğlen"})
        need("Yarın 11:00–14:00" in noon and "yağmurlu" in noon and "%90" in noon, f"yarın öğleni söylemedi: {noon}")
        site = use("weather_report", {"city": "Mağusa", "work": "beton"})
        need("beton dökümü" in site and "Yarın (yağış)" in site and "07:00–18:00" in site, f"döküm günü yanlış: {site}")
    need(hours.job_of("piknik") == "", "piknik için şantiye ölçüsü kullandı")
    return True, "yarın öğleni saat saat söyledi; yağmurlu günü beton için eledi"


@trial("gold_and_change", "örnek fiyatlar")
def _gold(_tmp):
    from core import open_data

    def get(url, timeout=12):
        if "gold-api" in url:
            return {"price": 3110.34768}
        if ".." in url:
            return {"rates": {"2026-11-25": {"TRY": 40.0}, "2026-12-24": {"TRY": 42.0}}}
        return {"rates": {"TRY": 42.0}}
    with patch.object(open_data, "_get", get):
        gold = use("currency", {"base": "çeyrek altın", "amount": 2})
        need("13.505,80 TRY" in gold and "kuyumcu" in gold, f"çeyrek yanlış: {gold}")
        need("%5,0 arttı" in use("currency", {"base": "dolar", "since": "ay"}), "kurun değişimini yanlış söyledi")
    return True, "çeyreği içindeki altından hesapladı, doların bir aylık değişimini söyledi"


@trial("timers_pause")
def _pause(tmp):
    from core import timers
    with patch.object(timers, "_path", lambda: tmp / "timers.json"):
        use("timers", {"action": "start", "minutes": 10, "name": "fırın"})
        need("duraklatıldı" in use("timers", {"action": "pause", "name": "fırını"}), "duraklatmadı")
        need(timers.take_due(4e9) == [], "duraklatılmış sayaç çaldı")
        need("15 dakika" in use("timers", {"action": "extend", "minutes": 5}), "süre eklemedi")
        need("sürüyor" in use("timers", {"action": "resume"}) and len(timers.take_due(4e9)) == 1, "devam etmedi")
        use("timers", {"action": "watch_start"})
        need("1. tur" in use("timers", {"action": "watch_lap"}) and "Turlar" in use("timers", {"action": "watch_stop"}), "tur saymadı")
    return True, "duraklattı, uzattı, sürdürdü; kronometrede tur aldı"


@trial("expenses_monthly")
def _monthly(tmp):
    from core import expenses as ex
    with patch.object(ex, "_path", lambda: tmp / "gider.json"):
        need("1. günü 15.000 TL" in use("expenses", {"action": "monthly", "what": "kira", "amount": "15.000"}), "kirayı almadı")
        n = len(ex.load()["items"])
        ex.settle(date.today() + timedelta(days=62))
        need(len(ex.load()["items"]) in (n + 2, n + 3) and ex.load()["items"][-1]["category"] == "Fatura", "ayı gelince yazmadı")
        need("yazılmayacak" in use("expenses", {"action": "monthly", "what": "kira", "amount": "0"}), "durdurmadı")
        need("yok" in use("expenses", {"action": "monthly"}), "duranı listede tuttu")
    return True, "kirayı her ay bir kez kendisi yazdı, bitince yazmadı"


@trial("line_speed", "örnek ölçüm")
def _speed(_tmp):
    from plugins import network_check as nc
    with patch.object(nc, "tcp_ms", lambda *_a: 20), patch.object(nc, "dns_ms", lambda: 15), patch.object(nc, "local_ip", lambda: "192.168.1.9"), patch.object(nc, "_rate", lambda way, *_a: {"down": 48.0, "up": 9.0}[way]):
        text = use("network_check", {"speed": True})
    need("İndirme 48" in text and "yükleme 9,0" in text and "1 GB" in text, f"hız söylenmedi: {text}")
    return True, "indirme ve yükleme hızını, 1 GB'ın ne kadar süreceğini söyledi"


@trial("window_layouts", "sahte pencereler")
def _layouts(tmp):
    from core import layouts
    from plugins import workspace_mode as wm
    at = {1: (0, 0, 1000, 800), 2: (100, 100, 700, 500)}
    state = {1: "normal", 2: "normal"}
    exe = {1: "C:/blender.exe", 2: "C:/chrome.exe"}
    screen = [{"Flags": 1, "Work": (0, 0, 2000, 1000)}]

    def move(h, box, st="normal"):
        at[h], state[h] = tuple(map(int, box)), st
    with patch.object(wm.sys, "platform", "win32"), patch.object(layouts, "_path", lambda: tmp / "duzen.json"), patch.object(layouts, "screens", lambda: screen), patch.object(layouts, "move", move), \
            patch.object(layouts, "windows", lambda: [{"hwnd": h, "exe": exe[h], "title": exe[h], "rect": at[h], "state": state[h]} for h in at]), patch.object(layouts, "_start", lambda _e: False):
        need("yerleşti" in use("workspace_mode", {"mode": "place", "main_app": "blender", "side": "sola"}) and at[1] == (0, 0, 1000, 1000), f"sola koymadı: {at}")
        use("workspace_mode", {"mode": "design", "main_app": "blender", "reference_app": "chrome"})
        need(at[2] == (1000, 0, 2000, 1000), f"tek ekranda yan yana olmadı: {at}")
        need("kaydedildi" in use("workspace_mode", {"mode": "save", "name": "proje"}), "düzeni saklamadı")
        at[1], at[2] = (5, 5, 50, 50), (9, 9, 60, 60)
        need("2 pencere" in use("workspace_mode", {"mode": "restore", "name": "projeyi"}) and at == {1: (0, 0, 1000, 1000), 2: (1000, 0, 2000, 1000)}, f"düzen geri gelmedi: {at}")
        need("chrome" in use("workspace_mode", {"mode": "list"}), "düzenleri saymadı")
        need("silindi" in use("workspace_mode", {"mode": "forget", "name": "proje"}) and "yok" in use("workspace_mode", {"mode": "list"}), "düzeni silmedi")
    return True, "pencereyi sola koydu, ikisini yan yana dizdi, düzeni adıyla saklayıp geri getirdi"


@trial("screen_limit")
def _limit(tmp):
    from plugins import _pc_kit as kit, screen_time as st
    today = date.today()
    with patch.object(kit, "DATA", tmp), patch.object(st, "_state", {"on": True}):
        kit.save(st.FILE, {today.isoformat(): {"Steam": 3700, "Blender": 7200}, (today - timedelta(days=8)).isoformat(): {"Blender": 3600}})
        need("2 sa" in use("screen_time", {"action": "report", "app": "blender"}), "tek programı söylemedi")
        need("günde 1 sa" in use("screen_time", {"action": "limit", "app": "steam", "minutes": 60}), "sınırı almadı")
        told = set()
        need(len(st.passed(kit.load(st.FILE), st._limits(), told, today.isoformat())) == 1 and not st.passed(kit.load(st.FILE), st._limits(), told, today.isoformat()), "sınırı söylemedi ya da iki kez söyledi")
        need("kalktı" in use("screen_time", {"action": "limit", "app": "steam", "minutes": 0}) and not st._limits(), "sınır kalkmadı")
    return True, "programın süresini söyledi; sınır dolunca bir kez uyardı"


@trial("disk_where_battery_health", "örnek pil raporu")
def _where(tmp):
    from pathlib import Path

    from plugins import laptop_battery as lb
    big, small = tmp / "Videos", tmp / "Music"
    big.mkdir(), small.mkdir()
    with open(big / "film.mp4", "wb") as f:
        f.truncate(80 * 2**20)
    (small / "a.mp3").write_bytes(b"x")
    with patch.object(Path, "home", classmethod(lambda _c: tmp)):
        text = use("disk_cleanup", {"action": "where"})
    need("Videolar 80" in text and "Müzik" not in text, f"büyük klasörü bulmadı: {text}")
    with patch.object(lb, "_battery", lambda: type("B", (), {"percent": 50, "power_plugged": False, "secsleft": 3600})()), patch.object(lb, "_capacity", lambda: (36000.0, 60000.0, 410)):
        need("%60: yıpranmış" in use("laptop_battery", {"action": "health"}), "pil sağlığını yanlış söyledi")
    return True, "yeri dolduran klasörü ve pilin ne kadar yıprandığını söyledi"


@trial("pdf_marks")
def _pdf_marks(tmp):
    """Numbers, a word, a stamp, a password, pages apart; the original stays byte for byte."""
    from PIL import Image
    from pypdf import PdfReader, PdfWriter

    from core import pdf_text
    w = PdfWriter()
    for _ in range(3):
        w.add_blank_page(595, 842)
    src = tmp / "rapor.pdf"
    w.write(str(src))
    before = src.read_bytes()
    Image.new("RGB", (300, 150), (30, 40, 150)).save(tmp / "kase.png")
    with patch("plugins.file_to_device.roots", lambda: [tmp]):
        need("2 sayfa numaralandı" in use("pdf_tools", {"action": "number", "file": "rapor.pdf", "skip": 1}), "numara koymadı")
        need("2 / 2" in PdfReader(tmp / "rapor numaralı.pdf").pages[2].extract_text(), "son sayfanın numarası yanlış")
        use("pdf_tools", {"action": "watermark", "file": "rapor.pdf", "text": "TASLAK"})
        need("TASLAK" in PdfReader(tmp / "rapor TASLAK.pdf").pages[0].extract_text(), "filigran yok")
        need("1 sayfaya basıldı" in use("pdf_tools", {"action": "stamp", "file": "rapor.pdf", "picture": "kase.png"}), "kaşeyi basmadı")
        need("Parola kondu" in use("pdf_tools", {"action": "lock", "file": "rapor.pdf", "password": "deneme1"}) and PdfReader(tmp / "rapor parolalı.pdf").is_encrypted, "parola koymadı")
        need("parola yanlış" in use("pdf_tools", {"action": "unlock", "file": "rapor parolalı.pdf", "password": "x"}), "yanlış parolayla açtı")
        need("kaldırıldı" in use("pdf_tools", {"action": "unlock", "file": "rapor parolalı.pdf", "password": "deneme1"}), "parolayı kaldırmadı")
        need("3 sayfa resim" in use("pdf_tools", {"action": "pictures", "file": "rapor.pdf"}) and len(list((tmp / "rapor sayfalar").glob("*.png"))) == 3, "resim yapmadı")
        need("3 ayrı dosya" in use("pdf_tools", {"action": "split", "file": "rapor.pdf"}) and pdf_text.count(next((tmp / "rapor parçalar").glob("*.pdf"))) == 1, "ayırmadı")
    need(src.read_bytes() == before, "asıl dosyayı değiştirdi")
    return True, "numara, filigran ve kaşe bastı; parola koyup kaldırdı, sayfaları resim ve ayrı dosya yaptı; aslı değişmedi"


@trial("recent_files")
def _recent(tmp):
    import os
    import time

    from actions import file_controller as fc
    for name, age in (("eski.pdf", 9 * 86400), ("yeni.pdf", 60)):
        time.sleep(0.05)                                             # on Windows the moment it came to this computer counts too
        (tmp / name).write_bytes(b"x")
        os.utime(tmp / name, (time.time() - age,) * 2)
    with patch.object(fc, "_resolve_path", lambda _p: tmp), patch.object(fc, "_is_safe_path", lambda _p: True):
        said = use("file_controller", {"action": "recent", "extension": "pdf"})
        need("yeni.pdf" in said and said.index("yeni.pdf") < (said.find("eski.pdf") if "eski.pdf" in said else 1e9), f"en yeniyi başa koymadı: {said}")
    return True, "son dosyaları en yenisi başta söyledi"


@trial("site_more")
def _site_more(_tmp):
    """Each sum through the tool, against numbers done by hand; what is missing is asked."""
    for args, want in (({"action": "ramp", "rise": .45}, "6,3 m rampa"), ({"action": "parking", "flats": "6x95, 2x140"}, "En az 5 otopark"),
                       ({"action": "insulation", "layers": "sıva 2, tuğla 19, eps 5", "target_u": .3}, "cm daha eps"), ({"action": "roof", "width": 8, "length": 12, "percent": 33}, "1,32 m yüksekte"),
                       ({"action": "daylight", "area": 20, "glass": 2}, "sınırda"), ({"action": "pool", "width": 4, "length": 8, "shallow": 1.2, "deep": 1.8}, "48 m³"), ({"action": "parking"}, "Kaç daire")):
        said = use("site_tools", args)
        need(want in said, f"{args['action']}: {said[:160]}")
    return True, "rampa, otopark, yalıtım, çatı, gün ışığı ve havuz elle yapılan hesapla aynı çıktı"


@trial("places", "örnek harita yanıtları")
def _places(_tmp):
    from core import around, open_data
    from plugins import normal_map as nm
    shown = []

    class W:
        def show_world_layer(self, name, spot):
            shown.append(name)

        def show_map_places(self, rows):
            shown.append(rows[0]["name"])
    elements = [{"type": "node", "id": 1, "lat": 35.13, "lon": 33.95, "tags": {"name": "Uzak Nalbur"}}, {"type": "node", "id": 2, "lat": 35.121, "lon": 33.941, "tags": {"name": "Yakın Nalbur", "phone": "0392"}}]
    with patch.object(nm, "find", lambda _p: [{"name": "Gazimağusa, Kıbrıs", "lat": 35.12, "lon": 33.94, "zoom": 12}]), patch.object(around, "_ask", lambda _q: {"elements": elements}), \
            patch.object(open_data, "_get", lambda *_a, **_k: {"elevation": [90, 90, 90, 100, 100, 100, 110, 110, 110]}):
        said = use("normal_map", {"action": "near", "what": "nalbur", "place": "Mağusa"}, W())
        need(said.index("Yakın Nalbur") < said.index("Uzak Nalbur") and "found" in shown, f"yakındaki başta değil: {said}")
        need("güneye doğru alçalıyor" in use("normal_map", {"action": "ground", "place": "arsa"}, W()), "eğimin yönü yanlış")
    need(len(around.last()) == 2, "küreye gidecek yerler saklanmadı")
    return True, "en yakın nalburu buldu ve küreye koydu; arsanın yüksekliğini ve eğim yönünü söyledi"


@trial("trip_plan", "örnek yol")
def _trip(_tmp):
    from plugins import _map_route as mr, normal_map as nm
    at = {"Mağusa": (35.12, 33.94), "Lefkoşa": (35.18, 33.36), "Girne": (35.34, 33.32)}
    way = {"start": "Mağusa", "end": "Girne", "words": "85 km, arabayla 1 saat 20 dakika", "distance": 85000.0, "duration": 4800.0, "legs": [(60000.0, 3300.0), (25000.0, 1500.0)], "points": []}
    with patch.object(nm, "find", lambda p: [{"name": p, "lat": at[p][0], "lon": at[p][1]}]), patch.object(mr, "route", lambda *_a: dict(way)):
        said = use("normal_map", {"action": "route", "origin": "Mağusa", "destination": "Girne", "stops": "Lefkoşa", "arrive": "10:00", "fuel_price": 40})
    need("Mağusa → Lefkoşa → Girne" in said and "08:30 gibi çık" in said and "238 tutar" in said, f"yolculuk planı yanlış: {said}")
    return True, "uğrak yeri, ne zaman çıkılacağı ve yakıt söylendi"


@trial("price_past")
def _past(_tmp):
    from core import page_watch as pw
    w = {"url": "u", "about": "saat", "below": 2000}
    for text in ("Güzel saat 2.500 TL", "Güzel saat 1.900 TL"):
        pw.compare(w, text)
    said = pw.history(w)
    need("2.500" in said and "1.900" in said and "1 kez" in said, f"fiyatın geçmişi yok: {said}")
    with patch.object(pw, "load", lambda: [{**w, "name": "Saat", "hours": 3.0}]):
        need("en düşük 1.900" in use("page_watch", {"action": "list"}), "listede söylemedi")
    return True, "izlenen fiyatın ilk, en düşük ve şimdiki hâlini söyledi"


@trial("wiz_scene", "sahte ampul")
def _scene(_tmp):
    from plugins import wiz_light as w
    sent = []
    now = {"mac": "a", "state": True, "dimming": 50}

    def query(_ip, method, params=None):
        if method == "setPilot":
            sent.append(params)
            now.update(params)
            return {"success": True}
        return dict(now)
    with patch.object(w, "_query", query), patch.object(w, "_bulbs", lambda: {"192.168.1.5": dict(now)}), patch.object(w, "_known", lambda: {}), patch.object(w.time, "sleep", lambda _s: None):
        need("doğrulandı" in use("wiz_light", {"action": "scene", "scene": "şömine"}) and sent[0]["sceneId"] == 5, f"sahne açılmadı: {sent}")
        need("bilmiyorum" in use("wiz_light", {"action": "scene", "scene": "kara delik"}), "olmayan sahneyi açtı")
    return True, "ampulün şömine sahnesi açıldı ve geri okundu"


@trial("todo_order")
def _todo_order(_tmp):
    use("todo_list", {"action": "add", "item": "Süt al"})
    use("todo_list", {"action": "add", "item": "Fatura", "by": "yarın"})
    need("önemli" in use("todo_list", {"action": "mark", "item": "süt al", "important": True}), "önemli yapmadı")
    said = use("todo_list", {"action": "list"})
    use("todo_list", {"action": "done", "item": "süt al"})
    use("todo_list", {"action": "done", "item": "fatura"})
    need("1. Süt al (önemli)" in said and "2. Fatura (yarın)" in said, f"sırası yanlış: {said}")
    return True, "önemli olan başa geçti, günü olan gününü söyledi"


@trial("cards_aloud")
def _aloud(tmp):
    from core import flashcards as fc
    with patch.object(fc, "_path", lambda: tmp / "kart.json"):
        fc.add("Yapı", [("U değeri nedir?", "Isıl geçirgenlik", "")])
        said = use("flashcards", {"action": "aloud", "deck": "yapı"})
        need("SORU: U değeri nedir?" in said and "SÖYLEME" in said, f"soruyu vermedi: {said}")
        use("flashcards", {"action": "mark", "question": "U değeri nedir?", "known": True})
        need("kalmadı" in use("flashcards", {"action": "aloud"}), "bilineni aynı gün yeniden sordu")
    return True, "kartı sesli sordu, bilinince sıradakine geçti"


@trial("habit_month")
def _habit_month(tmp):
    from core import habit_log as hb
    with patch.object(hb, "_path", lambda: tmp / "h.json"):
        use("habits", {"action": "add", "name": "eskiz"})
        for n in (0, 1, 2, 9):
            use("habits", {"action": "done", "name": "eskiz", "date": (date.today() - timedelta(days=n)).isoformat()})
        said = use("habits", {"action": "list"})
    need("son 10 günde 4 kez (%40), en uzun seri 3 gün" in said, f"ayın özeti yanlış: {said}")
    return True, "son günlerin yüzdesini ve en uzun seriyi söyledi"


@trial("photo_touch")
def _photo(tmp):
    """A dull render gets its light, a crooked one its horizon, four go on one A3; the originals stay as they were."""
    import numpy as np
    from PIL import Image

    from core import pdf_text
    for i, c in enumerate(((90, 80, 70), (60, 90, 60), (70, 70, 120), (120, 90, 60))):
        Image.new("RGB", (900, 600), c).save(tmp / f"r{i}.png")
    before = (tmp / "r0.png").read_bytes()
    with patch("plugins.file_to_device.roots", lambda: [tmp]):
        said = use("photo_touch", {"action": "touch", "file": "r0.png", "exposure": 30, "straighten": 3, "ratio": "16:9"})
        out = np.asarray(Image.open(tmp / "r0 rötuş.png"))
        need("ufku düzeldi" in said and abs(out.shape[1] / out.shape[0] - 16 / 9) < .01 and out.min() > 80, f"rötuş yanlış: {said} {out.shape} {out.min()}")
        need("4 resim A3" in use("photo_touch", {"action": "sheet", "files": [f"r{i}.png" for i in range(4)], "title": "Jüri", "names": ["Ön"]}) and pdf_text.count(tmp / "Jüri.pdf") == 1, "paftaya dizmedi")
        need("neyini" in use("photo_touch", {"action": "touch", "file": "r1.png"}), "istenmeden değiştirdi")
    need((tmp / "r0.png").read_bytes() == before, "asıl resmi değiştirdi")
    return True, "renderi aydınlattı, ufkunu düzeltip kırptı, dördünü tek A3'e dizdi; aslı değişmedi"


@trial("arch_schedule")
def _schedule(tmp):
    """The room, door and window lists and the quantities, from the plan the sheets are drawn from."""
    from openpyxl import load_workbook

    from plugins import architect as ar
    folder = tmp / "Villa_1"
    folder.mkdir()
    (folder / "plan.json").write_text(json.dumps(ar.SAMPLE), encoding="utf-8")
    with patch.object(ar, "project_dir", lambda _n="": folder):
        said = use("architect", {"action": "schedule"})
    need("10 kapı (4 tip), 23 pencere (1 tip)" in said and "11 mahal" in said, f"sayım yanlış: {said[:200]}")
    book = load_workbook(next(folder.glob("Cizelgeler*.xlsx")))
    need(book.sheetnames == ["Mahal listesi", "Kapı ve pencere", "Metraj"] and book["Kapı ve pencere"]["A2"].value == "K1", "Excel eksik")
    return True, "kapı, pencere ve mahalleri çizimden saydı; metrajı Excel'e formülle yazdı"


@trial("reminder_move", "sahte zamanlayıcı")
def _move(_tmp):
    from actions import reminder as rm
    at = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=2)
    rows = [{"text": "Toplantı", "due": at.timestamp(), "jobs": [], "spoken": [], "shared": ""}]
    gone = []
    with patch.object(rm, "waiting", lambda: list(rows)), patch.object(rm, "cancel", lambda r: gone.extend(x["text"] for x in r)), patch.object(rm, "_schedule_linux", lambda *_a: "1"), patch.object(rm, "_schedule_windows", lambda *_a: "1"), \
            patch.object(rm, "_schedule_mac", lambda *_a: "1"), patch.object(rm, "_share_with_devices", lambda *_a: ""), patch.object(rm, "_add_spoken_routine", lambda *_a, **_k: ""), patch.object(rm, "_scripts_dir", lambda: _tmp):
        said = use("reminder", {"action": "move", "message": "toplantıyı", "time": "yarım saat"})
    need("09:30" in said and gone == ["Toplantı"], f"yarım saat ertelemedi: {said} {gone}")
    return True, "toplantı yarım saat sonraya alındı; eskisi ancak yenisi kurulunca kalktı"


@trial("video_find", "örnek altyazı")
def _find(_tmp):
    from actions import youtube_video as yt
    lines = [("merhaba", 0), ("önce kolonlar", 65), ("şimdi duvar metrajına geçelim", 130)]
    with patch.object(yt, "_get_transcript", lambda _v, timed=False: lines):
        said = use("youtube_video", {"action": "find", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "query": "duvar metrajı"})
        need("2:10" in said and "t=130" in said and "0:00" not in said, f"yanlış yer: {said}")
        need("Nothing" in use("youtube_video", {"action": "find", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "query": "tesisat"}), "olmayanı bulduğunu söyledi")
    return True, "videoda duvar metrajının anlatıldığı saniyeyi buldu"


@trial("video_speed", "sahte oynatıcı")
def _video_speed(_tmp):
    state = {"kind": "video", "position": 1, "duration": 9, "speed": 1.0}

    class P:
        def video_state(self):
            return dict(state)

        def video_speed(self, r):
            state["speed"] = r

        def write_log(self, _t):
            pass
    said = use("video_player", {"action": "speed", "speed": 1.5}, P())
    need(state["speed"] == 1.5 and "done" in said, f"hız değişmedi: {said}")
    need("what speed" in use("video_player", {"action": "speed", "speed": 9}, P()) and state["speed"] == 1.5, "olmayacak hızı kabul etti")
    return True, "video 1,5 hızla oynadı, oynatıcıdan okundu"


@trial("diary_weather", "örnek hava kaydı")
def _diary_weather(tmp):
    from docx import Document

    from core import open_data
    from plugins import site_diary as sd
    today = date.today().isoformat()
    use("site_diary", {"action": "add", "text": "Kalıp söküldü", "project": "Hava denemesi"})
    try:
        with patch.object(sd, "_folder", lambda: tmp), patch.object(open_data, "geocode", lambda c: {"lat": 35, "lon": 33, "name": c}), \
                patch.object(open_data, "_get", lambda *_a, **_k: {"daily": {"time": [today], "temperature_2m_min": [9], "temperature_2m_max": [17], "weather_code": [63], "precipitation_sum": [6.2], "wind_gusts_10m_max": [52]}}):
            said = use("site_diary", {"action": "report", "project": "Hava denemesi", "city": "Girne", "days": 1})
        need("havasıyla" in said and any("Hava: 9–17°C, yağmurlu, 6,2 mm" in p.text for p in Document(str(next(tmp.glob("*.docx")))).paragraphs), f"rapora hava girmedi: {said}")
    finally:
        use("site_diary", {"action": "undo"})
    return True, "şantiye raporuna günün havası, yağışı ve rüzgârı yazıldı"
