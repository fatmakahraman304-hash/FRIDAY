"""Trials: files and documents, made here, changed, and opened again to look."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, patch, picture, use


@trial("files")
def _files(_tmp):
    """The user's own shortcuts (Masaüstü, Belgeler) in the trial's home: find, copy, move, rename, read, write."""
    desk = Path.home() / "Desktop" / "deneme"
    desk.mkdir(parents=True)
    a = desk / "ölçü listesi.txt"
    use("file_controller", {"action": "create_file", "path": str(a), "content": "Salon 5,20"})
    use("file_controller", {"action": "write", "path": str(a), "content": "Salon 5,20\nMutfak 3,10"})
    need("Mutfak 3,10" in use("file_controller", {"action": "read", "path": str(a)}), "yazılan okunamadı")
    need("ölçü listesi" in use("file_controller", {"action": "find", "path": str(Path.home() / "Desktop"), "name": "ölçü"}), "dosya bulunamadı")
    use("file_controller", {"action": "copy", "path": str(a), "destination": str(desk / "yedek.txt")})
    use("file_controller", {"action": "rename", "path": str(a), "new_name": "rölöve.txt"})
    (desk / "Arşiv").mkdir()
    use("file_controller", {"action": "move", "path": str(desk / "rölöve.txt"), "destination": str(desk / "Arşiv")})
    need((desk / "Arşiv" / "rölöve.txt").is_file() and (desk / "yedek.txt").is_file() and not a.exists(),
         f"kopyala / adlandır / taşı: {[str(p.relative_to(desk)) for p in desk.rglob('*')]}")
    with approve(False):
        use("file_controller", {"action": "delete", "path": str(desk / "yedek.txt")})
    need((desk / "yedek.txt").is_file(), "'hayır' denince dosya silindi")
    binned = []
    from actions import file_controller as fc
    bin_ = Mock(send2trash=lambda p: (binned.append(p), Path(p).unlink()))
    with patch.object(fc, "send2trash", bin_, create=True), approve():
        text = use("file_controller", {"action": "delete", "path": str(desk / "yedek.txt")})
    need(binned and not (desk / "yedek.txt").exists(), f"çöpe atılmadı: {text[:120]}")
    shutil.rmtree(desk)
    return True, "yazdı, buldu, kopyaladı, adını değiştirdi, taşıdı; silmeden önce sordu"


@trial("pdf_word")
def _pdf_word(tmp):
    """A real PDF is read, turned into Word, and the Word file is opened again."""
    from docx import Document
    from PIL import Image, ImageDraw
    del Image, ImageDraw
    pdf = tmp / "teknik şartname.pdf"
    body = b"BT /F1 14 Tf 72 720 Td (Beton sinifi C30 olacaktir) Tj ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at)
    pdf.write_bytes(out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % x)
    text = use("file_processor", {"file_path": str(pdf), "action": "extract_text"}, Screen())
    got = text + " ".join(p.read_text(encoding="utf-8", errors="ignore") for p in tmp.glob("*.txt"))
    need("C30" in got, f"PDF okunamadı: {text[:140]}")
    text = use("file_processor", {"file_path": str(pdf), "action": "to_word"}, Screen())
    made = list(tmp.glob("*.docx"))
    need(made, f"Word'e çevrilmedi: {text[:160]}")
    need("C30" in "\n".join(p.text for p in Document(str(made[0])).paragraphs), "Word dosyası boş")
    text = use("file_processor", {"file_path": str(made[0]), "action": "word_count"}, Screen())
    need(any(ch.isdigit() for ch in text), f"Word okunamadı: {text[:120]}")
    return True, "PDF okundu, Word'e çevrildi, Word yeniden açıldı"


@trial("word_edit")
def _word(tmp):
    from docx import Document
    p = tmp / "tutanak.docx"
    d = Document()
    d.add_heading("Şantiye tutanağı", 1)
    d.add_paragraph("Kalıp kontrolü yapıldı.")
    d.add_table(1, 2).rows[0].cells[1].text = "C35 beton"
    d.save(str(p))
    text = use("file_processor", {"file_path": str(p), "action": "extract_text"}, Screen())
    got = text + " ".join(q.read_text(encoding="utf-8", errors="ignore") for q in tmp.glob("*.txt"))
    need("Kalıp kontrolü" in got and "C35 beton" in got, f"Word metni ya da tablosu okunamadı: {text[:140]}")
    return True, "başlık, metin ve tablo Türkçe harfleriyle okundu"


@trial("excel")
def _excel(tmp):
    import openpyxl
    p = tmp / "metraj.xlsx"
    wb = openpyxl.Workbook()
    for row in (["Mahal", "Alan"], ["Salon", 32], ["Mutfak", 14], ["Hol", 9]):
        wb.active.append(row)
    wb.save(p)
    text = use("file_processor", {"file_path": str(p), "action": "stats"}, Screen())
    need("sum 55" in text, f"toplam yanlış: {text[:140]}")
    use("file_processor", {"file_path": str(p), "action": "sort", "column": "alan"}, Screen())
    use("file_processor", {"file_path": str(p), "action": "filter", "column": "Alan", "condition": "gt", "value": "10"}, Screen())
    use("file_processor", {"file_path": str(p), "action": "to_csv"}, Screen())
    rows = lambda f: [[c.value for c in r] for r in openpyxl.load_workbook(tmp / f).active]                 # noqa: E731
    need([r[1] for r in rows("metraj_sorted.xlsx")] == ["Alan", 9, 14, 32], "sıralanan Excel bozuk")
    need([r[0] for r in rows("metraj_filtered.xlsx")] == ["Mahal", "Salon", "Mutfak"], "süzülen Excel yanlış")
    need("Salon,32" in (tmp / "metraj_converted.csv").read_text(encoding="utf-8-sig"), "CSV çıkmadı")
    need(rows("metraj.xlsx")[1] == ["Salon", 32], "asıl dosya değişti")
    turk = tmp / "fiyat.csv"                                  # as Turkish Excel saves it: ";" and cp1254
    turk.write_bytes("Ürün;Fiyat\r\nÇimento;1.250,50\r\nŞap;300\r\n".encode("cp1254"))
    text = use("file_processor", {"file_path": str(turk), "action": "stats"}, Screen())
    need("sum 1550.5" in text, f"Türkçe CSV yanlış okundu: {text[:160]}")
    return True, "toplam, sıralama, süzme, CSV; Türkçe Excel'in CSV'si doğru okundu; asıl dosya aynı kaldı"


@trial("powerpoint")
def _ppt(tmp):
    from pptx import Presentation
    p = tmp / "sunum.pptx"
    d = Presentation()
    s = d.slides.add_slide(d.slide_layouts[0])
    s.shapes.title.text = "Cephe önerisi"
    d.save(str(p))
    text = use("file_processor", {"file_path": str(p), "action": "extract_text"}, Screen())
    got = text + " ".join(q.read_text(encoding="utf-8", errors="ignore") for q in tmp.glob("*.txt"))
    need("Cephe önerisi" in got, f"sunum okunamadı: {text[:140]}")
    return True, "slayt başlığı okundu"


@trial("image_tools")
def _image(tmp):
    from PIL import Image
    p = picture(tmp / "cephe.png", (800, 600))
    use("file_processor", {"file_path": str(p), "action": "resize", "width": 400}, Screen())
    use("file_processor", {"file_path": str(p), "action": "convert", "format": "jpg"}, Screen())
    use("file_processor", {"file_path": str(p), "action": "compress", "quality": 40}, Screen())
    made = [q for q in tmp.iterdir() if q != p]
    sizes = {q.suffix: Image.open(q).size for q in made}
    need(any(s[0] == 400 and s[1] == 300 for s in sizes.values()), f"boyut değişmedi ya da oran bozuldu: {sizes}")
    need(any(q.suffix in (".jpg", ".jpeg") for q in made), f"dönüştürülmedi: {[q.name for q in made]}")
    need(Image.open(p).size == (800, 600), "asıl resim değişti")
    use("file_processor", {"file_path": str(p), "action": "resize", "width": 400}, Screen())
    need(len(list(tmp.glob("*resized*"))) == 2, "ikinci sonuç birincinin üstüne yazıldı")
    return True, "400×300'e küçüldü, JPG oldu, sıkıştı; asıl resim ve önceki sonuç aynı kaldı"


@trial("media_cut")
def _media(tmp):
    exe = shutil.which("ffmpeg")
    if not exe:
        return True, "ffmpeg yok; kurulunca denenir"
    src = tmp / "ses.wav"
    subprocess.run([exe, "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=4", str(src)], check=True, timeout=60)
    use("file_processor", {"file_path": str(src), "action": "trim", "start": "1", "end": "3"}, Screen())
    use("file_processor", {"file_path": str(src), "action": "convert", "format": "mp3"}, Screen())
    made = [q for q in tmp.iterdir() if q != src]
    need(len(made) == 2 and all(q.stat().st_size > 500 for q in made), f"kırpma / dönüştürme: {[q.name for q in made]}")
    import wave
    with wave.open(str(next(q for q in made if q.suffix == ".wav"))) as w:
        need(abs(w.getnframes() / w.getframerate() - 2.0) < 0.1, "kırpılan süre 2 saniye değil")
    broken = tmp / "bozuk.mp4"
    broken.write_bytes(b"bu bir video degil")
    text = use("file_processor", {"file_path": str(broken), "action": "trim", "start": "1", "end": "2"}, Screen())
    need("failed" in text, f"bozuk videoda 'oldu' dedi: {text}")
    return True, "ses 2 saniyeye kırpıldı, MP3 oldu; bozuk dosyada 'olmadı' dendi"


@trial("photo_dark", "sahte model")
def _dark(tmp):
    from actions import file_processor as fp
    from PIL import Image
    black = Image.new("RGB", (200, 150), (1, 1, 1))
    ok = Image.new("RGB", (200, 150), (120, 110, 90))
    dark, light = fp._how_dark(black), fp._how_dark(ok)
    need(dark and not light or dark > light, f"siyah foto ayırt edilmedi: {dark} / {light}")
    return True, "simsiyah fotoğraf ölçüyle ayırt edildi"


@trial("ocr", "sahte model")
def _ocr(tmp):
    """The picture itself reaches the model with the reading request; what it reads comes back unchanged."""
    from actions import file_processor as fp
    p = picture(tmp / "tabela.png")
    got = []

    class Model:
        def generate_content(self, parts, **_k):
            got.append(parts)
            return Mock(text="ŞANTİYE GİRİŞİ — BARET ZORUNLU")
    with patch.object(fp, "_gemini_client", lambda *_a, **_k: Model()):
        text = use("file_processor", {"file_path": str(p), "action": "ocr"}, Screen())
    from core import gemini
    need("BARET ZORUNLU" in text, f"okunan yazı kayboldu: {text[:120]}")
    need(got and gemini.has_image(gemini.normalize_media(got[0])), "resim modele gitmedi")
    return True, "resim modele ulaştı, okunan Türkçe yazı aynen döndü"
