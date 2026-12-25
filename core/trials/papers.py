"""Trials: files that come from others — a letter, an invitation, a parcel from the map, a book, a model only its own program opens."""
from __future__ import annotations

import json
import struct
import zipfile
from datetime import date, datetime, timedelta, timezone

from core.trials import need, trial
from core.trials._kit import Screen, patch, use
from core.trials.inner import _until


@trial("mail_file")
def _mail(tmp):
    letter = tmp / "teklif.eml"
    letter.write_bytes(("From: =?utf-8?B?QXnFn2Ugw4dlbGlr?= <ayse@ornek.org>\nTo: m@ornek.org\nReply-To: odeme@baska.xyz\nDate: Mon, 11 Jan 2027 14:05:00 +0300\nSubject: Şantiye teklifi\nMIME-Version: 1.0\n"
                        "Content-Type: multipart/mixed; boundary=b\n\n--b\nContent-Type: text/plain; charset=windows-1254\n\nKapı ölçüsü 90 olacak.\n--b\nContent-Type: text/plain; name=\"../liste.txt\"\n"
                        "Content-Disposition: attachment\n\nSeramik 145 m2\n--b\nContent-Type: application/octet-stream; name=fatura.pdf.exe\nContent-Disposition: attachment\n\nMZ\n--b--\n").encode("cp1254"))
    said = use("file_processor", {"file_path": str(letter)}, Screen())
    need(all(x in said for x in ("Ayşe Çelik <ayse@ornek.org>", "11 Ocak 2027 Pazartesi", "Şantiye teklifi", "Kapı ölçüsü 90 olacak", "liste.txt")), f"mektup yanlış okundu: {said[:400]}")
    need("odeme@baska.xyz" in said and "fatura.pdf.exe" in said.split("Dikkat")[1], "dikkat edilecek yeri söylemedi")
    said = use("file_processor", {"file_path": str(letter), "action": "extract"}, Screen())
    need([p.name for p in (tmp / "teklif ekleri").iterdir()] == ["liste.txt"] and "Not saved: fatura.pdf.exe" in said, f"ekler: {said}")
    return True, "Türkçe harfleriyle okudu, eki kaydetti, programı kaydetmedi; cevabın başka adrese gittiğini söyledi"


@trial("calendar_file")
def _calendar(tmp):
    from core import calendar_file as cf, identity
    invite = tmp / "davet.ics"
    here = timezone(timedelta(hours=3))
    cf.write([cf.Event("Jüri, 2. aşama", datetime(2027, 1, 11, 14, 0, tzinfo=here), datetime(2027, 1, 11, 17, 0, tzinfo=here), "B Blok"), cf.Event("Toplantı", date(2020, 1, 6), repeat="FREQ=WEEKLY;BYDAY=MO")], invite)
    got = cf.read(invite)
    need(got[0].start.astimezone(timezone.utc).hour == 11 and cf.next_time(got[1], date(2027, 1, 5)) == date(2027, 1, 11), f"saat ya da yineleme yanlış: {got}")
    need("her hafta pazartesi" in use("file_processor", {"file_path": str(invite)}, Screen()), "daveti anlatmadı")
    with patch.object(identity, "data_home", lambda: tmp), patch("actions.file_controller._get_documents", lambda: tmp):
        use("work_plan", {"action": "make", "name": "Deneme", "start": "2027-03-01", "tasks": [{"name": "Kazı", "days": 5}, {"name": "Temel", "days": 9}]})
        use("work_plan", {"action": "calendar"})
    days = [(e.title, e.start, e.end) for e in cf.read(next((tmp / "FRIDAY" / "Takvim").glob("*.ics")))]
    from memory import memory_manager as mm
    from core import deadlines as dl, yearly
    due, born = dl.PREFIX + "deneme teslimi", yearly.PREFIX + "deneme günü"
    try:
        mm.remember(due, "2027-05-20", "notes")
        mm.remember(born, "03-14", "notes")
        with patch("actions.file_controller._get_documents", lambda: tmp / "b"):
            for tool, more in (("deadlines", {}), ("special_days", {}), ("calendar_days", {"year": 2027, "land": "tr"})):
                need("takvim dosyasına yazıldı" in use(tool, {"action": "calendar", **more}), f"{tool} takvim dosyası vermedi")
        made = [e for p in (tmp / "b").rglob("*.ics") for e in cf.read(p)]
    finally:
        mm.forget(due, "notes")
        mm.forget(born, "notes")
    need(any(e.title == "Teslim: deneme teslimi" and e.start == date(2027, 5, 20) for e in made) and any(e.title == "deneme günü" and e.repeat == "FREQ=YEARLY" for e in made)
         and any(e.title == "Kurban Bayramı" and e.end == date(2027, 5, 19) for e in made), f"teslim, önemli gün ya da tatil eksik: {[(e.title, e.start) for e in made][:12]}")
    need(days == [("Kazı", date(2027, 3, 1), date(2027, 3, 5)), ("Temel", date(2027, 3, 6), date(2027, 3, 19))], f"takvim dosyası yanlış: {days}")
    return True, "davetin saatini ve yinelemesini doğru okudu; iş programını, teslimi, önemli günü ve tatilleri takvim dosyası yaptı, geri okuyunca günler aynı"


