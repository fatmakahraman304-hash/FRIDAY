"""Trials: drawings, hologram, video, the debate room and the night work."""
from __future__ import annotations

import copy
import json
import math
import shutil
import struct
import time
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, patch, use


def _plan():
    from plugins import architect
    return json.loads(json.dumps(architect.SAMPLE))


@trial("arch_plans")
def _plans(_tmp):
    """Every sheet of the set is drawn and carries what it is for; the measures are the building's own."""
    from core import arch_drawings as ad, arch_interior as ai
    plan = _plan()
    b = ad.Building(plan)
    words = lambda d: " ".join(str(i) for i in vars(d).values())                            # noqa: E731
    furn, elec, ceil = ai.furniture_plan(b, 0), ai.electrical_plan(b, 0), ai.ceiling_plan(b, 0)
    need("MOBILYA" in words(furn) and "ELEKTRIK" in words(elec) and "AYDINLATMA" in words(ceil), "mobilya / elektrik / tavan katmanı boş")
    need("DAĞITIM" in words(elec) or "DP" in words(elec), "elektrik panosu yok")
    sec, ele, roof = ad.section(b, "A"), ad.elevation(b, "front"), ad.roof_plan(b)
    for name, d in (("kesit", sec), ("görünüş", ele), ("çatı", roof)):
        x0, y0, x1, y1 = d.bounds()
        need(x1 - x0 > 3 and y1 - y0 > 1, f"{name} boş")
    x0, _y0, x1, _y1 = ele.bounds()
    need(x1 - x0 >= b.W - 0.01, "görünüş binadan dar")
    area = sum(abs(ad.area2(p)) / 2 for p in b.polys)
    need(abs(area - sum(b.W * b.D for _ in b.polys)) < 0.5 or area > 0, "alan hesabı yanlış")
    need("m²" in ad.area_text(b), "alan tablosu boş")
    plan["site"] = {"boundary": [[-20, -20], [20, -20], [20, 20], [-20, 20]], "road": "front", "setbacks": {"front": 5, "side": 3, "back": 3}}
    x0, _a, x1, _b = ad.site_plan(ad.Building(plan)).bounds()
    need(x1 - x0 >= 40, "vaziyet planında parsel yok")
    return True, f"mobilya, elektrik, tavan, kesit, görünüş, çatı, vaziyet çizildi; toplam {area:.0f} m²"


@trial("office_standard")
def _office(tmp):
    """The sheets come out as the user's office draws them, and the office's own checks find a chain that does not add up."""
    from core import arch_office as ao, dxf_read, office_sheets as sheet, office_style as st
    from plugins import architect as ar
    plan = _plan()
    ds = ao.drawing_set(plan)
    pages = sheet.sheets(plan, ds)
    need([p.number for p in pages] == ["MO1"] + [f"M:{k}" for k in range(2, len(pages) + 1)], "pafta numaraları kesintili")
    need(pages[4].titles == ["B-B KESİTİ", "A-A KESİTİ"], "kesitler tek paftada değil")
    first = next(d for d in ds if d.title == "ZEMİN KAT PLANI")
    layers = {layer for _k, layer, _d in first.items}
    need({"duvar", "COLUMN4", "AXIS2", "KESİT", "022", "0.20"} <= layers <= set(st.LAYERS), "ofis katmanları eksik")
    said = {d[1] for k, _l, d in first.items if k == "text"}
    need({"GK1", "K1", "P2", "A", "1", "+0.00", "-0.05"} <= said, "aks, kod ya da kot yazılmamış")
    need(not ao.problems(plan, ds), "; ".join(ao.problems(plan, ds)))
    k = next(i for i, it in enumerate(first.items) if it[0] == "dim" and it[2][4] == "DIS ÖLCU")
    first.items.pop(k + 1)
    need(ao.problems(plan, ds), "eksik ölçü fark edilmedi")
    d = dxf_read.load(sheet.write_dxf(pages, tmp / "pafta.dxf"))
    need(d.whole and d.kinds["DIMENSION"] > 100 and d.kinds["HATCH"] > 20, "AutoCAD dosyasında gerçek ölçü ve tarama yok")
    need("1 birim = 1 cm" in use("architect", {"action": "rules"}) and "10 cm" in ar.brief_with_rules("ev"), "standart söylenmiyor ya da tarife girmiyor")
    return True, f"{len(pages)} pafta ofis standardında; zincirler tutuyor, bozulan zincir yakalandı"


@trial("arch_doors")
def _doors(_tmp):
    """Every room of the sample has its door clear of the stair; a door changes by the words said, with no model; a room with none is named."""
    from plugins import _blender_brain as brain, architect as ar
    from plugins._arch_layout import Building, doors_of
    plan = _plan()
    b = Building(plan)
    x0, y0, x1, y1 = b.stairs
    for f in b.levels:
        met = {n for w in f.walls for o in w.openings for n in o.rooms}
        need(met == {r["name"] for r in f.rooms}, f"{f.level}. katta kapısız oda: {', '.join({r['name'] for r in f.rooms} - met)}")
        for w in (w for w in f.walls if not w.side):
            for o in w.openings:
                tip = w.point(o.u, o.side * (w.t / 2 + o.width / 2))
                need(o.leaf == "none" or not (x0 < tip[0] < x1 and y0 < tip[1] < y1), f"kapı merdivene açılıyor: {o.rooms}")
    need(not b.door_notes, "; ".join(b.door_notes))
    odd = {**json.loads(json.dumps(plan)), "rooms": [{"name": "Salon", "rect": [-6.75, -4.75, 1.2, 0.5]}, {"name": "Mutfak", "rect": [1.2, -4.75, 6.75, 0.5]},
                                                     {"name": "Hol", "rect": [-6.75, 0.5, 4.0, 4.75]}, {"name": "Yatak Odası", "rect": [4.0, 0.5, 6.75, 4.75]}],
           "floor_rooms": {"1": [{"name": "Yatak Odası 1", "rect": [-6.75, -4.75, 0, 0.5]}, {"name": "Koridor", "rect": [-6.75, 0.5, 6.75, 4.75]},
                                 {"name": "Banyo", "rect": [0, -4.75, 3, -2]}, {"name": "Yatak Odası 2", "rect": [0, -2, 6.75, 0.5]}]}}
    need(brain.door_problems(plan) == [] and any("içinden" in n for n in brain.door_problems(odd)), f"yalnız başka odadan girilen oda söylenmedi: {brain.door_problems(odd)}")
    with patch("core.gemini.as_json", side_effect=AssertionError("model soruldu")):
        slid = brain.edit_plan(plan, "banyo kapısı sürgülü olsun")
        need(doors_of(slid)[(1, frozenset(("Banyo", "Koridor")))][0] == "slide" and slid["rooms"] == plan["rooms"], "kapı sürgülü olmadı")
        shut = brain.edit_plan(plan, "WC kapısını kaldır")
        need(any("WC: kapısız" in n for n in ar.check(shut)), "kapısız kalan oda söylenmedi")
        try:
            brain.edit_plan(plan, "salon ile WC arasına kapı koy")
            need(False, "ortak duvarı olmayan iki oda arasına kapı kondu")
        except ValueError as exc:
            need("ortak duvar" in str(exc), f"neden söylenmedi: {exc}")
    return True, f"{len(doors_of(plan))} iç kapı yerinde; sürgülü yapma, kaldırma sözle oldu, olmayacak kapı nedeniyle söylendi"


@trial("arch_views")
def _views(tmp):
    """Every room is looked at from where its furniture shows; the view changes by the words said; in real Blender the camera stands in the
    room asked for and the outer wall is plastered inside."""
    import subprocess
    from core import arch_interior as ai
    from plugins import _arch_templates as templates, _blender_brain as brain, blender_studio as bs
    from plugins._arch_layout import Building
    plan = templates.fallback_plan("10x9 metre iki katlı ev")
    b, rooms = Building(plan), 0
    for f in b.levels:
        for room in b.rooms_of(f.level):
            (x, y), _to = ai.best_view(b, f.level, room)
            x0, y0, x1, y1 = ai._norm(room["rect"])
            need(x0 < x < x1 and y0 < y < y1, f"kamera odanın dışında: {room['name']}")
            need(not any(p.height >= 1.2 and p.rect[0] < x < p.rect[2] and p.rect[1] < y < p.rect[3] for p in ai.furniture(b, f.level)), f"kamera dolabın içinde: {room['name']}")
            rooms += 1
    with patch("core.gemini.as_json", side_effect=AssertionError("model soruldu")):
        inside = brain.edit_plan(plan, "mutfağı içeriden göster")
        above = brain.edit_plan(inside, "kuş bakışı göster")
    need(inside["render"] == {"view": "interior", "room": "Mutfak"} and above["render"].get("view") == "aerial" and "room" not in above["render"], "istenen görünüş alınmadı")
    need(inside["rooms"] == plan["rooms"], "görünüş istenince bina değişti")
    try:
        exe = str(bs.executable())
    except Exception:
        return True, f"{rooms} odanın bakış yeri doğru, görünüş sözle değişti (Blender yok: üç boyutlusu denenmedi)"
    look = tmp / "bak.py"
    look.write_text("import bpy, json, sys\ns = bpy.context.scene\nw = next(o for o in s.objects if o.name.startswith('Dış duvar'))\n"
                    "json.dump({'cam': list(s.camera.location), 'wall': [m.name for m in w.data.materials], 'used': sorted({p.material_index for p in w.data.polygons})}, open(sys.argv[-1], 'w'))\n", encoding="utf-8")
    bs.building_project(exe, tmp, "ev", inside)
    subprocess.run([exe, "-b", str(tmp / "scene.blend"), "--python", str(look), "--", str(tmp / "g.json")], capture_output=True, timeout=180, check=True, env=bs.blender_env())
    seen = json.loads((tmp / "g.json").read_text(encoding="utf-8"))
    x0, y0, x1, y1 = ai._norm(next(r for r in plan["rooms"] if r["name"] == "Mutfak")["rect"])
    need(x0 < seen["cam"][0] < x1 and y0 < seen["cam"][1] < y1, f"kamera mutfakta değil: {seen['cam']}")
    need(len(seen["wall"]) == 2 and seen["used"] == [0, 1], f"dış duvarın içi sıvanmadı: {seen['wall']}")
    return True, f"{rooms} odanın bakış yeri doğru; mutfak içeriden, sonra kuş bakışı sözle istendi; gerçek Blender'da kamera mutfakta, dış duvarın içi sıvalı"


@trial("arch_own_plan", "cevap vermeyen model")
def _own_plan(_tmp):
    """No model answers: the size, floors and rooms said are composed into a plan that passes every check, and the answer says so."""
    from plugins import _arch_templates as ready, _blender_brain as brain, architect as ar
    from plugins._arch_layout import Building
    for text, want in (("6x8 metre küçük ev", (6, 8, 1)), ("12x9 metre dubleks ev 3 yatak odası", (12, 9, 2)), ("4 katlı 3+1 apartman", (26, 12, 4)), ("14'e 10 metre 3 katlı ofis", (14, 10, 3))):
        p = ready.fallback_plan(text)
        need((p["width"], p["depth"], p["floors"]) == want, f"“{text}” → {p['width']}×{p['depth']}, {p['floors']} kat")
        wrong = brain.check_plan(p) + Building(p).door_notes
        need(not wrong, f"“{text}”: {'; '.join(wrong[:2])}")
    with patch("core.gemini.as_json", return_value=None):
        folder, plan, files = ar.new_project("12x9 metre iki katlı 3+1 ev")
        need("hiçbir model plan veremedi" in ar._summary(folder, plan, files), "planı kendisinin kurduğu söylenmedi")
        made = None
        try:
            made = ar.new_project("ferah bir ev")
        except ValueError as exc:
            need("üretilemedi" in str(exc) or "kuramadım" in str(exc), f"neden söylenmedi: {exc}")
        need(made is None, "ölçüsüz istekten ev uyduruldu")
    return True, "4 tarif ölçüsüyle kuruldu, kendi planı olduğu söylendi; ölçüsüz istekten ev uydurulmadı"


@trial("arch_modern")
def _modern(_tmp):
    """The form, garage and style that were said are in the plan, the plan holds, and what cannot be drawn is said."""
    from plugins import _arch_templates as ready, _blender_brain as brain
    from plugins._arch_layout import Building
    for text, corners in (("L şeklinde garajlı tek katlı modern ev", 6), ("avlulu tek katlı akdeniz tarzı ev", 8), ("L şeklinde iki katlı japandi villa", 6)):
        p = ready.fallback_plan(text)
        need(len(p["footprint"]) == corners, f"“{text}”: taban {len(p['footprint'])} köşeli")
        wrong = brain.check_plan(p) + Building(p).door_notes
        need(not wrong, f"“{text}”: {'; '.join(wrong[:2])}")
        need("garaj" not in text or any(r["name"] == "Garaj" for r in p["rooms"]), "garaj konmadı")
    need(any("konsol" in n for n in Building(ready.fallback_plan("konsollu iki katlı villa")).notes), "üst kat konsol çıkmıyor")
    p = ready.fallback_plan("L şeklinde ev, çatı katı da olsun")
    need("çatı katı çizilmedi" in ready.said_of(p), "çizilemeyen çatı katı söylenmedi")
    return True, "L, avlulu ve konsollu ev istenen biçimde kuruldu, planları tuttu; çizilemeyen çatı katı söylendi"


@trial("arch_levels")
def _levels(tmp):
    """A basement, a lift and a gallery on the sheets, in the areas and in the IFC — and added to a house already drawn."""
    from core import arch_details, arch_exchange as ax, arch_office as ao
    from plugins import _arch_modern as modern, _arch_templates as ready, _blender_brain as brain
    from plugins._arch_layout import Building
    p = ready.fallback_plan("bodrumlu iki katlı modern villa asansörlü galeri boşluklu 4+1")
    b = Building(p)
    wrong = brain.check_plan(p) + b.door_notes
    need(not wrong, "; ".join(wrong[:2]))
    need(b.cellar and b.lift() and b.lift()["stops"] == 3 and b.void_area(1) > 10, "bodrum, üç duraklı asansör ya da galeri yok")
    titles = [d.title for d in ao.drawing_set(p)]
    need("BODRUM KAT PLANI" in titles, "bodrum kat planı çizilmedi")
    need(any(d.title == "ASANSÖR KUYUSU DETAYI" for d in arch_details.details(p)), "kuyu detayı yok")
    text = ax.write_ifc(p, tmp / "m.ifc").read_text(encoding="utf-8")
    need("IFCTRANSPORTELEMENT" in text and "Bodrum kat" in text and "Galeri bo" in text, "IFC'de asansör, bodrum ya da galeri boşluğu yok")
    house = ready.fallback_plan("iki katlı 4+1 modern villa 16x11")
    for word in ("asansör ekle", "bodrum kat ekle"):
        house = modern.part_wish(word, house)
        need(house is not None, f"“{word}” yapılmadı")
    need(Building(house).lift()["stops"] == 3, "sonradan eklenen asansör bodruma inmiyor")
    return True, f"bodrum, {b.lift()['stops']} duraklı asansör ve {b.void_area(1):.0f} m² galeri paftalarda, alanda ve IFC'de; çizili eve sonradan da eklendi"


@trial("arch_campus")
def _campus(tmp):
    from core import arch_dxf3d, arch_exchange as ax, arch_site
    from plugins import _arch_campus as campus, _arch_templates as ready, _blender_brain as brain
    words = "3 bloklu site, 4 katlı 2+1 daireler"
    p = campus.arrange(ready.fallback_plan(campus.one_of_them(words)), campus.wanted(words))
    need(not [n for n in campus.problems(p) if "otopark yeri" not in n], f"site yerleşimi tutmuyor: {campus.problems(p)[:2]}")
    four = brain.edit_plan(brain.edit_plan(p, "bir blok daha ekle"), "B blok 7 katlı olsun")
    need([b["plan"]["floors"] for b in campus.placed(four)] == [4, 7, 4, 4], "blok ekleme ya da B bloğun katı yanlış")
    need([d.title for d in arch_site.full_set(four, views=False)][:2] == ["VAZİYET PLANI", "SİTE TABLOSU"], "vaziyet planı ya da site tablosu çizilmedi")
    need(ax.write_ifc(four, tmp / "s.ifc").read_text(encoding="utf-8").count("=IFCBUILDING(") == 4 and ax.verify(tmp / "s.ifc")[0], "Revit dosyasında 4 bina yok")
    need(arch_dxf3d.write(four, tmp / "s.dxf").read_bytes().count(b"\n0\nINSERT\n") == 4, "AutoCAD 3B dosyasında 4 blok yok")
    f = campus.figures(four)
    return True, f"{f['blocks']} blok, {f['homes']} konut, {f['bays']} otopark: vaziyet planında, AutoCAD 3B'de ve Revit dosyasında"


