"""The building for the other architecture programs — written from the same geometry as the drawings.

    write_ifc(plan, path)        IFC4 (BIM): storeys, walls with real openings, doors, windows, slabs, roof,
                                 stairs, spaces with names and areas → Revit (Aç → IFC), ArchiCAD (Aç),
                                 SketchUp Pro, BIM viewers
    write_obj(plan, path)        OBJ + MTL with one material per element kind → Lumion, D5 Render,
                                 SketchUp (İçe aktar), 3ds Max, Twinmotion, any renderer
    write_sketchup_rb(plan, path) a SketchUp Ruby script that builds the model natively (groups, tags,
                                 materials, one undo step); SketchUp runs it at start with -RubyStartup
    verify(path)                 opens a written file again and says what is inside (quality control)

Pure Python; no IFC or 3D library needed at run time.
"""
from __future__ import annotations

import math
import re
import time
import uuid
from pathlib import Path

from plugins import _arch_parts as extra
from plugins._arch_layout import Building, WallLine, area2, triangulate

# colours (linear 0–1) and names per element kind; the same everywhere
KINDS = {
    "DUVAR": ("Dis duvar", (0.86, 0.83, 0.77)),
    "IC_DUVAR": ("Ic duvar", (0.92, 0.91, 0.88)),
    "DOSEME": ("Doseme", (0.62, 0.61, 0.58)),
    "CATI": ("Cati", (0.55, 0.20, 0.12)),
    "BALKON": ("Balkon", (0.70, 0.70, 0.68)),
    "MERDIVEN": ("Merdiven", (0.72, 0.71, 0.68)),
    "CAM": ("Cam", (0.60, 0.75, 0.82)),
    "KAPI": ("Kapi", (0.35, 0.20, 0.10)),
    "PARAPET": ("Parapet", (0.86, 0.83, 0.77)),
    "MOBILYA": ("Mobilya", (0.62, 0.50, 0.38)),
    "SIHHI": ("Vitrifiye", (0.95, 0.95, 0.94)),
    "ELEKTRIK": ("Elektrik", (0.92, 0.86, 0.30)),
    "BEYAZ": ("Beyaz siva", (0.90, 0.90, 0.88)),
    "AHSAP": ("Ahsap kaplama", (0.42, 0.24, 0.12)),
    "METAL": ("Antrasit metal", (0.06, 0.06, 0.07)),
    "TAS": ("Tas kaplama", (0.62, 0.57, 0.50)),
    "BETON": ("Brut beton", (0.50, 0.50, 0.48)),
    "PANEL": ("Gunes paneli", (0.02, 0.03, 0.08)),
    "SU": ("Su", (0.10, 0.42, 0.52)),
    "KUMAS": ("Kumas", (0.55, 0.57, 0.60)),
    "CIM": ("Cim", (0.36, 0.52, 0.24)),
    "YAPRAK": ("Agac", (0.22, 0.42, 0.18)),
    "ASFALT": ("Asfalt", (0.24, 0.24, 0.25)),
    "PARKE": ("Parke tasi", (0.60, 0.57, 0.53)),
    "CIZGI": ("Yol cizgisi", (0.95, 0.95, 0.93)),
    "KUM": ("Oyun alani", (0.80, 0.58, 0.36)),
    "ZEMIN": ("Cevre", (0.55, 0.60, 0.44)),
    "TOPRAK": ("Toprak", (0.52, 0.43, 0.33)),
}
# what a part or a dressed facade is made of → its kind
MADE_OF = {"white": "BEYAZ", "wood": "AHSAP", "metal": "METAL", "stone": "TAS", "concrete": "BETON", "solar": "PANEL", "glass": "CAM", "water": "SU"}
CLEAR = {"CAM": 0.35, "SU": 0.6}

SANITARY = {"wc": ".TOILETPAN.", "basin": ".WASHHANDBASIN.", "bath": ".BATH.", "shower": ".SHOWER."}
FURNITURE_TYPE = {"chair": ".CHAIR.", "table": ".TABLE.", "meeting": ".TABLE.", "coffee": ".TABLE.", "desk": ".DESK.",
                  "bed": ".BED.", "shelf": ".SHELF.", "wardrobe": ".USERDEFINED.", "sofa": ".SOFA.",
                  "armchair": ".CHAIR."}


# ── the building as solids: one list for every exchange format ──────────────
def _wall_pieces(w: WallLine, wall_h: float):
    """(outline, z0, height) pieces of a wall around its openings; facade ends take the mitred corner."""
    from core.arch_drawings import _solid_spans
    from plugins.autocad_live import _piece
    pieces = [(u0, u1, 0.0, wall_h) for u0, u1 in _solid_spans(w, None)]
    for o in w.openings:
        u0, u1 = o.u - o.width / 2, o.u + o.width / 2
        if o.bottom > 0:
            pieces.append((u0, u1, 0.0, o.bottom))
        if o.bottom + o.height < wall_h - 1e-6:
            pieces.append((u0, u1, o.bottom + o.height, wall_h))
    return [(_piece(w, u0, u1), za, zb - za) for u0, u1, za, zb in pieces if u1 - u0 > 1e-3 and zb - za > 1e-3]


def _ccw(poly):
    poly = [(float(x), float(y)) for x, y in poly]
    return poly if area2(poly) > 0 else poly[::-1]


_band = extra.band



VOID = re.compile(r"galeri bo[sş]|asma kat bo[sş]", re.I)


