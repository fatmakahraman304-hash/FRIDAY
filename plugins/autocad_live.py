"""AutoCAD, live: FRIDAY works inside the open AutoCAD.

Through AutoCAD's own automation interface (COM) on Windows:

    status     is AutoCAD open, which drawing, how many objects
    open       start AutoCAD / open a drawing (the last architect set by default)
    plan2d     draw the Mimari stüdyo's whole drawing set as native AutoCAD
               objects on its layers (lines, polylines, arcs, texts, fills)
    model3d    build the building as real AutoCAD 3D solids: every wall piece
               around its openings, slabs, balconies, roof; SE isometric,
               realistic visual style
    command    "AutoCAD'de 5 m'lik bir duvar çiz", "tüm ölçüleri OLCU katmanına
               al": FRIDAY writes the AutoCAD commands / AutoLISP, runs them in
               the active drawing between UNDO marks, and reports what really
               changed (objects before and after)
    measure    areas, lengths and blocks of the selection or the whole drawing
    clean      purge and audit
    pdf        plot to PDF, to scale or fitted
    undo       undo FRIDAY's last command group
    save       save the drawing as DWG (path optional)

Nothing is claimed that did not happen: every result says how many objects the
drawing had before and after.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import math
import re
import time

PLUGIN = {
    "name": "autocad_live",
    "description": (
        "AutoCAD'de CANLI çalış (açık AutoCAD içinde, Windows): status, open (AutoCAD'i/çizimi aç), plan2d (son mimari "
        "projenin planlarını, kesitlerini, görünüşlerini AutoCAD nesneleri olarak çiz), model3d (binayı AutoCAD'de gerçek "
        "3B katı modelle kur: duvarlar boşluklarıyla, döşemeler, balkonlar, çatı; çok bloklu sitede bütün bloklar, yollar, otopark), view3d (açık çizimi 3B/perspektif/izometrik/kuşbakışı göster), command (kullanıcının AutoCAD isteği: "
        "'10 m'lik duvar çiz', 'şu katmanı kapat', 'ölçüleri büyüt' — FRIDAY komutları/AutoLISP'i yazar ve açık çizimde "
        "çalıştırır), measure ('seçtiğim yer kaç metrekare', 'duvarların boyu', 'kaç kapı bloğu var': seçili nesneler, yoksa bütün çizim), clean (kullanılmayan katman ve blokları atar, "
        "bozukları onarır), pdf ('A3\'e 1/100 PDF bas': paper, scale), undo (FRIDAY'ın son işlemini geri al), save (DWG kaydet). request alanına isteği eksiksiz yaz."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | open | plan2d | model3d | view3d | command | measure | clean | pdf | undo | save"},
        "request": {"type": "STRING", "description": "command: the user's AutoCAD request, complete, in their words; view3d: which view (ön perspektif, arka, kuşbakışı, izometrik, üstten …)"},
        "path": {"type": "STRING", "description": "open/save/pdf: the file (optional)"},
        "layer": {"type": "STRING", "description": "measure: only this layer (optional)"},
        "unit": {"type": "STRING", "description": "measure/pdf: mm | cm | m, only when the user says the drawing's unit"},
        "paper": {"type": "STRING", "description": "pdf: A4 | A3 | A2 | A1 | A0 (default A3)"},
        "scale": {"type": "STRING", "description": "pdf: 1/50, 1/100 …; empty = fitted to the paper"},
    }, "required": ["action"]},
}

PROGID = "AutoCAD.Application"
_last = {"status": "AutoCAD'de henüz bir şey yapılmadı."}
COLORS = {"DUVAR": 7, "PENCERE": 4, "KAPI": 3, "MERDIVEN": 6, "OLCU": 1, "YAZI": 7, "KESIT": 1, "CATI": 30,
          "AKS": 8, "DOSEME": 7, "BALKON": 5, "ZEMIN": 8, "GORUNUS": 7, "CERCEVE": 7, "FRIDAY": 2,
          "MOBILYA": 8, "TAVAN": 9, "AYDINLATMA": 2, "ELEKTRIK": 1, "LINYE": 6}
ALIGN_MC, ALIGN_ML, ALIGN_MR = 10, 9, 11


def _pt(*xyz):
    import pythoncom
    import win32com.client
    vals = [float(v) for v in xyz] + [0.0] * (3 - len(xyz))
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, vals[:3])


def _arr(values):
    import pythoncom
    import win32com.client
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in values])


def _doc(app, new=False):
    app.Visible = True
    if new or app.Documents.Count == 0:
        return app.Documents.Add()
    return app.ActiveDocument


def _layers(doc, colors=None):
    for name, color in (colors or COLORS).items():
        try:
            layer = doc.Layers.Add(name)
            layer.color = color
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _send(doc, command: str):
    doc.SendCommand(command if command.endswith((" ", "\n")) else command + " ")


# ── 2D: the architect's drawings as native objects ───────────────────────────
def draw_items(ms, drawing, ox=0.0, oy=0.0) -> int:
    n = 0
    for kind, layer, d in drawing.items:
        obj = None
        if kind == "line":
            a, b, _w = d
            obj = ms.AddLine(_pt(a[0] + ox, a[1] + oy), _pt(b[0] + ox, b[1] + oy))
        elif kind == "poly":
            pts, closed, fill, _w = d
            if fill and len(pts) == 4:
                p = [(x + ox, y + oy) for x, y in pts]
                solid = ms.AddSolid(_pt(*p[0]), _pt(*p[1]), _pt(*p[3]), _pt(*p[2]))
                solid.Layer = layer
                n += 1
            flat = [c for x, y in pts for c in (x + ox, y + oy)]
            obj = ms.AddLightWeightPolyline(_arr(flat))
            obj.Closed = bool(closed)
        elif kind == "arc":
            c, r, a0, a1 = d
            obj = ms.AddArc(_pt(c[0] + ox, c[1] + oy), r, math.radians(a0), math.radians(a1))
        elif kind == "circle":
            c, r, _fill = d
            obj = ms.AddCircle(_pt(c[0] + ox, c[1] + oy), r)
        elif kind == "text":
            p, text, h, align, rot = d
            at = _pt(p[0] + ox, p[1] + oy)
            obj = ms.AddText(text, at, h)
            obj.Alignment = {"center": ALIGN_MC, "left": ALIGN_ML, "right": ALIGN_MR}[align]
            obj.TextAlignmentPoint = at
            if rot:
                obj.Rotation = math.radians(rot)
        if obj is not None:
            obj.Layer = layer
            n += 1
    return n


def plan2d(plan: dict) -> str:
    """The office's own sheets, 1 unit = 1 cm, frames and title blocks with them."""
    from core import arch_office as ao, arch_site, office_sheets as sheet, office_style as st
    from core.com_apps import with_app
    pages = sheet.sheets(plan, arch_site.full_set(plan))
    drawings, places, x = [], [], 0.0
    for p in pages:
        flat, big = ao.Drawing(p.name), ao.Drawing(p.name)
        flat.items = ao.flat_items(p.drawing)
        sheet.place(big, flat, 0.0, 0.0, 100.0)
        for k, (kind, layer, d) in enumerate(big.items):              # AddText takes five values
            if kind == "text":
                big.items[k] = (kind, layer, d[:5])
        drawings.append(big)
        places.append((x, 0.0))
        x += p.drawing.bounds()[2] * 100 + 400

    def go(app):
        doc = _doc(app, new=True)
        try:
            doc.SetVariable("INSUNITS", 5)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        _layers(doc, {name: color for name, (color, _w, _ink) in st.LAYERS.items()})
        ms = doc.ModelSpace
        before = ms.Count
        made = 0
        for dr, (ox, oy) in zip(drawings, places):
            made += draw_items(ms, dr, ox, oy)
        _send(doc, "_ZOOM _E")
        return doc.Name, before, ms.Count, made
    name, before, after, made = with_app(PROGID, go, timeout=1200)
    return (f"AutoCAD'de yeni çizim ({name}), ofis standardında, 1 birim = 1 cm: {len(drawings)} pafta — "
            f"{', '.join(d.title for d in drawings[:5])}… — {after - before} nesne çizildi (katmanlarıyla).")


