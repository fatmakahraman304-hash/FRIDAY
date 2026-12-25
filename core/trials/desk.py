"""Trials of the desk tools: PDFs, slides, backups, tidying, studying, sources, the computer's own safety, habits."""
from __future__ import annotations

from core.trials import need
from core.trials._kit import approve, patch, picture, use
from core.trials.deep import trial


@trial("pdf_tools")
def _pdf_tools(tmp):
    """Pictures and a PDF become one, pages come out and turn, a heavy file goes under a limit; the originals stay byte for byte."""
    from PIL import Image
    from pypdf import PdfReader

    from core import pdf_tools as pt
    pics = [picture(tmp / f"foto {i}.jpg", (600 + i, 400)) for i in (10, 2, 1)]
    with patch("plugins.file_to_device.roots", lambda: [tmp]), patch("plugins.my_documents._folder", lambda _t: tmp), patch("actions.file_controller._SAFE_ROOTS", [tmp]):
        said = use("pdf_tools", {"action": "merge", "folder": "x", "name": "teslim"})
        out = tmp / "teslim.pdf"
        need(out.is_file() and len(PdfReader(out).pages) == 3 and "foto 1.jpg, foto 2.jpg, foto 10.jpg" in said, f"klasörü sırasıyla birleştirmedi: {said}")
        original = out.read_bytes()
        use("pdf_tools", {"action": "extract", "file": "teslim.pdf", "pages": "son, 1"})
        need(len(PdfReader(tmp / "teslim sson,1.pdf").pages) == 2, "sayfaları ayırmadı")
        use("pdf_tools", {"action": "rotate", "file": "teslim.pdf", "pages": "2"})
        turned = PdfReader(tmp / "teslim döndürülmüş.pdf")
        need([p.rotation for p in turned.pages] == [0, 90, 0], "yanlış sayfayı döndürdü")
        need("yok" in use("pdf_tools", {"action": "drop", "file": "teslim.pdf", "pages": "9"}), "olmayan sayfayı çıkardığını söyledi")
        noise = Image.effect_noise((2600, 2000), 90).convert("RGB")
        noise.save(tmp / "agir.pdf", quality=98)
        heavy = (tmp / "agir.pdf").stat().st_size
        said = use("pdf_tools", {"action": "compress", "file": "agir.pdf", "target_mb": heavy / 3e6})
        small = tmp / "agir küçük.pdf"
        need(small.is_file() and small.stat().st_size <= heavy / 3 and "inmedi" not in said, f"sınırın altına indirmedi: {said}")
        need("inmedi" in use("pdf_tools", {"action": "compress", "file": "agir.pdf", "target_mb": .001}), "inmediği hâlde indi dedi")
        need(out.read_bytes() == original and (tmp / "agir.pdf").stat().st_size == heavy and pics[0].is_file(), "asıl dosyayı değiştirdi")
        need(not list(tmp.glob("*.part")), "yarım dosya bıraktı")
        need(pt.pages_of("3-1", 5) == [2, 1, 0], "ters sırayı anlamadı")
    return True, "3 resmi sırayla PDF yaptı, sayfa ayırdı, döndürdü, ağır dosyayı sınırın altına indirdi; asıllar değişmedi"