def elements(plan: dict) -> dict:
    """Everything as BIM-like elements:
    {"b": Building, "storeys": [{"level", "z", "name", "walls": [...], "slab", "spaces", "stairs", "balconies",
     "parapets"}], "roof": {"faces": [...], "solids": [...]}}; solids are (outline, z0, height) in world metres."""
    from core.arch_drawings import _balcony_rects, model_faces, net_area
    from core.arch_shapes import balcony_rail, shapes
    b = Building(plan)
    storeys = []
    if b.cellar:
        storeys.append({"level": -1, "z": b.cellar.base, "name": "Bodrum kat", "slab": (_ccw(b.cellar.polys[0]), b.cellar.base, b.ts), "slab_pieces": [b.cellar.polys[0]], "walls": [], "spaces": [],
                        "stairs": [], "balconies": [], "rails": [], "parapets": [], "slab_holes": [], "furniture": [], "points": []})
    for k in range(b.floors + 1):
        z = k * b.fh
        st = {"level": k, "z": z, "name": "Zemin kat" if k == 0 else (f"{k}. kat" if k < b.floors else "Çatı katı"),
              "slab": (_ccw(b.slab_poly(k)), z, b.ts), "walls": [], "spaces": [], "stairs": [], "balconies": [], "rails": [],
              "parapets": [], "slab_pieces": b.slab_pieces(k), "furniture": [], "points": [],
              "slab_holes": [(what, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]) for x0, y0, x1, y1, what in b.slab_holes(k)]}
        storeys.append(st)
    by = {st["level"]: st for st in storeys}
    whole = b
    for b, f in whole.all_levels():                                    # the basement is a building of its own
        st = by[-1 if b.below else f.level]
        for i, w in enumerate(f.walls):
            outline = w.quad if w.quad else None
            st["walls"].append({
                "name": (f"Dış duvar {w.side} {i + 1}" if w.side else f"İç duvar {i + 1}"),
                "external": bool(w.side), "line": w, "thickness": w.t, "z": f.z, "height": b.wall_h,
                "outline": _ccw(outline) if outline else None, "pieces": _wall_pieces(w, b.wall_h),
                "openings": [{"kind": o.kind, "u": o.u, "width": o.width, "bottom": o.bottom, "height": o.height,
                              "flip": o.flip, "leaf": o.leaf, "side": o.side or (-1 if w.side else 1)}
                             for o in w.openings]})
        for r in f.rooms:
            if VOID.search(str(r.get("name", ""))):
                continue
            x0, y0, x1, y1 = (float(v) for v in r["rect"])
            st["spaces"].append({"name": str(r.get("name", "Mahal")), "outline": _ccw(
                [(min(x0, x1), min(y0, y1)), (max(x0, x1), min(y0, y1)), (max(x0, x1), max(y0, y1)),
                 (min(x0, x1), max(y0, y1))]), "z": f.z, "height": b.wall_h, "area": net_area(r, b, f.level)})
        if f.stairs_up:
            st["stairs"] = stair_solids(b, f.z)
        for rect in _balcony_rects(b, f.level):
            st["balconies"].append((_ccw(rect), f.level * b.fh, b.ts))
            st["rails"] += [(k, _ccw(q), f.level * b.fh + b.ts + dz, hh) for k, q, dz, hh in balcony_rail(rect, str((b.bal or {}).get("rail", "glass")) == "glass")]
    b = whole
    if plan.get("furniture", True) is not False or plan.get("services", True) is not False:
        from core import arch_interior as ai
        for b, f in whole.all_levels():
            st = by[-1 if b.below else f.level]
            pieces = ai.furniture(b, f.level) if plan.get("furniture", True) is not False else []
            for p in pieces:
                x0, y0, x1, y1 = p.rect
                st["furniture"].append({"shapes": [(k, _ccw(q), f.z + dz, hh) for k, q, dz, hh in shapes(p)], "name": p.name, "kind": p.kind, "room": p.room, "z": f.z, "h": p.height,
                                        "outline": _ccw([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])})
            if plan.get("services", True) is False:
                continue
            sv = ai.services(b, f.level, pieces)

            def point(at, w, d, z, h, name, ifc, kind):
                x, y = at
                st["points"].append({"name": name, "ifc": ifc, "kind": kind, "z": z, "h": h,
                                     "outline": _ccw([(x - w / 2, y - d / 2), (x + w / 2, y - d / 2),
                                                      (x + w / 2, y + d / 2), (x - w / 2, y + d / 2)])})
            ceiling = f.z + b.wall_h
            for l in sv["lights"]:
                if l["kind"] in ("cove", "linear"):
                    continue
                low = l["kind"] in ("mirror", "wall")
                point(l["at"], 0.3, 0.3 if not low else 0.1, f.z + (l.get("z", 2.1) if low else b.wall_h - (0.6 if l["kind"] == "pendant" else 0.05)),
                      0.05 if not low else 0.15, ai.LIGHT_SYMBOL.get(l["kind"], "Armatür"), "light", l["kind"])
            for o in sv["outlets"]:
                point(o["at"], 0.08, 0.08, f.z + o.get("h", 0.4), 0.08,
                      {"data": "Data prizi", "tv": "TV prizi"}.get(o["kind"], "Priz"), "outlet", o["kind"])
            for sw in sv["switches"]:
                point(sw["at"], 0.08, 0.08, f.z + 1.1, 0.08, "Vavien anahtar" if sw["two_way"] else "Anahtar",
                      "switch", "switch")
            if sv["panel"]:
                point(sv["panel"]["at"], 0.5 if sv["panel"].get("side", "S") in ("S", "N") else 0.12,
                      0.12 if sv["panel"].get("side", "S") in ("S", "N") else 0.5, f.z + 1.4, 0.6,
                      sv["panel"]["name"].title(), "board", "board")
            del ceiling
        b = whole
    by_level = {}
    for k, p, q in b.terrace_edges():
        by_level.setdefault(k, []).append((p, q))
    for k, edges in by_level.items():
        for poly in _band(edges, 0.02 if b.glass_rail else 0.2):
            by[k]["parapets"].append((poly, k * b.fh + b.ts, 1.0))
    roof = {"faces": [], "solids": []}
    if b.roof_type == "flat":
        top = b.polys[-1]
        roof["solids"].append((_ccw(top), b.top, 0.12))
        n = len(top)
        for poly in _band([(top[i], top[(i + 1) % n]) for i in range(n)], 0.2):
            roof["solids"].append((poly, b.top + 0.12, 0.9))
    else:
        roof["faces"] = [q for q, layer in model_faces(b) if layer == "CATI"]
    dressed = {(k, side): MADE_OF[m] for k, side, m in extra.cladding(b)}
    for st in storeys:
        for w in st["walls"]:
            w["kind"] = dressed.get((st["level"], w["line"].side), "DUVAR") if w["external"] else "IC_DUVAR"
    return {"b": b, "storeys": storeys, "roof": roof, "parts": extra.parts(b, outdoor=True)}