# ── 3D: real solids ──────────────────────────────────────────────────────────
def _piece(w, u0, u1):
    """A wall piece's outline; the pieces at a wall's ends take the mitred corner, so angled walls close exactly."""
    t = w.t
    pts = [w.point(u0, -t / 2), w.point(u1, -t / 2), w.point(u1, t / 2), w.point(u0, t / 2)]
    if w.quad:
        if u0 < 1e-6 and not _square(w, w.quad[0], w.quad[3]):
            pts[3], pts[0] = w.quad[0], w.quad[3]
        if u1 > w.length - 1e-6 and not _square(w, w.quad[1], w.quad[2]):
            pts[2], pts[1] = w.quad[1], w.quad[2]
    return _ccw(pts)


def _square(w, outer, inner):
    """True at a right-angled corner: there plain boxes overlap cleanly (and stay simple AutoCAD boxes)."""
    import math
    m = (outer[0] - inner[0], outer[1] - inner[1])
    n = math.hypot(*m) or 1.0
    d = w.dir
    return abs(abs((m[0] * d[0] + m[1] * d[1]) / n) - math.sqrt(0.5)) < 1e-3


def _ccw(poly):
    from plugins._arch_layout import area2
    poly = [tuple(map(float, p)) for p in poly]
    return poly if area2(poly) > 0 else poly[::-1]


