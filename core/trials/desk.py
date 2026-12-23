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
    (work / "not.txt").write_text("a" * 5000)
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
        fb.round_()
        need(not fb.due() and len(fb.due(time.time() + 86400)) == 1, "günde birden çok yedekliyor ya da ertesi gün atlıyor")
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
