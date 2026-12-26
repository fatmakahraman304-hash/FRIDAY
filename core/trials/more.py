"""Trials of what the everyday tools have learned since: each through the tool itself, services by stand-in answers."""
from __future__ import annotations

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
    for name, age in (("yeni.pdf", 60), ("eski.pdf", 9 * 86400)):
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
