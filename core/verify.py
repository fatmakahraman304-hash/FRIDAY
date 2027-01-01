"""FRIDAY looks at its own work before saying "bitti".

Two checks, both on what is really there and not on what a tool claimed:

  * files: after file_controller wrote, moved, copied or renamed something, the disk is read
    back and compared with what was asked;
  * buildings: after a design or an edit, the new plan is compared with the user's words and with
    the plan before it — was the balcony really removed, did the salon really grow by the metre
    asked for, and did anything change that nobody mentioned?

`after()` returns a line for the model. A failed check says so plainly; no check says nothing.
"""
from __future__ import annotations

import re

from core.intent import _norm

BAD = ("[SELF_CHECK FAILED] {why}. The result does NOT match the request: tell the user so in one sentence and do "
       "not call it done.")
GOOD = "[SELF_CHECK OK] {what} — checked on disk."


def after(name: str, args: dict, result) -> str:
    """'' when there is nothing to check for this tool call."""
    if name != "file_controller":
        return ""
    text = str(result or "")
    action = str((args or {}).get("action") or "").lower().strip()
    if not text.startswith(("File created", "Folder created", "Written to", "Appended to", "Moved:", "Copied:", "Renamed:")):
        return ""
    problem = _file_problem(action, args)
    return BAD.format(why=problem) if problem else GOOD.format(what=text.splitlines()[0][:120])


def _file_problem(action: str, args: dict) -> str:
    from actions import file_controller as fc
    base = fc._resolve_path(args.get("path") or "desktop")
    target = base / args["name"] if args.get("name") else base
    if action in ("create_file", "write"):
        if not target.is_file():
            return f"'{target.name}' is not there"
        want = str(args.get("content") or "")
        got = target.read_text(encoding="utf-8", errors="replace")
        if args.get("append") and action == "write":
            return "" if got.endswith(want) else f"the added text is not at the end of '{target.name}'"
        return "" if got == want else f"'{target.name}' does not hold the text that was asked for"
    if action == "create_folder":
        return "" if target.is_dir() else f"the folder '{target.name}' is not there"
    if action == "rename":
        new = target.parent / str(args.get("new_name") or "")
        return "" if new.exists() else f"'{new.name}' is not there"
    if action in ("move", "copy"):
        dst = fc._resolve_path(args.get("destination") or "")
        if dst.is_dir() and (dst / target.name).exists():
            dst = dst / target.name
        if not dst.exists():
            return f"'{target.name}' did not arrive in {dst.name}"
        if action == "move" and target.exists() and target.resolve() != dst.resolve():
            return f"'{target.name}' is still in its old place"
        if action == "copy" and target.is_file() and dst.is_file() and target.stat().st_size != dst.stat().st_size:
            return f"the copy of '{target.name}' has a different size"
    return ""


# ── a building plan against the user's words ─────────────────────────────────
_NUM = {"bir": 1, "tek": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6}
_REMOVE = r"(kaldir|sil|cikar\b|iptal|olmasin|istemiyorum|yok et)"
_ROOF = {"shed": r"\btek egim|\bsundurma cati|\btek yone egim", "hip": r"\bkirma\b", "gable": r"\bbesik\b", "flat": r"\b(duz|teras) cati|cati\w* (duz|teras)\b"}
_ROOF_TR = {"shed": "tek eğimli", "hip": "kırma", "gable": "beşik", "flat": "düz"}


def _rooms(plan: dict) -> dict:
    """{(floor, name, n): (x0, y0, x1, y1)} — the n-th room of that name on the floor."""
    out = {}
    low = plan.get("basement") if isinstance(plan.get("basement"), dict) else {}
    for level in range(-1 if low.get("rooms") else 0, max(1, int(plan.get("floors") or 1))):
        rooms = low["rooms"] if level < 0 else (plan.get("floor_rooms") or {}).get(str(level)) or plan.get("rooms") or []
        seen: dict = {}
        for r in rooms:
            try:
                x0, y0, x1, y1 = (float(v) for v in r["rect"])
            except (KeyError, TypeError, ValueError):
                continue
            name = str(r.get("name") or "?")
            seen[name] = seen.get(name, 0) + 1
            out[(level, name, seen[name])] = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    return out


