"""
The user's own ledger of what was spent: by day, category and project. Kept only on this computer, in kuruş, never in the shared memory.

Every total is added up here, from what was entered; currencies are never mixed or converted.
"""
from __future__ import annotations

import re
import threading
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path

CURRENCIES = {"TRY": "TL", "USD": "USD", "EUR": "EUR", "GBP": "GBP"}
MOST = 10_000_000_00
_COIN = {"TRY": ("tl", "lira", "liraya", "try", "₺"), "USD": ("dolar", "dolara", "usd", "$"), "EUR": ("euro", "avro", "eur", "€"), "GBP": ("sterlin", "gbp", "pound", "£")}
# what was bought → the category it is counted under, when the user named none
CATEGORIES = {
    "Market": "market bakkal manav kasap migros bim sok a101 carrefour lemar sut ekmek alisveris", "Yemek": "yemek kahve cay kafe restoran lokanta doner pizza kahvalti ogle aksam tatli",
    "Ulaşım": "benzin mazot yakit taksi otobus dolmus ucak bilet otopark kopru metro ulasim bensin", "Fatura": "fatura elektrik su dogalgaz internet telefon kira aidat abonelik",
    "Malzeme": "celik demir beton cimento tugla kum cakil ahsap kereste boya seramik karo fayans cam kapi pencere parke alcipan malzeme vida civi maket karton kagit",
    "İşçilik": "iscilik usta kalip kalipci yevmiye montaj nakliye", "Ofis": "ofis baski ploter pafta cikti toner kirtasiye kalem yazici plotter lisans",
    "Sağlık": "saglik ilac eczane doktor dis hastane muayene", "Eğlence": "eglence sinema konser oyun netflix spotify tiyatro"}
_lock = threading.RLock()


def _path() -> Path:
    from core.identity import data_home
    return data_home() / "giderler.json"


def load() -> dict:
    from core import statefile
    must = statefile.Must
    data = statefile.read(_path(), {}, {"items": [{"id": must(""), "day": must(""), "kurus": must(0), "currency": "TRY", "what": "", "category": "Diğer", "project": ""}],
                                        "limits": {"*": 0},
                                        "monthly": [{"what": must(""), "kurus": must(0), "dom": must(1), "last": must(""), "currency": "TRY", "category": "Diğer", "project": ""}]})
    return {"items": [i for i in data["items"] if re.fullmatch(r"\d{4}-\d\d-\d\d", i["day"])], "limits": data["limits"],
            "monthly": [m for m in data["monthly"] if 1 <= m["dom"] <= 31 and re.fullmatch(r"\d{4}-\d\d", m["last"])]}


def _save(data: dict) -> None:
    from core import statefile
    if not statefile.write(_path(), data):
        raise OSError("gider defteri yazılamadı")


def _plainly(text: str) -> str:
    """Folded, the coin in its bare form and without "yaklaşık": "850 Türk Lirası'nı" → "850 lira"."""
    from core.turkish import fold
    t = re.sub(r"['’][a-z]{1,5}\b", "", fold(text))
    t = re.sub(r"\bturk lira", "lira", re.sub(r"(?<=\d),-+(?=\s|$)", "", t))
    t = re.sub(r"\b(?:yaklasik(?: olarak)?|asagi yukari|civari|civarinda|falan|filan|toplam|toplamda|tam)\b", " ", t)
    t = re.sub(r"(?<=\d)(?=(?:tl|lira|try|dolar|euro|avro|usd|eur|sterlin|gbp|kurus)\b)", " ", t)
    t = re.sub(r"\b(lira|dolar|euro|avro|sterlin|pound)(?:s?[iu](?:n[iau]?)?|y[aeiu]|[aeu]|l[iu]k|[dt][ae]n?)\b", r"\1", t)
    return " ".join(t.split())


