"""Turning, mirroring and facing a whole building — by arithmetic, never by a model rewriting coordinates.

    door_wish(text, plan)        -> the plan with the inner door the words speak of, or None
    view_wish(text, plan)        -> the plan pictured the way the words ask (from inside a room, from above, at dusk), or None
    parse(text, plan)            -> (Move | None, what is left of the instruction)
    apply(plan, move)            -> a new plan; every size is exactly the same, only where things stand changes
    keep_the_rest(old, new, text)-> after a model edited a plan: what the instruction did not mention is put back

Turning is about the middle of the ground floor. Quarter turns move the outline, rooms, stairs, entrance,
balconies, windows, pool, terrace, trees, furniture and the user's extras together; the parcel, its road and north
stay where they are. Any other angle cannot be drawn with rooms on the x/y axes, so the same thing is said the other
way round: the building keeps its own axes and the parcel and north turn against it.
Pure Python (no bpy, no Qt).
"""
from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass

from plugins._arch_layout import SIDES, move_plan, plan_centre
from plugins._arch_layout import tidy as _r

TR_SIDE = {"front": "ön", "back": "arka", "left": "sol", "right": "sağ"}
BEARING = {"kuzey": 0, "kuzeydogu": 45, "dogu": 90, "guneydogu": 135, "guney": 180, "guneybati": 225, "bati": 270,
           "kuzeybati": 315}


@dataclass(frozen=True)
class Move:
    kind: str                  # "turn" | "mirror_x" (left ↔ right) | "mirror_y" (front ↔ back)
    angle: float = 0.0         # degrees, counter-clockwise seen from above
    note: str = ""

    def say(self) -> str:
        if self.kind == "mirror_x":
            return "sağ ile sol yer değiştirdi (aynalandı)" + self.note
        if self.kind == "mirror_y":
            return "ön ile arka yer değiştirdi (aynalandı)" + self.note
        a = self.angle % 360
        way = "saat yönünün tersine" if a <= 180 else "saat yönünde"
        return f"{min(a, 360 - a):g}° {way} döndü" + self.note


# ── geometry (the exact moves themselves live with the building's geometry) ──
def _centre(plan):
    return plan_centre(plan)


def _any_angle(plan, angle):
    """The parcel and north turn the other way about the same point; the building's own numbers do not change."""
    site = plan.get("site")
    new = copy.deepcopy(plan)
    s = new.setdefault("site", {}) if not isinstance(site, dict) else new["site"]
    s["north"] = _r((float(s.get("north", 0.0)) + angle) % 360)
    if s.get("boundary"):
        from plugins._arch_layout import Building, clean, expand_footprint
        st = Building(plan).site                          # which edge is the road and how far each keeps, by name …
        cx, cy = _centre(plan)
        c, d = math.cos(math.radians(-angle)), math.sin(math.radians(-angle))
        turned = [((x - cx) * c - (y - cy) * d + cx, (x - cx) * d + (y - cy) * c + cy)
                  for x, y in clean(expand_footprint(site["boundary"]))]
        s["boundary"] = [[_r(x), _r(y)] for x, y in turned]
        s["edge_setbacks"] = list(st["setbacks"])         # … now by edge: names change when the parcel turns
        s["road_edges"] = list(st["road"])
        s["road"] = "edges"
    return new


def apply(plan: dict, move: Move) -> dict:
    if move.kind == "turn":
        angle = move.angle % 360
        q = round(angle / 90)
        if abs(angle - 90 * q) > 1e-6:
            return _any_angle(plan, angle)
        if q % 4 == 0:
            return copy.deepcopy(plan)
        return move_plan(plan, "turn", q % 4)
    return move_plan(plan, move.kind)


# ── the user's words ─────────────────────────────────────────────────────────
def _fold(text):
    from core.action_risk import fold
    return fold(text)


