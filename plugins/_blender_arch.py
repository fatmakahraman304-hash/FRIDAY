"""FRIDAY's architecture engine — loaded inside Blender after _blender_kit.py
(it uses box(), assign(), the materials …). The model describes a building as
a plan (a dict); this file turns the plan into exact geometry, so walls meet,
slabs sit on walls, windows and doors are real holes with frames and glass,
stairs climb from slab to slab and the roof sits on the top slab.

Coordinates: the footprint is centred on the origin, x = width (left→right),
y = depth; the FRONT facade faces -y. Metres.

    building(plan) -> the building's root empty
    plan = {
      "name": "Apartman", "width": 16, "depth": 11, "floors": 4, "floor_height": 3.0,
      "wall": 0.25, "inner_wall": 0.12, "slab": 0.2,
      "rooms": [{"name": "Salon", "rect": [x0, y0, x1, y1]}, ...],   # same plan on every floor …
      "floor_rooms": {"0": [...]},                                      # … or per floor (key = floor index)
      "windows": {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 3.2, "sides": ["front","back","left","right"]},
      "entrance": {"side": "front", "x": 0.0, "width": 1.6, "height": 2.5, "canopy": true},
      "balconies": {"side": "front", "width": 3.6, "depth": 1.4, "from_floor": 1, "positions": [-4.5, 4.5],
                    "rail": "glass" | "metal"},
      "stairs": {"rect": [x0, y0, x1, y1]},
      "roof": {"type": "gable" | "hip" | "flat", "pitch": 30, "overhang": 0.5},
      "style": {"facade": "plaster" | "brick" | "stone", "facade_color": [r,g,b], "base_color": [r,g,b],
                "roof_color": [r,g,b], "frame_color": [r,g,b], "door_color": [r,g,b]}
    }
    outdoor(target=None)  — grass site, sun, sky, architectural camera (instead of studio() for buildings)

Shapes: "footprint" (any outline, curved walls as {"arc": …}) and "floor_footprints" (setbacks → terraces) come
from plugins/_arch_layout.py, the geometry the drawings and AutoCAD use too; stairs: {"rect", "type": "auto" |
"straight" | "u", "riser", "handrail"} — steps, landings and handrails from the same stair_flights().
"""
from __future__ import annotations

import json
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

EPS = 1e-4


# ── low-level: meshes from boxes, booleans baked into the mesh ───────────────

def _boxes_mesh(name, boxes, soft=0.0, upright=False):
    """One object made of several boxes: boxes = [(centre, size, rot_z_deg), ...] (world). Each box carries its own wood grain (the UV map
    "Damar", in metres: along its longest edge, or upwards when `upright`); `soft` rounds its edges — a cushion is no brick."""
    bm = bmesh.new()
    grain = bm.loops.layers.uv.new("Damar")
    for n, (centre, size, rz, *basin) in enumerate(boxes):
        geom = bmesh.ops.create_cube(bm, size=1.0)
        verts = geom["verts"]
        bmesh.ops.scale(bm, vec=Vector(size), verts=verts)
        if basin:                                              # hollowed from above: (thickness of its rim, depth)
            rim, deep = basin[0]
            top = max({f for v in verts for f in v.link_faces}, key=lambda f: f.calc_center_median().z)
            top.normal_update()
            bmesh.ops.inset_region(bm, faces=[top], thickness=rim, use_even_offset=True)
            bmesh.ops.translate(bm, vec=Vector((0, 0, -deep)), verts=list(top.verts))
            verts = list(set(verts) | set(top.verts))
        if soft:
            edges = list({e for v in verts for e in v.link_edges})
            r = min(soft, min(size) * 0.45)
            made = bmesh.ops.bevel(bm, geom=edges, offset=r, offset_type="OFFSET", segments=4 if soft > 0.01 else 1, profile=0.5, affect="EDGES")
            verts = list({v for v in verts if v.is_valid} | {v for f in made["faces"] for v in f.verts})
        along = 2 if upright else max(range(3), key=lambda k: size[k])
        one, two = (k for k in range(3) if k != along)
        for face in {f for v in verts for f in v.link_faces}:
            face.normal_update()
            face.smooth = bool(soft > 0.01 and max(e.calc_length() for e in face.edges) < 3 * soft)
            side = max(range(3), key=lambda k: abs(face.normal[k]) if face.normal.length else abs(face.calc_center_median()[k]))
            for loop in face.loops:
                p = loop.vert.co
                uv = (p[one], p[two]) if side == along else (p[along], p[two if side == one else one])
                loop[grain].uv = (uv[0] + n * 0.37, uv[1] + n * 1.73 + (0.61 if side == one else 0.0))   # no two boards alike
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=_rot(rz), verts=verts)
        bmesh.ops.translate(bm, vec=Vector(centre), verts=verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _rot(deg):
    return Matrix.Rotation(math.radians(deg), 3, "Z")


def _bake(obj):
    """Apply every modifier into the mesh (no operators, works headless)."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    old = obj.data
    obj.modifiers.clear()
    obj.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return obj


def _cut(obj, cutters, name="Boşluk"):
    """Holes: subtract the cutter boxes from obj and bake the result."""
    if not cutters:
        return obj
    cutter = _boxes_mesh(f"{obj.name} {name}", cutters)
    mod = obj.modifiers.new(name, "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    try:
        mod.solver = "EXACT"
    except Exception as _exc:
        print(f"[yutulan hata] _blender_arch.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
    _bake(obj)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return obj


def _anchor(name, loc, rz):
    """An empty at an opening; parts are built in its local frame (x along the wall, y outward, z up)."""
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.location = loc
    e.rotation_euler = (0, 0, math.radians(rz))
    e.empty_display_size = 0.2
    return e


def _part(parent, obj):
    obj.parent = parent
    return obj


# ── walls, openings, windows, doors ──────────────────────────────────────────

class Wall:
    """A straight wall from a to b (2D), z0..z0+h, thickness t, with openings along it."""

    def __init__(self, name, a, b, z0, h, t, outward=None, quad=None):
        self.quad = quad            # a mitred outline (4 points) instead of a plain box: angled corners close exactly
        self.name, self.a, self.b, self.z0, self.h, self.t = name, Vector((*a, 0)), Vector((*b, 0)), z0, h, t
        d = self.b - self.a
        self.length = d.length
        self.dir = d.normalized()
        self.rz = math.degrees(math.atan2(d.y, d.x))
        self.normal = Vector((self.dir.y, -self.dir.x, 0)) if outward is None else Vector((*outward, 0)).normalized()
        self.openings = []          # (u from a, width, bottom above z0, height, kind)

    def add(self, u, width, bottom, height, kind):
        u = min(max(u, width / 2 + 0.15), self.length - width / 2 - 0.15)
        if width + 0.3 > self.length or bottom + height > self.h - 0.05:
            return None
        for ou, ow, *_ in self.openings:                      # never two holes on top of each other
            if abs(ou - u) < (ow + width) / 2 + 0.2:
                return None
        self.openings.append((u, width, bottom, height, kind))
        return u

    def point(self, u, z):
        p = self.a + self.dir * u
        return Vector((p.x, p.y, self.z0 + z))

    def build(self, material):
        if self.quad:
            q = list(self.quad)
            if (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[1][1] - q[0][1]) * (q[2][0] - q[0][0]) < 0:
                q.reverse()
            obj = _prism(self.name, q, self.z0, self.z0 + self.h)
        else:
            mid = (self.a + self.b) / 2
            obj = _boxes_mesh(self.name, [((mid.x, mid.y, self.z0 + self.h / 2), (self.length, self.t, self.h), self.rz)])
        cutters = []
        for u, w, bottom, height, _kind in self.openings:
            c = self.point(u, bottom + height / 2)
            cutters.append(((c.x, c.y, c.z), (w, self.t + 0.4, height), self.rz))
        _cut(obj, cutters)
        assign(obj, material)
        return obj


def _plastered_inside(obj, wall, material):
    """The inner half of an outer wall, jambs too, gets the inner plaster: a brick house is not brick in its bedrooms. The facade stays the
    mesh's first material."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    middle = (wall.a + wall.b) / 2
    if wall.quad:
        q = [Vector((*p[:2], 0)) for p in wall.quad]
        middle = sum(q, Vector((0, 0, 0))) / len(q)
    bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=middle, plane_no=wall.normal, dist=1e-5)
    obj.data.materials.append(material)
    for face in bm.faces:
        face.material_index = int((face.calc_center_median() - middle).dot(wall.normal) < -1e-4)
    bm.to_mesh(obj.data)
    bm.free()


def dress(obj, mat):
    """Another facade on a wall; what it has on its inside stays."""
    if len(obj.data.materials) > 1:
        obj.data.materials[0] = mat
        return obj
    return assign(obj, mat)


def _wall_faces(f, rect):
    """The pieces of wall one sees from inside a room: (runs along x?, face, which way the room lies, from, to, openings (from, to, bottom, top))."""
    x0, y0, x1, y1 = rect
    out = []
    for w in f.walls:
        (ax, ay), (bx, by) = w.a[:2], w.b[:2]
        along_x = abs(ay - by) < 1e-6
        if not along_x and abs(ax - bx) > 1e-6:
            continue                                             # an angled wall
        at, lo, hi, near, far = (ay, x0, x1, y0, y1) if along_x else (ax, y0, y1, x0, x1)
        tol = w.t / 2 + 0.12
        inward = 1 if abs(at - near) <= tol else -1 if abs(at - far) <= tol else 0
        s, e = sorted((ax, bx) if along_x else (ay, by))
        s, e = max(s, lo), min(e, hi)
        if not inward or e - s < 0.05:
            continue
        holes = []
        for o in w.openings:
            c = w.point(o.u)[0 if along_x else 1]
            holes.append((max(s, c - o.width / 2), min(e, c + o.width / 2), o.bottom, o.bottom + o.height))
        out.append((along_x, at + inward * w.t / 2, inward, s, e, sorted(h for h in holes if h[1] - h[0] > 0.01)))
    return out


def _on_wall(face, thick, s, e, z0, z1):
    along_x, at, inward = face
    u, n = (s + e) / 2, at + inward * thick / 2
    return (((u, n, (z0 + z1) / 2), (e - s, thick, z1 - z0), 0) if along_x else ((n, u, (z0 + z1) / 2), (thick, e - s, z1 - z0), 0))


