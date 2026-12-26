"""PDF araçları: 'bu üç PDF'i birleştir', 'ilk iki sayfayı ayır', 'PDF'i 10 MB altına düşür', 'fotoğrafları PDF yap', 'yan duran sayfayı döndür'."""
from __future__ import annotations

PLUGIN = {
    "name": "pdf_tools",
    "description": (
        "PDF dosyalarıyla iş, internetsiz; asıl dosya hiç değişmez, sonuç yanına yeni dosya olarak yazılır. 'şu PDF'leri birleştir', 'fotoğrafları tek PDF yap' → merge (files ya da folder); "
        "'3-5. sayfaları ayır' → extract (pages); 'son sayfayı çıkar' → drop; 'yan duran sayfayı düzelt' → rotate (degrees); "
        "'10 MB altına düşür', 'Moodle kabul etmiyor, küçült' → compress (target_mb); 'sayfa numarası koy' → number (place, first, skip = numarasız kapak sayısı); "
        "'üstüne TASLAK yaz' → watermark (text); 'kaşemi / imzamı bas' → stamp (picture = kaşenin resmi, place, pages; boş: son sayfa, sağ alt); 'parola koy' → lock, 'parolasını kaldır' → unlock (password); "
        "'sayfaları resim yap' → pictures; 'her sayfayı ayrı dosya yap' → split (each). PDF okumak, özetlemek ya da Word yapmak için file_processor."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "merge | extract | drop | rotate | compress | number | watermark | stamp | lock | unlock | pictures | split"},
        "file": {"type": "STRING", "description": "Tek dosyalık işlerde dosyanın adı ya da yolu"},
        "files": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "merge: dosya adları, istenen sırayla"},
        "folder": {"type": "STRING", "description": "merge: bu klasördeki bütün PDF ve resimler, ad sırasıyla"},
        "pages": {"type": "STRING", "description": "Sayfalar: 1-3, 7, son"},
        "degrees": {"type": "NUMBER", "description": "rotate: saat yönünde 90 (varsayılan), 180 ya da 270"},
        "target_mb": {"type": "NUMBER", "description": "compress: bu kadar megabaytın altına"},
        "text": {"type": "STRING", "description": "watermark: çapraz yazılacak yazı"},
        "picture": {"type": "STRING", "description": "stamp: kaşe ya da imza resminin adı"},
        "place": {"type": "STRING", "description": "number / stamp: alt orta | alt sağ | alt sol | üst sağ | üst sol | orta"},
        "first": {"type": "INTEGER", "description": "number: ilk numara (varsayılan 1)"},
        "skip": {"type": "INTEGER", "description": "number: baştan kaç sayfa numarasız"},
        "each": {"type": "INTEGER", "description": "split: kaçar sayfa (varsayılan 1)"},
        "width_cm": {"type": "NUMBER", "description": "stamp: kaşenin eni, cm (varsayılan 4)"},
        "password": {"type": "STRING", "description": "lock / unlock: kullanıcının söylediği parola"},
        "name": {"type": "STRING", "description": "merge: yeni dosyanın adı"},
    }, "required": ["action"]},
}


def _natural(path):
    import re
    return [(0, int(t), "") if t.isdecimal() else (1, 0, t.casefold()) for t in re.split(r"(\d+)", path.name) if t]


def folder_named(name: str):
    """A folder the user named, inside their own home; None when there is none."""
    from actions.file_controller import _is_safe_path
    from plugins.my_documents import _folder
    name = str(name or "").strip().replace("\x00", "")[:400]
    if not name:
        return None
    try:
        folder = _folder(name).resolve()
        return folder if folder.is_dir() and _is_safe_path(folder) else None
    except (OSError, ValueError, RuntimeError):
        return None