_WHOLE = r"(?:plan\w*|ev\w*|bina\w*|villa\w*|yapi\w*|apartman\w*|cepheyi|projeyi|hepsini|tamamini|her seyi|onu|bunu|sunu)"
_NUMBERS = {"on": 10, "yirmi": 20, "otuz": 30, "kirk": 40, "elli": 50, "altmis": 60, "yetmis": 70, "seksen": 80, "doksan": 90,
            "yuz": 100, "bes": 5}


def _degrees(t):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:°|derece)", t)
    if m:
        return float(m.group(1).replace(",", "."))
    m = re.search(r"((?:(?:iki |uc )?yuz ?)?(?:on|yirmi|otuz|kirk|elli|altmis|yetmis|seksen|doksan)? ?(?:bes)?) derece", t)
    if m and m.group(1).strip():
        words, total = m.group(1).split(), 0
        for w in words:
            if w in ("iki", "uc"):
                total = {"iki": 2, "uc": 3}[w]
            elif w == "yuz":
                total = (total or 1) * 100
            else:
                total += _NUMBERS.get(w, 0)
        return float(total) or None
    if re.search(r"\b(ceyrek tur|dik aci)\b", t):
        return 90.0
    if re.search(r"\b(yarim tur|ters yone|tam ters|arkasini one|onunu arkaya)\b", t):
        return 180.0
    return None


def _facing_angle(plan, side_now, bearing):
    """The nearest quarter turn that brings the outward direction of `side_now` to a compass bearing."""
    north = float((plan.get("site") or {}).get("north", 0.0)) if isinstance(plan.get("site"), dict) else 0.0
    want = math.radians(north + bearing)                         # clockwise from +y
    wx, wy = math.sin(want), math.cos(want)
    vec = {"front": (0, -1), "right": (1, 0), "back": (0, 1), "left": (-1, 0)}
    here = SIDES.index(side_now)
    best = max(range(4), key=lambda q: vec[SIDES[(here + q) % 4]][0] * wx + vec[SIDES[(here + q) % 4]][1] * wy)
    v = vec[SIDES[(here + best) % 4]]
    off = math.degrees(math.acos(max(-1.0, min(1.0, v[0] * wx + v[1] * wy))))
    return best * 90.0, off