def skirting(b, mats):
    """What dresses the foot of the walls: a strip in every dry room, open at doors and at glass that reaches the floor; tiles from floor
    to ceiling where there is water."""
    ai = _interior()
    for f in b.levels:
        strips, tiles = [], []
        for room in b.rooms_of(f.level):
            kind = ai.room_type(room.get("name"))
            if kind in ("stairs", "shaft"):
                continue
            try:
                faces = _wall_faces(f, ai._norm(room["rect"]))
            except (KeyError, TypeError, ValueError):
                continue
            for along_x, at, inward, s, e, holes in faces:
                face, cur = (along_x, at, inward), s
                if kind in ("bath", "wc"):
                    top = b.wall_h
                    for u0, u1, z0, z1 in holes + [(e, e, 0.0, 0.0)]:
                        if u0 - cur > 0.01:
                            tiles.append(_on_wall(face, 0.008, cur, u0, f.z, f.z + top))
                        if u1 > u0:
                            tiles += [_on_wall(face, 0.008, u0, u1, f.z + lo, f.z + hi) for lo, hi in ((0.0, z0), (z1, top)) if hi - lo > 0.02]
                        cur = max(cur, u1)
                    continue
                for u0, u1, z0, _z1 in holes + [(e, e, 0.0, 0.0)]:
                    if z0 >= 0.1:
                        continue
                    if u0 - cur > 0.05:
                        strips.append(_on_wall(face, 0.012, cur, u0, f.z, f.z + 0.08))
                    cur = max(cur, u1)
        if strips:
            assign(_boxes_mesh(f"Süpürgelik {f.level}", strips), mats["skirting"])
        if tiles:
            assign(_boxes_mesh(f"Duvar seramiği {f.level}", tiles), wall_tiles("Duvar seramiği"))


def wall_tiles(name, color=(0.74, 0.76, 0.75), size=(0.6, 0.3)):
    """Glazed wall tiles, 60 × 30 cm with a thin joint."""
    mat, nt, bsdf = _principled(name)
    br = nt.nodes.new("ShaderNodeTexBrick")
    c = Vector(color)
    br.inputs["Color1"].default_value, br.inputs["Color2"].default_value = (*c, 1), (*(c * 0.96), 1)
    br.inputs["Mortar"].default_value = (*(c * 0.55), 1)
    br.inputs["Scale"].default_value, br.inputs["Mortar Size"].default_value = 1.0, 0.0025
    br.inputs["Brick Width"].default_value, br.inputs["Row Height"].default_value = size
    br.offset = 0.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.invert = 0.2, True
    nt.links.new(_wall_uv(nt), br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.18)
    return mat


def window(name, wall, u, width, height, bottom, mats):
    """Frame, mullion/transom, glass and an outside sill, fitted in a wall opening."""
    c = wall.point(u, bottom + height / 2)
    rz = math.degrees(math.atan2(wall.normal.y, wall.normal.x)) - 90.0     # local -y … +y = inside … outside
    e = _anchor(name, c, rz)
    f, d = (0.045 if mats.get("modern") else 0.065), min(0.09, wall.t * 0.6)
    if mats.get("modern") and bottom < 0.2:                 # floor-to-ceiling glass: slim frame, panels ~1.3 m
        parts = [box(f"{name} kasa sol", (f, d, height), (-width / 2 + f / 2, 0, 0), bevel=0.002),
                 box(f"{name} kasa sağ", (f, d, height), (width / 2 - f / 2, 0, 0), bevel=0.002),
                 box(f"{name} kasa üst", (width - 2 * f, d, f), (0, 0, height / 2 - f / 2), bevel=0.002),
                 box(f"{name} kasa alt", (width - 2 * f, d, f), (0, 0, -height / 2 + f / 2), bevel=0.002)]
        panels = max(1, round(width / 1.3))
        for k in range(1, panels):
            parts.append(box(f"{name} kayıt {k}", (f * 0.8, d * 0.9, height - 2 * f),
                             (-width / 2 + width * k / panels, 0, 0), bevel=0.002))
        for p in parts:
            assign(_part(e, p), mats["frame"])
        glass_ = box(f"{name} cam", (width - 2 * f + 0.002, 0.012, height - 2 * f + 0.002), (0, 0, 0), bevel=0)
        assign(_part(e, glass_), mats["glass"])
        return e
    parts = [box(f"{name} kasa sol", (f, d, height), (-width / 2 + f / 2, 0, 0), bevel=0.004),
             box(f"{name} kasa sağ", (f, d, height), (width / 2 - f / 2, 0, 0), bevel=0.004),
             box(f"{name} kasa üst", (width - 2 * f, d, f), (0, 0, height / 2 - f / 2), bevel=0.004),
             box(f"{name} kasa alt", (width - 2 * f, d, f), (0, 0, -height / 2 + f / 2), bevel=0.004)]
    if width > 1.1:
        parts.append(box(f"{name} kayıt", (f * 0.8, d * 0.9, height - 2 * f), (0, 0, 0), bevel=0.003))
    if height > 1.6:
        parts.append(box(f"{name} vasistas kaydı", (width - 2 * f, d * 0.9, f * 0.8), (0, 0, height / 2 - 0.45), bevel=0.003))
    for p in parts:
        assign(_part(e, p), mats["frame"])
    glass_ = box(f"{name} cam", (width - 2 * f + 0.002, 0.012, height - 2 * f + 0.002), (0, 0, 0), bevel=0)
    assign(_part(e, glass_), mats["glass"])
    sill = box(f"{name} denizlik", (width + 0.12, wall.t / 2 + 0.06, 0.04),
               (0, wall.t / 4 + 0.03, -height / 2 - 0.02), bevel=0.006)
    assign(_part(e, sill), mats["sill"])
    return e


def door(name, wall, u, width, height, mats, outside_step=False, flip=False, leaf="swing", side=-1):
    """A door in its frame. leaf: swing | double | slide (hung on the face of the wall on its side) | none (the lined passage only)."""
    c = wall.point(u, height / 2)
    rz = math.degrees(math.atan2(wall.normal.y, wall.normal.x)) - 90.0
    e = _anchor(name, c, rz)
    f, d = 0.07, min(0.11, wall.t * 0.7)
    for p in (box(f"{name} kasa sol", (f, d, height), (-width / 2 + f / 2, 0, 0), bevel=0.004),
              box(f"{name} kasa sağ", (f, d, height), (width / 2 - f / 2, 0, 0), bevel=0.004),
              box(f"{name} kasa üst", (width - 2 * f, d, f), (0, 0, height / 2 - f / 2), bevel=0.004)):
        assign(_part(e, p), mats["frame"])
    if leaf == "none":
        return e
    double = leaf == "double" or (leaf == "swing" and width - 2 * f > 1.2)
    latch = 1 if flip else -1                                # local x runs against the wall: hinged at its start, the latch is at -x
    off = (latch * 0.5 * width, side * (wall.t / 2 + 0.03)) if leaf == "slide" else (0, 0)      # drawn half open, beside its opening
    if leaf == "lift":                                       # two steel panels that meet in the middle
        for s in (-1, 1):
            assign(_part(e, box(f"{name} panel {s}", (width / 2 - f - 0.004, 0.04, height - f), (s * (width - 2 * f) / 4, 0, -f / 2), bevel=0.002)), mats["metal"])
        return e
    panel = box(f"{name} kanat", (width - 2 * f, 0.045, height - f), (off[0], off[1], -f / 2), bevel=0.005)
    assign(_part(e, panel), mats["door"])
    if double:                                               # a centre line between the two leaves
        line = box(f"{name} orta", (0.012, 0.05, height - f), (0, 0, -f / 2), bevel=0)
        assign(_part(e, line), mats["frame"])
    handle = cylinder(f"{name} kol", 0.012, 0.14, (off[0] + (latch * 0.09 if double else latch * (width / 2 - f - 0.09)), off[1] + (0.045 if side < 0 or leaf != "slide" else 0.05), 0.0), rot=(90, 0, 0), bevel=0.001)
    assign(_part(e, handle), mats["metal"])
    if outside_step:
        step = box(f"{name} basamak", (width + 0.6, 0.45, 0.16), (0, wall.t / 2 + 0.225, -height / 2 - 0.08), bevel=0.01)
        assign(_part(e, step), mats["base"])
    return e


# ── materials for buildings ──────────────────────────────────────────────────

def _wall_uv(nt):
    """(x + y, z): runs along any axis-aligned wall, so bricks lie flat on every facade."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs[0], add.inputs[0])
    nt.links.new(sep.outputs[1], add.inputs[1])
    nt.links.new(add.outputs[0], comb.inputs[0])
    nt.links.new(sep.outputs[2], comb.inputs[1])
    return comb.outputs[0]


def brick(name, color=(0.55, 0.22, 0.14), mortar=(0.75, 0.73, 0.7)):
    mat, nt, bsdf = _principled(name)
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Color1"].default_value = (*color, 1)
    br.inputs["Color2"].default_value = (*(Vector(color) * 0.8), 1)
    br.inputs["Mortar"].default_value = (*mortar, 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.01
    br.inputs["Brick Width"].default_value = 0.25          # a real brick: 25 × 6.5 cm
    br.inputs["Row Height"].default_value = 0.075
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.3
    nt.links.new(_wall_uv(nt), br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.85)
    return mat


def in_metres(nt, *textures, scale=(1.0, 1.0, 1.0)):
    """Lets textures measure in metres. Left alone a noise is stretched over the object's own box: the lawn, a slab as wide as the horizon,
    was one single patch, and a tree trunk's bark ran in streaks as long as the trunk."""
    tc, mp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    for t in textures:
        nt.links.new(mp.outputs[0], t.inputs["Vector"])


def lawn(name, dark=(0.045, 0.1, 0.02), light=(0.15, 0.24, 0.06)):
    """Grass: patches some metres wide, tufts within them, blades as a bump."""
    mat, nt, bsdf = _principled(name)
    noise, tuft, fine = (nt.nodes.new("ShaderNodeTexNoise") for _ in range(3))
    for n, size_, detail in ((noise, 0.3, 6.0), (tuft, 7.0, 12.0), (fine, 45.0, 4.0)):
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = size_, detail
        n.inputs["Roughness"].default_value = 0.65
    in_metres(nt, noise, tuft, fine)
    both = nt.nodes.new("ShaderNodeMath")
    both.operation = "MULTIPLY_ADD"                         # half the wide patches, half the tufts
    both.inputs[1].default_value = 0.45
    half = nt.nodes.new("ShaderNodeMath")
    half.operation = "MULTIPLY"
    half.inputs[1].default_value = 0.55
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.36, 0.64
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.9, 0.04
    nt.links.new(tuft.outputs["Fac"], half.inputs[0])
    nt.links.new(noise.outputs["Fac"], both.inputs[0])
    nt.links.new(half.outputs[0], both.inputs[2])
    nt.links.new(both.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.95)
    return mat