def kurus(value) -> int | None:
    """1.250,50 · 1250.5 · 1250 → 125050 · 125050 · 125000. None when it is not a sum above zero."""
    from core.turkish import number
    whole = _plainly(str(value if value is not None else ""))
    if m := re.fullmatch(r"(?:(.+?) ?(?:lira|tl|try|₺) )?(\S.*?) ?kurus(?:luk|a|u)?", whole):         # "150 lira 50 kuruş", "50 kuruş"
        rest, small = kurus(m[1]) if m[1] else 0, number(m[2])
        return rest + int(small) if rest is not None and small is not None and small == int(small) and 0 < small < 100 else None
    t = re.sub(r"[^\d.,-]", "", whole)
    said = " ".join(w for w in whole.replace("₺", " ").split() if not any(w in words for words in _COIN.values()))
    if re.search(r"[a-z]", said):                                  # "iki bin", "2 bin 500 lira": read as words, or asked
        n = number(said)
        return round(n * 100) if n and 0 < n * 100 <= MOST else None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{1,2})?", t):
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3},\d{3}", t):
        return None                                                # 12,500: twelve and a half, or twelve thousand five hundred? asked, not guessed
    elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d{1,2})?", t):
        t = t.replace(",", "")
    t = t.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        return None
    whole, _, part = t.partition(".")
    n = int(whole) * 100 + int((part + "00")[:2]) + (1 if len(part) > 2 and part[2] >= "5" else 0)
    return n if 0 < n <= MOST else None


def coin_of(text: str) -> str:
    """The currency said beside the sum ("20 dolar", "15€"); "" when none is."""
    said = re.sub(r"[\d.,]+", " ", _plainly(str(text or ""))).replace("'", " ").split()
    return next((code for code, words in _COIN.items() if any(w in words for w in said)), "")


def category_of(what: str, category: str = "") -> str:
    """The category meant: the one named, in its usual spelling, else what the thing itself says ("bim" → Market)."""
    from core.turkish import alike, find
    from core.turkish import fold as plain
    if category:
        hit = find(category, [*CATEGORIES, "Diğer"])
        return hit[0] if len(hit) == 1 else category
    words = plain(what).split()
    return next((name for name, about in CATEGORIES.items() if any(alike(w, a) for w in words for a in about.split())), "")


def tl(n: int, currency: str = "TRY") -> str:
    whole = f"{n // 100:,}".replace(",", ".")
    return f"{whole}{f',{n % 100:02d}' if n % 100 else ''} {CURRENCIES.get(currency, currency)}"


def add(amount: int, what: str, category: str = "", project: str = "", day: date | None = None, currency: str = "TRY") -> dict:
    item = {"id": uuid.uuid4().hex[:8], "day": (day or date.today()).isoformat(), "kurus": amount, "currency": currency, "what": what[:120],
            "category": category[:40] or "Diğer", "project": project[:60]}
    with _lock:
        data = load()
        data["items"].append(item)
        _save(data)
    return item


def remove(item_id: str) -> None:
    with _lock:
        data = load()
        data["items"] = [i for i in data["items"] if i.get("id") != item_id]
        _save(data)


def _month_after(month: str) -> str:
    y, m = int(month[:4]), int(month[5:])
    return f"{y + m // 12}-{m % 12 + 1:02d}"


def set_monthly(what: str, amount: int | None, category: str = "", project: str = "", dom: int = 1, currency: str = "TRY", today: date | None = None) -> bool:
    """Rent, a subscription: written down by itself on its day every month. amount None ends it; False when there was none."""
    today = today or date.today()
    with _lock:
        data = load()
        old = next((m for m in data["monthly"] if fold(m["what"]) == fold(what)), None)
        if amount is None:
            if old is None:
                return False
            data["monthly"].remove(old)
        else:
            # from its next day on: what was already paid this month is the user's to say
            this = today.isoformat()[:7]
            last = old["last"] if old else this if today.day > dom else f"{today.year - (today.month == 1)}-{(today.month - 2) % 12 + 1:02d}"
            new = {"what": what[:120], "kurus": amount, "currency": currency, "category": category[:40] or "Diğer", "project": project[:60], "dom": dom, "last": last}
            data["monthly"] = [m for m in data["monthly"] if m is not old] + [new]
        _save(data)
    return True


def settle(today: date | None = None) -> int:
    """Write down the monthly ones whose day has come since the last look."""
    import calendar
    today, n = today or date.today(), 0
    with _lock:
        data = load()
        for m in data["monthly"]:
            month = _month_after(m["last"])
            while month <= today.isoformat()[:7]:
                y, mo = int(month[:4]), int(month[5:])
                day = date(y, mo, min(m["dom"], calendar.monthrange(y, mo)[1]))
                if day > today:
                    break
                data["items"].append({"id": uuid.uuid4().hex[:8], "day": day.isoformat(), **{k: m[k] for k in ("kurus", "currency", "what", "category", "project")}})
                m["last"], month, n = month, _month_after(month), n + 1
        if n:
            _save(data)
    return n