def parse(text: str, plan: dict | None = None):
    """(Move, rest of the instruction) for "planı 90 derece döndür", "aynala", "girişi güneye çevir" …;
    (None, text) when the words ask for something else ("kapıyı sağa al", "balkonu güneye çevir")."""
    plan = plan or {}
    t = _fold(text)
    entry = str((plan.get("entrance") or {}).get("side", "front"))
    found = None

    m = re.search(r"\b(?:" + _WHOLE + r" )?(?:(yatay\w*|dikey\w*|sag\w*[ -]?(?:ile |ve )?sol\w*|sola saga|saga sola|on\w*[ -](?:ile |ve )?arka\w*) )?"
                  r"(?:(?:bir |bi )?(?:olarak )?)(aynala\w*|ayna goruntusunu al\w*|simetrigini al\w*|ters cevir\w*)\b", t)
    turn_words = r"(dondur\w*|cevir\w*|donsun|cevrilsin|dondurul\w*)"
    if m and not re.search(r"\b(kapi|pencere|oda|salon|mutfa[kg]|banyo|merdiven|balkon|havuz|teras|koltu[kg]|yata[kg]|masa|dola[pb])\w* (aynala|ters cevir)", t):
        how = m.group(1) or ""
        found = (Move("mirror_y" if how.startswith(("dikey", "on")) else "mirror_x"), m)
    if not found:
        m = re.search(r"\b(giris\w*|kapi\w*|on cephe\w*|cephe\w*|ev\w*|bina\w*|villa\w*|salon\w*)\b[^,.;]*?\b(kuzeydogu|kuzeybati|guneydogu|"
                      r"guneybati|kuzey|guney|dogu|bati|yol|cadde|sokag)\w*\b[^,.;]*?\b(" + turn_words[1:-1] + r"|bak\w*|gelsin)\b", t)
        if m and not re.search(r"\b(balkon|pencere|havuz|teras)\w*\b", m.group(0)):
            what, where = m.group(1), m.group(2)
            side = entry
            if what.startswith(("on cephe", "cephe", "ev", "bina", "villa")):
                side = entry if where in ("yol", "cadde", "sokag") else "front"
            elif what.startswith("salon"):
                side = _room_side(plan, "salon") or "front"
            if where in ("yol", "cadde", "sokag"):
                road = str((plan.get("site") or {}).get("road", "front")) if isinstance(plan.get("site"), dict) else "front"
                if road in SIDES:
                    q = (SIDES.index(road) - SIDES.index(side)) % 4
                    found = (Move("turn", 90.0 * q, f"; giriş artık yola ({TR_SIDE[road]}) bakıyor"), m)
            else:
                a, off = _facing_angle(plan, side, BEARING[where])
                note = f"; {('salon' if what.startswith('salon') else 'giriş')} artık {_name(where)} yönüne bakıyor"
                if off > 1:
                    note += f" (tam yönden {off:.0f}° sapma var; arsaya göre serbest açıyla döndürmemi istersen dereceyi söyle)"
                if not (isinstance(plan.get("site"), dict) and "north" in plan["site"]):
                    note += "; kuzey yönü verilmediği için planın üstünü kuzey saydım"
                found = (Move("turn", a, note), m)
    if not found:
        deg = _degrees(t)
        m = re.search(r"\b(?:" + _WHOLE + r"\b[^,.;]*?)" + turn_words + r"(?: \d+\w* derece)?\b", t) or \
            (re.search(r"[^,.;]*\b" + turn_words + r"\b", t) if deg else None)
        part = re.search(r"\b(kapi|pencere|oda|salon|mutfa[kg]|banyo|merdiven|balkon|havuz|teras|cati|koltu[kg]|kanepe|masa|yata[kg]|dola[pb]|aga[cç]|kamera)\w*\b[^,.;]*"
                         + turn_words, t)
        if m and not part:
            back = re.search(r"\b(saga|sag tarafa|saat yonunde)\b", t) and not re.search(r"tersine", t)
            angle = deg if deg is not None else 90.0
            found = (Move("turn", (-angle if back else angle) % 360), m)
    if not found:
        return None, text
    move, m = found
    rest = (t[:m.start()] + " " + t[m.end():]).strip()
    rest = re.sub(r"\b\d+(?:[.,]\d+)? ?(?:°|derece\w*)|\b(?:doksan|yuz seksen|kirk bes|otuz|altmis) derece\w*", " ", rest)
    rest = re.sub(r"\b(ve|sonra|bir de|lutfen|hadi|bana|simdi|saga|sola|dogru|saat yonunde|saat yonunun tersine|tersine|plan\w*|evi|binayi|"
                  r"villayi|biraz|once|friday|yatay|dikey|olarak)\b", " ", rest)
    rest = re.sub(r"[\s,.;:!?]+", " ", rest).strip()
    if len(rest.split()) < 2:
        return move, ""
    # the user's own spelling of what is left, for the model
    clauses = [c.strip() for c in re.split(r"[,;.]|\bve\b|\bsonra\b", text) if c.strip()]
    left = [c for c in clauses if parse_one(c, plan) is None and not re.fullmatch(r"\W*", c)]
    return move, ", ".join(left) or rest


def parse_one(clause, plan):
    """The move in one clause, or None (used to find the clauses that ask for something else)."""
    if clause.count(" ") > 25:
        return None
    t = _fold(clause)
    if not re.search(r"dondur|cevir|aynala|ayna goruntu|simetri|bak(sin|tir)|donsun|gelsin", t):
        return None
    move, _rest = parse(clause.replace(",", " "), plan)
    return move


def _name(where):
    return {"kuzey": "kuzey", "guney": "güney", "dogu": "doğu", "bati": "batı", "kuzeydogu": "kuzeydoğu", "kuzeybati": "kuzeybatı",
            "guneydogu": "güneydoğu", "guneybati": "güneybatı"}[where]


