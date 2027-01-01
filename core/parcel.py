"""What an assignment, a zoning paper or the user says about the parcel: its size, how far the building stays from its edges, how much may be
built. Read by arithmetic from the words, so that a figure written there is the figure used, whatever a model made of it.

    read("Arsa 24x26 m, çekme ön 5 yan ve arka 3 m, TAKS 0,30, emsal 0,60, Yençok 9,50")
        -> {"width": 24, "depth": 26, "setbacks": {"front": 5, "side": 3, "back": 3}, "taks": .3, "kaks": .6, "max_height": 9.5}
    apply(plan, text)   -> [what was set or corrected, in words]; the plan's "site" now says what the text says

Only what is written: a parcel known by its area alone gets no invented sides, and the size of a room is not the size of the parcel.
"""
from __future__ import annotations

import json
import math
import re

from core.turkish import number

_ONE = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u", "×": "x", "²": "2", "’": "'", "′": "'", "–": "-", "—": "-", "＊": "*", "\u00a0": " "})
_WORDS = "sifir|bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz|on|yirmi|otuz|kirk|elli|altmis|yetmis|seksen|doksan|yuz|bucuk"
_N = r"(\d+(?:[.,]\d+)?)"
_U = r"\s*(cm\b|santim\w*|mt\b|m\b|metre\w*)?"
_PAIR = re.compile(rf"(?<![\d.,]){_N}{_U}\s*(?:x|\*|'?\s?(?:ye|ya|e|a)\b|carpi)\s*{_N}{_U}")
_LAND = r"arsa|parsel|arazi"
_OTHER = (r"salon|oda|mutfak|banyo|hol|antre|balkon|teras|garaj|otopark|havuz|bina|yapi\b|taban otur|oturum|ev\b|evin|konut|villa|kutle|avlu|merdiven|dukkan|atolye|depo|bahce(?! mesafe)|cephe|kat\b|kapi|pencere|kolon|aks")


def _plain(text: str) -> str:
    """Small letters without marks, "ön" told from "on" (ten), numbers in words as figures."""
    t = str(text or "").replace("İ", "i").replace("I", "ı").lower()
    t = re.sub(r"\bön(?=\b|d|ü|c)", "front_", t).translate(_ONE)
    t = re.sub(r"\bon (?=(?:bahce|cekme|mesafe|taraf)\w*)", "front_ ", t)
    t = re.sub(r"\byuzde\s+", "% ", t)

    def digits(m) -> str:
        said = m[0].rstrip()
        words, end = said, ""
        got = number(words)
        if got is None and (k := re.match(r"(.*?)(ser|sar|er|ar|ye|ya|e|a)$", said)):
            words, end = k[1], k[2]
            got = number(words)
        if got is None or words == "bir" or words == "yuz" and end:
            return m[0]
        return f"{got:g}{chr(39) + end if end else ''}" + m[0][len(said):]
    return re.sub(rf"\b(?:(?:{_WORDS})\s+)*(?:{_WORDS})(?:ser|sar|er|ar|ye|ya|e|a)?\b", digits, t)


def _metres(n: str, unit: str | None, other: str | None = None) -> float:
    v = float(n.replace(",", "."))
    return v / 100 if (unit or other or "").startswith(("cm", "sant")) else v


def _about_land(t: str, begin: int, end: int) -> bool:
    """Is the nearest thing these figures can belong to the parcel, and not a room or the building?"""
    first, final = max(0, begin - 600), min(len(t), end + 200)          # a sentence, however long the paper is
    sentence = max(first, max(t.rfind(c, first, begin) for c in ("\n", ";")) + 1)
    stop = min((k for k in (t.find(c, end, final) for c in ("\n", ";")) if k >= 0), default=final)
    if (dot := re.search(r"[.!?]\s", t[end:stop])) is not None:
        stop = end + dot.start()
    for dot in re.finditer(r"[a-z)][.!?]\s", t[sentence:begin]):
        sentence, last = sentence, sentence + dot.end()
        if re.search(rf"\b(?:{_LAND}|{_OTHER})", t[last:begin]):
            sentence = last
            break
    best = None
    for m in re.finditer(rf"\b(?:({_LAND})|(?:{_OTHER}))", t[sentence:stop]):
        at = sentence + m.start()
        gap = begin - (sentence + m.end()) if at < begin else at - end + 6           # what comes first is what is described
        if gap < 70 and (best is None or gap < best[0]):
            best = (gap, bool(m[1]))
    return bool(best and best[1])