@trial("presentation", "sahte model")
def _presentation(tmp):
    """The user's own points and pictures become an editable PowerPoint file; a subject alone goes to the model; nothing is stretched or lost."""
    import time

    from pptx import Presentation

    from core import gemini
    from core.trials._kit import Screen
    for name, size in (("01_kapak.jpg", (1600, 900)), ("02_guney-cephe.jpg", (1600, 900)), ("03_plan.png", (600, 1200)), ("IMG_4411.jpg", (900, 900))):
        picture(tmp / name, size)
    (tmp / "bozuk.jpg").write_bytes(b"x")
    with patch("plugins.my_documents._folder", lambda _t: tmp), patch("actions.file_controller._SAFE_ROOTS", [tmp]), patch("actions.file_controller._get_documents", lambda: tmp):
        said = use("presentation", {"title": "Yamaç Evi", "folder": "x", "slides": [{"title": "Fikir", "points": ["Eve kuzeyden girilir", "Salon manzaraya bakar"], "image": "03_plan.png", "notes": "Önce arsayı anlat."}]})
        prs = Presentation(str(tmp / "FRIDAY" / "Sunumlar" / "Yamaç Evi.pptx"))
        titles = [s.shapes.title.text if s.shapes.title is not None else "" for s in prs.slides]
        need(titles == ["Yamaç Evi", "Fikir", "Guney cephe", ""], f"slaytlar yanlış: {titles}")
        need("bozuk.jpg" in said and "4 resim" in said, f"açılamayan resmi söylemedi: {said}")
        need([p.text for p in prs.slides[1].placeholders[1].text_frame.paragraphs] == ["Eve kuzeyden girilir", "Salon manzaraya bakar"], "maddeleri değiştirdi")
        need(prs.slides[1].notes_slide.notes_text_frame.text == "Önce arsayı anlat.", "konuşmacı notu yok")
        pic = next(s for s in prs.slides[1].shapes if s.shape_type == 13)
        need(abs(pic.height / pic.width - 2) < .02, "resmi ezdi")
        need(all(0 <= s.left and s.left + s.width <= prs.slide_width + 9 and s.top + s.height <= prs.slide_height + 9 for sl in prs.slides for s in sl.shapes), "slayttan taşan kutu var")
        screen, asked = Screen(), []
        with patch.object(gemini, "as_json", lambda prompt, **_k: asked.append(prompt) or {"title": "Isı", "slides": [{"title": "Tanım", "points": ["Bir"]}]}):
            need("[STARTED]" in use("presentation", {"title": "Isı yalıtımı", "brief": "ders sunumu"}, player=screen), "uzun işi arka plana almadı")
            end = time.monotonic() + 20
            while not screen.said and time.monotonic() < end:
                time.sleep(.05)
        need(screen.said and "Sunum hazır: 2 slayt" in screen.said[0] and "UYDURMA" in asked[0], f"bitince haber vermedi: {screen.said}")
    return True, "4 slaytlık dosyayı yazıp geri okudu; maddeler ve not aynen, resim ezilmedi, bozuk resmi söyledi"


@trial("folder_backup")
def _folder_backup(tmp):
    """A folder is kept, changed, damaged and brought back as it was — beside the present one, which stays as it is; nothing is kept twice."""
    import time

    from core import folder_backup as fb
    work = tmp / "Villa"
    (work / "çizim").mkdir(parents=True)
    (work / "çizim" / "plan.dxf").write_text("ilk hâli", encoding="utf-8")
    (work / "not.txt").write_text("a" * 5000, encoding="utf-8")
    with patch.object(fb, "home", lambda: tmp / "Y"), patch.object(fb, "_path", lambda: tmp / "y.json"), patch("plugins.my_documents._folder", lambda _t: work), patch("actions.file_controller._SAFE_ROOTS", [tmp]):
        said = use("folder_backup", {"action": "now", "folder": "Villa"})
        need("2 dosya" in said and "aynı diskte" in said, f"yedek almadı ya da aynı diskte olduğunu söylemedi: {said}")
        need("değişmemiş" in use("folder_backup", {"action": "now", "folder": "Villa"}) and len(fb.backups(work)) == 1, "değişmeyeni ikinci kez yazdı")
        (work / "çizim" / "plan.dxf").write_text("bozulmuş", encoding="utf-8")
        (work / "not.txt").unlink()
        use("folder_backup", {"action": "restore", "folder": "Villa"})
        back = next(tmp.glob("Villa (yedek *"))
        need((back / "çizim" / "plan.dxf").read_text(encoding="utf-8") == "ilk hâli" and (back / "not.txt").is_file(), "eski hâli geri gelmedi")
        need((work / "çizim" / "plan.dxf").read_text(encoding="utf-8") == "bozulmuş", "şimdiki klasörün üstüne yazdı")
        need("1 dosya" in use("folder_backup", {"action": "restore", "folder": "Villa", "file": "plan"}), "tek dosyayı çıkarmadı")
        use("folder_backup", {"action": "daily", "folder": "Villa"})
        need("her gün" in use("folder_backup", {"action": "list"}) and len(fb.due()) == 1, "günlük yedek kurulmadı")
        def daily(at=None):                               # the way FRIDAY does it every minute: a thread of its own
            said, end = [], time.monotonic() + 10
            with patch("core.hold.on", lambda: False), patch.object(fb.time, "time", lambda: at or real()):
                began = fb.start(said.append)
                while fb._running.is_set() and time.monotonic() < end:
                    time.sleep(.02)
            return began, said
        real = time.time
        need(daily() == (True, []), "günlük yedek kendiliğinden başlamadı ya da boşuna konuştu")
        with patch.object(fb, "make", side_effect=fb.BackupError("disk takılı değil")):
            first, again = daily(real() + 86400), daily(real() + 3 * 86400)
        need(len(first[1]) == 1 and "disk takılı değil" in first[1][0] and again == (True, []), f"alınamayan yedeği söylemedi ya da aynı hatayı yineledi: {first}, {again}")
        daily()
        fb._save([dict(w, tried=real(), failed="") for w in fb.watched()])
        need(not fb.due() and len(fb.due(time.time() + 86400)) == 1, "günde birden çok yedekliyor ya da ertesi gün atlıyor")
        need("yedeklenmiyor" in use("folder_backup", {"action": "daily_off", "folder": "Villa"}) and not fb.watched() and fb.backups(work), "günlük yedek durmadı ya da eldekiler silindi")
    return True, "yedeği geri okuyup doğruladı, bozulan dosyayı eski hâliyle yanına koydu, değişmeyeni yeniden yazmadı"