def _room_side(plan, name):
    """The outer side most of a room's outer wall is on."""
    try:
        cx, cy = _centre(plan)
        for r in plan.get("rooms") or []:
            if _fold(r.get("name")).startswith(name):
                x0, y0, x1, y1 = (float(v) for v in r["rect"][:4])
                from plugins._arch_layout import Building
                b = Building(plan)
                gaps = {"front": min(y0, y1) - b.y0, "back": b.y1 - max(y0, y1), "left": min(x0, x1) - b.x0, "right": b.x1 - max(x0, x1)}
                near = [s for s, g in gaps.items() if g < 0.5]
                length = {"front": abs(x1 - x0), "back": abs(x1 - x0), "left": abs(y1 - y0), "right": abs(y1 - y0)}
                return max(near, key=lambda s: length[s]) if near else None
    except (KeyError, TypeError, ValueError):
        return None
    return None


# ── a change the model made: only what was said ──────────────────────────────
_ABOUT = {
    "balconies": r"balkon|korkuluk", "pool": r"havuz|sezlong", "terrace": r"teras|veranda", "landscape": r"bahce|agac|cit|peyzaj|yol|bitki|cim",
    "roof": r"cati|sacak|teras", "windows": r"pencere|cam|dograma", "entrance": r"giris|kapi|sundurma|sacak",
    "stairs": r"merdiven|kat|basamak|oda|salon|mutfak|buyut|kucult|genis|dar", "style": r"renk|boya|cephe|tas|tugla|siva|modern|klasik|beyaz|gri|siyah|ahsap|kapla|malzeme",
    "modern": r"modern|cephe|kapla|ahsap|tas|jaluzi|konsol|cam|cikma|parke|zemin|panjur|cerceve|sacak",
    "furniture": r"mobilya|esya|yatak|koltuk|masa|dolap|tv|kanepe", "extras": r"",
    "render": r"kamera|gorunus|aci|gece|aksam|gunduz|isik|render|icerid|goster|sabah",
    "site": r"arsa|parsel|yol|kuzey|cekme|taks|kaks|emsal", "floors": r"\bkat|dubleks|tripleks", "floor_height": r"yukseklik|tavan|kat yuk",
    "doors": r"\bkapi|gecis|surgu|aciklik", "openings": r"pencere|cam|dograma|kapi|garaj|aciklik|vitrin|surgu", "pergola": r"pergola|kamelya|veranda|golgelik",
    "carport": r"sundurma|otopark|garaj|arac|araba", "chimney": r"baca|somine|soba", "solar": r"gunes|panel|solar", "skylights": r"isiklik|tepe pencere|cati pencere",
    "basement": r"bodrum|asansor|merdiven", "garden_wall": r"bahce duvar|cevre duvar|cit|bahce kapi|duvar", "terrace_rail": r"korkuluk|teras", "wall": r"duvar", "inner_wall": r"duvar", "slab": r"doseme", "name": r"\bad(i|ini)\b|isim",
}
_SHAPE = ("width", "depth", "footprint", "floor_footprints", "rooms", "floor_rooms")
_SHAPE_WORDS = (r"oda|salon|mutfak|banyo|hol|koridor|\bwc|tuvalet|kat\b|kati|genis|dar|buyut|kucult|metre|\bm2|bol|birles|ekle|kaldir|tasi|garaj|kiler|"
                r"giyinme|ofis|calisma|asansor|galeri|asma|bodrum|antre|kare|taban|plan|sekil|\bl\b|\bu\b|uzat|kisalt|duvar|ev|bina|merdiven")


def changed(old: dict, new: dict) -> list[str]:
    """Top-level parts of a plan that differ."""
    return sorted(k for k in set(old) | set(new) if k != "notes" and old.get(k) != new.get(k))