def plaster(name, color=(0.86, 0.83, 0.77)):
    mat, nt, bsdf = _principled(name)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0
    noise.inputs["Detail"].default_value = 10.0
    in_metres(nt, noise)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    c = Vector(color)
    ramp.color_ramp.elements[0].color = (*(c * 0.92), 1)
    ramp.color_ramp.elements[1].color = (*c, 1)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.9)
    return mat


def roof_tiles(name, color=(0.45, 0.13, 0.08)):
    mat, nt, bsdf = _principled(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Color1"].default_value = (*color, 1)
    br.inputs["Color2"].default_value = (*(Vector(color) * 0.75), 1)
    br.inputs["Mortar"].default_value = (*(Vector(color) * 0.35), 1)
    br.inputs["Scale"].default_value = 3.0
    br.inputs["Mortar Size"].default_value = 0.01
    br.inputs["Brick Width"].default_value = 0.5
    br.inputs["Row Height"].default_value = 0.3
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.5
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.6)
    return mat


def _materials(style):
    s = style or {}
    facade_kind = s.get("facade", "plaster")
    modern = facade_kind == "modern"
    fc = tuple(s.get("facade_color") or ((0.9, 0.9, 0.88) if modern else (0.86, 0.83, 0.77)))
    facade = brick("Cephe tuğla", fc if s.get("facade_color") else (0.55, 0.22, 0.14)) if facade_kind == "brick" else \
        stone("Cephe taş", fc) if facade_kind == "stone" else concrete("Cephe brüt beton", tuple(s.get("facade_color") or (0.47, 0.47, 0.455))) if facade_kind == "concrete" else \
        _cladding_material("wood", s.get("facade_color")) if facade_kind == "wood" and globals().get("_cladding_material") else plaster("Cephe sıva", fc)
    if facade_kind in ("concrete", "wood", "stone", "brick") and s.get("frames") == "dark":
        if facade_kind == "wood":
            fc = tuple(s.get("facade_color") or (0.36, 0.21, 0.11))
        modern = True                                      # another facade with the modern house's slim dark frames
        fc = (0.47, 0.47, 0.455) if facade_kind == "concrete" else fc if facade_kind == "wood" else (0.86, 0.85, 0.82)
    if modern:                       # smooth white render, anthracite aluminium frames, white copings
        return {
            "modern": True,
            "facade": facade,
            "inner": plaster("İç duvar", (0.93, 0.92, 0.9)),
            "slab": plaster("Döşeme alnı", fc),
            "base": stone("Subasman", tuple(s.get("base_color") or (0.62, 0.6, 0.57))),
            "roof": roof_tiles("Kiremit", tuple(s.get("roof_color") or (0.2, 0.2, 0.21))),
            "flat_roof": stone("Teras", (0.5, 0.5, 0.49)),
            "frame": metal("Alüminyum doğrama", tuple(s.get("frame_color") or (0.04, 0.04, 0.045)), 0.45),
            "glass": glass("Cam", (0.82, 0.88, 0.9), 0.0),
            "sill": plaster("Harpuşta", fc),
            "door": wood("Kapı", tuple(s.get("door_color") or (0.36, 0.22, 0.12)), along="z"),
            "metal": metal("Metal", (0.05, 0.05, 0.055), 0.4),
            "rail_glass": glass("Korkuluk camı", (0.85, 0.92, 0.94), 0.02),
            "stairs": stone("Merdiven", (0.78, 0.76, 0.72)),
            "skirting": plastic("Süpürgelik", (0.9, 0.9, 0.89), 0.4),
        }
    return {
        "facade": facade,
        "inner": plaster("İç duvar", (0.92, 0.91, 0.88)),
        "slab": stone("Döşeme beton", (0.55, 0.54, 0.52)),
        "base": stone("Subasman", tuple(s.get("base_color") or (0.42, 0.41, 0.4))),
        "roof": roof_tiles("Kiremit", tuple(s.get("roof_color") or (0.45, 0.13, 0.08))),
        "flat_roof": stone("Teras", (0.35, 0.35, 0.35)),
        "frame": plastic("Doğrama", tuple(s.get("frame_color") or (0.93, 0.93, 0.92)), 0.35),
        "glass": glass("Cam", (0.85, 0.92, 0.95), 0.0),
        "sill": stone("Denizlik", (0.8, 0.79, 0.76)),
        "door": wood("Kapı", tuple(s.get("door_color") or (0.3, 0.17, 0.08)), along="z"),
        "metal": metal("Metal", (0.2, 0.2, 0.21), 0.35),
        "rail_glass": glass("Korkuluk camı", (0.8, 0.9, 0.92), 0.05),
        "stairs": stone("Merdiven", (0.7, 0.69, 0.66)),
        "skirting": plastic("Süpürgelik", (0.9, 0.9, 0.88), 0.4),
    }


# ── stairs ───────────────────────────────────────────────────────────────────

def _stairs(name, rect, z_base, rise, mat, spec=None, mats=None):
    """Solid steps with nosings from z_base up `rise`, landings, and a handrail on every flight."""
    st = _layout().stair_flights(rect, rise, spec)
    along_y, h = st["along_y"], st["riser"]
    bm = bmesh.new()

    def run(profile, lane0, lane1):
        """One side outline [(along, height)] drawn across the lane: a flight is one clean body. Boxes standing in each other
        shared their side faces, and those came out black in the pictures."""
        rows = [[bm.verts.new((lane, a, z_base + z) if along_y else (a, lane, z_base + z)) for a, z in profile] for lane in (lane0, lane1)]
        made = [bm.faces.new(rows[0]), bm.faces.new(rows[1][::-1])]
        for k in range(len(profile)):
            q = (k + 1) % len(profile)
            made.append(bm.faces.new((rows[0][k], rows[1][k], rows[1][q], rows[0][q])))
        bmesh.ops.recalc_face_normals(bm, faces=made)
    for start, d, lane0, lane1, zf, count, going in st["flights"]:
        line = []
        for i in range(count):
            line += [(start + d * i * going, zf + i * h if i else (zf if zf > 0 else 0.0)), (start + d * i * going, zf + (i + 1) * h)]
        end = start + d * count * going
        line.append((end, zf + count * h))
        line += [(end, zf + count * h - 0.2), (start, zf - 0.2)] if zf > 0.25 else [(end, 0.0)]      # an upper flight is a sloping slab
        run(line, lane0, lane1)
    for a_lo, a_hi, lane0, lane1, zl in st["landings"]:
        run([(a_lo, max(0.0, zl - 0.25)), (a_lo, zl), (a_hi, zl), (a_hi, max(0.0, zl - 0.25))], lane0, lane1)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    assign(obj, mat)
    if mats is None or (spec or {}).get("handrail", True) is False:
        return obj
    rails = []
    rail_h = 0.9
    for k, (start, d, lane0, lane1, zf, count, going) in enumerate(st["flights"]):
        # the open side: towards the other flight, or one side of a single run
        high = not (spec or {}).get("swap_lanes") if len(st["flights"]) == 1 else \
            lane0 + lane1 < sum(st["flights"][1 - k][2:4])
        lane = lane1 - 0.06 if high else lane0 + 0.06
        a_s, a_e = start + d * 0.5 * going, start + d * (count - 0.5) * going
        z_s, z_e = z_base + zf + h + rail_h, z_base + zf + count * h + rail_h
        run = abs(a_e - a_s)
        slope = math.degrees(math.atan2(z_e - z_s, run)) if run > 1e-6 else 0.0
        length = math.hypot(run, z_e - z_s)
        a_c, z_c = (a_s + a_e) / 2, (z_s + z_e) / 2
        if along_y:
            bar = box(f"Küpeşte {name.lower()}-{k + 1}", (0.05, length, 0.05), (lane, a_c, z_c), bevel=0.01, rot=(slope * d, 0, 0))
        else:
            bar = box(f"Küpeşte {name.lower()}-{k + 1}", (length, 0.05, 0.05), (a_c, lane, z_c), bevel=0.01, rot=(0, -slope * d, 0))
        rails.append(bar)
        posts = max(2, int(run / 1.1) + 1)
        for q in range(posts):
            f = q / (posts - 1)
            a = a_s + (a_e - a_s) * f
            z_step = z_base + zf + h * (1 + f * (count - 1))
            loc = (lane, a, z_step + rail_h / 2) if along_y else (a, lane, z_step + rail_h / 2)
            rails.append(box(f"Küpeşte dikmesi {name.lower()}-{k + 1}-{q + 1}", (0.03, 0.03, rail_h), loc, bevel=0.003))
    for r in rails:
        assign(r, mats["metal"])
    return obj


# ── roofs ────────────────────────────────────────────────────────────────────