@trial("file_tidy")
def _file_tidy(tmp):
    """Copies are found by what is in them, one of each stays, nothing goes without a yes; a row of names is shown, changed and changed back."""
    import os

    from core import undo
    box, sent = tmp / "Foto", []
    (box / "alt").mkdir(parents=True)
    for name, body in (("plan.jpg", b"A" * 3000), ("plan (1).jpg", b"A" * 3000), ("alt/plan kopya.jpg", b"A" * 3000), ("benzer.jpg", b"A" * 2999 + b"B")):
        (box / name).write_bytes(body)

    def trash(path):
        sent.append(os.path.basename(path))
        os.unlink(path)
    with patch("plugins.my_documents._folder", lambda _t: box), patch("actions.file_controller._SAFE_ROOTS", [tmp]), patch("send2trash.send2trash", trash):
        need("2 fazla kopya" in use("file_tidy", {"action": "find", "folder": "x"}) and not sent, "kopyaları bulmadı ya da sormadan attı")
        with approve(False):
            use("file_tidy", {"action": "clean", "folder": "x"})
        need(not sent, "'hayır' denince de attı")
        with approve() as asked:
            use("file_tidy", {"action": "clean", "folder": "x"})
        need(sorted(sent) == ["plan (1).jpg", "plan kopya.jpg"] and (box / "plan.jpg").exists() and (box / "benzer.jpg").exists() and asked, f"yanlış dosyayı attı: {sent}")
        need("henüz değiştirmedim" in use("file_tidy", {"action": "preview", "folder": "x", "pattern": "Villa {n}"}) and (box / "plan.jpg").exists(), "önizlemede değiştirdi")
        with patch.object(undo, "_on_audit", lambda: False), patch.object(undo, "_store", lambda: tmp / "u"):
            use("file_tidy", {"action": "rename", "folder": "x", "pattern": "Villa {n}"})
            need(sorted(p.name for p in box.glob("*.jpg")) == ["Villa 01.jpg", "Villa 02.jpg"], "adları değiştirmedi")
            undo.undo_last()
        need(sorted(p.name for p in box.glob("*.jpg")) == ["benzer.jpg", "plan.jpg"], "eski adlar dönmedi")
    return True, "birebir aynı 2 kopyayı buldu, onayla attı, benzeri bıraktı; adları gösterdi, değiştirdi, geri aldı"


