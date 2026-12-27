"""Hafızanın bakımı: 'hafızamı dünkü hâline döndür', 'yanlış düzelttin, eskisi doğruydu', 'bu hafta ne öğrendin', 'hafızanda çelişki var mı'."""
from __future__ import annotations

from datetime import date, datetime, timedelta

PLUGIN = {
    "name": "memory_care",
    "description": (
        "Kalıcı hafızanın bakımı (bilgi aramak recall_memory, kaydetmek ya da unutmak save_memory işidir). 'hafızamı dünkü hâline döndür' → restore (day); "
        "'hafızamın hangi günlere yedeği var' → copies; 'yanlış düzelttin, şehrim eskisi gibi kalsın' → undo (fact: ne hakkında); "
        "'bu hafta hafızana ne ekledin' → recent (days); 'hafızanda çelişen, iki kez yazılmış bir şey var mı' → doubles."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "copies | restore | undo | recent | doubles"},
        "day": {"type": "STRING", "description": "restore: 'dün', 'bugün' (bugünkü değişikliklerden önce) ya da YYYY-MM-DD"},
        "fact": {"type": "STRING", "description": "undo: hangi bilgi ('şehir', 'favori renk')"},
        "days": {"type": "NUMBER", "description": "recent: kaç gün (varsayılan 7)"},
    }, "required": ["action"]},
}
_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {_MONTHS[d.month - 1]}"


def _wanted(text: str) -> str:
    """The copy to use: of that day, else the first one after it (nothing had changed in between). '' when there is none."""
    from core.turkish import fold
    from memory import memory_copies as mc
    said, today = fold(text or "").strip(), date.today()
    if said in ("", "dun", "yesterday"):
        day = today - timedelta(days=1)
    elif said in ("bugun", "bu sabah", "today"):
        day = today
    else:
        try:
            day = date.fromisoformat(said[:10])
        except ValueError:
            return ""
    return next((d for d in reversed(mc.days()) if d >= day.isoformat()), "")


def _facts(mm):
    return [(cat, key, entry) for cat, key, entry in mm._all_entries(mm.load_memory()) if not mm.is_list_line(key) and mm._entry_value(entry)]


def _undo(mm, fact: str) -> str:
    from memory import fact_history
    past = fact_history.load(mm._history_path())
    words = mm.recall_terms(fact)
    if not words:
        return "Hangi bilgiyi eski hâline döndüreyim?"
    rows = []
    for cat, key, entry in _facts(mm):
        before = past.get(f"{cat}/{key}")
        if before:
            score = mm._score(words, cat, key, " ".join([mm._entry_value(entry), *(e["value"] for e in before)]))
            if score[0]:
                rows.append((score, cat, key, mm._entry_value(entry), before[-1]["value"]))
    rows.sort(key=lambda r: r[0], reverse=True)
    if not rows:
        return f"'{fact}' için eski bir değer yok; bu bilgi hiç değişmemiş ya da hafızamda değil."
    if len(rows) > 1 and rows[0][0] == rows[1][0]:
        return "Birden çok bilgi uyuyor, hangisi: " + "; ".join(f"{mm._pretty(r[2])} ({r[4]} → {r[3]})" for r in rows[:4]) + "?"
    _s, cat, key, now, was = rows[0]
    mm.update_memory({cat: {key: {"value": was}}})
    return f"Düzelttim: {mm._pretty(key)} yeniden '{was}'. Az önceki değer '{now}' idi; yanlışsa yine 'geri al' de."


def _doubles(mm) -> str:
    from memory.continuity import memory_words
    facts, out = _facts(mm), []
    for i, (cat, key, entry) in enumerate(facts):
        a, words = mm._entry_value(entry), memory_words(mm._pretty(key)) - mm._KEY_FILLER
        for cat2, key2, entry2 in facts[i + 1:]:
            b = mm._entry_value(entry2)
            if words and words == memory_words(mm._pretty(key2)) - mm._KEY_FILLER:
                kind = "iki kez yazılmış" if a.casefold() == b.casefold() else "çelişiyor"
                out.append(f"• {kind}: {mm._pretty(key)} = '{a}' ({cat}) ve {mm._pretty(key2)} = '{b}' ({cat2})")
            elif a.casefold() == b.casefold() and len(a) > 12:
                out.append(f"• aynı bilgi iki adla: {mm._pretty(key)} ve {mm._pretty(key2)} = '{a}'")
    if not out:
        return f"{len(facts)} bilgiye baktım; aynı şeyi iki kez ya da birbirine ters söyleyen yok. (Anlamca çelişen iki ayrı bilgiyi böyle göremem.)"
    return "\n".join(out[:12]) + "\nHiçbirini silmedim; hangisi doğru, söyle, ötekini unutayım."


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from memory import memory_copies as mc
        from memory import memory_manager as mm
        p = parameters or {}
        action = str(p.get("action") or "").strip().lower()
        if action == "copies":
            got = mc.days()
            return ("Hafızamın şu günlerin başındaki hâli duruyor: " + ", ".join(_day(d) for d in got) + ". 'Hafızamı … hâline döndür' diyebilirsin."
                    if got else "Henüz günlük yedek yok; hafızam ilk değiştiğinde o günün başındaki hâli saklanır.")
        if action == "restore":
            day = _wanted(str(p.get("day") or ""))
            if not day:
                have = ", ".join(_day(d) for d in mc.days())
                return "O günün yedeği yok." + (f" Olanlar: {have}." if have else "")
            diff = mc.differences(day)
            if not diff["back"]:
                return f"{_day(day)} gününden beri değişen ya da kaybolan bir bilgi yok; bir şey yapmadım." + _learned(mm, diff)
            detail = "\n".join(f"{mm._pretty(k)}: {now or '(yok)'} → {was}" for _c, k, was, now in diff["back"][:15])

            def go():
                done = mc.restore(day)
                return f"{len(done['back'])} bilgi {_day(day)} başındaki hâline döndü. Şimdiki değerler geçmişte duruyor." + _learned(mm, done)
            from core import confirm
            return confirm.request("memory-restore", f"Hafızayı {_day(day)} hâline döndür", detail, go)
        if action == "undo":
            return _undo(mm, str(p.get("fact") or ""))
        if action == "recent":
            try:
                n = max(1, min(365, int(float(p.get("days") or 7))))
            except (TypeError, ValueError, OverflowError):
                n = 7
            since = (datetime.now().astimezone() - timedelta(days=n)).timestamp()
            rows = []
            for _cat, key, entry in _facts(mm):
                try:
                    at = datetime.fromisoformat(str(entry.get("updated")).replace("Z", "+00:00"))
                except ValueError:
                    continue
                at = at.astimezone()
                if at.timestamp() >= since:
                    rows.append((at, f"{_day(at.date().isoformat())}: {mm._pretty(key)} = {mm._entry_value(entry)}"))
            return (f"Son {n} günde yazdıklarım ya da değiştirdiklerim:\n" + "\n".join(t for _a, t in sorted(rows, reverse=True)[:20])
                    if rows else f"Son {n} günde hafızama bir şey yazmadım.")
        if action == "doubles":
            return _doubles(mm)
        return "copies, restore, undo, recent ya da doubles."
    except Exception as exc:
        return f"error: hafıza: {type(exc).__name__}: {exc}"


def _learned(mm, diff: dict) -> str:
    new = diff["new"]
    return f" O günden sonra öğrendiklerim yerinde: {', '.join(mm._pretty(k) for _c, k, _v in new[:8])}; istemediğini söyle, unutayım." if new else ""
