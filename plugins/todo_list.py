"""
Ortak yapılacaklar listesi — bilgisayar, telefon, tablet, TV ve saat aynı listeyi görür.

Liste ortak hafızada (notes / "yapılacak: …") tutulur; sync_hub onu bütün
cihazlarla eşitler, web uygulamasındaki `todo` aracı da aynı biçimi kullanır
(web/app.js todoTool). Telefonda "listeye süt ekle" denirse bilgisayar da bilir.
Adı olan bir listenin maddesi "yapılacak: [alışveriş] süt" diye durur; adsız olan yapılacaklardır.
"""
import re

PLUGIN = {
    "name": "todo_list",
    "description": (
        "Ortak yapılacaklar listesi (tüm cihazlarla paylaşılır): 'listeye süt ekle', "
        "'yapılacaklarım ne', 'faturayı ödedim listeden sil', 'alışveriş listesine süt ekle' (list_name alışveriş), 'okul listesini oku'. 'Cuma'ya kadar …', 'önemli' denirse add'e by ve important ver; var olan maddeye 'bunu önemli yap', 'yarına al' → mark (item, by, important; by='yok' günü kaldırır). Önemli ve günü yakın olan üstte. "
        "action: add | list | mark | done | clear_done | clear (adı söylenen listeyi boşaltır; ad yoksa yapılacakları, 'bütün listeler' denirse hepsini). Zamanlı hatırlatma için bunu değil reminder aracını kullan."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "add | list | mark | done | clear_done | clear"},
            "item": {"type": "STRING", "description": "eklenecek ya da tamamlanan madde"},
            "by": {"type": "STRING", "description": "ne zamana kadar: YYYY-AA-GG ya da söylendiği gibi (cuma, yarın)"},
            "important": {"type": "BOOLEAN", "description": "önemli mi"},
            "list_name": {"type": "STRING", "description": "hangi liste: alışveriş, okul malzemeleri …; boş = yapılacaklar (list: hepsi)"},
        },
        "required": ["action"],
    },
}

PREFIX = "yapılacak: "
EVERY = "*"


def _items() -> list[str]:
    from memory.memory_manager import load_memory
    notes = (load_memory() or {}).get("notes", {}) or {}
    return [k for k in notes if isinstance(k, str) and k.startswith(PREFIX)]


def about(value) -> tuple[str, bool]:
    """What stands beside an item: ("2026-12-30", True) — the day it has to be done by, and whether it matters more. web/app.js reads the same."""
    text = str((value or {}).get("value") if isinstance(value, dict) else value or "")
    m = re.search(r"son gün (\d{4}-\d\d-\d\d)", text)
    return (m[1] if m else "", "önemli" in text)


def value_of(by: str, important: bool) -> str:
    return "; ".join(["açık", *([f"son gün {by}"] if by else []), *(["önemli"] if important else [])])


def told(text: str, by: str, important: bool, today=None) -> str:
    from datetime import date
    today = today or date.today()
    bits = ["önemli"] if important else []
    if by:
        d = date.fromisoformat(by)
        n = (d - today).days
        from core.deadlines import say_day
        bits.append("günü geçti" if n < 0 else "bugün" if n == 0 else "yarın" if n == 1 else f"{say_day(d)}")
    return text + (f" ({', '.join(bits)})" if bits else "")


def _order(notes: dict, rows: list) -> list:
    """The one that matters first, then the nearest day; the rest as they were written down."""
    def rank(r):
        by, important = about(notes.get(r[2]))
        return (not important, by or "9999")
    return sorted(rows, key=rank)


def split_key(key: str) -> tuple[str, str]:
    """"yapılacak: [alışveriş] süt" → ("alışveriş", "süt"); a thing to do has no list name."""
    text = key[len(PREFIX):] if key.startswith(PREFIX) else key
    m = re.match(r"\[([^\]]{1,40})\] (.+)", text, re.S)
    return (m[1], m[2]) if m else ("", text)


def list_of(said: str, lists) -> str:
    """The list meant: "alışveriş listeme", "market" → alışveriş; "yapılacaklar", "görevlerim" → ""; "bütün listeler" → EVERY; a new name is a new list."""
    from core.turkish import find, fold
    name = " ".join(re.sub(r"[\[\]]", " ", re.sub(r"\bliste\w*$", "", str(said or "").strip(), flags=re.I)).split())
    t = fold(name)
    if re.fullmatch(r"(?:butun|tum|her|hepsi\w*|tumu\w*|all)", t):
        return EVERY
    if not t or re.fullmatch(r"(?:yapilacak\w*|gorev\w*|is|isler\w*|to ?do|genel|ana)(?: is\w*)?", t):
        return ""
    if re.match(r"(?:alisveris|market|bakkal|supermarket|alinacak)", t):
        return "alışveriş"
    hits = find(name, [x for x in lists if x])
    return hits[0] if len(hits) == 1 and len(t.split()) <= len(fold(hits[0]).split()) else name[:40]           # "parti alışverişi" is not the shopping list


