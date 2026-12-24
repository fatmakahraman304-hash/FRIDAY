"""
Ortak yapılacaklar listesi — bilgisayar, telefon, tablet, TV ve saat aynı listeyi görür.

Liste ortak hafızada (notes / "yapılacak: …") tutulur; sync_hub onu bütün
cihazlarla eşitler, web uygulamasındaki `todo` aracı da aynı biçimi kullanır
(web/app.js todoTool). Telefonda "listeye süt ekle" denirse bilgisayar da bilir.
"""

PLUGIN = {
    "name": "todo_list",
    "description": (
        "Ortak yapılacaklar listesi (tüm cihazlarla paylaşılır): 'listeye süt ekle', "
        "'yapılacaklarım ne', 'faturayı ödedim listeden sil', 'biten işleri temizle'. "
        "action: add | list | done | clear_done | clear (tüm listeyi sil). Zamanlı hatırlatma için bunu değil reminder aracını kullan."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "add | list | done | clear_done | clear (tüm listeyi sil)"},
            "item": {"type": "STRING", "description": "eklenecek ya da tamamlanan madde"},
        },
        "required": ["action"],
    },
}

PREFIX = "yapılacak: "


def _items() -> list[str]:
    from memory.memory_manager import load_memory
    notes = (load_memory() or {}).get("notes", {}) or {}
    return [k for k in notes if isinstance(k, str) and k.startswith(PREFIX)]


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from memory import memory_manager as mm
        p = parameters or {}
        action = str(p.get("action") or "list").strip().lower()
        action = "done" if action in ("remove", "delete", "sil", "kaldır", "kaldir") else action       # a finished thing leaves the list; so does one that is taken off
        item = str(p.get("item") or "").strip()
        items = _items()
        if action == "add":
            if not item:
                return "Listeye neyi ekleyeyim?"
            from core.turkish import fold
            from core.turkish import items as split
            have, new, old = {fold(k[len(PREFIX):]) for k in items}, [], []
            for one in split(item) or [item]:                       # "süt, ekmek ve yumurta": three things to tick off
                (old if fold(one) in have else new).append(one)
                have.add(fold(one))
            for one in new:
                mm.remember(PREFIX + one[:120], "açık", "notes")
            return ". ".join(t for t in (f"Listeye eklendi: {', '.join(new)}" if new else "", f"Zaten listede: {', '.join(old)}" if old else "") if t)
        if action == "done":
            from core.turkish import find, fold, nth
            from core.turkish import items as split
            names, done, asked, lost = [k[len(PREFIX):] for k in items], [], [], []
            whole = next((n for n in names if fold(n) == fold(item)), None)
            for one in [item] if whole or not item else split(item):
                place = nth(one, len(names))                         # "2", "ikinciyi", "sonuncuyu"
                hits = [names[place - 1]] if place and place <= len(names) else find(one, names)
                if not hits:
                    hits = [n for n in names if len(fold(one)) > 2 and fold(one) in fold(n)]
                (done if len(hits) == 1 else asked if hits else lost).append(hits[0] if len(hits) == 1 else ", ".join(hits) if hits else one)
            for name in dict.fromkeys(done):
                mm.forget(PREFIX + name, "notes")
            said = [f"Tamamlandı, listeden çıktı: {', '.join(dict.fromkeys(done))}" if done else "", f"Hangi maddeyi tamamladın? {'; '.join(asked)}" if asked else "",
                    ("Listede böyle bir madde bulamadım" + (f": {', '.join(x for x in lost if x)}" if any(lost) else "") + ".") if lost else ""]
            return ". ".join(t for t in said if t)
        if action == "clear_done":
            return "Tamamlanan maddeler zaten listeden çıkarılıyor. Açık görevlerin korunuyor."
        if action == "clear" and items:
            for k in items:
                mm.forget(k, "notes")
            return f"{len(items)} madde silindi."
        if not items:
            return "Yapılacaklar listesi boş."
        return "\n".join(f"{i}. {k[len(PREFIX):]}" for i, k in enumerate(items, 1))
    except Exception as exc:
        return f"Yapılacaklar listesine ulaşamadım: {exc}"