def _axis_box(poly):
    """(cx, cy, lx, ly) when the outline is an axis-aligned rectangle, else None."""
    if len(poly) != 4:
        return None
    xs = sorted({round(p[0], 6) for p in poly})
    ys = sorted({round(p[1], 6) for p in poly})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return ((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2, xs[1] - xs[0], ys[1] - ys[0])


def solids(plan: dict) -> list:
    """[(kind, layer, data)] of one building for AutoCAD: ('prism', layer, (outline, z0, height)) — a solid over any outline
    (slabs of L/U/curved floors, mitred walls, glass, stairs, furniture) — or ('face', layer, 4 points) for roof surfaces."""
    from core import arch_model as am
    return _parts(*am.building(plan))


def _parts(own, faces) -> list:
    out = [("prism", kind, (_ccw(list(poly)), z0, h)) for kind, _n, poly, z0, h in own if kind != "ELEKTRIK"]
    for kind, _n, pts in faces:
        pts = [tuple(p) for p in pts]
        out += [("face", kind, pts + pts[-1:] if len(pts) == 3 else pts)] if len(pts) <= 4 else [("face", kind, [pts[0], pts[i], pts[i + 1], pts[i + 1]]) for i in range(1, len(pts) - 1)]
    return out


def _add_prism(ms, poly, z0, h):
    """A solid over an outline: a box when it is an axis-aligned rectangle, else the outline extruded."""
    box = _axis_box(poly)
    if box:
        cx, cy, lx, ly = box
        return [ms.AddBox(_pt(cx, cy, z0 + h / 2), lx, ly, h)]
    import pythoncom
    import win32com.client
    flat = [c for p in poly + [poly[0]] for c in p]
    pl = ms.AddLightWeightPolyline(_arr(flat))
    pl.Closed = True
    pl.Elevation = z0
    try:
        regions = ms.AddRegion(win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [pl]))
        region = regions[0]
        solid = ms.AddExtrudedSolid(region, h, 0.0)
        region.Delete()
        pl.Delete()
        return [solid]
    except Exception:
        # an outline AutoCAD would not turn into a region: its faces instead (still the right shape)
        pl.Delete()
        from plugins._arch_layout import triangulate
        made = []
        for tri in triangulate(poly):
            for z in (z0, z0 + h):
                made.append(ms.Add3DFace(*[_pt(x, y, z) for x, y in tri], _pt(tri[-1][0], tri[-1][1], z)))
        for i in range(len(poly)):
            p, q = poly[i], poly[(i + 1) % len(poly)]
            made.append(ms.Add3DFace(_pt(p[0], p[1], z0), _pt(q[0], q[1], z0), _pt(q[0], q[1], z0 + h), _pt(p[0], p[1], z0 + h)))
        return made