def stair_solids(b: Building, z_floor: float):
    """Steps and landings as (outline, z0, height): each step a block from the flight's soffit to its tread."""
    st = b.stair()
    ay, h = st["along_y"], st["riser"]
    out = []

    def rect(r0, r1, l0, l1):
        (a0, a1), (c0, c1) = sorted((r0, r1)), sorted((l0, l1))
        pts = [(c0, a0), (c1, a0), (c1, a1), (c0, a1)] if ay else [(a0, c0), (a1, c0), (a1, c1), (a0, c1)]
        return _ccw(pts)
    for start, d, l0, l1, zf, count, going in st["flights"]:
        for i in range(count):
            r0, r1 = start + d * i * going, start + d * (i + 1) * going
            top = zf + (i + 1) * h
            bottom = 0.0 if zf == 0 else max(0.0, top - 0.35)
            out.append((rect(r0, r1, l0, l1), z_floor + bottom, top - bottom))
    for r0, r1, l0, l1, zl in st["landings"]:
        out.append((rect(r0, r1, l0, l1), z_floor + max(0.0, zl - 0.25), min(0.25, zl)))
    return out


def _glass_and_doors(e):
    """Thin panes in every opening (glass for windows, a leaf for doors) as (outline, z0, height, kind)."""
    out = []
    for st in e["storeys"]:
        for w in st["walls"]:
            line = w["line"]
            for o in w["openings"]:
                if o["leaf"] == "none":
                    continue
                kind = "CAM" if o["kind"] in ("window", "balcony") else "KAPI"
                thick = 0.04
                p = [line.point(o["u"] - o["width"] / 2, -thick / 2), line.point(o["u"] + o["width"] / 2, -thick / 2),
                     line.point(o["u"] + o["width"] / 2, thick / 2), line.point(o["u"] - o["width"] / 2, thick / 2)]
                out.append((_ccw(p), w["z"] + o["bottom"], o["height"], kind, o))
    return out


# ── prisms → triangles ───────────────────────────────────────────────────────
def prism_triangles(poly, z0, h):
    """Closed mesh of a vertical prism: (top and bottom triangles + side quads) as lists of xyz points."""
    poly = _ccw(poly)
    z1 = z0 + h
    faces = []
    for a, b2, c in triangulate(poly):
        faces.append([(a[0], a[1], z1), (b2[0], b2[1], z1), (c[0], c[1], z1)])
        faces.append([(c[0], c[1], z0), (b2[0], b2[1], z0), (a[0], a[1], z0)])
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        faces.append([(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)])
    return faces


def roof_faces(e):
    """[(kind, points)]: the roof's planes, and the upright triangles under a gable as the wall they are."""
    out = []
    for q in e["roof"]["faces"]:
        pts = clean(q)
        if len(pts) < 3:
            continue
        nz = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))        # what the face covers seen from above
        out.append(("DUVAR" if abs(nz) < 1e-6 else "CATI", pts))
    return out


def clean(q):
    """A face without the corners it has twice."""
    pts = [tuple(p) for k, p in enumerate(q) if k == 0 or math.dist(p, q[k - 1]) > 1e-9]
    return pts[:-1] if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-9 else pts


def _tilted(e):
    """[(kind, name, faces)] of the parts that do not lie flat (solar panels)."""
    return [(MADE_OF[p.mat], p.name, p.faces()) for p in e["parts"] if not p.level]


def _solids_by_kind(e):
    """[(kind, name, outline, z0, h)] for every solid of the building."""
    out = []
    for st in e["storeys"]:
        out += [("DOSEME", f"Döşeme {st['level']}", _ccw(q), *st["slab"][1:]) for q in st["slab_pieces"]]
        for w in st["walls"]:
            for poly, za, hh in w["pieces"]:
                out.append((w["kind"], w["name"], poly, w["z"] + za, hh))
        for poly, z0, hh in st["stairs"]:
            out.append(("MERDIVEN", f"Merdiven {st['level']}", poly, z0, hh))
        for poly, z0, hh in st["balconies"]:
            out.append(("BALKON", f"Balkon {st['level']}", poly, z0, hh))
        out += [(kind, f"Balkon korkuluğu {st['level']}", poly, z0, hh) for kind, poly, z0, hh in st["rails"]]
        for poly, z0, hh in st["parapets"]:
            out.append(("CAM" if e["b"].glass_rail else "PARAPET", f"Teras korkuluğu {st['level']}", poly, z0, hh))
        for fu in st["furniture"]:
            out += [(kind, fu["name"], poly, z0, hh) for kind, poly, z0, hh in fu["shapes"]]
        for pt in st["points"]:
            out.append(("ELEKTRIK", pt["name"], pt["outline"], pt["z"], pt["h"]))
    for poly, z0, hh in e["roof"]["solids"]:
        out.append(("CATI", "Çatı", poly, z0, hh))
    for poly, z0, hh, kind, _o in _glass_and_doors(e):
        out.append((kind, "Pencere camı" if kind == "CAM" else "Kapı kanadı", poly, z0, hh))
    for p in e["parts"]:
        if p.level:
            out.append((MADE_OF[p.mat], p.name, p.poly, p.z0, p.z1 - p.z0))
    return out


# ── OBJ + MTL ────────────────────────────────────────────────────────────────
def write_obj(plan: dict, path: Path) -> Path:
    """Wavefront OBJ (+ .mtl next to it); y up as renderers expect, metres. On a site every block has its own groups."""
    from core import arch_model as am
    path = Path(path)
    look = am.colours(plan)
    mtl = path.with_suffix(".mtl")
    lines_m = []
    for key, (name, _c) in KINDS.items():
        r, g, bl = look[key]
        lines_m += [f"newmtl {name}", f"Kd {r:.3f} {g:.3f} {bl:.3f}", "Ka 0 0 0", "Ks 0.05 0.05 0.05",
                    f"d {CLEAR.get(key, 1.0)}", "illum 2", ""]
    mtl.write_text("\n".join(lines_m), encoding="utf-8")
    out = [f"# {plan.get('name', 'Bina')} — FRIDAY Mimari stüdyo, metre, Y yukarı", f"mtllib {mtl.name}"]
    vcount = 0

    def emit(face_list):
        nonlocal vcount
        for f in face_list:
            for x, y, z in f:
                out.append(f"v {x:.4f} {z:.4f} {-y:.4f}")          # Z up (architecture) → Y up (OBJ)
            idx = " ".join(str(vcount + i + 1) for i in range(len(f)))
            out.append(f"f {idx}")
            vcount += len(f)
    solids, faces = am.scene(plan, inside=True)
    groups = {}
    for kind, _name, poly, z0, hh, block in solids:
        groups.setdefault((block, kind), []).append(prism_triangles(poly, z0, hh))
    for kind, name, pts, block in faces:
        groups.setdefault((block, kind), []).append([pts, pts[::-1]] if name in ("Çatı", "Kalkan duvar") else [pts])    # sheets from both sides: renderers cull back faces
    for (block, kind), items in groups.items():
        out += [f"g {block + '_Blok_' if block else ''}{KINDS[kind][0].replace(' ', '_')}", f"usemtl {KINDS[kind][0]}"]
        for item in items:
            emit(item)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


