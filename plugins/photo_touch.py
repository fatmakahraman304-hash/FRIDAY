"""Render ve fotoğraf rötuşu: 'şu renderi biraz aydınlat', 'ufku düzelt', '16:9 kırp', 'dört renderi tek A3'e diz', 'önce sonra yap'."""
from __future__ import annotations

PLUGIN = {
    "name": "photo_touch",
    "description": (
        "Render ve fotoğraf rötuşu, internetsiz ve hemen; resme hiçbir şey uydurmaz, asıl dosya değişmez. 'renderi aydınlat, gölgeleri aç, biraz sıcak yap', 'renkleri canlandır', 'siyah beyaz yap' → touch "
        "(exposure, shadows, highlights, contrast, warmth, saturation: -100…100; 'biraz' 15-20, 'çok' 45); 'kendin düzelt' → auto=true; 'ufuk eğri' → straighten (derece, saat yönünün tersi artı); '16:9 kırp' → ratio; 'altına yaz' → text. "
        "'renderları tek paftaya diz', 'önce / sonra yan yana' → sheet (files ya da folder, size a4-a1, title, names = altyazılar). file boşsa ekrandaki ya da son resim. "
        "Resme yeni bir şey eklemek ya da silmek için generate_image (edit)."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "touch | sheet"},
        "file": {"type": "STRING", "description": "touch: resmin adı ya da yolu (boş: ekrandaki / son resim)"},
        "exposure": {"type": "NUMBER"}, "shadows": {"type": "NUMBER"}, "highlights": {"type": "NUMBER"}, "contrast": {"type": "NUMBER"},
        "warmth": {"type": "NUMBER", "description": "artı sıcak, eksi soğuk"}, "saturation": {"type": "NUMBER"}, "sharpen": {"type": "NUMBER", "description": "0-100"},
        "auto": {"type": "BOOLEAN"}, "grey": {"type": "BOOLEAN", "description": "siyah beyaz"}, "mirror": {"type": "BOOLEAN"},
        "straighten": {"type": "NUMBER", "description": "-20…20 derece"}, "turn": {"type": "NUMBER", "description": "saat yönünde 90, 180, 270"},
        "ratio": {"type": "STRING", "description": "16:9, 4:3, kare, a3, a3 dik, hikaye"},
        "where": {"type": "STRING", "description": "kırpmada kalan yer ya da yazının yeri: üst | alt | sol | sağ"},
        "text": {"type": "STRING", "description": "resmin üstüne yazılacak yazı"},
        "files": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "sheet: resimler, sırayla"},
        "folder": {"type": "STRING", "description": "sheet: bu klasördeki resimler"},
        "size": {"type": "STRING", "description": "sheet: a4 | a3 | a2 | a1"},
        "title": {"type": "STRING"}, "names": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "sheet: her resmin altyazısı"},
        "upright": {"type": "BOOLEAN", "description": "sheet: dik kâğıt"}, "dark": {"type": "BOOLEAN", "description": "sheet: koyu zemin"},
    }, "required": ["action"]},
}


def _on_screen(player):
    """The picture meant by "bunu": the one in the upload box, else the last one FRIDAY drew or showed."""
    from pathlib import Path
    current = getattr(player, "current_file", None)
    current = current() if callable(current) else current
    if current and str(current).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")) and Path(str(current)).is_file():
        return Path(str(current))
    from core import image_studio
    last = image_studio.last_image()
    return Path(last) if last and Path(last).is_file() else None


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from actions.file_controller import _undo_create
        from core import photo_touch as pt, pictures
        from core.undo import push_undo
        from plugins.file_to_device import find_file, roots
        from plugins.pdf_tools import _natural, folder_named
        p = parameters or {}
        action = str(p.get("action") or "touch").strip().lower()

        def named(name):
            hit = find_file(name, roots(), depth=5)
            if hit is None:
                raise pt.TouchError(f"'{name[:80]}' adında resim bulamadım")
            return hit
        try:
            if action == "touch":
                name = str(p.get("file") or "").strip().replace("\x00", "")[:240]
                src = named(name) if name else _on_screen(player)
                if src is None:
                    return "Hangi resim? Adını söyle ya da dosyayı sohbet paneline bırak."
                out, done = pt.touch(src, p)
                said = f"{src.name}: {', '.join(done)}. Yeni dosya: {out}"
            elif action == "sheet":
                names = p.get("files") if isinstance(p.get("files"), list) else []
                files = [named(str(n).strip().replace("\x00", "")[:240]) for n in names[:pt.MOST_ON_SHEET + 1]]
                if not files and str(p.get("folder") or "").strip():
                    folder = folder_named(str(p["folder"]))
                    if folder is None:
                        return "O klasörü bulamadım; adını ya da yolunu söyle."
                    files = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in pictures.KINDS), key=_natural)
                if not files:
                    return "Hangi resimler? Adlarını ya da klasörü söyle."
                captions = [" ".join(str(n).split())[:90] for n in p["names"]] if isinstance(p.get("names"), list) else []
                size = str(p.get("size") or "a3").strip().lower()
                if size not in pt.SHEETS:
                    return "Kâğıt a4, a3, a2 ya da a1 olabilir."
                out = pt.sheet(files, size, " ".join(str(p.get("title") or "").split())[:100], captions, p.get("upright") in (True, "true"), p.get("dark") in (True, "true"))
                said = f"{len(files)} resim {size.upper()} paftada. Dosya: {out}"
            else:
                return "touch ya da sheet."
        except pt.TouchError as exc:
            return f"Yapamadım: {exc}."
        push_undo(f"Resim: {out.name}", _undo_create(out))
        if player is not None and callable(getattr(player, "show_image", None)) and out.suffix != ".pdf":
            player.show_image(str(out), out.stem)
        return said
    except Exception as exc:
        return f"error: rötuş: {exc}"