def _size(rect) -> tuple[float, float]:
    return rect[2] - rect[0], rect[3] - rect[1]


def _roof(plan: dict) -> str:
    return str((plan.get("roof") or {}).get("type") or "gable")


def _floor_name(level: int) -> str:
    return "bodrum kat" if level < 0 else "zemin kat" if level == 0 else f"{level}. kat"


def _site_changes(before, after_) -> list[str]:
    from plugins import _arch_campus as campus
    a, b = (p.get("campus") if campus.is_campus(p) else None for p in (before, after_))
    if a == b:
        return []
    if not a:
        return [f"{len(b['blocks'])} bloklu site oldu"]
    if not b:
        return ["site tek binaya döndü"]
    out = []
    one, two = ({q["name"]: q for q in campus.placed(p)} for p in (before, after_))
    out += [f"{campus.label(after_, n)} eklendi" for n in two if n not in one] + [f"{campus.label(before, n)} kaldırıldı" for n in one if n not in two]
    for n in two:
        if n in one:
            p, q = one[n], two[n]
            if len(one) == len(two) and max(abs(p["at"][0] - q["at"][0]), abs(p["at"][1] - q["at"][1])) > 0.01:
                out.append(f"{q['label']} yer değiştirdi")
            if p["turn"] != q["turn"] and len(one) == len(two):
                out.append(f"{q['label']} döndürüldü")
            if p["plan"].get("floors") != q["plan"].get("floors"):
                out.append(f"{q['label']} {p['plan'].get('floors')} → {q['plan'].get('floors')} kat")
            elif n in b.get("types", {}) and p["plan"] != q["plan"]:
                out.append(f"{q['label']} değişti")
    if a.get("gap") != b.get("gap"):
        out.append(f"bloklar arası {a.get('gap'):g} → {b.get('gap'):g} m")
    return out or ["site yerleşimi değişti"]


def changes(before: dict, after_: dict) -> list[str]:
    """What is different between two plans, in the architect's terms."""
    out = _site_changes(before, after_)
    for key, label in (("floors", "kat sayısı"), ("width", "bina genişliği"), ("depth", "bina derinliği"),
                       ("floor_height", "kat yüksekliği")):
        a, b = before.get(key), after_.get(key)
        if a != b:
            out.append(f"{label} {a} → {b}")
    if _roof(before) != _roof(after_):
        out.append(f"çatı {_ROOF_TR.get(_roof(before), _roof(before))} → {_ROOF_TR.get(_roof(after_), _roof(after_))}")
    if bool(before.get("balconies")) != bool(after_.get("balconies")):
        out.append("balkon eklendi" if after_.get("balconies") else "balkon kaldırıldı")
    elif before.get("balconies") != after_.get("balconies"):
        out.append("balkon değişti")
    if bool(before.get("basement")) != bool(after_.get("basement")):
        out.append("bodrum kat eklendi" if after_.get("basement") else "bodrum kat kaldırıldı")
    a, b = _rooms(before), _rooms(after_)
    out += [f"{n} ({_floor_name(k)}) kaldırıldı" for k, n, i in a if (k, n, i) not in b]
    out += [f"{n} ({_floor_name(k)}) eklendi" for k, n, i in b if (k, n, i) not in a]
    for key in a:
        if key in b and any(abs(p - q) > 0.01 for p, q in zip(a[key], b[key])):
            (w0, d0), (w1, d1) = _size(a[key]), _size(b[key])
            same = abs(w0 - w1) < 0.01 and abs(d0 - d1) < 0.01
            out.append(f"{key[1]} ({_floor_name(key[0])}) " + ("yer değiştirdi" if same else
                       f"{w0:.2f}×{d0:.2f} → {w1:.2f}×{d1:.2f} m"))
    for key, label in (("stairs", "merdiven"), ("windows", "pencereler"), ("entrance", "giriş"),
                       ("footprint", "taban şekli"), ("extras", "ekler"), ("style", "cephe / malzeme"),
                       ("modern", "modern öğeler"), ("site", "arsa"), ("openings", "istenen açıklıklar"), ("pergola", "pergola"), ("carport", "araç sundurması"), ("chimney", "baca"),
                       ("solar", "güneş panelleri"), ("skylights", "çatı ışıklığı"), ("garden_wall", "bahçe duvarı"), ("terrace_rail", "teras korkuluğu"), ("pool", "havuz"), ("landscape", "bahçe")):
        if (before.get(key) or None) != (after_.get(key) or None):
            out.append(f"{label} değişti")
    if (before.get("doors") or None, before.get("door_rule")) != (after_.get("doors") or None, after_.get("door_rule")):
        out += _door_changes(before, after_)
    if (before.get("render") or None) != (after_.get("render") or None):
        from plugins._arch_transform import view_said
        out.append(f"görünüş: {view_said(after_)}")
    return out


