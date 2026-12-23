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
