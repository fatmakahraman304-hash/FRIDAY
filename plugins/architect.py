"""Mimari stüdyo — the architect's drawing set from spoken directions.

One building model (the same plan FRIDAY's Blender engine builds) gives every
drawing an architect hands over: kat planları, A-A / B-B kesitleri, dört
görünüş, çatı planı, alan tablosu; as an AutoCAD DXF (2D set), a 3D DXF, an
true-to-scale PDF set with title blocks and pictures on FRIDAY's screen, an IFC4 BIM model (Revit, ArchiCAD),
a SketchUp Ruby builder and an OBJ for Lumion / D5 — every change saved as a new version in the
project's 01_Referanslar … 08_Final folders, never over an earlier one. The same model
is built in Blender in 3D, and a change ("balkonu kaldır", "salonu 1 m
büyüt") updates plans, sections, elevations and the 3D model together.
The user is the architect: FRIDAY draws exactly what they say.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

PLUGIN = {
    "name": "architect",
    "description": (
        "Mimari stüdyo (kullanıcı mimar): Türkçe tariften bina projesi ve TAM ÇİZİM SETİ üretir, hepsi kullanıcının kendi ofisinin "
        "ruhsat projesi standardında (akslar, kolonlar, çift ölçü zinciri, kapı-pencere kodları, kotlar, antetli ve numaralı paftalar) — kat planları, "
        "mobilya yerleşim, tavan ve elektrik-aydınlatma planları (priz, anahtar, armatür, linye, pano, devreler), "
        "A-A/B-B kesitleri, ön/arka/sol/sağ görünüşler, çatı planı, alan tablosu; AutoCAD DXF (2B set + 3B model), "
        "ölçekli PDF pafta seti ve ekranda resim. action=design yeni proje ('3+1 iki katlı villa çiz', 'kesit ve görünüşleri "
        "çıkar'); edit son projede YALNIZCA söylenen değişiklik ('balkonu kaldır', 'salonu 1 m büyüt', 'çatıyı kırma yap', 'planı 90 derece döndür', "
        "'aynala', 'girişi güneye çevir') "
        "— planlar, kesitler, görünüşler ve 3B birlikte güncellenir; show çizimi ekranda göster (which: plan, kesit, "
        "gorunus, cati, alan, hepsi); blender aynı binayı Blender'da 3B kurar; from_blender son Blender binasının "
        "çizimlerini çıkarır; autocad DXF'i AutoCAD'de açar (kuruluysa DWG'ye de çevirir); check teknik kontrol "
        "(oda alanları, merdiven, baş yüksekliği, gün ışığı, koridor, ıslak hacim havalandırması); accept kullanıcı bir "
        "kontrol notunu bilerek kabul edince ('koridor dar kalsın, bilerek yaptım') o notu bu projede susturur; areas alan hesabı; schedule kapı-pencere listesi, mahal listesi ve ön metraj (Excel: 'kaç kapı var', 'mahal listesi çıkar', 'metrajını yap'); teach kullanıcının kuralını öğren "
        "('yatak odaları en az 12 m² olsun', 'benim tarzım…'); rules ofisin çizim standardı ve öğrenilen kurallar ('çizim kuralların ne', 'paftaları nasıl çiziyorsun'); acad AutoCAD komutu/yöntemi "
        "sorusu ('AutoCAD'de tarama nasıl yapılır'); list projeler; sample örnek proje çiz; status son durum; "
        "env bilgisayardaki mimarlık programlarını tarar ve raporlar (AutoCAD, Revit, SketchUp, ArchiCAD, Lumion, D5, "
        "Photoshop: kurulu mu, açık mı, nasıl kontrol edilir, eksik izin/bağlantı); open son sürümü bir programda açar "
        "(app: revit | archicad | sketchup | lumion | d5 | autocad | photoshop); sketch elle çizilmiş krokinin "
        "fotoğrafından/taramasından, ödev ya da şartname (PDF, Word, fotoğraf) ve arsa bilgisinden (çekme mesafeleri, "
        "TAKS/KAKS, yol, kuzey) projeyi kurar — dosya sohbet paneline bırakılır ya da path verilir, 'kameradan' "
        "denirse kamerayla okur; arsa varsa vaziyet planı da çizilir — her proje IFC (Revit/ArchiCAD), "
        "SketchUp betiği, OBJ (Lumion/D5), DXF, PDF ile 01_Referanslar…08_Final klasörlerinde, her değişiklik yeni "
        "sürüm olarak kaydedilir; versions sürümler; final son sürümü 08_Final'e kopyalar. "
        "L, U, avlulu, konsollu ev; garaj, pergola, baca, güneş paneli, ışıklık, bahçe duvarı, cam korkuluk; modern, minimal, japandi, Akdeniz, "
        "brütalist, İskandinav, endüstriyel, dağ evi üslupları; bodrum kat (ışıklıklı), asansör, salon üstü galeri boşluğu / asma kat design/edit ile çizilir ve her paftada, her 3B modelde aynıdır. "
        "BLOK APARTMAN / SİTE: '3 bloklu site', 'A B C blok 6 katlı apartman', '80x120 arsaya 4 blok', '6 villalık site' design ile kurulur (bloklar, site içi yol, otopark, oyun alanı, vaziyet planı, site tablosu); "
        "edit ile 'bir blok daha ekle', 'B blok 8 katlı olsun', 'C bloğunu kaldır', 'A bloğu 5 m sağa kaydır', 'bloklar arası 15 m olsun'. "
        "perspective 3B çizimler: ön/arka/kuşbakışı perspektif, izometrik, mobilyalı 3B kat planı, kesit perspektifi, oda iç perspektifi ('perspektif çiz', '3D görünümünü çiz', "
        "'arka soldan kuşbakışı', 'salonun iç perspektifi'; request'e sözünü yaz) — PNG, PDF ve AutoCAD'de düzenlenen çizgi DXF. "
        "options aynı istek için birbirinden farklı 3 tasarım seçeneği ('bana birkaç alternatif sun', 'seçenek göster'), pick seçileni projeye çevirir ('ikinciyi seç'); "
        "details 1/20 detaylar: sistem kesiti, merdiven, asansör kuyusu, ıslak hacim açılımları ('detayları çiz', 'banyo detayı'); board A1 sunum paftası ('sunum paftası hazırla', 'jüri paftası'); "
        "renders Blender'da render seti: ön, bahçe, kuş bakışı, akşam, salon, mutfak, bodrum ('renderları al', 'iç mekân renderı'); cost yaklaşık maliyet, "
        "birim fiyatı kullanıcı söyler ('metrekaresi 30 bin liradan maliyeti ne')."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "design | edit | show | blender | from_blender | autocad | check | "
                                                    "accept | areas | teach | rules | acad | list | sample | status | env | "
                                                    "open | versions | final | sketch | brief | schedule | options | pick | details | board | renders | cost | perspective"},
        "app": {"type": "STRING", "description": "open: revit | archicad | sketchup | lumion | d5 | autocad | photoshop"},
        "path": {"type": "STRING", "description": "sketch/brief: the file (photo, scan, PDF, DXF of the parcel or a plan, KML / GeoJSON from TKGM, Word, Excel, text); empty = the "
                                                  "file dropped on FRIDAY's panel"},
        "source": {"type": "STRING", "description": "sketch/brief: camera to read a paper held up to the camera"},
        "request": {"type": "STRING", "description": "design/edit: the user's brief or change, complete, in their words; "
                                                     "teach: the rule; acad: the AutoCAD question"},
        "which": {"type": "STRING", "description": "show: plan | mobilya | tavan | elektrik | kesit | gorunus | cati | alan | vaziyet | perspektif | 3b plan | izometrik | hepsi "
                                                   "(default plan)"},
        "project": {"type": "STRING", "description": "Optional project folder name (default: the last one)"},
    }, "required": ["action"]},
}

PLUGIN_SETTINGS = {
    "title": "Mimari stüdyo",
    "fields": [{"key": "acad_path", "type": "text", "label": "AutoCAD (acad.exe) yolu",
                "placeholder": "Otomatik bulmak için boş bırak"},
               {"key": "office_architect", "type": "text", "label": "Antet: mimar", "placeholder": "Boşsa senin adın yazılır"},
               {"key": "office_architect_no", "type": "text", "label": "Antet: mimar sicil no", "placeholder": "Boşsa antette boş kalır"},
               {"key": "office_engineer", "type": "text", "label": "Antet: inşaat mühendisi", "placeholder": "Boşsa antette boş kalır"},
               {"key": "office_engineer_no", "type": "text", "label": "Antet: mühendis sicil no", "placeholder": "Boşsa antette boş kalır"},
               {"key": "office_drawn_by", "type": "text", "label": "Antet: çizen", "placeholder": "Boşsa FRIDAY"}],
}

from core.identity import artifact_home
from core.statefile import put_text

ROOT = artifact_home(Path.home()) / "Mimari"
_busy = threading.Lock()
_status = "Henüz mimari proje çizilmedi."

SAMPLE = {
    "name": "Örnek Villa", "width": 14, "depth": 10, "floors": 2, "floor_height": 3.0, "wall": 0.25,
    "inner_wall": 0.12, "slab": 0.2,
    "door_rule": 2,
    "rooms": [{"name": "Salon", "rect": [-6.75, -4.75, -0.9, 0.5]}, {"name": "Antre", "rect": [-0.9, -4.75, 1.2, 0.5]},
              {"name": "Mutfak", "rect": [1.2, -4.75, 6.75, 0.5]}, {"name": "Çalışma Odası", "rect": [-6.75, 0.5, -2.0, 4.75]},
              {"name": "Hol", "rect": [-2.0, 0.5, 4.0, 4.75]}, {"name": "WC", "rect": [4.0, 0.5, 6.75, 4.75]}],
    "floor_rooms": {"1": [{"name": "Yatak Odası 1", "rect": [-6.75, -4.75, 0, 0.5]},
                          {"name": "Yatak Odası 2", "rect": [0, -4.75, 6.75, 0.5]},
                          {"name": "Yatak Odası 3", "rect": [-6.75, 0.5, -2.0, 4.75]},
                          {"name": "Koridor", "rect": [-2.0, 0.5, 4.0, 4.75]},
                          {"name": "Banyo", "rect": [4.0, 0.5, 6.75, 4.75]}]},
    "windows": {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 2.9, "sides": ["front", "back", "left", "right"]},
    "entrance": {"side": "front", "x": 0.15, "width": 1.6, "height": 2.4, "canopy": True},
    "balconies": {"side": "front", "width": 3.4, "depth": 1.4, "from_floor": 1, "positions": [3.5], "rail": "glass"},
    "stairs": {"rect": [-0.1, 2.25, 3.95, 4.7]},
    "roof": {"type": "hip", "pitch": 30, "overhang": 0.5},
}

# What a sheet is about, by the beginnings of the words said; the first row that fits wins ("elektrik planı" is no floor plan).
WHICH = ((("3b", "3d"), "3B PLANI"), (("perspektif",), "PERSPEKTİF"), (("kusbakis",), "KUŞBAKIŞI"), (("izometri", "aksonometri"), "İZOMETR"), (("tablo",), "TABLOSU"),
         (("mobilya", "yerlesim", "tefris"), "MOBİLYA"), (("elektrik", "aydinlatma", "priz", "armatur", "linye"), "ELEKTRİK"), (("tavan",), "TAVAN"), (("kesit",), "KESİT"),
         (("gorunus", "gorunum", "cephe"), "GÖRÜNÜŞ"), (("cati",), "ÇATI PLANI"), (("alan", "metraj", "metrekare"), "ALAN"), (("vaziyet", "arsa", "yerleske"), "VAZİYET"), (("plan", "kat"), "KAT PLANI"))
SIDES = {"on": "ÖN", "arka": "ARKA", "sol": "SOL", "sag": "SAĞ"}
FLOORS = {"zemin": "ZEMİN", "giris": "ZEMİN", "bodrum": "BODRUM", "birinci": "1. KAT", "ikinci": "2. KAT", "ucuncu": "3. KAT", "dorduncu": "4. KAT", "besinci": "5. KAT", "normal": "NORMAL"}


def sheets_for(which: str, titles: list[str]) -> list[str]:
    """The sheets meant by "kesitler", "ön cephe", "birinci kat elektrik planı"; [] when the project has no such sheet."""
    from core import turkish
    said = turkish.fold(which).replace("'", " ")
    if not said:
        said = "plan"
    words = said.split()
    kind = next((title for stems, title in WHICH if any(w.startswith(stems) for w in words)), "")
    if m := re.search(r"\b([ab])\s*-?\s*\1?\b(?=.*kesit)", said):
        return [t for t in titles if t.startswith(f"{m[1].upper()}-{m[1].upper()}")]
    if m := re.search(r"\b([a-z])\s*blo[kg]", said):                       # "B blok kesitleri": that block's own sheets
        own = [t for t in titles if " · " in t and m[1].upper() in re.split(r"[ ,]+", t.split(" · ")[0].replace("BLOK", ""))]
        if own:
            short = {t.split(" · ", 1)[1]: t for t in own}
            return [short[t] for t in sheets_for(re.sub(r"\b[a-z]\s*blo\w*", "", said).strip(), list(short))]
    if "vaziyet" in words and "site" in words:
        return [t for t in titles if t in ("VAZİYET PLANI", "SİTE KUŞBAKIŞI", "SİTE TABLOSU")]
    hits = [t for t in titles if kind and kind in t]
    if kind in ("KESİT", "GÖRÜNÜŞ") and "PERSPEKTİF" not in kind:
        hits = [t for t in hits if "PERSPEKTİF" not in t and "İZOMETR" not in t]
    if kind == "PERSPEKTİF" and any(w.startswith(("kesit", "ic", "on", "arka", "site", "giris")) for w in words):
        from core.turkish import fold as low
        hits = [t for t in hits if any(low(t).startswith(w[:4]) or w[:5] in low(t) for w in words if w.startswith(("kesit", "ic", "on", "arka", "site", "giris")))] or hits
    if kind == "GÖRÜNÜŞ":
        side = next((title for w, title in SIDES.items() if w in words), "")
        hits = [t for t in hits if t.startswith(side)]
    floor = next((title for w, title in FLOORS.items() if any(x.startswith(w) for x in words)), "")
    if m := re.search(r"\b(\d)\s*\.?\s*kat", said):
        floor = f"{m[1]}. KAT"
    if re.search(r"\bust kat|en ust", said):
        uppers = sorted({t[:6] for t in titles if re.match(r"\d\. KAT", t)})
        floor = uppers[-1] if uppers else "NORMAL"
    if re.match(r"\d", floor) and not any(t.startswith(floor) for t in titles) and any(t.startswith("NORMAL") for t in titles):
        floor = "NORMAL"                                         # equal upper floors share one sheet
    if floor:
        hits = [t for t in hits or titles if t.startswith(floor)]
    return hits


# ── the architect's own rules ────────────────────────────────────────────────
def rules() -> list[str]:
    try:
        from memory import config_manager as cm
        return list((cm.get_plugin_config("architect") or {}).get("rules") or [])
    except Exception:
        return []


def teach(rule: str) -> str:
    from memory import config_manager as cm
    rule = " ".join(str(rule or "").split())[:300]
    if not rule:
        return "Hangi kuralı öğrenmemi istersin?"
    have = rules()
    if rule not in have:
        have.append(rule)
    cm.save_plugin_config("architect", {"rules": have[-60:]})
    return f"Öğrendim; bundan sonra her projede uygulayacağım: {rule}"


def brief_with_rules(request: str) -> str:
    from core import corrections
    own = list(dict.fromkeys(rules() + corrections.rules("architect")))      # taught, or corrected twice
    extra = ("\nThe architect's standing rules (apply them unless this request says otherwise):\n- " + "\n- ".join(own)) \
        if own else ""
    from core import office_style                                            # how the user's own office builds; the request wins
    return f"{request}{extra}\n{office_style.design_rules()}"


def office_defaults(plan: dict, request: str = "") -> dict:
    """A plan FRIDAY composes itself (no model gave one) follows the office where the words are silent."""
    from core import turkish
    said = turkish.fold(request)
    if not re.search(r"duvar", said):
        plan["wall"], plan["inner_wall"] = 0.25, 0.10
    if not re.search(r"doseme|kat yuksekli|tavan yuksekli|\d\s*(?:m|metre|cm)\s*(?:kat )?yuksek", said):
        plan["slab"], plan["floor_height"] = 0.15, 2.94
    if not plan.get("house_style") and not re.search(r"cati|kirma|besik|kiremit|teras", said):          # a named style brings its own roof
        plan["roof"] = {"type": "flat"}
    return plan


# ── technical check ─────────────────────────────────────────────────────────
BEDROOM = re.compile(r"yatak|oda\b|çocuk|misafir|bedroom", re.I)
LIVING = re.compile(r"salon|oturma|living", re.I)
WET = re.compile(r"wc|banyo|duş|tuvalet|lavabo|bath", re.I)
CORRIDOR = re.compile(r"koridor|hol|antre|giriş|corridor", re.I)


def check(plan: dict) -> list[str]:
    """Common technical checks an architect runs on a sketch. General good practice — not a legal ruling."""
    from core import arch_drawings as ad
    from plugins import _arch_campus as campus
    if campus.is_campus(plan):
        rows = campus.kinds(plan)
        return [f"Site: {n}." for n in campus.problems(plan)] + [(f"{', '.join(b['name'] for b in g)} · " if len(rows) > 1 else "") + n for own, g in rows for n in check(own)]
    b = ad.Building(plan)
    out = []
    whole = b
    for b, f in whole.all_levels():
        label = b.label(f.level)
        win_area = {}
        for w in f.walls:
            if not w.side:
                continue
            for o in w.openings:
                if o.kind not in ("window", "balcony"):
                    continue
                p = w.point(o.u)
                for r in f.rooms:
                    x0, y0, x1, y1 = (float(v) for v in r["rect"])
                    if min(x0, x1) - 0.3 <= p[0] <= max(x0, x1) + 0.3 and min(y0, y1) - 0.3 <= p[1] <= max(y0, y1) + 0.3:
                        win_area[r["name"]] = win_area.get(r["name"], 0.0) + o.width * o.height
                        break
        for r in f.rooms:
            name = str(r.get("name", ""))
            if ad.SHAFT.search(name):
                continue
            a = ad.net_area(r, b, f.level)
            x0, y0, x1, y1 = (float(v) for v in r["rect"])
            short = min(abs(x1 - x0), abs(y1 - y0))
            if WET.search(name) and win_area.get(name, 0.0) <= 0:
                out.append(f"{label} · {name}: dışarıya penceresi yok — havalandırma bacası (şaft) gerekir.")
            sleeps = BEDROOM.search(name) and not re.search(r"teknik|depo|çamaşır|giyinme|hobi|spor|sinema", name, re.I)
            if sleeps and a < 9:
                out.append(f"{label} · {name}: {a:.1f} m² — yatak odası için küçük (genelde ≥ 9 m²).")
            if LIVING.search(name) and a < 16:
                out.append(f"{label} · {name}: {a:.1f} m² — salon için küçük (genelde ≥ 16 m²).")
            if (sleeps or LIVING.search(name)) and short < 2.5:
                out.append(f"{label} · {name}: dar kenar {short:.2f} m — yaşama odası için dar (genelde ≥ 2.5 m).")
            if CORRIDOR.search(name) and short < 1.1:
                out.append(f"{label} · {name}: genişlik {short:.2f} m — koridor dar (genelde ≥ 1.10 m).")
            needs_light = sleeps or LIVING.search(name) or re.search(r"mutfak|kitchen", name, re.I)
            if needs_light and a > 0:
                ratio = win_area.get(name, 0.0) / a
                if ratio < 1 / 8:
                    out.append(f"{label} · {name}: pencere alanı döşemenin %{ratio * 100:.0f}'i — gün ışığı için "
                               "genelde en az 1/8 (%12.5) istenir.")
    b = whole
    out += b.door_notes
    if b.stairs:
        st = b.stair()
        rise = st["riser"]
        tread = min(fl[6] for fl in st["flights"])
        blondel = 2 * rise * 100 + tread * 100
        if not 60 <= blondel <= 65:
            out.append(f"Merdiven: rıht {rise * 100:.1f} cm, basamak {tread * 100:.1f} cm → 2r+b = {blondel:.0f} cm "
                       "(rahat merdiven için 60–65 cm).")
        width = min(abs(fl[3] - fl[2]) for fl in st["flights"])
        if width < 1.0:
            out.append(f"Merdiven kol genişliği {width:.2f} m — genelde ≥ 1.00 m (konutta).")
        for r0, r1, *_rest in st["landings"]:
            if abs(r1 - r0) < width - 1e-6:
                out.append(f"Merdiven sahanlığı {abs(r1 - r0):.2f} m — kol genişliğinden kısa olmamalı.")
        if b.floors > 2:                                      # a flight above the flight: what is left to walk under
            head = b.fh - b.ts - rise
            if head < 2.10:
                out.append(f"Merdivende baş yüksekliği {head:.2f} m — genelde ≥ 2.10 m.")
    elif b.floors > 1:
        out.append("Birden çok kat var ama merdiven yok.")
    if b.fh < 2.8:
        out.append(f"Kat yüksekliği {b.fh:.2f} m — net yükseklik düşük kalabilir (genelde brüt ≥ 2.80 m).")
    for ok, text in b.site_report():                          # the parcel's limits: TAKS, KAKS, height, setbacks
        if not ok:
            out.append(f"Arsa: {text}.")
    return out


def _note_key(note: str) -> str:
    """The same remark keeps its key when only its numbers move: accepted stays accepted."""
    return re.sub(r"[\d.,%]+", "#", note)


def critique(plan: dict, folder: Path | None = None) -> list[str]:
    """The critic's remarks the architect has not already answered with 'bilerek yaptım', gravest first."""
    from core import project_memory as pm
    accepted = set(pm.load(folder)["accepted"]) if folder is not None else set()
    weight = ("merdiven", "baş yüksekliği", "gün ışığı", "arsa:", "kapısız", "içinden girilebiliyor", "koridor", "küçük", "dar")

    def rank(note):
        return next((i for i, w in enumerate(weight) if w in note.lower()), len(weight))
    return sorted((n for n in check(plan) if _note_key(n) not in accepted), key=rank)