def _roof(name, W, D, z, kind, pitch, overhang, mats, t_wall, along_x=None):
    o = overhang
    hw, hd = W / 2 + o, D / 2 + o
    if kind == "flat":
        slab = box(f"{name} teras", (W, D, 0.12), (0, 0, z + 0.06), bevel=0.01)
        assign(slab, mats["flat_roof"])
        rail = []
        for nm, size_, loc in ((f"{name} parapet ön", (W, 0.2, 0.9), (0, -D / 2 + 0.1, z + 0.12 + 0.45)),
                               (f"{name} parapet arka", (W, 0.2, 0.9), (0, D / 2 - 0.1, z + 0.12 + 0.45)),
                               (f"{name} parapet sol", (0.2, D - 0.4, 0.9), (-W / 2 + 0.1, 0, z + 0.12 + 0.45)),
                               (f"{name} parapet sağ", (0.2, D - 0.4, 0.9), (W / 2 - 0.1, 0, z + 0.12 + 0.45))):
            p = box(nm, size_, loc, bevel=0.01)
            assign(p, mats["facade"])
            rail.append(p)
        cap = box(f"{name} su basman", (W + 0.08, D + 0.08, 0.06), (0, 0, z + 0.12 + 0.9 + 0.03), bevel=0.01)
        _cut(cap, [((0, 0, z + 1.05), (W - 0.42, D - 0.42, 0.4), 0)])
        assign(cap, mats["sill"])
        return [slab] + rail + [cap]
    ridge_along_x = W >= D if along_x is None else along_x
    span = hd if ridge_along_x else hw
    rise = span * math.tan(math.radians(pitch))
    bm = bmesh.new()
    if ridge_along_x:
        r = hw - (hd if kind == "hip" else 0.0)
        r = max(r, 0.0)
        v = [bm.verts.new(p) for p in ((-hw, -hd, z), (hw, -hd, z), (hw, hd, z), (-hw, hd, z), (-r, 0, z + rise), (r, 0, z + rise))]
        faces = [(v[0], v[1], v[5], v[4]), (v[2], v[3], v[4], v[5]), (v[1], v[2], v[5]), (v[3], v[0], v[4])]
    else:
        r = max(hd - (hw if kind == "hip" else 0.0), 0.0)
        v = [bm.verts.new(p) for p in ((-hw, -hd, z), (hw, -hd, z), (hw, hd, z), (-hw, hd, z), (0, -r, z + rise), (0, r, z + rise))]
        faces = [(v[1], v[2], v[5], v[4]), (v[3], v[0], v[4], v[5]), (v[0], v[1], v[4]), (v[2], v[3], v[5])]
    roof_faces = []
    for f in faces:
        try:
            roof_faces.append(bm.faces.new(f))
        except ValueError as _exc:
            print(f"[yutulan hata] _blender_arch.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
    if kind == "gable":                                     # gable ends are walls, not roof
        for f in list(bm.faces):
            if len(f.verts) == 3:
                bm.faces.remove(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    roof = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(roof)
    sol = roof.modifiers.new("Kalınlık", "SOLIDIFY")
    sol.thickness = 0.16
    sol.offset = 1.0
    _bake(roof)
    assign(roof, mats["roof"])
    out = [roof]
    if kind == "gable":                                     # triangular gable walls on the facade line
        for side in (-1, 1):
            bm = bmesh.new()
            if ridge_along_x:
                x = side * (W / 2 - t_wall / 2)
                tn = math.tan(math.radians(pitch))       # follows the roof's underside, so roof and wall meet
                tri = [(x - t_wall / 2, -D / 2, z), (x - t_wall / 2, D / 2, z), (x - t_wall / 2, D / 2, z + o * tn),
                       (x - t_wall / 2, 0, z + hd * tn), (x - t_wall / 2, -D / 2, z + o * tn)]
                vs = [bm.verts.new(p) for p in tri]
                face = bm.faces.new(vs)
                ext = bmesh.ops.extrude_face_region(bm, geom=[face])
                bmesh.ops.translate(bm, verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)], vec=(t_wall, 0, 0))
            else:
                y = side * (D / 2 - t_wall / 2)
                tn = math.tan(math.radians(pitch))
                tri = [(-W / 2, y - t_wall / 2, z), (W / 2, y - t_wall / 2, z), (W / 2, y - t_wall / 2, z + o * tn),
                       (0, y - t_wall / 2, z + hw * tn), (-W / 2, y - t_wall / 2, z + o * tn)]
                vs = [bm.verts.new(p) for p in tri]
                face = bm.faces.new(vs)
                ext = bmesh.ops.extrude_face_region(bm, geom=[face])
                bmesh.ops.translate(bm, verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)], vec=(0, t_wall, 0))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            me = bpy.data.meshes.new(f"{name} alın {side}")
            bm.to_mesh(me)
            bm.free()
            g = bpy.data.objects.new(f"{name} alın duvarı {'sol' if side < 0 else 'sağ'}", me)
            bpy.context.scene.collection.objects.link(g)
            assign(g, mats["facade"])
            out.append(g)
    return out


# ── interiors: furniture, sanitary ware, lights (the same layout as the furniture and electrical plans) ──

def _interior():
    import sys
    mod = sys.modules.get("_arch_interior")
    if mod is None:
        from core import arch_interior as mod            # outside Blender (tests)
    return mod


def _frame(rect, side):
    """(origin, rz, length along the wall, depth) of a piece standing against `side` of its rect:
    local x runs along the wall, local y from the wall into the room."""
    x0, y0, x1, y1 = rect
    side = side or "S"
    if side == "S":
        return (x0, y0), 0.0, x1 - x0, y1 - y0
    if side == "N":
        return (x1, y1), 180.0, x1 - x0, y1 - y0
    if side == "W":
        return (x0, y1), -90.0, y1 - y0, x1 - x0
    return (x1, y0), 90.0, y1 - y0, x1 - x0


def _local(origin, rz, u, v):
    c, s_ = math.cos(math.radians(rz)), math.sin(math.radians(rz))
    return (origin[0] + u * c - v * s_, origin[1] + u * s_ + v * c)


def _legs(L, D, h, t=0.045, inset=0.04):
    return [(u, v, h / 2, t, t, h) for u in (inset + t / 2, L - inset - t / 2) for v in (inset + t / 2, D - inset - t / 2)]


