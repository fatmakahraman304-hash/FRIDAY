"""How people say days, clocks, amounts and names in Turkish, read once for every tool.

"Haftaya cuma", "sabah dokuz buçuk", "iki bin beş yüz", "yarım saat", "%30", "3 metre": the model sometimes passes the
words on as they were said, and each tool used to understand a different part of them. Everything here answers None
when it is not sure; the tool then asks. Nothing is guessed.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

MONTHS = ("ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik")
DAYS = ("pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar")
_ONES = {"sifir": 0, "bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
_TENS = {"on": 10, "yirmi": 20, "otuz": 30, "kirk": 40, "elli": 50, "altmis": 60, "yetmis": 70, "seksen": 80, "doksan": 90}
_BIG = {"bin": 1000, "milyon": 10 ** 6, "milyar": 10 ** 9}


def fold(text) -> str:
    """Lower case without marks: "ÇEKME", "çekme" and "cekme" are one word."""
    t = str(text or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).split())


def lower(text) -> str:
    """"TOPLANTI" → "toplantı" (str.lower() writes "toplanti")."""
    return str(text or "").replace("İ", "i").replace("I", "ı").lower()


def upper(text) -> str:
    """"film" → "FİLM" (str.upper() writes "FILM", which is another word's spelling)."""
    return str(text or "").replace("i", "İ").replace("ı", "I").upper()


# ── numbers ──────────────────────────────────────────────────────────────────
def _digits(t: str) -> float | None:
    """1250 · 1.250 · 1.250,50 · 3,5 · 3.5 (a dot before exactly three digits is a thousand here; "12,500" is unclear)."""
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", t):
        return float(t.replace(".", "").replace(",", "."))
    if re.fullmatch(r"-?[1-9]\d{0,2},\d{3}", t):
        return None
    if re.fullmatch(r"-?\d+([.,]\d+)?", t):
        return float(t.replace(",", "."))
    return None


_JOINED = "(?:sifir|bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz|onbir|on|yirmi|otuz|kirk|elli|altmis|yetmis|seksen|doksan|yuz|bin|milyon|milyar|bucuk)"


def _apart(t: str) -> str:
    """"sekizyüzelli" and "5bin" are written together as often as apart."""
    t = re.sub(r"(?<=\d)(?=(?:bin|milyon|milyar|bucuk)\b)", " ", t)
    return " ".join(" ".join(re.findall(_JOINED, w)).replace("onbir", "on bir") if len(w) > 3 and re.fullmatch(f"{_JOINED}+", w) else w for w in t.split())


def _words(t: str) -> float | None:
    """"iki bin beş yüz", "2 bin", "1,5 milyon", "yüz elli", "dokuz buçuk", "binbeşyüz", "yarım milyon"."""
    total, part, seen, half = 0.0, 0.0, False, False
    t = re.sub(r"^yarim (?=milyon|milyar)", "0,5 ", _apart(t))
    for i, w in enumerate(t.split()):
        if half:
            return None
        n = _digits(w)
        if n is not None:
            if part:
                return None
            part = n
        elif w in _ONES:
            if part % 10:
                return None
            part += _ONES[w]
        elif w in _TENS:
            if part % 100:
                return None
            part += _TENS[w]
        elif w == "yuz":
            if part >= 10:
                return None
            part = (part or 1) * 100
        elif w in _BIG:
            total += (part or 1) * _BIG[w]
            part = 0.0
        elif w == "bucuk" and seen:
            after = t.split()[i + 1:i + 2]
            if after and after[0] in _BIG and part and part < 1000:          # "bir buçuk milyon"
                part += 0.5
            else:
                half = True
        else:
            return None
        seen = True
    if not seen:
        return None
    if half and not part and total:                        # "iki bin buçuk" is not said
        return None
    return total + part + (0.5 if half else 0)


def number(text) -> float | None:
    """A number said or written, alone: "%30", "yüzde otuz", "3,5", "iki bin", "yarım". Anything beside it → None."""
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    t = re.sub(r"^(?:%\s*|yuzde\s+)|\s*%$", "", fold(text)).strip()
    if t in ("yarim", "yari", "yarisi"):
        return 0.5 if t == "yarim" and not str(text).strip().startswith("%") else None
    if m := re.fullmatch(r"eksi (.+)", t):
        n = number(m[1])
        return -n if n is not None else None
    if m := re.fullmatch(r"(.+) (?:virgul|nokta) ((?:sifir )*)(.+)", t):      # "uc virgul bes" 3.5, "bir nokta sifir bes" 1.05
        whole, rest = number(m[1]), number(m[3])
        if whole is None or rest is None or whole != int(whole) or rest != int(rest) or not 0 <= rest < 1000 or whole < 0:
            return None
        return float(f"{int(whole)}.{'0' * m[2].count('sifir')}{int(rest)}")
    return _digits(t) if _digits(t) is not None else _words(t)


_TOP = r"\b(?:sonuna(?: kadar)?|maksimum\w*|max|full?\w*|tam gu[cç]\w*|en (?:yukse[kg]|ust|son|fazla|cok)\w*)\b"
_NO_AMOUNT = {"parca", "tik", "kademe", "seviye", "kat", "sey", "miktar", "az", "iki", "nebze"}


def level(text) -> tuple[int, bool] | None:
    """How far something is turned up or down, and whether it is to go there: "yüzde otuz beşe" (35, True), "on" (10, False),
    "yarıya" (50, True), "sonuna kadar" (100, True). None: no amount was said ("biraz", "bir tık")."""
    t = re.sub(r"\byuzde\b|%", " ", fold(text))
    words = t.split()
    if {"yari", "yarisi", "yarisina", "yariya", "yarida"} & set(words):
        return 50, True
    if re.search(_TOP, t):
        return 100, True
    for size in range(min(4, len(words)), 0, -1):
        for i in range(len(words) - size + 1):
            said, after = " ".join(words[i:i + size]), words[i + size:i + size + 1]
            n, to = number(said), False
            for end in (r"['’]?y?[ae]$", r"['’]?[dt][ae]$") if n is None else ():
                bare = re.sub(r"dord$", "dort", re.sub(end, "", said))
                n, to = number(bare) if n is None and bare != said else n, True
            if n is not None and not (said in ("bir", "iki", "uc") and after and after[0] in _NO_AMOUNT):
                return int(round(n)), to
    return None


_NTH = ("birinci", "ikinci", "ucuncu", "dorduncu", "besinci", "altinci", "yedinci", "sekizinci", "dokuzuncu", "onuncu")


VAGUE = {"biraz", "azicik", "biraz daha", "az", "az biraz", "hafif", "hafifce", "bir tik", "bir parca", "bir kademe", "a bit", "a little"}


def nth(text, count: int = 0) -> int | None:
    """Which one in a list: "ikinci", "ikincisini", "3.", "5'inci", "sonuncu" (with the list's length). None: no place was said."""
    t = re.sub(r"['’]", "", fold(text)).strip()
    t = re.sub(r"\s+(?:sirada\w*|madde\w*|numara\w*|olan\w*|kural\w*|resim|resmi|not\w*|hatirlatma\w*)$", "", t)
    if m := re.fullmatch(r"(\d{1,3})\s*(?:\.|inci|nci|uncu|ncu|numara\w*)?(?:si|sini|yi|yu|i|u)?", t):
        return int(m[1])
    for i, word in enumerate(_NTH, 1):
        if t == word or t.startswith(word) and len(t) - len(word) <= 5 and " " not in t:                  # "ikinci kat" is a thing, not a place
            return i
    if t in ("ilk", "ilki", "ilkini", "bastaki"):
        return 1
    return count or None if re.fullmatch(r"son(?:uncu(?:su|sunu|yu)?|daki(?:ni)?)?", t) else None


_TIME_UNITS = {"saniye": 1, "sn": 1, "dakika": 60, "dk": 60, "saat": 3600, "sa": 3600, "gun": 86400, "hafta": 604800}
_LENGTHS = {"mm": 0.001, "milim": 0.001, "milimetre": 0.001, "cm": 0.01, "santim": 0.01, "santimetre": 0.01, "m": 1.0, "metre": 1.0, "mt": 1.0, "km": 1000.0, "kilometre": 1000.0}


def _measured(text, units: dict) -> float | None:
    """"bir buçuk saat", "1 saat 20 dakika", "4,20 m" in the units' own base. None when a word is left over."""
    t = re.sub(r"(\d)([a-z])", r"\1 \2", fold(text).replace("'", " "))
    out, words, any_unit, last = 0.0, [], False, 0.0
    for w in t.split():
        w = re.sub(r"(?<=\w{2})l[iu][kg](?:[iu](?:n[ae])?|[ae]|t[ae]n?)?$", "", w)                      # "on dakikalık", "bir saatliğine"
        base = next((u for u in (w, *(w[:-n] for n in (2, 3, 4) if len(w) > n + 1)) if u in units), None) if w not in units else w
        if base is None:
            words.append(w)
            continue
        said = " ".join(words)
        n = None if not said else 0.5 if said == "yarim" else 0.25 if said == "ceyrek" else number(said)
        if n is None:
            return None
        out, words, any_unit, last = out + n * units[base], [], True, units[base]
    if words and any_unit and (n := number(" ".join(words))) is not None and n == int(n):
        if units is _LENGTHS and last == 1.0 and 10 <= n <= 99:                 # "iki metre seksen" is 2,80
            return out + n / 100
        if units is _TIME_UNITS and last == 3600 and 1 <= n <= 59:              # "bir saat yirmi"
            return out + n * 60
    return out if any_unit and not words else None


def duration(text) -> float | None:
    """Seconds: "yarım saat" 1800, "1 saat 20 dakika" 4800, "çeyrek saat" 900."""
    return _measured(text, _TIME_UNITS)


def metres(text) -> float | None:
    return _measured(text, _LENGTHS)


# ── days ─────────────────────────────────────────────────────────────────────
def _date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _coming(month: int, d: int, today: date, past: bool) -> date | None:
    """A day without its year: the next time it comes (29 February may be years away), or the last time when it is about the past."""
    for i in range(9):
        got = _date(today.year + (-i if past else i), month, d)
        if got and (got <= today if past else got >= today):
            return got
    return None


def _month_ahead(today: date, n: int, d: int) -> date | None:
    m = today.month - 1 + n
    return _date(today.year + m // 12, m % 12 + 1, d)


_ENDING = r"(?:s?[iu](?:n(?:d[ae](?:n|ki)?|[aeiu])?)?|y?[aeiu]|[dt][ae]n?|[iu]?nc[iu](?:s[iu](?:n(?:d[ae]|[ae])?)?)?)?"        # 5'i, beşinde, altısına, onu, üçte, ikinci
_WEEKDAY_END = "(?:ye|ya|a|e|yi|i|si|nin|in|un|dan|den|daki|deki|ki)?"                # cumaya, salının, pazardan, cumaki
_MONTH_END = "(?:a|e|u|i|in|un|ta|da|de|te|tan|dan|den|ten|taki|daki|deki|teki|[iu]n(?:d)?[ae])?"      # 3 temmuzu, 5 marttaki
_ORDER = ("ilk", "ikinci", "ucuncu", "dorduncu", "besinci")
_NAMED = {"cumhuriyet": "29 ekim", "zafer": "30 agustos", "cocuk": "23 nisan", "genclik": "19 mayis", "isci": "1 mayis"}


def _which_day(said: str) -> int | None:
    """"15", "beşinde", "on beşi", "otuz birine" (folded) → the day of a month."""
    if not (m := re.fullmatch(rf"(.+?){_ENDING}", said)):
        return None
    for cut in range(len(said), m.end(1) - 1, -1):                # the longest number first: in "altisi" six, in "yirmi iki" not "yirmi ik"
        n = number(re.sub(r"dord$", "dort", said[:cut]))
        if n is not None and re.fullmatch(_ENDING, said[cut:]):
            return int(n) if n == int(n) and 1 <= n <= 31 else None
    return None


def _with_year(t: str) -> str | None:
    """"yirmi mart iki bin on yedi" → "yirmi mart 2017"; None when no year stands at the end."""
    m = re.fullmatch(rf"(.*\b(?:{'|'.join(MONTHS)})[a-z]*\b.*?) ((?:iki bin|bin (?:dokuz|sekiz) yuz)\b.*)", t)
    for cut in range(5) if m else ():
        n = number(m[2][:len(m[2]) - cut])
        if n is not None and n == int(n) and 1800 <= n <= 2100 and re.fullmatch(r"(?:y?[aeiu]|[dt][ae](?:n|ki)?)?", m[2][len(m[2]) - cut:]):
            return f"{m[1]} {int(n)}"
    return None


def _beside(t: str, today: date, past: bool) -> date | None:
    """A day said twice ("yirmi dördü salı", "bugün beş mart") is that day when both agree. A number with its ending alone is a day of the month."""
    week = "|".join(sorted(DAYS, key=len, reverse=True))
    if m := re.fullmatch(rf"(.+) ({week}){_WEEKDAY_END}", t):
        got = day(f"ayin {m[1]}" if m[1].isdigit() else m[1], today, past)
        return got if got and DAYS[got.weekday()] == m[2] else None
    if m := re.fullmatch(r"(bugun|yarin|dun) (.+)", t):
        got, other = day(m[1], today), day(m[2], today, past) or day(m[2], today, not past)
        return got if got == other or re.fullmatch(week, m[2]) and DAYS[got.weekday()] == m[2] else None
    if m := re.fullmatch(rf"(bu|gelecek|onumuzdeki) (?:yil|sene) (.*\b(?:{'|'.join(MONTHS)})\b.*)|seneye (.*\b(?:{'|'.join(MONTHS)})\b.*)", t):
        got = day(m[2] or m[3], today, past)
        return _date(today.year + (0 if m[1] == "bu" else 1), got.month, got.day) if got else None
    if m := re.fullmatch(r"(bu|gelecek|onumuzdeki) ay (.+)", t):
        return day(f"{m[1]} ayin {m[2]}", today, past)
    if number(t) is None and re.fullmatch(r"\S+ \S+?s?[iu]|(?:\S+ )?\S+?s?[iu]n(?:d[ae](?:n|ki)?|[ae])", t) and (n := _which_day(t)):
        return day(f"ayin {n}", today, past)
    return None


def _pick_day(days: list, today: date, past: bool) -> date | None:
    """The next of these days, or the last one when it is about the past."""
    days = [d for d in days if d and (d <= today if past else d >= today)]
    return (max if past else min)(days) if days else None


def _feast(t: str, today: date, past: bool) -> date | str | None:
    """"kurban bayramı", "bayramdan sonra", "bayramın ikinci günü", "arife": from the table of core/workdays.py; a year that is not in it → None."""
    if m := re.fullmatch(r"(?:(ramazan|seker|kurban) )?(?:bayram(?:i|in)? )?arife(?:si)?(?:nde|ne|de|ye)?", t):
        name, tail = m[1], "arife"
    elif m := re.fullmatch(r"(?:([a-z]+) )?bayram(?:inin|indan|inda|ina|in|i|dan|da|a)?(?: ([a-z0-9 ]+))?", t):
        name, tail = m[1], m[2] or ""
        if name in _NAMED:
            return None if tail else _NAMED[name]
        if name not in (None, "ramazan", "seker", "kurban"):
            return None
    else:
        return None
    from core.workdays import FEASTS
    after = re.fullmatch(r"sonra(?:si|sinda|sina|ki|ya)?", tail)
    n = -1 if tail == "arife" else 0 if not tail else None if after else next((i for i, w in enumerate(("birinci", *_ORDER[1:4])) if tail == w or w == "birinci" and tail == "ilk"), None)
    if n is None and not after:
        return None
    out = []
    for year in range(today.year - 1, today.year + 3):
        for (month, d), length, names in zip(FEASTS.get(year, ()), (3, 4), (("ramazan", "seker", None), ("kurban", None))):
            if name in names and (n or 0) < length:
                out.append(date(year, month, d) + timedelta(days=length if after else n))
    return _pick_day(out, today, past)


def _said_day(t: str, today: date, past: bool) -> date | str | None:
    """What people say besides the forms day() reads itself: the date, or the same day in one of those forms. web/turkish.js does the same."""
    names, week, was = "|".join(MONTHS), "|".join(sorted(DAYS, key=len, reverse=True)), t
    t = re.sub(r"\b(ocag|aralig)(?=(?:a|i|in)\b)", lambda m: m[1][:-1] + "k", t)
    t = re.sub(rf"\b({names}) ayi(?:nin|nda|na|n)?\b", r"\1", t)
    t = re.sub(r"\bsonu(?:nda|na|ni|nu)\b", "sonu", re.sub(r"\byil ?basi(?:nda|na|ni)?\b", "yilbasi", t))
    fixed = {"yarindan sonra": "obur gun", "yarindan sonraki gun": "obur gun", "yarindan sonraki": "obur gun", "seneye bugun": "1 yil sonra", "yil sonu": "31 aralik", "bu yil sonu": "31 aralik", "yilin son": "31 aralik", "yilbasi": "1 ocak",
             "sevgililer": "14 subat", "kadinlar": "8 mart", "dunya kadinlar": "8 mart", "anneler": "mayisin ikinci pazari", "babalar": "haziranin ucuncu pazari", "ogretmenler": "24 kasim"}
    if t in fixed or t != was:
        return fixed.get(t, t)
    if m := re.fullmatch(r"(.+) (gun|hafta|ay)(?:e|ya|a)", t):               # "iki haftaya"
        return f"{m[1]} {m[2]} sonra" if number(m[1]) is not None else None
    if m := re.fullmatch(rf"(.+) hafta sonra(?:ki)? ({week})(?:ye|ya|a|e|yi|i|si)?", t):
        n = number(m[1])
        return today + timedelta(days=7 * int(n) + DAYS.index(m[2]) - today.weekday()) if n is not None and n == int(n) and 0 < n <= 500 else None
    if m := re.fullmatch(rf"ilk ({week})(?:ye|ya|a|e|yi|i|si)?", t):
        return m[1]
    month = lambda i: [(today.year + k, i) for k in ((-1, 0) if past else (0, 1))]                         # noqa: E731
    if m := re.fullmatch(rf"({names})(?:in|un)? ilk", t):                    # "martin ilk gunu"
        return f"1 {m[1]}"
    if m := re.fullmatch(rf"({names})(?:in|un)? sonu?", t):
        i = MONTHS.index(m[1]) + 1
        return _pick_day([date(y + i // 12, i % 12 + 1, 1) - timedelta(days=1) for y, _m in month(i)], today, past)
    if m := re.fullmatch(rf"(?:({names})(?:in|un)?|(bu |gelecek |onumuzdeki )?ayin) (ilk|birinci|ikinci|ucuncu|dorduncu|besinci|son) ({week})(?:si|i)?(?:nde|nda|ne|na|ni)?", t):
        if m[1]:
            where = month(MONTHS.index(m[1]) + 1)
        else:
            k = today.year * 12 + today.month - 1 + (1 if m[2] and m[2] != "bu " else 0)
            where = [(j // 12, j % 12 + 1) for j in ((k,) if m[2] or past else (k, k + 1))]
        out = []
        for y, mo in where:
            hits = [d for d in (_date(y, mo, i) for i in range(1, 32)) if d and DAYS[d.weekday()] == m[4]]
            i = -1 if m[3] == "son" else 0 if m[3] == "birinci" else _ORDER.index(m[3])
            out.append(hits[i] if i < len(hits) else None)
        return _pick_day(out, today, past)
    if m := re.fullmatch(rf"({names})(?:in|un)? (.+?)(?: (\d{{4}}))?", t):                 # "martın biri", "mart 1"
        n = _which_day(m[2])
        return f"{n} {m[1]}" + (f" {m[3]}" if m[3] else "") if n else None
    if m := re.fullmatch(rf"([a-z ]+?) ((?:{names}).*)", t):                                # "yirmi üç nisan"
        n = _which_day(m[1])
        return f"{n} {m[2]}" if n and number(m[1]) is not None else None
    if m := re.fullmatch(r"((?:bu |gelecek |onumuzdeki )?ayin) (.+)", t):
        n = _which_day(m[2])
        return f"{m[1]} {n}" if n else None
    return _feast(t, today, past)


def day(text, today: date | None = None, past: bool = False) -> date | None:
    """The day meant: ISO, 15.01.2027, 15 Ocak, cuma, haftaya cuma, yarın, 3 gün sonra, gelecek ayın 5'i, ayın 15'i, ay sonu.

    past: it is about something that happened ("cuma günü harcadım"): a bare day name or date is the last one, not the next.
    """
    today = today or date.today()
    t = fold(text)
    if m := re.fullmatch(r"(\d{1,2})['’]?(?:s?[iu]|s?[iu]n(?:d[ae](?:n|ki)?|[ae]))", t):                                   # "15'i", "24'ünde"
        return day(f"ayin {m[1]}", today, past)
    t = re.sub(r"(?<=\d)['’][a-z]{1,6}\b", "", t)
    t = re.sub(r"['’](?:i|si|u|un|in|nin|unun|sinin|e|a|ye|ya|de|da|te|ta|den|dan|ine|una|daki|deki|taki|teki)\b", "", t).strip(" .")
    t = re.sub(r"\bbugun(?:ku|ki|un|u|e|den)\b", "bugun", re.sub(r"\bdun(?:ku|ki|un|u|e|den)\b", "dun", re.sub(r"\byarin(?:ki|in|i|a|dan(?! sonra))\b", "yarin", t)))
    t = re.sub(r"^(?:bundan|bugun(?:den)?|su andan|simdiden)(?: itibaren| baslayarak)? (?=.+ (?:sonra|sonraki|sonrasi)\w*$)", "", t)         # "bugünden itibaren üç gün sonra"
    t = re.sub(r"\b(ertesi|obur|onceki|evvelsi) gun(?:un|e|ku|u|den)\b", r"\1 gun", t)
    t = re.sub(r"\b(gunu|gunune|gunude|gununde|gununu|gununun|gunundeki|gunku|gunki|tarihinde|tarihi|tarihine|icin|kadar)\b", " ", t)
    t = " ".join(t.split())
    if re.fullmatch(r"bu (?:sabah|ogle|oglen|ogleden sonra|aksam|gece)", t):
        return today
    t = re.sub(r"(?<=\w) (?:sabahi?|ogle|oglen|ogleden sonra|aksami?|gecesi|gece)$", "", t)
    if m := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:$|[t ])", t):
        return _date(*map(int, m.groups()))
    if m := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})", t):
        d, mo, y = map(int, m.groups())
        return _date(y + 2000 if y < 100 else y, mo, d)
    if m := re.fullmatch(r"(\d{1,2})[./](\d{1,2})", t):
        return _coming(int(m[2]), int(m[1]), today, past)
    for said, n in (("evvelsi gun", -2), ("onceki gun", -2), ("dun", -1), ("bugun", 0), ("obur gun", 2), ("ertesi gun", 2), ("yarin", 1)):
        if t == said:
            return today + timedelta(days=n)
    if m := re.fullmatch(r"(.+?) (gun|hafta|ay|yil) (sonra|sonraya|sonrasi|sonrasina|sonraki|once|onceki|icinde)", t):
        n = number(m[1])
        if n is None or n != int(n) or n > 3000:
            return None
        n = int(n) * (-1 if m[3].startswith("once") else 1)
        if m[2] in ("gun", "hafta"):
            return today + timedelta(days=n * (7 if m[2] == "hafta" else 1))
        n *= 12 if m[2] == "yil" else 1
        return next((g for d in range(today.day, 27, -1) if (g := _month_ahead(today, n, d))), None) or _month_ahead(today, n, today.day)
    if t in ("haftaya", "gelecek hafta", "onumuzdeki hafta", "haftaya bugun"):
        return today + timedelta(days=7) if t in ("haftaya", "haftaya bugun") else None      # "gelecek hafta" is a week, not a day
    if t in ("ay sonu", "ayin sonu", "bu ay sonu", "ay sonuna"):
        return _month_ahead(today, 1, 1) - timedelta(days=1)
    if m := re.fullmatch(r"(bu |gelecek |onumuzdeki )?ayin (ilk|son)", t):                      # "gelecek ayın ilk günü"
        n = 1 if m[1] and m[1] != "bu " else 0
        first = _month_ahead(today, n + (1 if m[2] == "son" or not m[1] and not past and today.day > 1 else 0), 1)
        return first - timedelta(days=1) if m[2] == "son" else first
    if t in ("hafta sonu", "bu hafta sonu"):
        return None                                                                          # two days: ask which
    if m := re.fullmatch(r"(bu )?ayin (\d{1,2})(?:i|si|u|sinde|inde|unda|una|ine|sine)?", t):
        return _date(today.year, today.month, int(m[2])) if past or m[1] or int(m[2]) >= today.day else _month_ahead(today, 1, int(m[2]))
    if m := re.fullmatch(r"(?:gelecek|onumuzdeki) ayin (\d{1,2})(?:i|si|u|sinde|inde|unda|una|ine|sine)?", t):
        return _month_ahead(today, 1, int(m[1]))
    month_names = "|".join(MONTHS)
    if m := re.fullmatch(rf"(\d{{1,2}}) ({month_names}){_MONTH_END}(?: (\d{{4}}))?(?: ({'|'.join(DAYS)}))?", t):
        mo = MONTHS.index(m[2]) + 1
        got = _date(int(m[3]), mo, int(m[1])) if m[3] else _coming(mo, int(m[1]), today, past)
        return None if got and m[4] and DAYS[got.weekday()] != m[4] else got                # "15 Ocak pazartesi" when it is a Friday: which one?
    if m := re.fullmatch(rf"(?:(bu|haftaya|gelecek|onumuzdeki|gelecek hafta|onumuzdeki hafta|bu hafta|gecen|gecen hafta|gectigimiz) )?({'|'.join(sorted(DAYS, key=len, reverse=True))}){_WEEKDAY_END}", t):
        how, want = m[1] or "", DAYS.index(m[2])
        monday = today - timedelta(days=today.weekday())
        if how in ("haftaya", "gelecek hafta", "onumuzdeki hafta"):
            return monday + timedelta(days=7 + want)
        if how == "gecen hafta":
            return monday + timedelta(days=want - 7)
        if how in ("gecen", "gectigimiz") or past and how != "bu hafta":
            back = (today.weekday() - want) % 7
            return today - timedelta(days=back or (0 if past and how in ("", "bu") else 7))
        if how == "bu hafta":
            return monday + timedelta(days=want)
        return today + timedelta(days=(want - today.weekday()) % 7 or (0 if how == "bu" else 7))
    if said := _with_year(t):
        return day(said, today, past)
    got = _said_day(t, today, past)
    got = day(got, today, past) if isinstance(got, str) and got != t else got if isinstance(got, date) else None
    return got or _beside(t, today, past)


def month(text, today: date | None = None) -> str | None:
    """"aralık", "geçen ay", "2026 aralık", "2026-12" → YYYY-MM. A month's name is the last one that has begun."""
    today = today or date.today()
    t = fold(text)
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})", t):
        return f"{m[1]}-{int(m[2]):02d}" if 1 <= int(m[2]) <= 12 else None
    if t in ("bu ay", "bu ayin", "bu ayki"):
        return today.strftime("%Y-%m")
    if t in ("gecen ay", "gecen ayin", "gecen ayki", "onceki ay"):
        return (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    if m := re.fullmatch(rf"(?:(\d{{4}}) )?({'|'.join(MONTHS)})(?: ayi| ayinda| ayinin)?(?: (\d{{4}}))?", t):
        n, year = MONTHS.index(m[2]) + 1, m[1] or m[3]
        return f"{int(year) if year else today.year - (n > today.month)}-{n:02d}"
    return None


# ── clocks ───────────────────────────────────────────────────────────────────
_PARTS = {"sabah": "am", "sabahleyin": "am", "sabaha": "am", "ogleden once": "am", "ogle": "noon", "oglen": "noon", "ogleyin": "noon", "ogleden sonra": "pm", "ogleden sonraki": "pm", "ikindi": "pm",
          "aksam": "eve", "aksamustu": "pm", "aksam uzeri": "pm", "aksamuzeri": "pm", "gece": "night"}


def _tidy(t: str) -> str:
    """A folded time without what does not change it: "pazar akşamı 8'de" is "pazar akşam 8'de", "yarın 10 gibi" is "yarın 10"."""
    t = re.sub(r"\b(sabah|aksam)(?:in|ina|inda|i|a dogru|a karsi)\b", r"\1", t)
    t = re.sub(r"\bgece(?:sinde|sine|si|nin)\b(?! yarisi)", "gece", t)
    t = re.sub(r"\bogle(?:nde|ni|ne|si|sinde)\b", "ogle", t)
    t = re.sub(r"\b(?:gibi|civari|civarinda|sularinda|suralarinda|tam|erkenden)\b", " ", t)
    t = re.sub(r"\b(on|yirmi|otuz|kirk|elli)(?=(?:bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz)(?:da|de|ta|te|e|a|i|u|yi|ye)?\b)", r"\1 ", t)
    t = re.sub(r"\byilbasi (?:aksam|gece)\b", "31 aralik gece", t)
    t = re.sub(r"\byilbasi(?: gunu)?\b", "1 ocak", t)
    t = re.sub(r"\bayin (\d{1,2})['’]?[a-z]+\b", r"ayin \1", t)
    return " ".join(t.split())


def clock(text) -> str | None:
    """HH:MM from "9", "09.30", "sabah 8", "akşam yedi buçuk", "dokuzu çeyrek geçe", "sekize on var", "öğlen", "gece yarısı"."""
    t = re.sub(r"['’][a-z]+", "", _tidy(fold(text))).strip(" .")
    t = re.sub(r"^o\.? ?o\.? (?=\S)", "ogleden once ", re.sub(r"^o\.? ?s\.? (?=\S)", "ogleden sonra ", t))          # "ö. s. 5"
    t = re.sub(r"\b(kala|gece)(?:ye|ya)$", r"\1", re.sub(r"(?<=[a-z]) (?:da|de|ta|te)$", "", t))
    if t in ("ona", "onu", "onun", "ondan", "bire", "biri", "birden", "birinden"):               # "onu iptal et": nobody's clock
        return None
    if m := re.fullmatch(r"(saat |oglen |ogle |ogleyin |gece )*yarim(?:da|a|dan|i)?", t):        # "saat yarım" is half past twelve
        return "00:30" if "gece" in t else "12:30" if m[1] else None
    t = re.sub(r"^saat\s+", "", t)                                 # a day in front of it is not dropped: "yarın 9" is not "9"
    if t in ("ogle", "oglen", "ogleyin"):
        return "12:00"
    if re.fullmatch(r"gece ?yarisi(?:ni|na|nda|ndan)?", t):
        return "00:00"
    part = ""
    for word in sorted(_PARTS, key=len, reverse=True):
        if t.startswith(word + " "):
            part, t = _PARTS[word], t[len(word):].strip()
            break
        if word != "gece" and t.endswith(" " + word):                                  # "saat 8 akşam"; "gece" there is "geçe"
            part, t = _PARTS[word], t[:-len(word)].strip()
            break
    t = re.sub(r"^saat\s+", "", t).replace(" nokta ", " ")          # "on dört nokta otuz"
    t = _apart(t)
    if re.fullmatch(r"(?:.+ )?besinde(?:ki)?", t):                 # "sabahın beşinde": the s is its own, not the ending's
        t = re.sub(r"inde(?:ki)?$", "", t)
    if number(t) is None and (m := re.search(r"(?:s?[iu]n(?:d[ae](?:ki)?|[ae])|s[iu]|y?[aeiu]|[dt][ae]n)$", t)):            # "altıya", "dokuzu", "dört buçuğa", (gecenin) "ikisinde"
        bare = re.sub(r"dord$", "dort", re.sub(r"bucug$", "bucuk", t[:m.start()]))
        t = bare if number(bare) is not None or number(bare.split(" ")[-1]) is not None else t
    if number(t) is None:
        t = re.sub(r"(?<=[a-z]{2})(?:da|de|ta|te)(?:ki(?:ni|nin)?)?$", "", t)          # "dokuzda", "sekiz buçuktaki"
    h = mi = None
    if m := re.fullmatch(r"(\d{1,2})(?:[:.](\d{2})(?::\d{2})?)?", t):
        h, mi = int(m[1]), int(m[2] or 0)
    elif m := re.fullmatch(r"((?:on |yirmi )?\S+) (ceyrek|yarim|\S+(?: \S+)?) (gece|geciyor|gecerken|var|kala)", t):
        base, off = _hour_word(m[1]), 15 if m[2] == "ceyrek" else number(m[2])
        if base is None or off is None or not 0 < off < 60:
            return None
        total = base * 60 + (off if m[3].startswith("gec") else -off)
        h, mi = int(total % 1440 // 60), int(total % 60)
    else:
        n = number(t)
        if n is None:
            words = t.split()                                       # "dokuz otuz"
            for cut in range(1, len(words)):
                a, b = number(" ".join(words[:cut])), number(" ".join(words[cut:]))
                if a is not None and b is not None and a == int(a) and 0 <= a <= 24 and b == int(b) and 10 <= b < 60:
                    h, mi = int(a), int(b)
                    break
            else:
                return None
        else:
            if n * 2 != int(n * 2):
                return None
            h, mi = int(n), 30 if n % 1 else 0
            if h > 24 and not n % 1:                                  # "on dokuz otuz" adds up to 49 as one number
                words = t.split()
                for cut in range(len(words) - 1, 0, -1):
                    a, b = number(" ".join(words[:cut])), number(" ".join(words[cut:]))
                    if a is not None and b is not None and 0 <= a <= 23 and 10 <= b < 60:
                        h, mi = int(a), int(b)
                        break
    if h is None or not (0 <= h <= 24 and 0 <= mi <= 59) or (h == 24 and mi):
        return None
    h %= 24
    if part == "eve" and 1 <= h <= 3:                             # "akşam 2": the afternoon or the night?
        return None
    if part in ("pm", "eve") and 1 <= h <= 11 or part == "noon" and 1 <= h <= 4 or part == "night" and 6 <= h <= 11:
        h += 12
    elif part in ("am", "night", "eve") and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}"


def _hour_word(w: str) -> int | None:
    """"dokuzu", "sekize", "9" → the hour. The ending is dropped only when what is left is a number."""
    for cut in range(0, 4):
        n = number(w[:len(w) - cut].strip()) if len(w) > cut else None
        if n is not None and n == int(n) and 0 <= n <= 24:
            return int(n)
    # "dörde", "dördü": the t softens
    return 4 if w in ("dorde", "dordu") else None


def span(text) -> tuple[str, str] | None:
    """Two clocks: "09:00-18:00", "sabah 9 ile akşam 6 arası", "dokuzdan altıya kadar"."""
    t = re.sub(r"['’]\s*", "", fold(text).replace("–", "-"))
    t = re.sub(r"\s+(?:arasi|arasinda|kadar|saatleri|saatleri arasinda)$", "", t)
    for cut in (r"\s*-\s*", r"\s+ile\s+", r"(?<=[dt][ae]n)\s+"):
        two = re.split(cut, t)
        if len(two) == 2:
            a, b = (clock(p) or clock(re.sub(r"(?:dan|den|tan|ten|ya|ye|a|e)$", "", p)) or next((clock(p[:-n] + "t") for n in (2,) if p.endswith("dorde")), None) for p in two)
            if a and b:
                if b <= a < "12:00" and ":" not in t and not any(w in two[1].split() for w in ("sabah", "gece", "ogle", "oglen")):
                    b = f"{int(b[:2]) + 12:02d}{b[2:]}"                     # "dokuzdan altıya kadar" ends in the evening
                return a, b
    return None


def at_night(said_clock, at: str = "") -> bool:
    """"gece 12", "gece yarısı", "gece ikide", "akşam on iki": after midnight, and yet said of the evening before it."""
    return bool(re.match(r"(?:saat )?(?:gece\b|aksam(?:in|i)? (?:saat )?(?:on ?iki|12(?!\d)))", _tidy(fold(said_clock)))) and (at or clock(said_clock) or "9") < "06:00"


def _half_said(said, at: str) -> bool:
    """"3'te", "beş buçukta": one of the twelve hours, and nothing that says which half of the day. "03:00", "sabah 3" and "akşam 5" say it."""
    t = _tidy(fold(said))
    return "01:00" <= at < "12:00" and not re.search(r"\d[:.]\d|\b0\d", t) and not re.match(r"(?:saat )?gece\b", t) and not any(re.search(rf"\b{w}\b", t) for w in _PARTS if w != "gece")


def _afternoon(at: str) -> str:
    return f"{int(at[:2]) + 12:02d}{at[2:]}"


def moment(text, now: datetime | None = None) -> str | None:
    """"yarın sabah 9", "15 Ocak 14:30", "cuma akşam sekizde" → "YYYY-MM-DD HH:MM". Both a day and a clock must be there."""
    now = now or datetime.now()
    t = re.sub(r"['’](?:da|de|ta|te|a|e|ya|ye)\b", "", _tidy(fold(text)))
    if m := re.fullmatch(r"(\d{4}-\d{2}-\d{2})[t ](\d{2}:\d{2})(?::\d{2})?", t):
        return f"{m[1]} {m[2]}"
    words = re.sub(r"^bu (?=sabah|ogle|aksam|gece|ikindi)", "bugun ", t).split()
    for cut in range(1, len(words)):                       # the shortest day first: in "yarın akşam 8" the evening belongs to the clock
        d = day(" ".join(words[:cut]), now.date())
        c = clock(" ".join(words[cut:])) if d else None
        if d and c and at_night(" ".join(words[cut:]), c) and (d != now.date() or now.hour >= 6 or c <= f"{now:%H:%M}"):
            d += timedelta(days=1)                              # "yarın gece 12" ends tomorrow; "bu gece 2" said at one in the morning is an hour away
        elif d == now.date() and c and c <= f"{now:%H:%M}" < _afternoon(c) and _half_said(" ".join(words[cut:]), c):
            c = _afternoon(c)                                   # "bugün 3'te", said at noon, is not nine hours ago
        if d and c:
            return f"{d.isoformat()} {c}"
    return None


def weekdays(text) -> list[int] | None:
    """ISO numbers (1 = Monday) from "hafta içi", "her gün", "salı ve perşembe", "pazartesiden cumaya"; None: not certain."""
    t = re.sub(r"['’][a-z]+", "", fold(text)).strip(" .")
    t = re.sub(r"^her (?=hafta|" + "|".join(DAYS) + ")", "", re.sub(r"\b(?:gunleri|gunu|olan gunler)\b", " ", t)).strip()
    whole = {"hergun": range(1, 8), "her gun": range(1, 8), "gunluk": range(1, 8), "daily": range(1, 8), "her aksam": range(1, 8), "her sabah": range(1, 8),
             "hafta ici": range(1, 6), "is gunleri": range(1, 6), "is": range(1, 6), "hafta sonu": (6, 7), "hafta sonlari": (6, 7)}
    t = re.sub(r"(?<=\w) her gun$", "", " ".join(t.split()))
    if t in whole:
        return list(whole[t])
    if m := re.fullmatch(r"(?:(her gun|hafta ici|hafta sonu) )?(.+?) (?:haric|disinda|haricinde)(?: (?:her gun|(hafta ici|hafta sonu)))?", t):      # "pazar hariç her gün"
        base, without = weekdays(m[1] or m[3] or "her gun"), weekdays(m[2])
        return [d for d in base if d not in without] or None if base and without else None
    one = "|".join(sorted(DAYS, key=len, reverse=True))
    if m := re.fullmatch(rf"({one})(?:(?:den|dan) |\s*-\s*)({one})(?:ye|ya|a|e)?(?: kadar)?", t):
        a, b = DAYS.index(m[1]), DAYS.index(m[2])
        return sorted({(a + i) % 7 + 1 for i in range((b - a) % 7 + 1)})
    parts = [p for p in re.split(r"\s*(?:,|;|/|\bve\b|\bile\b|\s)\s*", t) if p]
    got = [next((i for i, d in enumerate(DAYS, 1) if re.fullmatch(rf"{d}(?:leri|lari|yi|i|si)?", p)), None) for p in parts]
    return sorted(set(got)) if got and None not in got else None


def repeat(text) -> dict | None:
    """How often: "iki günde bir" {"every_days": 2}, "iki haftada bir salı" {"every_days": 14, "weekday": 2}, "her ayın ilk pazartesi" {"nth": (1, 1)},
    "üç ayda bir ayın 5'inde" {"monthly_day": 5, "months": 3}, "her yıl 4 mayıs" {"yearly": (5, 4)}, "her salı" {"days": [2]}, "iki saatte bir" {"minutes": 120}. None: not certain."""
    t = re.sub(r"['’]", "", fold(text)).strip(" .")
    t = re.sub(r"(\w+) gunleri\b", r"\1leri", re.sub(r"^her (?:bir )?(?:sabah|ogle|oglen|aksam|gece)$|^(?:haftanin yedi gunu|hafta ici her gun)$", lambda m: "hafta ici" if "ici" in m[0] else "her gun", t))
    t = " ".join(re.sub(r"\b(?:gunu|gununde|olmak uzere|tekrarla\w*|tekrar)\b", " ", t).split())
    t = re.sub(r"^(her .+ (?:saat|dakika|gun|hafta|ay|yil)[dt][ae])$", r"\1 bir", re.sub(r"^ayin (?=\S)", "her ayin ", t))              # "her üç saatte", "ayın ilk pazartesi"
    week, names = "|".join(sorted(DAYS, key=len, reverse=True)), "|".join(MONTHS)
    one = lambda w: DAYS.index(w) + 1                                                                    # noqa: E731
    if t in ("gun asiri", "bir gun arayla", "gunasiri"):
        return {"every_days": 2}
    if m := re.fullmatch(rf"(?:her )?(?:(.+?) )?(saat|dakika|gun|hafta|ay|yil|sene)(?:da|de|ta|te) bir(?: (.+))?|(saatlik|haftalik|aylik|yillik|senelik|saat basi|her saat|her hafta|her ay|her yil|her sene)(?: (.+))?", t):
        unit = m[2] or next(u for u in ("saat", "hafta", "ay", "yil", "sene") if u in m[4])
        n, rest = number(m[1]) if m[1] else 1, m[3] or m[5] or ""
        if n is None or n != int(n) or n < 1 or n > 1000:
            return {"minutes": int(n * 60)} if n and unit == "saat" and not rest and n * 60 == int(n * 60) and n * 60 >= 5 else None
        n = int(n)
        if unit in ("saat", "dakika"):
            return None if rest else {"minutes": n * (60 if unit == "saat" else 1)}
        if unit in ("gun", "hafta"):
            if not rest:
                return {"every_days": n * (7 if unit == "hafta" else 1)}
            m = re.fullmatch(rf"({week}){_WEEKDAY_END}(?:leri|lari)?", rest)
            return ({"days": [one(m[1])]} if n == 1 else {"every_days": 7 * n, "weekday": one(m[1])}) if m and unit == "hafta" else None
        if unit == "ay":
            got = {"monthly_day": 0} if not rest else repeat(re.sub(r"^(?:her )?(?:ayin )?", "her ayin ", rest))         # 0: the day it is set
            return got if n == 1 or got is None else {**got, "months": n} if "monthly_day" in got else None
        got = {"yearly": (0, 0)} if not rest else repeat("her " + rest)
        return got if got and "yearly" in got and n == 1 else None
    if m := re.fullmatch(rf"her ayin (ilk|birinci|ikinci|ucuncu|dorduncu|besinci|son) ({week}|gun)(?:si|i|u|unu|unde)?(?:nde|nda|ne|na|ni)?", t):
        which = -1 if m[1] == "son" else 1 if m[1] == "birinci" else _ORDER.index(m[1]) + 1
        return ({"monthly_day": 31 if which == -1 else which} if m[2] == "gun" else {"nth": (which, one(m[2]))})
    if m := re.fullmatch(r"her ayin (?:son|sonu|sonunda|sonuna)", t):
        return {"monthly_day": 31}
    if m := re.fullmatch(r"her ayin (.+)", t):
        n = int(m[1]) if m[1].isdigit() else _which_day(m[1])
        return {"monthly_day": n} if n and 1 <= n <= 31 else None
    if re.fullmatch(rf"her (?:yilin )?.*\b(?:{names})\w*\b.*", t):
        got = day(re.sub(r"^her (?:yilin )?", "", t), date(2024, 1, 1))                                # a leap year: 29 February is a day of the year too
        return {"yearly": (got.month, got.day)} if got and not re.search(r"\d{4}|iki bin", t) else None
    if t.startswith("her ") or re.search(r"\b(?:haric|disinda|haricinde)\b", t) or t in ("gunluk", "hafta ici", "hafta sonu", "hafta sonlari") or re.fullmatch(rf"(?:(?:{week})(?:leri|lari|ler|lar)[ ,]*(?:ve )?)+", t):
        days = weekdays(re.sub(rf"\b({week})(?:ler|lar|ye|ya|a|e)\b", r"\1", t))
        return {"days": days} if days else None
    return None


def when(text, now: datetime | None = None) -> datetime | None:
    """The moment itself: "yarın akşam 8", "cuma 10:00", "akşam 8" (the next one), "yarım saat sonra", "bu akşam 8" (which may be past)."""
    now = now or datetime.now()
    said = re.sub(r"\b(?:bu|ayni) saat(?:te|lerde|ler)\b", now.strftime("%H:%M"), str(text or "").strip().replace("aynı", "ayni"))         # "yarın bu saatte"
    if got := moment(said, now):
        return datetime.strptime(got, "%Y-%m-%d %H:%M")
    if at := clock(said):
        t = now.replace(hour=int(at[:2]), minute=int(at[3:]), second=0, microsecond=0)
        if t <= now and _half_said(said, at) and t + timedelta(hours=12) > now:
            return t + timedelta(hours=12)                      # "3'te", said at noon
        return t if t > now else t + timedelta(days=1)
    wait = duration(re.sub(r"^(?:bundan|su andan|simdiden)(?: itibaren)? |\s+(?:sonra(?:ya|sina|si)?|icinde|kadar|daha)$", "", fold(said)))
    return now + timedelta(seconds=wait) if wait else None


# ── names and lists ──────────────────────────────────────────────────────────
def items(text) -> list[str]:
    """"süt, ekmek ve yumurta" → three. Without a comma it is one thing ("kapı ve pencere detayı")."""
    t = str(text or "").strip()
    parts = [p.strip(" .") for p in re.split(r"\s*[,;\n]\s*", t)]
    if len(parts) > 1:
        parts[-1:] = [p.strip(" .") for p in re.split(r"\s+(?:ve|ile|bir de|&)\s+", re.sub(r"^(?:ve|bir de)\s+", "", parts[-1]))]
    return [p for p in parts if p]


_ENDINGS = re.compile(r"(?:lar|ler)?(?:im|um|in|un|imiz|umuz)?(?:i|u|si|su|yi|yu|ni|nu|a|e|ya|ye|na|ne|da|de|ta|te|nda|nde|dan|den|tan|ten|nin|nun|in|un|yla|yle|la|le|s[iu]n(?:[iuae]|[iu]n|d[ae]n?))?$")


def alike(said, name) -> bool:
    """Is this the same thing said with an ending: "maketi" for "maket", "kesitleri" for "kesit", "OFİS" for "ofis"."""
    a, b = fold(said), fold(name)
    if not a or not b:
        return False
    if a == b:
        return True
    long, short = (a, b) if len(a) > len(b) else (b, a)
    if len(short) == 2 and long.startswith(short):                    # su → suyu, ev → evi, iş → işe
        return bool(re.fullmatch(r"yu|yun|ya|da|de|dan|den|te|ten|i|u|e|in|un|im|um|ler|lar|leri|lari", long[2:]))
    if len(short) >= 3 and long.startswith(short) and " " not in long[len(short):] and _ENDINGS.fullmatch(long[len(short):]):
        return True
    # the same word with two different endings: toplantıyı ~ toplantısı, projeyi ~ projesi
    same = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if any(" " not in a[i:] + b[i:] and _ENDINGS.fullmatch(a[i:]) and _ENDINGS.fullmatch(b[i:]) for i in range(same, 3, -1)):
        return True
    # kitap → kitabı, renk → rengi, ağaç → ağacı, kağıt → kağıdı
    soft = {"p": "b", "k": "g", "c": "c", "t": "d"}.get(short[-1])
    return bool(soft and len(short) >= 4 and long.startswith(short[:-1] + soft) and " " not in long[len(short):] and _ENDINGS.fullmatch(long[len(short):]))


def pick(said, rows, name=lambda r: r) -> list:
    """The rows (dicts, tuples …) whose name is meant; every row when nothing was said."""
    rows = list(rows)
    if not fold(said):
        return rows
    names = find(said, [name(r) for r in rows]) or [name(r) for r in rows if len(fold(said)) > 2 and fold(said) in fold(name(r))]
    return [r for r in rows if name(r) in names]


def find(said, names, limit: int = 1) -> list:
    """The names meant, best first: the same, the same with an ending, then every said word in the name. [] when none fits,
    more than one only when they fit equally (the tool asks which)."""
    names = list(names)
    for fits in (lambda n: fold(n) == fold(said), lambda n: alike(said, n),
                 lambda n: bool(fold(said)) and all(any(alike(w, x) or (len(w) > 2 and x.startswith(w)) for x in fold(n).split()) for w in fold(said).split()),
                 lambda n: bool(fold(n)) and len(fold(n)) > 2 and re.search(rf"\b{re.escape(fold(n))}", fold(said)) is not None):
        hit = [n for n in names if fits(n)]
        if hit:
            return hit[:max(limit, len(hit))]
    return []


# ── endings ──────────────────────────────────────────────────────────────────
_HARD, _BACK = set("fstkçşhp"), set("aıou")
_LAST = {0: "sıfır", 1: "bir", 2: "iki", 3: "üç", 4: "dört", 5: "beş", 6: "altı", 7: "yedi", 8: "sekiz", 9: "dokuz", 10: "on", 20: "yirmi", 30: "otuz", 40: "kırk", 50: "elli",
         60: "altmış", 70: "yetmiş", 80: "seksen", 90: "doksan"}


def _spoken(text: str) -> str:
    """The word a number or clock ends with when it is read: 12:40 → kırk, 9:00 → dokuz, 100 → yüz."""
    m = re.search(r"(\d+)(?::(\d{2}))?$", text)
    if not m:
        return text
    n = int(m[2]) if m[2] and int(m[2]) else int(m[1])
    if n and n % 1000 == 0:
        return "bin" if n % 10 ** 6 else "milyon"
    if n and n % 100 == 0:
        return "yüz"
    return _LAST[n % 10] if n % 10 or n == 0 else _LAST[n % 100]


def at(text) -> str:
    """"12:40" → "12:40'ta", "Lefkoşa" → "Lefkoşa'da": the ending that fits the sound."""
    said = _spoken(str(text)).replace("I", "ı").replace("İ", "i").lower()
    vowels = [c for c in said if c in "aıoueiöü"]
    return f"{text}'{'t' if said[-1:] in _HARD else 'd'}{'a' if vowels and vowels[-1] in _BACK else 'e'}"


# ── every tool's fields ──────────────────────────────────────────────────────
_ISO_DAY = re.compile(r"YYYY-(?:MM|AA)-(?:DD|GG)")
_ISO_MONTH = re.compile(r"YYYY-(?:MM|AA)(?!-)")
_CLOCK_ALONE = re.compile(r"(?<!DD |GG )(?<!DDT)(?<!GGT)(?<![:\w])HH:MM(?!:)")
_SECONDS = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400}


def _pair(props: dict) -> tuple[str, str] | None:
    """The tool's day field and its clock field, when it has exactly one of each."""
    about = {k: str((p or {}).get("description", "")) for k, p in props.items() if str((p or {}).get("type", "")).upper() == "STRING"}
    days, clocks = [k for k, a in about.items() if _ISO_DAY.search(a) and "HH:MM" not in a], [k for k, a in about.items() if _CLOCK_ALONE.search(a) and not _ISO_DAY.search(a) and "HH:MM-" not in a]
    return (days[0], clocks[0]) if len(days) == len(clocks) == 1 else None


def night_fields(said: dict, props: dict, now: datetime | None = None) -> dict:
    """A day and a clock in two fields: read apart, "yarın" + "gece 12" would be a day too early."""
    two = _pair(props)
    got = moment(f"{said.get(two[0])} {said.get(two[1])}", now) if two and said.get(two[0]) and at_night(said.get(two[1])) else None
    return dict(zip(two, got.split())) if got else {}


def text_field(key: str, value: str, about: str, now: datetime | None = None) -> str:
    """The value in the form the field's own description asks for, when the words say it for certain; else as it came."""
    v = value.strip()
    timed = bool(re.search(r"(?<![:\w])HH:MM(?!:)", about))          # not "HH:MM:SS": a place in a film is no time of day
    if not v or not (_ISO_DAY.search(about) or _ISO_MONTH.search(about) or timed):
        return value
    now = now or datetime.now()
    if re.search(r"(?<!YYYY-)\b(?:MM|AA)-(?:DD|GG)", about) and _ISO_DAY.search(about):       # a day of every year: without a year when none was said
        got = None if re.fullmatch(r"(?:\d{4}-)?\d{1,2}-\d{1,2}", v) else day(v, now.date())
        return value if got is None else got.isoformat() if re.search(r"\d{4}", v) else got.strftime("%m-%d")
    if _ISO_DAY.search(about) and timed:
        return moment(v, now) or (clock(v) if _CLOCK_ALONE.search(about) else None) or value
    if _ISO_DAY.search(about):
        got = day(v, now.date(), past=bool(re.search("boş: bugün|günün hâli", about)))     # a diary field ("empty: today") is about what has happened
        return got.isoformat() if got else value
    if _ISO_MONTH.search(about):
        return month(v, now.date()) or value
    if "HH:MM-HH:MM" in about:
        return "-".join(span(v) or ()) or value
    when = None if clock(v) else moment(v, now)                                  # "bu akşam 8" fits a field for the clock alone; "yarın 9" does not
    tonight = re.match(r"(?:bu |bugun )(?:gece|aksam)\b", fold(v)) and when and when[11:] < "06:00"                       # "bu gece 2" is the next time a clock reads it
    return clock(v) or (when[11:] if when and (tonight or when[:10] == now.strftime("%Y-%m-%d") and when[11:] > now.strftime("%H:%M")) else value)


def number_field(key: str, value: str, about: str) -> float | None:
    """The number a NUMBER field is meant to hold: "%30", "iki", "yarım saat" for minutes, "300 cm" for metres. None: not certain."""
    n = number(value)
    if n is None and (m := re.fullmatch(r"(?:ayin |her ayin )?(\d+)(?:['’]?(?:i|si|u|un|inci|nci|uncu|nin|ine|sine|inde|sinde)|\.)?", fold(value))):
        n = float(m[1])                                                          # "ayın 1'i", "3.", "5'inci"
    n = nth(value) if n is None else n                                          # "ikinci" of a list
    if n is None and re.search(r"%|percent|yüzde|0\s*[-–]\s*100", about.lower()) and re.fullmatch(r"(?:\S+ ){0,3}\S+", fold(value)) and (got := level(value)):
        n = got[0]                                                               # "yüzde otuz beşe", "yarıya", "sonuna kadar"
    if n is not None:
        return float(n)
    unit = next((u for name, u in _SECONDS.items() if re.search(rf"(?:^|_){name}$", key)), None)
    unit = unit or next((u for said, u in (("in minutes", 60), ("in seconds", 1), ("in hours", 3600), ("dakika", 60), ("saniye", 1)) if said in about.lower()), None)
    if unit:
        got = duration(value)
        return None if got is None else got / unit
    got = metres(value)
    if got is None:
        return None
    if key.endswith("_cm"):
        return round(got * 100, 4)
    if key.endswith("_m") or re.search(r"\(m\)|, m\b|\bmetre\b|\bmetres?\b", about):
        return round(got, 4)
    return None