def critic_line(notes: list[str]) -> str:
    if not notes:
        return ""
    return ("Mimari eleştiri (dediğini aynen çizdim, karar senin): " + " | ".join(notes[:3])
            + (f" | +{len(notes) - 3} not daha" if len(notes) > 3 else ""))


# ── projects ────────────────────────────────────────────────────────────────
def _slug(text: str) -> str:
    low = str(text or "proje").translate({ord("İ"): "i", ord("I"): "ı"}).lower()
    s = re.sub(r"[^0-9a-zçğıöşü]+", "-", low).strip("-")
    return (s or "proje")[:40]


def _file_slug(text: str) -> str:
    """ASCII for file names: older CAD/BIM/render programs choke on ç, ğ, ı, ö, ş, ü in a path."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")
    return re.sub(r"[^0-9a-z]+", "-", str(text or "proje").translate(table).lower()).strip("-")[:40] or "proje"


def projects() -> list[Path]:
    if not ROOT.is_dir():
        return []
    return sorted((p for p in ROOT.iterdir() if (p / "plan.json").is_file()), key=lambda p: p.stat().st_mtime)


def project_dir(name: str = "") -> Path | None:
    """The named project, the newest of them; the last one worked on when no name is given. None when there is none by that name:
    the change asked for one house must not be made to another."""
    found = projects()
    if not name:
        return found[-1] if found else None
    from core import turkish
    called = lambda p: re.sub(r"^\d{8}-\d{4,6}-", "", p.name).replace("-", " ")                     # noqa: E731
    hits = turkish.pick(re.sub(r"\s+(?:projesi|projem|projesini|projesinin|projesinde)$", "", name.strip()), found, called) or [p for p in found if name.lower() in p.name.lower()]
    return hits[-1] if hits else None


FOLDERS = ("01_Referanslar", "02_Konsept", "03_AutoCAD", "04_Revit", "05_SketchUp", "06_Render", "07_Sunum",
           "08_Final")


def versions(folder: Path) -> list[int]:
    """Every version of the project kept in 02_Konsept (plans named <proje>_<tarih>_vNN_plan.json)."""
    found = set()
    for p in (folder / "02_Konsept").glob("*_v[0-9]*_plan.json"):
        m = re.search(r"_v(\d+)_plan\.json$", p.name)
        if m:
            found.add(int(m.group(1)))
    return sorted(found)


def areas_text(plan: dict) -> str:
    """The areas of the building; on a site of the whole, then of each kind of block."""
    from core import arch_drawings as ad
    from plugins import _arch_campus as campus
    if not campus.is_campus(plan):
        return ad.area_text(ad.Building(plan))
    f = campus.figures(plan)
    return "\n".join([campus.said(plan), f"Taban {f['foot']:.2f} m², yeşil alan {f['green']:.2f} m²."] +
                     [f"— {', '.join(b['name'] for b in group)} —\n" + ad.area_text(ad.Building(own)) for own, group in campus.kinds(plan)])


def draw(plan: dict, folder: Path, architect: str = "") -> dict:
    """Every drawing and model of the plan as a NEW version in the project's folders; earlier versions stay.
    01_Referanslar · 02_Konsept (plan, alanlar, kontroller) · 03_AutoCAD (DXF/DWG) · 04_Revit (IFC) ·
    05_SketchUp (Ruby → SKP) · 06_Render (OBJ+MTL) · 07_Sunum (PNG, PDF) · 08_Final (on 'final')."""
    from core import arch_drawings as ad
    from core import arch_exchange as ax
    from core import arch_office as ao, arch_site, office_sheets as sheet
    from plugins import _arch_campus as campus
    folder.mkdir(parents=True, exist_ok=True)
    for name in FOLDERS:
        (folder / name).mkdir(exist_ok=True)
    version = (max(versions(folder)) + 1) if versions(folder) else 1
    base = f"{_file_slug(plan.get('name') or folder.name)}_{time.strftime('%Y%m%d')}_v{version:02d}"
    plan = dict(plan, version=version)
    sub = {k: folder / k for k in FOLDERS}

    def fresh(path: Path) -> Path:                     # never write over a file that is already there
        n = 2
        out = path
        while out.exists():
            out = path.with_name(f"{path.stem}-{n}{path.suffix}")
            n += 1
        return out
    from core import statefile
    if not statefile.write(folder / "plan.json", plan):
        raise OSError(f"proje kaydedilemedi (disk dolu olabilir): {folder}")
    fresh(sub["02_Konsept"] / f"{base}_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
    ds = arch_site.full_set(plan)                                          # the user's own office standard, on every project
    pages = sheet.sheets(plan, ds, {"architect": architect})
    files = {"pngs": [], "version": version, "base": base, "drawings": ds}
    for k, d in enumerate(ds, 1):
        png = sheet.write_png(d, fresh(sub["07_Sunum"] / f"{base}_{k:02d}-{_file_slug(d.title)}.png"))
        files["pngs"].append((d.title, png))
    files["dxf"] = sheet.write_dxf(pages, fresh(sub["03_AutoCAD"] / f"{base}_cizim-seti.dxf"))
    files["dxf3d"] = ad.write_dxf_3d(plan, fresh(sub["03_AutoCAD"] / f"{base}_model-3b.dxf"))
    files["pdf"] = sheet.write_pdf(pages, fresh(sub["07_Sunum"] / f"{base}_pafta-seti.pdf"))
    files["sheets"] = [f"{p.number} {p.name}" for p in pages]
    files["standard"] = arch_site.problems(plan, ds)
    files["assumptions"] = ao.assumptions(plan)
    files["ifc"] = ax.write_ifc(plan, fresh(sub["04_Revit"] / f"{base}_model.ifc"), architect)
    files["obj"] = ax.write_obj(plan, fresh(sub["06_Render"] / f"{base}_model.obj"))
    files["rb"] = ax.write_sketchup_rb(plan, fresh(sub["05_SketchUp"] / f"{base}_kur.rb"),
                                       skp_out=sub["05_SketchUp"] / f"{base}.skp")
    b = ad.Building(plan)
    files["areas"] = areas_text(plan)
    fresh(sub["02_Konsept"] / f"{base}_alan-tablosu.txt").write_text(files["areas"], encoding="utf-8")
    notes = check(plan)
    files["check"] = notes
    fresh(sub["02_Konsept"] / f"{base}_teknik-kontrol.txt").write_text(
        "\n".join(notes) or "Kontrollerde sorun görülmedi.", encoding="utf-8")
    files["quality"] = quality(plan, files)
    fresh(sub["02_Konsept"] / f"{base}_kalite-kontrol.txt").write_text(
        "\n".join(("✓ " if ok else "✗ ") + text for ok, text in files["quality"]), encoding="utf-8")
    manifest = {"version": version, "base": base,
                "pngs": [{"title": t, "file": str(p_.relative_to(folder))} for t, p_ in files["pngs"]],
                **{k: str(files[k].relative_to(folder)) for k in ("dxf", "dxf3d", "pdf", "ifc", "obj", "rb")}}
    put_text(folder / "dosyalar.json", json.dumps(manifest, ensure_ascii=False, indent=1))
    put_text(folder / "cizimler.json", json.dumps(manifest["pngs"], ensure_ascii=False))
    return files


def quality(plan: dict, files: dict) -> list[tuple[bool, str]]:
    """Quality control: every output opened again, and the model checked for clashes and floor consistency."""
    from core import arch_exchange as ax
    from plugins._arch_layout import Building, inside, inset
    out = []
    for key in ("dxf", "dxf3d", "pdf", "ifc", "obj", "rb"):
        out.append(ax.verify(files[key]))
    bad_png = [p.name for _t, p in files["pngs"] if not ax.verify(p)[0]]
    out.append((not bad_png, f"{len(files['pngs'])} çizim görüntüsü" + (f" — açılmayan: {', '.join(bad_png)}" if bad_png else "")))
    wrong = files.get("standard") or []
    out.append((not wrong, "Ofis standardı: ölçü zincirleri, merdiven ve alanlar tutuyor" if not wrong else "; ".join(wrong[:4])))
    from plugins import _arch_campus as campus
    if campus.is_campus(plan):
        bad = [n for n in campus.problems(plan) if "otopark yeri" not in n]
        out.append((not bad, "Bloklar arsanın içinde, birbirine ve yola binmiyor" if not bad else "; ".join(bad[:4])))
    b = Building(plan)
    for note in b.notes:
        out.append(("taşıyor" not in note, note))
    clashes = []
    for bb, f in b.all_levels():
        floor = bb.label(f.level)
        rects = [(r.get("name", "?"), [float(v) for v in r["rect"]]) for r in f.rooms]
        for i, (na, ra) in enumerate(rects):
            for nb, rb_ in rects[i + 1:]:
                ox = min(max(ra[0], ra[2]), max(rb_[0], rb_[2])) - max(min(ra[0], ra[2]), min(rb_[0], rb_[2]))
                oy = min(max(ra[1], ra[3]), max(rb_[1], rb_[3])) - max(min(ra[1], ra[3]), min(rb_[1], rb_[3]))
                if ox > 0.3 and oy > 0.3:
                    clashes.append(f"{floor}: '{na}' ile '{nb}' çakışıyor")
            inner = inset(f.poly, b.t / 2)
            x0, y0, x1, y1 = ra
            e = min(0.3, abs(x1 - x0) / 4, abs(y1 - y0) / 4)
            if not all(inside(inner, (x, y)) for x, y in ((min(x0, x1) + e, min(y0, y1) + e), (max(x0, x1) - e, min(y0, y1) + e),
                                                          (max(x0, x1) - e, max(y0, y1) - e), (min(x0, x1) + e, max(y0, y1) - e))):
                clashes.append(f"{floor}: '{na}' dış duvarların dışına taşıyor")
    out.append((not clashes, "Mahal çakışması yok" if not clashes else "; ".join(clashes[:6])))
    if b.stairs and (b.floors > 1 or b.cellar):
        sx0, sy0, sx1, sy1 = (float(v) for v in b.stairs)
        sx0, sx1, sy0, sy1 = *sorted((sx0, sx1)), *sorted((sy0, sy1))

        def holds(r):                                          # the whole stair in one room: no wall stands on the steps
            x0, y0, x1, y1 = (float(v) for v in r["rect"][:4])
            w, h = min(max(x0, x1), sx1) - max(min(x0, x1), sx0), min(max(y0, y1), sy1) - max(min(y0, y1), sy0)
            return w > 0 and h > 0 and w * h >= 0.9 * (sx1 - sx0) * (sy1 - sy0)
        names = [any(holds(r) for r in f.rooms) for _bb, f in b.all_levels()]
        out.append((all(names), "Merdiven her katta bir odanın içinde, üstünden duvar geçmiyor" if all(names) else
                    "Merdivenin yeri oda planına uymuyor, üstünden duvar geçiyor (" + ", ".join(
                        bb.label(f.level).lower() for (bb, f), ok in zip(b.all_levels(), names) if not ok) + ")"))
    return out


def _architect_name() -> str:
    try:
        from memory import config_manager as cm
        return cm.get_user_name() or ""
    except Exception:
        return ""


def _own_plan(request: str, why: Exception) -> dict:
    """No model gave a plan: the one FRIDAY composes itself — when the words give a size or a number of rooms to compose it from."""
    from plugins import _arch_templates as ready
    from plugins import _arch_modern as modern
    w = modern.wishes(request)
    if not (ready.size_in(request) or ready.beds_in(request) or re.search(r"apartman", request, re.I) or w["form"] or w["garage"] or w["style"]):
        raise why
    plan = office_defaults(ready.fallback_plan(request), request)
    plan.setdefault("notes", []).append("Şu an hiçbir model plan veremedi; ölçü, kat ve oda sayısını sözünden alıp planı kendim kurdum: "
                                        + ready.said_of(plan) + ". Tarifteki öbür istekler bunda yok; model dönünce yeniden çizdirebilirsin.")
    print(f"[Mimari] model plan veremedi, plan sözden kuruldu: {type(why).__name__}: {str(why)[:160]}")
    return plan


def _own_from_words(text: str, why: Exception) -> dict:
    """An assignment in words whose plan the model could not get right: FRIDAY's own plan of the size, floors and rooms written there, on
    the parcel written there. When that does not hold either, what was wrong with the model's is said."""
    from core import parcel
    from plugins import _blender_brain as brain
    building = " ".join(s for s in re.split(r"(?<!\d)[.;\n]+|[.;\n]+(?!\d)", text)              # "arsa 24 x 26 m" is not the size of the house
                        if not re.search(r"\b(?:arsa|parsel|çekme|cekme|taks|kaks|emsal|yol|imar)", s, re.I))
    try:
        plan = _own_plan(building, why)
        parcel.apply(plan, text)
        plan, _fixed = brain.fit_site_limits(plan)
        wrong = brain.check_plan(plan)
    except Exception as exc:
        print(f"[Mimari] kendi planı da kurulamadı: {type(exc).__name__}: {str(exc)[:120]}")
        raise why from None
    if wrong:
        print("[Mimari] kendi planı da tutmadı: " + "; ".join(wrong[:2]))
        raise why
    return plan