def _piece_boxes(kind, L, D, parts_u=()):
    """{material key: [(u, v, z, su, sv, sz, hollow)]} — centres in the piece frame, z from the floor; hollow: () or (rim, depth)."""
    b = {}

    def add(key, u, v, z, su, sv, sz, hollow=()):
        b.setdefault(key, []).append((u, v, z, su, sv, sz, hollow))
    if kind == "bed":
        add("wood", L / 2, D / 2, 0.17, L, D, 0.26)              # the frame stands on a set-back plinth
        add("wood_dark", L / 2, D / 2, 0.02, L - 0.2, D - 0.2, 0.04)
        add("bedding", L / 2, D / 2 + 0.03, 0.4, L - 0.06, D - 0.1, 0.2)
        add("wood", L / 2, 0.04, 0.55, L, 0.08, 1.1)
        n = 2 if L > 1.2 else 1
        for k in range(n):
            w = (L - 0.3) / n
            add("bedding_white", 0.15 + w * (k + 0.5), 0.33, 0.56, w - 0.06, 0.38, 0.12)
        add("bedding", L / 2, D * 0.66, 0.53, L - 0.02, D * 0.62, 0.06)
    elif kind == "nightstand":
        add("wood", L / 2, D / 2, 0.25, L, D, 0.5)
    elif kind in ("wardrobe", "shelf", "shoe"):
        h = {"wardrobe": 2.2, "shelf": 2.0, "shoe": 1.0}[kind]
        if kind == "shelf":                                      # open boards between uprights, books on some of them
            n, cells = 5, max(1, round(L / 0.8))
            add("wood", L / 2, 0.01, h / 2, L, 0.02, h)
            for k in range(cells + 1):
                add("wood", min(max(L * k / cells, 0.0125), L - 0.0125), D / 2, h / 2, 0.025, D, h)
            for k in range(n + 1):
                add("wood", L / 2, D / 2, min(max(h * k / n, 0.0125), h - 0.0125), L, D, 0.025)
            for k in range(n):
                for c in range(cells):
                    if (k * 2 + c) % 3:
                        add(("black", "fabric_light", "bedding")[(k + c) % 3], L * (c + 0.42) / cells, D * 0.45, h * k / n + 0.0125 + h / n * 0.33, L / cells * 0.55, D * 0.6, h / n * 0.6)
        else:
            add("wood_light", L / 2, D / 2, h / 2, L, D, h)
        if kind != "shelf":
            doors = max(2, 2 * round(L / 1.0))
            for k in range(doors):                              # leaves with a line of shadow between them, handles in pairs
                add("wood_light", L * (k + 0.5) / doors, D + 0.009, h / 2, L / doors - 0.006, 0.018, h - 0.02)
                add("metal", L * (k + (0.88 if k % 2 == 0 else 0.12)) / doors, D + 0.03, h * 0.48, 0.015, 0.025, 0.25)
    elif kind in ("desk", "table", "meeting", "coffee"):
        h = 0.4 if kind == "coffee" else 0.75
        add("wood", L / 2, D / 2, h - 0.02, L, D, 0.04)
        for leg in _legs(L, D, h - 0.04):
            add("metal" if kind != "coffee" else "wood", *leg)
        if kind == "coffee":                                    # a rug holds the sofa and the table together
            add("rug", L / 2, D / 2, 0.007, L + 1.1, D + 0.9, 0.014)
    elif kind == "chair":
        add("wood", L / 2, D / 2, 0.455, L * 0.95, D * 0.95, 0.05)
        for leg in _legs(L, D, 0.43, 0.035, 0.03):
            add("wood", *leg)
        add("wood", L / 2, 0.03, 0.72, L * 0.95, 0.04, 0.48)
    elif kind in ("sofa", "armchair"):
        add("fabric", L / 2, D / 2, 0.21, L, D, 0.42)
        add("fabric", L / 2, 0.11, 0.66, L, 0.22, 0.48)
        for u in (0.09, L - 0.09):
            add("fabric", u, D / 2 + 0.1, 0.55, 0.176, D - 0.2, 0.25)
        n = 3 if kind == "sofa" and L > 1.8 else (2 if kind == "sofa" else 1)
        inner = L - 0.36
        for k in range(n):
            add("fabric_light", 0.18 + inner * (k + 0.5) / n, 0.22 + (D - 0.22) / 2, 0.48, inner / n - 0.02,
                D - 0.24, 0.12)
            add("fabric_light", 0.18 + inner * (k + 0.5) / n, 0.3, 0.73, inner / n - 0.03, 0.16, 0.38)
    elif kind == "tv":
        add("wood_dark", L / 2, D / 2, 0.225, L, D, 0.45)
        add("black", L / 2, 0.15, 0.475, 0.3, 0.18, 0.05)
        add("black", L / 2, 0.15, 0.5 + 0.38, min(1.4, L - 0.2), 0.05, 0.76)
    elif kind == "counter":
        add("cabinet", L / 2, (D - 0.06) / 2, 0.48, L, D - 0.06, 0.76)
        add("black", L / 2, (D - 0.12) / 2, 0.05, L, D - 0.12, 0.1)         # the plinth, set back
        fronts = max(1, round(L / 0.6))
        for k in range(fronts):
            add("cabinet", L * (k + 0.5) / fronts, D - 0.05, 0.48, L / fronts - 0.005, 0.02, 0.75)
            add("metal", L * (k + 0.5) / fronts, D - 0.032, 0.8, 0.16, 0.016, 0.012)
        add("worktop", L / 2, D / 2, 0.88, L, D, 0.04)
        for part, u in parts_u:
            if part == "sink":
                add("metal", u, D / 2, 0.905, 0.56, 0.4, 0.012)
            elif part == "hob":
                add("black", u, D / 2, 0.905, 0.6, 0.5, 0.01)
    elif kind == "fridge":
        add("metal", L / 2, (D - 0.03) / 2, 0.925, L, D - 0.03, 1.85)
        for z, h in ((0.35, 0.64), (1.27, 1.14)):                           # freezer below, fridge above
            add("metal", L / 2, D - 0.014, z, L - 0.01, 0.028, h)
            add("black", L / 2, D + 0.012, z + (0.27 if z < 1 else -0.53), L * 0.55, 0.025, 0.018)      # across the leaf: the same in a mirrored house
    elif kind == "wc":
        add("ceramic", L / 2, D - 0.27, 0.27, L * 0.88, 0.5, 0.26)               # the bowl on its foot, seat and lid, the cistern
        add("ceramic", L / 2, D - 0.33, 0.08, L * 0.55, 0.38, 0.16)
        add("ceramic", L / 2, D - 0.26, 0.42, L * 0.92, 0.48, 0.035)
        add("ceramic", L / 2, 0.1, 0.6, L * 0.95, 0.18, 0.4)
        add("chrome", L / 2, 0.1, 0.805, 0.06, 0.04, 0.012)
    elif kind == "basin":
        add("cabinet", L / 2, (D - 0.02) / 2, 0.5, L, D - 0.02, 0.6)              # hung on the wall, two drawers
        for z in (0.36, 0.65):
            add("cabinet", L / 2, D - 0.01, z, L - 0.006, 0.02, 0.28)
            add("chrome", L / 2, D + 0.008, z + 0.09, L * 0.35, 0.016, 0.012)
        add("ceramic", L / 2, D / 2, 0.86, L, D, 0.12, (0.05, 0.09))
        add("chrome", L / 2, 0.026, 0.99, 0.03, 0.03, 0.15)
        add("chrome", L / 2, 0.08, 1.055, 0.025, 0.14, 0.02)
        add("mirror", L / 2, 0.01, 1.55, L, 0.02, 0.7)
    elif kind == "bath":
        add("ceramic", L / 2, D / 2, 0.275, L, D, 0.55, (0.07, 0.42))
        add("chrome", L / 2, 0.05, 0.62, 0.16, 0.04, 0.04)
        add("chrome", L / 2, 0.1, 0.62, 0.03, 0.12, 0.025)
    elif kind == "shower":
        add("ceramic", L / 2, D / 2, 0.03, L, D, 0.06, (0.04, 0.03))
        add("chrome", L / 2, 0.02, 1.5, 0.025, 0.025, 1.0)
        add("chrome", L / 2, 0.16, 2.0, 0.22, 0.28, 0.02)
        add("shower_glass", L / 2, D - 0.006, 1.05, L, 0.012, 2.0)
        open_end = dict(parts_u).get("open", L)                                   # the glass stands where no wall does
        add("shower_glass", min(max(open_end, 0.006), L - 0.006), D / 2, 1.05, 0.012, D - 0.012, 2.0)
    elif kind == "washer":
        add("ceramic", L / 2, D / 2, 0.425, L, D, 0.85)
        add("black", L / 2, D + 0.004, 0.42, 0.34, 0.012, 0.34)
        add("black", L / 2, D + 0.002, 0.79, L - 0.06, 0.008, 0.07)
    elif kind == "console":
        add("wood_dark", L / 2, D / 2, 0.47, L, D, 0.62)
        for u in (0.12, L - 0.12):
            add("metal", u, D / 2, 0.08, 0.04, D * 0.8, 0.16)
        for k in range(3):
            add("wood_dark", L * (k + 0.5) / 3, D + 0.008, 0.47, L / 3 - 0.01, 0.016, 0.58)
    elif kind == "lamp":
        add("black", L / 2, D / 2, 0.01, 0.28, 0.28, 0.02)
        add("metal", L / 2, D / 2, 0.75, 0.02, 0.02, 1.46)
        add("bedding_white", L / 2, D / 2, 1.5, 0.36, 0.36, 0.28)
    elif kind == "screen":
        add("black", L / 2, 0.03, 1.45, L, 0.05, L * 0.56 + 0.08)
        add("bedding_white", L / 2, 0.06, 1.45, L - 0.08, 0.012, L * 0.56)
    elif kind == "billiard":
        add("wood_dark", L / 2, D / 2, 0.72, L, D, 0.2)
        add("felt", L / 2, D / 2, 0.825, L - 0.24, D - 0.24, 0.02)
        for leg in _legs(L, D, 0.62, 0.12, 0.12):
            add("wood_dark", *leg)
    elif kind == "treadmill":
        add("black", L / 2, D / 2, 0.12, L * 0.8, D, 0.16)
        for u in (0.1, L - 0.1):
            add("metal", u, 0.25, 0.7, 0.05, 0.06, 1.1)
        add("black", L / 2, 0.25, 1.22, L * 0.85, 0.12, 0.2)
    elif kind == "bike":
        add("black", L / 2, D / 2, 0.04, 0.12, D, 0.08)
        add("metal", L / 2, D * 0.3, 0.55, 0.06, 0.06, 0.95)
        add("black", L / 2, D * 0.7, 0.85, 0.22, 0.26, 0.08)
        add("metal", L / 2, D * 0.7, 0.45, 0.05, 0.05, 0.75)
        add("black", L / 2, D * 0.25, 0.4, 0.1, 0.5, 0.5)
    elif kind == "bench":
        add("black", L / 2, D / 2, 0.45, 0.32, D, 0.09)
        for v in (0.2, D - 0.2):
            add("metal", L / 2, v, 0.2, 0.45, 0.06, 0.4)
    elif kind == "boiler":
        add("cabinet", L / 2, D / 2, 0.72, L, D, 1.36)
        add("black", L / 2, D + 0.004, 1.1, 0.24, 0.01, 0.12)
        add("metal", L * 0.3, D * 0.3, 1.9, 0.12, 0.12, 1.0)
    elif kind == "tank":
        add("metal", L / 2, D / 2, 0.95, L * 0.72, D * 0.72, 1.7)
        for leg in _legs(L * 0.9, D * 0.9, 0.12, 0.06, 0.06):
            add("black", *leg)
    else:
        add("wood", L / 2, D / 2, 0.375, L, D, 0.75)
    return b


def _interior_materials():
    return {"wood": wood("Mobilya ahşap", (0.42, 0.27, 0.15), along="Damar"), "wood_light": wood("Açık ahşap", (0.7, 0.55, 0.38), along="Damar"),
            "wood_dark": wood("Koyu ahşap", (0.18, 0.11, 0.07), along="Damar"), "rug": fabric("Halı", (0.5, 0.47, 0.42)), "felt": fabric("Çuha", (0.04, 0.22, 0.12)), "metal": metal("Mobilya metal", (0.75, 0.75, 0.77), 0.3),
            "fabric": fabric("Döşemelik", (0.38, 0.40, 0.42)), "fabric_light": fabric("Minder", (0.62, 0.6, 0.55)),
            "bedding": fabric("Yatak örtüsü", (0.55, 0.6, 0.66)), "bedding_white": fabric("Yastık", (0.92, 0.92, 0.9)),
            "black": plastic("Siyah", (0.02, 0.02, 0.02), 0.3), "cabinet": plastic("Dolap kapağı", (0.9, 0.9, 0.88), 0.35),
            "chrome": metal("Krom", (0.85, 0.86, 0.88), 0.08), "worktop": stone("Tezgah taşı", (0.25, 0.25, 0.26)), "ceramic": plastic("Vitrifiye", (0.97, 0.97, 0.97), 0.08),
            "mirror": metal("Ayna", (0.95, 0.95, 0.95), 0.02), "shower_glass": glass("Duşakabin", (0.9, 0.95, 0.97), 0.02),
            "light": emission("Armatür", (1.0, 0.92, 0.78), 3.0), "lamp_body": plastic("Armatür gövdesi", (0.9, 0.9, 0.88), 0.4)}


def _open_end(b, level, p, L):
    """Which end of a piece along its wall looks into the room: 0 or L, in the piece's own measure."""
    room = next((r for r in b.rooms_of(level) if r.get("name") == p.room), None)
    if room is None:
        return L
    x0, y0, x1, y1 = p.rect
    rx0, ry0, rx1, ry1 = _interior()._norm(room["rect"])
    west, east, south, north = x0 - rx0, rx1 - x1, y0 - ry0, ry1 - y1
    start, end = {"S": (west, east), "N": (east, west), "W": (north, south), "E": (south, north)}.get(p.side or p.front, (0, 1))
    return 0.0 if start > end else L


