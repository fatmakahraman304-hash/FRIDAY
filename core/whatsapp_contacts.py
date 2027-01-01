"""The owner's WhatsApp address book, kept on this computer only (config/whatsapp_contacts.json, never in git).

    sync(driver)       read names and numbers from WhatsApp Web in the owner's Chrome
    import_file(path)  the same from a phone export (.vcf) or a Google Contacts .csv
    find(name)         who the owner means: [] nobody, one, or several to ask about
    summary()          how many, how many with a number, repeated names, countries

Names and numbers only: no message, no picture and no guess about a person is stored.
"""
from __future__ import annotations

import csv
import io
import quopri
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path

from core import statefile
from core.action_risk import fold

FILE = Path(__file__).resolve().parent.parent / "config" / "whatsapp_contacts.json"
COUNTRIES = {"90": "Türkiye / KKTC", "49": "Almanya", "44": "İngiltere", "357": "Kıbrıs", "1": "ABD / Kanada", "31": "Hollanda",
             "33": "Fransa", "994": "Azerbaycan", "7": "Rusya / Kazakistan", "43": "Avusturya", "32": "Belçika"}

_TRUNK = "90|49|44|33|31|32|43|41|46|994"        # there a number inside the country begins with a 0 that is not said from abroad


def digits(text) -> str:
    """'0533 123 45 67' and '+90 533 …' are the same number: international digits, Turkey when none is given."""
    raw = unicodedata.normalize("NFKC", str(text or ""))                # "＋９０" and "٠٥٣٢" are written with other figures
    raw = "".join(c if c.isascii() or not c.isdigit() else str(unicodedata.digit(c, 0)) for c in raw)
    raw = re.split(r"(?i)[,;#]|(?<=\d)\s*(?:x|ext|dahili|dah\.|iç hat)", raw.strip(" \t\r\n,;#"))[0]            # the extension is dialled later
    parts = re.split(r"\s*(?:/|\||\bveya\b|\bve\b)\s*", raw)
    if len(parts) > 1 and all(len(re.sub(r"\D", "", p)) >= 7 for p in parts[:2]):
        raw = parts[0]                                                 # two numbers in one line: the first
    abroad = re.match(r"\D*\+", raw)
    d = re.sub(r"\D", "", re.sub(r"\(0\)", " ", raw) if abroad or re.match(r"\D*00", raw) else raw)
    if abroad or d.startswith("00"):
        d = d if abroad else d[2:]
        return re.sub(rf"^({_TRUNK})0(?=\d{{6}})", r"\1", d)           # "+90 0532 …": the zero is for calls inside the country
    if re.fullmatch(r"900[2-58]\d{9}", d):
        return "90" + d[3:]
    if len(d) == 11 and d.startswith("0"):
        return "90" + d[1:]
    if len(d) == 10 and d.startswith("5"):
        return "90" + d
    return d


def load() -> dict:
    return statefile.read(FILE, {}, {"people": [{"name": "", "phone": "", "saved": False}], "groups": [""], "at": statefile.Maybe(0.0)})


def _merge(old: list, new: list) -> list:
    """One entry per number (per name when there is no number); a saved name beats a profile name."""
    out: dict = {}
    for i, p in enumerate([*old, *new]):
        phone = str(p.get("phone") or "")
        name, phone = " ".join(str(p.get("name") or "").split()), digits("+" + phone if phone and i < len(old) else phone)     # what is in the book has its country already
        if not name and not phone:
            continue
        key = phone or "ad:" + fold(name)
        was = out.get(key, {})
        saved = bool(p.get("saved"))
        if was.get("saved") and not saved:
            continue
        out[key] = {"name": name or was.get("name", ""), "phone": phone, "saved": saved}
    with_number = {fold(p["name"]) for p in out.values() if p["phone"] and p["name"]}
    return sorted((p for p in out.values() if p["phone"] or fold(p["name"]) not in with_number),
                  key=lambda p: (not p["name"], fold(p["name"])))