def _one_plan(request: str) -> dict:
    """The plan of one building from the words: the model's, measured against them; FRIDAY's own when no model answers."""
    from core import verify
    from plugins import _blender_brain as brain
    try:
        plan = brain.make_plan(brief_with_rules(request))
    except Exception as exc:
        plan = _own_plan(request, exc)
    wrong = verify.request_problems(request, plan) if not plan.get("fallback") else []      # floors, roof, rooms against the words
    if wrong:
        better = brain.make_plan(brief_with_rules(request), previous=plan, problems=wrong)
        if len(verify.request_problems(request, better)) < len(wrong):
            plan = better
    if request:
        plan.setdefault("brief", request)
    if plan.get("door_rule") == 2:
        plan.setdefault("window_rule", 2)
        plan.setdefault("furnish", 2)
    plan.setdefault("module", 0.05)                                     # windows on whole 5 cm steps, in the drawings and in 3D
    return plan


def new_project(request: str, plan: dict | None = None) -> tuple[Path, dict, dict]:
    from plugins import _arch_campus as campus
    if plan is None and (want := campus.wanted(request)):           # a site: the building it repeats is designed like any other, then the blocks are set out
        plan = campus.arrange(_one_plan(campus.one_of_them(request)), want)
        plan["brief"] = request
    elif plan is None:
        plan = _one_plan(request)
    folder = ROOT / f"{time.strftime('%Y%m%d-%H%M')}-{_slug(plan.get('name') or request)}"
    n = 2
    while folder.exists():
        folder = folder.with_name(f"{folder.name.rsplit('-v', 1)[0]}-v{n}")
        n += 1
    files = draw(plan, folder, _architect_name())
    if request:
        from core import verify
        files["self_check"] = verify.lines(request, plan)[1]
        _remember(folder, request, plan, "tarif")
    return folder, plan, files


