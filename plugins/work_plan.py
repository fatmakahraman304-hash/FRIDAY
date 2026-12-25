"""İş programı: 'kazı 5 gün, sonra temel 10 gün, 7 gün priz beklesin, sonra kolonlar 8 gün; 1 Mart'ta başlıyoruz' → günler, kritik yol, Excel çubuk çizelgesi."""
from __future__ import annotations

PLUGIN = {
    "name": "work_plan",
    "description": (
        "İş programı (şantiye ya da proje): işlerin gün sayısından tatilleri atlayarak başlangıç ve bitiş günlerini, hangi işin gecikmesinin bitişi kaydıracağını hesaplar; günleri kendin hesaplama. "
        "Yeni program → make (name, start, tasks). 'Programı göster', 'ne zaman biter', 'şimdi hangi iş var' → show; 'temel 3 gün gecikti' → delay (task, days); 'sıva 6 gün sürsün / kalıptan sonra başlasın' → change; "
        "'kazı bitti' → done; 'Excel yap', 'çubuk çizelge' → excel; 'telefonumun takvimine ekle' → calendar (.ics dosyası); 'programlarım' → list; 'programı sil' → remove. Süreleri kullanıcı söyler: söylemediği işi ve süreyi uydurma, sor. "
        "Tek bir teslim tarihi için deadlines."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "make | show | delay | change | done | excel | calendar | list | remove"},
        "name": {"type": "STRING", "description": "Programın adı: 'Villa kaba inşaat' (tek program varsa boş kalabilir)"},
        "start": {"type": "STRING", "description": "make: ilk gün YYYY-AA-GG (boş: bugün); change: işin en erken başlayacağı gün"},
        "tasks": {"type": "ARRAY", "description": "make: işler, söylenen sırayla. Hiçbirinde after yoksa hepsi sırayla yapılır.", "items": {"type": "OBJECT", "properties": {
            "name": {"type": "STRING"}, "days": {"type": "NUMBER", "description": "kaç İŞ günü"},
            "after": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "hangi işler bitince başlar; aynı anda yapılanlar için aynı iş"},
            "wait": {"type": "INTEGER", "description": "bittikten sonra beklenen TAKVİM günü (beton prizi, kuruma)"},
            "start": {"type": "STRING", "description": "bundan önce başlayamaz (YYYY-AA-GG)"}}, "required": ["name", "days"]}},
        "task": {"type": "STRING", "description": "delay / change / done: hangi iş"},
        "days": {"type": "NUMBER", "description": "delay: kaç iş günü gecikti; change: yeni süresi"},
        "after": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "change: artık hangi işlerden sonra"},
        "week": {"type": "INTEGER", "description": "haftada kaç gün çalışılıyor: 5, 6 ya da 7 (varsayılan 6)"},
        "land": {"type": "STRING", "description": "tr | kktc (boş: yaşadığın yer)"},
    }, "required": ["action"]},
}


def _d(day) -> str:
    return f"{day.day:02d}.{day.month:02d}.{day.year}"


