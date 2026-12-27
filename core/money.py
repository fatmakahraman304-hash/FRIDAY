"""Gold and silver by the gram, and how a rate has moved. Free services, no key: gold-api.com (ounce, USD), Frankfurter (ECB days)."""
from __future__ import annotations

import urllib.parse
from datetime import date, timedelta

OUNCE = 31.1034768
METALS = {"altin": ("XAU", "gram altın"), "gold": ("XAU", "gram altın"), "xau": ("XAU", "gram altın"), "gumus": ("XAG", "gram gümüş"), "silver": ("XAG", "gram gümüş"), "xag": ("XAG", "gram gümüş")}
# pieces struck in Turkey: weight in grams × 22 carat
COINS = {"ceyrek": ("çeyrek altın", 1.754), "yarim": ("yarım altın", 3.508), "tam altin": ("tam altın", 7.016), "cumhuriyet": ("cumhuriyet altını", 7.216), "resat": ("reşat altını", 7.216)}
PERIODS = {"hafta": 7, "week": 7, "ay": 30, "month": 30, "yil": 365, "year": 365}


def metal_of(*said) -> str:
    from core.turkish import fold
    t = fold(" ".join(str(s or "") for s in said))
    return next((code for w, (code, _n) in METALS.items() if w in t), "XAU" if any(w in t for w in COINS) else "")


def metal(said: str, amount: float, target: str = "TRY") -> str:
    from core import open_data as od
    from core.turkish import fold
    code, t = metal_of(said), fold(said)
    ounce = float(od._get(f"https://api.gold-api.com/price/{code}")["price"])
    if not 1 < ounce < 1e6:
        raise od.BadAnswer(od.BadAnswer.TEXT)
    rate = 1.0 if target == "USD" else float(od._get("https://api.frankfurter.dev/v1/latest?" + urllib.parse.urlencode({"base": "USD", "symbols": target}))["rates"][target])
    gram = ounce / OUNCE * rate
    coin = next(((n, g) for w, (n, g) in COINS.items() if w in t), None) if code == "XAU" else None
    unit, each = (coin[0], gram * coin[1] * 22 / 24) if coin else (next(n for c, n in METALS.values() if c == code), gram)
    count = "" if amount == 1 else od._money(amount) + " "
    return (f"{count}{unit} ≈ {od._money(round(each * amount, 2))} {target} (dünya fiyatı: ons {od._money(round(ounce, 2))} USD). "
            + ("İçindeki altının değeri bu; kuyumcu işçilik ve makas ekler, satışta daha yüksektir." if coin else "Kapalıçarşı ve kuyumcu fiyatı bundan biraz ayrılır."))


def moved(base: str, target: str, said: str, today: date | None = None) -> str:
    """"dolar bu ay ne kadar arttı": first and last day of the stretch, the change, the highest and the lowest."""
    from core import open_data as od
    from core import turkish as tr
    today, t = today or date.today(), tr.fold(said)
    n = tr.number(t.split()[0]) if t.split() and tr.number(t.split()[0]) else 1
    days = next((d for w, d in PERIODS.items() if w in t), 0)
    first = today - timedelta(days=int(days * n)) if days else tr.day(said, today, past=True)
    if first is None or not date(1999, 1, 4) <= first < today:
        return "status=ask Hangi süre için? hafta, ay, yıl ya da bir tarih."
    js = od._get(f"https://api.frankfurter.dev/v1/{first.isoformat()}..{today.isoformat()}?" + urllib.parse.urlencode({"base": base, "symbols": target}))
    line = [(d, float(v[target])) for d, v in sorted((js.get("rates") or {}).items()) if target in v]
    if len(line) < 2:
        return "Bu aralık için kur bulunamadı."
    (d0, a), (d1, b) = line[0], line[-1]
    change = (b / a - 1) * 100

    def say(v):
        return od._money(round(v, 4 if v < 1 else 2)) if v >= 1 else f"{v:.4f}".replace(".", ",")

    def dmy(d):
        return f"{d[8:]}.{d[5:7]}.{d[:4]}"
    top, low = max(line, key=lambda x: x[1]), min(line, key=lambda x: x[1])
    way = "değişmedi" if abs(change) < 0.05 else f"%{abs(change):.1f} {'arttı' if change > 0 else 'düştü'}".replace(".", ",")
    return (f"1 {base}: {dmy(d0)} {say(a)} {target}, {dmy(d1)} {say(b)} {target}; {way}. En yüksek {say(top[1])} ({dmy(top[0])}), en düşük {say(low[1])} ({dmy(low[0])}). Avrupa Merkez Bankası günlük kurları.")
