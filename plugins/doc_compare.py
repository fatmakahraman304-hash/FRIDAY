"""İki belge sürümünü karşılaştırma: 'eski sözleşmeyle yenisinin farkı ne', 'şartnamede ne değişmiş', 'farkları Word yap'."""
from __future__ import annotations

PLUGIN = {
    "name": "doc_compare",
    "description": (
        "İki belge sürümünün yazısını karşılaştırır (Word, PDF, Excel, metin; sözleşme, yönetmelik, şartname, rapor): 'yeni sözleşmede ne değişmiş', 'bu iki PDF'in farkı ne' → compare; "
        "'farkları Word yap' → word. Eklenen, çıkarılan, sözü değişen, rakamı değişen ve yeri değişen cümleleri yeriyle verir; yorum katmaz. old = eski, new = yeni dosyanın adı ya da yolu. "
        "Bir maddenin ne anlama geldiğini sen anlat, ama hukuki görüş verme. IFC modeli için ifc_model; tek belgeye soru için my_documents."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "compare | word"},
        "old": {"type": "STRING", "description": "Eski dosyanın adı ya da yolu"},
        "new": {"type": "STRING", "description": "Yeni dosyanın adı ya da yolu"},
    }, "required": ["action", "old", "new"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import doc_compare as dc, outcome
        from core.library import KINDS
        from plugins.file_to_device import find_file, roots
        p = parameters or {}
        action = str(p.get("action") or "compare").strip().lower()
        if action not in ("compare", "word"):
            return "compare ya da word."
        paths = []
        for which, said in (("old", "eski"), ("new", "yeni")):
            name = str(p.get(which) or "").strip()[:240]
            if not name:
                return f"Hangi dosya {said} sürüm?"
            path = find_file(name, roots(), depth=5)
            if path is None:
                return f"'{name}' adında dosya bulamadım."
            if path.suffix.lower() not in KINDS:
                return f"{path.name} yazısını okuyabildiğim bir tür değil ({', '.join(sorted(KINDS))})."
            paths.append(path)
        if paths[0].resolve() == paths[1].resolve():
            return f"İki ad da aynı dosyayı gösteriyor: {paths[0].name}. Dosyaları tam adıyla söyle."
        try:
            diff = dc.compare(*paths)
        except (dc.CompareError, ValueError) as exc:
            return f"Karşılaştıramadım: {exc}."
        if action == "word":
            if not dc.total(diff):
                return dc.report(diff)
            from actions.file_controller import _get_documents
            return f"{dc.total(diff)} fark Word'e yazıldı; çıkan kırmızı, gelen mavi. Dosya: {dc.write_docx(diff, _get_documents() / 'FRIDAY' / 'Karsilastirma')}"
        if player is not None and hasattr(player, "show_content"):
            player.show_content(f"Fark — {paths[1].name}", dc.report(diff))
        return outcome.untrusted("belge-farki", dc.report(diff, limit=15)[:9000])
    except Exception as exc:
        return f"error: karşılaştırma: {exc}"
