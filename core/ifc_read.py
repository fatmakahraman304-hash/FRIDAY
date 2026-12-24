"""
Reading a building model that came from somebody else (IFC 2x3 / 4 / 4x3, from Revit, ArchiCAD, Allplan …) with nothing but Python:
what is in it, what is missing in it, and what changed since the last one.

Numbers come only from what the file states. An area nobody wrote is reported as missing, never worked out or guessed.
Shapes are not read: a wall whose outline alone was redrawn is not seen by compare().
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

MAX_BYTES = 400_000_000
_REC = re.compile(r"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\(((?:[^';]++|'(?:[^']++|'')*+')*+);")          # the last bracket is still on it
_REF = re.compile(r"#(\d+)")
KINDS = {
    "IFCWALL": "duvar", "IFCWALLSTANDARDCASE": "duvar", "IFCWALLELEMENTEDCASE": "duvar", "IFCCURTAINWALL": "giydirme cephe", "IFCDOOR": "kapı",
    "IFCDOORSTANDARDCASE": "kapı", "IFCWINDOW": "pencere", "IFCWINDOWSTANDARDCASE": "pencere", "IFCSLAB": "döşeme", "IFCSLABSTANDARDCASE": "döşeme",
    "IFCSLABELEMENTEDCASE": "döşeme", "IFCROOF": "çatı", "IFCCOLUMN": "kolon", "IFCCOLUMNSTANDARDCASE": "kolon", "IFCBEAM": "kiriş",
    "IFCBEAMSTANDARDCASE": "kiriş", "IFCSTAIR": "merdiven", "IFCRAMP": "rampa", "IFCRAILING": "korkuluk", "IFCCOVERING": "kaplama", "IFCFOOTING": "temel",
    "IFCPILE": "kazık", "IFCFURNISHINGELEMENT": "mobilya", "IFCFURNITURE": "mobilya", "IFCSANITARYTERMINAL": "vitrifiye", "IFCFLOWTERMINAL": "tesisat ucu",
    "IFCTRANSPORTELEMENT": "asansör", "IFCBUILDINGELEMENTPROXY": "türü yazılmamış eleman",
    "IFCMEMBER": "profil", "IFCMEMBERSTANDARDCASE": "profil", "IFCPLATE": "levha / panel", "IFCPLATESTANDARDCASE": "levha / panel", "IFCSTAIRFLIGHT": "merdiven kolu",
    "IFCRAMPFLIGHT": "rampa kolu", "IFCELEMENTASSEMBLY": "birleşik eleman", "IFCREINFORCINGBAR": "donatı çubuğu", "IFCREINFORCINGMESH": "hasır donatı",
    "IFCSHADINGDEVICE": "güneş kırıcı", "IFCCHIMNEY": "baca", "IFCSYSTEMFURNITUREELEMENT": "mobilya", "IFCGEOGRAPHICELEMENT": "arazi elemanı",
    "IFCFLOWSEGMENT": "boru / kanal", "IFCFLOWFITTING": "tesisat bağlantısı", "IFCDUCTSEGMENT": "hava kanalı", "IFCDUCTFITTING": "kanal bağlantısı", "IFCPIPESEGMENT": "boru",
    "IFCPIPEFITTING": "boru bağlantısı", "IFCCABLECARRIERSEGMENT": "kablo tavası", "IFCCABLECARRIERFITTING": "kablo tavası bağlantısı", "IFCCABLESEGMENT": "kablo",
    "IFCAIRTERMINAL": "menfez", "IFCLIGHTFIXTURE": "aydınlatma armatürü", "IFCOUTLET": "priz", "IFCSWITCHINGDEVICE": "anahtar", "IFCFIRESUPPRESSIONTERMINAL": "sprinkler",
    "IFCFLOWCONTROLLER": "vana / damper", "IFCVALVE": "vana", "IFCDAMPER": "damper", "IFCFLOWMOVINGDEVICE": "pompa / fan", "IFCPUMP": "pompa", "IFCFAN": "fan",
    "IFCENERGYCONVERSIONDEVICE": "mekanik cihaz", "IFCBOILER": "kazan", "IFCUNITARYEQUIPMENT": "klima cihazı", "IFCFLOWSTORAGEDEVICE": "depo", "IFCTANK": "depo",
    "IFCFLOWTREATMENTDEVICE": "filtre / arıtma", "IFCELECTRICDISTRIBUTIONBOARD": "elektrik panosu", "IFCDISTRIBUTIONELEMENT": "tesisat elemanı",
    "IFCDISTRIBUTIONFLOWELEMENT": "tesisat elemanı", "IFCDISTRIBUTIONCONTROLELEMENT": "kontrol cihazı",
}
# what the common property sets (Pset_DoorCommon, Pset_WallCommon …) say of an element, and how it is told
FACTS = {"FireRating": "yangın dayanımı", "IsExternal": "dış eleman", "LoadBearing": "taşıyıcı", "ThermalTransmittance": "U değeri", "AcousticRating": "ses yalıtımı"}
_WANT = {*KINDS, "IFCPROJECT", "IFCBUILDINGSTOREY", "IFCSPACE", "IFCRELCONTAINEDINSPATIALSTRUCTURE", "IFCRELAGGREGATES", "IFCRELDEFINESBYPROPERTIES",
         "IFCRELDEFINESBYTYPE", "IFCELEMENTQUANTITY", "IFCQUANTITYAREA", "IFCPROPERTYSET", "IFCPROPERTYSINGLEVALUE", "IFCUNITASSIGNMENT", "IFCSIUNIT",
         "IFCCONVERSIONBASEDUNIT", "IFCMEASUREWITHUNIT", "IFCAPPLICATION", "IFCLOCALPLACEMENT", "IFCAXIS2PLACEMENT3D"}
_PREFIX = {"MILLI": 1e-3, "CENTI": 1e-2, "DECI": 1e-1, "KILO": 1e3}


class IfcError(RuntimeError):
    pass


def split(args: str) -> list[str]:
    """The arguments of a record at the top level: "'a,b',(#1,#2),$" → three."""
    out, depth, quoted, start = [], 0, False, 0
    for i, c in enumerate(args):
        if c == "'":
            quoted = not quoted
        elif quoted:
            continue
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "," and depth == 0:
            out.append(args[start:i].strip())
            start = i + 1
    return [*out, args[start:].strip()]


def _utf8(s: str) -> str:
    """Some programs write plain UTF-8 although the format says otherwise."""
    try:
        return s.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return s


def text(raw: str) -> str:
    """A STEP string: 'Kap\\X2\\0131\\X0\\' → Kapı."""
    raw = str(raw or "").strip()
    if len(raw) < 2 or raw[0] != "'" or raw[-1] != "'":
        return ""
    s = raw[1:-1].replace("''", "'")
    s = _utf8(s)

    def wide(m):
        try:
            return bytes.fromhex(m.group(2)).decode("utf-16-be" if m.group(1) == "2" else "utf-32-be", "replace")
        except ValueError:
            return ""
    s = re.sub(r"\\X([24])\\([0-9A-Fa-f]+)\\X0\\", wide, s)
    s = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\S\\(.)", lambda m: chr((ord(m.group(1)) + 128) % 0x110000), s)
    return " ".join(re.sub(r"\\P[A-I]\\", "", s).replace("\\\\", "\\").split())[:200]


def number(raw: str) -> float | None:
    m = re.fullmatch(r"(?:[A-Z0-9_]+\()?\s*([-+]?\d+(?:\.\d*)?(?:[Ee][-+]?\d+)?)\s*\)?", str(raw or "").strip(), re.I)
    return float(m.group(1)) if m else None


def _plain(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _value(raw: str) -> str:
    """IFCBOOLEAN(.T.) → evet · IFCLABEL('EI 60') → EI 60 · IFCTHERMALTRANSMITTANCEMEASURE(1.8) → 1,8 · '' when nothing is said."""
    m = re.match(r"\s*IFC\w+\s*\((.*)\)\s*$", raw, re.S)
    inner = m.group(1).strip() if m else raw.strip()
    if inner in (".T.", ".F."):
        return "evet" if inner == ".T." else "hayır"
    if inner.startswith("'"):
        return text(inner)
    n = number(inner)
    return f"{n:.3g}".replace(".", ",") if n else ""


def refs(raw: str) -> list[int]:
    return [int(n) for n in _REF.findall(raw or "")]


def _one(raw: str) -> int | None:
    got = refs(raw)
    return got[0] if got else None


def read(path: Path) -> dict:
    """{"name", "program", "schema", "storeys": [{"name", "z"}], "rooms": [...], "items": [...], "notes": [...]}"""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise IfcError(f"dosya çok büyük ({path.stat().st_size / 1e6:.0f} MB)")
    src = path.read_bytes().decode("latin-1")
    if not src.lstrip("\ufeffï»¿ \r\n\t").startswith("ISO-10303-21"):
        raise IfcError("bu bir IFC dosyası değil ya da sıkıştırılmış/XML türü; düz .ifc olarak dışa aktar")
    if "END-ISO-10303-21" not in src[-4000:]:
        raise IfcError("dosya yarım kalmış; yeniden indir ya da dışa aktar")
    m = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", src[:20000])
    schema = m.group(1).upper() if m else "?"
    rec: dict[int, tuple[str, str]] = {}
    whole = 0
    for m in _REC.finditer(src):
        whole += 1
        kind = m.group(2).upper()
        if kind in _WANT:
            rec[int(m.group(1))] = (kind, m.group(3).rstrip()[:-1])
    torn = len(re.findall(r"(?m)^\s*#\d+\s*=", src)) - whole       # records that begin but cannot be read: a damaged file must not pass for a complete one
    done: dict[int, list[str]] = {}

    def args(i) -> list[str]:
        if i not in done:
            done[i] = split(rec[i][1]) if i in rec else []
        return done[i]

    def at(i, n) -> str:
        a = args(i)
        return a[n] if n < len(a) else "$"

    def kind(i) -> str:
        return rec[i][0] if i in rec else ""
    by = defaultdict(list)
    for i, (k, _a) in rec.items():
        by[k].append(i)

    # units: lengths to metres, areas to square metres
    metre, square = 1.0, 1.0
    for unit in [u for a in by["IFCUNITASSIGNMENT"][:1] for u in refs(at(a, 0))]:
        size = 1.0
        if kind(unit) == "IFCSIUNIT":
            size = _PREFIX.get(at(unit, 2).strip("."), 1.0)
            if at(unit, 1) == ".AREAUNIT.":
                size **= 2
        elif kind(unit) == "IFCCONVERSIONBASEDUNIT":
            m_ = _one(at(unit, 3))
            base = _one(at(m_, 1)) if m_ else None
            size = (number(at(m_, 0)) or 1.0) if m_ else 1.0
            if base and kind(base) == "IFCSIUNIT":
                size *= _PREFIX.get(at(base, 2).strip("."), 1.0) ** (2 if at(base, 1) == ".AREAUNIT." else 1)
        if at(unit, 1) == ".LENGTHUNIT.":
            metre = size
        elif at(unit, 1) == ".AREAUNIT.":
            square = size

    # who is in what
    inside: dict[int, int] = {}
    for r in by["IFCRELAGGREGATES"]:
        whole = _one(at(r, 4))
        for part in refs(at(r, 5)):
            inside[part] = whole
    for r in by["IFCRELCONTAINEDINSPATIALSTRUCTURE"]:
        whole = _one(at(r, 5))
        for part in refs(at(r, 4)):
            inside[part] = whole

    def storey_of(i) -> int | None:
        seen = set()
        while i is not None and i not in seen:
            if kind(i) == "IFCBUILDINGSTOREY":
                return i
            seen.add(i)
            i = inside.get(i)
        return None
    typed: dict[int, str] = {}
    type_ids = {_one(at(r, 5)) for r in by["IFCRELDEFINESBYTYPE"]}
    type_names, type_sets, points = {}, {}, {}
    where = {i: _one(at(i, 5)) for k in KINDS for i in by[k]}
    spots = {i: _one(at(_one(at(p, 1)), 0)) for i, p in where.items() if p in rec and _one(at(p, 1)) in rec}
    need_points = set(spots.values())
    strange, others = {i for r in by["IFCRELCONTAINEDINSPATIALSTRUCTURE"] for i in refs(at(r, 4)) if i not in rec}, Counter()
    for m in _REC.finditer(src):                                   # second pass: only the few records the first one named
        i = int(m.group(1))
        if i in type_ids:
            said = [*split(m.group(3).rstrip()[:-1]), "", "", "", "", "", ""]
            type_names[i], type_sets[i] = text(said[2]), refs(said[5])
        elif i in strange:
            others[m.group(2).upper()] += 1
        elif i in need_points:
            points[i] = tuple(round((number(v) or 0.0) * metre, 3) for v in split(m.group(3).rstrip()[:-1].strip()[1:-1]))
    del src
    for r in by["IFCRELDEFINESBYTYPE"]:
        for i in refs(at(r, 4)):
            typed[i] = type_names.get(_one(at(r, 5)), "")

    facts: dict[int, dict[str, str]] = defaultdict(dict)

    def learn(who, sets):
        for d in sets:
            name = text(at(d, 2))
            if kind(d) != "IFCPROPERTYSET" or not (name.startswith("Pset_") and name.endswith("Common")):
                continue
            for q in refs(at(d, 4)):
                key = text(at(q, 0)) if kind(q) == "IFCPROPERTYSINGLEVALUE" else ""
                value = _value(at(q, 2)) if key in FACTS else ""
                if value and _plain(value) != _plain(key):            # Revit writes 'Fire Rating' where nobody filled it in
                    for i in who:
                        facts[i].setdefault(key, value)
    for r in by["IFCRELDEFINESBYPROPERTIES"]:
        learn([i for i in refs(at(r, 4)) if kind(i) in KINDS], refs(at(r, 5)))
    for r in by["IFCRELDEFINESBYTYPE"]:                               # what is said of the type holds for each of its kind, unless it says otherwise
        learn([i for i in refs(at(r, 4)) if kind(i) in KINDS], type_sets.get(_one(at(r, 5)), []))

    spaces = set(by["IFCSPACE"])
    areas: dict[int, dict[str, float]] = defaultdict(dict)
    for r in by["IFCRELDEFINESBYPROPERTIES"]:
        mine = [i for i in refs(at(r, 4)) if i in spaces]
        if not mine:
            continue
        for d in refs(at(r, 5)):
            for q in refs(at(d, 5) if kind(d) == "IFCELEMENTQUANTITY" else at(d, 4)):
                if kind(q) == "IFCQUANTITYAREA":
                    name, value = text(at(q, 0)), number(at(q, 3))
                elif kind(q) == "IFCPROPERTYSINGLEVALUE" and at(q, 2).upper().startswith("IFCAREAMEASURE"):
                    name, value = text(at(q, 0)), number(at(q, 2))
                else:
                    continue
                if value is not None:
                    for i in mine:
                        areas[i].setdefault(name, value * square)

    def area(i) -> tuple[float | None, str]:
        got = {re.sub(r"[^a-z]", "", n.lower()): (v, n) for n, v in areas[i].items()}
        for want in ("netfloorarea", "grossfloorarea", "netarea", "grossarea", "area", "alan"):
            if want in got:
                return got[want]
        return None, ""

    storeys = sorted(({"id": i, "name": text(at(i, 2)) or text(at(i, 7)) or "adsız kat", "z": round((number(at(i, 9)) or 0.0) * metre, 3)}
                      for i in by["IFCBUILDINGSTOREY"]), key=lambda s: s["z"])
    floor = {s["id"]: s["name"] for s in storeys}
    rooms = []
    for i in by["IFCSPACE"]:
        long, short = text(at(i, 7)), text(at(i, 2))
        size, said = area(i)
        rooms.append({"guid": text(at(i, 0)), "name": long or short, "no": short if long else "", "storey": floor.get(storey_of(i), ""),
                      "area": None if size is None else round(size, 2), "said": said})
    items, whole_kinds = [], KINDS.keys() - {"IFCELEMENTASSEMBLY"}            # a stair's flight belongs to the stair, but a beam of a truss is a beam
    for k, word in KINDS.items():
        for i in by[k]:
            it = {"guid": text(at(i, 0)), "kind": word, "name": text(at(i, 2)), "type": typed.get(i, "") or text(at(i, 4)),
                  "storey": floor.get(storey_of(i), ""), "part": word not in ("kapı", "pencere") and kind(inside.get(i)) in whole_kinds,
                  "at": points.get(spots.get(i)), "size": None, "facts": facts.get(i, {})}
            if word in ("kapı", "pencere"):
                h, w = number(at(i, 8)), number(at(i, 9))
                it["size"] = (round(w * metre, 3), round(h * metre, 3)) if h and w else None
            items.append(it)
    order = {s["name"]: n for n, s in enumerate(storeys)}
    rooms.sort(key=lambda r: (order.get(r["storey"], 999), r["no"], r["name"]))
    model = {"file": path.name, "name": text(at(by["IFCPROJECT"][0], 2)) if by["IFCPROJECT"] else "", "schema": schema,
             "program": text(at(by["IFCAPPLICATION"][0], 2)) if by["IFCAPPLICATION"] else "", "storeys": [{"name": s["name"], "z": s["z"]} for s in storeys],
             "rooms": rooms, "items": items, "others": dict(others)}
    model["notes"] = ([f"Dosyanın {torn} satırı bozuk, okunamadı; sayılar eksik olabilir."] if torn > 0 else []) + notes(model)
    return model


def tr(value: float, digits=2) -> str:
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")


def notes(m: dict) -> list[str]:
    """What the file leaves out or says twice: things to ask the sender."""
    out, rooms, items = [], m["rooms"], m["items"]

    def some(names) -> str:
        names = [n for n in names if n]
        return f" ({', '.join(names[:4])}{' …' if len(names) > 4 else ''})" if names else ""
    if not m["storeys"]:
        out.append("Kat tanımı yok.")
    if not rooms:
        out.append("Mahal (IfcSpace) yok; alan listesi çıkmaz.")
    bare = [r for r in rooms if r["area"] is None]
    if bare:
        out.append(f"{len(bare)} mahalin alanı yazılmamış{some([r['name'] for r in bare])}.")
    lost = [i for i in items if not i["storey"]]
    if lost:
        out.append(f"{len(lost)} eleman hiçbir kata bağlı değil: {counted(lost)}.")
    odd = [i for i in items if i["kind"] in ("kapı", "pencere") and not i["size"]]
    if odd:
        out.append(f"{len(odd)} kapı/pencerenin ölçüsü yazılmamış.")
    twice = [g for g, n in Counter(x["guid"] for x in [*rooms, *items] if x["guid"]).items() if n > 1]
    if twice:
        out.append(f"{len(twice)} kimlik birden çok elemanda kullanılmış; sürüm karşılaştırması onlarda yanılır.")
    same = [n for n, c in Counter((r["storey"], r["no"]) for r in rooms if r["no"]).items() if c > 1]
    if same:
        out.append(f"Aynı mahal numarası iki kez: {', '.join(n for _s, n in same[:5])}.")
    others = {k: n for k, n in m.get("others", {}).items() if k not in ("IFCOPENINGELEMENT", "IFCVIRTUALELEMENT", "IFCANNOTATION", "IFCGRID", "IFCSPACE")}
    if others:
        out.append(f"{sum(others.values())} eleman sayılmadı, türünü tanımıyorum: {', '.join(f'{n} {k}' for k, n in sorted(others.items(), key=lambda kv: -kv[1])[:4])}.")
    proxy = sum(i["kind"] == KINDS["IFCBUILDINGELEMENTPROXY"] for i in items)
    if proxy:
        out.append(f"{proxy} elemanın türü yazılmamış (proxy).")
    return out


def counted(items: list[dict]) -> str:
    return ", ".join(f"{n} {k}" for k, n in Counter(i["kind"] for i in items if not i["part"]).most_common()) or "eleman yok"


def told(items: list[dict]) -> str:
    """'28 dış, 19 iç; 11 taşıyıcı; yangın dayanımı 42 tanesinde yazılı (M2)': only what the file states."""
    out, outer = [], Counter(i["facts"].get("IsExternal") for i in items)
    if outer["evet"] or outer["hayır"]:
        out.append(", ".join(f"{n} {w}" for n, w in ((outer["evet"], "dış"), (outer["hayır"], "iç"), (outer[None], "tanesinin yeri yazılmamış")) if n))
    bearing = sum(i["facts"].get("LoadBearing") == "evet" for i in items)
    if bearing:
        out.append(f"{bearing} taşıyıcı")
    for key in ("FireRating", "ThermalTransmittance", "AcousticRating"):
        seen = Counter(i["facts"][key] for i in items if i["facts"].get(key))
        if seen:
            out.append(f"{FACTS[key]} {'hepsinde' if sum(seen.values()) == len(items) else f'{sum(seen.values())} tanesinde'} yazılı ({' · '.join(v for v, _n in seen.most_common(4))}{' …' if len(seen) > 4 else ''})")
    return "; ".join(out)


def report(m: dict, long: bool = False) -> str:
    total = sum(r["area"] or 0 for r in m["rooms"])
    out = [f"{m['file']} — {m['name'] or 'adsız proje'} ({m['schema']}{', ' + m['program'] if m['program'] else ''})",
           f"{len(m['storeys'])} kat, {len(m['rooms'])} mahal" + (f", yazılı mahal alanı toplamı {tr(total)} m²" if total else ""), counted(m["items"])]
    for s in m["storeys"]:
        rooms = [r for r in m["rooms"] if r["storey"] == s["name"]]
        out.append(f"\n{s['name']} (kot {tr(s['z'])}): {counted([i for i in m['items'] if i['storey'] == s['name']])}"
                   + (f"; {len(rooms)} mahal, {tr(sum(r['area'] or 0 for r in rooms))} m²" if rooms else ""))
        if long:
            out += [f"  {r['no'] + ' ' if r['no'] else ''}{r['name'] or 'adsız'}: {tr(r['area']) + ' m²' if r['area'] is not None else 'alanı yazılmamış'}" for r in rooms]
    for word in ("kapı", "pencere"):
        sizes = Counter(i["size"] for i in m["items"] if i["kind"] == word and i["size"])
        if sizes:
            out.append(f"\n{word.capitalize()} ölçüleri (en×boy): " + ", ".join(f"{n} adet {tr(w)}×{tr(h)}" for (w, h), n in sizes.most_common(None if long else 6)))
    stated = [(plural, told([i for i in m["items"] if i["kind"] == word])) for word, plural in (("duvar", "Duvarlar"), ("kapı", "Kapılar"), ("pencere", "Pencereler"))]
    if any(line for _p, line in stated):
        out.append("\n" + "\n".join(f"{plural}: {line}" for plural, line in stated if line))
    if m["notes"]:
        out.append("\nEksikler:\n" + "\n".join(f"- {n}" for n in m["notes"]))
    return "\n".join(out)


def compare(old: dict, new: dict) -> tuple[list[str], str]:
    """(what changed, how it was matched). By identity where the program kept it; else rooms by name and the rest by count."""
    def key(m):
        return {x["guid"]: x for x in [*m["rooms"], *m["items"]] if x["guid"]}
    a, b = key(old), key(new)
    kept = a.keys() & b.keys()
    out = []
    z0, z1 = {s["name"]: s["z"] for s in old["storeys"]}, {s["name"]: s["z"] for s in new["storeys"]}
    out += [f"Kat eklendi: {n}" for n in z1 if n not in z0] + [f"Kat kalktı: {n}" for n in z0 if n not in z1]
    out += [f"{n} kotu {tr(z0[n])} → {tr(z1[n])}" for n in z1 if n in z0 and abs(z0[n] - z1[n]) > .0005]

    def label(x):
        return f"{x.get('kind', 'mahal')} {x['name'] or 'adsız'}" + (f" [{x['storey']}]" if x["storey"] else "")

    def room_lines(pairs, gone, came):
        for r in came:
            out.append(f"Mahal eklendi: {r['name'] or 'adsız'} [{r['storey']}]" + (f" {tr(r['area'])} m²" if r["area"] is not None else ""))
        out.extend(f"Mahal kalktı: {r['name'] or 'adsız'} [{r['storey']}]" for r in gone)
        for p, q in pairs:
            if p["name"] != q["name"]:
                out.append(f"Mahal adı: {p['name']} → {q['name']}")
            if p["area"] != q["area"] and abs((p["area"] or 0) - (q["area"] or 0)) > .009:
                say = [tr(v) + " m²" if v is not None else "yok" for v in (p["area"], q["area"])]
                out.append(f"{q['name']} [{q['storey']}] alanı {say[0]} → {say[1]}")
    if len(kept) * 5 < min(len(a), len(b)) or not kept:              # exported afresh with new identities: nothing would match
        def named(m):
            got = {}
            for r in m["rooms"]:
                got.setdefault((r["storey"], r["no"], r["name"]), r)
            return got
        p, q = named(old), named(new)
        room_lines([(p[k], q[k]) for k in q if k in p], [p[k] for k in p if k not in q], [q[k] for k in q if k not in p])
        c, d = (Counter((i["storey"], i["kind"]) for i in m["items"] if not i["part"]) for m in (old, new))
        out += [f"{s or 'katsız'}: {k} sayısı {c[(s, k)]} → {d[(s, k)]}" for s, k in sorted({*c, *d}) if c[(s, k)] != d[(s, k)]]
        return out, "ad ve sayıyla (dosyalarda ortak kimlik yok; yer değiştiren eleman görülmez)"
    pairs = [(a[g], b[g]) for g in b if g in kept]
    room_lines([p for p in pairs if "kind" not in p[0]], [a[g] for g in a if g not in b and "kind" not in a[g]], [b[g] for g in b if g not in a and "kind" not in b[g]])
    for word, some in (("Eklendi", [b[g] for g in b if g not in a]), ("Kalktı", [a[g] for g in a if g not in b])):
        group = Counter((i["storey"], i["kind"], i["type"] or i["name"]) for i in some if "kind" in i and not i["part"])
        out += [f"{word}: {n} {k} {t}".rstrip() + (f" [{s}]" if s else "") for (s, k, t), n in group.items()]
    changed = Counter((q["kind"], q["storey"], key, p["facts"].get(key, ""), q["facts"].get(key, "")) for p, q in pairs if "kind" in p and "kind" in q
                      for key in FACTS if p["facts"].get(key, "") != q["facts"].get(key, ""))
    out += [f"{n} {word}{f' [{s}]' if s else ''}: {FACTS[key]} {was or 'yazılmamış'} → {now or 'yazılmamış'}" for (word, s, key, was, now), n in changed.items()]
    for p, q in pairs:
        if "kind" not in p:
            continue
        what = []
        if p["storey"] != q["storey"]:
            what.append(f"katı {p['storey'] or 'yok'} → {q['storey'] or 'yok'}")
        if p["size"] != q["size"]:
            what.append("ölçüsü " + " → ".join("×".join(tr(v) for v in s) if s else "yok" for s in (p["size"], q["size"])))
        if p["type"] != q["type"]:
            what.append(f"tipi {p['type'] or 'yok'} → {q['type'] or 'yok'}")
        if p["at"] and q["at"] and len(p["at"]) == len(q["at"]):
            far = sum((x - y) ** 2 for x, y in zip(p["at"], q["at"], strict=True)) ** .5
            if far > .001:
                what.append(f"{tr(far)} m yer değiştirdi")
        if what:
            out.append(f"{label(q)}: {', '.join(what)}")
    return out, "eleman kimlikleriyle"


def write_xlsx(m: dict, folder: Path) -> Path:
    """Rooms, doors and windows as lists; the total is a formula."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from core.office_text import printable
    from core.office_text import sheet as finish
    from core.survey import _free
    book = Workbook()
    book.remove(book.active)

    def sheet(title, head, rows, widths):
        s = book.create_sheet(title)
        s.append(head)
        for n, row in enumerate(rows, 2):
            s.append(printable(list(row)))
            for cell in s[n]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"                           # a name that begins with "=" is text, not a formula
        finish(s, widths)
        return s
    s = sheet("Mahaller", ["Kat", "No", "Mahal", "Alan (m²)", "Dosyadaki adı"], [(r["storey"], "" if r["no"] == r["name"] else r["no"], r["name"], r["area"], r["said"]) for r in m["rooms"]], (18, 10, 30, 12, 20))
    if m["rooms"]:
        s.append(["Toplam", None, None, f"=SUM(D2:D{len(m['rooms']) + 1})"])
        for cell in s[s.max_row]:
            cell.font = Font(bold=True)
    for title, word in (("Kapılar", "kapı"), ("Pencereler", "pencere")):
        sheet(title, ["Kat", "Ad", "Tip", "En (m)", "Boy (m)", "Dış", "Yangın dayanımı", "U değeri"],
              [(i["storey"], i["name"], i["type"], *(i["size"] or (None, None)), *(i["facts"].get(k) for k in ("IsExternal", "FireRating", "ThermalTransmittance")))
               for i in m["items"] if i["kind"] == word], (18, 34, 30, 10, 10, 8, 18, 10))
    sheet("Eksikler", ["Gönderene sorulacaklar"], [(n,) for n in m["notes"]], (90,))
    folder.mkdir(parents=True, exist_ok=True)
    path = _free(folder, re.sub(r"[^\w -]+", "-", Path(m["file"]).stem)[:60] + " listeler", ".xlsx")
    book.save(path)
    return path