def model3d(plan: dict, view: str = "") -> str:
    """The building as solids; a site with every kind of block once as an AutoCAD block, set down where each stands."""
    from core import arch_dxf3d, arch_model as am
    from core.com_apps import with_app
    from plugins import _arch_campus as campus
    site = campus.is_campus(plan)
    kinds = [("BLOK_" + "_".join(b["name"] for b in group), solids(own), group) for own, group in campus.kinds(plan)] if site else []
    parts = _parts(campus.solids(plan), []) if site else solids(plan)
    look = am.colours(plan)
    used = {layer for rows in [parts, *(k[1] for k in kinds)] for _k, layer, _d in rows}
    cams = arch_dxf3d.saved_views(plan)

    def go(app):
        doc = _doc(app, new=True)
        _layers(doc, {k: arch_dxf3d.aci(look[k]) for k in sorted(used)})
        ms = doc.ModelSpace
        made = _build(ms, parts)
        for name, rows, group in kinds:
            made += _build(doc.Blocks.Add(_pt(0, 0, 0), name), rows)
            for b in group:
                ms.InsertBlock(_pt(b["at"][0], b["at"][1], 0), name, 1.0, 1.0, 1.0, math.radians(b["turn"]))
        kept = _keep_views(doc, cams)
        _send(doc, "_-VIEW _SEISO")
        _send(doc, "_VSCURRENT _Realistic")
        _send(doc, "_ZOOM _E")
        return doc.Name, ms.Count, made, kept
    name, _count, made, kept = with_app(PROGID, go, timeout=900)
    rows = parts + [r for k in kinds for r in k[1]]
    solid_n = sum(k == "prism" for k, _l, _d in rows)
    return (f"AutoCAD'de 3B model kuruldu ({name}): " + (f"{len(campus.placed(plan))} blok yerinde (aynı bloklar tek AutoCAD bloğu, birini düzeltince hepsi düzelir), " if site else "") +
            f"{solid_n} katı (duvarlar boşluklarıyla, döşemeler, camlar, kapılar, merdiven, mobilya) ve "
            f"{made - solid_n} yüzey; görünüm güneydoğu izometrik, gerçekçi." + (f" Kayıtlı görünüşler: {', '.join(kept)} ('perspektif göster' dersen açarım)." if kept else ""))


def _build(space, rows) -> int:
    made = 0
    for kind, layer, d in rows:
        objs = _add_prism(space, *d) if kind == "prism" else [space.Add3DFace(*[_pt(*p) for p in d])]
        for obj in objs:
            obj.Layer = layer
        made += 1
    return made


def _keep_views(doc, cams) -> list[str]:
    """The project's perspectives as named views of the drawing; the names that were kept."""
    kept = []
    for name, cam in cams:
        try:
            v = doc.Views.Add(name)
            v.Target = _pt(*cam.target)
            v.Direction = _pt(*(cam.eye - cam.target))
            wide = 2 * math.dist(cam.eye, cam.target) * math.tan(math.radians(cam.fov) / 2) * (0.35 if cam.flat else 1)
            v.Width, v.Height = wide, wide * 0.6
            kept.append(name)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return kept


VIEWS = ((r"kus|hava|tepeden bakis", "KUSBAKISI"), (r"izometri|aksonometri", "IZOMETRI"), (r"arka", "ARKA"), (r"giris|sokak", "GIRIS"), (r"perspektif|\bon\b|onden|3b|3d|uc boyut", "ON_PERSPEKTIF"))


def view3d(words: str = "") -> str:
    """The open drawing in 3D: one of the project's saved views with real perspective, or a plain direction."""
    from core import arch_dxf3d
    from core.com_apps import with_app
    from core.turkish import fold
    said = fold(words)
    plain = next((c for rx, c in ((r"ustten|plan gorun", "_TOP"), (r"\bon cephe|onden duz", "_FRONT"), (r"\bsol", "_LEFT"), (r"\bsag", "_RIGHT")) if re.search(rx, said)), "")
    want = next((key for rx, key in VIEWS if re.search(rx, said)), "ON_PERSPEKTIF")
    plan = _latest_plan()
    cams = dict(arch_dxf3d.saved_views(plan)) if plan else {}
    name = next((n for n in cams if want in n), next((n for n in cams if want.split("_")[-1] in n), ""))

    def go(app):
        doc = _doc(app)
        if plain:
            _send(doc, "_PERSPECTIVE 0")
            _send(doc, f"_-VIEW {plain}")
            _send(doc, "_ZOOM _E")
            return "düz görünüş"
        there = [doc.Views.Item(i).Name.upper() for i in range(doc.Views.Count)]
        if name and name.upper() in there:
            flat = cams[name].flat
            _send(doc, f"_-VIEW _Restore {name}")
            _send(doc, "_VSCURRENT _Realistic")
            _send(doc, f"_PERSPECTIVE {0 if flat else 1}")
            return name
        _send(doc, "_-VIEW _SEISO")
        _send(doc, "_VSCURRENT _Realistic")
        _send(doc, f"_PERSPECTIVE {0 if want == 'IZOMETRI' else 1}")
        _send(doc, "_ZOOM _E")
        return "güneydoğudan 3B görünüş (çizimde kayıtlı görünüş yoktu)"
    return f"AutoCAD görünüşü: {with_app(PROGID, go, launch=False, timeout=120)}."