# ── SketchUp (Ruby API) ──────────────────────────────────────────────────────
def write_sketchup_rb(plan: dict, path: Path, skp_out: Path | None = None) -> Path:
    """A Ruby script for SketchUp: one undoable operation that builds the building as groups on tags
    (layers) with materials; with skp_out the model is also saved as a .skp file."""
    from core import arch_model as am
    from core import arch_dxf3d
    from plugins import _arch_campus as campus
    name = str(plan.get("name") or "Bina").replace('"', "'").replace("#", "")
    look = am.colours(plan)
    rb = ["# FRIDAY Mimari stüdyo → SketchUp. Çalıştırma: Pencere → Ruby Konsolu → load 'bu dosya'",
          "# ya da SketchUp.exe -RubyStartup \"bu dosya\". Ölçüler metre.",
          "module FridayArch",
          "  def self.poly(pts, z) pts.map { |x, y| Geom::Point3d.new(x.m, y.m, z.m) } end",
          "  # every solid in its own group: touching solids never merge or cut each other",
          "  def self.prism(ents, pts, z0, h, mat)",
          "    g = ents.add_group",
          "    f = g.entities.add_face(poly(pts, z0))",
          "    return unless f",
          "    f.reverse! if f.normal.z > 0",
          "    f.pushpull(-h.m)",
          "    g.entities.grep(Sketchup::Face).each { |x| x.material = mat }",
          "  end",
          "  def self.build",
          "    m = Sketchup.active_model",
          f"    m.start_operation('FRIDAY: {name}', true)",
          "    mats = {}",
          ]
    for key, (mname, _c) in KINDS.items():
        r, g, bl = (v ** (1 / 1.6) for v in look[key])
        rb.append(f"    mats['{key}'] = m.materials['{mname}'] || m.materials.add('{mname}')")
        rb.append(f"    mats['{key}'].color = Sketchup::Color.new({int(r * 255)}, {int(g * 255)}, {int(bl * 255)})")
        if key in CLEAR:
            rb.append(f"    mats['{key}'].alpha = {CLEAR[key]}")
    rb += ["    tags = {}",
           "    root = m.active_entities.add_group",
           f"    root.name = \"{name}\""]
    tag_names = {"DUVAR": "A-DUVAR", "IC_DUVAR": "A-DUVAR-IC", "DOSEME": "A-DOSEME", "CATI": "A-CATI",
                 "BALKON": "A-BALKON", "MERDIVEN": "A-MERDIVEN", "CAM": "A-PENCERE", "KAPI": "A-KAPI",
                 "PARAPET": "A-PARAPET", "MOBILYA": "I-MOBILYA", "KUMAS": "I-MOBILYA", "SIHHI": "P-VITRIFIYE", "ELEKTRIK": "E-ELEKTRIK", "PANEL": "A-CATI",
                 **{k: "L-PEYZAJ" for k in ("SU", "CIM", "YAPRAK", "KUM", "ZEMIN", "TOPRAK")}, **{k: "C-YOL-OTOPARK" for k in ("ASFALT", "PARKE", "CIZGI")}}
    for key in KINDS:
        tname = tag_names.get(key, "A-CEPHE")
        rb.append(f"    tags['{key}'] = m.layers['{tname}'] || m.layers.add('{tname}')")

    def fmt(poly):
        return "[" + ", ".join(f"[{x:.4f}, {y:.4f}]" for x, y in poly) + "]"

    def model(into, solids, faces):
        groups = {}
        for kind, gname, poly, z0, hh in solids:
            groups.setdefault(gname, []).append((kind, poly, z0, hh))                 # a chair is one group, whatever it is made of
        for gname, items in groups.items():
            rb.append(f"    g = {into}.add_group; g.name = \"{gname.replace(chr(34), chr(39)).replace('#', '')}\"; g.layer = tags['{items[0][0]}']")
            for kind, poly, z0, hh in items:
                rb.append(f"    prism(g.entities, {fmt(poly)}, {z0:.4f}, {hh:.4f}, mats['{kind}'])")
        sheets = {}
        for kind, gname, pts in faces:
            sheets.setdefault((kind, gname), []).append(pts)
        for (kind, gname), items in sheets.items():
            rb.append(f"    g = {into}.add_group; g.name = \"{gname}\"; g.layer = tags['{kind}']")
            for pts in items:
                coords = ", ".join(f"Geom::Point3d.new({x:.4f}.m, {y:.4f}.m, {z:.4f}.m)" for x, y, z in pts)
                rb.append(f"    f = g.entities.add_face({coords}); f.material = mats['{kind}'] if f; f.back_material = mats['{kind}'] if f")
    if campus.is_campus(plan):                                                        # a block is a component: edit one and every block like it changes
        for own, group in campus.kinds(plan):
            title = ", ".join(b["name"] for b in group) + f" {plan['campus'].get('noun', 'Blok')}"
            rb.append(f"    d = m.definitions.add(\"{title}\")")
            model("d.entities", *am.building(own))
            for b in group:
                rb.append(f"    i = root.entities.add_instance(d, Geom::Transformation.translation([{b['at'][0]:.4f}.m, {b['at'][1]:.4f}.m, 0]) * "
                          f"Geom::Transformation.rotation(ORIGIN, Z_AXIS, {b['turn']:.4f}.degrees)); i.name = \"{b['label']}\"")
        model("root.entities", campus.solids(plan), [])
    else:
        model("root.entities", *am.building(plan))
    for title, cam in arch_dxf3d.saved_views(plan):                                   # the project's perspectives as scenes
        eye, at = (", ".join(f"{v:.3f}.m" for v in p) for p in (cam.eye, cam.eye + cam.f * 10 if not cam.flat else cam.target))
        rb.append(f"    c = Sketchup::Camera.new([{eye}], [{at}], [0, 0, 1], {'false' if cam.flat else 'true'})")
        rb.append("    c.height = %.3f.m" % (math.dist(cam.eye, cam.target) / 2.4) if cam.flat else f"    c.fov = {cam.fov:g}")
        rb.append(f"    m.active_view.camera = c; m.pages.add(\"{title.replace('_', ' ').title()}\")")
    rb += ["    m.commit_operation",
           "    m.pages.selected_page = m.pages[0] if m.pages.count > 0"]
    if skp_out:
        rb.append(f"    m.save(\"{str(skp_out).replace(chr(92), '/')}\")")
    rb += ["    puts 'FRIDAY: bina kuruldu'",
           "  rescue => err",
           "    m.abort_operation if m",
           "    puts \"FRIDAY: kurulamadı: #{err.message}\"",
           "  end",
           "end",
           "FridayArch.build"]
    Path(path).write_text("\n".join(rb) + "\n", encoding="utf-8")
    return Path(path)