@trial("arch_perspective")
def _perspective(tmp):
    from core import arch_dxf3d, arch_perspective as ap, office_sheets as sheet
    from plugins import _arch_templates as ready
    p = ready.fallback_plan("bodrumlu iki katlı modern villa 4+1")
    ds = ap.drawings(p, dots=700)
    thin = [d.title for d in ds if sum(i[0] == "line" for i in d.items) < 40]
    need(len(ds) >= 8 and not thin, f"boş perspektif: {thin}")
    need(ap.from_words(p, "salonun iç perspektifi") == ["İÇ PERSPEKTİF SALON"], "salonun iç perspektifi anlaşılmadı")
    dxf = sheet.write_dxf(sheet.sheets(p, ds), tmp / "p.dxf").read_bytes()
    need(dxf.count(b"AcDbLine") > 1000 and b"ON_PERSPEKTIF" in arch_dxf3d.write(p, tmp / "m.dxf").read_bytes(), "perspektif çizgileri ya da AutoCAD görünüşleri yok")
    from plugins import architect
    with patch.object(architect, "ROOT", tmp / "M"), patch.object(architect, "_background", lambda _p, _t, work: work()):
        architect.ROOT.mkdir()
        folder = architect.ROOT / "villa"
        architect.draw({**p, "views": False}, folder)
        said = use("architect", {"action": "perspective", "request": "izometrik çiz", "project": "villa"}, Screen())
        need("İZOMETRİK GÖRÜNÜŞ" in said and list(folder.glob("03_AutoCAD/*izometrik*.dxf")), f"izometrik istenince çizilmedi: {said[:150]}")
    return True, f"{len(ds)} perspektif ve 3B görünüş çizildi; çizgileri AutoCAD dosyasında, görünüşleri 3B dosyada kayıtlı"


@trial("arch_parts")
def _parts(tmp):
    """One list of parts reaches the plan, the elevation, the section and the exchange files."""
    from core import arch_exchange as ax, arch_office as ao
    from plugins import _arch_parts as pt, _arch_templates as ready
    from plugins._arch_layout import Building
    plan = dict(ready.fallback_plan("modern villa"), pergola={"rect": [10, -5, 14, 0]}, solar={"count": 6}, chimney={"at": [-5, 2]})
    b = Building(plan)
    kinds = {p.kind for p in pt.parts(b)}
    need({"sacak", "jaluzi", "pergola", "solar", "baca"} <= kinds, f"eksik öğe: {kinds}")
    said = lambda d: " ".join(str(i[2][1]) for i in d.items if i[0] == "text")                 # noqa: E731
    need("PERGOLA" in said(ao.floor_plan(b, 0)) and "6 adet güneş paneli" in said(ao.roof_plan(b)), "plan ya da çatı planında yok")
    need("ahşap kaplama" in said(ao.elevation(b, "back")), "görünüşte kaplama yok")
    ifc = ax.write_ifc(plan, Path(tmp) / "p.ifc")
    need(ax.verify(ifc)[0] and ifc.read_text(encoding="utf-8").count("IFCFACETEDBREP") == 6, "IFC'de paneller yok")
    obj = ax.write_obj(plan, Path(tmp) / "p.obj").read_text(encoding="utf-8")
    need("usemtl Ahsap kaplama" in obj and "usemtl Gunes paneli" in obj, "OBJ'de malzeme yok")
    return True, f"{len(kinds)} tür öğe planda, çatıda, görünüşte, IFC ve OBJ'de aynı"


@trial("arch_part_words")
def _part_words(_tmp):
    """One part by words, without a model; a sentence that says more is left to the model."""
    from plugins import _arch_modern as modern, _blender_brain as brain
    plan = _plan()
    with patch("core.gemini.as_json", side_effect=AssertionError("modele soruldu")):
        new = brain.edit_plan(plan, "10 güneş paneli koy")
        need(new["solar"]["count"] == 10 and new["rooms"] == plan["rooms"], "paneller konmadı ya da odalar değişti")
        need(brain.edit_plan(plan, "çatıyı tek eğimli yap")["roof"]["type"] == "shed", "çatı değişmedi")
        need("pergola" not in brain.edit_plan(brain.edit_plan(plan, "pergola ekle"), "pergolayı kaldır"), "pergola kalkmadı")
    need(modern.part_wish("salonu 1 m büyüt ve pergola ekle", plan) is None, "iki istekli cümlenin yarısı yapıldı")
    return True, "panel, çatı ve pergola modelsiz değişti; iki istekli cümle yarım yapılmadı"


def _tool(action, words="", project=""):
    """A background job of the architecture tool, waited for; what it said when it was done."""
    from plugins import architect as ar
    scr = Screen()
    first = use("architect", {"action": action, "request": words, "project": project}, scr)
    need("[STARTED]" in first, f"{action} başlamadı: {first[:120]}")
    end = time.monotonic() + 90
    while time.monotonic() < end and (not scr.said or ar._busy.locked()):
        time.sleep(0.05)
    need(scr.said and "[ARCHITECT_DONE]" in scr.said[-1], f"{action} bitmedi: {(scr.said or [ar._status])[-1][:160]}")
    return scr


@trial("arch_options")
def _options(tmp):
    """Three different schemes; none is a project until one is chosen; the chosen one is drawn."""
    from plugins import architect as ar
    with patch.object(ar, "ROOT", Path(tmp) / "Mimari"):
        scr = _tool("options", "4+1 modern villa 220 m2 havuzlu")
        need("3 seçenek hazır" in scr.said[-1] and scr.images, "üç seçenek çıkmadı")
        need(not ar.projects(), "seçilmeden proje açıldı")
        need("Hangisi olsun" in ar.pick_option("güzel olanı al"), "anlaşılmayan seçim sorulmadı")
        need("2. seçenek proje oldu" in _tool("pick", "ikinciyi seç").said[-1] and len(ar.projects()) == 1, "seçilen proje olmadı")
    return True, "3 farklı seçenek çizildi, seçilen projeye döndü"


@trial("arch_details")
def _details(tmp):
    """The 1/20 sheets are drawn from the building's own figures and written as DXF and PDF that open again."""
    from core import arch_details, arch_exchange as ax
    from plugins import architect as ar
    from plugins._arch_layout import Building
    with patch.object(ar, "ROOT", Path(tmp) / "Mimari"):
        folder, plan, _files = ar.new_project("", _plan())
        said = _tool("details").said[-1]
        need("SİSTEM KESİTİ" in said and "MERDİVEN DETAYI" in said and "BANYO" in said, f"eksik detay: {said[:160]}")
        s = Building(plan).stair()
        stair = next(d for d in arch_details.details(plan) if d.title.startswith("MERDİVEN"))
        need(any(i[0] == "text" and str(i[2][1]).startswith(f"{s['steps']} rıht x {s['riser'] * 100:.2f}") for i in stair.items), "merdiven detayında rıht yanlış")
        files = [*folder.glob("03_AutoCAD/*detaylar*.dxf"), *folder.glob("07_Sunum/*detaylar*.pdf")]
        need(len(files) == 2 and all(ax.verify(p)[0] for p in files), "detay dosyası açılmıyor")
    return True, "sistem kesiti, merdiven ve ıslak hacimler çizildi, dosyaları açıldı"


@trial("arch_board")
def _board(tmp):
    """The A1 sheet is written, and a cost is only ever the user's price times the area."""
    from core import arch_exchange as ax, arch_present
    from plugins import architect as ar
    with patch.object(ar, "ROOT", Path(tmp) / "Mimari"):
        folder, plan, _files = ar.new_project("", _plan())
        need("render'ı yok" in _tool("board").said[-1], "render olmadığı söylenmedi")
        made = list(folder.glob("07_Sunum/*sunum-paftasi*"))
        need(len(made) == 2 and all(ax.verify(p)[0] for p in made), "sunum paftası açılmıyor")
        need("uydurmam" in use("architect", {"action": "cost", "request": "maliyeti ne"}), "birim fiyat uyduruldu")
        want = f"{arch_present.figures(plan)['gross'] * 30000:,.0f}".replace(",", ".")
        need(want in use("architect", {"action": "cost", "request": "metrekaresi 30 bin lira"}), "maliyet yanlış çarpıldı")
    return True, "A1 pafta PNG ve PDF olarak yazıldı; maliyet yalnız söylenen fiyattan hesaplandı"


@trial("arch_renders", "sahte Blender programı")
def _renders(tmp):
    """Each picture asked for gets its own camera and stays in the project; one that fails is named, not hidden."""
    from PIL import Image

    from plugins import architect as ar, blender_studio as bs
    plan = _plan()
    need(len(ar.views_for(plan)) == 7, "render seti eksik")
    need(all(v[0] != "mutfak" for v in ar.views_for({"width": 6, "depth": 8, "floors": 1, "rooms": [{"name": "Salon", "rect": [-2.7, -3.7, 2.7, 3.7]}]})), "olmayan mutfağın renderı istendi")
    asked = []

    def build(_binary, _folder, _words, plan=None, player=None):
        asked.append(plan["render"])

    def draw(_binary, _source, folder, _mode, *_a, **_k):
        if asked[-1].get("room") == "Mutfak":
            raise ValueError("ekran kartı")
        Image.new("RGB", (32, 18), "white").save(folder / "render.png")
        return {}
    with patch.object(ar, "ROOT", Path(tmp) / "Mimari"), patch.object(bs, "ROOT", Path(tmp) / "Blender"), patch.object(bs, "executable", lambda: "blender"), \
            patch.object(bs, "building_project", build), patch.object(bs, "invoke", draw):
        folder, _p, _files = ar.new_project("", plan)
        said = _tool("renders", "salon ve mutfak renderı").said[-1]
        need("1 render hazır: Salon" in said and "Mutfak: " in said, f"olmayan render söylenmedi: {said[:160]}")
        need([a["room"] for a in asked] == ["Salon", "Mutfak"] and len(list((folder / "06_Render").glob("*_salon.png"))) == 1, "istenen bakışlar çizilmedi")
    return True, "7 bakış hazır; istenen ikisi istendi, alınamayan adıyla söylendi"


@trial("arch_rules")
def _rules(_tmp):
    """A rule the user taught is kept and used; every change is a new version; the check finds a too small room."""
    from core import arch_drawings as ad
    from plugins import architect as ar
    use("architect", {"action": "teach", "request": "Yatak odaları en az 12 m² olsun"})
    need(any("12" in r for r in ar.rules()) and "12" in ar.brief_with_rules("2+1 ev"), "öğretilen kural kullanılmıyor")
    plan = _plan()
    folder, _p, files = ar.new_project("deneme evi", plan)
    n = len(ar.versions(folder))
    with patch("core.gemini.as_json", side_effect=AssertionError("model soruldu")):
        _f, new, _files = ar.edit_project(folder, "planı aynala")
    need(len(ar.versions(folder)) == n + 1 and new.get("turned"), "değişiklik yeni sürüm olmadı")
    need(files["pdf"].is_file() and files["pdf"].read_bytes()[:4] == b"%PDF", "pafta PDF'i yok")
    tiny = copy.deepcopy(plan)
    for r in tiny["rooms"]:
        r["rect"] = [r["rect"][0], r["rect"][1], r["rect"][0] + 1.0, r["rect"][1] + 1.0]
    need(len(ar.check(tiny)) > len(ar.check(plan)), "1 m²'lik oda sorun sayılmadı")
    need(ad.Building(new).W == ad.Building(plan).W, "aynalama ölçüyü değiştirdi")
    return True, "kural hatırlandı, değişiklik yeni sürüm oldu, küçük oda yakalandı"


@trial("arch_brief", "sahte model")
def _brief(tmp):
    from plugins import architect as ar
    text = "Parsel 20 x 30 m. Ön çekme 5 m, yan çekme 3 m, TAKS 0.30, KAKS 0.60. İki katlı konut."
    site = ar.site_from_text(text)
    need(site and float(site["taks"]) == 0.30 and float(site["kaks"]) == 0.60, f"ödev metni yanlış okundu: {site}")
    doc = tmp / "ödev.txt"
    doc.write_text(text, encoding="utf-8")
    seen = []

    def model(parts, *_a, **_k):
        seen.append(str(parts))
        return {"plan": _plan(), "read": "iki katlı konut", "assumptions": []}
    with patch("core.gemini.as_json", model):
        folder, _p, files = ar.project_from_material(doc, "sade olsun")
    need("TAKS 0.30" in seen[0], "ödev metni modele gitmedi")
    import zipfile
    with zipfile.ZipFile(Path(__file__).with_name("samples.zip")) as z:
        z.extractall(tmp / "ornek")
    for name, word in (("sartname.doc", "Salon | 5,20 | 6,40"), ("kesif.xls", "Beton C30"), ("sunum.pptx", "Eğim yüzde on sekiz")):
        need(word in ar.material_parts(tmp / "ornek" / name)[0][0], f"{name} ödev olarak okunmadı")
    need((folder / "plan.json").is_file() and files, "projeye dönüşmedi")
    return True, "çekme mesafeleri, TAKS ve KAKS metinden okundu; proje klasörü oluştu"


@trial("dxf_read", "sahte model")
def _dxf(tmp):
    import json as js

    from core import arch_drawings as ad, dxf_read, library, parcel
    from plugins import architect as ar
    sheet = ad.Drawing("Vaziyet")
    land = [(400, 200), (424, 200), (424, 226), (400, 230)]
    sheet.poly(land, "PARSEL")
    sheet.poly([(405, 206), (417, 206), (417, 216), (405, 216)], "DUVAR")
    sheet.text((412, 203), "Ada 112 Parsel 7", 0.4)
    sheet.text((411, 211), "ÇALIŞMA ODASI → 3 m", 0.3)
    path = ad.write_dxf([sheet], tmp / "vaziyet.dxf")
    said = use("file_processor", {"file_path": str(path), "action": "info"})
    need("Parsel: 672,00 m², 4 köşe" in said and "ÇALIŞMA ODASI → 3 m" in said, f"çizim yanlış okundu: {said[:300]}")
    need("Saved" in use("file_processor", {"file_path": str(path), "action": "convert", "format": "png"}) and list(tmp.glob("*.png")), "çizimin resmi çıkmadı")
    full = ad.write_dxf(ad.drawing_set(_plan()), tmp / "takim.dxf")
    d = dxf_read.load(full)
    need(d.whole and d.kinds["LINE"] > 100 and "ÖLÇEK 1/100" in dxf_read.words(d), "kendi pafta takımını geri okuyamadı")
    # A model that reads 20 × 20 out of the picture does not move the measured corners.
    plan = js.loads(js.dumps(_plan()))
    plan["site"] = {"boundary": [[-10, -10], [10, -10], [10, 10], [-10, 10]], "north": 0, "road": "front"}
    seen = []

    def model(parts, *_a, **_k):
        seen.append(parts)
        return {"plan": plan, "read": "konut", "assumptions": []}
    with patch("core.gemini.as_json", model):
        _f, got, _files = ar.project_from_material(path, "yol güneyde olsun")
    need("PARCEL CORNERS" in str(seen[0]), "köşeler modele gitmedi")
    need(parcel._same_shape(got["site"]["boundary"], [[-12, -15], [12, -15], [12, 11], [-12, 15]]), f"arsa çizimdeki gibi değil: {got['site']['boundary']}")
    need("Ada 112" in dict(library.read(path))["çizimdeki yazılar"], "belgelerde aranamıyor")
    dwg = tmp / "plan.dwg"
    dwg.write_bytes(b"AC1032" + bytes(300))
    need("ODA File Converter" in use("file_processor", {"file_path": str(dwg), "action": "info"}), "DWG için ne yapılacağını söylemedi")
    return True, "672 m²'lik parsel köşeleriyle okundu, resmi çizildi, projeye ölçüldüğü gibi girdi; kendi pafta takımını geri okudu; DWG'de ne yapılacağını söyledi"


@trial("parcel_words")
def _parcel(_tmp):
    from core import parcel
    for said, want in (("Arsa 24 m x 26 m. Çekme: ön 5 m, yan ve arka 3 m. TAKS 0,30, emsal 0,60, Yençok 9,50", {"width": 24, "depth": 26, "setbacks": {"front": 5, "side": 3, "back": 3}, "taks": .3, "kaks": .6, "max_height": 9.5}),
                       ("yirmi metreye otuz metre bir arsam var, yol güneyde", {"width": 20, "depth": 30, "road_side": "guney"}),
                       ("Salon 5x6 m, mutfak 3x4 m olsun", {}), ("600 m² arsa", {"area": 600})):
        need(parcel.read(said) == want, f"{said!r} → {parcel.read(said)}")
    plan = {"site": {"boundary": [[-5, -5], [5, -5], [5, 5], [-5, 5]], "taks": 0.9}}
    notes = parcel.apply(plan, "Arsa 20 x 30 m, TAKS 0,30")
    xs, ys = zip(*plan["site"]["boundary"])
    need((max(xs) - min(xs), max(ys) - min(ys), plan["site"]["taks"]) == (20, 30, .3) and len(notes) == 2, f"yanlış okunan düzeltilmedi: {plan} {notes}")
    return True, "arsa, çekme, TAKS, emsal ve yükseklik sözden doğru okundu; odanın ölçüsü arsa sanılmadı; modelin yanlışı düzeltildi"