_LEAF_TR = {"swing": "kanatlı", "double": "çift kanatlı", "slide": "sürgülü", "none": "kapısız geçiş"}


def _door_changes(before, after_):
    from plugins._arch_layout import doors_of
    try:
        a, b = (doors_of(before) if before.get("door_rule") == 2 else {}), doors_of(after_)
    except Exception as exc:
        print(f"[Denetim] kapılar karşılaştırılamadı: {exc}")
        return ["iç kapılar değişti"]
    if not a:
        return ["iç kapılar yeniden yerleştirildi"]
    label = lambda k: " – ".join(sorted(k[1])) + f" ({_floor_name(k[0])})"                      # noqa: E731
    out = [f"{label(k)} kapısı kaldırıldı" for k in a if k not in b] + [f"{label(k)} arasına {_LEAF_TR[b[k][0]]} kapı kondu ({b[k][1]:.2f} m)" if b[k][0] != "none" else f"{label(k)} arası açıldı" for k in b if k not in a]
    out += [f"{label(k)} kapısı: {_LEAF_TR[a[k][0]]} {a[k][1]:.2f} m → {_LEAF_TR[b[k][0]]} {b[k][1]:.2f} m" for k in a if k in b and a[k] != b[k]]
    return out or ["iç kapıların yeri değişti"]


def _named_rooms(text: str, rooms: dict) -> list:
    """The rooms the words name: 'salonu' → Salon, 'yatak odası 2'yi' → Yatak Odası 2."""
    words = re.findall(r"[a-z0-9]+", text)
    hits = []
    for key in rooms:
        name = re.findall(r"[a-z0-9]+", _norm(key[1]))
        if name and all(any(w == part if part.isdigit() else w.startswith(part[:max(3, len(part) - 2)])
                            for w in words) for part in name):
            hits.append(key)
    return hits


def _site_problems(request, plan) -> list[str]:
    from plugins import _arch_campus as campus
    want = campus.wanted(request)
    out = []
    if want and len(plan["campus"]["blocks"]) != want["n"] and "daha" not in request.lower():
        out.append(f"{want['n']} blok istendi, planda {len(plan['campus']['blocks'])} blok var")
    for name, n in (want or {}).get("floors", {}).items():
        if any(b["name"] == name for b in plan["campus"]["blocks"]) and int(campus.type_of(plan, name).get("floors") or 1) != n:
            out.append(f"{name} blok {n} katlı istendi, planda {campus.type_of(plan, name).get('floors')} kat var")
    return out