@trial("flashcards", "sahte model")
def _flashcards(tmp):
    """Cards from a document go on the quiz board; right ones wait longer each time, wrong ones come back the same day, close ones are not called wrong."""
    import time
    from datetime import date, timedelta

    from core import flashcards as fc, gemini
    from core.trials._kit import Screen
    (tmp / "ders.txt").write_text("Isı köprüsü, ısının yalıtımsız yerden kaçtığı noktadır.", encoding="utf-8")
    asked, screen = [], Screen()
    cards = [{"q": f"Soru {i}?", "a": a} for i, a in enumerate(("Isı köprüsü", "Yoğuşma", "Buhar kesici", "Işıma"))]
    with patch.object(fc, "_path", lambda: tmp / "k.json"), patch("plugins.file_to_device.roots", lambda: [tmp]), patch.object(gemini, "as_json", lambda t, **_k: asked.append(t) or cards):
        use("flashcards", {"action": "make", "deck": "Yapı fiziği", "document": "ders.txt"}, player=screen)
        end = time.monotonic() + 10
        while not screen.said and time.monotonic() < end:
            time.sleep(.03)
        need(screen.said and "4 yeni kart" in screen.said[0] and "yalıtımsız" in asked[0], f"belgeden kart yapmadı: {screen.said}")
        use("flashcards", {"action": "review"}, player=screen)
        _name, (topic, questions, grade), _k = next(o for o in screen.other if o[0] == "show_quiz")
        need(len(questions) == 4 and all(q["answer"] in q["options"] and len(set(q["options"])) == 4 for q in questions), "şıklar yanlış")
        need([grade(questions[0], questions[0]["answer"]), grade(questions[1], next(o for o in questions[1]["options"] if o != questions[1]["answer"]))] == [True, False], "şıkkı yanlış değerlendirdi")
        by = {c["id"]: c for c in fc.load()["Yapı fiziği"]}
        need(by[questions[0]["id"]]["due"] == (date.today() + timedelta(days=1)).isoformat() and by[questions[1]["id"]]["due"] == date.today().isoformat(), "tekrar günleri yanlış")
        need("bugün 3" in use("flashcards", {"action": "list"}), "bugünün kartlarını yanlış saydı")
        need(fc.close("ısı köprüsü nedir bu", "Isı köprüsü") is None and fc.close("12 cm", "15 cm") is False, "yakın cevabı yanlış saydı ya da farklı rakamı kabul etti")
        need("yazıldı" in use("flashcards", {"action": "add", "deck": "Yapı fiziği", "question": "U değeri nedir?", "answer": "Isı geçirgenliği"}), "kart eklenmedi")
        mine = lambda: next((c for c in fc.load()["Yapı fiziği"] if c["q"] == "U değeri nedir?"), None)
        need(mine() and mine()["a"] == "Isı geçirgenliği", "eklenen kart kayıtta yok")
        use("flashcards", {"action": "mark", "question": "U değeri", "known": True})
        need(mine()["due"] == (date.today() + timedelta(days=1)).isoformat(), "'bildi' deyince kart yarına geçmedi")
        use("flashcards", {"action": "remove", "question": "U değeri nedir?"})
        need(mine() is None and len(fc.load()["Yapı fiziği"]) == 4, "kart silinmedi ya da başka kart da gitti")
    return True, "belgeden 4 kart; bilinen yarına, bilinmeyen bugüne kaldı; yakın cevaba yanlış demedi"