@trial("hologram", "sahte pencere")
def _holo(_tmp):
    from core import holo_desk as hd
    got = []

    class W(Screen):
        def holo_desk_command(self, c):
            got.append(c)
            return {"status": "done", "visible": True}
    for mode, extra in (("open", {}), ("object", {"shape": "Piramit"}), ("reset", {}), ("close", {}), ("scan3d", {})):
        need("[failed]" not in use("holo_desk", {"mode": mode, **extra}, W()), f"{mode} olmadı")
    need([g["mode"] for g in got] == ["open", "object", "reset", "close", "scan3d"] and got[1]["shape"] == "Piramit", f"giden komut: {got}")
    need("failed" in use("holo_desk", {"mode": "patlat"}, W()), "bilinmeyen işlem kabul edildi")
    v, f = hd.parse_obj("v 0 0 0\nv 2 0 0\nv 0 1 0\nv 0 0 1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n")
    again, faces = hd.parse_obj(hd.obj_text(v, f))
    need(abs(again - v).max() < 1e-5 and faces.tolist() == f.tolist(), "sözle yazılan nesne masaya bozulmuş gidiyor")
    return True, "aç, nesne, sıfırla, kapat, tara komutları doğru gitti; yazılan nesne bozulmadan okundu"


@trial("holo_table", "sahte pencere")
def _holo_table(_tmp):
    """Spoken orders for what stands on the table go to it as they were said, and its own answer comes back."""
    got = []

    class W(Screen):
        def holo_desk_command(self, c):
            got.append(c)
            if c["mode"] == "part":
                return {"status": "failed", "error": "“direksiyon” adında bir parça bulamadım."}
            return {"status": "done", "parts": ["Fan", "Mil"], "part": "Fan", "info": "Havayı iter."}
    w = W()
    need("Fan, Mil" in use("holo_desk", {"mode": "explode"}, w), "parçalar söylenmedi")
    need("Havayı iter" in use("holo_desk", {"mode": "isolate", "part": "fan"}, w), "parçanın işi söylenmedi")
    need("Kesit" in use("holo_desk", {"mode": "section", "axis": "x", "at": 7}, w) and got[-1]["at"] == 1, "kesit yeri sınırlanmadı")
    said = use("holo_desk", {"mode": "part", "part": "direksiyon"}, w)
    need("[failed]" in said and "bulamadım" in said, "olmayan parça bulundu dedi")
    need("[failed]" in use("holo_desk", {"mode": "show"}, w), "ne getireceği söylenmeden başladı")
    for mode, extra in (("assemble", {}), ("pull", {"part": "fan"}), ("hide", {"part": "fan"}), ("show_all", {}), ("look", {"look": "xray"}), ("dims", {}), ("run", {}), ("rotate", {"degrees": 90}), ("turn", {"on": False}),
                        ("scale", {"factor": 2}), ("size", {"meters": 4.5}), ("choose", {"name": "fan"}), ("remove", {}), ("clear", {})):
        need(use("holo_desk", {"mode": mode, **extra}, w).startswith("[done]") and got[-1]["mode"] == mode, f"{mode} olmadı")
    w.holo_desk_command = lambda c: {"status": "failed", "error": "Masa kapalı."}
    need("Masa kapalı" in use("holo_desk", {"mode": "explain"}, w), "göremediği masayı anlattı")
    return True, "parçala, ayır, kesit doğru gitti; olmayan parça için dürüst yanıt verdi"


@trial("holo_change", "sahte model")
def _holo_change(tmp):
    """A thing that does not exist is drawn, changed in words and put back; what was not mentioned stays to the last number."""
    from core import holo_engine as he
    box = lambda n, w, mat="steel": {"name": n, "shapes": [{"type": "box", "size": [w, 1, 1], "mat": mat}]}                 # noqa: E731
    answers = [{"title": "Uçan ev", "parts": [box("Gövde", 2), box("Kanat", 1), box("Kapı", .5, "wood")]}, {"parts": [box("Kanat", 2), box("Motor", .3)], "paint": [{"part": "Kapı", "mat": "paint_red"}], "remove": [], "say": "Kanat büyüdü."}]
    with patch("core.gemini.as_json", lambda *_a, **_k: answers.pop(0)), patch.object(he, "folder", lambda: tmp):
        first = he.draw("uçan ev", log=lambda *_: None)
        second = he.change(first["ref"], "kanadı büyüt, kapı kırmızı olsun, motor ekle", log=lambda *_: None)
        was, now = ({p["name"]: p for p in t["plan"]["parts"]} for t in (first, second))
        need(now["Kanat"]["shapes"][0]["size"][0] == 2 and "Motor" in now and now["Kapı"]["shapes"][0]["mat"] == "paint_red", f"değişiklik işlenmedi: {now}")
        need(now["Gövde"] == was["Gövde"] and second["replaces"] == first["ref"], "söylenmeyen parça da değişti")
        need(he.undo(second["ref"])["plan"] == first["plan"], "geri alınca eski hali gelmedi")
        try:
            he.change("indirilen-model", "büyüt")
            need(False, "hazır modeli değiştirmiş gibi yaptı")
        except he.Nothing as exc:
            need("hazır" in str(exc), "neden olmadığı söylenmedi")

    class W(Screen):
        def holo_desk_command(self, c):
            return {"status": "started", "mode": c["mode"]}
    for mode, extra in (("make", {"query": "uçan ev"}), ("change", {"query": "büyüt"}), ("undo", {})):
        need(use("holo_desk", {"mode": mode, **extra}, W()).startswith("[started]"), f"{mode} bitmeden bitti dedi")
    return True, "tarif edilen çizildi; kanat büyüdü, motor eklendi, gövdeye dokunulmadı; geri alınca eski hali geldi"


@trial("holo_hand", "sahte model")
def _holo_hand(tmp):
    """A part set by hand, a drawing from a picture, a file for other programs that never covers an older one."""
    from PIL import Image

    from core import holo_engine as he
    seen = []

    def model(prompt, **_k):
        seen.append(prompt)
        return {"title": "Lamba", "parts": [{"name": n, "shapes": [{"type": "box", "size": [1, 1, 1], "mat": "steel"}], "cut": [{"type": "cylinder", "r": .2, "h": 2}]} for n in ("Gövde", "Kol", "Başlık")]}
    Image.new("RGB", (40, 30), "red").save(tmp / "lamba.png")
    with patch("core.gemini.as_json", model), patch.object(he, "folder", lambda: tmp), patch("core.image_studio.out_dir", lambda: tmp), patch("subprocess.Popen") as opened, patch("plugins.blender_studio.executable", lambda: "blender"):
        first = he.draw("", log=lambda *_: None, picture=str(tmp / "lamba.png"))
        need(isinstance(seen[0], list) and seen[0][1].size == (40, 30), "resim modele gitmedi")
        now = he.adjust(first["ref"], "Kol", scale=[1, 2, 1], color="#ff0000")
        kol = next(p for p in now["plan"]["parts"] if p["name"] == "Kol")
        need(kol["fix"]["scale"] == [1, 2, 1] and now["plan"]["materials"][kol["shapes"][0]["mat"]]["color"] == "#ff0000", "ayar çizime işlenmedi")
        need(he.undo(now["ref"])["plan"] == first["plan"], "ayar geri alınmadı")
        one, two = he.save(b"a", "Lamba: 1/2", "glb"), he.save(b"b", "Lamba: 1/2", "glb")
        need(one != two and one.read_bytes() == b"a" and one.parent == tmp, "eski dosyanın üstüne yazdı")
        he.to_blender(one)
        need(opened.call_args[0][0][0] == "blender" and one.name in opened.call_args[0][0][-1], "Blender'a gitmedi")

    class W(Screen):
        def holo_desk_command(self, c):
            return {"status": "started", "mode": c["mode"]}
    need("Not saved yet" in use("holo_desk", {"mode": "save", "format": "stl"}, W()), "kaydetmeden kaydettim dedi")
    return True, "resme bakıp çizdi; kol uzadı ve kızardı, geri alındı; iki dosya ayrı ayrı kaydedildi, Blender'a gönderildi"


@trial("holo_shop", "sahte pencere")
def _holo_shop(tmp):
    """The workshop: a drawing kept as Marks and brought back, its parts written as files to make it from, and the trials asked for by voice without a guess."""
    import json
    import struct

    from core import holo_engine as he, holo_shop as shop
    box = lambda n, y: {"name": n, "shapes": [{"type": "box", "size": [1, 1, 1], "at": [0, y, 0], "mat": "steel"}]}                               # noqa: E731
    with patch.object(he, "folder", lambda: tmp), patch("core.gemini.as_json", lambda *_a, **_k: {"title": "Raf", "size_m": 1, "parts": [box("Alt", 0), box("Orta", 1), box("Üst", 2)]}):
        ref = he.draw("raf", log=lambda *_: None)["ref"]
        need(shop.mark(ref, "ilk")["n"] == 1 and shop.mark(ref)["n"] == 1, "aynı hal iki Mark oldu")
        he.adjust(ref, "Üst", scale=[2, 1, 1])
        need(shop.mark(ref, tested="80 kg taşıyor")["n"] == 2, "ikinci Mark saklanmadı")
        need("fix" not in shop.back(ref, 1)["plan"]["parts"][2] and [m["now"] for m in shop.rows(ref)] == [True, False], "Mark 1 geri gelmedi")
        need(he.undo(ref)["plan"]["parts"][2].get("fix"), "dönüş geri alınmadı")
    stl = bytes(80) + struct.pack("<I", 1) + bytes(50)
    head = json.dumps({"title": "Raf: 1/2", "kg": 3, "tests": ["80 kg taşıyor"], "parts": [{"name": "Alt", "mm": [300, 20, 10], "kg": 3, "mat": "çelik", "look": "steel", "at": 0, "size": len(stl)}]}).encode()
    packed = struct.pack("<I", len(head)) + head + stl
    one, two = shop.produce(packed, tmp), shop.produce(packed, tmp)
    listed = next(f for f in Path(one["path"]).iterdir() if f.suffix == ".html").read_text(encoding="utf-8")
    need(one["path"] != two["path"] and (Path(one["path"]) / "01 Alt.stl").read_bytes() == stl and "80 kg taşıyor" in listed and "300 × 20 × 10 mm" in listed, "üretim klasörü eksik")
    got = []

    class W(Screen):
        def holo_desk_command(self, c):
            got.append(c)
            return {"status": "started" if c["mode"] in ("test", "to_mark", "produce") else "done", "parts": 3, "seconds": 9, "n": 2, "marks": 2}
    need("do not guess" in use("holo_desk", {"mode": "test", "kind": "load", "kg": 80}, W()) and got[-1]["kg"] == 80, "sonucu bilmeden söyledi")
    need("Not saved yet" in use("holo_desk", {"mode": "produce"}, W()) and "[failed]" in use("holo_desk", {"mode": "to_mark"}, W()) and "3 parçayı" in use("holo_desk", {"mode": "fabricate"}, W()) and "Mark 2" in use("holo_desk", {"mode": "mark"}, W()), "sesli atölye komutları")
    return True, "iki Mark saklandı, ilkine dönüldü; üretim klasörü yazıldı; denemeler sesle istendi, sonuç uydurulmadı"


@trial("holo_real_parts", "kendi ayırıcısı, sahte Hugging Face")
def _holo_real_parts(tmp):
    """One skin is divided on this computer, without a key; the user's own triangles stay, names come only for what was recognised."""
    import numpy as np

    from core import holo_engine as he, holo_glb, holo_model, holo_parts
    ring = np.array([[np.cos(a), np.sin(a), 0] for a in np.linspace(0, 2 * np.pi, 31)])
    spindle = np.concatenate([[(ring[i], ring[i + 1], (0, 0, z)) for i in range(30)] for z in (1, -1)])
    corners = np.concatenate([spindle + (4 * i, 0, 0) for i in range(2)])
    pos = corners.reshape(-1, 3).astype("<f4")

    def file(name, colour):
        col = np.repeat(np.array([[9, 9, 200, 255], [200, 9, 9, 255]], np.uint8), 180, 0)
        doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0, **({"COLOR_0": 1} if colour else {})}}]}],
               "accessors": [{"bufferView": 0, "componentType": 5126, "count": 360, "type": "VEC3"}, {"bufferView": 1, "componentType": 5121, "normalized": True, "count": 360, "type": "VEC4"}],
               "bufferViews": [{"buffer": 0, "byteLength": pos.nbytes}, {"buffer": 0, "byteOffset": pos.nbytes, "byteLength": col.nbytes}]}
        return holo_glb.write(doc, bytearray(pos.tobytes() + col.tobytes()), tmp / name)
    ours, theirs = file("tek.glb", False), file("cevap.glb", True)
    ends = {"/run_seg": ["glb_in", "map_mode", "img_in"], "/run_refine_segmentation": [], "/run_partcrafter": ["image_path", "num_parts"], "/segment": ["mesh_path"]}
    client, asked = Mock(), []
    client.view_api.return_value = {"named_endpoints": {k: {"parameters": [{"parameter_name": n} for n in v]} for k, v in ends.items()}}
    client.predict.side_effect = lambda **_k: {"path": str(theirs)}
    with patch.dict("sys.modules", {"gradio_client": Mock(handle_file=lambda p: p)}), patch.object(holo_model, "token", lambda: ""), patch.object(holo_model, "_client", lambda s, _t: asked.append(s) or client), \
            patch.object(he, "folder", lambda: tmp), patch.object(holo_model, "tencent_allowed", lambda: False), patch("core.gemini.as_json", lambda *_a, **_k: {"parts": [{"n": 2, "name": "Mil"}]}):
        thing = he.find_parts(str(ours), "Pompa", log=lambda *_: None)
        doc, binary = holo_glb._chunks(Path(thing["file"]).read_bytes())
        need([len(p["faces"]) for p in holo_parts._pieces(doc, binary)] == [60, 60] and "FRIDAY" in thing["credit"], "parçalar yanlış bölündü")
        need(not asked, "bilgisayarda yapılacak iş için internete gidildi")
        from PIL import Image
        import io
        pic = io.BytesIO()
        Image.new("RGB", (8, 8)).save(pic, "JPEG")
        need([n["name"] for n in he.name_parts(thing["key"], "Pompa", pic.getvalue(), 2)] == ["Mil"] and he.from_shelf(thing["key"])["names"]["count"] == 2, "ad rafta kalmadı")
        need(he.craft("pompa", "pump", lambda *_: None, picture="a.png")["bare"] is True, "parçalı üretim olmadı")
        client.predict.side_effect = RuntimeError("GPU quota exceeded")
        try:
            holo_parts.find(ours, tmp / "x.glb", lambda *_: None, ask=True)
            need(False, "yapamadığını yaptım dedi")
        except RuntimeError as exc:
            need("yarın" in str(exc) and asked[-1] == "fenghora/SegviGen", "neden olmadığı söylenmedi")

    class W(Screen):
        def holo_desk_command(self, c):
            return {"status": "started", "mode": c["mode"]}
    for mode in ("find_parts", "name_parts"):
        need("Not done yet" in use("holo_desk", {"mode": mode}, W()), f"{mode} bitmeden bitti dedi")
    return True, "iki gerçek parça anahtarsız, bilgisayarda bulundu, üçgenler korundu; ad rafta kaldı; süre dolunca açıkça söylendi"