def request_problems(request: str, plan: dict) -> list[str]:
    """Things the words fix in numbers that the plan does not have (floors, roof, balcony, room count)."""
    from plugins import _arch_campus as campus
    if campus.is_campus(plan):
        return _site_problems(request, plan) + (request_problems(campus.one_of_them(request), campus.base(plan)) if campus.wanted(request) else [])
    t = _norm(request)
    out = []
    m = re.search(r"\b(\d+|" + "|".join(_NUM) + r")\s*kat(li\b| (yap|olsun|bina|villa|ev)\b)", t)
    if m:
        want = int(m.group(1)) if m.group(1).isdigit() else _NUM[m.group(1)]
        if int(plan.get("floors") or 1) != want:
            out.append(f"{want} kat istendi, planda {plan.get('floors')} kat var")
    roofs = [kind for kind, pattern in _ROOF.items() if re.search(pattern, t)]
    if len(roofs) == 1 and "cati" in t and not re.search(r"cati\w*[^.,;]*\b(olmasin|istemiyorum|degil)\b", t):
        if _roof(plan) != roofs[0]:
            out.append(f"{_ROOF_TR[roofs[0]]} çatı istendi, planda {_ROOF_TR.get(_roof(plan), _roof(plan))} çatı var")
    if re.search(r"balkon\w*( \w+){0,2} " + _REMOVE + r"|balkonsuz", t):
        if plan.get("balconies"):
            out.append("balkon istenmedi ama planda duruyor")
    elif re.search(r"balkon\w*( \w+){0,2} (ekle|olsun|yap|koy)\b|\bbalkonlu\b", t) and not plan.get("balconies"):
        out.append("balkon istendi ama planda yok")
    rooms = " ".join(_norm(k[1]) for k in _rooms(plan))
    extras = " ".join(_norm(str(e.get("name"))) for e in plan.get("extras") or [] if isinstance(e, dict))
    for words, label, there in ((r"garaj", "garaj", "garaj" in rooms or plan.get("carport")), (r"pergola|kamelya", "pergola", plan.get("pergola")), (r"gunes panel|solar", "güneş paneli", plan.get("solar")),
                                (r"baca|somine", "baca", plan.get("chimney") or "somine" in extras), (r"isiklik", "çatı ışıklığı", plan.get("skylights")), (r"havuz", "havuz", plan.get("pool") or "havuz" in extras)):
        said = re.search(rf"\b(?:{words})\w*(?: \w+){{0,3}}", t)
        if not said:
            continue
        gone = re.search(rf"\b(?:{words})\w*(?: \w+){{0,2}} " + _REMOVE, t) or re.search(rf"\b(?:{words})\w*siz\b", t)
        if gone and there and not re.search(r"yerine|tasi", t):
            out.append(f"{label} istenmedi ama planda duruyor")
        elif not gone and not there and re.search(r"\bekle|\bkoy|\byap|\bolsun|l[iu]\b|\bciz|\btasarla|\bistiyorum", t):
            out.append(f"{label} istendi ama planda yok")
    from plugins import _arch_simple as simple
    side = simple.pool_side(request)
    if side and (now := simple.where_pool(plan)) and now != side and not re.search(r"havuz\w*( \w+){0,2} " + _REMOVE, t):
        out.append(f"havuz {simple.TR_SIDE[side]} tarafta istendi, planda {simple.TR_SIDE[now]} tarafta")
    from plugins import _arch_levels as levels
    want = levels.wanted(request)                                      # "Bodrum'da bir ev" is the town, "bodrumlu ev" a basement
    for key, label, there in (("basement", "bodrum kat", bool(levels.basement_of(plan))), ("lift", "asansör", "asansor" in rooms), ("gallery", "galeri boşluğu", "galeri" in rooms)):
        if want[key] and not there and not re.search(r"\b" + _REMOVE, t):
            out.append(f"{label} istendi ama planda yok")
    if form := re.search(r"\b([lu])\s*(?:seklinde|plan|tip|form|bicim)|\bavlulu", t):
        corners = len(plan.get("footprint") or [0] * 4)
        if corners < 6:
            out.append(f"{(form[1] or 'avlulu').upper()} biçimli plan istendi, taban dikdörtgen")
    m = re.search(r"\b(\d)\s*\+\s*1\b", t)
    if m and not re.search(r"apartman|daire|blok|site\b", t):
        beds = sum(bool(re.search(r"yatak|cocuk|misafir|ebeveyn", _norm(k[1]))) for k in _rooms(plan))
        if beds < int(m.group(1)):
            out.append(f"{m.group(0)} istendi, planda {beds} yatak odası var")
    return out