# ── IFC4 ─────────────────────────────────────────────────────────────────────
_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def ifc_guid() -> str:
    """A 22-character IFC GlobalId (compressed UUID)."""
    n = uuid.uuid4().int
    chars = [_B64[(n >> (6 * i)) & 63] for i in range(22)]
    chars[-1] = _B64[(n >> 126) & 3]
    return "".join(reversed(chars))


def _s(text) -> str:
    """An IFC string: non-ASCII as \\X2\\ hex (Turkish letters survive every importer)."""
    out = []
    for ch in str(text):
        if ch == "'":
            out.append("''")
        elif ch == "\\":
            out.append("\\\\")
        elif ord(ch) < 128:
            out.append(ch)
        else:
            out.append(f"\\X2\\{ord(ch):04X}\\X0\\")
    return "'" + "".join(out) + "'"


class _Ifc:
    def __init__(self):
        self.lines = []
        self.n = 0

    def add(self, text) -> str:
        self.n += 1
        self.lines.append(f"#{self.n}={text};")
        return f"#{self.n}"

    def pt(self, *xyz):
        return self.add("IFCCARTESIANPOINT((" + ",".join(f"{float(v):.6f}" for v in xyz) + "))")


def _f(v):
    return f"{float(v):.6f}"


def _door_operation(o) -> str:
    """How an IFC door opens, seen in the direction it opens to: hinges on the left or on the right."""
    right = bool(o["flip"]) != (o["side"] > 0)                 # hinged at the start of the wall; seen from its other side that is the right
    if o["kind"] == "garage":
        return "ROLLINGUP"
    if o["leaf"] == "double" or (o["kind"] == "entrance" and o["width"] > 1.2):
        return "DOUBLE_DOOR_SINGLE_SWING"
    if o["leaf"] == "slide":
        return f"SLIDING_TO_{'LEFT' if right else 'RIGHT'}"
    return f"SINGLE_SWING_{'RIGHT' if right else 'LEFT'}"