def _size(t: str) -> dict:
    for m in _PAIR.finditer(t):
        w, d = _metres(m[1], m[2], m[4]), _metres(m[3], m[4], m[2])
        if 3 <= w <= 2000 and 3 <= d <= 2000 and _about_land(t, m.start(), m.end()):
            return {"width": w, "depth": d}
    side = rf"\W{{0,3}}(?:\w+ ){{0,2}}?\W{{0,2}}{_N}{_U}"
    for a, b in (("en(?:i|inde)?|genisli\\w+|cephe(?:si|sinin)?(?: uzunlugu| genisligi)?|yol cephesi", "boy(?:u|unda)?|uzunlu\\w+|derinli\\w+"),):
        for m in re.finditer(rf"\b(?:{a}){side}[^.;\n]{{0,25}}?\b(?:{b}){side}", t):
            if re.search(rf"\b(?:{_LAND})", t[max(0, m.start() - 60):m.end() + 30]) and not re.search(r"\b(?:salon|oda|bina|ev\b)", t[max(0, m.start() - 25):m.end()]):
                return {"width": _metres(m[1], m[2], m[4]), "depth": _metres(m[3], m[4], m[2])}
        for m in re.finditer(rf"\b(?:{b}){side}[^.;\n]{{0,25}}?\b(?:{a}){side}", t):
            if re.search(rf"\b(?:{_LAND})", t[max(0, m.start() - 60):m.end() + 30]):
                return {"width": _metres(m[3], m[4], m[2]), "depth": _metres(m[1], m[2], m[4])}
    # the figure first: "18 metre cepheli, 30 metre derinliğinde arsa"
    if (m := re.search(rf"(?<![\d.,]){_N}{_U}\s*(?:cephe\w*|genis\w*|en(?:i|li|inde)?\b)[^.;\n]{{0,25}}?(?<![\d.,]){_N}{_U}\s*(?:derin\w*|boy\w*|uzun\w*)", t)) and \
            re.search(rf"\b(?:{_LAND})", t[max(0, m.start() - 60):m.end() + 40]) and not re.search(r"\b(?:salon|oda|bina|ev\b)", t[max(0, m.start() - 25):m.end()]):
        return {"width": _metres(m[1], m[2], m[4]), "depth": _metres(m[3], m[4], m[2])}
    if (m := re.search(rf"\bkare\b(?! ?metre)[^.;\n]{{0,40}}?\bkenar\w*\W{{0,3}}{_N}{_U}|\bkenar\w*\W{{0,3}}{_N}{_U}[^.;\n]{{0,30}}?\bkare\b", t)) and re.search(rf"\b(?:{_LAND})", t[max(0, m.start() - 40):m.end() + 40]):
        v = _metres(m[1] or m[3], m[2] or m[4])
        return {"width": v, "depth": v}
    for m in re.finditer(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?(?:\.\d+)?)\s*(m2|metre ?kare|donum|dekar)", t):
        if _about_land(t, m.start(), m.end()):
            v = float(m[1].replace(".", "") if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", m[1]) else m[1].replace(",", "."))
            return {"area": v * (1000 if m[2][0] == "d" else 1)}
    return {}


def _ratio(t: str, names: str, most: float) -> float | None:
    m = re.search(rf"\b(?:{names})\s*(?:\(\s*[a-z]+\s*\)|[a-z]+\)?)?\s*(?:deger\w*|oran\w*|siniri|limiti)?\s*(?:en (?:cok|fazla)|maks\w*|max\w*|azami)?\s*[:=]?\s*(%?)\s*{_N}\s*(%?)", t)
    if not m:
        return None
    v = float(m[2].replace(",", "."))
    v = v / 100 if m[1] or m[3] or v > most else v
    return round(v, 4) if 0 < v <= most else None


_SIDES = (("front", r"front_\w*|yoldan|yol (?:cephesinden|tarafindan)"), ("side", r"yan(?:lar|dan|lardan|da|larda)?|komsu\w*(?: parsel\w*)?"), ("back", r"arka(?:dan|da|si|sindan)?"))
_ANY = "|".join(f"(?:{p})" for _s, p in _SIDES)


def _setbacks(t: str) -> dict:
    if not re.search(r"cekme|cekil|cekilecek|bahce mesafe|yaklasma|\b(?:front_|yan|arka)\w* bahce", t):
        return {}
    if m := re.search(rf"cekme\w*[^\d.;]{{0,30}}{_N}\s*m?\s*[/-]\s*{_N}\s*m?\s*[/-]\s*{_N}", t):
        return dict(zip(("front", "side", "back"), (float(v.replace(",", ".")) for v in m.groups())))
    out: dict = {}
    if m := re.search(rf"\b(?:her|tum|butun|dort) (?:yon|cephe|taraf|kenar|yan|sinir)\w*[^\d.;]{{0,25}}{_N}{_U}|{_N}{_U}\s*(?:cekme|geri)[^.;]{{0,20}}\b(?:her|tum|butun|dort) (?:yon|cephe|taraf)", t):
        v = _metres(m[1] or m[3], m[2] or m[4])
        if v <= 30:
            out = {"front": v, "side": v, "back": v}
    word = r"(?:\s*(?:bahce\w*|cekme\w*|mesafe\w*|cephe\w*|sinir\w*|parsel\w*|taraf\w*|en az|minimum|min\.?|asgari|icin|ise|de|da|ve|ile|[,/:=(+-])){0,8}\s*"
    for m in re.finditer(rf"\b((?:{_ANY})(?:{word}\b(?:{_ANY})){{0,3}}){word}{_N}('(?:er|ar|ser|sar))?{_U}", t):
        if re.search(r"cephe(?:si|nin)?\b", m[0]) and not re.search(r"cephe\w*(?:den|dan)|cekme|bahce", m[0]):
            continue                                                   # "ön cephesi 20 m" is how wide the parcel is
        v = _metres(m[2], m[4])
        if v <= 30:
            for side, p in _SIDES:
                if re.search(rf"\b(?:{p})", m[1]):
                    out[side] = v
    return out


def _limits(t: str) -> dict:
    out: dict = {}
    if m := re.search(rf"\b(?:a|b|bl|ayrik|bitisik|blok)\s*-?\s*(\d{{1,2}})\s*/\s*{_N}\s*/\s*{_N}", t):                              # A-3/0,30/0,90
        out = {"max_floors": int(m[1]), "taks": float(m[2].replace(",", ".")), "kaks": float(m[3].replace(",", "."))}
    if (v := _ratio(t, r"taks|t\.a\.k\.s\.?|taban alani kat ?sayisi", 1)) is not None:
        out["taks"] = v
    if (v := _ratio(t, r"kaks|k\.a\.k\.s\.?|kat alani kat ?sayisi|emsal|e(?=\s*[:=])", 10)) is not None:
        out["kaks"] = v
    most = r"(?:en (?:cok|fazla)|maks\w*\.?|max\w*\.?|azami)"
    for m in re.finditer(rf"\b(?:yencok|h\s?-?\s?max\.?|h(?=\s*[:=])|gabari|{most} (?:bina )?yuksekli\w*|(?:bina )?yuksekli\w* (?:{most}|siniri|limiti))[^\d;\n]{{0,16}}{_N}\s*(m\b|mt\b|metre\w*|kat\w*)?", t):
        v = float(m[1].replace(",", "."))
        if (m[2] or "").startswith("kat"):
            out["max_floors"] = int(v)
        elif 2.5 <= v <= 400:
            out["max_height"] = v
    for shape in (rf"\b{most} (?:kat (?:adedi|sayisi)\s*[:=]?\s*)?(\d{{1,2}}) ?kat", rf"\b{most} kat (?:adedi|sayisi)\W{{0,3}}(\d{{1,2}})\b", r"\bkat (?:adedi|sayisi|siniri)\s*[:=]\s*(\d{1,2})\b", rf"\bkat (?:adedi|sayisi)\s+{most}\s+(\d{{1,2}})\b",
                  r"\b(\d{1,2}) ?kat(?:i|tan)? (?:gecme|asma|fazla ol(?:ma|am))", r"\bnizam\W{0,3}(\d{1,2}) ?kat", r"\bkat (?:izni|yuksekligi|hakki)\W{0,3}(\d{1,2})\b", r"\b(\d{1,2}) kat(?:a)? (?:imar\w*|izin\w*|izni|hakki)"):
        if m := re.search(shape, t):
            if 1 <= int(m[1]) <= 80:
                out["max_floors"] = int(m[1])
                break
    else:
        if (m := re.search(r"\b(?:z|zemin)(?: kat)?\s*\+\s*(\d{1,2})\b", t)) and re.search(rf"imar|izin|nizam|{most}|gecme", t[max(0, m.start() - 40):m.end() + 25]):
            out["max_floors"] = int(m[1]) + 1
    return out


_NORTH = {"guney": 0, "kuzey": 180, "dogu": 90, "bati": 270}           # the road lies at the front of the plan: which way north then is, clockwise from up


def _road(t: str) -> str:
    way = r"(kuzey|guney|dogu|bati)(?!\w*(?:dogu|bati))"
    if m := re.search(rf"\byol\w*(?: cephesi| tarafi)?(?: \w+){{0,2}}? {way}\w*", t) or re.search(rf"\b{way}(?:de|da|inde|sinde|deki|daki|den|dan|i|si|yi|e|ye|ya)?(?: \w+){{0,3}}? yol", t):
        return m[1]
    return ""


def read(text: str) -> dict:
    t = _plain(text)
    out = {**_size(t), **_limits(t)}
    if back := _setbacks(t):
        out["setbacks"] = back
    if way := _road(t):
        out["road_side"] = way
    if m := re.search(r"PARCEL CORNERS[^\[\n]*(\[\[[-\d., \[\]]{5,8000}\]\])", str(text or "")):          # measured in a drawing (core/dxf_read.py)
        corners = json.loads(m[1])
        if 3 <= len(corners) <= 60 and all(len(p) == 2 for p in corners):
            out = {k: v for k, v in out.items() if k not in ("width", "depth", "area")}
            out["corners"] = corners
    if m := re.search(r"\b(?:ada)\s*(?:no)?\W{0,3}(\d+)\W{1,4}(?:parsel)\s*(?:no)?\W{0,3}(\d+)", t):
        out["name"] = f"Ada {m[1]} Parsel {m[2]}"
    return out


SAID = {"taks": "TAKS", "kaks": "emsal", "max_height": "en fazla yükseklik", "max_floors": "en fazla kat"}
_SIDE_SAID = {"front": "ön", "side": "yan", "back": "arka"}


def _written(v) -> str:
    return f"{v:g}".replace(".", ",")


def _box(boundary) -> tuple | None:
    try:
        xs, ys = zip(*((float(p[0]), float(p[1])) for p in boundary))
        return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError, IndexError, KeyError):
        return None


