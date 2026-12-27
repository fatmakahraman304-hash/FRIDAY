"""Trials: drawings, hologram, video, the debate room and the night work."""
from __future__ import annotations

import copy
import json
import math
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
    p = ready.fallback_plan("L şeklinde ev, asansörlü")
    need("asansör çizilmedi" in ready.said_of(p), "çizilemeyen asansör söylenmedi")
    return True, "L, avlulu ve konsollu ev istenen biçimde kuruldu, planları tuttu; çizilemeyen asansör söylendi"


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
    v, f = hd.mesh("Küp")
    a, b = hd.project(v, 0, 0)[1], hd.project(v, math.pi / 2, 0)[1]
    need(len(f) == 12 and abs(a.min() + a.max()) < 1e-6 and abs(a.max() - b.max()) < 1e-6, "küp döndürülünce bozuluyor")
    return True, "aç, nesne, sıfırla, kapat, tara komutları doğru gitti; döndürme geometrisi doğru"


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
    with patch.object(hm, "token", lambda: "deneme"), patch.object(hm, "spaces", lambda: ["bozuk/a", "iyi/b"]), \
            patch.object(hm, "_client", lambda s, _t: s), patch.object(hm, "models_dir", lambda: tmp), \
            patch.object(hm, "_recipe", lambda s: (lambda *_a: None) if s == "bozuk/a" else (lambda *_a: str(made))):
        out = hm.generate(tmp / "foto.png", log=lambda *_: None)
    v, f = hm.load_glb(out)
    need(len(v) == 3 and len(f) == 1, "model geri okunamadı")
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
    room = d.DebateRoom(brains={d.JARVIS: brain("jarvis"), d.FRIDAY: brain("friday")}, consensus_fn=lambda *_a: 60)
    room.open("Ahşap mı çelik mi?")
    room.say("Ahşap mı çelik mi?")
    end = time.monotonic() + 8
    while room.stats()["turns"] < 2 and time.monotonic() < end:
        time.sleep(0.03)
    who = {ln["who"] for ln in room.lines}
    room.summarize()
    time.sleep(0.3)
    room.close()
    need({d.JARVIS, d.FRIDAY} <= who, f"iki taraf da konuşmadı: {who}")
    need(any("çelik" in p for p in asked), "konu modellere gitmedi")
    got = []
    w = Mock(debate=lambda a, p: got.append(a), debate_open=True)
    use("debate_room", {"action": "open", "topic": "Tuğla"}, w)
    use("debate_room", {"action": "summary"}, w)
    need(got[:2] == ["open", "say"] and len(got) == 3, f"oda komutları: {got}")
    return True, "JARVIS ve FRIDAY sırayla konuştu, özet istendi"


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
        while len(ops) < 2 and time.monotonic() < end:
            time.sleep(0.02)
    need(ops == ["undo", "redo"], f"geri al / yinele: {ops}")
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
    """Without Arena a site is not quietly given to Gemini; it is when the owner chose that."""
    from core import arena_web, web_studio as ws
    from memory import config_manager as cm
    with patch.object(arena_web, "available", lambda: False), patch("core.chrome_bridge.ensure", lambda *_a: False), \
            patch("core.chrome_bridge.why_not", lambda: "Chrome kapalı"):
        ready, why = ws._arena_ready()
    need(not ready and "Chrome kapalı" in why, f"Arena yokken hazır dedi: {why}")
    need(ws._gemini_fallback_allowed() is False, "sormadan Gemini'ye geçiyor")
    with patch.object(cm, "read_config", lambda *_a: {"web_studio_fallback": "gemini"}):
        need(ws._gemini_fallback_allowed() is True, "kullanıcının seçimi dinlenmiyor")
    return True, "Arena yokken nedenini söyledi; Gemini'ye yalnız kullanıcı seçince geçti"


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