def write_ifc(plan: dict, path: Path, author: str = "") -> Path:
    from plugins import _arch_campus as campus
    x = _Ifc()
    owner_person = x.add(f"IFCPERSON($,{_s(author or 'Mimar')},$,$,$,$,$,$)")
    org = x.add("IFCORGANIZATION($,'FRIDAY',$,$,$)")
    pao = x.add(f"IFCPERSONANDORGANIZATION({owner_person},{org},$)")
    app = x.add(f"IFCAPPLICATION({org},'1.0','FRIDAY Mimari studyo','FRIDAY')")
    now = int(time.time())
    hist = x.add(f"IFCOWNERHISTORY({pao},{app},$,.ADDED.,{now},$,$,{now})")
    origin = x.pt(0, 0, 0)
    zdir = x.add("IFCDIRECTION((0.,0.,1.))")
    xdir = x.add("IFCDIRECTION((1.,0.,0.))")
    world = x.add(f"IFCAXIS2PLACEMENT3D({origin},{zdir},{xdir})")
    ctx = x.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{world},$)")
    body_ctx = x.add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,{ctx},$,.MODEL_VIEW.,$)")
    u_len = x.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    u_area = x.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u_vol = x.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    u_ang = x.add("IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)")
    units = x.add(f"IFCUNITASSIGNMENT(({u_len},{u_area},{u_vol},{u_ang}))")
    project = x.add(f"IFCPROJECT('{ifc_guid()}',{hist},{_s(plan.get('name', 'Proje'))},$,$,$,$,({ctx}),{units})")

    def placement(rel_to, z=0.0):
        loc = x.pt(0, 0, z)
        ax = x.add(f"IFCAXIS2PLACEMENT3D({loc},{zdir},{xdir})")
        return x.add(f"IFCLOCALPLACEMENT({rel_to if rel_to else '$'},{ax})")
    site_pl = placement(None)
    site = x.add(f"IFCSITE('{ifc_guid()}',{hist},'Arsa',$,$,{site_pl},$,$,.ELEMENT.,$,$,$,$,$)")
    x.add(f"IFCRELAGGREGATES('{ifc_guid()}',{hist},$,$,{project},({site}))")

    def profile(poly):
        pts = [x.pt(px, py) for px, py in poly]
        pl = x.add("IFCPOLYLINE((" + ",".join(pts + [pts[0]]) + "))")
        return x.add(f"IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,{pl})")

    def extrusion(poly, z0, h):
        pos = x.add(f"IFCAXIS2PLACEMENT3D({x.pt(0, 0, z0)},{zdir},{xdir})")
        return x.add(f"IFCEXTRUDEDAREASOLID({profile(poly)},{pos},{zdir},{_f(h)})")

    def shape(items, kind="SweptSolid"):
        rep = x.add(f"IFCSHAPEREPRESENTATION({body_ctx},'Body','{kind}',(" + ",".join(items) + "))")
        return x.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")

    colours = {}

    def style(kind, item_ids):
        if kind not in colours:
            name, (r, g, bl) = KINDS[kind]
            rgb = x.add(f"IFCCOLOURRGB($,{_f(r)},{_f(g)},{_f(bl)})")
            rend = x.add(f"IFCSURFACESTYLESHADING({rgb},{_f(0.65 if kind == 'CAM' else 0.0)})")
            colours[kind] = x.add(f"IFCSURFACESTYLE({_s(name)},.BOTH.,({rend}))")
        for item in item_ids:
            x.add(f"IFCSTYLEDITEM({item},({colours[kind]}),$)")

    def element(entity, name, pl, items, kind, extra=""):
        for own, item in zip(kind, items) if isinstance(kind, list) else ((kind, i) for i in items):
            style(own, [item])
        return x.add(f"{entity}('{ifc_guid()}',{hist},{_s(name)},$,{_s(name) if '.USERDEFINED.' in extra else '$'},{pl},{shape(items)},$" + extra + ")")       # a type of its own must be named

    def props(obj, pset, values):
        ps = []
        for k, v in values.items():
            if isinstance(v, bool):
                val = f"IFCBOOLEAN(.{'T' if v else 'F'}.)"
            elif isinstance(v, (int, float)):
                val = f"IFCREAL({_f(v)})"
            else:
                val = f"IFCLABEL({_s(v)})"
            ps.append(x.add(f"IFCPROPERTYSINGLEVALUE({_s(k)},$,{val},$)"))
        pset_id = x.add(f"IFCPROPERTYSET('{ifc_guid()}',{hist},{_s(pset)},$,(" + ",".join(ps) + "))")
        x.add(f"IFCRELDEFINESBYPROPERTIES('{ifc_guid()}',{hist},$,$,({obj}),{pset_id})")

    def building(own, name, at=(0.0, 0.0), turn=0.0):
        """One building with its storeys, set down where it stands on the site."""
        e = elements(own)
        b = e["b"]
        a = math.radians(turn)
        way = x.add(f"IFCDIRECTION(({_f(math.cos(a))},{_f(math.sin(a))},0.))") if turn else xdir
        bld_pl = x.add(f"IFCLOCALPLACEMENT({site_pl},{x.add(f'IFCAXIS2PLACEMENT3D({x.pt(*at, 0)},{zdir},{way})')})")
        bld = x.add(f"IFCBUILDING('{ifc_guid()}',{hist},{_s(name)},$,$,{bld_pl},$,$,.ELEMENT.,$,$,$)")
        storeys_ids = []
        for st in e["storeys"]:
            elev = st["z"]
            st_pl = placement(bld_pl, elev)
            sid = x.add(f"IFCBUILDINGSTOREY('{ifc_guid()}',{hist},{_s(st['name'])},$,$,{st_pl},$,$,.ELEMENT.,{_f(elev)})")
            storeys_ids.append(sid)
            contained, spaces = [], []
            local = lambda z: z - elev                                         # noqa: E731 — z inside the storey
            # slab (with the stair hole as a real opening)
            poly, z0, h = st["slab"]
            slab_pl = placement(st_pl)
            slab_type = ".BASESLAB." if st is e["storeys"][0] else (".ROOF." if st["level"] == b.floors else ".FLOOR.")
            slab = element("IFCSLAB", f"Döşeme {st['level']}", slab_pl, [extrusion(poly, local(z0), h)], "DOSEME",
                           f",{slab_type}")
            contained.append(slab)
            for what, outline in st["slab_holes"]:
                op_pl = placement(slab_pl)
                hole = x.add(f"IFCOPENINGELEMENT('{ifc_guid()}',{hist},{_s(what)},$,$,{op_pl},"
                             f"{shape([extrusion(_ccw(outline), local(z0) - 0.05, h + 0.1)])},$,.OPENING.)")
                x.add(f"IFCRELVOIDSELEMENT('{ifc_guid()}',{hist},$,$,{slab},{hole})")
            # walls: the whole wall body, openings cut by opening elements filled with doors/windows
            for w in st["walls"]:
                line = w["line"]
                outline = w["outline"] or _ccw([line.point(0, -w["thickness"] / 2), line.point(line.length, -w["thickness"] / 2),
                                                line.point(line.length, w["thickness"] / 2), line.point(0, w["thickness"] / 2)])
                wpl = placement(st_pl)
                wall = element("IFCWALL", w["name"], wpl, [extrusion(outline, local(w["z"]), w["height"])],
                               w["kind"], ",.STANDARD.")
                props(wall, "Pset_WallCommon", {"IsExternal": w["external"], "LoadBearing": w["external"],
                                                "Reference": f"{w['thickness'] * 100:.0f} cm"})
                contained.append(wall)
                for o in w["openings"]:
                    cut = 0.2
                    p = [line.point(o["u"] - o["width"] / 2, -w["thickness"] / 2 - cut),
                         line.point(o["u"] + o["width"] / 2, -w["thickness"] / 2 - cut),
                         line.point(o["u"] + o["width"] / 2, w["thickness"] / 2 + cut),
                         line.point(o["u"] - o["width"] / 2, w["thickness"] / 2 + cut)]
                    op_pl = placement(wpl)
                    opening = x.add(f"IFCOPENINGELEMENT('{ifc_guid()}',{hist},'Boşluk',$,$,{op_pl},"
                                    f"{shape([extrusion(_ccw(p), local(w['z']) + o['bottom'], o['height'])])},$,.OPENING.)")
                    x.add(f"IFCRELVOIDSELEMENT('{ifc_guid()}',{hist},$,$,{wall},{opening})")
                    if o["leaf"] == "none":                                    # an open passage: a hole in the wall, no door in it
                        continue
                    pane = [line.point(o["u"] - o["width"] / 2, -0.03), line.point(o["u"] + o["width"] / 2, -0.03),
                            line.point(o["u"] + o["width"] / 2, 0.03), line.point(o["u"] - o["width"] / 2, 0.03)]
                    fill_pl = placement(op_pl)
                    solid = extrusion(_ccw(pane), local(w["z"]) + o["bottom"], o["height"])
                    if o["kind"] == "window":
                        fill = element("IFCWINDOW", "Pencere", fill_pl, [solid], "CAM",
                                       f",{_f(o['height'])},{_f(o['width'])},.WINDOW.,.SINGLE_PANEL.,$")
                    else:
                        label = {"entrance": "Giriş kapısı", "balcony": "Teras / balkon kapısı", "garage": "Garaj kapısı"}.get(o["kind"], "Kapı")
                        fill = element("IFCDOOR", label, fill_pl, [solid], "KAPI",
                                       f",{_f(o['height'])},{_f(o['width'])},.DOOR.,.{_door_operation(o)}.,$")
                    x.add(f"IFCRELFILLSELEMENT('{ifc_guid()}',{hist},$,$,{opening},{fill})")
                    contained.append(fill)
            if st["stairs"]:
                items = [extrusion(poly, local(z0), h) for poly, z0, h in st["stairs"]]
                of = b.cellar if st["level"] < 0 else b
                stair = element("IFCSTAIR", f"Merdiven {st['level']}", placement(st_pl), items, "MERDIVEN",
                                ",.HALF_TURN_STAIR." if len(of.stair()["flights"]) == 2 else ",.STRAIGHT_RUN_STAIR.")
                s_ = of.stair()
                props(stair, "Pset_StairCommon", {"NumberOfRiser": s_["steps"], "RiserHeight": s_["riser"],
                                                  "TreadLength": s_["flights"][0][6]})
                contained.append(stair)
            for k, (poly, z0, h) in enumerate(st["balconies"]):
                contained.append(element("IFCSLAB", f"Balkon {st['level']}-{k + 1}", placement(st_pl),
                                         [extrusion(poly, local(z0), h)], "BALKON", ",.LANDING."))
            if st["rails"]:
                contained.append(element("IFCRAILING", f"Balkon korkuluğu {st['level']}", placement(st_pl), [extrusion(q, local(z0), hh) for _k, q, z0, hh in st["rails"]],
                                         [k for k, *_ in st["rails"]], ",.GUARDRAIL."))
            for k, (poly, z0, h) in enumerate(st["parapets"]):
                contained.append(element("IFCRAILING", f"Teras korkuluğu {k + 1}", placement(st_pl),
                                         [extrusion(poly, local(z0), h)], "CAM" if b.glass_rail else "PARAPET", ",.BALUSTRADE." if b.glass_rail else ",.PARAPET."))
            for fu in st["furniture"]:
                solid = [extrusion(q, local(z0), hh) for _k, q, z0, hh in fu["shapes"]]
                look = [k for k, *_ in fu["shapes"]]
                if fu["kind"] in SANITARY:
                    contained.append(element("IFCSANITARYTERMINAL", fu["name"], placement(st_pl), solid, look,
                                             f",{SANITARY[fu['kind']]}"))
                elif fu["kind"] in ("counter", "fridge", "washer", "tv", "shoe", "nightstand"):
                    contained.append(element("IFCFURNISHINGELEMENT", fu["name"], placement(st_pl), solid, look, ""))
                else:
                    contained.append(element("IFCFURNITURE", fu["name"], placement(st_pl), solid, look,
                                             f",{FURNITURE_TYPE.get(fu['kind'], '.NOTDEFINED.')}"))
            for pt in st["points"]:
                solid = [extrusion(pt["outline"], local(pt["z"]), pt["h"])]
                entity, ptype = {"light": ("IFCLIGHTFIXTURE", ".POINTSOURCE."),
                                 "outlet": ("IFCOUTLET", ".DATAOUTLET." if pt["kind"] in ("data",) else
                                            ".AUDIOVISUALOUTLET." if pt["kind"] == "tv" else ".POWEROUTLET."),
                                 "switch": ("IFCSWITCHINGDEVICE", ".TOGGLESWITCH."),
                                 "board": ("IFCELECTRICDISTRIBUTIONBOARD", ".DISTRIBUTIONBOARD.")}[pt["ifc"]]
                contained.append(element(entity, pt["name"], placement(st_pl), solid, "ELEKTRIK", f",{ptype}"))
            for sp in st["spaces"]:
                sp_pl = placement(st_pl)
                sp_id = x.add(f"IFCSPACE('{ifc_guid()}',{hist},{_s(sp['name'])},$,$,{sp_pl},"
                              f"{shape([extrusion(sp['outline'], local(sp['z']), sp['height'])])},{_s(sp['name'])},"
                              ".ELEMENT.,.INTERNAL.,$)")
                area = x.add(f"IFCQUANTITYAREA('NetFloorArea',$,$,{_f(sp['area'])},$)")
                qto = x.add(f"IFCELEMENTQUANTITY('{ifc_guid()}',{hist},'Qto_SpaceBaseQuantities',$,$,({area}))")
                x.add(f"IFCRELDEFINESBYPROPERTIES('{ifc_guid()}',{hist},$,$,({sp_id}),{qto})")
                spaces.append(sp_id)
            if st["level"] == b.floors:                                        # the roof belongs to the top storey
                items = [extrusion(poly, local(z0), h) for poly, z0, h in e["roof"]["solids"]]
                faces = []
                for q in e["roof"]["faces"]:
                    pts = []
                    for p_ in q:
                        if not pts or math.dist(p_, pts[-1]) > 1e-9:
                            pts.append(p_)
                    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-9:
                        pts = pts[:-1]
                    if len(pts) >= 3:
                        loop = x.add("IFCPOLYLOOP((" + ",".join(x.pt(px, py, local(pz)) for px, py, pz in pts) + "))")
                        bound = x.add(f"IFCFACEOUTERBOUND({loop},.T.)")
                        faces.append(x.add(f"IFCFACE(({bound}))"))
                if faces:
                    shell = x.add("IFCOPENSHELL((" + ",".join(faces) + "))")
                    items.append(x.add(f"IFCSHELLBASEDSURFACEMODEL(({shell}))"))
                if items:
                    kind = "SweptSolid" if not faces else "SurfaceModel" if not e["roof"]["solids"] else "SurfaceModel"
                    style("CATI", items)
                    rep = x.add(f"IFCSHAPEREPRESENTATION({body_ctx},'Body','{kind}',(" + ",".join(items) + "))")
                    pds = x.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")
                    roof_type = {"flat": ".FLAT_ROOF.", "gable": ".GABLE_ROOF.", "hip": ".HIP_ROOF.", "shed": ".SHED_ROOF."}.get(b.roof_type, ".NOTDEFINED.")
                    contained.append(x.add(f"IFCROOF('{ifc_guid()}',{hist},'Çatı',$,$,{placement(st_pl)},{pds},$,{roof_type})"))
            for p in e["parts"]:                                               # each on the storey it starts from
                if (-1 if p.z0 < -1e-6 and b.cellar else min(b.floors, max(0, math.floor(p.z0 / b.fh + 1e-6)))) != st["level"]:
                    continue
                kind = MADE_OF[p.mat]
                if p.level:
                    entity, tail = {"asansor": ("IFCTRANSPORTELEMENT", ",.ELEVATOR."), "galeri": ("IFCRAILING", ",.GUARDRAIL.")}.get(p.kind, ("IFCBUILDINGELEMENTPROXY", ",.ELEMENT."))
                    contained.append(element(entity, p.name, placement(st_pl), [extrusion(_ccw(p.poly), local(p.z0), p.z1 - p.z0)], kind, tail))
                    continue
                made = []
                for q in p.faces():
                    loop = x.add("IFCPOLYLOOP((" + ",".join(x.pt(px, py, local(pz)) for px, py, pz in q) + "))")
                    made.append(x.add(f"IFCFACE(({x.add(f'IFCFACEOUTERBOUND({loop},.T.)')}))"))
                solid = x.add(f"IFCFACETEDBREP({x.add('IFCCLOSEDSHELL((' + ','.join(made) + '))')})")
                style(kind, [solid])
                contained.append(x.add(f"IFCBUILDINGELEMENTPROXY('{ifc_guid()}',{hist},{_s(p.name)},$,$,{placement(st_pl)},{shape([solid], 'Brep')},$,.ELEMENT.)"))
            if contained:
                x.add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{ifc_guid()}',{hist},$,$,(" + ",".join(contained) + f"),{sid})")
            if spaces:
                x.add(f"IFCRELAGGREGATES('{ifc_guid()}',{hist},$,$,{sid},(" + ",".join(spaces) + "))")
        x.add(f"IFCRELAGGREGATES('{ifc_guid()}',{hist},$,$,{bld},(" + ",".join(storeys_ids) + "))")
        return bld

    if campus.is_campus(plan):
        made = [building(c["plan"], c["label"], c["at"], c["turn"]) for c in campus.placed(plan)]
        land = []
        for kind, name, poly, z0, h in campus.solids(plan):
            land.append(element("IFCGEOGRAPHICELEMENT" if kind in ("CIM", "YAPRAK") else "IFCBUILDINGELEMENTPROXY", name, placement(site_pl), [extrusion(_ccw(poly), z0, h)], kind,
                                ",.TERRAIN." if kind == "CIM" else ",.NOTDEFINED." if kind == "YAPRAK" else ",.ELEMENT."))
        x.add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{ifc_guid()}',{hist},$,$,(" + ",".join(land) + f"),{site})")
    else:
        made = [building(plan, plan.get("name", "Bina"))]
    x.add(f"IFCRELAGGREGATES('{ifc_guid()}',{hist},$,$,{site},(" + ",".join(made) + "))")
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    head = ["ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('ViewDefinition [DesignTransferView]'),'2;1');",
            f"FILE_NAME({_s(Path(path).name)},'{stamp}',({_s(author or 'Mimar')}),('FRIDAY'),'FRIDAY Mimari studyo',"
            "'FRIDAY','');", "FILE_SCHEMA(('IFC4'));", "ENDSEC;", "DATA;"]
    Path(path).write_text("\n".join(head + x.lines + ["ENDSEC;", "END-ISO-10303-21;"]) + "\n", encoding="utf-8")
    return Path(path)