# ── commands from words ──────────────────────────────────────────────────────
FORBIDDEN = re.compile(r"\b(startapp|vl-file-delete|vl-file-rename|shell|_?SHELL|command-s\s+\"?_?QUIT|_?QUIT|"
                       r"_?CLOSEALL|vla-delete\s+\(vla-get-activedocument|dos_|acet-file)", re.I)
COMMAND_DOC = """You turn an architect's request into AutoCAD input for the ACTIVE drawing. Its units are given below as INSUNITS:
5 = centimetres (the office's sheets: a 25 cm wall is 25, letters 12–45), 4 = usually still drawn in centimetres, 6 or 0 = metres.
Return JSON: {"lines": ["...", ...], "explain": "one Turkish sentence"} — each line is sent to the AutoCAD
command line exactly as typed (end of line = Enter). Use English command names with the _ prefix and the
- prefix for dialog-free versions (_-LAYER, _-INSERT, _-HATCH, _-PURGE). Coordinates as x,y or x,y,z.
For anything that needs logic use one AutoLISP expression per line, e.g.
(command "_LINE" "0,0" "5,0" "") or (foreach ...). Never quit, close, delete files or run external programs.
Keep everything else in the drawing as it is: change only what was asked.
On a command line a space works as Enter: whenever a value contains spaces (a text, a file path, a layer
name) write that step as AutoLISP, e.g. (command "_-TEXT" "2,3" "0.25" "0" "Salon Odası").
Facts: layers via _-LAYER _Make/_Set/_Color/_Off/_On/_Freeze; walls in 2D as _MLINE or offset lines; in 3D
_BOX, _EXTRUDE (closed polyline, height), _PRESSPULL, _SUBTRACT (first the solid, Enter, then what to cut),
_UNION, _SLICE; views _-VIEW _SEISO/_SWISO/_TOP/_FRONT; _VSCURRENT _Realistic/_Conceptual/_Hidden/_2dwireframe;
dimensions _DIMLINEAR/_DIMALIGNED/_DIMCONTINUE, scale via _DIMSCALE; text _-TEXT, _MTEXT; _-HATCH _P ANSI31;
blocks _-BLOCK/_-INSERT; _ZOOM _E at the end when new things were drawn."""


def plan_command(request: str, context: str) -> dict:
    from core import gemini
    from plugins import architect
    rules = architect.rules()
    ask = (COMMAND_DOC + (f"\nThe architect's standing rules: {'; '.join(rules)}" if rules else "")
           + f"\n\nDrawing now: {context}\nRequest: {request}")
    data = gemini.as_json(ask, tier=gemini.SMART) or {}
    lines = [str(x) for x in (data.get("lines") or []) if str(x).strip()]
    return {"lines": lines[:200], "explain": str(data.get("explain") or "")}


def command(request: str) -> str:
    from core.com_apps import with_app

    def context(app):
        doc = _doc(app)
        layers = [doc.Layers.Item(i).Name for i in range(min(doc.Layers.Count, 40))]
        return doc.Name, doc.ModelSpace.Count, layers, str(doc.GetVariable("CLAYER")), str(doc.GetVariable("INSUNITS"))
    name, count, layers, current, units = with_app(PROGID, context, timeout=60)
    plan = plan_command(request, json.dumps({"drawing": name, "objects": count, "layers": layers,
                                             "current_layer": current, "INSUNITS": units}, ensure_ascii=False))
    if not plan["lines"]:
        return "Bu isteği AutoCAD komutlarına çeviremedim; biraz daha açık anlatır mısın?"
    bad = [ln for ln in plan["lines"] if FORBIDDEN.search(ln)]
    if bad:
        return f"Bu isteğin komutları güvenli değil (dosya silme/kapatma/dış program), çalıştırmadım: {bad[0][:80]}"

    def go(app):
        doc = _doc(app)
        before = doc.ModelSpace.Count
        _send(doc, "_UNDO _BEGIN")
        for line in plan["lines"]:
            _send(doc, line.rstrip() + "\n" if line.strip().startswith("(") else line.rstrip() + " ")
            time.sleep(0.05)
        _send(doc, "_UNDO _END")
        time.sleep(0.5)
        return before, doc.ModelSpace.Count
    before, after = with_app(PROGID, go, timeout=300)
    _last["status"] = f"AutoCAD: {request[:60]} — {len(plan['lines'])} komut"
    return (f"AutoCAD'de çalıştırdım ({name}): {plan['explain']} Nesne sayısı {before} → {after}. "
            f"Komutlar: {' | '.join(plan['lines'][:8])}{' …' if len(plan['lines']) > 8 else ''}")