def _mark(action: str, src, text, find, p: dict):
    """The marks, the password, the pages apart (core/pdf_marks.py)."""
    from core import pdf_marks as pm
    from core.pdf_tools import PdfError

    def whole(key, usual, low, high):
        try:
            n = int(float(p.get(key) if p.get(key) not in (None, "") else usual))
        except (TypeError, ValueError, OverflowError):
            n = low - 1
        if not low <= n <= high:
            raise PdfError(f"{key} {low} ile {high} arasında olmalı")
        return n
    if action == "number":
        out, n = pm.number(src, text("place"), whole("first", 1, 0, 99999), whole("skip", 0, 0, 3000))
        return out, f"{n} sayfa numaralandı."
    if action == "watermark":
        out, n = pm.watermark(src, text("text"), text("pages"))
        return out, f"{n} sayfaya “{text('text')[:60]}” yazıldı."
    if action == "stamp":
        if not text("picture"):
            raise PdfError("kaşenin ya da imzanın resmi hangi dosya")
        try:
            wide = float(p.get("width_cm") or 4)
        except (TypeError, ValueError):
            wide = 0
        if not .5 <= wide <= 30:
            raise PdfError("kaşenin eni yarım santim ile 30 santim arasında olmalı")
        out, n = pm.stamp(src, find(text("picture")), text("place"), text("pages"), wide)
        return out, f"{n} sayfaya basıldı ({wide:g} cm). Bu bir resimdir, elektronik imza değildir."
    if action in ("lock", "unlock"):
        password = str(p.get("password") or "")[:120]
        if not password:
            raise PdfError("parola ne olsun" if action == "lock" else "parolası ne")
        return (pm.lock(src, password), "Parola kondu; unutursan dosya açılamaz. Parolasız asıl dosya da duruyor.") if action == "lock" else (pm.unlock(src, password), "Parolası kaldırıldı.")
    if action == "pictures":
        out, n = pm.to_pictures(src, text("pages"))
        return out, f"{n} sayfa resim oldu."
    out, n = pm.split(src, whole("each", 1, 1, 3000))
    return out, f"{n} ayrı dosya oldu."


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from actions.file_controller import _undo_create
        from core import pdf_tools as pt
        from core.undo import push_undo
        from plugins.file_to_device import find_file, roots
        p = parameters or {}
        action = str(p.get("action") or "").strip().lower()
        if action not in ("merge", "extract", "drop", "rotate", "compress", "number", "watermark", "stamp", "lock", "unlock", "pictures", "split"):
            return "merge, extract, drop, rotate, compress, number, watermark, stamp, lock, unlock, pictures ya da split."

        def text(key):
            return str(p.get(key) if p.get(key) is not None else "").strip().replace("\x00", "")[:240]

        def find(name):
            hit = find_file(name, roots(), depth=5) if name else None
            if hit is None:
                raise pt.PdfError(f"'{name[:80]}' adında dosya bulamadım" if name else "hangi dosya?")
            return hit
        try:
            if action == "merge":
                names = p.get("files") if isinstance(p.get("files"), list) else []
                files = [find(str(n).strip().replace("\x00", "")[:240]) for n in names[:pt.MOST_FILES + 1]]
                if not files and text("folder"):
                    folder = folder_named(text("folder"))
                    if folder is None:
                        return "O klasörü bulamadım; adını ya da yolunu söyle."
                    files = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in {".pdf", *pt.PICTURES}), key=_natural)
                if not files:
                    return "Hangi dosyaları birleştireyim? Adlarını ya da klasörü söyle."
                out, n = pt.merge(files, text("name"))
                said = f"{len(files)} dosya sırayla birleşti ({', '.join(f.name for f in files[:5])}{'…' if len(files) > 5 else ''}): {n} sayfa, {pt.size(out.stat().st_size)}."
            else:
                src = find(text("file"))
                if src.suffix.lower() != ".pdf":
                    return f"{src.name} bir PDF değil."
                if action == "extract":
                    out, n = pt.extract(src, text("pages"))
                    said = f"{n} sayfa ayrı dosyaya yazıldı."
                elif action == "drop":
                    out, n = pt.drop(src, text("pages"))
                    said = f"Sayfalar çıkarıldı, {n} sayfa kaldı."
                elif action == "rotate":
                    try:
                        degrees = int(float(p.get("degrees") or 90))
                    except (TypeError, ValueError, OverflowError):
                        return "Kaç derece? 90, 180 ya da 270."
                    out, n = pt.rotate(src, degrees, text("pages"))
                    said = f"{n} sayfa {degrees % 360} derece döndürüldü."
                elif action != "compress":
                    out, said = _mark(action, src, text, find, p)
                else:
                    try:
                        target = float(p.get("target_mb") or 0)
                    except (TypeError, ValueError):
                        target = -1
                    if not 0 <= target < 10_000:
                        return "Kaç megabaytın altına insin?"
                    out, before, after, met = pt.compress(src, target or None)
                    if out is None:
                        return (f"{src.name} zaten {pt.size(before)}; küçültmeye gerek yok." if met else
                                f"{src.name} {pt.size(before)} ve daha fazla küçülmüyor: içinde küçültülecek resim yok ya da zaten sıkıştırılmış. Yeni dosya yazmadım.")
                    said = f"{pt.size(before)} → {pt.size(after)}." + ("" if met else f" {target:g} MB'ın altına inmedi; daha fazlası okunmaz olurdu. Sayfaları iki dosyaya bölebilirim.")
        except pt.PdfError as exc:
            return f"Yapamadım: {exc}."
        if out.is_file():
            push_undo(f"PDF: {out.name}", _undo_create(out))
        return f"{said} Dosya: {out}"
    except Exception as exc:
        return f"error: PDF araçları: {exc}"
