"""Tekrar kartları: 'şu PDF'ten soru kartı hazırla', 'kartlarımı sor', 'yapı fiziğinden bugün ne var', 'şunu da karta yaz'."""
from __future__ import annotations

PLUGIN = {
    "name": "flashcards",
    "description": (
        "Ders çalışma kartları, unutulmaya yakın yeniden sorulur. 'şu PDF'ten kart hazırla', 'yapı fiziği için kart hazırla' → make (deck, document ya da topic); 'şunu karta yaz' → add (question, answer); "
        "'kartlarımı sor', 'beni çalıştır' → review (sınav ekranı açılır); 'kartları sesli sor', 'ekrana bakamıyorum' → aloud: tek soru gelir, sor, cevabını bekle, sonra mark (question, known) ve yeniden aloud; [QUIZ_DONE] içinde NEEDS MARKING olan kartı sen değerlendirince → mark (question, known); 'bugün kaç kart var' → list; 'kartı / konuyu sil' → remove. "
        "Tek seferlik sınav değil, haftalara yayılan tekrar içindir."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "make | add | review | aloud | mark | list | remove"},
        "deck": {"type": "STRING", "description": "Konunun adı: Yapı fiziği"},
        "topic": {"type": "STRING", "description": "make: belge yoksa ne hakkında"},
        "document": {"type": "STRING", "description": "make: kartların çıkarılacağı belge"},
        "count": {"type": "NUMBER", "description": "Kaç kart (make: 12, review: 12)"},
        "question": {"type": "STRING", "description": "add / mark / remove: soru"},
        "answer": {"type": "STRING", "description": "add: cevap"},
        "known": {"type": "BOOLEAN", "description": "mark: bildi mi"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        import threading
        from datetime import date

        from core import flashcards as fc, library
        from plugins.file_to_device import find_file, roots
        p = parameters or {}

        def text(key, most=400):
            v = p.get(key)
            return " ".join(str(v if v is not None and not isinstance(v, (dict, list)) else "").replace("\x00", "").split())[:most]
        action, today = text("action").lower() or "list", date.today()
        if action not in ("make", "add", "review", "aloud", "mark", "list", "remove"):
            return "make, add, review, aloud, mark, list ya da remove."
        try:
            count = min(40, max(1, int(float(p.get("count") or 12))))
        except (TypeError, ValueError, OverflowError):
            count = 12
        decks = fc.load()
        try:
            if action == "add":
                if not (text("question") and text("answer")):
                    return "Karta soru ve cevabı söyle."
                name, new, _ = fc.add(text("deck", 60) or "Genel", [(text("question"), text("answer"), "")])
                return f"{name} kartlarına yazıldı." if new else "Bu soru kartlarda zaten var."
            if action == "make":
                words, name = "", text("deck", 60) or text("topic", 60)
                if text("document"):
                    doc = find_file(text("document", 240), roots(), depth=5)
                    if doc is None:
                        return f"'{text('document', 80)}' adında belge bulamadım."
                    if doc.suffix.lower() not in library.KINDS:
                        return f"{doc.name} yazısını okuyabildiğim bir tür değil."
                    try:
                        words = "\n".join(f"[{place}]\n{t}" for place, t in library.read(doc))
                    except Exception as exc:
                        print(f"[Kartlar] {doc.name}: {type(exc).__name__}: {exc}")
                        return f"{doc.name} okunamadı; bozuk ya da parolalı olabilir."
                    if not words.strip():
                        return f"{doc.name} içinde okunacak yazı yok."
                    name = name or doc.stem[:60]
                if not name:
                    return "Hangi konu ya da belge için kart hazırlayayım?"

                def work():
                    try:
                        deck, new, twice = fc.add(name, fc.draft(text("topic") or name, words, count))
                        said = f"{deck}: {new} yeni kart hazır" + (f", {twice} tanesi zaten vardı" if twice else "") + ". 'Kartlarımı sor' dersen başlarız."
                        if not words:
                            said += " Belgeden değil genel bilgiden yazıldı; ders notunla karşılaştır."
                    except fc.CardError as exc:
                        said = f"Kart hazırlayamadım: {exc}."
                    except Exception as exc:
                        print(f"[Kartlar] {type(exc).__name__}: {exc}")
                        said = f"Kart hazırlayamadım ({type(exc).__name__})."
                    if player is not None:
                        if hasattr(player, "write_log"):
                            player.write_log("SYS: " + said)
                        if hasattr(player, "request_say"):
                            player.request_say("[Kart işi bitti — kullanıcıya bir cümleyle söyle] " + said)
                threading.Thread(target=work, daemon=True, name="friday-cards").start()
                return "[STARTED] Kartları hazırlıyorum; bitince haber veririm."
            if not decks:
                return "Henüz kart yok. Bir belge ya da konu söyle, hazırlayayım."
            name = fc.deck_named(decks, text("deck", 60)) if text("deck") else None
            if text("deck") and name is None:
                return "Bu adla konu yok. Olanlar: " + ", ".join(decks) + "."
            pool = decks[name] if name else [c for cards in decks.values() for c in cards]
            if action == "list":
                lines = []
                for d in [name] if name else decks:
                    cards, ready = decks[d], fc.due(decks[d], today)
                    known = sum(int(c.get("box") or 0) >= 3 for c in cards)
                    later = min((c["due"] for c in cards if c.get("due", "") > today.isoformat()), default="")
                    lines.append(f"{d}: {len(cards)} kart, bugün {len(ready)}, oturmuş {known}" + (f", sıradaki {later[8:]}.{later[5:7]}" if later and not ready else ""))
                return "\n".join(lines)
            if action == "aloud":
                ready = fc.due(pool, today)
                if not ready:
                    return "Bugün sorulacak kart kalmadı; hepsi sırasını bekliyor."
                c = ready[0]
                return (f"SORU: {c['q']}\nCEVAP (kullanıcı cevap vermeden SÖYLEME): {c['a']}" + (f"\nNot: {c['note']}" if c.get("note") else "") +
                        f"\nBugün kalan {len(ready)} kart. Yalnız soruyu sor ve bekle; cevabı gelince doğrusunu bir cümleyle söyle, mark ile yaz, sonra yeniden aloud. 'Yeter' derse bırak.")
            if action == "review":
                if player is None or not hasattr(player, "show_quiz"):
                    return "Kartlar laptop ekranında sorulur; FRIDAY penceresi açık değil."
                ready = fc.due(pool, today)[:count]
                if not ready:
                    return "Bugün sorulacak kart yok; hepsi sırasını bekliyor."
                sheets = [q for d, cards in decks.items() if name in (None, d) for q in fc.board([c for c in ready if any(x["id"] == c["id"] for x in cards)], cards)]
                order = {c["id"]: i for i, c in enumerate(ready)}
                player.show_quiz(name or "Kartlar", sorted(sheets, key=lambda q: order[q["id"]]), fc.grade)
                return f"{len(ready)} kart ekranda. Sonucu [QUIZ_DONE] ile gelecek; şimdi soruları okuma, cevapları söyleme."
            if not text("question"):
                if action == "remove" and name:
                    from core import confirm
                    from core.action_risk import DELETE, Risk

                    def drop() -> str:
                        with fc._lock:
                            now = fc.load()
                            gone = now.pop(name, [])
                            fc._save(now)
                        return f"{name} silindi ({len(gone)} kart)."
                    return confirm.request("flashcards", f"{name} konusu silinsin mi?", f"{len(pool)} kart ve ne kadar bildiğinin kaydı gider.", drop, risk=Risk(DELETE, "kart silme"))
                return "Hangi kart? Sorusunu söyle."
            q = fc.fold(text("question"))
            from core.turkish import pick
            hits = [c for c in pool if fc.fold(c["q"]) == q] or pick(q, pool, lambda c: c["q"])
            if len(hits) != 1:
                return "Bu soruyla kart bulamadım." if not hits else "Hangisi? " + "; ".join(c["q"] for c in hits[:4])
            if action == "mark":
                known = p.get("known")
                if not isinstance(known, bool) and str(known).lower() not in ("true", "false"):
                    return "Bildi mi, bilemedi mi?"
                known = known is True or str(known).lower() == "true"
                fc.answered(hits[0]["id"], known)
                return "Bildi diye yazıldı." if known else "Bilemedi diye yazıldı; bugün yeniden sorulacak."
            with fc._lock:
                now = {d: [c for c in cards if c["id"] != hits[0]["id"]] for d, cards in fc.load().items()}
                fc._save({d: cards for d, cards in now.items() if cards})
            return f"Kart silindi: {hits[0]['q']}"
        except fc.CardError as exc:
            return f"Yapamadım: {exc}."
    except Exception as exc:
        return f"error: kartlar: {exc}"