# ── quality control: open what was written ───────────────────────────────────
def verify(path: Path) -> tuple[bool, str]:
    """(ok, what is inside) — every file read back the way the receiving program would start reading it."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        return False, f"{path.name}: dosya yok ya da boş"
    ext = path.suffix.lower()
    try:
        if ext == ".dxf":
            text = path.read_bytes().decode("cp1254", errors="replace")
            ents = text.count("\n0\nLINE") + text.count("\n0\nPOLYLINE") + text.count("\n0\n3DFACE") \
                + text.count("\n0\nTEXT") + text.count("\n0\nSOLID") + text.count("\n0\nLWPOLYLINE") + text.count("\n0\nDIMENSION")
            ok = "ENTITIES" in text and text.rstrip().endswith("EOF") and ents > 0
            return ok, f"{path.name}: {ents} çizim nesnesi" + ("" if ok else " — dosya eksik bitmiş")
        if ext == ".pdf":
            data = path.read_bytes()
            counts = __import__("re").findall(rb"/Count (\d+)", data)       # each sheet added writes the whole page tree again: the last one stands
            pages = int(counts[-1]) if counts else 0
            ok = data.startswith(b"%PDF") and b"%%EOF" in data[-1024:] and pages > 0
            return ok, f"{path.name}: {pages} sayfa"
        if ext in (".png", ".jpg", ".jpeg"):
            from PIL import Image
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:
                return True, f"{path.name}: {im.width}×{im.height}"
        if ext == ".ifc":
            text = path.read_text(encoding="utf-8")
            counts = {k: text.count(f"={k}(") for k in ("IFCWALL", "IFCSLAB", "IFCWINDOW", "IFCDOOR",
                                                        "IFCBUILDINGSTOREY", "IFCSPACE")}
            ids = [int(line.split("=", 1)[0][1:]) for line in text.splitlines() if line.startswith("#")]
            refs = {int(r) for r in __import__("re").findall(r"#(\d+)", "\n".join(
                line.split("=", 1)[1] for line in text.splitlines() if line.startswith("#")))}
            dangling = refs - set(ids)
            ok = text.startswith("ISO-10303-21;") and "FILE_SCHEMA(('IFC4'))" in text and counts["IFCWALL"] > 0 \
                and not dangling
            return ok, (f"{path.name}: {counts['IFCBUILDINGSTOREY']} kat, {counts['IFCWALL']} duvar, "
                        f"{counts['IFCSLAB']} döşeme, {counts['IFCWINDOW']} pencere, {counts['IFCDOOR']} kapı, "
                        f"{counts['IFCSPACE']} mahal" + (f" — {len(dangling)} kopuk bağlantı" if dangling else ""))
        if ext == ".obj":
            text = path.read_text(encoding="utf-8")
            v = text.count("\nv ")
            f = text.count("\nf ")
            ok = v > 0 and f > 0 and path.with_suffix(".mtl").is_file()
            return ok, f"{path.name}: {v} köşe, {f} yüz" + ("" if ok else " — malzeme dosyası eksik")
        if ext == ".rb":
            text = path.read_text(encoding="utf-8")
            opens = sum(text.count(k) for k in ("module ", "def ", " do", "begin")) - text.count("rescue") * 0
            ok = "FridayArch.build" in text and text.count("start_operation") == 1 and "commit_operation" in text
            return ok, f"{path.name}: SketchUp betiği, {text.count('prism(')} katı"
        return True, f"{path.name}: {path.stat().st_size // 1024} KB"
    except Exception as exc:
        return False, f"{path.name}: açılamadı ({type(exc).__name__}: {exc})"