def _key(name: str, item: str) -> str:
    return PREFIX + (f"[{name}] " if name else "") + item[:120]


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core.turkish import find, fold, nth
        from core.turkish import items as split
        from memory import memory_manager as mm
        p = parameters or {}
        action = str(p.get("action") or "list").strip().lower()
        action = "done" if action in ("remove", "delete", "sil", "kaldır", "kaldir") else action       # a finished thing leaves the list; so does one that is taken off
        item, asked_list = str(p.get("item") or "").strip(), str(p.get("list_name") or "").strip()
        from datetime import date

        from core.turkish import day as day_said
        notes = (mm.load_memory() or {}).get("notes", {}) or {}
        rows = _order(notes, [(*split_key(k), k) for k in _items()])
        by_said = str(p.get("by") or "").strip()
        no_day = fold(by_said) in ("yok", "kaldir", "none", "bos")
        by = day_said(by_said, date.today()) if by_said and not no_day else None
        if by_said and not no_day and by is None:
            return f"“{by_said[:40]}” hangi gün, anlayamadım."
        important = p.get("important") if isinstance(p.get("important"), bool) else {"true": True, "false": False}.get(str(p.get("important") or "").lower())
        lists = list(dict.fromkeys(name for name, _t, _k in rows))
        which = list_of(asked_list, lists)
        called = f"{which[:1].replace('i', 'İ').upper()}{which[1:]} listesi" if which not in ("", EVERY) else "Liste"
        if action == "add":
            if not item:
                return "Listeye neyi ekleyeyim?"
            which = "" if which == EVERY else which
            have, new, old = {fold(t) for name, t, _k in rows if name == which}, [], []
            for one in split(re.sub(r"\s+ve\s+", ", ", item) if which == "alışveriş" else item) or [item]:          # "süt, ekmek ve yumurta": three things to tick off
                (old if fold(one) in have else new).append(one)
                have.add(fold(one))
            for one in new:
                mm.remember(_key(which, one), value_of(by.isoformat() if by else "", bool(important)), "notes")
            return ". ".join(t for t in (f"{called + 'ne' if which else 'Listeye'} eklendi: {told(', '.join(new), by.isoformat() if by else '', bool(important))}" if new else "", f"Zaten listede: {', '.join(old)}" if old else "") if t)
        if action == "mark":
            near = [r for r in rows if which == EVERY or not asked_list or r[0] == which]
            here = [r for r in rows if r[0] == (which if which != EVERY else "")]
            place = nth(item, len(here)) if item else None
            hits = [here[place - 1]] if place and place <= len(here) else [r for r in near if fold(r[1]) == fold(item)] or [r for r in near if r[1] in find(item, [x[1] for x in near])] or [r for r in near if len(fold(item)) > 2 and fold(item) in fold(r[1])]
            if len(hits) != 1:
                return "Listede böyle bir madde bulamadım." if not hits else "Hangisi? " + "; ".join(r[1] for r in hits) + "."
            if by is None and not no_day and important is None:
                return "Hangi güne alayım, ya da önemli mi yapayım?"
            old_by, old_important = about(notes.get(hits[0][2]))
            new_by = "" if no_day else by.isoformat() if by else old_by
            now_important = old_important if important is None else important
            mm.remember(hits[0][2], value_of(new_by, now_important), "notes")
            return f"Değişti: {told(hits[0][1], new_by, now_important)}."
        if action == "done":
            # Without a list's name the thing is looked for in every list; "ikinciyi" is the second of the list that is meant.
            near = [r for r in rows if which == EVERY or not asked_list or r[0] == which]
            here = [r for r in rows if r[0] == (which if which != EVERY else "")]
            names, done, asked, lost = {k: t for _n, t, k in near}, [], [], []
            whole = next((k for k in names if fold(item) in (fold(names[k]), fold(k[len(PREFIX):]))), None)
            for one in [item] if whole or not item else split(item):
                place = nth(one, len(here))                         # "2", "ikinciyi", "sonuncuyu"
                if whole:
                    hits = [whole]
                elif place and place <= len(here):
                    hits = [here[place - 1][2]]
                else:
                    texts = find(one, dict.fromkeys(names.values())) or [n for n in names.values() if len(fold(one)) > 2 and fold(one) in fold(n)]
                    hits = [k for k, t in names.items() if t in texts]
                (done if len(hits) == 1 else asked if hits else lost).append(hits[0] if len(hits) == 1 else ", ".join(h[len(PREFIX):] for h in hits) if hits else one)
            for key in dict.fromkeys(done):
                mm.forget(key, "notes")
            said = [f"Tamamlandı, listeden çıktı: {', '.join(split_key(k)[1] for k in dict.fromkeys(done))}" if done else "", f"Hangi maddeyi tamamladın? {'; '.join(asked)}" if asked else "",
                    ("Listede böyle bir madde bulamadım" + (f": {', '.join(x for x in lost if x)}" if any(lost) else "") + ".") if lost else ""]
            return ". ".join(t for t in said if t)
        if action == "clear_done":
            return "Tamamlanan maddeler zaten listeden çıkarılıyor. Açık görevlerin korunuyor."
        if action == "clear" and rows:
            gone = [k for name, _t, k in rows if which in (EVERY, name)]
            for k in gone:
                mm.forget(k, "notes")
            left = {name or "yapılacaklar": sum(r[0] == name for r in rows) for name in lists if which not in (EVERY, name)}
            return f"{len(gone)} madde silindi." + (f" Duruyor: {', '.join(f'{n} ({c})' for n, c in left.items())}." if left else "")
        shown = [n for n in (lists if not asked_list or which == EVERY else [which] if which in lists else [])]
        if not shown:
            return f"{called} boş." + (f" Olan listeler: {', '.join(n or 'yapılacaklar' for n in lists)}." if lists else "") if which not in ("", EVERY) else "Yapılacaklar listesi boş."
        blocks = []
        for name in sorted(shown, key=lambda n: n != ""):                  # what is to be done first, then the lists that have a name
            lines = [f"{i}. {told(t, *about(notes.get(k)))}" for i, (t, k) in enumerate(((t, k) for n, t, k in rows if n == name), 1)]
            blocks.append("\n".join([f"{name[:1].replace('i', 'İ').upper()}{name[1:]} listesi:"] * bool(name) + lines))
        return "\n".join(blocks)
    except Exception as exc:
        return f"Yapılacaklar listesine ulaşamadım: {exc}"