@trial("parcel_map", "sahte model")
def _parcel(tmp):
    from core import dxf_read, geo_parcel as gp, parcel
    from plugins import architect
    ring = [[32.85, 39.92], [32.850281, 39.92], [32.850281, 39.920234], [32.85, 39.92027], [32.85, 39.92]]
    path = tmp / "parsel.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {"Ada": "112", "ParselNo": "7", "Alan": "672,00"}}]}), encoding="utf-8")
    said = use("file_processor", {"file_path": str(path)}, Screen())
    need("Ada 112 Parsel 7: 672,19 m²" in said and "24,02 m (güney)" in said, f"parsel yanlış ölçüldü: {said[:300]}")
    use("file_processor", {"file_path": str(path), "action": "convert"}, Screen())
    need(abs(dxf_read.area(dxf_read.parcel(dxf_read.load(tmp / "parsel_parsel.dxf"))) - gp.area(gp.read(path)[0])) < 0.05, "DXF'teki parsel haritadakiyle aynı değil")
    plan = {"site": {"boundary": [[-10, -10], [10, -10], [10, 10], [-10, 10]]}}
    parcel.apply(plan, architect.material_parts(path)[0][0])
    need(len(plan["site"]["boundary"]) == 4 and plan["site"]["boundary"][0] == [-12.012, -14.989], f"tasarıma gerçek köşeler gitmedi: {plan}")
    house = {k: v for k, v in json.loads(json.dumps(architect.SAMPLE)).items() if k != "site"}
    scr = Screen()
    with patch.object(architect, "ROOT", tmp / "mimari"), patch("core.gemini.as_json", return_value={"read": "parsel ve iki katlı ev", "plan": house}):
        use("architect", {"action": "brief", "path": str(path), "request": "bu arsaya iki katlı ev"}, scr)
        need(_until(lambda: any(t.startswith("[ARCHITECT_") for t in scr.said), 60) and scr.said[-1].startswith("[ARCHITECT_DONE]"), f"arsadan proje çıkmadı: {scr.said}")
        made = json.loads(next((tmp / "mimari").glob("*/plan.json")).read_text(encoding="utf-8"))
        need(made["site"]["boundary"][0] == [-12.012, -14.989] and list((tmp / "mimari").glob("*/01_Referanslar/parsel.geojson")), f"proje haritadaki parsele oturmadı: {made.get('site')}")
    return True, "haritadaki derecelerden 672 m² ve kenarlar metre olarak çıktı; AutoCAD için DXF oldu, tasarıma gerçek köşeleriyle girdi"


@trial("book_file")
def _book(tmp):
    from core import library
    path = tmp / "kitap.epub"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="a.opf"/></rootfiles></container>')
        z.writestr("a.opf", '<package><metadata><title>Mekân Üzerine</title></metadata><manifest><item id="b" href="b.xhtml" media-type="application/xhtml+xml"/><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest>'
                            '<spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
        z.writestr("a.xhtml", "<html><body><h1>Işık</h1><p>Gölge ışığın ölçüsüdür.</p></body></html>")
        z.writestr("b.xhtml", "<html><body><h1>Malzeme</h1><p>Taş ağırdır.</p></body></html>")
    said = use("file_processor", {"file_path": str(path), "action": "info"}, Screen())
    need("Mekân Üzerine" in said and said.index("Işık") < said.index("Malzeme"), f"bölümler yanlış: {said}")
    need("Gölge ışığın" in dict(library.read(path))["Işık"], "belgelerde aranamıyor")
    return True, "bölümleri okuma sırasıyla buldu, içinde arayabiliyor"


@trial("known_files")
def _known(tmp):
    from PIL import Image
    skp, junk = tmp / "villa.skp", tmp / "bilinmeyen.qqq"
    Image.new("RGB", (128, 128), "green").save(tmp / "a.png")
    skp.write_bytes(b"\xff\xfe\xff\x0e" + "SketchUp Model".encode("utf-16-le") + b"\xff\xfe\xff\x0a" + "{22.0.354}".encode("utf-16-le") + bytes(80) + (tmp / "a.png").read_bytes())
    junk.write_bytes(struct.pack("<500I", *range(500)))

    def model(*_a, **_k):
        raise AssertionError("modele soruldu")
    with patch("core.gemini.call", model):
        said = use("file_processor", {"file_path": str(skp), "action": "preview"}, Screen())
        need("SketchUp 2022" in said and (tmp / "villa_onizleme.png").is_file(), f"SketchUp dosyasını tanımadı: {said}")
        need("not text" in use("file_processor", {"file_path": str(junk)}, Screen()), "okuyamadığı dosyaya bir şey uydurdu")
    return True, "SketchUp dosyasının sürümünü ve küçük resmini buldu; tanımadığı dosyada uydurmadı"