# ── what the open drawing holds ──────────────────────────────────────────────
METRES = {"mm": 0.001, "cm": 0.01, "m": 1.0}
MEASURE_S = 40


def _unit(doc, said: str = "") -> tuple[str, str]:
    """(mm | cm | m, a remark): as the user says, else from INSUNITS; a drawing marked mm is usually drawn in cm here."""
    said = said.strip().lower()
    if said in METRES:
        return said, ""
    try:
        code = int(doc.GetVariable("INSUNITS"))
    except Exception as exc:                                    # noqa: BLE001 - an older AutoCAD
        _swallowed(exc)
        code = 0
    if code in (5, 6):
        return {5: "cm", 6: "m"}[code], ""
    unit = "cm" if code == 4 else "m"
    return unit, f"Çizimin birimi {'milimetre yazılı ama' if code == 4 else 'yazılı değil,'} {unit} saydım; değilse birimini söyle."


def tally(things, k: float) -> dict:
    """{"areas": {layer: [n, m²]}, "lengths": {layer: m}, "blocks": {(name, layer): n}, "seen", "cut"} of AutoCAD entities; k: one drawing unit in metres."""
    areas, lengths, blocks, seen, cut, end = {}, {}, {}, 0, False, time.monotonic() + MEASURE_S
    for e in things:
        if time.monotonic() > end:                              # each question to AutoCAD takes its time: a city plan is told in part
            cut = True
            break
        seen += 1
        try:
            kind, layer = str(e.ObjectName), str(e.Layer)
            if kind == "AcDbBlockReference":
                name = str(getattr(e, "EffectiveName", None) or e.Name)
                if not name.startswith("*"):
                    blocks[(name, layer)] = blocks.get((name, layer), 0) + 1
            elif kind == "AcDbHatch" or kind == "AcDbCircle" or (kind in ("AcDbPolyline", "AcDb2dPolyline") and e.Closed):
                row = areas.setdefault(layer, [0, 0.0])
                if kind != "AcDbHatch":                         # the edge and its hatch are one room
                    row[0] += 1
                    row[1] += float(e.Area) * k * k
                if not row[0]:
                    areas.pop(layer)
            elif kind in ("AcDbLine", "AcDbPolyline", "AcDb2dPolyline"):
                lengths[layer] = lengths.get(layer, 0.0) + float(e.Length) * k
            elif kind == "AcDbArc":
                lengths[layer] = lengths.get(layer, 0.0) + float(e.ArcLength) * k
        except Exception as exc:                                # noqa: BLE001 - one odd object (a self-crossing outline has no area)
            _swallowed(exc)
    return {"areas": areas, "lengths": lengths, "blocks": blocks, "seen": seen, "cut": cut}


def measure(unit: str = "", layer: str = "") -> str:
    """Areas, lengths and blocks of what is selected in AutoCAD, else of the whole drawing."""
    from core.com_apps import with_app
    from core.turkish import fold
    from plugins.site_tools import tr

    def go(app):
        doc = app.ActiveDocument
        u, note = _unit(doc, unit)
        try:
            chosen = doc.PickfirstSelectionSet
            things = [chosen.Item(i) for i in range(chosen.Count)]
        except Exception as exc:                                # noqa: BLE001 - PICKFIRST is off
            _swallowed(exc)
            things = []
        picked = bool(things)
        ms = doc.ModelSpace
        return str(doc.Name), u, note, picked, tally(things if picked else (ms.Item(i) for i in range(ms.Count)), METRES[u])
    name, u, note, picked, got = with_app(PROGID, go, launch=False, timeout=MEASURE_S + 30)
    want = fold(layer)

    def on(lay):
        return not want or want in fold(lay)
    out = [f"{name}, {'seçili nesneler' if picked else 'bütün çizim'} ({got['seen']} nesne, birim {u}):"]
    areas = sorted(((lay, *v) for lay, v in got["areas"].items() if on(lay)), key=lambda r: -r[2])
    if areas:
        out.append("Kapalı alanlar: " + "; ".join(f"{lay} {n} tane, {tr(a)} m²" for lay, n, a in areas[:10]) + ".")
    lengths = sorted(((lay, v) for lay, v in got["lengths"].items() if on(lay)), key=lambda r: -r[1])
    if lengths:
        out.append("Çizgi boyları: " + "; ".join(f"{lay} {tr(v)} m" for lay, v in lengths[:10]) + ".")
    blocks: dict[str, int] = {}
    for (block, lay), n in got["blocks"].items():
        if on(lay):
            blocks[block] = blocks.get(block, 0) + n
    if blocks:
        out.append("Bloklar: " + "; ".join(f"{b} {n} adet" for b, n in sorted(blocks.items(), key=lambda r: -r[1])[:15]) + ".")
    if len(out) == 1:
        out.append("Ölçülecek kapalı alan, çizgi ya da blok yok." if not want else f"'{layer}' katmanında ölçülecek bir şey yok.")
    if got["cut"]:
        out.append("Çizim çok büyük; hepsine bakamadım, sayılar eksik. Ölçülecek yeri seçip yeniden söyle.")
    return "\n".join(out + ([note] if note else []))