def furnish(b, plan):
    """Every floor's furniture, sanitary ware and light fittings, from the same layout the furniture and
    electrical plans draw — what the architect sees in the plan is what stands in the model."""
    ai = _interior()
    m = _interior_materials()
    made = []
    for f in b.levels:
        pieces = ai.furniture(b, f.level)
        for p, label in zip(pieces, ai.labels(pieces, "B" if b.below else f.level)):
            origin, rz, L, D = _frame(p.rect, p.side or p.front)
            parts_u = []
            for part, at in p.parts:
                x0, y0, x1, y1 = p.rect
                u = {"S": at - x0, "N": x1 - at, "W": y1 - at, "E": at - y0}.get(p.side or p.front, at - x0)
                parts_u.append((part, u))
            if p.kind == "shower":
                parts_u.append(("open", _open_end(b, f.level, p, L)))
            for key, boxes in _piece_boxes(p.kind, L, D, parts_u).items():
                world = []
                for u, v, z, su, sv, sz, hollow in boxes:
                    wx, wy = _local(origin, rz, u, v)
                    world.append(((wx, wy, f.z + z), (su, sv, sz), rz, *([hollow] if hollow else [])))
                obj = _boxes_mesh(label + ("" if key in ("wood", "fabric", "ceramic", "metal",
                                                                                   "cabinet", "wood_light") else f" {key}"),
                                  world, soft=0.035 if key in ("fabric", "fabric_light", "bedding", "bedding_white") else 0.05 if p.kind == "wc" and key == "ceramic"
                                  else 0.015 if key == "ceramic" and p.kind != "washer" else 0.003,
                                  upright=p.kind in ("wardrobe", "shoe"))
                assign(obj, m.get(key, m["wood"]))
                made.append(obj)
        if plan.get("services", True) is False:
            continue
        sv = ai.services(b, f.level, pieces)
        ceiling = f.z + b.wall_h
        rooms = {c["room"]: c["box"] for c in sv["ceilings"]}
        open_ = [] if b.below else b.rooms_like(f.level + 1, "void") if f.level + 1 < b.floors else []
        for k, l in enumerate(sv["lights"]):
            kind, at = l["kind"], l["at"]
            ceiling = f.z + b.wall_h + (b.fh if len(at) == 2 and any(q[0] < at[0] < q[2] and q[1] < at[1] < q[3] for q in open_) else 0.0)      # under a gallery it hangs from the upper ceiling
            name = f"Armatür {f.level}-{k + 1}"
            if kind in ("cove", "linear", "fan"):
                continue
            if kind in ("wall", "mirror"):
                x0, y0, x1, y1 = rooms.get(l["room"], (at[0] - 1, at[1] - 1, at[0] + 1, at[1] + 1))
                dist = {"S": abs(at[1] - y0), "N": abs(at[1] - y1), "W": abs(at[0] - x0), "E": abs(at[0] - x1)}
                side = min(dist, key=dist.get)
                wall = {"S": (at[0], y0 - 0.06), "N": (at[0], y1 + 0.06), "W": (x0 - 0.06, at[1]), "E": (x1 + 0.06, at[1])}[side]
                inward = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}[side]
                cx, cy = wall[0] + inward[0] * 0.07, wall[1] + inward[1] * 0.07       # its back reaches an outer wall too, whose face lies 6 cm further
                z = f.z + l.get("z", 1.95 if kind == "mirror" else 1.3)
                size = (0.3, 0.14, 0.08) if side in ("S", "N") else (0.14, 0.3, 0.08)
                lamp = box(name, size, (cx, cy, z), bevel=0.01)
                assign(lamp, m["light"])
                made.append(lamp)
                continue
            if kind == "pendant":
                drop = 0.7
                cord = cylinder(f"{name} kablo", 0.006, drop, (at[0], at[1], ceiling - drop / 2), bevel=0)
                shade = cylinder(name, 0.2, 0.18, (at[0], at[1], ceiling - drop - 0.09), bevel=0.003)
                assign(cord, m["black"])
                assign(shade, m["light"])
                lamp = join([shade, cord], name)
            elif kind == "panel":
                lamp = box(name, (0.6, 0.6, 0.03), (at[0], at[1], ceiling - 0.015), bevel=0.003)
                assign(lamp, m["light"])
            else:
                r, h = (0.05, 0.02) if kind == "spot" else (0.2, 0.06)
                lamp = cylinder(name, r, h, (at[0], at[1], ceiling - h / 2), bevel=0.003)
                assign(lamp, m["light"])
            lamp["friday_hangs"] = True
            made.append(lamp)
    return made


def site_works(b, mats):
    """The parcel: its lawn, a low kerb along the boundary and the road in front — the setting the site plan draws."""
    st = b.site
    bd = st["boundary"]
    n = len(bd)
    ground = _prism("Parsel", bd, 0.0, 0.02)
    assign(ground, lawn("Parsel çimi", (0.07, 0.15, 0.035), (0.2, 0.32, 0.09)))
    edges = [(bd[i], bd[(i + 1) % n]) for i in range(n)]
    kerb = _band("Parsel sınırı", edges, 0.0, 0.35, 0.15)
    assign(kerb, mats["base"])
    asphalt = stone("Asfalt", (0.08, 0.08, 0.09))
    for i in st["road"]:
        p, q = edges[i]
        L = math.dist(p, q)
        ox, oy = (q[1] - p[1]) / L, -(q[0] - p[0]) / L
        ext = 4.0                                              # the road runs on past the parcel's corners
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        a = (p[0] - ux * ext, p[1] - uy * ext)
        c = (q[0] + ux * ext, q[1] + uy * ext)
        walk = [a, c, (c[0] + ox * 2.0, c[1] + oy * 2.0), (a[0] + ox * 2.0, a[1] + oy * 2.0)]
        road = [(a[0] + ox * 2.0, a[1] + oy * 2.0), (c[0] + ox * 2.0, c[1] + oy * 2.0),
                (c[0] + ox * 9.0, c[1] + oy * 9.0), (a[0] + ox * 9.0, a[1] + oy * 9.0)]
        sidewalk = _prism(f"Kaldırım {i + 1}", walk if area2_(walk) > 0 else walk[::-1], 0.0, 0.15)
        assign(sidewalk, mats["base"])
        street = _prism(f"Yol {i + 1}", road if area2_(road) > 0 else road[::-1], 0.0, 0.02)
        assign(street, asphalt)


def area2_(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly)))


# ── the building ─────────────────────────────────────────────────────────────

def _layout():
    """The shared geometry (plugins/_arch_layout.py): loaded as its own module by the kit loaders."""
    import sys
    mod = sys.modules.get("_arch_layout")
    if mod is None:
        from plugins import _arch_layout as mod            # outside Blender (tests)
    return mod


def _parts():
    """The parts every drawing shows too (plugins/_arch_parts.py)."""
    import sys
    mod = sys.modules.get("_arch_parts")
    if mod is None and "_arch_layout" in sys.modules:         # a Blender opened before its live link knew this file: it lies beside the layout
        import types
        from pathlib import Path
        path = Path(sys.modules["_arch_layout"].__file__).with_name("_arch_parts.py")
        mod = types.ModuleType("_arch_parts")
        mod.__file__ = str(path)
        sys.modules["_arch_parts"] = mod
        exec(compile(path.read_text(encoding="utf8"), str(path), "exec"), mod.__dict__)
    if mod is None:
        from plugins import _arch_parts as mod                # outside Blender (tests)
    return mod


def _solid(name, items):
    """One mesh of many parts: prisms whose top and underside may slope."""
    bm = bmesh.new()
    for p in items:
        lo = [bm.verts.new((x, y, z)) for (x, y), z in zip(p.poly, p.low)]
        hi = [bm.verts.new((x, y, z)) for (x, y), z in zip(p.poly, p.high)]
        n = len(lo)
        bm.faces.new(lo[::-1])
        bm.faces.new(hi)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_parts(b, mats):
    """Pergola, carport, chimney, solar panels, roof lights, garden walls — and the walls under a single-slope roof."""
    groups = {}
    for p in _parts().parts(b):
        if not p.built:
            groups.setdefault((p.kind, p.mat), []).append(p)
    clad = globals().get("_cladding_material")
    made = {}

    def material(kind, mat):
        if kind == "cati_duvari":
            return mats["facade"]
        if kind == "galeri" and mat == "glass":
            return mats["rail_glass"]
        if mat not in made:
            made[mat] = mats["glass"] if mat == "glass" else mats["sill"] if mat == "white" else \
                metal("Güneş paneli", (0.012, 0.02, 0.06), 0.18) if mat == "solar" else concrete("Brüt beton") if mat == "concrete" else \
                metal("Antrasit metal", (0.05, 0.05, 0.055), 0.45) if mat == "metal" else \
                clad(mat) if clad and mat == "stone" else wood("Ahşap", (0.42, 0.25, 0.13)) if mat == "wood" else stone("Taş", (0.6, 0.56, 0.5))
        return made[mat]
    for (kind, mat), items in groups.items():
        obj = _solid(_parts().NAMES.get(kind, "Çatı altı duvarı"), items)
        assign(obj, material(kind, mat))
        obj["friday_modern"] = True
        if kind == "isiklik":                                  # the slab under a roof light is open
            obj["friday_hangs"] = True
    lights = [p for p in _parts().parts(b) if p.kind == "isiklik" and p.mat == "glass"]
    for o in list(bpy.context.scene.objects):
        if lights and (o.name.startswith("Çatı döşemesi") or o.name.startswith(f"{b.name} çatısı")) and o.type == "MESH":
            _cut(o, [((sum(q[0] for q in p.poly) / 4, sum(q[1] for q in p.poly) / 4, b.top), (max(q[0] for q in p.poly) - min(q[0] for q in p.poly),
                                                                                             max(q[1] for q in p.poly) - min(q[1] for q in p.poly), 1.0), 0) for p in lights])


def garage_door(name, wall, u, width, height, mats):
    """A sectional overhead door: a frame and five panels with a shadow gap between them."""
    c = wall.point(u, height / 2)
    e = _anchor(name, c, math.degrees(math.atan2(wall.normal.y, wall.normal.x)) - 90.0)
    f = 0.07
    for p in (box(f"{name} kasa sol", (f, 0.1, height), (-width / 2 + f / 2, 0, 0), bevel=0.003), box(f"{name} kasa sağ", (f, 0.1, height), (width / 2 - f / 2, 0, 0), bevel=0.003),
              box(f"{name} kasa üst", (width - 2 * f, 0.1, f), (0, 0, height / 2 - f / 2), bevel=0.003)):
        assign(_part(e, p), mats["frame"])
    n = max(3, round(height / 0.48))
    h = (height - f) / n
    for i in range(n):
        assign(_part(e, box(f"{name} panel {i + 1}", (width - 2 * f, 0.045, h - 0.012), (0, 0, -height / 2 + h * (i + 0.5)), bevel=0.004)), mats["frame"])
    return e


def concrete(name, color=(0.5, 0.5, 0.48)):
    """Fair-faced concrete: a smooth grey with soft clouds, as it leaves the formwork."""
    return plaster(name, color)


def _shed_roof(name, b, mats):
    """One sloping slab over the whole outline."""
    P = _parts()
    e = b.eave if _layout().area2(b.eave) > 0 else b.eave[::-1]
    z = [b.shed_z(x, y) for x, y in e]
    obj = _solid(name, [P.Part("cati", name, [tuple(q) for q in e], z, [v + 0.18 for v in z], "metal")])
    assign(obj, mats["roof"])
    return obj