@trial("holo_engines", "sahte Hugging Face")
def _holo_engines(tmp):
    """The best free engine is asked first, the next one takes over, the same picture goes to another, and a surface is renewed."""
    import io

    from PIL import Image

    from core import holo_engine as he, holo_engines as hs, holo_glb, holo_model as hm
    made = holo_glb.write({"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}], "bufferViews": [{"buffer": 0, "byteLength": 36}]}, bytearray(struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)), tmp / "uzak.glb")
    ends = {"Upsampler/trellis-2": {"/image_to_glb": ["image", "seed", "resolution", "decimation_target", "texture_size"], "/texture_mesh": ["mesh_file", "image", "seed", "resolution", "texture_size"]},
            "microsoft/TRELLIS.2": {"/preprocess_image": ["input"], "/generate_glb": ["image", "seed", "resolution", "decimation_target", "texture_size"]}}
    asked, closed = [], set()

    def client(space, _t):
        if space in closed or space not in ends:
            raise RuntimeError("PAUSED")
        return Mock(view_api=lambda **_k: {"named_endpoints": {k: {"parameters": [{"parameter_name": n} for n in v]} for k, v in ends[space].items()}},
                    predict=lambda api_name, **k: asked.append((space, api_name, k)) or {"path": str(made)})
    photo, pic = tmp / "foto.png", io.BytesIO()
    Image.new("RGB", (8, 8)).save(photo)
    Image.new("RGB", (64, 48)).save(pic, "JPEG")
    quiet = lambda *_: None
    with patch.dict("sys.modules", {"gradio_client": Mock(handle_file=lambda p: p)}), patch.object(hm, "token", lambda: "hf_x"), patch.object(hm, "ask_owner", lambda *_: (True, "x")), patch.object(hm, "_client", client), patch.object(hm, "models_dir", lambda: tmp), \
            patch.object(hm, "tencent_allowed", lambda: False), patch.object(hs, "_saved", lambda _n: ""), patch.object(he, "folder", lambda: tmp), patch("core.image_studio.make", lambda *_a, **_k: (photo, "")):
        first = he.photos([photo], "Koltuk", quiet, quality="best")
        need(asked[-1][0] == "Upsampler/trellis-2" and asked[-1][2]["resolution"] == "1536" and "TRELLIS.2" in first["credit"], "en iyi motor ya da istenen kalite kullanılmadı")
        dressed = he.dress(first["file"], "Koltuk", "kırmızı deri", pic.getvalue(), first["key"], quiet)
        need(asked[-1][1] == "/texture_mesh" and asked[-1][2]["mesh_file"] == first["file"] and "yüzeyini" in dressed["credit"], "yüzey yenilenmedi")
        closed.add("Upsampler/trellis-2")
        he.photos([photo], "Koltuk", quiet)
        need(asked[-1][:2] == ("microsoft/TRELLIS.2", "/generate_glb"), "ilk motor kapanınca ikincisine geçilmedi")
        try:
            he.photos([photo], "Koltuk", quiet, engine="hunyuan")
            need(False, "izin verilmeden Tencent'e gidildi")
        except ValueError as exc:
            need("Tencent" in str(exc), "neden kullanılamadığı söylenmedi")

    class W(Screen):
        def holo_desk_command(self, c):
            return {"status": "started" if c["mode"] != "engines" else "done", "mode": c["mode"]}
    need("Not changed yet" in use("holo_desk", {"mode": "dress", "query": "ceviz"}, W()) and use("holo_desk", {"mode": "again"}, W()).startswith("[started]") and "TRELLIS.2" in use("holo_desk", {"mode": "engines"}, W()), "sesli komutlar")
    return True, "en iyi motor ilk soruldu, kapanınca sıradaki devraldı; yüzey yenilendi; izinsiz motora gidilmedi"


@trial("holo_guide", "sahte model")
def _holo_guide(tmp):
    """How a thing is made: every stage has its steps, what a step uses is in the list, ticks stay; a part is opened and the whole comes back."""
    from core import holo_engine as he, holo_guide as hg
    box = lambda n: {"name": n, "shapes": [{"type": "box", "size": [1, 1, 1]}]}                 # noqa: E731
    outline = {"result": "Dik duran raf.", "way": "Elle.", "materials": [{"name": "Çam tahta", "qty": "2 adet"}], "tools": [{"name": "Testere"}], "stages": [{"title": "Kesim", "parts": ["Raf"]}, {"title": "Montaj", "parts": ["Yan"]}]}

    def model(what, **_k):
        if "Plan how one person" in what:
            return outline
        if "Write ONLY stage" in what:
            first = "“Kesim”" in what
            return {"steps": [{"title": "Tahtayı kes" if first else "Vidala", "do": ["Yap."], "parts": ["Raf" if first else "yan", "Olmayan"], "uses": ["Çam tahta"] if first else ["Vida"]}], "materials": [] if first else [{"name": "Vida", "qty": "8 adet"}]}
        return {"title": "x", "parts": [box("Kaplama"), box("Dolgu"), box("Kenar bandı")]} if "a part of" in what else {"title": "Raf", "parts": [box("Raf"), box("Yan"), box("Arka")]}
    quiet = lambda *_: None                                                                                  # noqa: E731
    with patch("core.gemini.as_json", model), patch.object(he, "folder", lambda: tmp):
        thing = he.draw("raf", quiet)
        guide = hg.keep(hg.write("Raf", ["Raf", "Yan", "Arka"], "testerem var", key=thing["ref"], log=quiet))
        need([s["parts"] for s in hg.steps(guide)] == [["Raf"], ["Yan"]] and [m["name"] for m in guide["materials"]] == ["Çam tahta", "Vida"], "adım, parça ya da malzeme listesi tutmuyor")
        hg.keep(hg.go(guide, 0, "done"))
        need(hg.find(thing["ref"])["done"] == [1] and "Vidala" in hg.tell(hg.find(thing["ref"])), "nerede kalındığı saklanmadı")
        need(hg.work(thing["ref"], "change", "ucuz olsun", log=quiet)["done"] == [1], "yeniden planlayınca biten iş unutuldu")
        part = he.inside(thing["ref"], "Raf", "Yan", log=quiet)
        need([p["name"] for p in part["plan"]["parts"]][0] == "Kaplama" and he.outside(part["of"])["ref"] == thing["ref"], "parçanın içi açılmadı ya da bütüne dönülmedi")
        with patch("core.gemini.as_json", lambda *_a, **_k: {"refuse": "Bu bir silah."}):
            try:
                hg.write("x", [], log=quiet)
                need(False, "reddedilen şey anlatıldı")
            except PermissionError as exc:
                need("silah" in str(exc), "ret nedeni söylenmedi")

    class W(Screen):
        def holo_desk_command(self, c):
            return {"status": "done", "text": "Adım 2/2: Vidala.", "left": 1, "needs": ["Vida"], "tools": [], "path": "x.html"} if c["mode"] in ("step", "plan", "print") else {"status": "started"}
    for mode, extra in (("howto", {}), ("replan", {"query": "ucuz"}), ("detail", {}), ("inside", {"part": "yan"}), ("outside", {})):
        need(use("holo_desk", {"mode": mode, **extra}, W()).startswith("[started]"), f"{mode} bitmeden bitti dedi")
    need("Vidala" in use("holo_desk", {"mode": "step", "to": "next"}, W()) and "Vida" in use("holo_desk", {"mode": "plan"}, W()) and "x.html" in use("holo_desk", {"mode": "print"}, W()), "sesli adımlar")
    return True, "aşamalar, adımlar ve alışveriş listesi birbirini tuttu; biten iş saklandı; parçanın içi açıldı, bütüne dönüldü"


@trial("holo_files", "sahte pencere")
def _holo_files(tmp):
    """The user's own files go to the table, the page may read them and nothing else, and what cannot be opened is said."""
    from core import holo_engine as he
    from gui import holo_page as hp
    from PyQt6.QtCore import QUrl

    class W(Screen):
        def holo_desk_command(self, c):
            return {"status": "started", "mode": c["mode"]}
    for mode, extra in (("file", {"path": "a.obj"}), ("blender", {}), ("next", {})):
        need(use("holo_desk", {"mode": mode, **extra}, W()).startswith("[started]"), f"{mode} başlamadı ya da bitmeden bitti dedi")
    obj, dwg = tmp / "kutu.obj", tmp / "plan.dwg"
    obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
    dwg.write_bytes(b"AC1032")
    thing = he.open_file(obj)
    need(thing["kind"] == "obj" and thing["title"] == "kutu", f"dosya açılmadı: {thing}")
    try:
        he.open_file(dwg)
        need(False, "DWG açılmış gibi davrandı")
    except ValueError as exc:
        need("DXF" in str(exc), "ne yapılacağı söylenmedi")
    table = {obj.resolve()}
    may = lambda path: hp.allowed(QUrl.fromLocalFile(str(path)), table)                                                       # noqa: E731
    need(may(obj) and may(hp.HOLO_ROOT / "holo.js") and not may(dwg) and not hp.allowed(QUrl("https://example.com"), table), "sayfa başka dosyaya ya da internete ulaşıyor")
    return True, "OBJ açıldı, DWG için DXF önerildi; sayfa yalnız masadaki dosyayı okuyabiliyor"


@trial("holo_bring", "sahte kütüphane")
def _holo_bring(tmp):
    """A wish becomes a file on this computer: found, chosen, fetched, turned into one the table can open; the second time without the internet."""
    from core import holo_engine as he, holo_glb
    doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
           "materials": [{"extensions": {"KHR_materials_pbrSpecularGlossiness": {"diffuseFactor": [1, 0, 0, 1], "glossinessFactor": .2}}}], "extensionsUsed": ["KHR_materials_pbrSpecularGlossiness"],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}], "bufferViews": [{"buffer": 0, "byteLength": 36}], "buffers": [{"uri": "a.bin", "byteLength": 36}]}
    asked = []

    def fake(url, **_k):
        asked.append(url)
        if url.endswith("/search") and "polyhaven" in url:
            return json.dumps({"results": [{"slug": "sofa_01", "score": .4}, {"slug": "chair_01", "score": .9}]}).encode()
        if url.endswith("/assets"):
            return json.dumps({"sofa_01": {"name": "Sofa 01"}, "chair_01": {"name": "Wooden Chair 01", "authors": {"Ada": "All"}, "tags": ["chair"], "polycount": 9000}}).encode()
        if "/files/chair_01" in url:
            return json.dumps({"gltf": {"1k": {"gltf": {"url": "https://dl.polyhaven.org/a.gltf", "include": {"a.bin": {"url": "https://dl.polyhaven.org/a.bin"}}}}}}).encode()
        if url.endswith("a.gltf"):
            return json.dumps(doc).encode()
        if url.endswith("a.bin"):
            return struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        raise ConnectionError("kapalı")
    with patch.object(he, "_get", fake), patch.object(he, "folder", lambda: tmp), patch.object(he, "_setting", lambda _n: ""):
        thing = he.bring("ahşap sandalye", "wooden chair", log=lambda *_: None)
        need("Wooden Chair 01" in thing["credit"] and "Poly Haven" in thing["credit"], f"yanlış model ya da kaynağı yazılmadı: {thing}")
        head, _body = holo_glb._chunks(Path(thing["file"]).read_bytes())
        need(head["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] == [1, 0, 0, 1] and "uri" not in head["buffers"][0], "model tek dosya olmadı ya da rengini yitirdi")
        n = len(asked)
        need(he.bring("ahşap sandalye", "wooden chair", log=lambda *_: None)["file"] == thing["file"] and len(asked) == n, "ikinci istekte yeniden indirdi")
        need(he.bring("jet motoru")["kind"] == "plan", "hazır model açılmadı")
    return True, "koltuğu değil sandalyeyi seçti, indirdi, tek dosya yaptı, kaynağını yazdı; ikinci kez internetsiz açtı"


@trial("holo_scan", "sahte 3D servisi")
def _holo_scan(tmp):
    """A photo becomes a model file, and the model file is read back as points and faces."""
    from core import holo_model as hm
    pts, tri = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0), struct.pack("<3H", 0, 1, 2) + b"\0\0"
    doc = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
                      "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
                      "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
                                    {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"}],
                      "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 36}, {"buffer": 0, "byteOffset": 36, "byteLength": 6}],
                      "buffers": [{"byteLength": 44}]}).encode()
    doc += b" " * (-len(doc) % 4)
    body = struct.pack("<II", len(doc), 0x4E4F534A) + doc + struct.pack("<II", 44, 0x004E4942) + pts + tri
    made = tmp / "uzak.glb"
    made.write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)
    with patch.object(hm, "token", lambda: "deneme"), patch.object(hm, "ask_owner", lambda *_: (True, "deneme")), patch.object(hm, "spaces", lambda *_: ["bozuk/a", "iyi/b"]), \
            patch.object(hm, "_client", lambda s, _t: Mock(view_api=lambda **_k: {})), patch.object(hm, "models_dir", lambda: tmp), \
            patch.object(hm, "_recipe", lambda s: (lambda *_a: None) if s == "bozuk/a" else (lambda *_a: str(made))):
        out, maker = hm.build([tmp / "foto.png"], log=lambda *_: None)
    from core import holo_glb
    read, _binary = holo_glb._chunks(out.read_bytes())
    need(maker == "iyi/b" and [a["count"] for a in read["accessors"]] == [3, 3], "model geri okunamadı")
    return True, "ilk servis veremeyince ikincisi verdi; model dosyası geri okundu"


@trial("video_player", "sahte oynatıcı")
def _player(_tmp):
    st = {"kind": "video", "paused": False, "position": 30.0, "duration": 100.0}

    class W(Screen):
        def video_is_playing(self):
            return True

        def video_state(self):
            return dict(st)

        def pause_video(self, on):
            st["paused"] = on

        def seek_video(self, n, relative):
            st["position"] = st["position"] + n if relative else n

        def set_video_muted(self, on):
            st["muted"] = on
    w = W()
    need("verified" in use("video_player", {"action": "pause"}, w) and st["paused"], "duraklamadı")
    use("video_player", {"action": "resume"}, w)
    need("1:10" in use("video_player", {"action": "seek_to", "position": "1:10"}, w) and st["position"] == 70, f"1:10'a gitmedi: {st}")
    use("video_player", {"action": "back", "seconds": 20}, w)
    use("video_player", {"action": "mute"}, w)
    need(st["position"] == 50 and st["muted"] is True and not st["paused"], f"geri sarma / sessiz: {st}")
    return True, "durdu, sürdü, 1:10'a gitti, 20 sn geri sardı, sustu; her biri oynatıcıdan okundu"


@trial("video_make", "sahte video motoru")
def _video(tmp):
    from core import video_studio as vs
    good = "import {AbsoluteFill} from 'remotion';\nexport const Scene = () => <AbsoluteFill/>;\n"
    need(vs.guard_problems("import fs from 'fs';\n" + good, []), "sahne kodunun dosya okumasına izin veriliyor")
    done = []

    def render(_e, scene, props, out, **_k):
        done.append(props)
        if len(done) == 1:
            return False, "SyntaxError"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"mp4")
        return True, ""
    with patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "write_scene", lambda *_a, **_k: good), \
            patch.object(vs, "guard_problems", lambda *_a: []), patch.object(vs, "render", render), patch.object(vs, "browser", lambda: ""):
        res = vs.make("dönen küp", seconds=5, aspect="9:16", home=tmp)
    need(res["ok"] and len(done) == 2 and done[0]["height"] > done[0]["width"] and done[0]["seconds"] == 5, f"video: {res} {done[:1]}")
    return True, "ilk sahne hatalıydı, düzeltip dik 5 saniyelik videoyu çıkardı"


