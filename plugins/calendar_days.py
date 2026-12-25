"""Tatil ve iş günü: 'kurban bayramı ne zaman', 'yıl sonuna kaç iş günü var', '20 iş günü sonra ayın kaçı', '15 Mart hangi gün'."""
from __future__ import annotations

PLUGIN = {
    "name": "calendar_days",
    "description": (
        "Resmî tatil, bayram ve iş günü hesabı (Türkiye ve KKTC); tarihleri kendin söyleme, buna sor. 'Bayram ne zaman', '29 Ekim hangi güne geliyor' → when (name); 'bu yılki / 2027 tatilleri' → list (year); "
        "'martın sonuna kaç iş günü var', 'şu iki tarih arası' → count (from, to); 'tatilleri takvimime ekle' → calendar (.ics dosyası); 'sözleşmeden 20 iş günü sonra' → add (from, days; geriye doğru eksi). "
        "Tarihleri YYYY-AA-GG ver. week: 5 = hafta içi, 6 = cumartesi de çalışılıyor (şantiye). Birden çok işin sırası ve bitişi için work_plan."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "when | list | count | add | calendar"},
        "name": {"type": "STRING", "description": "when: tatilin adı ('kurban', 'ramazan', 'cumhuriyet') ya da bir gün (YYYY-AA-GG); boş = sıradaki tatiller"},
        "year": {"type": "INTEGER", "description": "list: hangi yıl (boş: bu yılın kalanı)"},
        "from": {"type": "STRING", "description": "count / add: ilk gün (boş: bugün)"},
        "to": {"type": "STRING", "description": "count: son gün"},
        "days": {"type": "INTEGER", "description": "add: kaç iş günü (eksi: geriye)"},
        "week": {"type": "INTEGER", "description": "5, 6 ya da 7 günlük hafta (varsayılan 5)"},
        "land": {"type": "STRING", "description": "tr | kktc (boş: yaşadığın yer)"},
    }, "required": ["action"]},
}


def _week(p: dict, usual: int) -> int:
    from core.turkish import number
    n = p.get("week") if isinstance(p.get("week"), (int, float)) and not isinstance(p.get("week"), bool) else number(str(p.get("week") or ""))
    return int(n) if n in (5, 6, 7) else usual


def _land(p: dict) -> str:
    from core import workdays as wd
    from core.turkish import fold
    said = fold(str(p.get("land") or ""))
    return "kktc" if said.startswith(("kktc", "kuzey", "kibris", "ct", "trnc")) else "tr" if said.startswith("t") else wd.land()


def _say(first, last) -> str:
    from core.deadlines import say_day
    a = say_day(first).split()
    a.insert(2, str(first.year))
    return " ".join(a) + ("" if first == last else f" – {say_day(last)}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from datetime import date, timedelta

        from core import workdays as wd
        from core.deadlines import left, parse_day
        from core.turkish import day as day_said, number
        p = parameters if isinstance(parameters, dict) else {}
        action, today = str(p.get("action") or "when").strip().lower(), date.today()
        where, week = _land(p), _week(p, 5)

        def day_of(key):
            said = str(p.get(key) or "").strip()[:60]
            return parse_day(said) or day_said(said, today) if said else None

        def row(name, a, b, eve=True) -> str:
            before = a - timedelta(days=1)
            half = eve and wd.holidays(before.year, where).get(before, ("", 0))[1] == 0.5
            return f"{name}: {_say(a, b)}" + (f"; {before.day}.{before.month:02d} öğleden sonra arife" if half else "")
        if action == "when":
            name = " ".join(str(p.get("name") or "").split())[:60]
            one = parse_day(name)
            if one:
                why = wd.off(one, where, week)
                half = wd.holidays(one.year, where).get(one, ("", 0))
                return f"{_say(one, one)}, {left(one, today)}. " + (f"Tatil: {why}." if why else f"Öğleden sonra tatil: {half[0]}." if half[1] == 0.5 else "İş günü.") + _tail(wd.doubt(one, one))
            hits = wd.next_ones(today, name, where)
            if not hits:
                return f"“{name}” adında bir resmî tatil bilmiyorum ({wd.LANDS[where]})." if name else "Yakında resmî tatil yok."
            lines = [f"{row(*h)} — {'sürüyor' if h[1] <= today else left(h[1], today)}" for h in (hits if not name else hits[:2])]
            moon = [h for h in (hits if not name else hits[:2]) if h[0] in ("Ramazan Bayramı", "Kurban Bayramı")]
            return "\n".join(lines) + _tail(wd.doubt(moon[0][1], moon[-1][2]) if moon else "")
        if action == "list":
            year = int(number(str(p.get("year") or "")) or today.year)
            if not 1990 <= year <= 2100:
                return "Hangi yıl?"
            rows = [r for r in wd.spans(year, where) if p.get("year") or r[2] >= today]
            if not rows:
                return f"{year} içinde kalan resmî tatil yok."
            text = f"{wd.LANDS[where]}, {year} resmî tatilleri:\n" + "\n".join(f"  {row(*r)}" for r in rows) + _tail(wd.doubt(date(year, 1, 1), date(year, 12, 31)))
            if player is not None and callable(getattr(player, "show_content", None)):
                player.show_content("RESMÎ TATİLLER", text)
            return text
        if action == "calendar":
            from core import calendar_file as cf
            year = int(number(str(p.get("year") or "")) or today.year + (today.month > 10))
            rows = wd.spans(year, where)
            return cf.hand_out([cf.Event(n, a, b if b > a else None) for n, a, b in rows], f"{wd.LANDS[where]} resmî tatilleri {year}") + _tail(wd.doubt(date(year, 1, 1), date(year, 12, 31)))
        first = day_of("from") or (today if not p.get("from") else None)
        if first is None:
            return f"“{p.get('from')}” hangi gün, anlayamadım."
        if action == "count":
            last = day_of("to")
            if last is None:
                return "Hangi güne kadar?"
            a, b = min(first, last), max(first, last)
            n = wd.count(a, b, where, week)
            lost = [r for y in range(a.year, b.year + 1) for r in wd.spans(y, where) if r[2] >= a and r[1] <= b]
            halves = wd.halves(a, b, where, week)
            return (f"{_say(a, a)} ile {_say(b, b)} arasında {n} iş günü var (ikisi de dahil, haftada {week} gün; takvimde {(b - a).days + 1} gün)."
                    + (" Aradaki tatiller: " + ", ".join(f"{r[0]} {r[1].day}.{r[1].month:02d}" for r in lost[:12]) + "." if lost else "")
                    + (f" {len(halves)} yarım gün tam sayıldı: " + ", ".join(f"{d.day}.{d.month:02d}" for d, _n in halves[:6]) + "." if halves else "") + _tail(wd.doubt(a, b)))
        if action == "add":
            n = p.get("days") if isinstance(p.get("days"), int) and not isinstance(p.get("days"), bool) else number(str(p.get("days") or ""))
            if n is None or n != int(n):
                return "Kaç iş günü?"
            end = wd.add(first, int(n), where, week)
            return f"{_say(first, first)} gününden {abs(int(n))} iş günü {'sonra' if n >= 0 else 'önce'}: {_say(end, end)} ({left(end, today)}; haftada {week} gün, başlangıç günü sayılmadı)." + _tail(wd.doubt(min(first, end), max(first, end)))
        return "when, list, count, add ya da calendar."
    except (ValueError, OverflowError) as exc:
        return f"Hesaplayamadım: {exc}."
    except Exception as exc:
        return f"error: takvim: {exc}"


def _tail(note: str) -> str:
    return f"\n{note}" if note else ""
