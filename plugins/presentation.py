"""Sunum: 'villa için jüri sunumu hazırla', 'şu klasördeki renderlardan sunum yap', 'bu rapordan sekiz slaytlık sunum çıkar'."""
from __future__ import annotations

PLUGIN = {
    "name": "presentation",
    "description": (
        "PowerPoint sunumu hazırlar (.pptx, sonradan elle değiştirilebilir): 'villa projesi için jüri sunumu', 'bu klasördeki renderlardan sunum yap' (folder), 'şu rapordan sunum çıkar' (document). "
        "Kullanıcı maddeleri söylediyse slides'a onun sözleriyle yaz; yalnız konu verdiyse brief'e bildiği her şeyi yaz, metni hazırlatır. Ölçü ve isim uydurma. Bitince haber verir. "
        "PowerPoint dosyası okumak için file_processor."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "title": {"type": "STRING", "description": "Sunumun başlığı"},
        "subtitle": {"type": "STRING", "description": "Alt başlık: ders, tarih, isim (kullanıcı söylediyse)"},
        "brief": {"type": "STRING", "description": "Konu ve kullanıcının verdiği bütün bilgiler"},
        "slides": {"type": "ARRAY", "description": "Kullanıcının söylediği slaytlar (yoksa boş)", "items": {"type": "OBJECT", "properties": {
            "title": {"type": "STRING"}, "points": {"type": "ARRAY", "items": {"type": "STRING"}}, "image": {"type": "STRING", "description": "Klasördeki resmin adı"},
            "notes": {"type": "STRING", "description": "Konuşmacı notu"}}}},
        "folder": {"type": "STRING", "description": "Resimlerin klasörü"},
        "document": {"type": "STRING", "description": "Sunumun çıkarılacağı belge"},
        "count": {"type": "NUMBER", "description": "Kaç slayt (varsayılan 8)"},
        "style": {"type": "STRING", "description": "light (varsayılan) | dark"},
    }, "required": ["title"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        import re
        import threading

        from core import library, slides as sl
        from plugins.file_to_device import find_file, roots
        from plugins.pdf_tools import folder_named
        p = parameters or {}

        def text(key, most=240):
            return sl._line(p.get(key), most)
        title, brief, given = text("title", 120), text("brief", 8000), p.get("slides") if isinstance(p.get("slides"), list) else []
        given = given[:sl.MOST_SLIDES]
        pictures, words = [], ""
        if text("folder"):
            folder = folder_named(text("folder"))
            if folder is None:
                return "O klasörü bulamadım; adını ya da yolunu söyle."
            pictures = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in sl.PICTURES), key=sl.natural)[:sl.MOST_PICTURES]
            if not pictures:
                return f"{folder.name} klasöründe resim yok."
        if text("document"):
            doc = find_file(text("document"), roots(), depth=5)
            if doc is None:
                return f"'{text('document')[:80]}' adında belge bulamadım."
            if doc.suffix.lower() not in library.KINDS:
                return f"{doc.name} yazısını okuyabildiğim bir tür değil."
            try:
                words = "\n".join(f"[{place}]\n{t}" for place, t in library.read(doc))
            except Exception as exc:
                print(f"[Sunum] {doc.name}: {type(exc).__name__}: {exc}")
                return f"{doc.name} okunamadı; bozuk ya da parolalı olabilir."
            if not words.strip():
                return f"{doc.name} içinde okunacak yazı yok."
        if not (title or brief or given or pictures or words):
            return "Sunum ne hakkında olsun?"
        try:
            count = min(30, max(2, int(float(p.get("count") or 8))))
        except (TypeError, ValueError, OverflowError):
            count = 8
        style = "dark" if text("style").lower() in ("dark", "koyu", "siyah") else "light"
        write = bool(words or (brief and not given))                       # there is a subject to put into words

        def make() -> str:
            good, bad = sl.usable(pictures)
            deck = sl.draft(title, brief, good, words, count) if write else {}
            plan = sl.plan(title or sl._line(deck.get("title")), given or deck.get("slides") or [], good, text("subtitle", 160) or sl._line(deck.get("subtitle")))
            if not plan["slides"]:
                raise sl.SlideError("slaytlara koyacak bir şey yok; konuyu ya da maddeleri söyle")
            from actions.file_controller import _get_documents, _undo_create
            from core.survey import _free
            from core.undo import push_undo
            name = re.sub(r'[\\/:*?"<>|]+', " ", plan["title"]).strip(" .")[:60] or "Sunum"
            out = _free(_get_documents() / "FRIDAY" / "Sunumlar", name, ".pptx")
            got = sl.build(plan, out, style)
            bad += got["left_out"]
            push_undo(f"sunum: {out.name}", _undo_create(out))
            if player is not None and hasattr(player, "show_content"):
                player.show_content("SUNUM", "\n".join(f"{i}. {s['title'] or '(resim)'}" + (f" · {len(s['pictures'])} resim" if s["pictures"] else "") for i, s in enumerate(plan["slides"], 2)) + f"\n\n{out}")
            return (f"Sunum hazır: {got['slides']} slayt, {got['pictures']} resim. Dosya: {out}"
                    + (f" Açılamayan resimler konmadı: {', '.join(bad[:5])}." if bad else "")
                    + (" Metni yapay zekâ yazdı; sunmadan önce ölçü ve isimleri bir gözden geçir." if write else ""))
        if not write:
            try:
                return make()
            except sl.SlideError as exc:
                return f"Hazırlayamadım: {exc}."

        def work():
            try:
                said = make()
            except sl.SlideError as exc:
                said = f"Sunumu hazırlayamadım: {exc}."
            except Exception as exc:
                print(f"[Sunum] {type(exc).__name__}: {exc}")
                said = f"Sunumu hazırlayamadım ({type(exc).__name__})."
            if player is not None:
                if hasattr(player, "write_log"):
                    player.write_log("SYS: " + said)
                if hasattr(player, "request_say"):
                    player.request_say("[Sunum işi bitti — sonucu kullanıcıya bir iki doğal cümleyle söyle] " + said)
        threading.Thread(target=work, daemon=True, name="friday-slides").start()
        return "[STARTED] Sunumu hazırlıyorum; bir iki dakika içinde haber veririm."
    except Exception as exc:
        return f"error: sunum: {exc}"