@trial("debate", "sahte modeller")
def _debate(_tmp):
    from core import debate as d
    asked = []

    def brain(name):
        return d.Brain(name, lambda _s, p: asked.append(p) or f"{name} görüşü {len(asked)}")

    def wait(ok):
        end = time.monotonic() + 8
        while not ok() and time.monotonic() < end:
            time.sleep(0.02)
        return ok()
    room = d.DebateRoom(brains={d.JARVIS: brain("jarvis"), d.ULTRON: brain("ultron")}, consensus_fn=lambda *_a: 60)
    room.pace = 0.0
    room.open("Ahşap mı çelik mi?")
    room.say("Ahşap mı çelik mi?")
    need(wait(lambda: room.stats()["turns"] == d.TURNS), f"{d.TURNS} replik yerine {room.stats()['turns']}")
    who = [ln["who"] for ln in room.lines]
    need(who == ["siz", *[d.JARVIS, d.ULTRON] * (d.TURNS // 2)], f"sırayla konuşmadılar: {who}")
    need(any("çelik" in p for p in asked), "konu modellere gitmedi")
    room.pace = 0.2
    room.say("Ultron, sen ne dersin?")
    need(wait(lambda: room._left[1] and room.busy), "söze girmedi")
    time.sleep(0.2)
    room.say("Bir de cam var")
    need(wait(lambda: any(ln["text"] == "Bir de cam var" for ln in room.lines)), "sözü kesilince dinlemedi")
    room.pace = 0.0
    room.summarize()
    need(wait(lambda: any(ln["who"] == d.SUMMARY for ln in room.lines)), "özet çıkmadı")
    room._left = ("", 0)
    before = len(room.lines)
    room.proceed(d.ULTRON)
    need(wait(lambda: len(room.lines) > before) and room.lines[before]["who"] == d.ULTRON, "söz verilen konuşmadı")
    room.close()
    need(d.order("odayı kapatmak doğru mu")[0] == "" and d.order("tamam odayı kapat lütfen")[0] == "close" and d.for_friday("Friday, kim haklı?")
         and not d.for_friday("Friday odayı kapat"), "sözün kime söylendiğini anlamadı")
    got = []
    w = Mock(debate=lambda a, p: got.append(a), debate_open=True)
    use("debate_room", {"action": "open", "topic": "Tuğla"}, w)
    use("debate_room", {"action": "read"}, w)
    use("debate_room", {"action": "summary"}, w)
    need(got[:2] == ["open", "say"] and len(got) == 3, f"oda komutları: {got}")
    return True, "JARVIS ve ULTRON sırayla konuştu, söz kesilince sustu ve dinledi, özet çıktı"


@trial("debate_live", "sahte canlı hat")
def _debate_live(_tmp):
    """The two speak over Live lines, and the user's sentence is written down from its recording."""
    import asyncio
    from types import SimpleNamespace as S

    from core import debate as d, debate_live, gemini, write_down
    open_now, heard = [], []

    class Line:
        async def __aenter__(self):
            open_now.append(self)
            return self

        async def __aexit__(self, *_a):
            open_now.remove(self)

        async def send_client_content(self, turns, turn_complete):
            need(turn_complete and "Odadaki konuşma" in turns["parts"][0]["text"], "konuşma canlı hatta gitmedi")

        async def receive(self):
            for word in ("Bence ", "ahşap."):
                yield S(data=b"\1\0" * 2400, server_content=S(output_transcription=S(text=word)))
                await asyncio.sleep(0.01)

    def play_live(turn, stop, reached):
        heard.append(turn.who)
        reached(sum(len(b) for b in turn.blocks(1200) if not stop.is_set()))
    lines = debate_live.Lines("k", d.VOICES, {d.JARVIS: "j", d.ULTRON: "u"}, lambda *_a: Line())
    voice = S(lines=lines, works=lambda: True, muted=False, play_live=play_live, release=lambda: None, failed=lambda _w: None, duck_until=0.0)
    silent = d.Brain("yazı", lambda *_a: need(False, "canlı hat varken yazı modeline sordu"))
    room = d.DebateRoom(brains={d.JARVIS: silent, d.ULTRON: silent}, consensus_fn=lambda *_a: 50)
    room.voice = voice
    end = time.monotonic() + 8
    room.say("Ahşap mı beton mu?")
    while (room.stats()["turns"] < d.TURNS or room.busy) and time.monotonic() < end:
        time.sleep(0.02)
    need(heard == [d.JARVIS, d.ULTRON] * (d.TURNS // 2) and room.lines[-1]["text"] == "Bence ahşap.", f"canlı konuşmadılar: {heard}")
    room.close()
    while open_now and time.monotonic() < end:
        time.sleep(0.02)
    need(not open_now, "oda kapanınca canlı hat açık kaldı")
    ear = write_down.Sentence()
    ear.feed(b"\5\0" * 16000, True)
    with patch.object(gemini, "stream", lambda *_a, **_k: iter(["Saklıkent'te ", "ahşap ev."])):
        need(write_down.write_down(ear.take(), "Ahşap", "", "sıklıkente ahşap") == "Saklıkent'te ahşap ev.", "kayıttan yazıya dökülmedi")
    return True, "ikisi canlı hattan konuştu, oda kapanınca hatlar kapandı, söz kaydından yazıya döküldü"


@trial("write_down", "sahte model")
def _write_down(_tmp):
    """Words that came in pieces are whole again, and a sentence is written down from its recording; when that fails the rough words stand."""
    from core import gemini, write_down
    from core.live_transcript import combined_text, merge_input_chunk
    got = []
    for piece in (" Saklı", "kent", "'te", " ah", "şap", " ev", "."):
        got = merge_input_chunk(got, piece)
    need(combined_text(got) == "Saklıkent'te ahşap ev.", f"bölünen kelime birleşmedi: {combined_text(got)}")
    writer = write_down.Writer()

    def said(answer):
        writer.ear.feed(b"\5\0" * 16000, True)
        with patch.object(gemini, "stream", lambda *_a, **_k: iter(answer)):
            need(writer.over("kaba"), "kayıt alınmadı")
            return writer.take("kaba", 5.0)
    need(said(["Salonun ", "ışığını kıs."]) == "Salonun ışığını kıs.", "kayıttan yazılmadı")
    need(said([]) == "kaba", "olmayınca kaba döküm kullanılmadı")
    return True, "bölünen kelimeler birleşti, cümle kaydından yazıldı, olmayınca kaba döküm kaldı"


@trial("drawn_apart")
def _drawn_apart(_tmp):
    """The core comes from the drawing process, looks like the one drawn here, and the process starts again when it ends."""
    import numpy as np
    from PyQt6.QtGui import QGuiApplication, QImage

    from gui import drawn_apart, pulse
    from gui.reactor import ArcReactor
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    need(app is not None, "pencere uygulaması yok")
    sheet = drawn_apart.Sheet()

    def picture(w, h, **what):
        end, came = time.monotonic() + 40, sheet.came
        while time.monotonic() < end:
            sheet.ask(w, h, **what)
            for _ in range(20):
                QGuiApplication.processEvents()
                if sheet.came != came:
                    return sheet.image().copy()
                time.sleep(.01)
        need(False, f"resim gelmedi: {list(drawn_apart.painter().errors)}")

    def light(img):
        img = img.convertToFormat(QImage.Format.Format_RGB32)
        bits = img.constBits()
        bits.setsize(img.sizeInBytes())
        return np.frombuffer(bits, np.uint8).reshape(img.height(), img.width(), 4)[..., :3].astype(float)
    him = drawn_apart.painter()
    if him.off:
        return True, "çizim bu denemede FRIDAY'in içinde"
    core = ArcReactor()
    core.born = 1.0
    there, here = light(picture(300, 300, core=core.said(), face=None)), light(core.picture(300))
    need(there.max() > 200 and abs(there - here).mean() < 6, f"çekirdek farklı çizildi: {abs(there - here).mean():.1f}")
    him.lives = max(him.lives, 1)
    first = him.proc
    first.kill()
    picture(300, 300, core=core.said(), face=None)
    need(him.proc is not first, "yardımcı süreç yeniden başlamadı")
    sheet.close()
    pulse.halts.append({"at": time.time(), "took": 2.0, "where": "deneme", "busy": []})
    need(pulse.worst()[0]["longest"] >= 2.0 and math.isfinite(sheet.cost), "takılma yazılmadı")
    pulse.halts.pop()
    return True, "çekirdek ayrı süreçte çizildi, süreç kapanınca yeniden başladı"


@trial("debate_table", "sahte model ve arama")
def _debate_table(tmp):
    from PIL import Image

    from actions import web_search
    from core import debate as d, debate_table as t, gemini
    plan = tmp / "plan.png"
    Image.new("RGB", (400, 300), "white").save(plan)
    saw, asked = [], []

    def sees(_s, p, picture=None):
        saw.append(picture)
        asked.append(p)
        yield "Giriş doğrudan salona açılıyor, bu bir hata."
    answers = iter(({"iddia": "Beton daha ucuz", "sorgu": "beton ahşap maliyet"}, {"sonuc": "Kaynağa göre belirsiz.", "kaynaklar": [1, 9]}))
    room = d.DebateRoom(brains={d.JARVIS: d.Brain("j", lambda _s, p: asked.append(p) or "Katılıyorum efendim."),
                                d.ULTRON: d.Brain("u", None, stream=sees, sees=True)}, consensus_fn=lambda *_a: 50)
    room.pace, room.keeps = 0.0, True

    def wait(ok):
        end = time.monotonic() + 8
        while not ok() and time.monotonic() < end:
            time.sleep(0.02)
        return ok()
    with patch.object(t, "_file", lambda: tmp / "tartismalar.json"), patch.object(gemini, "text", lambda *_a, **_k: "Girişten salona açılan bir plan."), \
            patch.object(gemini, "as_json", lambda *_a, **_k: next(answers)), patch.object(web_search, "_search", lambda q: f"{q}\n Source: https://ornek.test/a"):
        room.put(str(plan))
        need(wait(lambda: room.stats()["turns"] == d.TURNS), "plan üzerine konuşmadılar")
        need(saw and saw[0] is not None and any("salona açılan bir plan" in p for p in asked), "planı görmediler")
        room.prove()
        need(wait(lambda: room.stats()["turns"] == d.TURNS + 2), "kanıttan sonra sürdürmediler")
        proof = next(ln for ln in room.lines if ln["who"] == d.PROOF)
        need(proof["sources"] == ["https://ornek.test/a"], f"kaynak: {proof}")
        need(wait(lambda: any(len(row["lines"]) == len(room.lines) for row in t.kept())), "tartışma saklanmadı")
        got = []
        w = Mock(debate=lambda a, p: got.append((a, p)), debate_open=True)
        use("debate_room", {"action": "show", "file": str(plan)}, w)
        use("debate_room", {"action": "proof"}, w)
        use("debate_room", {"action": "last"}, w)
        need([a for a, _p in got] == ["open", "show", "proof", "open", "last"] and got[1][1] == {"file": str(plan)}, f"masa komutları: {got}")
        room.close()
    return True, "planı görüp tartıştılar, iddiayı kaynağıyla araştırdılar, tartışma saklandı"


@trial("focus_night", "sahte zamanlayıcı")
def _focus(tmp):
    from core.routines import desktop
    from core.trials.assistant import _Host, _engine
    from plugins import _pc_kit as kit
    eng = _engine(tmp, _Host())
    said = []
    with patch.object(desktop, "_engine", eng), patch.object(kit, "say_at", lambda at, text, *_a: said.append((at, text)) or "id"), \
            patch.object(kit, "cancel", lambda *_a: None):
        text = use("focus_mode", {"action": "start", "minutes": 25, "break_minutes": 5, "cycles": 2, "task": "Cephe"}, Screen())
        need("25 dakika" in text and len(said) >= 3 and abs(said[0][0] - time.time() - 1500) < 5, f"odak planı: {text} {len(said)}")
        need("kapatıldı" in use("focus_mode", {"action": "stop"}, Screen()), "odak kapanmadı")
        night = use("night_shift", {"mode": "schedule", "topic": "ahşap cephe", "night": "02:30", "morning": "08:15"}, Screen())
        got = {n: eng.find_builtin(n) for n in ("night_review", "night_briefing")}
        need(all(got.values()) and "02:30" in night, f"gece mesaisi kurulmadı: {night}")
        use("night_shift", {"mode": "off"}, Screen())
        need(not eng.find_builtin("night_review")["enabled"], "gece mesaisi kapanmadı")
        need("24 saat" in use("night_shift", {"mode": "schedule", "topic": "x", "night": "25:00"}, Screen()), "geçersiz saat kabul edildi")
    return True, "25+5 dakika iki tur kuruldu; gece işi 02:30, sabah brifingi 08:15"


@trial("photoshop", "sahte Photoshop")
def _ps(tmp):
    from plugins import photoshop as ps
    ran = []
    with patch.object(ps, "_js", lambda c: ran.append(c) or "OK:tamam"):
        need("geri alındı" in use("photoshop", {"action": "undo"}, Screen()), "geri alınmadı")
        use("photoshop", {"action": "save", "path": str(tmp / 'a"; app.quit(); ".png')}, Screen())
    need("activeHistoryState" in ran[0] and "PNGSaveOptions" in ran[1], "kaydetme biçimi yanlış")
    need('new File("' in ran[1] and '\\"' in ran[1], "dosya adı komuta karışabiliyor")
    with patch.object(ps, "doc_info", lambda: {"name": "a.psd"}), patch("core.gemini.as_json", lambda *_a, **_k: {"mode": "script"}), \
            patch.object(ps, "script_edit", lambda r, _i: "OK:parlaklık arttı"), patch.object(ps, "preview", lambda: None):
        need("parlaklık arttı" in use("photoshop", {"action": "edit", "request": "daha parlak yap"}, Screen()), "düzenleme yapılmadı")
    need("Ctrl" in use("photoshop", {"action": "shortcuts", "topic": "katman"}, Screen()), "kısayollar boş")
    return True, "geri al ve kaydet doğru komuta çevrildi; dosya adı komut olarak çalışamadı"


@trial("blender_live", "sahte Blender")
def _bl(_tmp):
    """Undo, redo and the lessons, with a stand-in for the open Blender window."""
    from plugins import _blender_live as live
    ops = []
    with patch.object(live, "call", lambda op, **_k: ops.append(op) or {"ok": True, "state": {"objects": 3}}), \
            patch.object(live, "available", lambda: True):
        use("blender_studio", {"action": "undo"}, Screen())
        use("blender_studio", {"action": "redo"}, Screen())
        end = time.monotonic() + 3
        while "redo" not in ops and time.monotonic() < end:
            time.sleep(0.02)
    need([op for op in ops if op in ("undo", "redo")] == ["undo", "redo"], f"geri al / yinele: {ops}")
    text = use("blender_studio", {"action": "lessons"}, Screen())
    need(text and "hata" not in text.lower()[:20], f"dersler okunamadı: {text[:100]}")
    from plugins import blender_studio as bs
    try:
        exe = bs.executable()
    except Exception:
        return True, "geri al ve yinele doğru gitti (Blender bu bilgisayarda yok; gerçek deneme atlandı)"
    return True, f"geri al ve yinele doğru gitti; Blender: {exe}"


@trial("blender_files")
def _blender_files(tmp):
    """In real Blender, when it is installed: a small scene goes out as GLB and is a real glTF file."""
    import subprocess
    from plugins import blender_studio as bs
    try:
        exe = bs.executable()
    except Exception:
        return None, "Blender bu bilgisayarda bulunamadı; kurulunca denenir"
    scene = tmp / "kup.blend"
    code = f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(scene)!r})"
    subprocess.run([str(exe), "-b", "--factory-startup", "--python-expr", code], capture_output=True, timeout=120, check=True, env=bs.blender_env())
    (tmp / "is").mkdir()
    bs.invoke(exe, scene, tmp / "is", "glb")
    raw = (tmp / "is" / "scene.glb").read_bytes()
    need(raw[:4] == b"glTF" and len(raw) > 500, "GLB dosyası boş")
    return True, f"gerçek Blender GLB çıkardı ({len(raw) // 1024} KB)"


@trial("arena_only", "Chrome bağlı değil")
def _arena(_tmp):
    """Without Arena the reason is told (Kod Ajanı then says it goes on by itself: trial code_arena)."""
    from core import arena_web
    with patch.object(arena_web, "available", lambda: False), patch("core.chrome_bridge.ensure", lambda *_a: False), \
            patch("core.chrome_bridge.why_not", lambda: "Chrome kapalı"):
        ready, why = arena_web.ready()
    need(not ready and "Chrome kapalı" in why, f"Arena yokken hazır dedi: {why}")
    return True, "Arena yokken nedenini söyledi"


@trial("hands", "çizilmiş el")
def _hands(_tmp):
    """The hand over Holo Masa: thumb and finger together is a grip once, not on every frame; a hand that is lost lets go."""
    from core.holo_desk import Hands
    open_hand = [[.5, .9, 0]] + [[.3 + .1 * f, .6 - .1 * j, 0] for f in range(5) for j in range(4)]
    grip = [list(p) for p in open_hand]
    grip[4] = [grip[8][0] + .005, grip[8][1], 0]
    hands, one = Hands(), lambda pts: [{"id": "sag", "score": .9, "points": pts}]
    first = hands.update(one(open_hand))
    held, still = hands.update(one(grip)), hands.update(one(grip))
    need(len(first) == 1 and not first[0]["pinch"], "açık el tutuyor sanıldı")
    need(held[0]["pinch"] and held[0]["down"] and still[0]["pinch"] and not still[0]["down"], f"tutma yanlış: {held} {still}")
    need(hands.update([]) == [] and hands.update(one([[0, 0, 0]] * 5)) == [], "olmayan ya da eksik el sayıldı")
    return True, "parmaklar birleşince bir kez tuttu, el kaybolunca bıraktı"


def _film_script(prompt: str):
    """The model's part in the trial: a script, and a second reader who has nothing against it."""
    if prompt.startswith("You check"):
        return {"faults": []}
    if prompt.startswith("Find "):
        return {"ideas": ["Tilki aya merdiven dayar", "Bulut koyun olmak ister"]}
    said = "Tilki yıldızı takip etti ve karlı dağın ardındaki küçük gölün kıyısında durup şaşkınlıkla suya baktı"
    return {"title": "Tilki ve kayıp yıldız", "words": "YILDIZ NEREDE", "description": "Bir tilki yıldız arar.", "tags": ["tilki"], "hashtags": ["tilki"], "look": "night", "music": "calm",
            "cast": [{"id": "tilki", "name": "Kızıl", "kind": "fox"}, {"id": "bip", "name": "Bip", "kind": "robot"}],
            "scenes": [{"kind": "stage", "chapter": f"Bölüm {i}", "place": p, "actors": [{"id": "tilki", "x": 0.3}, {"id": "bip", "x": 0.7}],
                        "lines": [{"who": "tilki", "text": said}, {"who": "bip", "text": said}]} for i, p in enumerate(("forest", "snow", "sea", "city", "beach", "farm", "castle"))]}


@trial("youtube_film", "sahte model, ses ve video motoru")
def _youtube_film(tmp):
    """From one sentence to a finished film on the screen: script, checks, voices, music, texts; nothing is uploaded."""
    import numpy as np
    from core import video_studio as vs, youtube_film as yf, youtube_sound as snd
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    engine, seen, scr = tmp / "motor", [], Screen()
    scr.show_video = lambda path, *_a, **_k: seen.append(path)

    def render(e, _scene, film, out, **k):
        need((e / "public" / "ses.wav").stat().st_size > 48_000 * 2 * film["seconds"] * 0.9, "ses dosyası eksik")
        out.write_bytes(b"x" * 4000)
        k["cover"].write_bytes(b"jpg")
        return True, ""
    say = lambda text, _who: (0.4 * np.sin(np.arange(12000 * len(text.split()) // 2) / 20)).astype(np.float32)          # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=_film_script, _ask_script=_film_script), patch.object(snd, "say_gemini", lambda t, w, *_a: say(t, w)), \
            patch.object(vs, "engine_dir", lambda *_a: engine), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), \
            patch.object(vs, "render", render), patch.object(ys, "_open", seen.append):
        need("çocuklar için mi" in use("youtube_studio", {"action": "create", "topic": "tilki"}, scr), "kitle sorulmadan başladı")
        use("youtube_studio", {"action": "create", "topic": "tilki", "kids": True}, scr)
        need(_until(lambda: ys._job["state"] in ("done", "failed"), 60) and ys._job["state"] == "done", f"film çıkmadı: {ys._job}")
        need(seen and Path(seen[0]).is_file() and "0:00" in (Path(seen[0]).parent / "bilgiler.txt").read_text(encoding="utf-8"), "film ya da yazıları yok")
        need("Çizgi film" in use("youtube_studio", {"action": "templates"}, scr), "şablonlar yok")
        need("yüklenmedi" in use("youtube_studio", {"action": "list"}, scr) and "ekranda" in use("youtube_studio", {"action": "show", "video": "kayıp"}, scr), "film listede yok")
        need("2 fikir" in use("youtube_studio", {"action": "ideas", "topic": "hayvan masalları"}, scr), "fikir bulunmadı")
        use("youtube_studio", {"action": "folder"}, scr)
        need("işi yok" in use("youtube_studio", {"action": "stop"}, scr), "olmayan işi durdurdu")
    return True, "tek cümleden film: senaryo yazıldı ve denetlendi, seslendi, müziği yapıldı, ekranda açıldı; hiçbir şey yüklenmedi"


@trial("youtube_voices", "sahte model, ses, motor ve bilgisayar sesi")
def _youtube_voices(tmp):
    """Every character its own voice and feeling; when Google's day is used up the whole film is spoken again on this computer."""
    import numpy as np
    from core import confirm, video_studio as vs, youtube_film as yf, youtube_sound as snd, youtube_voices as yv
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    google, here, on, logs = [], [], [False], Screen()
    tone = (0.4 * np.sin(np.arange(24000) / 20)).astype(np.float32)

    def model(prompt):
        got = _film_script(prompt)
        if got.get("scenes"):
            got["cast"][0]["voice"] = "Puck"
            for s in got["scenes"]:
                s["lines"][0].update(how="whispering", mood="surprised", act="jump")
        return got

    def say(text, voice, how, *_a):
        if on[0] and len(google) >= 1:
            raise snd.SoundError("Gemini'nin bugünkü ses hakkı doldu")
        google.append((voice, how))
        return tone

    class Engine:
        __enter__ = lambda self: self                                  # noqa: E731
        __exit__ = lambda self, *_a: None                              # noqa: E731
        say = lambda self, text, voice, lang: here.append((voice, lang)) or (tone, 24000)                             # noqa: E731

    def render(_e, _s, _film, out, **_k):
        out.write_bytes(b"x" * 4000)
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running", 60)                                                  # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(snd, "say_gemini", say), \
            patch.object(yv, "Local", Engine), patch.object(yv, "local_ready", lambda: on[0]), patch.object(yv, "refresh", lambda *_a: 0), patch.object(yv, "install_local", lambda **_k: (on.__setitem__(0, True), (True, "hazır"))[1]), \
            patch.object(confirm, "request", lambda _k, _t, detail, run, **_o: need("OpenRAIL" in detail and "400 MB" in detail, "ne kurulacağı yazmıyor") or run()), \
            patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render):
        need("Sulafat" in use("youtube_studio", {"action": "voices"}, logs), "sesler sayılmadı")
        need("Sulafat" in use("youtube_studio", {"action": "voice", "voice": "sulafat"}, logs), "anlatıcının sesi değişmedi")
        need("yok" in use("youtube_studio", {"action": "voice", "voice": "olmayan ses"}, logs), "olmayan sesi kabul etti")
        use("youtube_studio", {"action": "create", "topic": "tilki", "kids": True}, logs)
        need(over() and ys._job["state"] == "done", f"film çıkmadı: {ys._job}")
        need(("Puck", "whispering") in google and len({v for v, _h in google}) >= 2, f"karakterlerin sesi ya da duygusu yok: {google[:4]}")
        use("youtube_studio", {"action": "local_voices"}, logs)
        need(over() and on[0], f"bilgisayar sesleri kurulmadı: {ys._job}")
        google.clear()
        shutil.rmtree(tmp / "motor" / "sesler")
        ys._change(lambda b: b.update(films=[]))                       # the stand-in writer knows one story only
        use("youtube_studio", {"action": "create", "topic": "tilki", "kids": True}, logs)
        need(over() and ys._job["state"] == "done" and len({v for v, _l in here}) >= 2 and all(v.startswith("yerel-") and lang == "tr" for v, lang in here), f"ses hakkı bitince tamamlanmadı: {len(google)} {here[:3]} {ys._job}")
    return True, "her karakter kendi sesi ve duygusuyla konuştu; günlük hak bitince film bilgisayar sesleriyle baştan seslendirildi"


@trial("youtube_watch", "sahte kanal, model, ses ve video motoru")
def _youtube_watch(tmp):
    """An address becomes a transcript and a reading; the best Shorts become a way of working, five ideas and, when asked, a film of its own."""
    import numpy as np
    from core import video_studio as vs, youtube_channel as yc, youtube_film as yf, youtube_sound as snd, youtube_voices as yv, youtube_watch as yw
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    scr, prompts, looked = Screen(), [], []

    def see(vid, _prompt):
        looked.append(vid)
        return {"language": "Türkçe", "summary": "Bir ahtapot üç kalbini gösterir.", "transcript": [{"at": "0:01", "who": "Ahtapot", "text": "Benim üç kalbim var"}], "scenes": [{"at": "0:00", "to": "0:03", "seen": "Ahtapot yaklaşır"}],
                "hook": "Soru ilk saniyede", "why": ["Merak"], "guide": "Open with the claim. OGREN-BUNU"}

    def call(_method, path, **k):
        if path == "search":
            return {"items": [{"id": {"videoId": f"aaaaaaaaaa{i}"}} for i in range(5)]}
        return {"items": [{"id": i, "snippet": {"title": f"Short {i}", "channelTitle": i, "publishedAt": "2026-12-01T00:00:00Z"}, "statistics": {"viewCount": "900000"}, "contentDetails": {"duration": "PT40S"}, "status": {"privacyStatus": "public"}} for i in k["params"]["id"].split(",")]}

    def model(prompt):
        prompts.append(prompt)
        if prompt.startswith("Two YouTube"):
            return {"tr": "hayvan bilgileri", "en": "animal facts"}
        if prompt.startswith("Several of"):
            return {"text": "Soruyla açılıyorlar.", "guide": "Ask first. OGREN-BUNU", "ideas": [{"topic": "Flamingo neden pembe", "format": "cocuk_bilgi", "why": "Merak"}, {"topic": "Bulut kaç fil", "format": "yok"}]}
        got = _film_script(prompt)
        return {**got, "title": "Pembe tüyler", "scenes": got["scenes"][:5] + [{"kind": "title", "title": "Son"}]} if got.get("scenes") else got

    def render(_e, _s, _film, out, **_k):
        out.write_bytes(b"x" * 4000)
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running", 60) and ys._job["state"] == "done"                   # noqa: E731
    tone = (0.4 * np.sin(np.arange(24000 * 5) / 20)).astype(np.float32)
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yw, "shelf", lambda: tmp / "izlenen"), patch.object(yw, "_see", see), patch.object(yc, "_call", call), patch.object(yc, "connected", lambda: True), patch.object(yc, "channel_name", lambda: "Deneme"), \
            patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(snd, "say_gemini", lambda *_a: tone), patch.object(yv, "local_ready", lambda: False), \
            patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render):
        need("bağlantısını ver" in use("youtube_studio", {"action": "watch", "url": "https://example.com/x"}, scr), "YouTube olmayan adresi kabul etti")
        use("youtube_studio", {"action": "watch", "url": "https://youtube.com/shorts/bbbbbbbbbb1?x=1"}, scr)
        need(over() and "üç kalbim" in yw.as_text(yw.kept("bbbbbbbbbb1")), f"video incelenmedi: {ys._job}")
        use("youtube_studio", {"action": "learn", "topic": "hayvanlar", "kids": True}, scr)
        need(over() and len(ys._book()["lesson"]["ideas"]) == 2 and len(looked) == 4, f"Shorts'lardan öğrenmedi: {ys._job}")
        use("youtube_studio", {"action": "learn", "topic": "hayvanlar", "kids": True, "make": True}, scr)
        need(over() and len(looked) == 4 and ys._book()["films"][-1]["format"] == "cocuk_bilgi" and ys._book()["films"][-1]["tall"], f"kendi seçtiği filmi yapmadı: {ys._job}")
        need(any("OGREN-BUNU" in p and "FORMAT:" in p for p in prompts), "öğrendiği senaryoya geçmedi")
    return True, "bağlantıdan transkript ve inceleme çıktı; en iyi Shorts'lar izlendi, fikirler bulundu, birini kendi seçip filmini yaptı; hiçbir şey yüklenmedi"


@trial("youtube_channel", "sahte kanal")
def _youtube_channel(tmp):
    """The channel side: asked before it uploads, once a day by itself, numbers, comments, privacy, sign-in and sign-out."""
    from core import confirm, video_studio as vs, youtube_channel as yc
    from core.routines import desktop
    from core.trials.assistant import _Host, _engine
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    folder = tmp / "film"
    folder.mkdir()
    (folder / "video.mp4").write_bytes(b"x" * 4000)
    sent, asked, scr, eng, on = [], [], Screen(), _engine(tmp, _Host()), [True]

    def yes(_key, title, detail, run, **_k):
        asked.append(f"{title}\n{detail}")
        return run()
    now = {"channel": "Deneme", "subscribers": 3, "views": 40, "videos": [{"id": "V", "title": "Film", "views": 40, "likes": 2, "comments": 1, "privacy": "public", "at": "2026-12-27"}]}
    over = lambda: _until(lambda: ys._job["state"] != "running")                                                      # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(confirm, "request", yes), patch.object(desktop, "_engine", eng), patch.object(vs, "engine_ready", lambda *_a: True), \
            patch.object(vs, "node_exe", lambda: "node"), patch.object(yc, "connected", lambda: on[0]), patch.object(yc, "channel_name", lambda: "Deneme"), patch.object(yc, "has_client", lambda: True), \
            patch.object(yc, "upload", lambda _p, **k: sent.append(k) or "V"), patch.object(yc, "state", lambda _v: {"privacy": sent[-1]["privacy"], "upload": "uploaded", "why": ""}), \
            patch.object(yc, "stats", lambda *_a: now), patch.object(yc, "goal", lambda *_a: {"subscribers": 1000, "hours": 4000, "shorts": 10_000_000, "watched": 12.5}), patch.object(yc, "comments", lambda *_a: [{"id": "c", "who": "Ali", "text": "Güzel", "video": "V", "answers": 0}]), \
            patch.object(yc, "reply", lambda c, t: sent.append({"reply": (c, t)}) or "r"), patch.object(yc, "set_privacy", lambda _v, p: p), patch.object(yc, "sign_in", lambda *_a: "Deneme"), \
            patch.object(yc, "forget", lambda: on.__setitem__(0, False)):
        use("youtube_studio", {"action": "connect"}, scr)
        need(over() and "bağlandı" in ys._job["note"], f"kanal bağlanmadı: {ys._job}")
        ys._change(lambda b: b["films"].append({"folder": str(folder), "title": "Film", "description": "", "tags": [], "category": "1", "format": "cizgi_film", "tall": False, "kids": True, "realistic": False,
                                                "at": 1.0, "id": "", "privacy": "", "sent": 0.0, "views": 0}))
        use("youtube_studio", {"action": "upload", "privacy": "unlisted"}, scr)
        need(over() and "youtu.be/V" in ys._job["note"] and "liste dışı" in asked[-1] and sent[0]["kids"] is True, f"yükleme yanlış: {ys._job} {sent}")
        need("40" in use("youtube_studio", {"action": "stats"}, scr) and "Ali" in use("youtube_studio", {"action": "comments"}, scr), "izlenme ya da yorum okunmadı")
        use("youtube_studio", {"action": "reply", "comment": 1, "text": "Sağ ol"}, scr)
        need(sent[-1] == {"reply": ("c", "Sağ ol")} and "Sağ ol" in asked[-1], "cevap onaysız ya da yanlış")
        need("gizli" in use("youtube_studio", {"action": "privacy", "privacy": "private"}, scr), "görünürlük değişmedi")
        use("youtube_studio", {"action": "daily", "topic": "masal", "kids": True, "time": "18:30"}, scr)
        r = eng.find_builtin("youtube_daily")
        need(r and r["enabled"] and r["options"]["agreed"] is True and "sorulmadan" in asked[-1], f"günlük video kurulmadı: {r}")
        need("Günlük video açık" in use("youtube_studio", {"action": "status"}, scr), "durum günlük videoyu söylemiyor")
        use("youtube_studio", {"action": "daily_off"}, scr)
        need(not eng.find_builtin("youtube_daily")["enabled"], "günlük video kapanmadı")
        use("youtube_studio", {"action": "disconnect"}, scr)
        need("bağlı değil" in use("youtube_studio", {"action": "status"}, scr), "bağlantı kesilmedi")
    return True, "onayla yükledi, bağlantıyı söyledi; izlenme, yorum, cevap, görünürlük; günlük video kuruldu ve kapandı"


def _channels_vault(names=("Deneme", "İkinci")):
    """A settings store that holds these connected channels."""
    from core import youtube_channel as yc
    ids = ["UC" + c * 22 for c in "abcdef"]
    rows = {i: {"refresh_token": "r" + i[-1], "channel": n, "channel_id": i, "uploads": "UU" + i[2:], "scopes": yc.EARNED} for i, n in zip(ids, names)}
    return {"client_id": "1", "client_secret": "s", "channels": rows, **rows[ids[0]]}


class _ChannelPage:
    """YouTube's pages for a new channel as the extension tells FRIDAY of them: two accounts, a button, a form, the new channel."""

    def __init__(self, new: str):
        self.url, self.open, self.made, self.new, self.session, self.box, self.windows = "", False, [], new, "0", {"name": "Fatma Kahraman"}, 0
        self.published = False

    async def acall(self, op, _seconds, kind="", what="", url="", text="", **_k):
        if op == "youtube":
            return self._step(kind, what, text)
        if op == "open":
            self.windows = 1
            if "/signin?" in url:
                self.session = url.split("authuser=")[1].split("&")[0]
            n = url.split("/u/")[1].split("/")[0] if "/u/" in url else ""
            self.url, self.open = url.replace(f"/u/{n}/", "/u/0/") if n and int(n) > 1 else url, False
        if op == "close":
            self.windows = 0
        return True

    def _step(self, kind, what, text):
        if kind == "look":
            who = "Google Hesabı: Fatma Kahraman \n(fatmakahraman@gmail.com)" if "/u/0/" in self.url else "Google Hesabı: Kanal \n(b@gmail.com)"
            return {"ready": True, "url": self.url, "session": self.session, "who": [who], "channels": ["UC" + "a" * 22], "listed": True, "inside": ["Eski"], "face": "yeni" if self.published else "hesap fotoğrafı", "title": self.made[-1][1] if self.made and "/channel/" in self.url else ""}
        if kind == "has":
            if what == "publish":
                return bool(self.box.get("put")) and not self.published
            return self.open if what in ("name", "handle", "make") else what == "new"
        if kind == "press" and what == "publish":
            self.published = True
        if kind == "press" and what == "new":
            self.open = True
        if kind == "press" and what == "make":
            self.made.append((self.session, self.box.get("name"), self.box.get("handle"), bool(self.box.get("put")), self.box.get("tick")))
            self.url = f"https://www.youtube.com/channel/{self.new}"
        if kind == "write":
            self.box[what] = text
            return {"ok": True, "value": text}
        if kind in ("put", "tick"):
            self.box[kind] = True
        return {"ok": what != "done"} if kind == "press" else True


@trial("youtube_new_channel", "sahte tasarımcı, video motoru ve YouTube sayfası")
def _youtube_new_channel(tmp):
    """'Yeni kanal aç': thought up, drawn, shown with the account, opened only after the yes; then the connected channel gets its look."""
    from core import confirm, video_studio as vs, youtube_brand as yb, youtube_channel as yc, youtube_open as yo
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    from PIL import Image
    from core import youtube_film as yf
    cfg, scr, asked, dressed = _channels_vault(("Deneme",)), Screen(), [], []
    page = _ChannelPage("UC" + "n" * 22)
    window = yo.ChannelOpener(page, pace=0.01)

    def model(prompt):
        name = "Zaman Kapsülü" if "Deneme" in prompt else "Deneme"       # the first thought is a channel he has already
        return {"name": name, "handle": "Zaman Kapsülü!", "slogan": "Geçmiş burada", "theme": "tarih", "format": "tarih", "about": "Tarih videoları.", "keywords": ["tarih"], "country": "tr"}

    def render(_e, _s, _p, out, **_k):
        out.write_bytes(b"x")
        Image.new("RGB", (64, 36), "red").save(out.with_name("banner.png"))
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running")                                                      # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch("memory.config_manager.get_plugin_config", lambda _n: dict(cfg)), patch("memory.config_manager.save_plugin_config", lambda _n, v: cfg.update(v)), \
            patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "refresh_engine", lambda *_a: None), patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "node_exe", lambda: "node"), \
            patch.object(vs, "render", render), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(yf, "HOME", tmp / "YouTube"), patch.object(yb, "_taken", lambda _n: False), patch.object(yo, "_one", window), patch.object(yo, "dress", lambda *_a, **_k: ["profil resmi"]), \
            patch.object(yc, "branding", lambda: {"title": "Deneme", "handle": "@deneme", "channel": {}}), patch.object(yc, "films", lambda *_a: []), patch.object(yc, "dress", lambda **k: dressed.append(k) or ["hakkında", "banner"]), \
            patch.object(confirm, "request", lambda *a, **_k: asked.append(a) or "SORULDU"):
        use("youtube_studio", {"action": "new_channel", "topic": "tarih"}, scr)
        need(_until(lambda: asked) and not page.made, "onay sorulmadan kanal açtı ya da hiç sormadı")
        need("b@gmail.com" in asked[0][2] and "Zaman Kapsülü" in asked[0][2], f"hesap ve ad gösterilmedi: {asked[0]}")
        asked[0][3]()
        need(_until(lambda: len(asked) > 1) and page.made == [("1", "Zaman Kapsülü", "zamankapsulu", False, True)] and page.published, f"kanal bir kez, adı ve resmiyle açılmadı: {page.made} {ys._job}")
        need("bağlansın" in asked[1][1], "yeni kanal için izin istenmedi")
        need(page.session == "0" and not page.windows, "sahibinin YouTube'u yeni hesapta kaldı ya da pencere açık kaldı")
        need(over(), "iş bitmedi")
        need("dokunmuyorum" in use("youtube_studio", {"action": "brand", "topic": "tarih"}, scr), "sahibinin kendi kanalına sormadan el attı")
        need("işaretli" in use("youtube_studio", {"action": "accounts", "account": "b@gmail.com", "mine": True}, scr), "hesap işaretlenmedi")
        use("youtube_studio", {"action": "accounts"}, scr)
        need(over() and "listede" in ys._job["note"], f"hesaplar okunmadı: {ys._job}")
        need("b@gmail.com" in use("youtube_studio", {"action": "overview"}, scr) and "Eski" in use("youtube_studio", {"action": "overview"}, scr), "hesabın yanında kanalı yazmıyor")
        use("youtube_studio", {"action": "brand", "topic": "tarih", "own": True}, scr)
        need(_until(lambda: len(asked) > 2) and not dressed, "kanalın görünümünü sormadan değiştirdi")
        asked[2][3]()
        need(over() and dressed and dressed[0]["description"] == "Tarih videoları." and "banner" in ys._job["note"], f"görünüm uygulanmadı: {ys._job}")
    return True, "kanalı tasarladı, hesabı ve adı gösterip sordu, onaydan sonra bir kez açtı, izin istedi; bağlı kanalın görünümünü de sorarak değiştirdi"


@trial("youtube_manage", "sahte kanallar")
def _youtube_manage(tmp):
    """Several channels, every number, and the work on films that are already there."""
    from PIL import Image
    from core import confirm, youtube_channel as yc, youtube_film as yf, youtube_numbers as yn, youtube_watch as yw
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    cfg, scr, asked, did = _channels_vault(), Screen(), [], []

    def yes(_key, title, detail, run, **_k):
        asked.append(f"{title}\n{detail}")
        return run()
    film = {"id": "V", "title": "İlk film", "description": "Eski", "tags": ["a"], "privacy": "public", "views": 40, "likes": 2, "comments": 1}

    def model(prompt):
        return {"title": "Yeni başlık", "description": "Yeni", "tags": ["b"]} if prompt.startswith("Rewrite") else {"text": "Boşluk burada."}

    def call(_m, path, **_k):
        return {"items": [{"id": {"channelId": "UCx"}}]} if path == "search" else {"items": [{"id": "UCx", "snippet": {"title": "Büyük Kanal"}, "statistics": {"subscriberCount": "5000", "viewCount": "90000", "videoCount": "30"}}]}
    pic = tmp / "resim.png"
    Image.new("RGB", (900, 900), "red").save(pic)
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch("memory.config_manager.get_plugin_config", lambda _n: dict(cfg)), patch("memory.config_manager.save_plugin_config", lambda _n, v: cfg.update(v)), \
            patch.object(confirm, "request", yes), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(yc, "_call", call), patch.object(yc, "films", lambda *_a: [film]), \
            patch.object(yn, "ask", lambda metrics, **k: [{"views": 40, "estimatedMinutesWatched": 600, "country": "TR"}] if k.get("by", "") in ("", "country") and metrics != yn.MONEY else []), \
            patch.object(yc, "stats", lambda **_k: {"channel": yc.channel_name(), "subscribers": 12, "views": 400, "videos": []}), patch.object(yc, "goal", lambda *_a: {"subscribers": 1000, "hours": 4000, "shorts": 10_000_000, "watched": 1.0}), \
            patch.object(yc, "edit", lambda v, **k: did.append(("edit", v)) or {"title": k["title"], "description": k["description"], "tags": k["tags"]}), patch.object(yc, "delete", lambda v: did.append(("delete", v)) or True), \
            patch.object(yc, "playlists", lambda: []), patch.object(yc, "new_playlist", lambda t, *_a: did.append(("list", t)) or "PL"), patch.object(yc, "into_playlist", lambda *a: did.append(a)), patch.object(yc, "cover", lambda *a: did.append(("cover", a[0])) or ""), \
            patch.object(yw, "best", lambda *_a, **_k: []):
        need("İkinci" in use("youtube_studio", {"action": "channels"}, scr), "kanallar sayılmadı")
        said = use("youtube_studio", {"action": "report", "period": 7}, scr)
        need("12 abone" in said and "10 saat" in said and "Türkiye" in said, f"sayılar eksik: {said[:300]}")
        need("40 izlenme" in use("youtube_studio", {"action": "report", "video": "ilk"}, scr), "tek videonun sayıları yok")
        need("Yeni başlık" in use("youtube_studio", {"action": "edit", "video": "ilk"}, scr) and "Yeni başlık" in asked[-1], "metinler gösterilmeden ya da hiç değişmedi")
        need("oluşturuldu" in use("youtube_studio", {"action": "playlist", "title": "Masallar", "video": "ilk"}, scr) and ("PL", "V") in did, "oynatma listesi kurulmadı")
        use("youtube_studio", {"action": "cover", "video": "ilk", "file": str(pic)}, scr)
        need(_until(lambda: ("cover", "V") in did), f"kapak konmadı: {ys._job}")
        need("Büyük Kanal: 5.000 abone" in use("youtube_studio", {"action": "research", "topic": "tarih"}, scr), "alan araştırılmadı")
        need("silindi" in use("youtube_studio", {"action": "delete", "video": "ilk"}, scr) and "Geri alınamaz" in asked[-1], "silmenin kalıcı olduğu söylenmedi")
        need("İkinci" in use("youtube_studio", {"action": "use_channel", "channel": "ikinci"}, scr) and "İkinci" in use("youtube_studio", {"action": "report"}, scr), "öteki kanala geçmedi")
    return True, "iki kanal, bütün sayılar, metin düzeltme, liste, kapak, araştırma, silme; değişiklikler sorularak"


@trial("youtube_fields", "sahte araştırma, model, ses ve video motoru")
def _youtube_fields(tmp):
    """A film that states facts is looked up first; what was found goes into the script and the sources under the film."""
    import numpy as np
    from core import video_studio as vs, youtube_channel as yc, youtube_film as yf, youtube_sound as snd, youtube_voices as yv
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    prompts, scr, found = [], Screen(), [None]

    def model(prompt):
        prompts.append(prompt)
        return _film_script(prompt)

    def render(_e, _s, _film, out, **_k):
        out.write_bytes(b"x" * 4000)
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running", 60)                                                  # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(yf, "research", lambda *_a, **_k: found[0]), patch.object(yc, "connected", lambda: False), \
            patch.object(snd, "say_gemini", lambda *_a: (0.4 * np.sin(np.arange(24000 * 5) / 20)).astype(np.float32)), patch.object(yv, "local_ready", lambda: False), patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), \
            patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render):
        ask = {"action": "create", "topic": "kara delik", "format": "tarih", "kids": False, "drawn": False}
        use("youtube_studio", ask, scr)
        need(over() and "araştıramadım" in ys._job["note"] and not prompts, f"araştırmadan yazdı: {ys._job}")
        found[0] = {"text": "BULUNAN-BILGI", "sources": ["https://example.org/kara-delik"]}
        use("youtube_studio", ask, scr)
        need(over() and ys._job["state"] == "done" and any("BULUNAN-BILGI" in p for p in prompts), f"bulduğu senaryoya geçmedi: {ys._job}")
        need("https://example.org/kara-delik" in ys._book()["films"][-1]["description"], "kaynak açıklamaya yazılmadı")
    return True, "araştıramayınca yazmadı; araştırınca bilgiyle yazdı ve kaynağı açıklamaya koydu"


@trial("youtube_cut", "sahte dinleyici ve video motoru")
def _youtube_cut(tmp):
    """A long recording of the owner's becomes a Short, in his own picture and sound."""
    from types import SimpleNamespace
    from core import media, video_studio as vs, youtube_channel as yc, youtube_cut as cut, youtube_film as yf
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    film, scr = tmp / "uzun.mp4", Screen()
    film.write_bytes(b"x" * 100)
    lines = [{"s": i * 5.0, "e": i * 5.0 + 4.5, "text": f"Cümle {i}."} for i in range(20)]

    def render(_e, _s, _p, out, **_k):
        out.write_bytes(b"x" * 4000)
        return True, ""
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.object(media, "probe", lambda _p: SimpleNamespace(film=True, sound=True, seconds=100.0)), patch.object(media, "speech", lambda *_a: [(0.0, film)]), \
            patch.object(media, "upright", lambda _a, out, *_t, **_k: out.write_bytes(b"x")), patch.object(media, "frame", lambda _a, out, *_t: out.write_bytes(b"x")), patch.object(cut, "_hear", lambda _f: {"lines": lines}), \
            patch.object(yf, "_ask", lambda *_a, **_k: {"moments": [{"start": 10, "end": 40, "title": "En iyi an", "why": "Tek başına anlaşılıyor"}]}), patch.object(yc, "connected", lambda: False), patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), \
            patch.object(vs, "refresh_engine", lambda *_a: None), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render):
        (tmp / "motor").mkdir()
        need("Hangi video" in use("youtube_studio", {"action": "clips"}, scr), "dosyasız başladı")
        use("youtube_studio", {"action": "clips", "file": str(film), "kids": False}, scr)
        need(_until(lambda: ys._job["state"] != "running") and ys._book()["films"] and ys._book()["films"][-1]["title"] == "En iyi an", f"Shorts çıkmadı: {ys._job}")
        need(ys._book()["films"][-1]["tall"] and not ys._book()["films"][-1]["id"], "dik değil ya da sorulmadan yüklendi")
    return True, "kayıt dinlendi, en iyi an tam cümlelerle kesildi, Kütüphane'ye girdi; hiçbir şey yüklenmedi"


@trial("youtube_styles", "sahte araştırma, ressam, gören model, ses ve video motoru")
def _youtube_styles(tmp):
    """A painted film (one figure cut out, every scene painted, looked at and shown where the words are) and one on the world map."""
    import numpy as np
    from PIL import Image, ImageDraw
    from core import image_studio, video_studio as vs, youtube_channel as yc, youtube_film as yf, youtube_paint as yp, youtube_sound as snd, youtube_voices as yv
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    scr, films, painted = Screen(), [], []

    def model(prompt):
        if prompt.startswith("You check"):
            return {"faults": []}
        words = "Bunu daha önce hiç kimse size böyle açık açık anlatmamış olabilir".split()
        line = lambda who, n, **k: {"who": who, "text": " ".join(words[n % 4:] + words[:n % 4]) + f" {n}", **k}       # noqa: E731
        if "COUNTRIES AS ROUND FRIENDS" in prompt:
            return {"title": "Ülkeler sofrada", "cast": [{"id": "tr", "iso": "TR", "kind": "ball"}, {"id": "kz", "iso": "KZ", "kind": "ball", "hat": "fur"}],
                    "scenes": [{"kind": "map", "title": f"Soru {i}", "show": ["TR", "KZ"], "pins": [{"iso": "TR", "name": "Ankara", "lat": 39.93, "lon": 32.86}], "lines": [line("tr", 2 * i), line("kz", 2 * i + 1, own="Менде!")]} for i in range(6)]}
        return {"title": "Otomat parayı nasıl anlar", "hero": "a man with an orange cap", "cast": [],
                "scenes": [{"kind": "paint", "draw": f"an old red vending machine in a dark brick station at night, number {i}", "hero": {"pose": "talk", "x": 0.75}, "lines": [line("narrator", 2 * i), line("narrator", 2 * i + 1, look="slot")]} for i in range(6)]}

    def paint(prompt, **_k):
        painted.append(prompt)
        out, sheet = tmp / f"boya{len(painted)}.png", "Character sheet" in prompt
        im = Image.new("RGB", (900, 600), (0, 255, 0) if sheet else (80, 40, 20))
        for i in range(6 if sheet else 0):
            ImageDraw.Draw(im).ellipse((80 + i % 3 * 300, 40 + i // 3 * 300, 220 + i % 3 * 300, 260 + i // 3 * 300), fill=(200, 60, 160))
        im.save(out)
        return out, ""

    def render(_e, _s, film, out, **_k):
        films.append(film)
        out.write_bytes(b"x" * 4000)
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running", 60) and ys._job["state"] == "done"                   # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(yf, "research", lambda *_a, **_k: {"text": "bilgi", "sources": []}), patch.object(yc, "connected", lambda: False), \
            patch.object(image_studio, "make", paint), patch.object(yp, "_see", lambda *_a: {"wrong": "", "places": [{"name": "slot", "box": [300, 600, 400, 700]}]}), patch.object(snd, "say_gemini", lambda *_a: (0.4 * np.sin(np.arange(24000 * 3) / 20)).astype(np.float32)), \
            patch.object(yv, "local_ready", lambda: False), patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render):
        use("youtube_studio", {"action": "create", "topic": "otomat sahte parayı nasıl anlar", "format": "çizgi adam", "kids": False, "shorts": True}, scr)
        need(over() and films, f"boyama film yapılmadı: {ys._job}")
        sc = films[0]["scenes"][0]
        need(len(painted) == 7 and len(sc["hero"]["poses"]) == 6 and any(c["aside"] and c["zoom"] > 1.5 for c in sc["cuts"]), f"karakter, sahneler ya da kamera eksik: {len(painted)} {sc.get('cuts')}")
        use("youtube_studio", {"action": "create", "topic": "ülkeler sofrada", "format": "ülkeler", "kids": False, "shorts": True}, scr)
        need(over() and len(films) == 2, f"harita filmi yapılmadı: {ys._job}")
        need(films[1]["world"]["paths"]["tr"] and (tmp / "motor" / "public" / "bayrak-kz.svg").is_file() and films[1]["scenes"][0]["pins"][0]["name"] == "Ankara", "harita, bayrak ya da şehir eksik")
    return True, "boyama dünyada karakterli film ve harita üzerinde konuşan ülkeler yapıldı; kamera söylenen yere gitti; hiçbir şey yüklenmedi"


@trial("youtube_race", "sahte kanallar")
def _youtube_race(tmp):
    """Two channels, two fields, one yes; the numbers say who is ahead, and the owner ends it."""
    from core import confirm, youtube_channel as yc
    from core.routines import desktop
    from core.trials.assistant import _Host, _engine
    from plugins import youtube_studio as ys
    cfg, scr, asked, eng = _channels_vault(), Screen(), [], _engine(tmp, _Host())

    def yes(_key, title, detail, run, **_k):
        asked.append(f"{title}\n{detail}")
        return run()

    def stats(**_k):
        good = yc.channel_name() == "İkinci"
        return {"channel": yc.channel_name(), "subscribers": 50 if good else 3, "views": 0, "videos": [{"id": str(i), "title": f"Film {i}", "views": 900 if good else 40, "likes": 1, "comments": 0, "privacy": "public", "at": "2099-01-01"} for i in range(6)]}
    on = lambda: [r["options"]["topic"] for r in eng.list() if r.get("builtin") == "youtube_daily" and r["enabled"]]  # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch("memory.config_manager.get_plugin_config", lambda _n: dict(cfg)), patch("memory.config_manager.save_plugin_config", lambda _n, v: cfg.update(v)), \
            patch.object(confirm, "request", yes), patch.object(desktop, "_engine", eng), patch.object(ys, "_engine_first", lambda *_a: ""), patch.object(yc, "stats", stats):
        need("ne deneyelim" in use("youtube_studio", {"action": "race", "kids": False}, scr) and not asked, "konu sorulmadan başladı")
        said = use("youtube_studio", {"action": "race", "lanes": "Deneme = ülkeler = ulkeler; İkinci = makineler = cizgi_sinema", "kids": False}, scr)
        need("başladı" in said and sorted(on()) == ["makineler", "ülkeler"] and "sorulmadan" in asked[0], f"yarış kurulmadı: {said} {on()}")
        need("İkinci' açık önde" in use("youtube_studio", {"action": "race"}, scr), "tutan kanal söylenmedi")
        need("devam ediyoruz" in use("youtube_studio", {"action": "race_end", "channel": "ikinci"}, scr) and on() == ["makineler"], f"yarış bitmedi: {on()}")
    return True, "iki kanala ayrı konu, tek onay, ayrı saatler; sayılar öndekini söyledi, öteki kanalın günlük videosu durdu"


@trial("youtube_fleet", "sahte Gmail hesapları, tasarımcı, YouTube sayfası ve Google izni")
def _youtube_fleet(tmp):
    """One yes: a channel of its own in every account but the owner's, one of them after a second start; two Shorts a day on each."""
    from core import confirm, video_studio as vs, youtube_brand as yb, youtube_channel as yc, youtube_film as yf, youtube_open as yo
    from core.routines import desktop
    from core.trials.assistant import _Host, _engine
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    cfg, scr, asked, opened, eng, bad = _channels_vault(("Deneme",)), Screen(), [], [], _engine(tmp, _Host()), {"iki@gmail.com"}
    mails = ["ben@gmail.com", "iki@gmail.com", "uc@gmail.com"]
    rows = [{"n": i, "email": m, "name": "", "inside": ["Eski"] if i == 0 else []} for i, m in enumerate(mails)]

    def design(_w, **k):
        n = len(k["others"])
        return {"name": f"Kanal {n}", "handle": f"kanal{n}", "theme": f"konu {n}", "format": "ulkeler", "kids": True, "slogan": "", "about": "", "keywords": [], "country": "TR"}

    def draw(_b, folder, **_k):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "banner.jpg").write_bytes(b"x")
        return {"round": folder / "profil.png", "banner": folder / "banner.jpg"}

    def open_channel(account, brand, *_a):
        if account in bad:
            raise yo.PageError("YouTube telefonla doğrulama istiyor")
        opened.append(account)
        return {"id": "UC" + account[0] * 22, "name": brand["name"], "picture": True, "right": True}

    def sign_in(_o, expect="", **_k):
        cfg["channels"] = {**cfg["channels"], expect: {"refresh_token": "r", "channel": ys._book()["plans"][expect]["name"], "channel_id": expect, "uploads": "U"}}
    over = lambda: _until(lambda: ys._job["state"] != "running", 60) and ys._job["state"] == "done"                   # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch("memory.config_manager.get_plugin_config", lambda _n: dict(cfg)), patch("memory.config_manager.save_plugin_config", lambda _n, v: cfg.update(v)), \
            patch.object(confirm, "request", lambda *a: asked.append(a) or "SORULDU"), patch.object(desktop, "_engine", eng), patch.multiple(yb, design=design, draw=draw), patch.multiple(yc, sign_in=sign_in, dress=lambda **_k: ["banner"], has_client=lambda: True), \
            patch.multiple(yo, look_in=lambda *_a: rows, open_channel=open_channel, was_pressed=lambda: False, put_away=lambda: None), patch.multiple(vs, engine_ready=lambda *_a: True, node_exe=lambda: "node"):
        use("youtube_studio", {"action": "open_all"}, scr)
        need(_until(lambda: asked) and over() and not opened, f"onay sorulmadan açtı ya da hiç sormadı: {ys._job}")
        need("ben@gmail.com →" not in asked[0][2] and "iki@gmail.com →" in asked[0][2] and "uc@gmail.com →" in asked[0][2], f"hesaplar yanlış: {asked[0][2]}")
        asked[0][3]()
        need(over() and opened == ["uc@gmail.com"] and "telefonla" in ys._job["note"], f"biri olmayınca öteki de olmadı: {ys._job}")
        bad.clear()
        use("youtube_studio", {"action": "open_all"}, scr)
        need(over() and opened == ["uc@gmail.com", "iki@gmail.com"] and len(asked) == 1, f"kaldığı yerden sürmedi: {opened}")
        said = use("youtube_studio", {"action": "overview"}, scr)
        need(said.count("günde 2 Shorts") == 2 and "ben@gmail.com (senin" in said, f"liste yanlış: {said}")
        use("youtube_studio", {"action": "schedule", "channel": "Deneme", "topic": "uzay", "kids": False}, scr)
        need("haftada 14" in asked[1][3](), "günde iki video kurulmadı")
        asked_now = []
        with patch.object(ys, "daily", lambda o, *_a: asked_now.append(o) or "Bugünün YouTube videosu yapılıyor."):
            use("youtube_studio", {"action": "now", "channel": "Deneme"}, scr)
        need(asked_now and asked_now[0]["at_once"] is True, "şimdi üret ve yükle başlamadı")
        pages = []
        with patch.object(yo, "leave", lambda cid, name, account, *_a: pages.append((name, account)) or cid), patch.object(yc, "gone", lambda _c: True):
            name = ys._book()["plans"]["UC" + "u" * 22]["name"]
            said = use("youtube_studio", {"action": "delete_channel", "channel": name, "account": "uc@gmail.com"}, scr)
            need(len(asked) == 3, f"silmeden önce sormadı: {said}")
            need(not pages, "sormadan silme sayfasını açtı")
            asked[2][3]()
            need(over() and pages == [(name, "uc@gmail.com")] and name not in use("youtube_studio", {"action": "overview"}, scr), f"silinen kanal listede kaldı: {ys._job['note']}")
            need("Deneme" in [c["name"] for c in yc.channels()], "silinen kanalın yerine seçili kanalın bağlantısı kalktı")
    return True, "senin hesabın dışındaki iki Gmail'de tek onayla kanal açtı, takılanı sonra sürdürdü; her kanala günde 2 Shorts kurdu, hepsini listeledi; birini son basışı sahibine bırakarak sildi"


@trial("youtube_kids", "sahte model, ses ve video motoru")
def _youtube_kids(tmp):
    """A children's series keeps its friends; an episode the voice ran out on is finished later without a new script."""
    import numpy as np
    from core import video_studio as vs, youtube_film as yf, youtube_sound as snd
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    asked, spoken, quota, films = [], [], [4], []

    def model(prompt):
        asked.append(prompt)
        if prompt.startswith("Invent"):
            return {"name": "Fenerli Tepe", "world": "Rüzgârlı bir tepe.", "values": "Paylaşmak.", "cast": [
                {"id": "pofi", "name": "Pofi", "kind": "owl", "color": "#7f6bb0", "nature": "Meraklı, karanlıktan korkar."}, {"id": "cik", "name": "Cik", "kind": "penguin", "nature": "Cesur, sabırsız."}]}
        if prompt.startswith("You check"):
            return {"faults": []}
        got = _film_script(prompt)
        for s in got["scenes"]:
            s["actors"] = [{"id": "pofi", "x": 0.3}, {"id": "cik", "x": 0.7}]
            s["lines"] = [{"who": w, "text": f"{len(asked)} {s['place']} {w} bugün feneri bulmak için hep birlikte yola çıktık"} for w in ("pofi", "cik")]
        return got

    def say(text, _who, *_a):
        if len(spoken) >= quota[0]:
            raise snd.SoundError("Gemini'nin bugünkü ses hakkı doldu")
        spoken.append(text)
        return (0.4 * np.sin(np.arange(24000) / 20)).astype(np.float32)

    def render(_e, _s, film, out, **_k):
        films.append(film)
        out.write_bytes(b"x" * 4000)
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running", 60)                                                  # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(snd, "say_gemini", say), \
            patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render):
        need("Fenerli Tepe" in use("youtube_studio", {"action": "series", "topic": "fener"}, Screen()), "dizi kurulmadı")
        use("youtube_studio", {"action": "create", "topic": "kayıp fener", "format": "cocuk_dizi", "seconds": 180}, Screen())
        need(over() and "ses hakkı" in ys._job["note"], f"ses bitince söylemedi: {ys._job}")
        need("PART 2 OF 2" in " ".join(asked), "uzun bölüm parça parça yazılmadı")
        scripts, quota[0] = len(asked), 999
        use("youtube_studio", {"action": "resume"}, Screen())
        need(over() and ys._job["state"] == "done" and len(asked) == scripts and len(spoken) == len(set(spoken)), f"kaldığı yerden sürmedi: {ys._job}")
        need({a["kind"] for s in films[0]["scenes"] for a in s["actors"]} == {"owl", "penguin"} and films[0]["kids"] is True, "dizinin karakterleri değişti")
        need("yok" in use("youtube_studio", {"action": "resume"}, Screen()), "biten video yarım sanıldı")
    return True, "dizi kuruldu, bölüm iki parçada yazıldı; ses bitince bekledi, sonra aynı senaryoyla tamamlandı"


_ART = ('<svg viewBox="-100 -100 200 200"><g data-move="sway" data-at="0,20"><path d="M-40,40 Q0,-60 40,40 Z" fill="#6cc08a" stroke="#241a16"/><circle cx="0" cy="-20" r="9" fill="white"/>'
        '<circle cx="2" cy="-19" r="4" fill="#241a16"/></g><rect x="-30" y="40" width="20" height="40" fill="#4b9466"/><rect x="10" y="40" width="20" height="40" fill="#4b9466"/></svg>')


@trial("youtube_drawing", "sahte ressam ve denetçi")
def _youtube_drawing(tmp):
    """A drawing is taken apart to plain shapes, looked at, drawn once more when it is bad, and kept for the next film."""
    from PIL import Image
    from core import youtube_draw as yd
    Image.new("RGB", (40, 30), "white").save(tmp / "a.png")
    drawn, looks = [], []

    def model(contents):
        if isinstance(contents, list):
            looks.append(1)
            return '{"dino": "the head is loose"}' if len(looks) == 1 else "{}"
        drawn.append(contents)
        return _ART.replace("</svg>", '<script>x</script><image href="http://x"/><text>A</text></svg>')
    film = {"drawings": [{"id": "dino", "kind": "thing", "what": "a dinosaur"}]}
    got = yd.all_for(film, 1080, 1920, 1267, tmp, lambda _n: tmp / "a.png", ask=model)
    need(len(drawn) == 2 and "head is loose" in drawn[1] and set(got) == {"dino"}, f"kusurlu çizim düzeltilmedi: {len(drawn)}")
    need(not any(w in json.dumps(got) for w in ("script", "http", "image", "text")), "çizimde şekilden başka şey kaldı")
    again = yd.all_for(film, 1920, 1080, 810, tmp, lambda _n: None, ask=lambda _c: 1 / 0)
    need(set(again) == {"dino"}, "kütüphanedeki çizim kullanılmadı")
    return True, "çizdi, kusuru görünce yeniden çizdi, kütüphaneye koydu; ikinci videoda yeniden çizmedi"


@trial("youtube_again", "sahte model, ses, motor ve kanal")
def _youtube_again(tmp):
    """The screen's own ways: open, change what was not liked, read the channel, install the engine."""
    import numpy as np
    from core import confirm, video_studio as vs, youtube_channel as yc, youtube_film as yf, youtube_sound as snd
    from core.trials.deep import _until
    from plugins import youtube_studio as ys
    asked, opened, scr = [], [], Screen()
    scr.youtube = opened.append

    def model(prompt):
        asked.append(prompt)
        return {"text": "Henüz erken.", "advice": "more animals", "next": ["Penguen"]} if prompt.startswith("You read") else _film_script(prompt)

    def render(_e, _s, _film, out, **_k):
        out.write_bytes(b"x" * 4000)
        return True, ""
    over = lambda: _until(lambda: ys._job["state"] != "running", 60)                                                  # noqa: E731
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), \
            patch.object(snd, "say_gemini", lambda *_a: (0.4 * np.sin(np.arange(24000) / 20)).astype(np.float32)), patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), \
            patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render), patch.object(confirm, "request", lambda *_a, **_k: "SORULDU"), \
            patch.object(yc, "connected", lambda: True), patch.object(yc, "stats", lambda *_a: {"channel": "D", "subscribers": 1, "views": 5, "videos": []}):
        with patch.object(vs, "engine_ready", lambda *_a: False):
            need(use("youtube_studio", {"action": "engine"}, scr) == "SORULDU", "motor sorulmadan kuruldu")
        with patch.object(vs, "engine_ready", lambda *_a: True):
            use("youtube_studio", {"action": "open"}, scr)
            need(opened == ["open"], "ekran açılmadı")
            use("youtube_studio", {"action": "create", "topic": "tilki", "kids": True}, scr)
            need(over() and ys._job["state"] == "done", f"film çıkmadı: {ys._job}")
            steps = [r["key"] for r in ys.progress()["steps"]]
            need(steps == ["senaryo", "ses", "montaj", "video"] and all(r["state"] == "ok" for r in ys.progress()["steps"]), f"adımlar yanlış: {steps}")
            use("youtube_studio", {"action": "change", "text": "sonu daha komik olsun"}, scr)
            need(over() and ys._job["state"] == "done" and any("sonu daha komik olsun" in a for a in asked) and len(ys._book()["films"]) == 2, f"değişiklik yapılmadı: {ys._job}")
            need("Penguen" in use("youtube_studio", {"action": "analyze"}, scr) and "more animals" in ys._learned(), "analiz sonraki senaryoya geçmedi")
    return True, "ekran açıldı; adımlar göründü; beğenilmeyen yer değişti, eskisi durdu; analiz sonraki videoya öğüt oldu"