def edit_problems(request: str, before: dict, after_: dict) -> list[str]:
    """Where an edited plan does not do what was said, or does what was not said."""
    from plugins import _arch_campus as campus
    t = _norm(request)
    done = changes(before, after_)
    if not done:
        return ["planda hiçbir şey değişmemiş"]
    if campus.is_campus(before) or campus.is_campus(after_):
        said = campus.change(before, request)
        if said is None:                                               # a change to the building every block repeats
            return edit_problems(request, campus.base(before), campus.base(after_)) if campus.base(before) != campus.base(after_) else []
        if said[0] == "block" and campus.is_campus(after_):
            return edit_problems(said[2], campus.type_of(before, said[1]), campus.type_of(after_, said[1])) if said[2] else []
        return []
    out = request_problems(request, after_)
    a, b = _rooms(before), _rooms(after_)
    named = _named_rooms(t, a)
    for clause in re.split(r"[,;.]| ve ", t):
        rooms = _named_rooms(clause, a)
        if rooms and re.search(r"\b" + _REMOVE, clause) and "balkon" not in clause and "duvar" not in clause \
                and "pencere" not in clause and "kapi" not in clause:
            left = [k for k in rooms if k in b]
            if left and len(left) == len(rooms):
                out.append(f"{left[0][1]} kaldırılmamış")
        grow = re.search(r"\b(buyut|genislet|uzat|artir)", clause)
        shrink = re.search(r"\b(kucult|daralt|kisalt|azalt)", clause)
        if rooms and (grow or shrink) and not re.search(r"kapi|gecis|pencere", clause):
            amount = re.search(r"(\d+(?:[.,]\d+)?)\s*(m2|metrekare|cm|santim|m\b|metre)", clause)
            for key in rooms:
                if key not in b:
                    continue
                (w0, d0), (w1, d1) = _size(a[key]), _size(b[key])
                gain = w1 * d1 - w0 * d0
                if (grow and gain < 0.05) or (shrink and gain > -0.05):
                    out.append(f"{key[1]} {'büyümemiş' if grow else 'küçülmemiş'} ({w0 * d0:.1f} → {w1 * d1:.1f} m²)")
                elif amount:
                    want = float(amount.group(1).replace(",", "."))
                    unit = amount.group(2)
                    if unit in ("m2", "metrekare"):
                        got, sign = [abs(gain)], "m²"
                        near = 0.5
                    else:
                        want = want / 100 if unit in ("cm", "santim") else want
                        got, sign, near = [abs(w1 - w0), abs(d1 - d0)], "m", 0.06
                    if not any(abs(g - want) <= near for g in got):
                        out.append(f"{key[1]} için {want:g} {sign} istendi, değişen {max(got):.2f} {sign}")
    # what nobody asked for
    lost = [k for k in a if k not in b and k not in named]
    if lost and "kat" not in t and not re.search(r"galeri|asma|birlestir|kaldir|sil|cikar", t):
        out.append("istenmediği halde kaldırılmış: " + ", ".join(k[1] for k in lost[:4]))
    if before.get("floors") != after_.get("floors") and "kat" not in t:
        out.append(f"istenmediği halde kat sayısı değişmiş ({before.get('floors')} → {after_.get('floors')})")
    if _roof(before) != _roof(after_) and "cati" not in t and "teras" not in t:
        out.append("istenmediği halde çatı değişmiş")
    if bool(before.get("balconies")) != bool(after_.get("balconies")) and "balkon" not in t:
        out.append("istenmediği halde balkon " + ("eklenmiş" if after_.get("balconies") else "kaldırılmış"))
    return list(dict.fromkeys(out))


def lines(request: str, plan: dict, before: dict | None = None) -> tuple[list[str], str]:
    """(problems, the lines FRIDAY shows) for a drawn plan."""
    bad = edit_problems(request, before, plan) if before is not None else request_problems(request, plan)
    text = ("Kendi kontrolüm: İSTEĞİNLE UYUŞMAYAN VAR — " + "; ".join(bad)) if bad else \
        "Kendi kontrolüm: ölçebildiğim her şey isteğinle uyuşuyor."
    if before is not None:
        diff = changes(before, plan)
        text += "\nDeğişenler: " + ("; ".join(diff[:10]) + (f"; +{len(diff) - 10}" if len(diff) > 10 else "")
                                    if diff else "hiçbir şey")
    return bad, text