def _same_shape(boundary, corners) -> bool:
    """The same corners in the same order, wherever the whole lies and with whichever it begins."""
    try:
        a, b = [(float(x), float(y)) for x, y in boundary], [(float(x), float(y)) for x, y in corners]
    except (TypeError, ValueError):
        return False
    if len(a) != len(b):
        return False
    for start in range(len(b)):
        turned = b[start:] + b[:start]
        dx, dy = turned[0][0] - a[0][0], turned[0][1] - a[0][1]
        if all(math.dist((x + dx, y + dy), q) < 0.02 for (x, y), q in zip(a, turned)):
            return True
    return False


def apply(plan: dict, text: str) -> list[str]:
    facts = read(text)
    if not isinstance(plan, dict) or not facts:
        return []
    had = isinstance(plan.get("site"), dict)
    site, notes = dict(plan["site"]) if had else {}, []
    if "width" in facts:
        w, d, box = facts["width"], facts["depth"], _box(site.get("boundary") or [])
        size = (box[2] - box[0], box[3] - box[1]) if box else None
        fits = size and any(abs(size[0] - a) < 0.02 * a and abs(size[1] - b) < 0.02 * b for a, b in ((w, d), (d, w)))
        if not fits and not (box and len(site["boundary"]) > 4 and max(size) <= 1.02 * max(w, d)):       # a crooked parcel within these sides is left as drawn
            x, y = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2) if box else (0.0, 0.0)
            site["boundary"] = [[x - w / 2, y - d / 2], [x + w / 2, y - d / 2], [x + w / 2, y + d / 2], [x - w / 2, y + d / 2]]
            site.pop("edge_setbacks", None)
            site.setdefault("road", "front")
            notes.append(f"arsa {_written(w)} × {_written(d)} m" + (f" (okunan {_written(round(size[0], 2))} × {_written(round(size[1], 2))} düzeltildi)" if size else ""))
    if "corners" in facts and not _same_shape(site.get("boundary"), facts["corners"]):
        site["boundary"] = [list(map(float, p)) for p in facts["corners"]]
        site.pop("edge_setbacks", None)
        site.pop("road_edges", None)
        site["north"] = 0.0                                            # drawn with the north up; the road lies where it is said to
        site["road"] = {"guney": "front", "kuzey": "back", "dogu": "right", "bati": "left"}.get(facts.get("road_side", ""), site.get("road", "front"))
        land = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(site["boundary"], [*site["boundary"][1:], site["boundary"][0]]))) / 2
        notes.append(f"arsa sınırı çizimden: {len(site['boundary'])} köşe, {_written(round(land, 2))} m²")
    if "setbacks" in facts:
        now = dict(site.get("setbacks") or {})
        for side, v in facts["setbacks"].items():
            if now.get(side) is None or abs(float(now[side]) - v) > 1e-6:
                notes.append(f"{_SIDE_SAID[side]} çekme {_written(v)} m" + (f" (okunan {_written(float(now[side]))} düzeltildi)" if now.get(side) is not None else ""))
                now[side] = v
                site.pop("edge_setbacks", None)
        site["setbacks"] = now
    for key, said in SAID.items():
        if key in facts:
            try:
                same = site.get(key) is not None and abs(float(site[key]) - facts[key]) < 1e-6
            except (TypeError, ValueError):
                same = False
            if not same:
                notes.append(f"{said} {_written(facts[key])}" + (f" (okunan {site[key]} düzeltildi)" if site.get(key) is not None else ""))
                site[key] = facts[key]
    if facts.get("road_side") and site.get("north") is None and site.get("boundary"):
        site["north"] = _NORTH[facts["road_side"]]
        site.setdefault("road", "front")
    if facts.get("name"):
        site.setdefault("name", facts["name"])
    if site and (had or len(site) > (1 if "name" in site else 0)):
        site.setdefault("name", "Arsa")
        plan["site"] = site
    if facts.get("area") and not site.get("boundary"):
        notes.append(f"arsa {_written(facts['area'])} m²; eni ve boyu yazmıyor, söylersen çekme mesafelerini de denetlerim")
    return notes