def _tell(plan: dict, rows: list[dict], today) -> str:
    from core import workdays as wd
    end = max(r["end"] for r in rows)
    lines = [f"{plan['name']}: {_d(min(r['begin'] for r in rows))} – {_d(end)} (haftada {plan['week']} gün, {wd.LANDS[plan['land']]} tatilleri atlandı)."]
    for r in rows:
        state = " ✓ bitti" if r["done"] else " ← şimdi" if r["begin"] <= today <= r["end"] else ""
        lines.append(f"  {r['name']}: {_d(r['begin'])} – {_d(r['end'])}, {r['days']} gün" + ("" if r["done"] else ", gecikirse bitiş kayar" if r["critical"] else f", {r['slack']} iş günü payı var") + state)
    late = [r["name"] for r in rows if not r["done"] and r["end"] < today]
    if late:
        lines.append("Bitmiş olması gerekirdi, bitti denmedi: " + ", ".join(late[:8]) + ".")
    if note := wd.doubt(min(r["begin"] for r in rows), end):
        lines.append(note)
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from datetime import date

        from core import work_programme as wp, workdays as wd
        from core.deadlines import parse_day
        from core.turkish import day as day_said, number, pick
        from plugins.calendar_days import _land, _week
        p = parameters if isinstance(parameters, dict) else {}
        action, today = str(p.get("action") or "show").strip().lower(), date.today()
        name = " ".join(str(p.get("name") or "").split())[:80]

        def day_of(said):
            said = str(said or "").strip()[:60]
            return (parse_day(said) or day_said(said, today)) if said else None

        def shown(plan, rows, before="") -> str:
            text = before + _tell(plan, rows, today)
            if player is not None and callable(getattr(player, "show_content", None)):
                player.show_content("İŞ PROGRAMI", text)
            return text
        with wp._lock:
            plans = wp.load()
            if action == "make":
                start = day_of(p.get("start")) or (today if not p.get("start") else None)
                if start is None:
                    return f"“{p.get('start')}” hangi gün, anlayamadım."
                tasks = p.get("tasks") if isinstance(p.get("tasks"), list) else []
                tasks = [{**t, "start": d.isoformat() if (d := day_of(t.get("start"))) else ""} if isinstance(t, dict) else t for t in tasks]
                rows = wd.tidy(tasks)
                name = name or "İş programı"
                old = next((n for n in plans if wd_fold(n) == wd_fold(name)), None)
                if old:                                                  # not written over in silence
                    k = 2
                    while any(wd_fold(n) == wd_fold(f"{name} {k}") for n in plans):
                        k += 1
                    name = f"{name} {k}"
                plan = {"name": name, "start": start.isoformat(), "week": _week(p, 6), "land": _land(p), "tasks": rows}
                done = wp.days_of(plan)
                wp.save({**plans, name: plan})
                chained = not any(isinstance(t, dict) and (t.get("after") or t.get("start")) for t in tasks) and len(rows) > 1
                return shown(plan, done, (f"“{old}” duruyor; bunu “{name}” adıyla yazdım.\n" if old else "") + ("İşleri söylediğin sırayla, birbiri ardına koydum.\n" if chained else ""))
            if action == "list":
                return "\n".join(f"{n}: {_d(max(r['end'] for r in wp.days_of(x)))} biter, {sum(t['done'] for t in x['tasks'])}/{len(x['tasks'])} iş bitti" for n, x in plans.items()) or "Kayıtlı iş programı yok."
            if action not in ("show", "delay", "change", "done", "excel", "calendar", "remove"):
                return "make, show, delay, change, done, excel, calendar, list ya da remove."
            if not plans:
                return "Kayıtlı iş programı yok. İşleri ve kaçar gün süreceklerini söyle, kurayım."
            hits = pick(name, list(plans)) if name else list(plans)
            if len(hits) != 1:
                return ("Hangi program? " if hits else f"“{name}” adında program yok. Olanlar: ") + ", ".join(hits or plans) + "."
            plan = plans[hits[0]]
            if action == "show":
                return shown(plan, wp.days_of(plan))
            if action == "excel":
                from actions.file_controller import _get_documents
                return f"{len(plan['tasks'])} iş çizelgeye yazıldı. Dosya: {wp.write_xlsx(plan, _get_documents() / 'FRIDAY' / 'İş programı')}"
            if action == "calendar":
                from core import calendar_file as cf
                return cf.hand_out([cf.Event(r["name"], r["begin"], r["end"] if r["end"] > r["begin"] else None, note=f"{plan['name']}, {r['days']} iş günü" + ("; gecikirse bitiş kayar" if r["critical"] else ""))
                                    for r in wp.days_of(plan) if not r["done"]], plan["name"])
            if action == "remove":
                wp.save({n: x for n, x in plans.items() if n != plan["name"]})
                return f"“{plan['name']}” silindi."
            said = " ".join(str(p.get("task") or "").split())[:80]
            found = pick(said, plan["tasks"], lambda t: t["name"]) if said else []
            exact = [t for t in found if wd_fold(t["name"]) == wd_fold(said)]
            found = exact or found
            if len(found) != 1:
                return "Hangi iş? " + ", ".join(t["name"] for t in (found or plan["tasks"])[:20]) + "."
            before = wp.days_of(plan)
            t = dict(found[0])
            n = p.get("days") if isinstance(p.get("days"), (int, float)) and not isinstance(p.get("days"), bool) else number(str(p.get("days") or ""))
            if action == "done":
                t["done"] = True
            elif action == "delay":
                if n is None or not -1500 < n < 1500 or t["days"] + n < 1:
                    return f"{t['name']} kaç iş günü gecikti?"
                t["days"] += int(n + (0.999 if n > 0 else 0))
            else:
                if n is None and "after" not in p and not p.get("start"):
                    return "Süresi mi değişsin, sırası mı, başlangıcı mı?"
                if n is not None:
                    t["days"] = n
                if "after" in p:
                    t["after"] = p["after"] if isinstance(p["after"], list) else [p["after"]]
                if p.get("start"):
                    day = day_of(p["start"])
                    if day is None:
                        return f"“{p['start']}” hangi gün, anlayamadım."
                    t["start"] = day.isoformat()
            new = {**plan, "tasks": [t if x["name"] == t["name"] else x for x in plan["tasks"]]}
            new["tasks"] = wd.tidy([{**x, "start": x["start"] or plan["start"]} for x in new["tasks"]])
            rows = wp.days_of(new)
            wp.save({n: new if n == plan["name"] else x for n, x in plans.items()})
            if action == "done":
                rest = [r["name"] for r in rows if not r["done"]]
                return f"{t['name']} bitti olarak yazıldı. " + (f"Kalan: {', '.join(rest[:6])}." if rest else "Program tamamlandı.")
            a, b = max(r["end"] for r in before), max(r["end"] for r in rows)
            moved = f"Bitiş {_d(a)} yerine {_d(b)}." if a != b else f"Bitiş değişmedi: {_d(b)}."
            return shown(new, rows, moved + "\n")
    except (ValueError, OverflowError) as exc:
        return f"Programı kuramadım: {exc}."
    except Exception as exc:
        return f"error: iş programı: {exc}"


def wd_fold(text: str) -> str:
    from core.turkish import fold
    return fold(text)