def keep_the_rest(old: dict, new: dict, instruction: str):
    """(plan, [parts put back]). A model asked for "yalnız balkonu kaldır" sometimes also nudges a room or a colour.
    When the instruction names parts of the building, every part it did not name goes back to exactly what it was —
    unless the plan would then not hold together."""
    if not isinstance(new, dict):
        return new, []
    # how the building was turned is bookkeeping, never a wish: a model may not lose it
    if old.get("turned"):
        new["turned"] = copy.deepcopy(old["turned"])
    else:
        new.pop("turned", None)
    placed = {e.get("code"): e["placed"] for e in old.get("extras") or [] if isinstance(e, dict) and e.get("placed")}
    for e in new.get("extras") or []:
        if isinstance(e, dict) and e.get("code") in placed:
            e["placed"] = copy.deepcopy(placed[e["code"]])
    t = _fold(instruction)
    named = {k for k, rx in _ABOUT.items() if rx and re.search(rx, t)}
    # words that only place something else ("balkonu kaldır" is about balconies, not about the rooms)
    only = named - {"stairs", "extras"}
    shape = bool(re.search(_SHAPE_WORDS, re.sub(r"\b(balkon|havuz|pencere|cati|teras|agac|jaluzi)\w*( \w+)?", " ", t)))
    if not only and not shape:
        return new, []                                    # nothing recognisable: the model's reading stands
    allowed = set(only) | {"user_rules", "extras", "notes", "door_rule"}
    if shape:
        allowed |= set(_SHAPE) | {"stairs", "entrance", "balconies", "floors", "furniture", "windows"}
    if "floors" in only:
        allowed |= {"floor_rooms", "floor_footprints", "stairs", "rooms", "modern", "balconies"}
    if re.search(r"modern|klasik|tarz|stil", t):
        allowed |= {"modern", "style", "roof", "windows"}
    put_back = [k for k in changed(old, new) if k not in allowed]
    if not put_back:
        return new, []
    fixed = copy.deepcopy(new)
    for k in put_back:
        if k in old:
            fixed[k] = copy.deepcopy(old[k])
        else:
            fixed.pop(k, None)
    from plugins._blender_brain import check_plan
    if check_plan(fixed) and not check_plan(new):
        return new, []
    return fixed, put_back


# ── inner doors, by the words ────────────────────────────────────────────────
_KINDS = (("opening", r"\b(?:acik (?:gecis|kal|ol|birak)\w*|kapisiz\w*|gecis\w* (?:ol|yap|ac|birak)\w*|aciklik\w*)"), ("sliding", r"\b(?:surgu|surme)\w*"),
          ("double", r"\b(?:cift|iki) kanat\w*"), ("door", r"\b(?:ekle|koy|ac(?!ik)|yap|olsun|gelsin|takil|tak)\w*"))
_GONE = r"\b(?:kaldir|iptal|sil|cikar|kapat|olmasin|istemiyorum|orul)\w*"
_DOOR_TALK = (r"\b(?:kapi|gecis|arasi|ara|bir|tane|yeni|ic|oda|lutfen|friday|olsun|et|yap|koy|ekle|ac|duvar|genis|dar|buyut|kucult|cm|santim|m|metre|dogru|tarafina|icine|iceri|"
              r"disari|ile|ve|yerine|orta|sol|sag|al|kaydir|tasi|kalsin|kat|zemin|ust|alt|da|de|ki|birak|tak|gelsin|yer|sadece|simdi|ya|hale|getir|cevir|degistir|ol|ye|ya|yi)\w*|\b\d+(?:[.,]\d+)?\w*")