def _remember(folder: Path, words: str, plan: dict, kind: str) -> None:
    """The user's words into the project's memory. The drawing is done either way."""
    try:
        from core import project_memory as pm
        pm.set_name(folder, str(plan.get("name") or folder.name))
        pm.decide(folder, words, version=_files_of(folder).get("version"), kind=kind)
    except Exception as exc:
        print(f"[Mimari] proje hafızasına yazılamadı: {exc}")


STATE_FILES = ("plan.json", "dosyalar.json", "cizimler.json")       # which version is the current one


def edit_project(folder: Path, instruction: str) -> tuple[Path, dict, dict]:
    """Only the change asked for, saved as the project's next version; the earlier versions stay as they were."""
    from plugins import _blender_brain as brain
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    from core import undo, verify
    new = brain.edit_plan(plan, instruction)
    wrong = verify.edit_problems(instruction, plan, new)
    if wrong:                                                # look at it, say what is off, try once more
        again = brain.edit_plan(plan, f"{instruction}\n(A first attempt was wrong: {'; '.join(wrong)}. Fix exactly that.)")
        if len(verify.edit_problems(instruction, plan, again)) < len(wrong):
            new = again
    new.setdefault("user_rules", plan.get("user_rules") or [])
    for key in ("module", "window_rule", "furnish", "axes", "columns", "permit"):                     # how it is drawn does not change with what is changed
        if key in plan:
            new.setdefault(key, plan[key])
    history = list(plan.get("history") or []) + [instruction]
    new["history"] = history[-30:]
    snap = undo.Snapshot([folder / f for f in STATE_FILES])
    try:
        files = draw(new, folder, _architect_name())
    except Exception:
        snap.restore()                                       # the project stays on its last whole version
        raise
    snap.commit(f"mimari değişiklik: {instruction}")
    files["self_check"] = verify.lines(instruction, new, before=plan)[1]
    files["new_notes"] = [str(n) for n in new.get("notes") or [] if n not in (plan.get("notes") or []) and not str(n).startswith("Yerleşim:")]
    _remember(folder, instruction, new, "değişiklik")
    return folder, new, files


def _summary(folder: Path, plan: dict, files: dict) -> str:
    from core import arch_drawings as ad
    from plugins import _arch_campus as campus
    b = ad.Building(plan)
    lines = [f"{plan.get('name', 'Proje')} — sürüm {files.get('version', 1)}: {b.floors} kat, {b.W:g} × {b.D:g} m, "
             f"kat yüksekliği {b.fh:g} m, "
             f"{'kırma' if b.roof_type == 'hip' else 'beşik' if b.roof_type == 'gable' else 'tek eğimli' if b.roof_type == 'shed' else 'teras'} çatı.",
             *([campus.said(plan)] if campus.is_campus(plan) else []),
             *([n for n in plan.get("notes") or [] if str(n).startswith("Şu an hiçbir model")][:1] if plan.get("fallback") and files.get("version", 1) == 1 else []),
             *(files.get("new_notes") or []),
             *(line for line in (files.get("self_check"), critic_line(critique(plan, folder))) if line),
             "Çizimler: " + ", ".join(t for t, _p in files["pngs"]) + ".",
             *(["Paftalar (ofis standardında): " + ", ".join(files["sheets"]) + "."] if files.get("sheets") else []),
             *(["Varsayımlarım: " + "; ".join(files["assumptions"]) + "."] if files.get("assumptions") else []),
             f"AutoCAD (03_AutoCAD): {files['dxf'].name} ve {files['dxf3d'].name}.",
             f"Revit/ArchiCAD (04_Revit): {files['ifc'].name} — IFC4 BIM modeli.",
             f"SketchUp (05_SketchUp): {files['rb'].name} — SketchUp'ta modeli kurar ve .skp kaydeder.",
             f"Lumion/D5 (06_Render): {files['obj'].name} — malzemeli 3B model.",
             f"Sunum (07_Sunum): {files['pdf'].name} ve çizim görüntüleri.",
             files["areas"]]
    if files["check"]:
        lines.append("Teknik kontrol notları:\n- " + "\n- ".join(files["check"][:12]))
    else:
        lines.append("Teknik kontrol: sorun görülmedi.")
    failed = [t for ok, t in files.get("quality") or [] if not ok]
    lines.append("Kalite kontrol: " + ("bütün dosyalar açılıp okundu, sorun yok." if not failed else
                                       "SORUNLU — " + "; ".join(failed[:6])))
    lines.append(f"Klasör: {folder}")
    return "\n".join(lines)


def _draw_live(player, drawings, picture: str, title: str) -> bool:
    """The new sheets are drawn line by line while the user looks on; the finished picture follows. Not in the system audit."""
    from core import audit_mode, live_plan
    if not drawings or not hasattr(player, "show_drawing") or audit_mode.active():
        return False
    try:
        player.show_drawing([live_plan.steps(d) for d in drawings[:3]], picture, title)
        return True
    except Exception as exc:                              # the sheets themselves are finished: they are shown as a picture
        print(f"[Mimari] Canlı çizim gösterilemedi: {type(exc).__name__}: {exc}")
        return False


def _show(player, files, which="plan") -> list[str]:
    """Puts the sheets on the screen and gives their titles; a project's first plan when what was said fits none of them."""
    if str(which or "plan") == "plan" and any(t == "VAZİYET PLANI" for t, _p in files["pngs"]) and any(t.startswith("SİTE") for t, _p in files["pngs"]):
        which = "vaziyet site"                                               # a site is seen whole first
    want = sheets_for(str(which or "plan"), [t for t, _p in files["pngs"]]) or [files["pngs"][0][0]]
    chosen = [(t, p) for t, p in files["pngs"] if t in want][:4]
    if player is not None and hasattr(player, "show_image"):
        picture, head = str(chosen[0][1] if len(chosen) == 1 else _together([p for _t, p in chosen])), " · ".join(t for t, _p in chosen)
        if not _draw_live(player, [d for d in files.get("drawings") or () if d.title in {t for t, _p in chosen}], picture, head):
            player.show_image(picture, head)
    return [t for t, _p in chosen]


