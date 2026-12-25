"""Kaynakça: 'şu DOI'yi teze ekle', 'bu kitabı kaynakçaya yaz', 'kaynakçayı Word yap', 'metin içinde nasıl gösteririm'."""
from __future__ import annotations

PLUGIN = {
    "name": "sources",
    "description": (
        "Ödev ve tez kaynakçası, APA 7. 'şu DOI'yi / ISBN'i / sayfayı kaynakçaya ekle' → add (doi | isbn | url; hiçbiri yoksa title, authors, year, publisher: yalnız kullanıcının söylediği); "
        "'şu makalenin künyesini bul' → find (query), sonra kullanıcının seçtiğini doi ile add; 'kaynakçam' → list (metin içi gösterimiyle); 'Word yap' → word; 'çıkar' → remove. "
        "Künyeyi sen uydurma: hafızandan yazar, yıl, sayfa verme."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | find | list | word | remove"},
        "work": {"type": "STRING", "description": "Hangi ödev ya da tez (boş: tek liste varsa o)"},
        "doi": {"type": "STRING"}, "isbn": {"type": "STRING"}, "url": {"type": "STRING"},
        "title": {"type": "STRING", "description": "add: başlık; remove: çıkarılacak kaynağın başlığı ya da yazarı"},
        "authors": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "add: yazarlar, 'Soyad, Ad'"},
        "year": {"type": "NUMBER"}, "publisher": {"type": "STRING", "description": "Yayınevi"},
        "journal": {"type": "STRING", "description": "Dergi"}, "volume": {"type": "STRING"}, "issue": {"type": "STRING"}, "pages": {"type": "STRING"},
        "query": {"type": "STRING", "description": "find: başlık, yazar"},
        "language": {"type": "STRING", "description": "tr (varsayılan) | en: kaynakçanın dili"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import outcome, sources as so
        p = parameters or {}

        def text(key, most=300):
            v = p.get(key)
            return so.clean(v if isinstance(v, (str, int, float)) and not isinstance(v, bool) else "", most)
        action, english = text("action").lower() or "list", text("language").lower().startswith("en")
        if action not in ("add", "find", "list", "word", "remove"):
            return "add, find, list, word ya da remove."
        data = so.load()
        try:
            if action == "find":
                if not text("query"):
                    return "Hangi makale ya da kitap? Başlığını ya da yazarını söyle."
                hits = so.search(text("query"))
                if not hits:
                    return "Bu sözlerle kayıt bulamadım."
                return outcome.untrusted("kaynak-arama", "\n".join(f"{i}. {so.plain(so.entry(s, english))}" for i, s in enumerate(hits, 1))) + "\nHangisi? Seçileni DOI'siyle ekle."
            work = text("work", 80)
            if not work:
                if len(data) > 1:
                    return "Hangi ödev ya da tez? Listeler: " + ", ".join(data) + "."
                work = next(iter(data), "" if action != "add" else "Kaynakça")
            if action == "add":
                if text("doi"):
                    s = so.by_doi(text("doi"))
                elif text("isbn"):
                    s = so.by_isbn(text("isbn", 40))
                elif text("url") and not text("title"):
                    s = so.by_url(text("url", 1000))
                elif text("title"):
                    try:
                        year = int(float(p.get("year") or 0))
                    except (TypeError, ValueError, OverflowError):
                        year = 0
                    if year and not 1000 <= year <= so.date.today().year + 1:
                        return "Yıl anlaşılmadı; dört rakamla söyle."
                    names = p.get("authors") if isinstance(p.get("authors"), list) else [p.get("authors")] if isinstance(p.get("authors"), str) else []
                    s = {"kind": "article" if text("journal") else "web" if text("url") else "book", "title": text("title"), "authors": [so.split_name(n) for n in names[:60] if so.clean(n if isinstance(n, str) else "")],
                         "year": year or None, "publisher": text("publisher", 120), "journal": text("journal", 200), "volume": text("volume", 20), "issue": text("issue", 20), "pages": text("pages", 30)}
                    if text("url"):
                        s |= {"url": text("url", 1000), "seen": so.date.today().isoformat(), "site": text("publisher", 120)}
                else:
                    return "DOI, ISBN ya da adres ver; yoksa başlığı, yazarı ve yılı söyle."
                name, new = so.add(work, s)
                if not new:
                    return f"Bu kaynak {name} listesinde zaten var."
                lack = so.missing(s)
                return f"{name} listesine eklendi: {so.plain(so.entry(s, english))} Metin içinde: {so.inline(s, english, among=so.load().get(name, []))}." + (f" Kayıtta yok: {', '.join(lack)}; biliyorsan söyle." if lack else "")
            from core.turkish import pick
            fits = pick(work, data) if work or len(data) == 1 else []
            if len(fits) > 1:
                return "Hangi çalışma? " + ", ".join(fits) + "."
            name = fits[0] if fits else None
            if name is None or not data[name]:
                return "Bu listede kaynak yok." if data else "Henüz kaynak yok. DOI, ISBN ya da adres verirsen eklerim."
            items = data[name]
            if action == "remove":
                q = so.fold(text("title"))
                from core.turkish import pick
                named = pick(text("title"), items, lambda s: s["title"]) if q else []
                hits = named if len(named) == 1 else [s for s in items if q and (q in so.fold(s["title"]) or any(q in so.fold(a["family"]) for a in s.get("authors") or []))]
                if len(hits) != 1:
                    return "Hangi kaynak? Başlığını söyle." if not hits else "Hangisi? " + "; ".join(s["title"] for s in hits[:5])
                with so._lock:
                    now = so.load()
                    now[name] = [s for s in now.get(name, []) if s.get("id") != hits[0].get("id")]
                    so._save({k: v for k, v in now.items() if v})
                return f"{name} listesinden çıktı: {hits[0]['title']}"
            if action == "word":
                from actions.file_controller import _get_documents
                return f"{len(items)} kaynak APA 7 düzeninde yazıldı. Teslimden önce bir gözden geçir. Dosya: {so.write_docx(name, items, _get_documents() / 'FRIDAY' / 'Kaynakça', english)}"
            rows = "\n".join(f"{so.plain(so.entry(s, english, letter))}\n   metin içinde: {so.inline(s, english, letter, items)}" for s, letter in so.ordered(items))
            if player is not None and hasattr(player, "show_content"):
                player.show_content(f"KAYNAKÇA — {name}", rows)
            return f"{name}: {len(items)} kaynak.\n{rows[:6000]}"
        except so.SourceError as exc:
            return f"Yapamadım: {exc}."
    except Exception as exc:
        return f"error: kaynakça: {exc}"