def against_last_month(items: list[dict], today: date | None = None) -> str:
    """This month so far beside last month up to the same day, in lira; "" when last month has nothing."""
    today = today or date.today()
    before = f"{today.year - (today.month == 1)}-{(today.month - 2) % 12 + 1:02d}"
    now = totals([i for i in items if i["day"][:7] == today.isoformat()[:7]]).get("TRY", 0)
    then = totals([i for i in items if i["day"][:7] == before and int(i["day"][8:]) <= today.day]).get("TRY", 0)
    if not then:
        return ""
    change = round((now / then - 1) * 100)
    return f"Geçen ayın bu gününe göre {'aynı' if not change else f'%{abs(change)} ' + ('fazla' if change > 0 else 'az')} ({tl(then)})."


def set_limit(amount: int | None, category: str = "") -> None:
    with _lock:
        data = load()
        if amount is None:
            data["limits"].pop(category, None)
        else:
            data["limits"][category] = amount
        _save(data)


def fold(text: str) -> str:
    from core.library import fold as f
    return f(text)


def pick(items: list[dict], month: str = "", category: str = "", project: str = "", words: str = "") -> list[dict]:
    """month: YYYY-MM or YYYY"""
    from core import turkish
    in_project = {fold(n) for n in turkish.pick(project, {i["project"] for i in items if i["project"]})} if project else set()          # "villanın" for "Villa"
    about = {fold(n) for n in turkish.pick(words, {i["what"] for i in items})} if words else set()
    return sorted((i for i in items if i["day"].startswith(month) and (not category or fold(category) == fold(i["category"])) and
                   (not project or fold(i["project"]) in in_project) and (not words or fold(i["what"]) in about or fold(words) in fold(i["what"]))), key=lambda i: i["day"])


def totals(items: list[dict], by: str = "") -> dict:
    """{currency: kuruş}, or with `by` {(value, currency): kuruş}"""
    out: dict = defaultdict(int)
    for i in items:
        out[(i[by] or "—", i["currency"]) if by else i["currency"]] += i["kurus"]
    return dict(out)


def sums(items: list[dict]) -> str:
    return " + ".join(tl(n, c) for c, n in sorted(totals(items).items(), key=lambda t: t[0] != "TRY")) or "0 TL"


def over(data: dict, month: str, category: str) -> list[str]:
    """What the month's limits say after an entry in this category (TL only)."""
    out = []
    for name in ("", category):
        limit = next((v for k, v in data["limits"].items() if fold(k) == fold(name)), None)
        if limit:
            spent = totals(pick(data["items"], month, category=name)).get("TRY", 0)
            if spent > limit:
                out.append(f"{name or 'Aylık'} sınırı {tl(spent - limit)} aşıldı")
            elif spent * 10 >= limit * 8:
                out.append(f"{name or 'Aylık'} sınırına {tl(limit - spent)} kaldı")
    return out


def write_xlsx(items: list[dict], folder: Path, title: str) -> Path:
    from openpyxl import Workbook

    from core.office_text import printable
    from core.office_text import sheet as finish
    from core.survey import _free
    items = printable(items)
    book = Workbook()
    s = book.active
    s.title = "Giderler"
    s.append(["Gün", "Ne", "Kategori", "Proje", "Tutar", "Para"])
    for i in items:
        s.append([date.fromisoformat(i["day"]), i["what"], i["category"], i["project"], i["kurus"] / 100, CURRENCIES.get(i["currency"], i["currency"])])
        for c in (2, 3, 4):
            s.cell(s.max_row, c).data_type = "s"                   # a name that begins with "=" is text, not a formula
        s.cell(s.max_row, 1).number_format, s.cell(s.max_row, 5).number_format = "dd.mm.yyyy", "#,##0.00"
    last = s.max_row
    t = book.create_sheet("Özet")
    t.append(["Kategori", "Para", "Toplam"])
    for name, cur in sorted(totals(items, "category")):
        t.append([name, CURRENCIES.get(cur, cur), None])
        n = t.max_row
        t.cell(n, 1).data_type = "s"
        t.cell(n, 3).value = f"=SUMIFS(Giderler!E2:E{last},Giderler!C2:C{last},A{n},Giderler!F2:F{last},B{n})"
        t.cell(n, 3).number_format = "#,##0.00"
    for sheet, widths in ((s, (12, 34, 18, 22, 14, 8)), (t, (22, 8, 16))):
        finish(sheet, widths)
    path = _free(folder, re.sub(r"[^\w-]+", "-", f"Giderler-{title}").strip("-"), ".xlsx")
    book.save(path)
    return path