def _rooms_said(t, plan):
    """The rooms of the plan that folded words speak of, in their order: ([(place, name, word)], the words with "·" over them)."""
    rooms = {str(r.get("name")): _fold(r.get("name")).strip() for v in [plan.get("rooms") or []] + list((plan.get("floor_rooms") or {}).values()) for r in v if isinstance(r, dict) and r.get("name")}
    left, named = t, []
    for name, low in sorted(rooms.items(), key=lambda kv: -len(kv[1])):
        stem = re.escape(low[:-1]) + "[kg]" if low.endswith("k") else re.escape(low)
        m = re.search(r"\b" + stem + r"(?!\w*\s+\d)\w*", left) or (re.search(r"\b" + stem + r"\w*", left) if low[-1:].isdigit() else None)
        if m:
            named.append((m.start(), name, m[0]))
            left = left[:m.start()] + "·" * len(m[0]) + left[m.end():]
    return sorted(named), left


# ── the picture, by the words ────────────────────────────────────────────────
_LIGHT = (("golden", r"\b(?:gun|gunes)\w* bat\w*|\baltin (?:saat|isi)\w*"), ("dusk", r"\b(?:aksam|gece|alacakaranlik|hava kararinca|karanlik)\w*"),
          ("morning", r"\b(?:sabah|gun dogum|gun dogar|safak)\w*"), ("day", r"\b(?:gunduz|ogle|gun isig|gunes isig|aydinlik)\w*"))
_FROM = (("aerial", r"\bkus bakis\w*|\b(?:havadan|yukaridan|tepeden|ustten|drone\w*)\b"),
         ("interior", r"\b(?:icerid|icerd|icind)\w*|\bic (?:mekan|gorun|taraf)\w*|\bic(?:ini|ine|i|eri|eriyi|eriye)\b"),
         ("eye", r"\bgoz hizasi\w*|\b(?:disari|disar|sokak|bahce|yol|yer)(?:dan|den|si|sini|yi)\b|\bdis (?:gorun|cephe)\w*|\binsan goz\w*"))
_CORNERS = ((-148.0, r"\bsol arka\w*|\barka sol\w*"), (148.0, r"\bsag arka\w*|\barka sag\w*"), (-30.0, r"\bsol on\w*|\bon sol\w*"), (30.0, r"\bsag on\w*|\bon sag\w*"),
            (180.0, r"\barka(?:dan|sindan|yi|sini)\b|\barka cephe\w*"), (0.0, r"\bon(?:den|unden|unu)\b|\bon cephe\w*|\bkarsidan\b"),
            (-90.0, r"\bsol(?:dan|undan|unu)\b|\bsol cephe\w*"), (90.0, r"\bsag(?:dan|indan|ini)\b|\bsag cephe\w*"))
_SHOW = (r"\b(?:goster|bak|gorun|gorey|goreb|gormek|gor|render|resm|resim|foto|kare|cek|al|kamera|aci|cevir|don|yap|olsun|et|bir|kere|kez|de|da|bana|bize|simdi|lutfen|friday|"
         r"isig|isik|saat|vakt|zaman|hal|tekrar|yeni|ayri|sadece|istiyorum|ister|misin|nasil|ne|hava|koy|ver|hazirla|cikar|ile|ve|ki|kat|zemin|tarafi|cephe|model|bas)\w*|\b\d+\b")