@trial("sources", "sahte künye servisi")
def _sources(tmp):
    """A DOI becomes an APA line with the publisher's own data; what the record lacks is said; the Word page has the italics; nothing is invented."""
    from docx import Document

    from core import open_data, sources as so
    record = {"message": {"type": "journal-article", "title": ["Occupant-centric design"], "author": [{"given": "William", "family": "O'Brien"}, {"given": "Ayşe Işıl", "family": "Çelik"}],
                          "container-title": ["Building and Environment"], "issued": {"date-parts": [[2020, 7]]}, "volume": "178", "page": "106-119", "DOI": "10.1016/j.x.2020.1"}}
    with patch.object(so, "_path", lambda: tmp / "s.json"), patch.object(open_data, "_get", lambda _u, **_k: record), patch("actions.file_controller._get_documents", lambda: tmp):
        said = use("sources", {"action": "add", "work": "Tez", "doi": "https://doi.org/10.1016/j.x.2020.1"})
        need("O'Brien, W. ve Çelik, A. I. (2020). Occupant-centric design. Building and Environment, 178, 106–119. https://doi.org/10.1016/j.x.2020.1" in said and "(O'Brien ve Çelik, 2020)" in said, f"künye yanlış: {said}")
        need("zaten var" in use("sources", {"action": "add", "work": "tez", "doi": "10.1016/j.x.2020.1"}), "aynı kaynağı iki kez yazdı")
        said = use("sources", {"action": "add", "work": "Tez", "title": "Atmospheres", "authors": ["Peter Zumthor"]})
        need("Zumthor, P. (t.y.)" in said and "yıl, yayınevi" in said, f"eksik bilgiyi söylemedi: {said}")
        need("tutmuyor" in use("sources", {"action": "add", "work": "Tez", "isbn": "9783764374953"}), "yanlış ISBN'i kabul etti")
        use("sources", {"action": "word", "work": "Tez"})
        doc = Document(str(next((tmp / "FRIDAY" / "Kaynakça").glob("*.docx"))))
        said = use("sources", {"action": "list", "work": "Tez"})
        need("2 kaynak" in said and said.index("O'Brien") < said.index("Zumthor"), f"liste eksik ya da soyadına göre sıralı değil: {said}")
        need([r.text for par in doc.paragraphs[1:] for r in par.runs if r.italic] == ["Building and Environment", "178", "Atmospheres"], "eğik yazılar yanlış")
        use("sources", {"action": "remove", "work": "Tez", "title": "Atmospheres"})
        need([s["title"] for s in so.load()["Tez"]] == ["Occupant-centric design"], "kaynak silinmedi ya da yanlışı silindi")
        with patch.object(open_data, "_get", lambda _u, **_k: {"message": {"items": [record["message"]]}}):
            said = use("sources", {"action": "find", "query": "occupant design"})
        need("Occupant-centric design" in said and "Hangisi" in said, f"adıyla aranan kaynak bulunamadı: {said}")
    return True, "DOI'den APA 7 künyesi ve metin içi gösterim; eksik yılı uydurmadı, bozuk ISBN'i kabul etmedi"


@trial("habits")
def _habits(tmp):
    """A run is counted, today not done yet does not break it, a missed day does; so many a week counts by weeks."""
    from datetime import date, timedelta

    from core import habit_log as hb
    today = date.today()
    with patch.object(hb, "_path", lambda: tmp / "h.json"):
        use("habits", {"action": "add", "name": "Eskiz"})
        for back in (1, 2, 3, 5):
            use("habits", {"action": "done", "name": "eskiz", "date": (today - timedelta(days=back)).isoformat()})
        said = use("habits", {"action": "list"})
        need("üst üste 3 gün" in said and "henüz yok" in said, f"üst üste gün yanlış: {said}")
        need("üst üste 4 gün" in use("habits", {"action": "done", "name": "Eskiz"}) and "Zaten" in use("habits", {"action": "done", "name": "Eskiz"}), "bugünü iki kez yazdı ya da saymadı")
        need("yazılamaz" in use("habits", {"action": "done", "name": "Eskiz", "date": (today + timedelta(days=1)).isoformat()}), "yarını yazdı")
        need("Silindi" in use("habits", {"action": "undo", "name": "Eskiz"}) and today.isoformat() not in hb.load()[0]["days"] and len(hb.load()[0]["days"]) == 4, "'geri al' bugünü silmedi")
        use("habits", {"action": "add", "name": "Okuma"})
        use("habits", {"action": "remove", "name": "Eskiz"})
        need([x["name"] for x in hb.load()] == ["Okuma"], "bırakılan alışkanlık duruyor ya da yanlışı silindi")
        h = {"name": "Spor", "week": 2, "days": [(hb.monday(today) - timedelta(days=d)).isoformat() for d in (7, 6, 14, 13)]}
        need(hb.run_of(h, today) == 2, "haftalık diziyi yanlış saydı")
    return True, "üst üste günleri ve haftaları doğru saydı; bugünün boş olması diziyi bozmadı"


