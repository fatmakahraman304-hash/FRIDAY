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
