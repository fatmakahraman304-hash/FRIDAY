"""Teslim tarihleri: 'villa projesinin teslimi 30 Aralık', 'teslimlerim ne zaman', 'villa için plan çıkar', 'villayı teslim ettim'.

The dates live in the shared memory (core/deadlines.py), so the phone, the tablet and the laptop show the same list.
"""
from __future__ import annotations

PLUGIN = {
    "name": "deadlines",
    "description": (
        "Teslim ve son tarih takibi, bütün cihazlarda aynı liste: 'villa teslimi 30 Aralık' → add; 'teslimlerim', 'neye kaç gün kaldı' → list; "
        "'villa için çalışma planı çıkar' → plan (teslimden geriye doğru günler); 'villayı teslim ettim' → done; 'teslim bir hafta ertelendi', 'villa 15 Ocak'a kaldı' → move (days: gün sayısı, öne alındıysa eksi; ya da date); 'o iş iptal, listeden çıkar' → remove; 'teslimleri telefonumun takvimine ekle' → calendar (.ics dosyası). "
        "action: add | list | plan | move | done | remove | calendar. date her zaman YYYY-MM-DD: 'haftaya cuma' gibi sözü bugünün tarihinden sen hesapla. "
        "Saatli tek bir hatırlatma için bunu değil reminder aracını kullan."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | list | plan | move | done | remove | calendar"},
        "name": {"type": "STRING", "description": "Neyin teslimi: 'villa projesi', 'ruhsat dosyası'"},
        "date": {"type": "STRING", "description": "add / move: teslim günü, YYYY-MM-DD"},
        "days": {"type": "INTEGER", "description": "move: kaç gün ertelendi (öne alındıysa eksi)"},
    }, "required": ["action"]},
}


def _fold(text: str) -> str:
    return str(text or "").translate(str.maketrans("Iİ", "ıi")).casefold().strip()


def _pick(items, name):
    """The entries a spoken name means: the exact one, else those containing it, else (no name) all of them."""
    from core.turkish import find
    q = _fold(name)
    hits = [e for e in items if q and q in _fold(e[0])]
    if q and not hits:                                            # "villanın", "villayı"
        near = find(name, [e[0] for e in items])
        hits = [e for e in items if e[0] in near]
    return [e for e in hits if _fold(e[0]) == q] or hits if q else list(items)


def _show(player, title: str, text: str) -> None:
    if player and hasattr(player, "show_content"):
        player.show_content(title, text)


def _days_off(today, day) -> str:
    """What stands between now and the day that is easily forgotten: the working days, and a feast."""
    from core import workdays as wd
    if (day - today).days > 730:
        return ""
    where = wd.land()
    lost = [r for y in range(today.year, day.year + 1) for r in wd.spans(y, where) if r[2] >= today and r[1] <= day]
    text = f"\nArada {wd.count(today, day, where)} iş günü var"
    return text + (": " + ", ".join(f"{n} {a.day}{f'–{b.day}' if b > a else ''}.{b.month:02d}" for n, a, b in lost[:6]) + " tatil." if lost else ".")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from datetime import date

        from core import deadlines as dl
        from core.turkish import day as day_said
        from core.turkish import upper
        from memory import memory_manager as mm
        p = parameters or {}
        action, name = str(p.get("action") or "list").strip().lower(), " ".join(str(p.get("name") or "").split())[:80]
        today, items = date.today(), dl.entries(mm.load_memory())
        if action == "add":
            day = dl.parse_day(p.get("date")) or day_said(p.get("date"), today)
            if not name:
                return "Neyin teslimi olduğunu söyle, yazayım."
            if day is None:
                return "Hangi gün teslim? Günü ve ayı söylemen yeterli."
            if day < today:
                return f"{dl.say_day(day)} geçmiş bir gün; doğru tarihi söyle."
            old = next((e[0] for e in items if _fold(e[0]) == _fold(name)), name)     # the same project keeps its one entry
            mm.remember(dl.PREFIX + old, day.isoformat(), "notes")
            return f"Yazıldı: {old} teslimi {dl.say_day(day)}, {dl.left(day, today)}."
        if action not in ("list", "plan", "move", "done", "remove", "calendar"):
            return "add, list, plan, move, done, remove ya da calendar."
        if not items:
            return "Kayıtlı bir teslim yok. Neyin ne gün biteceğini söylersen takip ederim."
        if action == "calendar":
            from core import calendar_file as cf
            return cf.hand_out([cf.Event(f"Teslim: {n}", d, alarm=900) for n, d in items], "Teslimler")
        if action == "list":
            text = "\n".join(f"{n}: {dl.say_day(d)} — {dl.left(d, today)}" for n, d in items)
            _show(player, "TESLİMLER", text)
            return text
        hits = _pick(items, name)
        if not hits:
            return "Bu adla bir teslim bulamadım. Kayıtlı olanlar: " + ", ".join(n for n, _ in items) + "."
        if len(hits) > 1:
            return "Hangisi? " + ", ".join(n for n, _ in hits) + "."
        hit, day = hits[0]
        if action == "move":
            from datetime import timedelta
            new = dl.parse_day(p.get("date")) or day_said(p.get("date"), today)
            if new is None:
                try:
                    shift = int(p.get("days") or 0)
                except (TypeError, ValueError):
                    shift = 0
                if not shift or abs(shift) > 1500:
                    return f"{hit} teslimi {dl.say_day(day)}. Hangi güne alayım, ya da kaç gün kaydı?"
                new = day + timedelta(days=shift)
            if new < today:
                return f"{dl.say_day(new)} geçmiş bir gün; {hit} teslimi {dl.say_day(day)} olarak kaldı."
            if new == day:
                return f"{hit} teslimi zaten {dl.say_day(day)}."
            mm.remember(dl.PREFIX + hit, new.isoformat(), "notes")
            gap = (new - day).days
            return f"{hit} teslimi {dl.say_day(day)} yerine {dl.say_day(new)}: {abs(gap)} gün {'ertelendi' if gap > 0 else 'öne alındı'}, {dl.left(new, today)}." + _days_off(today, new)
        if action == "remove":
            mm.forget(dl.PREFIX + hit, "notes")
            return f"{hit} teslimi ({dl.say_day(day)}) listeden çıktı."
        if action == "done":
            mm.forget(dl.PREFIX + hit, "notes")
            return f"{hit} teslim edildi olarak listeden çıktı."
        steps = dl.plan(day, today)
        if not steps:
            return f"{hit}: {dl.left(day, today)}. Araya aşama koyacak gün yok; önce olmazsa olmaz paftaları bitirmek gerekir."
        text = "\n".join(f"{dl.say_day(d)}: {stage} biter" for stage, d in steps) + f"\n{dl.say_day(day)}: teslim" + _days_off(today, day)
        _show(player, f"{upper(hit)} — ÇALIŞMA PLANI", text)
        return f"{hit} için plan ({dl.left(day, today)}):\n{text}"
    except Exception as exc:
        return f"Teslim listesine ulaşamadım: {exc}"