def _together(paths: list[Path]) -> Path:
    """Up to four sheets as one picture, two by two: "kesitleri göster" means both of them."""
    from PIL import Image
    cards = []
    for p in paths:
        with Image.open(p) as im:
            cards.append(im.convert("RGB").resize((1400, round(1400 * im.height / im.width)), Image.Resampling.LANCZOS))
    cols, high = (1 if len(cards) == 1 else 2), max(c.height for c in cards)
    out = Image.new("RGB", (cols * 1400 + (cols - 1) * 24, -(-len(cards) // cols) * high + (-(-len(cards) // cols) - 1) * 24), "white")
    for i, c in enumerate(cards):
        out.paste(c, (i % cols * 1424, i // cols * (high + 24)))
    target = Path(tempfile.gettempdir()) / "friday-paftalar.png"
    out.save(target)
    return target


def _files_of(folder: Path) -> dict:
    """The current version's files (from dosyalar.json); older flat projects keep their old names."""
    try:
        m = json.loads((folder / "dosyalar.json").read_text(encoding="utf-8"))
        out = {"pngs": [(e["title"], folder / e["file"]) for e in m["pngs"]], "version": m.get("version", 1),
               "base": m.get("base", "")}
        for k in ("dxf", "dxf3d", "pdf", "ifc", "obj", "rb"):
            out[k] = folder / m[k] if m.get(k) else folder / f"__yok__.{k}"
        return out
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        pngs = [(e["title"], folder / e["file"]) for e in json.loads((folder / "cizimler.json").read_text(encoding="utf-8"))]
    except Exception:
        pngs = []
    return {"pngs": pngs, "dxf": folder / "cizim-seti.dxf", "dxf3d": folder / "model-3b.dxf",
            "pdf": folder / "pafta-seti.pdf", "ifc": folder / "__yok__.ifc", "obj": folder / "__yok__.obj",
            "rb": folder / "__yok__.rb"}


def finalize(folder: Path) -> list[Path]:
    """The current version copied into 08_Final (copies; nothing moved, nothing written over)."""
    files = _files_of(folder)
    target = folder / "08_Final"
    target.mkdir(exist_ok=True)
    out = []
    paths = [p for _t, p in files["pngs"]] + [files[k] for k in ("dxf", "dxf3d", "pdf", "ifc", "obj", "rb")]
    for k in ("dxf", "dxf3d"):
        dwg = files[k].with_suffix(".dwg")
        if dwg.is_file():
            paths.append(dwg)
    mtl = files["obj"].with_suffix(".mtl")
    if mtl.is_file():
        paths.append(mtl)
    skp = folder / "05_SketchUp" / f"{files.get('base', '')}.skp"
    if skp.is_file():
        paths.append(skp)
    for p in paths:
        if not p.is_file():
            continue
        dest = target / p.name
        n = 2
        while dest.exists():
            dest = target / f"{p.stem}-{n}{p.suffix}"
            n += 1
        shutil.copy2(p, dest)
        out.append(dest)
    return out


# ── the other programs ──────────────────────────────────────────────────────
def open_in(app: str, folder: Path) -> str:
    """The current version opened in the program the architect named — honestly said how far it went."""
    from core import arch_env
    files = _files_of(folder)
    from core.turkish import fold
    said = fold(app).replace(" ", "")
    key = next((k for k, words in {"archicad": ("archicad", "arsikad"), "autocad": ("autocad", "otokad", "otocad", "acad"), "revit": ("revit",), "sketchup": ("sketchup", "skecap", "sketch"),
                                   "lumion": ("lumion", "lumiyon"), "d5": ("d5", "de5"), "photoshop": ("photoshop", "fotosop", "photosop"), "blender": ("blender", "blendir")}.items()
                if any(w in said for w in words)), None)
    if key is None:
        return f"'{app}' için bağlantım yok. Seçenekler: AutoCAD, Revit, SketchUp, ArchiCAD, Lumion, D5, Photoshop."
    if key == "autocad":
        return open_in_autocad(files["dxf"])
    if key == "blender":
        return "Blender için: action=blender (bina Blender'da 3B kurulur)."
    spec = arch_env.PROGRAMS[key]
    exe = arch_env.find_exe(spec)
    if os.name != "nt" or exe is None:
        target = {"revit": files["ifc"], "archicad": files["ifc"], "sketchup": files["rb"], "photoshop": files["pngs"][0][1] if files["pngs"] else files["pdf"]}.get(key, files["obj"])
        return (f"{spec['title']} bu bilgisayarda bulunamadı; açamadım. Dosya hazır: {target} — "
                f"{spec['title']} kurulu bir bilgisayarda: {IMPORT_STEPS[key]}")
    try:
        if key == "sketchup":
            subprocess.Popen([str(exe), "-RubyStartup", str(files["rb"])])
            return (f"SketchUp açılıyor; açılınca {files['rb'].name} betiği binayı kurup "
                    f"05_SketchUp klasörüne .skp olarak kaydedecek.")
        if key == "photoshop":
            png = files["pngs"][0][1] if files["pngs"] else None
            subprocess.Popen([str(exe)] + ([str(png)] if png else []))
            return f"Photoshop açılıyor{' ve ' + png.name + ' yükleniyor' if png else ''}."
        target = files["ifc"] if key in ("revit", "archicad") else files["obj"]
        if key == "archicad":
            subprocess.Popen([str(exe), str(target)])
            return f"ArchiCAD {target.name} ile açılıyor (IFC). Açıldığını ekranda kontrol et."
        subprocess.Popen([str(exe)])
        subprocess.Popen(["explorer", "/select,", str(target)])
        return (f"{spec['title']} açılıyor; dosya {target.name} Gezgin'de seçili. "
                f"{spec['title']} dışarıdan dosya yükleme komutu almadığı için son adım senin: {IMPORT_STEPS[key]}")
    except Exception as exc:
        return f"{spec['title']} açılamadı: {exc}"


IMPORT_STEPS = {
    "revit": "Revit'te Dosya → Aç → IFC, dosyayı seç (kaydedince RVT olur).",
    "archicad": "ArchiCAD'de Dosya → Aç, IFC dosyasını seç.",
    "sketchup": "SketchUp'ta Pencere → Ruby Konsolu, load 'betik yolu' yaz (betik modeli kurup .skp kaydeder).",
    "lumion": "Lumion'da İçe aktar → Yeni model → OBJ dosyasını seç; malzemeler isimleriyle gelir.",
    "d5": "D5'te İçe aktar → model, OBJ dosyasını seç; malzemeler isimleriyle gelir.",
    "photoshop": "Photoshop'ta Dosya → Aç.",
}


# ── a sketch, an assignment or a site survey → the project ──────────────────
READ_DOC = """You read an architect's material and turn it into ONE building plan for FRIDAY's architecture engine.
The material is a hand-drawn sketch (kroki) of a plan, a photo/scan/PDF/text of an architecture assignment (ödev,
proje şartnamesi), a site survey (arsa / aplikasyon / imar durumu), or several of these.
- From a sketch: the outline (L, U, angled, curved walls are fine), every room with its name, every dimension
  written on it (cm or m) — written dimensions are exact; where nothing is written, estimate from the
  drawing's proportions and say so in "assumptions". Doors and windows where they are drawn.
- From an assignment: the programme (each room and its area or count), floors, style, the parcel (its
  dimensions and shape, the road side, north), setbacks (çekme mesafeleri), TAKS, KAKS / emsal, height and floor
  limits — fill "site" with them and design a plan that meets them.
- Never invent what is neither drawn nor written, except what a building needs (outer walls, slabs, an entrance,
  windows, stairs between floors). Coordinates in metres, the building near the origin, the road on -y.
Return JSON only: {"plan": {...}, "read": "one Turkish sentence: what you read", "assumptions": ["Turkish", ...],
"questions": ["Turkish question about anything you could not read", ...]}
The plan format:
"""

TEXT_EXT = (".txt", ".md", ".docx", ".docm", ".doc", ".odt", ".rtf", ".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".ppt", ".odp", ".html", ".htm")       # a brief, or the programme as a table


def material_parts(path: Path | None = None, camera: bool = False) -> tuple[list, str]:
    """(model parts, a short label) for a sketch photo, a scan, a PDF, a Word/text brief or a camera frame."""
    from google.genai import types
    if camera:
        from actions.screen_processor import _capture_camera
        data, mime = _capture_camera()
        return [types.Part.from_bytes(data=data, mime_type=mime or "image/jpeg")], "kamera görüntüsü"
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Dosya bulunamadı: {path}")
    ext = path.suffix.lower()
    if ext == ".pdf":
        data = path.read_bytes()
        if len(data) > 18_000_000:
            raise ValueError(f"{path.name} çok büyük ({len(data) // 1_000_000} MB); daha küçük bir tarama gönder.")
        return [types.Part.from_bytes(data=data, mime_type="application/pdf")], path.name
    from core import pictures
    if ext in pictures.KINDS:
        # A sketch photographed sideways has to stand upright before the model measures it, and a large scan is made smaller, not refused.
        import io
        im = pictures.flat(pictures.load(path))
        im.thumbnail((3072, 3072))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
        return [types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")], path.name
    if ext in (".dxf", ".dwg"):
        # What stands in the drawing as figures, and what it looks like; the parcel's corners are measured, not guessed from the picture.
        import io

        from core import dxf_read
        drawing = dxf_read.load(path)
        words = f"MATERIAL ({path.name}), a CAD drawing read by arithmetic, metres:\n{dxf_read.report(drawing, long=True)[:40000]}"
        if land := dxf_read.parcel(drawing):
            words += f"\nPARCEL CORNERS (m, y = north): {json.dumps(land)}"
        parts = [words]
        try:
            buf = io.BytesIO()
            dxf_read.picture(drawing).save(buf, "PNG")
            parts.append(types.Part.from_bytes(data=buf.getvalue(), mime_type="image/png"))
        except dxf_read.DxfError as exc:
            print(f"[Mimari] {exc}")
        return parts, path.name
    from core import geo_parcel
    if ext in geo_parcel.KINDS or ext == ".json":
        import io

        from core import arch_drawings
        lands = geo_parcel.read(path)
        words = f"MATERIAL ({path.name}), the parcel from the land registry's map, turned into metres:\n{geo_parcel.report(path)}"
        if land := geo_parcel.parcel(lands):
            one = next(x for x in lands if not x.line and 30 <= geo_parcel.area(x) <= 500_000)
            at = geo_parcel.metres(one.rings[0])[1]
            words += f"\nPARCEL CORNERS (m, y = north): {json.dumps(land)}" + (f"\nLOCATION: latitude {at[1]:.5f}, longitude {at[0]:.5f}" if geo_parcel.in_degrees(one.rings[0]) else "")
            buf = io.BytesIO()
            d = geo_parcel.drawing(one)
            b = d.bounds()
            arch_drawings.render(d, max(1.0, min(60.0, 1500 / max(b[2] - b[0], b[3] - b[1], 1.0)))).save(buf, "PNG")
            return [words, types.Part.from_bytes(data=buf.getvalue(), mime_type="image/png")], path.name
        return [words], path.name
    if ext in TEXT_EXT:
        from core import office_read
        return [f"MATERIAL ({path.name}):\n{office_read.text(path).strip()[:60000]}"], path.name
    raise ValueError(f"{path.name}: bu dosya türünü okuyamıyorum (resim, PDF, DXF, KML ya da GeoJSON, Word, Excel, sunu ya da metin gönder).")


def site_from_text(text: str) -> dict | None:
    """The parcel an assignment states in words (core/parcel.py); None when its sides are not written."""
    from core import parcel
    plan: dict = {}
    parcel.apply(plan, text)
    site = plan.get("site") or {}
    return site if site.get("boundary") else None


def _plan_reply(got) -> dict | None:
    """The model's answer as {"plan": …}; a model that sent the plan itself, or put it in a list, said the same."""
    if isinstance(got, list):
        got = next((x for x in got if isinstance(x, dict)), None)
    if isinstance(got, dict) and not isinstance(got.get("plan"), dict) and (got.get("rooms") or got.get("floor_rooms")):
        got = {"plan": got}
    return got if isinstance(got, dict) and isinstance(got.get("plan"), dict) else None


def plan_from_material(parts: list, note: str = "") -> dict:
    """The plan the material describes, measured and corrected; with what was read and assumed."""
    from core import gemini
    from plugins import _blender_brain as brain
    ask = READ_DOC + brain.PLAN_DOC + "\n" + brief_with_rules(note or "Bu malzemedeki binayı çiz.")
    raw = gemini.as_json([ask] + parts, tier=gemini.SMART, timeout_ms=180_000)
    got = _plan_reply(raw)
    if got is None:
        # one more try on the fast ladder (other models): a busy or quota-bound smart model is the usual cause
        raw = gemini.as_json([ask + "\nAnswer with the JSON object only."] + parts, tier=gemini.FAST,
                             timeout_ms=150_000)
        got = _plan_reply(raw)
    if got is None and raw is None:              # no model answered: a clearer photo would not help
        raise ValueError("Şu an hiçbir model cevap vermedi; malzeme okunmadı. Birazdan yeniden dener misin?")
    if got is None:
        raise ValueError("Krokiyi / ödevi okuyamadım; daha net bir fotoğraf ya da metin gönderir misin?")
    plan = got["plan"]
    if not plan.get("site"):                   # the model saw the parcel, said so, and left it out of the plan
        from core import parcel
        parcel.apply(plan, str(got.get("read") or ""))
    plan.setdefault("brief", note or str(got.get("read") or ""))
    # What is written of the parcel is used as it is written, whatever the model read; the user's own words come last.
    words = "\n".join(p for p in parts if isinstance(p, str))
    try:
        plan = brain._checked(f"{note}\n{got.get('read', '')}", plan, words=[words, note])
    except ValueError as exc:
        if any(not isinstance(p, str) for p in parts):         # a sketch or a photo: a plan made without looking at it would not be its building
            raise
        plan = _own_from_words(f"{words}\n{note}", exc)
    plan["read_from"] = {"read": str(got.get("read") or "")[:400],
                         "assumptions": [str(a)[:200] for a in (got.get("assumptions") or [])][:12],
                         "questions": [str(q)[:200] for q in (got.get("questions") or [])][:6]}
    return plan


def project_from_material(path: Path | None, note: str = "", camera: bool = False) -> tuple[Path, dict, dict]:
    parts, label = material_parts(path, camera)
    plan = plan_from_material(parts, note)
    folder, plan, files = new_project(note, plan)
    if path:                                              # the material itself, kept with the project
        ref = folder / "01_Referanslar" / Path(path).name
        if not ref.exists():
            shutil.copy2(path, ref)
    files["read_from"] = dict(plan.get("read_from") or {}, label=label)
    return folder, plan, files


# ── AutoCAD ─────────────────────────────────────────────────────────────────
def autocad_paths() -> dict:
    """{'acad': path, 'console': accoreconsole path} of the newest AutoCAD found."""
    found = {}
    try:
        from memory import config_manager as cm
        own = str((cm.get_plugin_config("architect") or {}).get("acad_path") or "").strip().strip('"')
    except Exception:
        own = ""
    if own and Path(own).is_file():
        found["acad"] = Path(own)
        if (Path(own).parent / "accoreconsole.exe").is_file():
            found["console"] = Path(own).parent / "accoreconsole.exe"
    if os.name != "nt":
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", "")):
        if not base:
            continue
        autodesk = Path(base) / "Autodesk"
        if not autodesk.is_dir():
            continue
        for d in sorted(autodesk.glob("AutoCAD*"), reverse=True):
            if (d / "acad.exe").is_file():
                found.setdefault("acad", d / "acad.exe")
                if (d / "accoreconsole.exe").is_file():
                    found.setdefault("console", d / "accoreconsole.exe")
    return found


def to_dwg(dxf: Path) -> Path | None:
    """With AutoCAD installed: the DXF saved as a DWG by AutoCAD's own console."""
    console = autocad_paths().get("console")
    if not console:
        return None
    dwg = dxf.with_suffix(".dwg")
    script = dxf.with_suffix(".scr")
    script.write_text(f'_.ZOOM _E\n_.SAVEAS 2018 "{dwg}"\n_.QUIT _Y\n', encoding="utf-8")
    try:
        subprocess.run([str(console), "/i", str(dxf), "/s", str(script)], capture_output=True, timeout=180,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        print(f"[Mimari] DWG'ye çevrilemedi: {exc}")
    finally:
        script.unlink(missing_ok=True)
    return dwg if dwg.is_file() else None


def open_in_autocad(path: Path) -> str:
    acad = autocad_paths().get("acad")
    if acad:
        subprocess.Popen([str(acad), str(path)])
        return f"AutoCAD'de açılıyor: {path.name}"
    try:
        if os.name == "nt":
            os.startfile(str(path))  # noqa: S606 — the user's own file, their default CAD program
            return f"AutoCAD bulunamadı; {path.name} varsayılan CAD programında açılıyor."
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(path)])
        return f"{path.name} varsayılan programda açılıyor."
    except Exception as exc:
        return f"AutoCAD bulunamadı ve dosya açılamadı ({exc}). Dosya: {path}"


ACAD_EXPERT = (
    "You are a senior architect and AutoCAD expert teaching a practising architect in Turkish. Answer with the exact "
    "AutoCAD commands (English command names with the underscore prefix, e.g. _HATCH), the order of clicks/options, "
    "layer and annotation-scale advice, and common mistakes. Keep it practical and short. Question: ")


# ── Blender ─────────────────────────────────────────────────────────────────
def blender_scene(project: Path | None) -> Path | None:
    """The Blender scene this project already has."""
    try:
        path = Path(json.loads((project / "blender.json").read_text(encoding="utf-8"))["scene"])
        return path if path.is_file() and (path.parent / "plan.json").is_file() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def take_plan(folder: Path, plan: dict, words: str) -> dict:
    """The plan as it was changed in Blender, drawn as the project's next version."""
    from core import undo
    snap = undo.Snapshot([folder / f for f in STATE_FILES])
    try:
        old = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        plan = {**plan, **{k: old[k] for k in ("module", "window_rule", "furnish", "axes", "columns", "permit") if k in old}, "history": (list(old.get("history") or []) + [words])[-30:]}
        files = draw(plan, folder, _architect_name())
    except Exception:
        snap.restore()
        raise
    snap.commit(f"mimari değişiklik: {words}")
    return files


def build_in_blender(plan: dict, player=None, project: Path | None = None, words: str = "") -> str:
    """The project in 3D: once as a new scene, afterwards always as a change to that same scene."""
    from plugins import _blender_same as same, blender_studio as bs
    import tempfile
    binary = bs.executable()
    bs.ROOT.mkdir(parents=True, exist_ok=True)
    standing = blender_scene(project)
    if standing is not None:
        work = Path(tempfile.mkdtemp(prefix="yeni-", dir=bs.ROOT))
        try:
            bs.building_project(binary, work, str(plan.get("brief") or plan.get("name") or "bina"), plan=plan, player=player)
            said = same.put(binary, standing, work, words or "mimari projedeki son hali")
        finally:
            shutil.rmtree(work, ignore_errors=True)
        _show_3d(binary, standing, plan, player)
        return f"{standing}. {said}"
    folder = Path(tempfile.mkdtemp(prefix="proje-", dir=bs.ROOT))
    bs.building_project(binary, folder, str(plan.get("brief") or plan.get("name") or "bina"), plan=plan, player=player)
    pointer = folder / "latest.tmp"
    pointer.write_text(folder.name, encoding="utf8")
    pointer.replace(bs.ROOT / "latest.txt")
    if project is not None:
        put_text(project / "blender.json", json.dumps({"scene": str(folder / "scene.blend")}, ensure_ascii=False))
        put_text(folder / "mimari.json", json.dumps({"project": str(project)}, ensure_ascii=False))
    if not bs._watch(binary, folder / "scene.blend", player):              # built before their eyes; without an open window, as a picture
        _show_3d(binary, folder / "scene.blend", plan, player)
    return str(folder / "scene.blend")


def _show_3d(binary, scene: Path, plan, player):
    from plugins import blender_studio as bs
    if player is None or not hasattr(player, "show_image"):
        return
    try:
        png, _ = bs.views_sheet(binary, scene, scene.parent)
        if png:
            player.show_image(str(scene.parent / "views.png"), f"3B: {plan.get('name', 'Bina')}")
    except Exception as exc:
        print(f"[Mimari] 3B önizleme alınamadı: {exc}")


def _same_in_blender(folder: Path, plan: dict, words: str, player=None) -> str:
    """The change just drawn, put into the project's Blender scene too; "" when it has none."""
    if blender_scene(folder) is None:
        return ""
    try:
        build_in_blender(plan, player, folder, words)
        return "\nBlender'daki modelin de aynı sahnede güncellendi."
    except Exception as exc:
        return f"\nBlender'daki model güncellenemedi: {_short_error(exc)}"


def latest_blender_plan() -> dict | None:
    from plugins import blender_studio as bs
    try:
        name = (bs.ROOT / "latest.txt").read_text(encoding="utf8").strip()
        return json.loads((bs.ROOT / name / "plan.json").read_text(encoding="utf8"))
    except Exception:
        return None


# ── options, details, presentation, pictures, cost ──────────────────────────
OPTIONS = "_secenekler"                                       # beside the projects; no plan.json at its top, so it is not one


def make_options(request: str, player=None, n: int = 3) -> str:
    """Different schemes for one brief, side by side on the screen; `pick` makes one of them a project."""
    from core import arch_present, corrections, statefile
    from plugins import _arch_modern as modern
    own = " ".join(dict.fromkeys(rules() + corrections.rules("architect")))
    found = modern.options(request, n)
    if not found:
        return "Bu istekle tutan bir seçenek kuramadım; ölçüyü ya da oda sayısını değiştirip yeniden söyler misin?"
    for o in found:                                            # the office's walls, slab and storey, as in every project
        o["plan"] = office_defaults(o["plan"], request)
    folder = ROOT / OPTIONS
    folder.mkdir(parents=True, exist_ok=True)
    if not statefile.write(folder / "son.json", {"request": request, "options": found}):
        raise OSError(f"seçenekler kaydedilemedi: {folder}")
    png = arch_present.options_sheet(found, folder / f"secenekler_{time.strftime('%Y%m%d-%H%M%S')}.png", request)
    if player is not None and hasattr(player, "show_image"):
        player.show_image(str(png), "TASARIM SEÇENEKLERİ")
    lines = [f"{len(found)} seçenek hazır: " + "; ".join(f"{i}) {o['title']}" for i, o in enumerate(found, 1)) + ". Hangisini istediğini söyle, bütün çizimlerini çıkarayım."]
    for i, o in enumerate(found, 1):
        q = arch_present.figures(o["plan"])
        miss = modern.unmet(request, o["plan"])
        lines.append(f"{i}) {o['title']}: {q['gross']:.0f} m² toplam, {q['floors']} kat, {q['beds']} yatak odası. {o['why']}" + (f" Uyuşmayan: {'; '.join(miss)}." if miss else ""))
    if own:
        lines.append("Öğrettiğin kurallar seçeneklere tek tek uygulanmadı, seçtiğinde söylersen uygularım.")
    lines.append(f"Resim: {png}")
    return "\n".join(lines)


def _which_number(text: str) -> int | None:
    from core.turkish import fold
    t = fold(text)
    for i, rx in enumerate((r"\b(?:1|bir|birinci\w*|ilk\w*)\b", r"\b(?:2|iki|ikinci\w*)\b", r"\b(?:3|uc|ucuncu\w*)\b", r"\b(?:4|dort|dorduncu\w*)\b"), 1):
        if re.search(rx, t):
            return i
    return None


def pick_option(words: str, player=None) -> str:
    path = ROOT / OPTIONS / "son.json"
    if not path.is_file():
        return "Önce seçenek hazırlamam gerek: 'bana üç alternatif sun' de."
    kept = json.loads(path.read_text(encoding="utf-8"))
    found = kept["options"]
    from core.turkish import fold
    t = fold(words)
    n = len(found) if re.search(r"\bson(?:uncu)?\w*\b", t) else _which_number(words)
    if n is None:
        by_name = [i for i, o in enumerate(found, 1) if any(len(w) > 3 and w in t for w in fold(o["title"]).replace(",", " ").split())]
        n = by_name[0] if len(by_name) == 1 else None
    if n is None or not 1 <= n <= len(found):
        return "Hangisi olsun? " + "; ".join(f"{i}) {o['title']}" for i, o in enumerate(found, 1)) + "."
    plan = dict(found[n - 1]["plan"], module=0.05)
    folder, plan, files = new_project("", plan)
    _remember(folder, f"{kept['request']} — {n}. seçenek: {found[n - 1]['title']}", plan, "tarif")
    _show(player, files, "plan")
    return f"{n}. seçenek proje oldu: {found[n - 1]['title']}.\n" + _summary(folder, plan, files)


def _fresh(path: Path) -> Path:
    n, out = 2, path
    while out.exists():
        out = path.with_name(f"{path.stem}-{n}{path.suffix}")
        n += 1
    return out


def _base(folder: Path, plan: dict) -> str:
    return _files_of(folder).get("base") or _file_slug(plan.get("name") or folder.name)


def draw_details(plan: dict, folder: Path, which: str = "", player=None) -> str:
    """The 1/20 sheets as DXF, PDF and pictures beside the project's own."""
    from core import arch_details, office_sheets as sheet
    from core.turkish import fold
    drawings = arch_details.details(plan)
    said = fold(which)
    kinds = [k for rx, k in ((r"sistem|duvar|temel|cati|parapet", "SİSTEM"), (r"merdiven|basamak", "MERDİVEN"), (r"banyo|islak|\bwc\b|tuvalet|dus", "ıslak"), (r"asansor|kuyu", "ASANSÖR")) if re.search(rx, said)]
    if kinds:
        chosen = [d for d in drawings if any((k == "ıslak" and not d.title.startswith(("SİSTEM", "MERDİVEN", "ASANSÖR"))) or d.title.startswith(k) for k in kinds)]
        if not chosen:
            return f"Bu projede istediğin detayın konusu yok. Çizebildiklerim: {', '.join(d.title for d in drawings)}."
        drawings = chosen
    base = _base(folder, plan)
    for name in ("03_AutoCAD", "07_Sunum"):
        (folder / name).mkdir(exist_ok=True)
    pages = sheet.sheets(plan, drawings, {"architect": _architect_name()})
    dxf = sheet.write_dxf(pages, _fresh(folder / "03_AutoCAD" / f"{base}_detaylar.dxf"))
    pdf = sheet.write_pdf(pages, _fresh(folder / "07_Sunum" / f"{base}_detaylar.pdf"))
    pngs = [(d.title, sheet.write_png(d, _fresh(folder / "07_Sunum" / f"{base}_detay-{_file_slug(d.title)}.png"), 400)) for d in drawings]
    if player is not None and hasattr(player, "show_image"):
        player.show_image(str(pngs[0][1] if len(pngs) == 1 else _together([p for _t, p in pngs[:4]])), "1/20 DETAYLAR")
    return (f"1/20 detaylar çizildi: {', '.join(d.title for d in drawings)}.\nKatmanlar ofis standardından; ısı ve su yalıtımı benim önerim, U değeri hesabı ve ürün seçimiyle sen kesinleştirirsin.\n"
            f"AutoCAD: {dxf.name}, PDF: {pdf.name}.\nKlasör: {folder}")


VIEWS = (("on", "Ön cephe", {"view": "eye", "yaw": -30, "time": "day"}, r"\bon\b|cephe|disari|dis "), ("bahce", "Bahçe tarafı", {"view": "eye", "yaw": 150, "sun": 150, "time": "day"}, r"bahce|arka"),
         ("kus-bakisi", "Kuş bakışı", {"view": "aerial", "yaw": -35, "pitch": 32, "time": "morning"}, r"kus|ust|havadan"), ("aksam", "Akşam", {"view": "eye", "yaw": 28, "sun": 40, "time": "dusk", "interior_lights": True}, r"aksam|gece|gun bat"),
         ("salon", "Salon", {"view": "interior", "room": "Salon", "time": "day"}, r"salon|ic mekan|iceri"), ("mutfak", "Mutfak", {"view": "interior", "room": "Mutfak", "time": "day"}, r"mutfak|ic mekan|iceri"),
         ("yatak", "Yatak odası", {"view": "interior", "room": "", "time": "morning"}, r"yatak|ic mekan"),
         ("bodrum", "Bodrum", {"view": "interior", "room": "", "time": "day", "interior_lights": True}, r"bodrum"))


def draw_views(plan: dict, folder: Path, words: str = "", player=None) -> str:
    """The perspectives asked for (every one when none is named), drawn anew at a larger size: PNG, PDF and a DXF of their lines."""
    from core import arch_perspective as ap, office_sheets as sheet
    want = ap.from_words(plan, words)
    if not want:
        return f"Bu projede öyle bir 3B görünüş yok. Çizebildiklerim: {', '.join(ap.views(plan))}."
    (folder / "07_Sunum").mkdir(exist_ok=True)
    (folder / "03_AutoCAD").mkdir(exist_ok=True)
    base = _base(folder, plan)
    ds = ap.drawings(plan, want, 2600)
    pngs = [(d.title, sheet.write_png(d, _fresh(folder / "07_Sunum" / f"{base}_{_file_slug(d.title)}.png"), 150)) for d in ds]
    pages = sheet.sheets(plan, ds, {"architect": _architect_name()})
    name = _file_slug(want[0]) if len(want) == 1 else "perspektifler"
    pdf = sheet.write_pdf(pages, _fresh(folder / "07_Sunum" / f"{base}_{name}.pdf"))
    dxf = sheet.write_dxf(pages, _fresh(folder / "03_AutoCAD" / f"{base}_{name}.dxf"))
    if player is not None and hasattr(player, "show_image"):
        first = pngs[:4]
        player.show_image(str(first[0][1] if len(first) == 1 else _together([p for _t, p in first])), " · ".join(t for t, _p in first))
    return (f"{len(ds)} 3B çizim hazır: {', '.join(t for t, _p in pngs)}. Çizgileri AutoCAD'de düzenlenebilir: {dxf.name}; pafta: {pdf.name}. Aynı bakışlar 3B DXF'te kayıtlı görünüş, "
            f"SketchUp dosyasında sahne olarak da var.\nKlasör: {folder / '07_Sunum'}")


def views_for(plan: dict, words: str = "") -> list:
    """[(file name, title, render settings)]: the pictures asked for by name, else the whole set."""
    from core.turkish import fold
    from plugins._arch_layout import Building
    b = Building(plan)
    said = fold(words)
    chosen = [v for v in VIEWS if re.search(v[3], said)] or list(VIEWS)
    # the garden side as the plan has it: where the house opens
    own = plan.get("render") or {}
    out = []
    for slug, name, spec, _rx in chosen:
        spec = dict(spec)
        if slug == "bahce" and own.get("yaw") is not None and abs(float(own["yaw"])) > 90:
            spec.update({k: own[k] for k in ("view", "yaw", "pitch", "sun") if k in own})
        if spec["view"] == "interior":
            rx = {"salon": LIVING, "mutfak": re.compile(r"mutfak|kitchen", re.I), "yatak": re.compile(r"yatak(?!.*banyo)|bedroom", re.I), "bodrum": re.compile(r"sinema|hobi|oyun|spor|müzik|misafir|çalışma", re.I)}[slug]
            room = next(((f.level, str(r.get("name"))) for f in (b.levels if slug != "bodrum" else b.cellar.levels if b.cellar else []) for r in f.rooms if rx.search(str(r.get("name")))), None)
            if room is None:
                continue
            spec.update(floor=room[0] if slug != "bodrum" else -1, room=room[1])
            name = room[1]
        out.append((slug, name, spec))
    return out


def render_set(plan: dict, folder: Path, words: str = "", player=None) -> str:
    """The building pictured in Blender from each side the architect needs; every picture is kept in 06_Render."""
    from plugins import blender_studio as bs
    try:
        binary = bs.executable()
    except ValueError as exc:
        return f"Render alamadım: {exc}"
    (folder / "06_Render").mkdir(exist_ok=True)
    base, made, failed = _base(folder, plan), [], []
    views = views_for(plan, words)
    for i, (slug, name, spec) in enumerate(views, 1):
        _log(player, f"🟧 Render {i}/{len(views)}: {name}")
        try:
            bs.ROOT.mkdir(parents=True, exist_ok=True)
            work = Path(tempfile.mkdtemp(prefix="render-", dir=bs.ROOT))
            try:
                bs.building_project(binary, work, str(plan.get("brief") or plan.get("name") or "bina"), plan=dict(plan, render=spec))
                bs.invoke(binary, work / "scene.blend", work, "render")
                shot = work / "render.png"
                if not shot.is_file() or not shot.stat().st_size:
                    raise ValueError("resim dosyası oluşmadı")
                out = _fresh(folder / "06_Render" / f"{base}_{slug}.png")
                shutil.copy2(shot, out)
            finally:
                shutil.rmtree(work, ignore_errors=True)
            made.append((name, out))
            if player is not None and hasattr(player, "show_image"):
                player.show_image(str(out), f"RENDER · {name}")
        except Exception as exc:
            from core.jobs import Cancelled
            if isinstance(exc, Cancelled):
                failed.append(f"{name}: durduruldu")
                break
            failed.append(f"{name}: {_short_error(exc)}")
    if not made:
        raise ValueError("hiçbir render alınamadı: " + "; ".join(failed[:3]))
    return (f"{len(made)} render hazır: {', '.join(n for n, _p in made)}." + (f" Olmayanlar: {'; '.join(failed)}." if failed else "") +
            f"\nKlasör: {folder / '06_Render'}\n'Sunum paftası hazırla' dersen bunları A1 paftaya yerleştiririm.")


def draw_board(plan: dict, folder: Path, player=None) -> str:
    """The A1 presentation sheet, with the renders of this version when there are any."""
    from core import arch_present
    (folder / "07_Sunum").mkdir(exist_ok=True)
    base = _base(folder, plan)
    shots = [p for slug, *_ in VIEWS for p in sorted((folder / "06_Render").glob(f"{base}_{slug}*.png"))[-1:]] if (folder / "06_Render").is_dir() else []
    png, pdf = arch_present.board(plan, _fresh(folder / "07_Sunum" / f"{base}_sunum-paftasi.png"), shots, _architect_name())
    if player is not None and hasattr(player, "show_image"):
        player.show_image(str(png), "SUNUM PAFTASI")
    return (f"A1 sunum paftası hazır: {pdf.name}. " + (f"İçinde {min(4, len(shots))} render var." if shots else "Bu sürümün render'ı yok, yerine renkli ön görünüş koydum; 'renderları al' dersen paftayı onlarla yenilerim.")
            + f"\nKlasör: {folder / '07_Sunum'}")


def cost(plan: dict, words: str = "") -> str:
    """Area × the unit price the user says. No price is ever supplied from memory: they change every year."""
    from core import arch_present
    from plugins import _arch_campus as campus
    q = campus.figures(plan) if campus.is_campus(plan) else arch_present.figures(plan)
    t = words.lower().replace("\u0307", "")
    m = re.search(r"(\d{1,3}(?:[.\s]\d{3})+|\d+(?:,\d+)?)\s*(bin|milyon)?", re.sub(r"\d+\s*(?:m2|m²|metrekare)\b", " ", t))
    if not m:
        return f"Toplam inşaat alanı {q['gross']:.1f} m². Metrekare birim maliyetini söyle (güncel Bakanlık tebliği ya da kendi piyasa fiyatın), çarpıp söyleyeyim; fiyatı kendim uydurmam."
    unit = float(m[1].replace(".", "").replace(" ", "").replace(",", ".")) * {"bin": 1e3, "milyon": 1e6}.get(m[2] or "", 1)
    if unit < 100:
        return f"{unit:g} TL/m² çok düşük görünüyor; birim maliyeti tam söyler misin (örneğin 'metrekaresi 30 bin lira')?"
    tr = lambda v: f"{v:,.0f}".replace(",", ".")                                # noqa: E731
    return f"Yaklaşık maliyet: {q['gross']:.1f} m² × {tr(unit)} TL = {tr(q['gross'] * unit)} TL. Birim fiyat senin söylediğin; arsa, proje, harç ve KDV içinde değil."


# ── the tool ────────────────────────────────────────────────────────────────
def _log(player, text):
    if player is not None and hasattr(player, "write_log"):
        try:
            player.write_log(text)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _say(player, text):
    say = getattr(player, "request_say", None)
    if callable(say):
        try:
            say(text)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _short_error(exc) -> str:
    """The line that says what went wrong — never a whole traceback or the plan JSON read aloud."""
    lines = [ln.strip() for ln in str(exc).splitlines() if ln.strip()]
    errs = [ln for ln in lines if re.match(r"^[A-Za-z_.]*(Error|Exception)\b", ln)]
    line = errs[-1] if errs else (lines[0] if lines else type(exc).__name__)
    return line[:220]


def _background(player, title, work):
    """Long work off the voice thread; the result is shown and spoken when it is done."""
    global _status
    if not _busy.acquire(blocking=False):
        return "Bir önceki mimari işi hâlâ çiziyorum; bitince bunu da yaparım."

    def run():
        global _status
        try:
            text = work()
            _status = text.split("\n", 1)[0]
            if player is not None and hasattr(player, "show_content"):
                player.show_content(title, text)
            _say(player, f"[ARCHITECT_DONE] {text[:1200]} | Mimara bir-iki Türkçe cümleyle ne çizildiğini söyle. "
                         "'İSTEĞİNLE UYUŞMAYAN VAR' yazıyorsa bitti deme, neyin olmadığını söyle. Mimari eleştiriden en "
                         "önemli bir notu uyarı olarak ekle, kararı ona bırak; dosya yollarını okuma.")
        except Exception as exc:
            _status = f"{title} yapılamadı: {_short_error(exc)}"
            _log(player, f"SYS: {_status}")
            _say(player, f"[ARCHITECT_FAILED] {_status[:300]} | Bunu bir cümleyle dürüstçe söyle.")
        finally:
            _busy.release()
    threading.Thread(target=run, daemon=True, name="architect").start()
    return f"[STARTED] {title} başladı; bitince ekranda göstereceğim."


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _status
    try:
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        request = str(p.get("request") or "").strip()
        which = str(p.get("which") or "plan").strip().lower()

        if action == "teach":
            return teach(request)
        if action == "rules":
            own = rules()
            from core import office_style
            return office_style.rules_text() + ("\nSonradan öğrettiklerin:\n- " + "\n- ".join(own) if own else "")
        if action == "status":
            return _status
        if action == "list":
            found = projects()
            return ("Mimari projeler: " + ", ".join(p_.name for p_ in found[-10:])) if found else "Henüz mimari proje yok."
        if action in ("env", "analyze", "analiz", "ortam"):
            from core import arch_env

            def work():
                text = arch_env.report(arch_env.scan())
                ROOT.mkdir(parents=True, exist_ok=True)
                (ROOT / f"ortam-analizi_{time.strftime('%Y%m%d-%H%M')}.txt").write_text(text, encoding="utf-8")
                return text
            return _background(player, "Mimari çalışma ortamı analizi", work)
        if action == "acad":
            if not request:
                return "AutoCAD'de neyi soruyorsun?"
            from core import gemini
            return gemini.text(ACAD_EXPERT + request, tier=gemini.SMART) or "Şu an yanıt alınamadı."

        if action == "sample":
            folder, plan, files = new_project("", dict(SAMPLE))
            _show(player, files, which)
            _status = f"Örnek proje çizildi: {folder.name}"
            return _summary(folder, plan, files)

        if action in ("sketch", "kroki", "brief", "odev", "ödev", "from_file", "read"):
            camera = "kamera" in (request + which).lower() or str(p.get("source", "")).lower() in ("camera", "kamera")
            src = str(p.get("path") or "").strip().strip('"')
            if not src and not camera and player is not None and callable(getattr(player, "current_file", None)):
                src = player.current_file() or ""
            if not src and not camera:
                return ("Krokiyi ya da ödevi göremiyorum. Dosyayı sohbet panelindeki 'DOSYA SÜRÜKLE' alanına bırak "
                        "(fotoğraf, tarama, PDF, Word) ya da 'kameradan oku' de, kağıdı kameraya tut.")
            if src and Path(src).is_dir():
                return "Bir klasör seçili; krokinin ya da ödevin kendisini (tek dosya) bırak."

            def work():
                folder, plan, files = project_from_material(Path(src) if src else None, request, camera)
                _show(player, files, "plan")
                rf = files.get("read_from") or {}
                head = [f"Okunan: {rf.get('label', '')} — {rf.get('read', '')}"]
                if rf.get("assumptions"):
                    head.append("Varsayımlarım (düzeltmek için söyle):\n- " + "\n- ".join(rf["assumptions"]))
                if rf.get("questions"):
                    head.append("Okuyamadıklarım:\n- " + "\n- ".join(rf["questions"]))
                return "\n".join(head) + "\n" + _summary(folder, plan, files)
            return _background(player, "Krokiden / ödevden proje", work)

        if action in ("options", "alternatives", "secenek", "seçenek"):
            if not request:
                return "Ne için seçenek hazırlayayım? Kat sayısı, oda sayısı, alan ve istediklerini söyle."
            return _background(player, "Tasarım seçenekleri", lambda: make_options(request, player))
        if action in ("pick", "sec", "seç"):
            return _background(player, "Seçilen tasarım", lambda: pick_option(f"{request} {which}", player))

        if action == "design":
            if not request:
                return "Nasıl bir bina çizeyim? Kat sayısı, oda programı, ölçüler, çatı… ne istiyorsan söyle."

            def work():
                folder, plan, files = new_project(request)
                _show(player, files, which)
                return _summary(folder, plan, files)
            return _background(player, "Mimari proje", work)

        folder = project_dir(str(p.get("project") or ""))
        if action == "from_blender":
            plan = latest_blender_plan()
            if not plan:
                return "Blender'da çizimini çıkarabileceğim bir bina yok; önce Blender'da bina yaptır ya da design kullan."
            folder, plan, files = new_project("", plan)
            _show(player, files, which)
            return _summary(folder, plan, files)
        if folder is None and p.get("project") and projects():
            return f"'{p['project']}' adında bir proje bulamadım; başkasına dokunmadım. Olanlar: {', '.join(x.name for x in reversed(projects()[-8:]))}."
        if folder is None:
            return "Henüz bir mimari proje yok. Önce 'design' ile bir bina tarif et ya da 'sample' ile örnek çizdir."
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))

        if action == "edit":
            if not request:
                return "Projede neyi değiştireyim?"

            def work():
                out, new, files = edit_project(folder, request)
                _show(player, files, which)
                return f"Değişiklik: {request}\n" + _summary(out, new, files) + _same_in_blender(out, new, request, player)
            return _background(player, "Proje değişikliği", work)
        if action == "show":
            files = _files_of(folder)
            if not files["pngs"]:
                files = draw(plan, folder, _architect_name())
            from core.turkish import fold
            if re.match(r"(?:hepsi|all|tumu|butun|pafta|cizim seti|pdf)", fold(which)):
                if files["pdf"].is_file():
                    return _open_file(files["pdf"])
            titles = [t for t, _p in files["pngs"]]
            if not sheets_for(which, titles):
                return f"Bu projede '{which}' paftası yok. Olanlar: {', '.join(titles)}."
            shown, meant = _show(player, files, which), sheets_for(which, titles)
            return f"Ekranda: {', '.join(shown)}." + (f" Öbürleri: {', '.join(t for t in meant if t not in shown)}." if len(meant) > len(shown) else "") + f" Klasör: {folder}"
        if action in ("perspective", "perspektif", "3d", "3b"):
            return _background(player, "Perspektif çizimi", lambda: draw_views(plan, folder, f"{which if which != 'plan' else ''} {request}", player))
        if action == "areas":
            return areas_text(plan)
        if action == "schedule":
            from core import arch_schedule as sc
            counted = sc.read(plan)
            path = sc.write_xlsx(counted, folder, int(plan.get("version") or 1))
            text = sc.told(counted)
            from plugins import _arch_campus as campus
            if campus.is_campus(plan):
                text += f"\nBu sayılar tek blok içindir; sitede {len(campus.placed(plan))} blok var" + (" ve bir kısmının planı ayrı." if plan["campus"].get("types") else ", toplam için çarp.")
            if player is not None and callable(getattr(player, "show_content", None)):
                player.show_content("ÇİZELGELER", text)
            return text + f"\nExcel: {path}"
        if action in ("details", "detail", "detay"):
            return _background(player, "1/20 detaylar", lambda: draw_details(plan, folder, f"{which} {request}", player))
        if action in ("board", "sunum"):
            return _background(player, "Sunum paftası", lambda: draw_board(plan, folder, player))
        if action in ("renders", "render"):
            return _background(player, "Render seti", lambda: render_set(plan, folder, f"{which} {request}", player))
        if action in ("cost", "maliyet"):
            return cost(plan, f"{request} {which}")
        if action == "check":
            notes = critique(plan, folder)
            return ("Teknik kontrol:\n- " + "\n- ".join(notes)) if notes else "Teknik kontrolde sorun görülmedi."
        if action in ("accept", "bilerek"):
            words = [w[:5] for w in re.findall(r"\w+", request.casefold()) if len(w) > 2]
            open_notes = critique(plan, folder)
            hit = [n for n in open_notes if words and any(w in n.casefold() for w in words)]
            if not hit:
                return "Hangi notu bilerek kabul ediyorsun? Açık notlar:\n- " + "\n- ".join(open_notes) if open_notes \
                    else "Açık bir kontrol notu yok."
            from core import project_memory as pm
            pm.accept(folder, [_note_key(n) for n in hit])
            pm.decide(folder, f"Bilerek kabul edildi: {request}", kind="karar")
            return f"Tamam, bu projede artık söylemem ({len(hit)} not): " + "; ".join(hit)
        if action == "open":
            return open_in(str(p.get("app") or which or ""), folder)
        if action == "final":
            copied = finalize(folder)
            return (f"Sürüm {_files_of(folder).get('version', 1)} 08_Final klasörüne kopyalandı ({len(copied)} dosya); "
                    "proje dosyalarının hiçbiri taşınmadı ya da silinmedi.") if copied else "Kopyalanacak dosya bulunamadı."
        if action == "versions":
            vs = versions(folder)
            hist = plan.get("history") or []
            return (f"{folder.name}: {len(vs)} sürüm (v{', v'.join(str(v) for v in vs)}); şu anki v{plan.get('version', vs[-1] if vs else 1)}."
                    + (f" Son değişiklikler: {'; '.join(hist[-5:])}." if hist else "")) if vs else "Bu projede sürüm kaydı yok."
        if action == "autocad":
            files = _files_of(folder)
            target = files["dxf3d"] if "3" in which else files["dxf"]
            if not target.is_file():
                files = draw(plan, folder, _architect_name())
                target = files["dxf3d"] if "3" in which else files["dxf"]
            dwg = to_dwg(target)
            return open_in_autocad(dwg or target) + (f" (DWG: {dwg.name})" if dwg else "")
        if action == "blender":
            return _background(player, "Blender'da 3B bina", lambda: f"Bina Blender'da 3B kuruldu: {build_in_blender(plan, player, folder)}")
        return f"Bilinmeyen işlem: {action}"
    except Exception as exc:                                   # a plugin never raises
        return f"Mimari stüdyo hata verdi: {type(exc).__name__}: {exc}"


def _open_file(path: Path) -> str:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # noqa: S606
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        return f"Pafta seti açılıyor: {path.name}"
    except Exception as exc:
        return f"Pafta seti açılamadı ({exc}): {path}"