def from_whatsapp(raw: list) -> tuple[list, list]:
    people, groups = [], []
    for c in raw:
        ident, name = str(c.get("id") or ""), str(c.get("name") or "")
        if ident.endswith("@g.us"):
            if name:
                groups.append(name)
            continue
        if not ident.endswith(("@c.us", "@lid", "@s.whatsapp.net")):
            continue                                          # broadcast lists, channels, status
        number = str(c.get("phone") or "") or ("" if ident.endswith("@lid") else ident)
        number = number.split("@")[0].split(":")[0]
        name = name or str(c.get("push") or "")
        if name or number:
            people.append({"name": name, "phone": "+" + number if number else "", "saved": bool(c.get("saved"))})
    return people, sorted(set(groups))


def _store(people: list, groups: list | None = None) -> dict:
    with statefile.changing(FILE):
        data = load()
        before = len(data["people"])
        data["people"] = _merge(data["people"], people)
        if groups is not None:
            data["groups"] = sorted(set(data["groups"]) | set(groups))
        data["at"] = time.time()
        if not statefile.write(FILE, data):
            raise OSError("rehber diske yazılamadı")
    return {"total": len(data["people"]), "added": max(0, len(data["people"]) - before)}


def sync(driver) -> dict:
    people, groups = from_whatsapp(driver.contacts())
    if not people:
        raise ValueError("WhatsApp Web rehberi boş göründü; WhatsApp açılıp eşitlenince yeniden dene")
    return _store(people, groups)


def _vcf(text: str) -> list:
    text = re.sub(r"\r?\n[ \t]", "", text)                    # folded lines
    text = re.sub(r"=\r?\n", "", text)                        # quoted-printable soft breaks
    people = []
    for card in re.findall(r"(?is)BEGIN:VCARD(.*?)END:VCARD", text):
        full, name, firm, phones = "", "", "", []
        for line in card.splitlines():
            head, _, value = line.partition(":")
            key, about = head.split(";")[0].split(".")[-1].strip().upper(), head.upper()
            if key not in ("FN", "N", "ORG", "TEL"):
                continue
            if "QUOTED-PRINTABLE" in about:
                value = _letters(quopri.decodestring(value.encode()), re.search(r"CHARSET=\"?([\w-]+)", about))
            parts = [" ".join(re.sub(r"\\([nN,;:\\])", lambda m: " " if m[1] in "nN" else m[1], x).split()) for x in re.split(r"(?<!\\);", value)]
            if key == "FN":
                full = " ".join(x for x in parts if x) or full
            elif key == "N":
                name = " ".join(x for x in (parts[1:2] + parts[2:3] + parts[0:1]) if x)
            elif key == "ORG":
                firm = firm or next((x for x in parts if x), "")
            elif not re.search(r"\b(?:FAX|PAGER|MODEM)\b", about) and digits(value):
                phones.append(value)
        name = full or name or firm
        people += [{"name": name, "phone": t, "saved": True} for t in dict.fromkeys(phones)]
    return people


def _letters(raw: bytes, said) -> str:
    """In the alphabet the card names; an old phone writes Turkish in its own."""
    for name in (said[1] if said else "utf-8", "utf-8", "cp1254"):
        try:
            return raw.decode({"iso-8859-9": "cp1254"}.get(name.lower(), name))
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


def _csv(text: str) -> list:
    """Google's export, Outlook's in English or Turkish, or a plain list: whichever separator it uses."""
    head = text.split("\n", 1)[0]
    people = []
    for row in csv.DictReader(io.StringIO(text), delimiter=max(",;\t", key=head.count)):
        row = {fold(k or ""): " ".join(v.split()) for k, v in row.items() if isinstance(v, str)}
        take = lambda *keys: next((row[k] for k in keys if row.get(k)), "")                              # noqa: E731
        name = take("name", "ad soyad", "adi soyadi", "isim", "tam ad", "display name") or " ".join(
            x for x in (take("first name", "ad", "adi", "given name"), take("middle name", "ikinci ad", "additional name"), take("last name", "soyad", "soyadi", "family name")) if x)
        name = name or take("organization name", "organization 1 name", "company", "sirket", "firma")
        for key, value in row.items():
            if value and re.search(r"phone|telefon|\btel\b|mobil|\bcep\b|\bgsm\b|numara", key) and not re.search(r"\b(?:fax|faks|type|label|etiket|tur)\b|pager|isletmen|radyo|teleks|telex", key):
                people += [{"name": name, "phone": t, "saved": True} for t in value.split(":::") if len(digits(t)) >= 7]
    return people


