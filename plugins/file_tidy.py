"""Dosya düzeni: 'aynı dosyaları bul', 'fazla kopyaları at', 'bu klasördeki fotoğrafları Villa 01, Villa 02 diye adlandır'."""
from __future__ import annotations

PLUGIN = {
    "name": "file_tidy",
    "description": (
        "Klasör düzeni. 'aynı dosyaları bul', 'hangi dosyalar iki kere var' → find (içeriği birebir aynı olanlar); 'fazla kopyaları at' → clean (ekranda onayla, geri dönüşüm kutusuna; birer tane kalır); "
        "'fotoğrafları Villa 01, Villa 02 diye adlandır' → önce preview, kullanıcı 'tamam' deyince rename (pattern: 'Villa {n}', '{tarih} {ad}'; ya da find_text + replace_text). Geri alınabilir. "
        "Tek dosyanın adı için file_controller."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "find | clean | preview | rename"},
        "folder": {"type": "STRING", "description": "Klasörün adı ya da yolu"},
        "pattern": {"type": "STRING", "description": "Yeni ad: {n} sıra, {ad} eski ad, {tarih} dosyanın günü"},
        "find_text": {"type": "STRING", "description": "Adlarda bulunup değişecek söz"},
        "replace_text": {"type": "STRING", "description": "Onun yerine gelecek söz (boş: çıkar)"},
        "kind": {"type": "STRING", "description": "Yalnız bu tür: resim, pdf, dwg… (boş: hepsi)"},
    }, "required": ["action", "folder"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import file_tidy as ft
        from core.pdf_tools import size
        from plugins.my_documents import _too_wide
        from plugins.pdf_tools import folder_named
        p = parameters or {}

        def text(key, most=160):
            return str(p.get(key) if p.get(key) is not None else "").replace("\x00", "")[:most]
        action = text("action").strip().lower() or "find"
        if action not in ("find", "clean", "preview", "rename"):
            return "find, clean, preview ya da rename."
        folder = folder_named(text("folder", 300))
        if folder is None:
            return "Hangi klasör? Adını ya da yolunu söyle."
        if _too_wide(folder):
            return "Bütün diski ya da kullanıcı klasörünün tamamını düzenlemem; içinden bir klasör seç."
        try:
            if action in ("find", "clean"):
                groups, looked = ft.duplicates(folder)
                if not groups:
                    return f"{folder.name}: {looked} dosyaya baktım, birebir aynı olan yok."
                extra = sum(len(g) - 1 for g in groups)
                head = f"{folder.name}: {extra} fazla kopya var, {size(ft.wasted(groups))} yer tutuyor ({looked} dosyaya bakıldı)."
                rows = "\n".join(f"{g[0].relative_to(folder)} kalır; fazlası: {', '.join(str(x.relative_to(folder)) for x in g[1:5])}{' …' if len(g) > 5 else ''}" for g in groups[:25])
                if player is not None and hasattr(player, "show_content"):
                    player.show_content("AYNI DOSYALAR", head + "\n\n" + rows)
                if action == "find":
                    return head + "\n" + "\n".join(rows.splitlines()[:6]) + "\nHiçbirine dokunmadım; 'fazla kopyaları at' dersen geri dönüşüm kutusuna gider."
                from core import confirm
                from core.action_risk import DELETE, Risk

                def go() -> str:
                    import send2trash
                    gone, left = ft.bin_copies(groups, send2trash.send2trash)
                    if gone:
                        from core.undo import push_trash
                        push_trash(f"{len(gone)} kopya geri dönüşüm kutusuna gitti", gone)
                    return f"{len(gone)} kopya geri dönüşüm kutusunda, her birinden bir tane kaldı." + (f" Bırakılanlar: {', '.join(left[:5])}." if left else "")
                return confirm.request("file_tidy", f"{extra} fazla kopya geri dönüşüm kutusuna gitsin mi?", head + "\n" + rows[:1500], go, risk=Risk(DELETE, "dosya silme"))
            pairs = ft.new_names(folder, text("pattern").strip(), text("find_text"), text("replace_text"), text("kind", 20).strip())
            if not pairs:
                return "Değişecek ad yok."
            if action == "preview":
                rows = "\n".join(f"{a.name} → {b.name}" for a, b in pairs[:60])
                if player is not None and hasattr(player, "show_content"):
                    player.show_content("YENİ ADLAR", rows)
                return f"{len(pairs)} dosyanın adı değişecek, henüz değiştirmedim:\n" + "\n".join(rows.splitlines()[:5]) + ("\n…" if len(pairs) > 5 else "") + "\nTamam mı?"
            done = ft.rename(pairs)
            from core.undo import push_moves
            push_moves(f"{folder.name}: {len(pairs)} dosyanın adı", done)
            return f"{len(pairs)} dosyanın adı değişti: {pairs[0][1].name}{' … ' + pairs[-1][1].name if len(pairs) > 1 else ''}. 'Geri al' dersen eski adları döner."
        except ft.TidyError as exc:
            return f"Yapamadım: {exc}."
    except Exception as exc:
        return f"error: dosya düzeni: {exc}"
