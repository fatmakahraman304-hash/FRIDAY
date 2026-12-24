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
from collections import Counter
from pathlib import Path

from core import statefile
from core.action_risk import fold

FILE = Path(__file__).resolve().parent.parent / "config" / "whatsapp_contacts.json"
COUNTRIES = {"90": "Türkiye / KKTC", "49": "Almanya", "44": "İngiltere", "357": "Kıbrıs", "1": "ABD / Kanada", "31": "Hollanda",
             "33": "Fransa", "994": "Azerbaycan", "7": "Rusya / Kazakistan", "43": "Avusturya", "32": "Belçika"}


def digits(text) -> str:
    """'0533 123 45 67' and '+90 533 …' are the same number: international digits, Turkey when none is given."""
    raw = str(text or "").strip()
    d = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        return d
    if d.startswith("00"):
        return d[2:]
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
    for p in [*old, *new]:
        name, phone = " ".join(str(p.get("name") or "").split()), digits(p.get("phone"))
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
        name, phones = "", []
        for line in card.splitlines():
            head, _, value = line.partition(":")
            key = head.split(";")[0].split(".")[-1].upper()
            if "QUOTED-PRINTABLE" in head.upper():
                value = quopri.decodestring(value.encode()).decode("utf-8", "replace")
            value = value.replace("\\,", ",").replace("\\;", ";").strip()
            if key == "FN" and value:
                name = value
            elif key == "N" and not name:
                parts = value.split(";")
                name = " ".join(x for x in (parts[1:2] + parts[2:3] + parts[0:1]) if x)
            elif key == "TEL" and value:
                phones.append(value)
        people += [{"name": name, "phone": t, "saved": True} for t in dict.fromkeys(phones)]
    return people


def _csv(text: str) -> list:
    people = []
    for row in csv.DictReader(io.StringIO(text)):
        name = (row.get("Name") or " ".join(x for x in (row.get("First Name"), row.get("Middle Name"), row.get("Last Name")) if x)
                or "").strip()
        for key, value in row.items():
            if key and value and re.search(r"phone.*(value|\d$)|^(mobile|telefon|phone)", key, re.I):
                people += [{"name": name, "phone": t, "saved": True} for t in value.split(":::") if digits(t)]
    return people


def import_file(path) -> dict:
    path = Path(str(path)).expanduser()
    if not path.is_file():
        raise ValueError(f"'{path.name}' bir dosya değil ya da yerinde yok")
    text = path.read_text("utf-8-sig", errors="replace")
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
    """Exact name or number first; otherwise everyone whose name holds all the words said."""
    want, people = fold(name), load()["people"]
    if not want:
        return []
    number = digits(name)
    if len(number) >= 10:
        return [p for p in people if p["phone"] == number]
    exact = [p for p in people if fold(p["name"]) == want]
    if exact:
        return exact
    words = want.split()
    near = [p for p in people if all(any(t.startswith(w) for t in fold(p["name"]).split()) for w in words)]
    return near or _as_said(name, people, lambda p: p["name"])


def sure(name: str, called: str) -> bool:
    """Was the name said as it is written ("Ahmet" for "Ahmet Yılmaz")? "Berke" for "Berk" fits too, but may be somebody else: it is asked about."""
    plain = fold(re.sub(r"['’][^\W\d]+", "", str(name or ""))).split()
    return bool(plain) and all(any(t.startswith(w) for t in fold(called).split()) for w in plain)


_CALLED = {"bey", "hanim", "abi", "abim", "abla", "ablam", "hoca", "hocam", "usta", "amca", "teyze", "dayi", "hala", "kardes"}


def _as_said(name: str, rows: list, called) -> list:
    """"Ahmet'e", "anneme", "Ayşe Hanım'ı": the name with its ending, and without the title the book may not have."""
    from core import turkish
    words = turkish.fold(re.sub(r"['’][^\W\d]+", "", str(name or ""))).split()
    for said in (words, [w for w in words if not any(turkish.alike(w, t) for t in _CALLED)]):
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