def import_file(path) -> dict:
    path = Path(str(path)).expanduser()
    if not path.is_file():
        raise ValueError(f"'{path.name}' bir dosya değil ya da yerinde yok")
    from core import table
    text = table.decode(path.read_bytes())
    people = _csv(text) if path.suffix.lower() == ".csv" else _vcf(text)
    if not people:
        raise ValueError("bu dosyada numaralı kişi bulamadım (.vcf ya da Google Kişiler .csv olmalı)")
    return _store(people)


def is_group(name: str) -> bool:
    return fold(name) in {fold(g) for g in load()["groups"]}


def find_groups(name: str) -> list:
    """Group names: the exact one, else those holding all the words said ("aile grubu" finds "Aile")."""
    want, groups = fold(name), load()["groups"]
    exact = [g for g in groups if fold(g) == want]
    if exact:
        return exact
    words = [w for w in want.split() if not re.match(r"(?:grup|grub|group)", w)]
    if not words or words == want.split():             # no word "grup": people are meant first
        return []
    return [g for g in groups if all(any(t.startswith(w) for t in fold(g).split()) for w in words)] or _as_said(" ".join(words), groups, str)


def find(name: str) -> list:
    """Who is meant. A name as it is written and a name with an ending count alike: "aliye" may be Aliye and may be Ali'ye, and
    whoever fits is returned for the tool to ask. The beginning of a longer name ("Yıldır" for "Yıldırım") counts only when nobody else fits."""
    want, people = fold(name), load()["people"]
    if not want:
        return []
    number = digits(name)
    if len(number) >= 10:
        return [p for p in people if p["phone"] == number]
    said = _spoken(name)
    for words in (said, said[:1] + [w for w in said[1:] if w not in _CALLED and not any(_is_it(w, t) for t in _CALLED)]):               # "Ayşe Hanım'ı": the title the book may not have
        # "Ali'nin Annesi" is not Ali: whose mother she is does not name her
        fits = [(p, _fit(words, _spoken(re.sub(r"\S+['’]n?[ıiuü]n(?=\s)", " ", p["name"]) if len(words) == 1 else p["name"]))) for p in people]
        written = [p for p, how in fits if how == 2]
        written = [p for p in written if len(_spoken(p["name"])) == len(words)] or written                     # "Ahmet" beside "Ahmet Yılmaz"
        if written or any(how == 1 for _p, how in fits):
            return written + [p for p, how in fits if how == 1]
        if hits := [p for p in people if all(any(t.startswith(w) for t in fold(p["name"]).split()) for w in words)]:
            return hits
    return []


def sure(name: str, called: str) -> bool:
    """Was the name said as it is written ("Ahmet" for "Ahmet Yılmaz")? "Berke" for "Berk" fits too, but may be somebody else, and so may
    "Yıldır" for "Yıldırım": it is asked about."""
    plain = _spoken(name)
    return bool(plain) and _fit(plain, _spoken(called)) == 2


_CALLED = {"bey", "hanim", "abi", "abim", "abla", "ablam", "hoca", "hocam", "usta", "amca", "teyze", "dayi", "hala", "kardes"}


def _spoken(name: str) -> list[str]:
    """The words of a name; what stands behind an apostrophe is an ending and not part of it."""
    return fold(re.sub(r"[^\w\s.()+&/-]", " ", re.sub(r"['’][^\W\d]+", "", str(name or "")))).split()          # "Kerem❤️" is Kerem