@trial("pc_security", "sahte Windows cevabı ve sahte sızıntı listesi")
def _pc_security(tmp):
    """What is off is said, what could not be read is not called fine; a password is looked up by five signs of its hash and never shown."""
    import hashlib

    from core import pc_security as ps
    fine = {"defender": {"on": True, "age": 1}, "firewall": [{"name": "Public", "on": True}], "uac": 1, "rdp": 1, "startup": {"name": "OneDrive", "command": r"C:\Program Files\OneDrive.exe"}}
    need(ps.judge(fine)[0] == [] and len(ps.judge(fine)[1]) == 3, f"sağlam bilgisayara sorun dedi: {ps.judge(fine)}")
    need(len(ps.judge({"defender": {"on": False}, "firewall": [{"name": "Public", "on": False}], "uac": 0, "rdp": 0})[0]) == 4, "kapalı korumaları söylemedi")
    need(len(ps.judge({})[0]) == 2, "okunamayanı iyi saydı")
    need(ps.startup({"startup": [{"name": "A", "command": "a.exe"}, {"name": "Z", "command": r"C:\Users\x\AppData\Local\Temp\z.exe"}]})[0] == ("Z", True), "Temp'ten başlayanı fark etmedi")
    import os
    from types import SimpleNamespace as N

    import psutil
    lines = [N(status=psutil.CONN_LISTEN, laddr=N(ip=ip, port=port), pid=pid) for ip, port, pid in
             (("0.0.0.0", 8443, os.getpid()), ("127.0.0.1", 9000, os.getpid()), ("::1", 9001, None), ("::", 445, None), ("192.168.1.9", 5000, 2 ** 30))]
    lines.append(N(status=psutil.CONN_ESTABLISHED, laddr=N(ip="192.168.1.9", port=60000), pid=os.getpid()))
    with patch.object(psutil, "net_connections", lambda **_k: lines):            # nothing is really opened: Windows would ask about the firewall
        need(ps.listening() == [("bilinmeyen program", [5000], False), ("FRIDAY", [8443], True), ("Windows", [445], False)],
             f"ağa açık programları yanlış saydı: {ps.listening()}")
    word, asked, board = "Kediler-1453", [], {"text": "Kediler-1453"}
    mark = hashlib.sha1(word.encode(), usedforsecurity=False).hexdigest().upper()
    with patch.object(ps, "_range", lambda five: asked.append(five) or f"{mark[5:]}:1234\r\nABC:0"), patch.object(ps, "clipboard_read", lambda: board["text"]), \
            patch.object(ps, "clipboard_write_secret", lambda t: board.update(text=t)), patch.object(ps, "forget_later", lambda *_a: None):
        said = use("pc_security", {"action": "password_check"})
        need("1.234 kez" in said and word not in said and asked == [mark[:5]], "sızmış parolayı bulmadı ya da parolayı dışarı verdi")
        said = use("pc_security", {"action": "password_new"})
        need(len(board["text"]) == 20 and board["text"] not in said, "parola üretmedi ya da söyledi")
    need("Hiçbir ayarı değiştirmedim" in use("pc_security", {"action": "status"}), "durumu söylemedi")
    return True, "kapalı korumaları ve ağa açık programları buldu, okunamayana iyi demedi; paroladan yalnız 5 işaret çıktı, parola hiç söylenmedi"


@trial("air_quality", "sahte hava servisi")
def _air_quality(_tmp):
    """The figure, its word, desert dust when there is some, and the worst hour ahead; no figure where there is none."""
    from core import open_data
    js = {"current": {"time": "2026-12-23T10:00", "european_aqi": 34, "pm2_5": 11.4, "pm10": 60, "dust": 88, "uv_index": 2.4},
          "hourly": {"time": ["2026-12-23T09:00", "2026-12-23T15:00", "2026-12-23T18:00"], "european_aqi": [120, 71, None]}}
    with patch.object(open_data, "geocode", lambda _c: {"lat": 35.2, "lon": 33.4, "name": "Lefkoşa, Kıbrıs"}), patch.object(open_data, "_get", lambda _u, **_k: js):
        said = use("weather_report", {"city": "Lefkoşa", "air": True})
    need("makul" in said and "çöl tozu 88" in said and "15:00" in said and "kötü (71)" in said and "120" not in said, f"yanlış okudu: {said}")
    need("verisi yok" in open_data.air_text({}, "X"), "veri yokken rakam verdi")
    return True, "endeksi, çöl tozunu ve en kötü saati söyledi; veri yoksa uydurmadı"
