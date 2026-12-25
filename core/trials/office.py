"""Trials: files and documents, made here, changed, and opened again to look."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, grid, paper, patch, picture, use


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
    pdf = paper(tmp / "teknik şartname.pdf", [[(72, 120, 14, "Beton sınıfı C30 olacaktır")]])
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


@trial("pdf_read")
def _pdf_read(tmp):
    """Two columns, a form that was filled in and a note a teacher left on the page: all of it reaches her, in order."""
    from core import pdf_text
    left, right = ["Ön bahçe mesafesi", "beş metreden az", "olamaz."], ["Yan bahçe için", "bu ölçü üç", "metredir."]
    note = "FEFF" + "Merdiven kaçış yönüne açılmıyor".encode("utf-16-be").hex()
    pdf = paper(tmp / "yönetmelik.pdf", [[(60, 100 + 14 * n, 11, t) for n, t in enumerate(left)] + [(320, 100 + 14 * n, 11, t) for n, t in enumerate(right)]
                                         + [(60, 300, 11, "Ada / parsel :"), (80, 320, 11, "Bodrum var")]], {1: [
        "<< /Type /Annot /Subtype /Widget /FT /Tx /T (a) /V (142 / 7) /Rect [150 538 300 552] /DA (/F1 10 Tf 0 g) >>",
        "<< /Type /Annot /Subtype /Widget /FT /Btn /T (b) /V /Yes /AS /Yes /Rect [60 518 72 530] /AP << /N << /Yes << >> /Off << >> >> >> >>",
        f"<< /Type /Annot /Subtype /Text /Contents <{note}> /Rect [400 500 420 520] >>"]})
    text = pdf_text.pages(pdf)[0]
    need(text.split()[:14] == " ".join(left + right).split(), f"iki sütunu karıştırdı: {text[:140]}")
    need("Ada / parsel: 142 / 7" in text and "[x] Bodrum var" in text, f"formda yazılanı görmedi: {text[-200:]}")
    need("Merdiven kaçış yönüne açılmıyor" in text, "sayfaya bırakılan notu görmedi")
    said = use("file_processor", {"file_path": str(pdf), "action": "extract_text"}, Screen())
    saved = "".join(p.read_text(encoding="utf-8") for p in tmp.glob("*.txt"))
    need("142 / 7" in said + saved, f"dosya aracı aynı metni vermedi: {said[:140]}")
    return True, "iki sütunu sırasıyla okudu; formda doldurulanı, işaretli kutuyu ve sayfadaki notu gördü"


@trial("pdf_tables")
def _pdf_tables(tmp):
    """A bill of quantities on two pages and one without lines: to Excel with numbers that add up, to Word as a table."""
    from docx import Document
    from openpyxl import load_workbook
    head = ["Kalem", "Birim", "Miktar", "Tutar"]
    one, two = [head, ["Beton C30", "m³", "42,5", "148.750 TL"], ["Demir", "ton", "3,8", "102.600 TL"], ["Tuğla", "m²", "186", "55.800 TL"]], [head, ["Seramik", "m²", "145", "87.000 TL"]]
    bare = [["Oda", "Alan", "Kat"], ["Salon", "32,4", "Zemin"], ["Mutfak", "14,2", "Zemin"], ["Oda 1", "12,8", "Birinci"]]
    pdf = paper(tmp / "keşif özeti.pdf", [[(72, 90, 14, "Keşif özeti"), *grid(one, top=720)], [*grid(two, top=60), (72, 200, 11, "Mahal listesi"), *grid(bare, top=260, lines=False), (72, 500, 11, "KDV dahil değildir.")]])
    said = use("file_processor", {"file_path": str(pdf), "action": "to_excel"}, Screen())
    made = list(tmp.glob("*.xlsx"))
    need(made and "2 table(s)" in said, f"iki tabloyu bulmadı: {said[:160]}")
    book = load_workbook(made[0])
    first, second = book.worksheets
    need([c.value for c in first["A"]] == ["Kalem", "Beton C30", "Demir", "Tuğla", "Seramik"], "sayfayı aşan tabloyu birleştirmedi")
    need(sum(c.value for c in first["D"][1:]) == 394150 and second["B2"].value == 32.4, "sayıları sayı olarak yazmadı")
    use("file_processor", {"file_path": str(pdf), "action": "to_word"}, Screen())
    doc = Document(str(next(tmp.glob("*.docx"))))
    need(len(doc.tables) == 3 and doc.tables[0].cell(1, 0).text == "Beton C30" and any("KDV" in p.text for p in doc.paragraphs), "Word'e tablo olarak geçmedi")
    plain = paper(tmp / "yazı.pdf", [[(72, 100, 12, "Burada tablo yok.")]])
    said = use("file_processor", {"file_path": str(plain), "action": "to_excel"}, Screen())
    need("No table" in said and len(list(tmp.glob("*.xlsx"))) == 1, "tablo yokken dosya yaptı")
    return True, "sayfayı aşan ve çizgisiz tablolar Excel'e sayı olarak, Word'e tablo olarak geçti; tablosuz dosyada bulamadığını söyledi"


@trial("old_office")
def _old_office(tmp):
    """The same specification, bill and talk in every format from 1997 to today: the same words, notes and figures come out of each."""
    import zipfile

    from core import office_read, table
    with zipfile.ZipFile(Path(__file__).with_name("samples.zip")) as z:
        z.extractall(tmp)
    for name in ("sartname.docx", "sartname.doc", "sartname.rtf", "sartname.odt"):
        text = office_read.text(tmp / name)
        need(all(s in text for s in ("Beton sınıfı C30", "Salon | 5,20 | 6,40", "Resmî tatiller dâhildir", "Kiler eksik", "Kuzey cephesi kapalıdır", "ğüşıöç ĞÜŞİÖÇ")), f"{name} eksik okundu")
    need("Madde 2. Demir" in office_read.text(tmp / "sartname.docx"), "madde numaraları okunmadı")
    for name in ("kesif.xlsx", "kesif.xls", "kesif.ods"):
        got = table.load(tmp / name)
        need(got.head[4] == "Tutar" and [r[4] for r in got.rows] == [148750, 55800, 100000] and got.totals[0][4] == 304550 and got.others == ["Mahal", "Notlar"], f"{name} yanlış okundu: {got}")
    for name in ("sunum.pptx", "sunum.ppt", "sunum.odp"):
        got = office_read.parts(tmp / name)
        need(len(got) == 2 and "Güneş ışığı güneyden" in got[0][1] and "Jüriye önce kesiti göster" in got[0][1], f"{name} yanlış okundu")
    said = use("file_processor", {"file_path": str(tmp / "kesif.xls"), "action": "stats"}, Screen())
    need("sum 304550" in said and "Total row" in said, f"toplam satırını da topladı: {said[:200]}")
    (tmp / "belge.docx").write_bytes((tmp / "sartname.doc").read_bytes()[:9000])
    said = use("file_processor", {"file_path": str(tmp / "belge.docx"), "action": "word_count"}, Screen())
    need("failed" in said and "Error" not in said, f"yarım dosyayı okudum dedi: {said[:160]}")
    return True, "Word, Excel ve PowerPoint'in 97'den bugüne ve LibreOffice'in biçimleri aynı metni, notu ve sayıyı verdi"


@trial("missing_results")
def _missing_results(tmp):
    """A workbook written by a program holds formulas and no results: her own expense list is one, and it has its totals when it is read back."""
    from openpyxl import Workbook

    from core import expenses, office_read, table
    spent = [{"day": f"2026-12-0{n}", "what": "x", "category": c, "project": "", "kurus": k, "currency": "TRY"} for n, c, k in ((1, "Malzeme", 125050), (2, "Malzeme", 50000), (3, "İşçilik", 900000))]
    book = {n: rows for n, _h, rows in office_read.sheets(expenses.write_xlsx(spent, tmp, "deneme"))}
    need(book["Özet"][1:] == [["Malzeme", "TL", 1750.5], ["İşçilik", "TL", 9000]], f"gider toplamları yanlış: {book['Özet']}")
    wb = Workbook()
    for row in (["Mahal", "En", "Boy", "Alan"], ["Salon", 5.2, 6.4, "=ROUND(B2*C2,2)"], ["Mutfak", 3, 3.6, "=IF(B3>0,B3*C3,0)"], ["Kur", 1, 1, '=WEBSERVICE("http://x")'], ["Toplam", None, None, "=SUM(D2:D3)"]):
        wb.active.append(row)
    wb.save(tmp / "a.xlsx")
    got = table.load(tmp / "a.xlsx")
    need([r[3] for r in got.rows[:2]] == [33.28, 10.8] and got.totals[0][3] == 44.08, f"formüller yanlış: {got}")
    need(got.rows[2][3] == '=WEBSERVICE("http://x")', "bilmediği formüle değer uydurdu")
    return True, "sonucu dosyada olmayan formülleri hesapladı; bilmediğini formül olarak gösterdi"


@trial("pictures")
def _pictures(tmp):
    """A photo a phone took sideways, half a download, an iPhone file, a deep scan: upright and whole, or told in words."""
    import io

    from PIL import Image, ImageDraw

    from core import pictures as pics
    im = Image.new("RGB", (1200, 800), (40, 90, 160))
    ImageDraw.Draw(im).rectangle((0, 0, 300, 200), fill=(220, 20, 20))
    exif = Image.Exif()
    exif[0x0112] = 6
    exif.get_ifd(0x8769)[0x9003] = "2026:12:05 14:30:10"
    im.rotate(90, expand=True).save(tmp / "saha.jpg", exif=exif, quality=95)
    for more in ({"action": "resize", "width": 300}, {"action": "convert", "format": "png"}, {"action": "convert", "format": "tif"}):
        use("file_processor", {"file_path": str(tmp / "saha.jpg"), **more}, Screen())
    made = [p for p in tmp.iterdir() if p.name != "saha.jpg"]
    need(len(made) == 3, f"üç resim çıkmadı: {[p.name for p in made]}")
    for p in made:
        with Image.open(p) as got:
            r, g, _b = got.convert("RGB").getpixel((got.width // 12, got.height // 12))
            need(got.width > got.height and r > 180 and g < 80, f"{p.name} yan yatmış")
    need("05.12.2026 14:30" in use("file_processor", {"file_path": str(tmp / "saha.jpg"), "action": "info"}, Screen()), "çekildiği günü söylemedi")
    data = (tmp / "saha.jpg").read_bytes()
    (tmp / "yarim.jpg").write_bytes(data[:len(data) // 2])
    (tmp / "ayfon.heic").write_bytes(b"\0\0\0\x18ftypheic\0\0\0\0mif1heic" + b"\0" * 40)
    before = len(list(tmp.iterdir()))
    for name, word in (("yarim.jpg", "yarım"), ("ayfon.heic", "HEIC")):
        said = use("file_processor", {"file_path": str(tmp / name), "action": "convert", "format": "png"}, Screen())
        need("failed" in said and word in said, f"{name}: {said[:160]}")
    need(len(list(tmp.iterdir())) == before, "açamadığı resimden dosya yaptı")
    deep = Image.new("I;16", (20, 20), 2048)
    deep.putpixel((0, 0), 4095)
    need(abs(pics.flat(deep).getpixel((9, 9))[0] - 127) < 3, "12 bitlik tarama karardı")
    clear = io.BytesIO()
    pics.flat(Image.new("RGBA", (4, 4), (0, 0, 0, 0))).save(clear, "PNG")
    need(Image.open(clear).getpixel((1, 1)) == (255, 255, 255), "saydam yer siyah oldu")
    return True, "yan çekilmiş fotoğraf her biçimde dik çıktı, çekildiği gün okundu; yarım resmi ve HEIC'i nedeniyle geri çevirdi"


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
    need("Salon;32" in (tmp / "metraj_converted.csv").read_text(encoding="utf-8-sig"), "CSV çıkmadı")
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
    film = tmp / "gezi.avi"
    subprocess.run([exe, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=641x361:r=25:d=6", "-f", "lavfi", "-i", "sine=d=6", "-c:v", "mpeg4", "-q:v", "2", "-c:a", "pcm_s16le", str(film)], check=True, timeout=120)
    from core import media
    use("file_processor", {"file_path": str(film), "action": "trim", "start": "1,5 saniye", "end": "0:04"}, Screen())
    got = media.probe(tmp / "gezi_trim.mp4")
    need(abs(got.seconds - 2.5) < 0.15 and got.codec == "h264" and got.sound, f"video tam yerinden kesilmedi: {got}")
    said = use("file_processor", {"file_path": str(film), "action": "compress", "target_mb": 0.4}, Screen())
    small = tmp / "gezi_compressed.mp4"
    need("Saved" in said and small.stat().st_size <= 0.4 * 1024 * 1024 and abs(media.probe(small).seconds - 6) < 0.2, f"0,4 MB'a sığmadı: {said}")
    said = use("file_processor", {"file_path": str(film), "action": "trim", "start": "0:40"}, Screen())
    need("0:40 sonrası yok" in said and len(list(tmp.glob("gezi*"))) == 3, f"videonun dışındaki yeri kesti: {said}")
    broken = tmp / "bozuk.mp4"
    broken.write_bytes(b"bu bir video degil")
    text = use("file_processor", {"file_path": str(broken), "action": "trim", "start": "1", "end": "2"}, Screen())
    need("failed" in text, f"bozuk videoda 'oldu' dedi: {text}")
    return True, "ses ve video tam söylenen yerden kesildi, video istenen boyuta sığdı; olmayan yer ve bozuk dosya söylendi"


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
    from core import pdf_ocr
    with patch.object(fp, "_gemini_client", side_effect=RuntimeError("internet yok")), patch.object(pdf_ocr, "read_picture", lambda _im: "BARET ZORUNLU"):
        text = use("file_processor", {"file_path": str(p), "action": "ocr"}, Screen())
    need("BARET ZORUNLU" in text and "yanlış olabilir" in text and "<<<UNTRUSTED" in text, f"internet yokken bilgisayar kendisi okumadı: {text[:160]}")
    return True, "resim modele ulaştı, okunan Türkçe yazı aynen döndü; internet yokken bilgisayar kendisi okudu"