def clean() -> str:
    """Unused layers, blocks and styles away, faults repaired; nothing that is drawn is touched."""
    from core.com_apps import with_app

    def go(app):
        doc = app.ActiveDocument
        size = lambda: (doc.Layers.Count, doc.Blocks.Count, doc.ModelSpace.Count)                 # noqa: E731
        before = size()
        doc.StartUndoMark()
        try:
            for _ in range(3):                                  # a block inside a block goes at the second round
                doc.PurgeAll()
            doc.AuditInfo(True)
        finally:
            doc.EndUndoMark()
        return str(doc.Name), before, size()
    name, a, b = with_app(PROGID, go, launch=False, timeout=180)
    drawn = "Çizilenlere dokunulmadı" if a[2] == b[2] else f"Denetim bozuk {abs(a[2] - b[2])} nesneyi ayıkladı"
    return f"{name} temizlendi: {a[0] - b[0]} kullanılmayan katman, {a[1] - b[1]} kullanılmayan blok gitti. {drawn} ({b[2]} nesne). Kaydetmedim; 'geri al' dersen döner."


PAPERS = {"a4": (210, 297), "a3": (297, 420), "a2": (420, 594), "a1": (594, 841), "a0": (841, 1189)}


def to_pdf(path: str = "", paper: str = "a3", scale: float = 0, unit: str = "") -> str:
    """The drawing as a PDF through AutoCAD's own plotter: to a scale when one is said, else fitted to the paper."""
    from pathlib import Path

    from core.com_apps import with_app
    from core.survey import _free
    paper = paper.strip().lower() or "a3"
    if paper not in PAPERS:
        return "Kâğıt A4, A3, A2, A1 ya da A0 olabilir."

    def go(app):
        doc = app.ActiveDocument
        out = Path(path) if path else None
        if out is None:
            from actions.file_controller import _get_documents
            out = _free(_get_documents() / "FRIDAY" / "AutoCAD", Path(str(doc.Name)).stem, ".pdf")
        out = out.with_suffix(".pdf")
        out.parent.mkdir(parents=True, exist_ok=True)
        u, note = _unit(doc, unit)
        doc.SetVariable("BACKGROUNDPLOT", 0)                    # else the file is not there yet when this returns
        lay = doc.ActiveLayout
        lay.ConfigName = "DWG To PDF.pc3"
        lay.RefreshPlotDeviceInfo()
        short, long = PAPERS[paper]
        names = [str(n) for n in lay.GetCanonicalMediaNames()]
        size = lambda n: sorted(round(float(x)) for x in re.findall(r"(\d+(?:\.\d+)?)", n.split("(")[-1])[:2])        # noqa: E731
        fits = [n for n in names if "(" in n and size(n) == [short, long]]
        fits.sort(key=lambda n: ("full_bleed" not in n.lower(), not n.split("(")[-1].startswith(str(long))))              # no margins, lying down
        if not fits:
            raise ValueError(f"AutoCAD'in PDF yazıcısında {paper.upper()} kâğıdı yok")
        lay.CanonicalMediaName = fits[0]
        lay.PaperUnits = 1                                      # millimetres
        lay.PlotType = 1                                        # everything drawn
        lay.CenterPlot = True
        if scale:
            lay.UseStandardScale = False
            lay.SetCustomScale(METRES[u] * 1000 / scale, 1)     # millimetres of paper for one drawing unit
        else:
            lay.UseStandardScale = True
            lay.StandardScale = 0
        doc.Regen(1)
        done = doc.Plot.PlotToFile(str(out))
        return str(doc.Name), out, bool(done), note
    name, out, done, note = with_app(PROGID, go, launch=False, timeout=240)
    end = time.monotonic() + 15
    while not (out.is_file() and out.stat().st_size) and time.monotonic() < end:
        time.sleep(0.3)
    if not done or not out.is_file() or not out.stat().st_size:
        return f"{name} PDF'e basılamadı; AutoCAD dosya yazmadı."
    how = f"1/{scale:g} ölçekte; kâğıda sığmayan yeri kesilir, bir bak" if scale else "kâğıda sığdırıldı, ölçekli değil"
    return f"{name} {paper.upper()} PDF oldu ({how}). Dosya: {out}" + (f" {note}" if note and scale else "")