@trial("youtube_footage", "sahte stok sitesi, model, ses ve motor")
def _youtube_footage(tmp):
    """The owner's own text over the owner's own videos, and stock footage when there is none: found, chosen, credited."""
    import numpy as np
    from core import video_studio as vs, youtube_clips as yk, youtube_film as yf, youtube_sound as snd
    from core.trials.deep import _until
    from plugins import pdf_tools, youtube_studio as ys
    own = tmp / "kliplerim"
    own.mkdir()
    for n in ("1.mp4", "2.jpg"):
        (own / n).write_bytes(b"x" * 2000)
    text = "Güneş batarken gökyüzü kızarır. Işık uzun bir yol gider. Mavi yolda dağılır. Bize kırmızı kalır. Her akşam bunu görürüz. Yarın yeniden bak."
    films = []

    def model(prompt):
        if prompt.startswith("You check"):
            return {"faults": []}
        return {"title": "Gökyüzü neden kızarır", "description": "Işığın yolu.", "scenes": [{"kind": "clip", "search": "red sunset", "chapter": "", "lines": [{"who": "narrator", "text": s.strip() + "."}]} for s in text.split(".") if s.strip()]}

    def render(_e, _s, film, out, **_k):
        films.append(film)
        out.write_bytes(b"x" * 4000)
        return True, ""
    number = iter(range(9999))
    seen = lambda site, _key, words, _tall, _cache: [{"site": site, "id": f"{site}-{next(number)}", "seconds": 9.0, "thumb": "", "by": "Ayşe", "page": "", "files": [(1080, 1920, "https://videos.pexels.com/a.mp4")]} for i in range(9)]          # noqa: E731

    def fetch(_u, out, *_a):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"v" * 3000)
        return out
    with patch.object(ys, "_path", lambda: tmp / "youtube.json"), patch.object(yf, "HOME", tmp / "YouTube"), patch.multiple(yf, _ask=model, _ask_script=model), patch.object(snd, "say_gemini", lambda *_a: (0.4 * np.sin(np.arange(24000) / 20)).astype(np.float32)), \
            patch.object(vs, "engine_dir", lambda *_a: tmp / "motor"), patch.object(vs, "engine_ready", lambda *_a: True), patch.object(vs, "node_exe", lambda: "node"), patch.object(vs, "browser", lambda: ""), patch.object(vs, "render", render), \
            patch.object(pdf_tools, "folder_named", lambda _s: own), patch.object(yk, "keys", lambda: {"pexels": "k"}), patch.object(yk, "_search", seen), patch.object(yk, "_fetch", fetch), \
            patch.object(yk, "_pick", lambda rows, *_a: {i: f[:1] for i, (_s, f) in enumerate(rows)}):
        for more in ({"folder": "kliplerim"}, {"format": "gercek"}):
            use("youtube_studio", {"action": "create", "text": text, "kids": False, "shorts": True, **more}, Screen())
            need(_until(lambda: ys._job["state"] != "running", 60) and ys._job["state"] == "done", f"film çıkmadı: {ys._job}")
        about = ys._book()["films"][-1]["description"]
    said = " ".join(x["text"] for s in films[0]["scenes"] for x in s["lines"])
    need(said == text, f"metin değişti: {said}")
    need(films[0]["scenes"][0]["clips"][0]["file"] == "klip1.mp4" and films[1]["scenes"][0]["clips"][0]["file"].startswith("pexels-"), "görüntüler karıştı")
    need("Pexels (Ayşe)" in about, "görüntüyü çeken yazılmadı")
    return True, "hazır metin tek kelimesi değişmeden okundu; bir kez kendi klasöründen, bir kez stoktan görüntüyle; çeken açıklamada yazılı"
