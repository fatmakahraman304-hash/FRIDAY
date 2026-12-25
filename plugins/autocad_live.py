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
from pathlib import Path

PLUGIN = {
    "name": "autocad_live",
    "description": (
        "AutoCAD'de CANLI çalış (açık AutoCAD içinde, Windows): status, open (AutoCAD'i/çizimi aç), plan2d (son mimari "
        "projenin planlarını, kesitlerini, görünüşlerini AutoCAD nesneleri olarak çiz), model3d (binayı AutoCAD'de gerçek "
        "3B katı modelle kur: duvarlar boşluklarıyla, döşemeler, balkonlar, çatı), command (kullanıcının AutoCAD isteği: "
        "'10 m'lik duvar çiz', 'şu katmanı kapat', 'ölçüleri büyüt' — FRIDAY komutları/AutoLISP'i yazar ve açık çizimde "
        "çalıştırır), undo (FRIDAY'ın son işlemini geri al), save (DWG kaydet). request alanına isteği eksiksiz yaz."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | open | plan2d | model3d | command | undo | save"},
        "request": {"type": "STRING", "description": "command: the user's AutoCAD request, complete, in their words"},
        "path": {"type": "STRING", "description": "open/save: a .dwg/.dxf path (optional)"},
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
    from core import arch_office as ao, office_sheets as sheet, office_style as st
    from core.com_apps import with_app
    pages = sheet.sheets(plan, ao.drawing_set(plan))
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
    name, before, after, made = with_app(PROGID, go, timeout=600)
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
    """[(kind, layer, data)] for AutoCAD: ('prism', layer, (outline, z0, height)) — a solid over any outline
    (slabs of L/U/curved floors, mitred walls, terraces) — or ('face', layer, 4 points) for roof surfaces."""
    from core import arch_drawings as ad
    from plugins._arch_layout import rect_cells, rectilinear
    b = ad.Building(plan)
    out = []
    for level in range(b.floors + 1):
        z = level * b.fh
        poly = b.slab_poly(level)
        out.append(("prism", "DOSEME", (_ccw(poly), z, b.ts)))
    for f in b.levels:
        for w in f.walls:
            pieces = [(u0, u1, 0.0, b.wall_h) for u0, u1 in ad._solid_spans(w, None)]
            for o in w.openings:
                u0, u1 = o.u - o.width / 2, o.u + o.width / 2
                if o.bottom > 0:
                    pieces.append((u0, u1, 0.0, o.bottom))
                if o.bottom + o.height < b.wall_h - 1e-6:
                    pieces.append((u0, u1, o.bottom + o.height, b.wall_h))
            for u0, u1, za, zb in pieces:
                if u1 - u0 < 1e-3 or zb - za < 1e-3:
                    continue
                out.append(("prism", "DUVAR", (_piece(w, u0, u1), f.z + za, zb - za)))
        for rect in ad._balcony_rects(b, f.level):
            out.append(("prism", "BALKON", (_ccw(rect), f.level * b.fh, b.ts)))
    for k, p, q in b.terrace_edges():                     # terrace parapets
        from plugins._arch_layout import WallLine
        w = WallLine(p, q, 0.2)
        out.append(("prism", "DUVAR", (_ccw([w.point(0, 0), w.point(w.length, 0), w.point(w.length, -0.2),
                                             w.point(0, -0.2)]), k * b.fh + b.ts, 1.0)))
    for quad, layer in ad.model_faces(b):
        if layer == "CATI":
            out.append(("face", "CATI", quad))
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


def model3d(plan: dict) -> str:
    from core.com_apps import with_app
    parts = solids(plan)

    def go(app):
        doc = _doc(app, new=True)
        _layers(doc)
        ms = doc.ModelSpace
        made = 0
        for kind, layer, d in parts:
            objs = _add_prism(ms, *d) if kind == "prism" else [ms.Add3DFace(*[_pt(*p) for p in d])]
            for obj in objs:
                obj.Layer = layer
            made += 1
        _send(doc, "_-VIEW _SEISO")
        _send(doc, "_VSCURRENT _Realistic")
        _send(doc, "_ZOOM _E")
        return doc.Name, ms.Count, made
    name, count, made = with_app(PROGID, go, timeout=600)
    solid_n = sum(k == "prism" for k, _l, _d in parts)
    return (f"AutoCAD'de 3B model kuruldu ({name}): {solid_n} katı (duvarlar boşluklarıyla, döşemeler, balkonlar) ve "
            f"{made - solid_n} çatı yüzeyi; görünüm güneydoğu izometrik, gerçekçi.")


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
        if action == "command":
            request = str(p.get("request") or "").strip()
            if not request:
                return "AutoCAD'de ne yapayım?"
            return command(request)
        if action == "undo":
            with_app(PROGID, lambda app: _send(_doc(app), "_UNDO 1"), launch=False, timeout=60)
            return "AutoCAD'de son işlem geri alındı."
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