def view_wish(text: str, plan: dict):
    """The same building seen the way the words ask — "salonu içeriden göster", "kuş bakışı bak", "akşam ışığında sol önden göster" — or None
    when they ask for something else or more. Nothing in the building changes, only its "render"."""
    named, left = _rooms_said(_fold(text), plan)
    now, said = dict(plan.get("render") or {}), {}

    def take(rows, key):
        nonlocal left
        for value, rx in rows:
            if re.search(rx, left):
                said[key], left = value, re.sub(rx, " ", left)
                return
    take(_LIGHT, "time")
    take(_FROM, "view")
    take(_CORNERS, "yaw")
    level = 0 if re.search(r"\bzemin", left) else int(m[1]) if (m := re.search(r"\b(\d+)\.? ?kat", left)) else 1 if re.search(r"\bust kat", left) else None
    shown = re.search(r"\b(?:goster|bak|gorun|gorey|goreb|gormek|render|resm|resim|foto|cek|kamera|cevir)", left)
    rest = re.sub(_SHOW + "|" + _WHOLE + "|·+|" + r"\bust\b", " ", left)
    if len(named) > 1 or re.findall(r"[a-z]{2,}", rest) or not (said or named) or not (shown or said.keys() - {"yaw"}):
        return None
    if named and "view" not in said:
        said["view"] = "interior"                                    # a room is looked at from inside
    if named and said["view"] != "interior" or said.get("view") == "interior" and "yaw" in said:
        return None
    if "yaw" in said and "view" not in said and now.get("view") == "interior":
        said["view"] = "eye"                                         # a side of the house is seen from outside
    new = copy.deepcopy(plan)
    if said.get("view", now.get("view")) == "interior":
        if "view" in said:                                           # another room than the last picture's
            now.pop("room", None), now.pop("floor", None)
        if named:
            now["room"] = named[0][1]
        if level is not None:
            now["floor"] = level
    else:
        now.pop("room", None), now.pop("floor", None)
    if "time" in said:                                               # its lights and exposure belong to the light asked for
        now.pop("interior_lights", None), now.pop("exposure", None)
    now.update(said)
    if now.get("view") == "interior":
        now.pop("yaw", None)
    new["render"] = now
    return new


def view_said(plan: dict) -> str:
    """The picture in words: "Salon içinden, akşam ışığında"."""
    r = plan.get("render") or {}
    where = {"interior": f"{r.get('room')} içinden" if r.get("room") else "içeriden", "aerial": "kuş bakışı", "eye": "göz hizasından"}.get(str(r.get("view")), "")
    try:
        turn = float(r["yaw"]) if r.get("view") != "interior" and r.get("yaw") is not None else None
    except (TypeError, ValueError):
        turn = None
    if turn is not None:
        turn = (turn + 180) % 360 - 180
        side = next(w for lim, w in ((15, "önden"), (75, "önden"), (105, ""), (165, "arkadan"), (181, "arkadan")) if abs(turn) <= lim)
        hand = "" if abs(turn) <= 15 or abs(turn) > 165 else "sağ" if turn > 0 else "sol"
        where = ", ".join(x for x in (where, f"{hand} {side}".strip() if side else f"{hand}dan") if x)
    light = {"dusk": "akşam ışığında", "golden": "gün batımında", "morning": "sabah ışığında", "day": "gündüz"}.get(str(r.get("time")), "")
    return ", ".join(x for x in (where, light) if x) or "kendi açısından"