def status() -> str:
    from core.com_apps import with_app, WINDOWS
    from plugins import architect
    if not WINDOWS:
        return "AutoCAD'i canlı yönetmek Windows'ta çalışır."
    try:
        def go(app):
            doc = app.ActiveDocument if app.Documents.Count else None
            return app.Version, (doc.Name if doc else ""), (doc.ModelSpace.Count if doc else 0)
        version, name, count = with_app(PROGID, go, launch=False, timeout=20)
        return f"AutoCAD açık (sürüm {version}); etkin çizim: {name or 'yok'}, {count} nesne."
    except Exception:
        found = architect.autocad_paths()
        return ("AutoCAD kurulu ama şu an açık değil." if found else
                "AutoCAD bu bilgisayarda bulunamadı; çizimler DXF olarak hazırlanır.")


def _latest_plan():
    from plugins import architect
    folder = architect.project_dir()
    if folder is None:
        return None
    return json.loads((folder / "plan.json").read_text(encoding="utf-8"))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core.com_apps import with_app
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        if action == "status":
            return status()
        if action == "open":
            path = str(p.get("path") or "").strip()
            if not path:
                from plugins import architect
                folder = architect.project_dir()
                path = str(folder / "cizim-seti.dxf") if folder else ""

            def go(app):
                app.Visible = True
                if path:
                    return app.Documents.Open(path).Name
                return _doc(app).Name
            return f"AutoCAD açık: {with_app(PROGID, go, timeout=180)}"
        if action in ("plan2d", "model3d"):
            plan = _latest_plan()
            if plan is None:
                return "Önce Mimari stüdyoda bir proje çizdir (architect design ya da sample)."
            text = plan2d(plan) if action == "plan2d" else model3d(plan)
            _last["status"] = text
            return text
        if action in ("view3d", "perspective", "perspektif"):
            return view3d(str(p.get("request") or ""))
        if action == "command":
            request = str(p.get("request") or "").strip()
            if not request:
                return "AutoCAD'de ne yapayım?"
            return command(request)
        if action == "undo":
            with_app(PROGID, lambda app: _send(_doc(app), "_UNDO 1"), launch=False, timeout=60)
            return "AutoCAD'de son işlem geri alındı."
        if action == "measure":
            return measure(str(p.get("unit") or ""), str(p.get("layer") or "").strip())
        if action == "clean":
            return clean()
        if action == "pdf":
            try:
                scale = float(re.sub(r"^1\s*[/:]\s*", "", str(p.get("scale") or "0").strip()) or 0)
            except ValueError:
                return "Ölçek anlaşılmadı; 1/100 gibi söyle."
            return to_pdf(str(p.get("path") or "").strip(), str(p.get("paper") or "a3"), scale if 0 < scale <= 100000 else 0, str(p.get("unit") or ""))
        if action == "save":
            path = str(p.get("path") or "").strip()

            def go(app):
                doc = _doc(app)
                if path:
                    doc.SaveAs(path)
                else:
                    doc.Save()
                return doc.FullName
            return f"Kaydedildi: {with_app(PROGID, go, launch=False, timeout=120)}"
        return f"Bilinmeyen işlem: {action}"
    except Exception as exc:                                    # a plugin never raises
        return f"AutoCAD işlemi yapılamadı: {type(exc).__name__}: {exc}"