def _prism(name, poly, z0, z1):
    """A vertical prism over any simple polygon (slabs, terraces, flat roofs)."""
    bm = bmesh.new()
    bottom = [bm.verts.new((x, y, z0)) for x, y in poly]
    top = [bm.verts.new((x, y, z1)) for x, y in poly]
    bm.faces.new(list(reversed(bottom)))
    bm.faces.new(top)
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bottom[i], bottom[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _band(name, segments, z0, h, t):
    """One mesh: walls of thickness t standing inside connected edges (counter-clockwise), corners mitred at any
    angle — parapets on terraces and flat roofs, closed rings or open runs."""
    def offset_line(p, q):
        L = math.dist(p, q)
        dx, dy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        return (p[0] - dy * t, p[1] + dx * t), (dx, dy)

    def meet(l0, l1):
        (p0, d0), (p1, d1) = l0, l1
        det = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(det) < 1e-9:
            return None
        k = ((p1[0] - p0[0]) * d1[1] - (p1[1] - p0[1]) * d1[0]) / det
        return (p0[0] + d0[0] * k, p0[1] + d0[1] * k)
    segs = [(tuple(p), tuple(q)) for p, q in segments if math.dist(p, q) > 1e-6]
    bm = bmesh.new()
    for i, (p, q) in enumerate(segs):
        li = offset_line(p, q)
        prev = next((s_ for s_ in segs if math.dist(s_[1], p) < 1e-6), None)
        nxt = next((s_ for s_ in segs if math.dist(s_[0], q) < 1e-6), None)
        a_in = (meet(offset_line(*prev), li) if prev else None) or li[0]
        b_in = (meet(li, offset_line(*nxt)) if nxt else None) or (li[0][0] + (q[0] - p[0]), li[0][1] + (q[1] - p[1]))
        quad = [p, q, b_in, a_in]
        vb = [bm.verts.new((x, y, z0)) for x, y in quad]
        vt = [bm.verts.new((x, y, z0 + h)) for x, y in quad]
        bm.faces.new(list(reversed(vb)))
        bm.faces.new(vt)
        for k in range(4):
            bm.faces.new((vb[k], vb[(k + 1) % 4], vt[(k + 1) % 4], vt[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _balcony(tag, w, u, level, b, bal, mats):
    t, ts, fh = b.t, b.ts, b.fh
    depth, width = float(bal.get("depth", 1.4)), float(bal.get("width", 3.4))
    zb = level * fh
    base = w.point(u, 0)
    cx, cy = base.x + w.normal.x * (t / 2 + depth / 2), base.y + w.normal.y * (t / 2 + depth / 2)
    sl = box(f"Balkon {tag}", (width, depth, ts), (cx, cy, zb + ts / 2), bevel=0.01, rot=(0, 0, w.rz))
    assign(sl, mats["slab"])
    rail_h = 1.05
    along, outn = w.dir, w.normal
    corners = [base + along * (-width / 2 + 0.04) + outn * (t / 2 + 0.04),
               base + along * (-width / 2 + 0.04) + outn * (t / 2 + depth - 0.04),
               base + along * (width / 2 - 0.04) + outn * (t / 2 + depth - 0.04),
               base + along * (width / 2 - 0.04) + outn * (t / 2 + 0.04)]
    for k, cpt in enumerate(corners):
        post = box(f"Balkon {tag} dikme {k + 1}", (0.05, 0.05, rail_h), (cpt.x, cpt.y, zb + ts + rail_h / 2), bevel=0.003)
        assign(post, mats["metal"])
    for k in range(3):
        a2, b2 = corners[k], corners[k + 1]
        mid = (a2 + b2) / 2
        ln = (b2 - a2).length
        rz = math.degrees(math.atan2((b2 - a2).y, (b2 - a2).x))
        top_ = box(f"Balkon {tag} küpeşte {k + 1}", (ln + 0.05, 0.06, 0.05), (mid.x, mid.y, zb + ts + rail_h + 0.025), bevel=0.004, rot=(0, 0, rz))
        assign(top_, mats["metal"])
        if bal.get("rail", "glass") == "glass":
            pane = box(f"Balkon {tag} cam {k + 1}", (ln - 0.05, 0.012, rail_h - 0.06), (mid.x, mid.y, zb + ts + (rail_h - 0.06) / 2 + 0.03), bevel=0, rot=(0, 0, rz))
            assign(pane, mats["rail_glass"])
        else:
            for q in range(1, int(ln / 0.12)):
                pt = a2 + (b2 - a2) * (q / int(ln / 0.12))
                bar = box(f"Balkon {tag} çubuk {k + 1}-{q}", (0.018, 0.018, rail_h), (pt.x, pt.y, zb + ts + rail_h / 2), bevel=0)
                assign(bar, mats["metal"])


def _flat_roof(name, poly, z, mats):
    slab = _prism(f"{name} teras", poly, z, z + 0.12)
    assign(slab, mats["flat_roof"])
    n = len(poly)
    edges = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
    rail = _band(f"{name} parapet", edges, z + 0.12, 0.9, 0.2)
    assign(rail, mats["facade"])
    cap = _band(f"{name} su basman", edges, z + 1.02, 0.06, 0.24)
    assign(cap, mats["sill"])
    return [slab, rail, cap]


def building(plan):
    """The building from the shared layout: any footprint (rectangle, L, U, T, angled, curved),
    other footprints per floor (setbacks become terraces), one wall/opening set for every engine."""
    L = _layout()
    p = dict(plan or {})
    b = L.Building(p)
    name = b.name
    fh, t, ts = b.fh, b.t, b.ts
    mats = _materials(p.get("style"))
    ent, bal = b.ent, b.bal
    wall_h = b.wall_h
    stairs = b.stairs
    if b.cellar:                                             # the basement: its raft, and below its rooms like any other floor's
        assign(_prism("Bodrum döşemesi", b.cellar.polys[0], b.cellar.base, b.cellar.base + ts), mats["base"])
    for level in range(b.floors + 1):                       # slabs: ground, each floor, top
        z = level * fh
        slab = _prism(f"Döşeme {level}" if level < b.floors else "Çatı döşemesi", b.slab_poly(level), z, z + ts)
        if b.slab_holes(level):                             # the stair, the lift, a gallery
            _cut(slab, [(((x0 + x1) / 2, (y0 + y1) / 2, z + ts / 2), (x1 - x0, y1 - y0, ts + 0.4), 0) for x0, y0, x1, y1, _what in b.slab_holes(level)])
        assign(slab, mats["slab"] if level else mats["base"])
    rails = {}                                               # a smaller floor above: the rest is a terrace
    for k, pa, pb in b.terrace_edges():
        rails.setdefault(k, []).append((pa, pb))
    for k, edges in rails.items():
        if b.glass_rail:
            assign(_band(f"Teras korkuluğu {k}", edges, k * fh + ts, 1.0, 0.02), mats["rail_glass"])
            assign(_band(f"Teras küpeştesi {k}", edges, k * fh + ts + 1.0, 0.04, 0.05), mats["metal"])
        else:
            assign(_band(f"Teras korkuluğu {k}", edges, k * fh + ts, 1.0, 0.2), mats["facade"])
    for bb, fl in b.all_levels():
        level, z0, wall_h = -1 if bb.below else fl.level, fl.z, bb.wall_h
        n_in = 0
        for wl in fl.walls:
            facade = bool(wl.side)
            if facade:
                tagbase = f"{wl.side} {level}"
                w = Wall(f"Dış duvar {tagbase}", wl.a, wl.b, z0, wall_h, wl.t, wl.outward, wl.quad)
            else:
                n_in += 1
                tagbase = f"{level}-{n_in}"
                w = Wall(f"İç duvar {tagbase}", wl.a, wl.b, z0, wall_h, wl.t)
            w.openings = [(o.u, o.width, o.bottom, o.height, o.kind) for o in wl.openings]
            body = w.build(mats["facade"] if facade else mats["inner"])
            if facade:
                _plastered_inside(body, w, mats["inner"])
            for idx, (u, width, bottom, height, kind) in enumerate(w.openings):
                flip = getattr(wl.openings[idx], "flip", False)
                tag = f"{tagbase}-{idx + 1}"
                if kind == "window":
                    window(f"Pencere {tag}", w, u, width, height, bottom, mats)
                elif kind == "entrance":
                    door("Giriş kapısı", w, u, width, height, mats, outside_step=True, flip=flip)
                    if ent.get("canopy", True):
                        c = w.point(u, height + 0.12)
                        cnp = box("Giriş saçağı", (width + 1.0, 1.2, 0.12),
                                  (c.x + w.normal.x * (t / 2 + 0.6), c.y + w.normal.y * (t / 2 + 0.6), c.z),
                                  bevel=0.01, rot=(0, 0, w.rz))
                        assign(cnp, mats["sill"])
                elif kind == "garage":
                    garage_door(f"Garaj kapısı {tag}", w, u, width, height, mats)
                elif kind == "balcony" and wl.openings[idx].given:                    # a glazed door on the ground, not onto a balcony slab
                    window(f"Teras kapısı {tag}", w, u, width, height, bottom, mats)
                elif kind == "balcony":
                    door(f"Balkon kapısı {tag}", w, u, width, height, mats, flip=flip)
                    _balcony(tag, w, u, level, b, bal, mats)
                else:
                    o = wl.openings[idx]
                    door(f"Geçiş {tag}" if o.leaf == "none" else f"İç kapı {tag}", w, u, width, height, mats, flip=flip, leaf=o.leaf, side=o.side or 1)
        if fl.stairs_up:
            _stairs(f"Merdiven {level}", stairs, z0, bb.fh, mats["stairs"], p.get("stairs") or {}, mats)
    roof_name = f"{name} çatısı"
    if b.roof_type == "shed":
        _shed_roof(roof_name, b, mats)
    elif b.roof_type == "flat":
        _flat_roof(roof_name, b.polys[-1], b.top, mats)
    else:
        o = b.overhang
        for i, ((x0, y0, x1, y1), along) in enumerate(zip(b.roof_rects, b.roof_along)):
            parts = _roof(roof_name if i == 0 else f"{roof_name} {i + 1}", (x1 - x0) - 2 * o, (y1 - y0) - 2 * o,
                          b.top, b.roof_type, b.pitch, o, mats, t, along)
            for obj in parts:
                obj.location.x += (x0 + x1) / 2
                obj.location.y += (y0 + y1) / 2
        eaves, lift = [], o * math.tan(math.radians(b.pitch))   # out at the overhang the roof starts at the wall's height: over the wall it is higher
        top = b.polys[-1]
        for i, a in enumerate(top):
            q = top[(i + 1) % len(top)]
            m = ((a[0] + q[0]) / 2, (a[1] + q[1]) / 2)
            over = [along for (x0, y0, x1, y1), along in zip(b.roof_rects, b.roof_along) if x0 - 0.01 <= m[0] <= x1 + 0.01 and y0 - 0.01 <= m[1] <= y1 + 0.01]
            if b.roof_type == "hip" or (abs(a[1] - q[1]) < 1e-6) in over:      # the ends of a gable are walls already
                eaves.append((a, q))
        if eaves and lift > 0.02:
            assign(_band("Çatı altı duvarı", eaves, b.top, lift - 0.005, t), mats["facade"])
    if p.get("furniture", True) is not False:              # the same layout the furniture plan draws
        try:
            for bb in [b] + ([b.cellar] if b.cellar else []):
                if globals().get("floor_finish") is not None:  # plugins/_blender_modern.py, loaded after this file
                    floor_finish(bb, b.modern if isinstance(b.modern, dict) else {})
                    if not mats.get("modern"):
                        ceilings(bb, mats["inner"])
                skirting(bb, mats)
                furnish(bb, p)
        except Exception as exc:                           # the building stands even if a piece cannot be placed
            import traceback
            traceback.print_exc()
            root_note = f"Mobilya yerleştirilemedi: {type(exc).__name__}: {exc}"
            print("FRIDAY_FURNISH_FAILED::" + root_note[:300])
    add_parts(b, mats)
    if b.site:                                             # the parcel, its kerb and the road
        site_works(b, mats)
    holes = []
    modern = globals().get("modern_parts")                 # plugins/_blender_modern.py, loaded after this file
    if modern is not None and (b.modern or any(p.get(k) for k in ("pool", "terrace", "landscape"))):
        holes = modern(b, p, mats) or []
    holes = [*holes, *(q for q, _w, _o in b.wells())]
    if b.cellar:                                             # the grass does not run through the basement
        holes += L.split_rects(b.cellar.polys[0]) if L.rectilinear(b.cellar.polys[0]) else []
    for ex in p.get("extras") or []:                       # the user's own additions: pool, garden, fence …
        code = str(ex.get("code") or "")
        if not code.strip():
            continue
        try:
            try:                                               # the model wrote this extra: read it first
                import _blender_guard                          # put in sys.modules by the Blender side
            except ImportError:
                from plugins import _blender_guard             # outside Blender (tests)
            compiled = _blender_guard.compile_safe(code, filename=f"ek: {ex.get('name', 'ek')}")
        except Exception as exc:
            raise RuntimeError(f"FRIDAY_EXTRA_FAILED::{ex.get('name', 'ek')}::güvenlik: {exc}") from None
        try:
            before = set(bpy.data.objects)
            exec(compiled, _blender_guard.env_for(globals()))
            if ex.get("placed"):                               # the building was turned: what this extra built goes with it
                _move_new(set(bpy.data.objects) - before, ex["placed"])
        except Exception as exc:
            raise RuntimeError(f"FRIDAY_EXTRA_FAILED::{ex.get('name', 'ek')}::{type(exc).__name__}: {exc}") from exc
    bpy.context.view_layer.update()
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root["notes"] = "\n".join(b.notes)
    root["friday_building"] = True
    root["friday_bbox"] = [b.x0, b.y0, 0.0, b.x1, b.y1, float(b.ridge_height())]
    root["friday_holes"] = [list(h) for h in holes]       # the ground opens over the pools
    root["friday_plan"] = json.dumps(p, ensure_ascii=False)
    return root


def _move_new(objects, m):
    """Top-level objects of `objects` under a 2 × 3 plan matrix (a quarter turn or a mirror about the building)."""
    move = Matrix(((m[0][0], m[0][1], 0, m[0][2]), (m[1][0], m[1][1], 0, m[1][2]), (0, 0, 1, 0), (0, 0, 0, 1)))
    bpy.context.view_layer.update()
    for o in objects:
        if o.parent is None or o.parent not in objects:
            o.matrix_world = move @ o.matrix_world
    bpy.context.view_layer.update()                            # a mirrored object keeps its faces outward by itself


def _building_root():
    return next((o for o in bpy.context.scene.objects if o.get("friday_building")), None)


def outdoor(target=None, samples=128, yaw=-32.0, pitch=10.0, plan=None):
    """Grass site, sun and sky for buildings, and an architectural camera.

    With a plan (building_project passes it) the plan's "render" block decides the view and the light:
    a physical sky at the chosen time of day, a level eye-height camera with shifted lens for modern
    buildings (the classic two-point perspective), an aerial view, or a view inside a room."""
    root = _building_root()
    if plan is None and root is not None and root.get("friday_plan"):
        try:
            plan = json.loads(root["friday_plan"])
        except (TypeError, ValueError):
            plan = None
    if plan is None or globals().get("sky") is None:
        return _outdoor_classic(target, samples, yaw, pitch)
    return _outdoor_plan(plan, root, samples)


def _ground(scene, span, holes=()):
    """A thick lawn slab (so pools can open through it) wide enough to reach the horizon."""
    half = span * 40                                          # seen from above too the lawn runs to the horizon
    site = _prism("Arazi", [(-half, -half), (half, -half), (half, half), (-half, half)], -0.06, -0.001)
    if holes:
        _cut(site, [(((x0 + x1) / 2, (y0 + y1) / 2, -0.03), (x1 - x0 - 0.02, y1 - y0 - 0.02, 1.0), 0)
                    for x0, y0, x1, y1 in holes])
        for o in list(scene.objects):                       # the parcel lawn over the pool opens too
            if o.name == "Parsel":
                _cut(o, [(((x0 + x1) / 2, (y0 + y1) / 2, 0.0), (x1 - x0 - 0.02, y1 - y0 - 0.02, 1.0), 0)
                         for x0, y0, x1, y1 in holes])
    site["friday_floor"] = True
    assign(site, lawn("Çim"))                                     # a cut leaves an empty slot: replace, never append
    return site


def _outdoor_plan(plan, root, samples):
    scene = bpy.context.scene
    r = dict(plan.get("render") or {})
    is_modern = bool(plan.get("modern")) or (plan.get("style") or {}).get("facade") == "modern" or \
        bool(plan.get("pool") or plan.get("landscape"))
    view = str(r.get("view") or ("eye" if is_modern else "aerial"))
    time = str(r.get("time") or "day")
    bbox = list(root["friday_bbox"]) if root is not None and root.get("friday_bbox") else None
    holes = [tuple(h) for h in (root.get("friday_holes") or [])] if root is not None else []
    objs = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and not (o.get("friday_floor") or o.get("aether_floor"))]
    span = max((size(o).length for o in objs), default=10.0)
    _ground(scene, max(span, 40.0), holes)
    azimuth = float(r.get("sun", -35.0))
    sky(time, azimuth)
    lights = r.get("interior_lights")
    if lights or (lights is None and (time in ("dusk", "golden") or view == "interior")):
        L = _layout()
        try:
            if time in ("dusk", "golden"):
                room_lights(L.Building(plan))
            else:
                room_lights(L.Building(plan), (1.0, 0.95, 0.9), 2.5)
        except Exception as exc:
            print(f"[yutulan hata] _blender_arch.py oda ışığı: {type(exc).__name__}: {exc}")
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    try:
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.max_bounces = 8
        scene.cycles.caustics_reflective = False
        scene.cycles.caustics_refractive = False
        scene.cycles.blur_glossy = 1.0
    except AttributeError as exc:                         # an older Cycles without one of these settings
        print(f"[yutulan hata] _blender_arch.py render ayarı: {exc}")
    import _cycles
    scene.cycles.use_denoising = getattr(_cycles, "with_openimagedenoise", True)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = float(r.get("exposure", 1.0 if view == "interior" else 0.0))
    except Exception as _exc:
        print(f"[yutulan hata] _blender_arch.py: {type(_exc).__name__}: {_exc}")
    if view == "interior":
        L = _layout()
        cam = interior_camera(L.Building(plan), r.get("room"), r.get("floor") if r.get("floor") is not None else 0, float(r.get("lens", 16.0)))
        if cam is not None:
            return cam
    if bbox is not None:
        x0, y0, z0, x1, y1, z1 = bbox
        for h in holes:                                      # the pool belongs in the picture
            x0, y0, x1, y1 = min(x0, h[0]), min(y0, h[1]), max(x1, h[2]), max(y1, h[3])
        lo, hi = Vector((x0, y0, 0.0)), Vector((x1, y1, z1))
    else:
        pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box] or [Vector((0, 0, 0))]
        lo = Vector((min(q.x for q in pts), min(q.y for q in pts), 0.0))
        hi = Vector((max(q.x for q in pts), max(q.y for q in pts), max(q.z for q in pts)))
    if view == "eye":
        return eye_camera(lo, hi, yaw=float(r.get("yaw", -30.0)), lens=float(r.get("lens", 24.0)))
    keep = [o for o in objs if not o.get("friday_plant")]
    return frame_camera(keep, yaw=float(r.get("yaw", -32.0)), pitch=float(r.get("pitch", 22.0)),
                        lens=float(r.get("lens", 35.0)), margin=1.06, tight=bool(plan.get("campus")))


def _outdoor_classic(target=None, samples=128, yaw=-32.0, pitch=10.0):
    """Grass site, sun and sky for buildings, and an architectural camera (35 mm)."""
    scene = bpy.context.scene
    objs = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and not (o.get("friday_floor") or o.get("aether_floor"))]
    span = max((size(o).length for o in objs), default=10.0)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=span * 6)
    me = bpy.data.meshes.new("Arazi")
    bm.to_mesh(me)
    bm.free()
    site = bpy.data.objects.new("Arazi", me)
    scene.collection.objects.link(site)
    site["friday_floor"] = True
    site.location.z = -0.001
    site.data.materials.append(lawn("Çim"))
    sun = bpy.data.lights.new("Güneş", "SUN")
    sun.energy = 3.5
    sun.angle = math.radians(1.5)
    so = bpy.data.objects.new("Güneş", sun)
    scene.collection.objects.link(so)
    so.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.45, 0.6, 0.85, 1)
        bg.inputs["Strength"].default_value = 0.8
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    import _cycles
    scene.cycles.use_denoising = getattr(_cycles, "with_openimagedenoise", True)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception as _exc:
        print(f"[yutulan hata] _blender_arch.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
    frame_camera(objs, yaw=yaw, pitch=pitch, lens=35.0, margin=1.06)
    return scene.camera