def door_wish(text: str, plan: dict):
    """The plan with the door the words speak of — "salon ile mutfak arasına sürgülü kapı koy", "WC kapısını 90 cm yap" — or None when
    they speak of something else or more. Raises ValueError with the reason when no such door can stand there."""
    from plugins._arch_layout import doors_of
    t = _fold(text)
    if not re.search(r"\b(?:kapi|gecis|aciklik)", t) or re.search(r"\b(?:giris|dis|balkon|garaj|bahce|bina|sokak|teras)\w* kapi|\b(?:renk|boya|cam|ahsap|celik)", t):
        return None
    named, left = _rooms_said(t, plan)
    toward = None
    if len(named) == 2:
        (a0, _n, w0), (b0, _m, w1) = named
        between, behind = left[a0 + len(w0):b0], left[b0 + len(w1):]
        if re.match(r" *(?:dogru|tarafina|icine)", behind) and "kapi" in between:
            toward = named.pop()[1]                                  # "mutfak kapısı salona doğru açılsın"
        elif not re.fullmatch(r"[ ,'-]*(?:ile|ve|veya|den|dan|[ln][ae])?[ ,'-]*", between):
            return None                                              # two things about two rooms
    rest = re.sub(_DOOR_TALK + "|" + _GONE + "|" + "|".join(rx for _k, rx in _KINDS), " ", left)
    if not named or len(named) > 2 or re.findall(r"[a-z]{2,}", rest):
        return None
    now = doors_of(plan)
    level = 0 if re.search(r"\bzemin", left) else int(m[1]) if (m := re.search(r"\b(\d+)\.? ?kat", left)) else None
    if len(named) == 1:                                              # "WC kapısı": the only door it has
        mine = {pair for (k, pair) in now if named[0][1] in pair and level in (None, k)}
        if len(mine) != 1:
            return None
        pair = [named[0][1], next(iter(next(iter(mine)) - {named[0][1]}))]
    else:
        pair = [n for _at, n, _w in named]
    if toward and toward not in pair:
        raise ValueError(f"{named[0][1]} kapısı {next(n for n in pair if n != named[0][1])} ile arasında; {toward} yönüne açılamaz.")
    wish = {"rooms": pair}
    said = re.sub(r"·+", " ", left)
    gone = re.search(_GONE, said)
    kind = next((k for k, rx in _KINDS if re.search(rx, said)), None)
    if gone and kind in (None, "door", "sliding", "double") and "yerine" not in said:
        kind = "none"
    size = re.search(r"(\d+(?:[.,]\d+)?) ?(cm|santim|m\b|metre)", said)
    if size:
        width = float(size[1].replace(",", ".")) / (100 if size[2] in ("cm", "santim") else 1)
        if not 0.7 <= width <= 4:
            raise ValueError(f"{width:g} m genişliğinde iç kapı olmaz; 0.70 ile 4 m arasında bir ölçü söyle.")
        wish["width"] = width
    elif m := re.search(r"\b(?:(genis|buyut)|dar|kucult)", said):          # by how much was not said: one size up or down
        width = next((v[1] for (k, pair_), v in now.items() if pair_ == frozenset(pair) and level in (None, k)), 0.9) + (0.2 if m[1] else -0.1)
        wish["width"] = round(min(4.0, max(0.7, width)), 2)
    if toward:
        wish["into"] = toward
    elif m := re.search(r"·+ ?(?:dogru|tarafina|icine)", left):
        wish["into"] = next(n for at, n, w in named if at == m.start())
    elif re.search(r"\bdisari", said) and len(named) == 1:
        wish["into"] = pair[1]
    elif re.search(r"\biceri", said) and len(named) == 1:
        wish["into"] = pair[0]
    for rx, at in ((r"\borta", 0.5), (r"\bsol", 0.0), (r"\bsag", 1.0)):
        if re.search(rx, said):
            wish["at"] = at
    there = any(pair_ == frozenset(pair) and level in (None, k) for k, pair_ in now)
    if kind == "none" and not there:
        raise ValueError(f"{pair[0]} ile {pair[1]} arasında zaten kapı yok.")
    if kind and (kind != "door" or not there):
        wish["kind"] = kind
    if level is not None:
        wish["floor"] = level
    if set(wish) <= {"rooms", "floor"}:                              # nothing was asked of a door that is there already
        return None
    old = [d for d in plan.get("doors") or [] if isinstance(d, dict)]
    same = next((d for d in old if {_fold(n) for n in d.get("rooms") or []} == {_fold(n) for n in pair} and d.get("floor") == wish.get("floor")), None)
    if same and wish.get("kind") != "none":
        wish = {**{k: v for k, v in same.items() if not (k == "kind" and v == "none")}, **wish}
    new = copy.deepcopy(plan)
    new["door_rule"], new["doors"] = 2, [copy.deepcopy(d) for d in old if d is not same] + [wish]
    after = {pair_: v for (k, pair_), v in doors_of(new).items() if level in (None, k)}
    if kind != "none" and frozenset(pair) not in after:
        raise ValueError(f"{pair[0]} ile {pair[1]} arasına kapı konamıyor: ortak duvarları yok ya da kapıya yetmeyecek kadar kısa.")
    if "width" in wish and kind != "none" and abs(after[frozenset(pair)][1] - wish["width"]) > 0.02:
        raise ValueError(f"{pair[0]} ile {pair[1]} arasındaki duvara {wish['width']:g} m kapı sığmıyor; en çok {after[frozenset(pair)][1]:g} m oluyor.")
    return new