def _is_it(said: str, name: str) -> bool:
    """Is this the name with an ending, as Turkish puts it: "aliye" Ali, "ahmede" Ahmet, "ablamla" Abla; not "nuri" for Nur (that is "nuru")?"""
    if len(name) < 2 or not said.startswith(name[:-1]):
        return False
    vowels = [c for c in name if c in "aeiou"]
    high = "u" if vowels and vowels[-1] in "ou" else "i"
    if name[-1] in "aeiou":
        ends = rf"y[ae]|y{high}|n{high}n|d[ae]n?|yl[ae]|m(?:{high}z)?(?:[ae]|{high}|{high}n|d[ae]n?|l[ae])" + (rf"|n[ae]|n{high}|nd[ae]n?" if name[-2:] in ("si", "su") else "")        # "annesine"
        return bool(re.fullmatch(re.escape(name) + f"(?:{ends})", said))
    ends = rf"(?:{high}m(?:{high}z)?)?(?:[ae]|{high}|{high}n|[dt][ae]n?|l[ae])"
    soft = {"p": "b", "k": "g", "t": "d"}.get(name[-1])
    return bool(re.fullmatch(re.escape(name) + ends, said) or soft and re.fullmatch(re.escape(name[:-1] + soft) + rf"(?:{high}m(?:{high}z)?)?(?:[ae]|{high}|{high}n)", said))


def _fit(words: list[str], name: list[str]) -> int:
    """2: every word said stands in the name; 1: some of them with an ending; 0: not this name. An initial stands for its name ("Ahmet Y")."""
    how, left = 2, list(name)
    for i, w in enumerate(words):
        # nobody is called by a title alone: "Beyda" is not every "… Bey"
        free = [t for k, t in enumerate(name) if t in left and (i or not k or t not in _CALLED)]
        hit = next((t for t in free if t == w), None) or (next((t for t in free if i and len(w) == 1 and t.startswith(w)), None))
        if hit is None:
            hit, how = next((t for t in free if _is_it(w, t)), None), 1
        if hit is None:
            return 0
        left.remove(hit)
    return how if words else 0


def _as_said(name: str, rows: list, called) -> list:
    """"proje ekibine", "Ahmet'e": the name with its ending, and without the title the book may not have."""
    from core import turkish
    words = _spoken(name)
    for said in (words, words[:1] + [w for w in words[1:] if not any(turkish.alike(w, t) for t in _CALLED)]):
        hits = [r for r in rows if said and all(any(turkish.alike(w, t) for t in turkish.fold(called(r)).split()) for w in said)]
        if hits:
            return hits
    return []


def summary() -> str:
    data = load()
    people = data["people"]
    if not people:
        return "Rehber henüz alınmadı."
    named = [p for p in people if p["name"]]
    twice = [n for n, k in Counter(p["name"] for p in named).items() if k > 1]
    lands: Counter = Counter()
    for p in people:
        code = next((c for c in sorted(COUNTRIES, key=len, reverse=True) if p["phone"].startswith(c)), "")
        if p["phone"]:
            lands[COUNTRIES.get(code, "diğer")] += 1
    lines = [f"Toplam {len(people)} kişi: {len(named)} adlı, {sum(1 for p in people if p['phone'])} numaralı, "
             f"{sum(1 for p in people if p['saved'])} rehberinde kayıtlı.", f"Grup: {len(data['groups'])}"]
    if lands:
        lines.append("Ülkeler: " + ", ".join(f"{k} {v}" for k, v in lands.most_common(6)))
    if twice:
        lines.append(f"Aynı adla birden çok kayıt ({len(twice)}): " + ", ".join(twice[:10]))
    return "\n".join(lines)


def listing() -> str:
    return "\n".join(f"{p['name'] or '(adsız)'} · {'+' + p['phone'] if p['phone'] else 'numara görünmüyor'}" for p in load()["people"])
