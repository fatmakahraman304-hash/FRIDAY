"""Gider defteri: 'markete 850 lira verdim', 'villa için 12.500 TL çelik', 'bu ay ne harcadım', 'giderleri Excel yap', 'yemek için ayda 6000 sınır koy'."""
from __future__ import annotations

PLUGIN = {
    "name": "expenses",
    "description": (
        "Kullanıcının gider defteri (yalnız bu bilgisayarda durur; ödeme YAPMAZ, bankaya bağlanmaz). '850 lira markete verdim', 'villa için 12.500 TL çelik aldım' → add (amount, what, category, project); "
        "'bu ay ne harcadım', 'villaya ne kadar gitti' → summary; 'son giderler' → list; 'sonuncuyu sil' → remove; 'yemek için ayda 6000 sınır' → limit (amount 0 = kaldır); 'kira her ayın 5'inde 15.000' → monthly (what, amount, day; kendisi yazar, amount 0 = bitti, boş = liste); 'giderleri Excel yap' → excel. "
        "Tutarı kullanıcı söylediyse yaz, tahmin etme; fişten okuduğun tutarı önce söyleyip onaylat. Kategori: Yemek, Market, Ulaşım, Fatura, Malzeme, İşçilik, Ofis, Sağlık, Eğlence, Diğer."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | summary | list | remove | limit | monthly | excel"},
        "amount": {"type": "STRING", "description": "Tutar: 850 ya da 1.250,50"},
        "currency": {"type": "STRING", "description": "TRY (varsayılan) | USD | EUR | GBP"},
        "what": {"type": "STRING", "description": "Ne için"},
        "category": {"type": "STRING", "description": "Kategori"},
        "project": {"type": "STRING", "description": "Hangi iş ya da proje (varsa)"},
        "date": {"type": "STRING", "description": "add: YYYY-AA-GG (boş: bugün)"},
        "day": {"type": "INTEGER", "description": "monthly: ayın kaçında (boş: 1)"},
        "month": {"type": "STRING", "description": "summary / list / excel: YYYY-AA, YYYY ya da 'all' (boş: bu ay; proje verildiyse hepsi)"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        import re
        from datetime import date

        from core import expenses as ex
        from core.deadlines import MONTHS, parse_day
        p = {k: " ".join(str(v).split()) for k, v in (parameters or {}).items() if v is not None}
        action, today = p.get("action", "summary").lower(), date.today()
        action = {"total": "summary", "sum": "summary", "toplam": "summary", "delete": "remove"}.get(action, action)
        category, project = p.get("category", "").strip(), p.get("project", "").strip()
        ex.settle(today)
        if action == "monthly":
            what = p.get("what", "") or category
            if not what:
                rows = ex.load()["monthly"]
                return "\n".join(f"{m['what']}: her ayın {m['dom']}. günü {ex.tl(m['kurus'], m['currency'])} ({m['category']})" for m in rows) or "Her ay yazılan gider yok."
            amount = ex.kurus(p.get("amount"))
            if amount is None:
                if p.get("amount", "") not in ("0", "0,0", "0.0"):
                    return "Ayda ne kadar?"
                return f"{what} artık her ay yazılmayacak; eskileri duruyor." if ex.set_monthly(what, None) else f"Her ay yazılan “{what}” yok."
            try:
                dom = int(float(p.get("day") or 1))
            except ValueError:
                dom = 0
            if not 1 <= dom <= 31:
                return "Ayın kaçında? 1 ile 31 arasında."
            coin = ex.coin_of(p.get("amount", "")) or {"TL": "TRY"}.get(p.get("currency", "TRY").upper(), p.get("currency", "TRY").upper())
            if coin not in ex.CURRENCIES:
                return "TL, USD, EUR ya da GBP olmalı."
            ex.set_monthly(what, amount, ex.category_of(what, category), project, dom, coin, today)
            wrote = ex.settle(today)
            return f"{what}: her ayın {dom}. günü {ex.tl(amount, coin)} deftere kendiliğinden yazılacak." + (" Bu ayınki yazıldı." if wrote else "")
        if action == "add":
            amount = ex.kurus(p.get("amount"))
            if amount is None:
                return "Ne kadar? Tutarı 850 ya da 1.250,50 gibi ver; 12,500 belirsiz."
            currency = {"TL": "TRY", "₺": "TRY", "LIRA": "TRY", "$": "USD", "€": "EUR"}.get(p.get("currency", "TRY").upper(), p.get("currency", "TRY").upper() or "TRY")
            if not p.get("currency") or currency == "TRY":
                currency = ex.coin_of(p.get("amount", "")) or currency          # "20 dolar" is not 20 lira
            if currency not in ex.CURRENCIES:
                return f"{currency} için defter tutmuyorum: TL, USD, EUR ya da GBP."
            day = parse_day(p["date"]) if p.get("date") else today
            if day is None or day > today:
                return "Gün anlaşılmadı ya da daha gelmedi; hangi gün harcandı?"
            data = ex.load()
            category = ex.category_of(p.get("what", ""), category)
            known = next((i["category"] for i in data["items"] if ex.fold(i["category"]) == ex.fold(category)), category)
            i = ex.add(amount, p.get("what", "") or category or "gider", known, project, day, currency)
            data = ex.load()
            month = ex.pick(data["items"], i["day"][:7])
            notes = ex.over(data, i["day"][:7], i["category"]) if currency == "TRY" else []
            return f"Yazıldı: {i['what']}, {ex.tl(amount, currency)} ({i['category']}{', ' + project if project else ''}). {MONTHS[int(i['day'][5:7]) - 1]} toplamı {ex.sums(month)}." + (
                " " + "; ".join(notes) + "." if notes else "")
        if action == "limit":
            amount = ex.kurus(p.get("amount"))
            if amount is None and p.get("amount", "") not in ("0", "0,0", "0.0"):
                return "Aylık sınır kaç lira olsun?"
            category = ex.category_of("", category) if category else ""
            ex.set_limit(amount, category)
            return f"{category or 'Aylık toplam'} için sınır {'kalktı' if amount is None else 'ayda ' + ex.tl(amount)}."
        if action not in ("summary", "list", "remove", "excel"):
            return "add, summary, list, remove, limit, monthly ya da excel."
        month = p.get("month", "").lower()
        if month and month != "all" and not re.fullmatch(r"\d{4}(-\d{2})?", month):
            return "Ayı YYYY-AA olarak ver."
        month = "" if month == "all" or (not month and (project or action == "remove")) else month or today.isoformat()[:7]
        data = ex.load()
        if category and not ex.pick(data["items"], category=category):
            category = ex.category_of("", category)
        items = ex.pick(data["items"], month, category, project, p.get("what", "") if action in ("list", "remove") else "")
        said = (f"{MONTHS[int(month[5:7]) - 1]} {month[:4]}" if len(month) == 7 else month or "bugüne kadar") + (f", {project}" if project else "") + (f", {category}" if category else "")
        if not items:
            return f"Defterde gider yok ({said})."
        if action == "remove":
            if (category or project or p.get("what")) and len(items) > 1:
                return "Hangisi? " + "; ".join(f"{i['day']} {i['what']} {ex.tl(i['kurus'], i['currency'])}" for i in items[-6:]) + ". Ne olduğunu tam söyle."
            i = items[0] if len(items) == 1 else next(i for i in reversed(data["items"]))      # "sonuncuyu sil": the last one entered
            ex.remove(i["id"])
            return f"Silindi: {i['day']} {i['what']}, {ex.tl(i['kurus'], i['currency'])}."
        if action == "excel":
            from actions.file_controller import _get_documents
            return f"{len(items)} gider yazıldı, toplam {ex.sums(items)}. Dosya: {ex.write_xlsx(items, _get_documents() / 'FRIDAY' / 'Giderler', said)}"
        if action == "list":
            return "\n".join(f"{i['day']} {i['what']}: {ex.tl(i['kurus'], i['currency'])} ({i['category']}{', ' + i['project'] if i['project'] else ''})" for i in items[-30:])
        lines = [f"Gider, {said}: {ex.sums(items)} ({len(items)} kayıt)"]
        lines += [f"  {n}: {ex.tl(v, c)}" for (n, c), v in sorted(ex.totals(items, "category").items(), key=lambda t: -t[1])]
        jobs = {k: v for k, v in ex.totals(items, "project").items() if k[0] != "—"}
        if jobs and not project:
            lines += ["Projeler:"] + [f"  {n}: {ex.tl(v, c)}" for (n, c), v in sorted(jobs.items(), key=lambda t: -t[1])]
        if month == today.isoformat()[:7]:
            lines += [x for x in [ex.against_last_month(ex.pick(data["items"], category=category, project=project), today)] if x]
        if player is not None and hasattr(player, "show_content"):
            player.show_content("GİDERLER", "\n".join(lines))
        return "\n".join(lines)
    except Exception as exc:
        return f"error: gider defteri: {exc}"
