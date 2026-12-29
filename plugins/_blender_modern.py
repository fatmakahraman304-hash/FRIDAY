"""FRIDAY's modern-architecture layer — loaded inside Blender after _blender_kit.py and _blender_arch.py
(it uses box(), assign(), _prism(), _band(), _cut(), _layout() …). building() calls modern_parts() once the
shell, openings and roof stand; outdoor() uses sky(), eye_camera(), interior_camera() and room_lights().

Everything here is driven by the plan, so it only appears when the user (through the model) asked for it:

    "style":  {"facade": "modern", ...}                          white render, anthracite slim frames
    "modern": {"glazing": "full",                                floor-to-ceiling glass (in _arch_layout)
               "overhang": 0.9, "overhang_sides": ["front", …],  slab edges projecting past the walls (cantilevers)
               "frames": ["front"], "frame_floors": [1],         white fins that close the slab edges into a frame
               "cladding": [{"material": "wood"|"stone"|"dark"|"white", "floors": [1], "sides": ["front"]}],
               "louvers": [{"sides": ["front"], "floors": [1], "span": [0.55, 1.0], "spacing": 0.16}]}
    "terrace": {"rect": [x0, y0, x1, y1], "height": 0.2, "material": "stone"|"wood"}
    "pool":    {"rect": [x0, y0, x1, y1], "depth": 1.4, "loungers": 3, "infinity": "front"|None}
    "landscape": {"trees": [[x, y, h], …], "tree": "birch"|"round", "hedges": [[x0, y0, x1, y1], …],
                  "planters": [[x0, y0, x1, y1], …], "path": true}
    "render":  {"view": "eye"|"aerial"|"interior", "yaw": -30, "room": "Salon", "floor": 0,
                "time": "day"|"golden"|"dusk", "interior_lights": true}
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Vector

SIDES = ("front", "back", "left", "right")


def _io(sockets, name):
    """The enabled socket called `name` — Mix nodes have one per data type with the same name, and older
    Blender (4.2) returns the first, hidden one when looked up by name."""
    for sk in sockets:
        if sk.name == name and getattr(sk, "enabled", True) and not getattr(sk, "is_unavailable", False):
            return sk
    return sockets[name]


# ── materials ────────────────────────────────────────────────────────────────

def cladding_wood(name, color=(0.42, 0.24, 0.12), board=0.12):
    """Vertical timber boards on any wall: a seam every `board` metres, each board its own shade, fine grain."""
    mat, nt, bsdf = _principled(name)
    uv = _wall_uv(nt)                                            # (along the wall, height)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv, sep.inputs[0])
    div = nt.nodes.new("ShaderNodeMath")
    div.operation = "DIVIDE"
    div.inputs[1].default_value = board
    nt.links.new(sep.outputs[0], div.inputs[0])
    flo = nt.nodes.new("ShaderNodeMath")
    flo.operation = "FLOOR"
    nt.links.new(div.outputs[0], flo.inputs[0])
    frac = nt.nodes.new("ShaderNodeMath")
    frac.operation = "FRACT"
    nt.links.new(div.outputs[0], frac.inputs[0])
    seam = nt.nodes.new("ShaderNodeMapRange")                     # 0 in the 6 % gap between boards, 1 on the board
    _io(seam.inputs, "From Min").default_value = 0.0
    _io(seam.inputs, "From Max").default_value = 0.06
    nt.links.new(frac.outputs[0], _io(seam.inputs, "Value"))
    rnd = nt.nodes.new("ShaderNodeTexWhiteNoise")
    rnd.noise_dimensions = "1D"
    nt.links.new(flo.outputs[0], rnd.inputs["W"])
    grain_xyz = nt.nodes.new("ShaderNodeCombineXYZ")
    sx = nt.nodes.new("ShaderNodeMath")
    sx.operation = "MULTIPLY"
    sx.inputs[1].default_value = 60.0
    nt.links.new(sep.outputs[0], sx.inputs[0])
    nt.links.new(sx.outputs[0], grain_xyz.inputs[0])
    nt.links.new(sep.outputs[1], grain_xyz.inputs[1])
    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 3.0
    grain.inputs["Detail"].default_value = 10.0
    nt.links.new(grain_xyz.outputs[0], grain.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY_ADD"
    mix.inputs[1].default_value = 0.5
    nt.links.new(rnd.outputs["Value"], mix.inputs[0])
    nt.links.new(grain.outputs["Fac"], mix.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    c = Vector(color)
    ramp.color_ramp.elements[0].color = (*(c * 0.62), 1)
    ramp.color_ramp.elements[1].color = (*(c * 1.25), 1)
    nt.links.new(mix.outputs[0], ramp.inputs["Fac"])
    dark = nt.nodes.new("ShaderNodeMix")
    dark.data_type = "RGBA"
    _io(dark.inputs, "B").default_value = (*(c * 0.18), 1)
    nt.links.new(_io(seam.outputs, "Result"), _io(dark.inputs, "Factor"))
    # factor 1 on the board → A must be the gap colour, B the board
    nt.links.new(ramp.outputs["Color"], _io(dark.inputs, "B"))
    _io(dark.inputs, "A").default_value = (*(c * 0.15), 1)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    hb = nt.nodes.new("ShaderNodeMath")
    hb.operation = "MULTIPLY_ADD"
    hb.inputs[1].default_value = 0.08
    nt.links.new(grain.outputs["Fac"], hb.inputs[0])
    nt.links.new(_io(seam.outputs, "Result"), hb.inputs[2])
    nt.links.new(hb.outputs[0], bump.inputs["Height"])
    nt.links.new(_io(dark.outputs, "Result"), bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.55)
    return mat


def cladding_stone(name, color=(0.62, 0.57, 0.5)):
    """Long thin stacked stone / travertine panels."""
    mat, nt, bsdf = _principled(name)
    br = nt.nodes.new("ShaderNodeTexBrick")
    c = Vector(color)
    br.inputs["Color1"].default_value = (*c, 1)
    br.inputs["Color2"].default_value = (*(c * 0.82), 1)
    br.inputs["Mortar"].default_value = (*(c * 0.55), 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.004
    br.inputs["Brick Width"].default_value = 0.6
    br.inputs["Row Height"].default_value = 0.15
    br.inputs["Bias"].default_value = 0.0
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.0
    noise.inputs["Detail"].default_value = 12.0
    in_metres(nt, noise)
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    _io(mul.inputs, "Factor").default_value = 0.35
    nt.links.new(_wall_uv(nt), br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], _io(mul.inputs, "A"))
    nt.links.new(noise.outputs["Color"], _io(mul.inputs, "B"))
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.4
    nt.links.new(br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(_io(mul.outputs, "Result"), bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.75)
    return mat


def pavers(name, color=(0.7, 0.68, 0.64), tile=0.6):
    """Large-format outdoor stone tiles with thin joints (terraces, pool deck)."""
    mat, nt, bsdf = _principled(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    c = Vector(color)
    br.inputs["Color1"].default_value = (*c, 1)
    br.inputs["Color2"].default_value = (*(c * 0.93), 1)
    br.inputs["Mortar"].default_value = (*(c * 0.6), 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.004
    br.inputs["Brick Width"].default_value = tile
    br.inputs["Row Height"].default_value = tile
    br.offset = 0.0
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.8
    noise.inputs["Detail"].default_value = 8.0
    in_metres(nt, noise)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    _io(mix.inputs, "Factor").default_value = 0.2
    nt.links.new(br.outputs["Color"], _io(mix.inputs, "A"))
    nt.links.new(noise.outputs["Color"], _io(mix.inputs, "B"))
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    nt.links.new(br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(_io(mix.outputs, "Result"), bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.6)
    return mat


def pool_tiles(name, color=(0.12, 0.45, 0.55)):
    mat, nt, bsdf = _principled(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    c = Vector(color)
    br.inputs["Color1"].default_value = (*c, 1)
    br.inputs["Color2"].default_value = (*(c * 0.8), 1)
    br.inputs["Mortar"].default_value = (0.85, 0.88, 0.88, 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.002
    br.inputs["Brick Width"].default_value = 0.05
    br.inputs["Row Height"].default_value = 0.05
    br.offset = 0.0
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs[0], add.inputs[0])
    nt.links.new(sep.outputs[2], add.inputs[1])
    nt.links.new(add.outputs[0], comb.inputs[0])
    nt.links.new(sep.outputs[1], comb.inputs[1])
    nt.links.new(comb.outputs[0], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], bsdf.inputs["Base Color"])
    _set(bsdf, "Roughness", 0.15)
    return mat


def water(name):
    """Clear pool water: refraction, a blue body and small wind ripples."""
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (0.75, 0.92, 0.95, 1))
    _set(bsdf, "Transmission Weight", 1.0)
    _set(bsdf, "IOR", 1.333)
    _set(bsdf, "Roughness", 0.02)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.6
    noise.inputs["Detail"].default_value = 3.0
    in_metres(nt, noise)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.08
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    out = nt.nodes.get("Material Output")
    absorb = nt.nodes.new("ShaderNodeVolumeAbsorption")
    absorb.inputs["Color"].default_value = (0.35, 0.8, 0.85, 1)
    absorb.inputs["Density"].default_value = 0.35
    if out is not None:
        nt.links.new(absorb.outputs[0], out.inputs["Volume"])
    return mat


def foliage(name, color=(0.16, 0.3, 0.08), light=0.0, single=False):
    """Leaves: colour varies cluster to cluster, a little sheen and translucency so the sun glows through.
    single: a mesh of separate leaves — thin, lit through from behind — not a lump standing for many."""
    mat, nt, bsdf = _principled(name)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.0
    noise.inputs["Detail"].default_value = 6.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    c = Vector(color)
    ramp.color_ramp.elements[0].color = (*(c * 0.55), 1)
    ramp.color_ramp.elements[1].color = (*(c * (1.35 + light)), 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    fine = nt.nodes.new("ShaderNodeTexVoronoi")
    fine.inputs["Scale"].default_value = 40.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    nt.links.new(fine.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.65)
    _set(bsdf, "Subsurface Weight", 0.15)
    _set(bsdf, "Sheen Weight", 0.3)
    if single:
        noise.inputs["Scale"].default_value = 1.7
        in_metres(nt, noise)
        bump.inputs["Strength"].default_value = 0.0
        _set(bsdf, "Roughness", 0.45)
        _set(bsdf, "Subsurface Weight", 0.0)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        through, mix = nt.nodes.new("ShaderNodeBsdfTranslucent"), nt.nodes.new("ShaderNodeMixShader")
        glow = nt.nodes.new("ShaderNodeValToRGB")
        glow.color_ramp.elements[0].color = (*(c * Vector((1.5, 1.5, 0.8))), 1)
        glow.color_ramp.elements[1].color = (*(c * Vector((3.2, 2.7, 1.2))), 1)
        nt.links.new(noise.outputs["Fac"], glow.inputs["Fac"])
        nt.links.new(glow.outputs["Color"], through.inputs["Color"])
        mix.inputs[0].default_value = 0.35
        nt.links.new(bsdf.outputs[0], mix.inputs[1])
        nt.links.new(through.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def bark(name, birch=False):
    mat, nt, bsdf = _principled(name)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 10.0
    in_metres(nt, noise, scale=(2.0, 2.0, 9.0) if birch else (8.0, 8.0, 1.6))          # a birch is marked across, other bark splits along the trunk
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    if birch:
        ramp.color_ramp.elements[0].position = 0.62
        ramp.color_ramp.elements[0].color = (0.82, 0.8, 0.76, 1)
        ramp.color_ramp.elements[1].position = 0.66
        ramp.color_ramp.elements[1].color = (0.08, 0.07, 0.06, 1)
    else:
        ramp.color_ramp.elements[0].color = (0.08, 0.06, 0.04, 1)
        ramp.color_ramp.elements[1].color = (0.25, 0.19, 0.13, 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.85)
    return mat


def parquet(name, color=(0.5, 0.32, 0.18), plank=0.9, row=0.15):
    """Oak planks laid along x: staggered joints, each plank its own shade, satin finish."""
    mat, nt, bsdf = _principled(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    c = Vector(color)
    br.inputs["Color1"].default_value = (*c, 1)
    br.inputs["Color2"].default_value = (*(c * 0.72), 1)
    br.inputs["Mortar"].default_value = (*(c * 0.35), 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.0015
    br.inputs["Brick Width"].default_value = plank
    br.inputs["Row Height"].default_value = row
    br.offset = 0.37
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.0, 60.0, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 2.0
    grain.inputs["Detail"].default_value = 8.0
    nt.links.new(mp.outputs["Vector"], grain.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    _io(mix.inputs, "Factor").default_value = 0.45
    nt.links.new(br.outputs["Color"], _io(mix.inputs, "A"))
    nt.links.new(grain.outputs["Color"], _io(mix.inputs, "B"))
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    nt.links.new(br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(_io(mix.outputs, "Result"), bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.35)
    _set(bsdf, "Coat Weight", 0.2)
    return mat


_MAT_CACHE: dict = {}


def _mat(key, make):
    mat = _MAT_CACHE.get(key)
    if mat is None or mat.name not in bpy.data.materials:
        mat = _MAT_CACHE[key] = make()
    return mat


def _cladding_material(kind, color=None):
    kind = str(kind or "wood").lower()
    if kind in ("wood", "ahşap", "ahsap", "timber"):
        return _mat(("wood", tuple(color or ())), lambda: cladding_wood("Ahşap kaplama", tuple(color or (0.42, 0.24, 0.12))))
    if kind in ("stone", "taş", "tas", "travertine", "traverten"):
        return _mat(("stone", tuple(color or ())), lambda: cladding_stone("Taş kaplama", tuple(color or (0.62, 0.57, 0.5))))
    if kind in ("dark", "koyu", "anthracite", "antrasit", "metal"):
        return _mat(("dark", tuple(color or ())), lambda: metal("Antrasit panel", tuple(color or (0.06, 0.06, 0.065)), 0.5))
    return _mat(("white", tuple(color or ())), lambda: plaster("Beyaz sıva", tuple(color or (0.9, 0.9, 0.88))))


# ── small mesh helpers ───────────────────────────────────────────────────────

def _link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _blob(name, centre, radius, seed, subdiv=3, rough=0.28, squash=1.0):
    """An organic lump (canopy cluster, shrub): an icosphere whose vertices are pushed by smooth random noise."""
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    waves = [(Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized(),
              rng.uniform(1.5, 4.0), rng.uniform(0, 6.28)) for _ in range(6)]
    for v in bm.verts:
        n = v.co.normalized()
        k = sum(math.sin(n.dot(d) * f + ph) for d, f, ph in waves) / len(waves)
        v.co = n * radius * (1 + rough * k)
        v.co.z *= squash
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = _link(bpy.data.objects.new(name, me))
    obj.location = centre
    return obj


def _merge(objs, name):
    objs = [o for o in objs if o is not None]
    if not objs:
        return None
    return join(objs, name) if len(objs) > 1 else objs[0]


def _side_walls(b, side=None, floors=None):
    """Facade WallLines of the layout: [(level, z0, wall)]."""
    out = []
    for fl in b.levels:
        if floors is not None and fl.level not in floors:
            continue
        for wl in fl.walls:
            if wl.side and wl.side in SIDES and (side is None or wl.side in side):
                out.append((fl.level, fl.z, wl))
    return out


def _floors_of(spec, b):
    fl = spec.get("floors") if isinstance(spec, dict) else None
    if fl is None:
        return set(range(b.floors))
    return {int(v) for v in (fl if isinstance(fl, (list, tuple)) else [fl])}


def _sides_of(spec, default=SIDES):
    sd = spec.get("sides") if isinstance(spec, dict) else None
    if sd is None:
        return set(default)
    return {str(v) for v in (sd if isinstance(sd, (list, tuple)) else [sd])}


# ── the modern parts of the building ─────────────────────────────────────────

def overhangs(b, m, mats):
    """Slab edges projecting past the walls on chosen sides: the thick white bands of modern houses."""
    ov = float(m.get("overhang", 0.0) or 0.0)
    if ov <= 0.01:
        return []
    sides = set(m.get("overhang_sides") or SIDES)
    thick = float(m.get("fascia", 0.35))
    made = []
    for level in range(1, b.floors + 1):
        segs = _parts().slab_edges(b.polys[level - 1], ov, sides)          # the same edges the elevations draw
        if not segs:
            continue
        z = level * b.fh
        zb = z + b.ts - thick
        obj = _band(f"Saçak {level}", segs, zb, thick + (0.12 if level == b.floors else 0.0), ov)
        assign(obj, mats["sill"])
        obj["friday_modern"] = True
        made.append(obj)
    return made


def frames(b, m, mats):
    """White fins at both ends of a facade that close the projecting slabs into a picture frame."""
    sides = m.get("frames")
    if not sides:
        return []
    sides = set(SIDES) if sides is True else {str(s) for s in (sides if isinstance(sides, (list, tuple)) else [sides])}
    ov = max(float(m.get("overhang", 0.0) or 0.0), 0.3)
    floors = m.get("frame_floors")
    floors = set(range(b.floors)) if floors is None else {int(v) for v in floors}
    fin_t = float(m.get("fin", 0.3))
    boxes = []
    for level, z0, wl in _side_walls(b, sides, floors):
        a, c = Vector((*wl.a, 0)), Vector((*wl.b, 0))
        d = (c - a).normalized()
        n = Vector((*wl.outward, 0)).normalized()
        h = b.fh                                       # slab top below … slab bottom above
        zc = level * b.fh + b.ts + (h - b.ts) / 2
        rz = math.degrees(math.atan2(n.y, n.x))
        for end, sgn in ((a, 1.0), (c, -1.0)):
            p = end - d * sgn * (wl.t / 2) + n * (wl.t / 2 + ov / 2) + d * sgn * (fin_t / 2)
            boxes.append(((p.x, p.y, zc), (ov + 0.02, fin_t, h - b.ts + 0.02), rz))
    if not boxes:
        return []
    obj = _boxes_mesh("Cephe çerçevesi", boxes)
    assign(obj, mats["sill"])
    obj["friday_modern"] = True
    return [obj]


def cladding(b, m, mats):
    """Re-dress chosen facades (floor, side) in timber boards, stone or anthracite — the geometry stays exact."""
    specs = m.get("cladding")
    if not specs:
        return 0
    if isinstance(specs, dict):
        specs = [specs]
    count = 0
    objs = list(bpy.context.scene.objects)
    for spec in specs:
        mat = _cladding_material(spec.get("material"), spec.get("color"))
        floors, sides = _floors_of(spec, b), _sides_of(spec)
        for level in floors:
            for side in sides:
                key = f"Dış duvar {side} {level}"
                for o in objs:
                    if o.name == key or o.name.startswith(key + "."):
                        dress(o, mat)
                        count += 1
    return count


def louvers(b, m, mats):
    """Vertical timber fins standing off a facade (brise-soleil), over the part of the wall the user chose."""
    specs = m.get("louvers")
    if not specs:
        return []
    if isinstance(specs, dict):
        specs = [specs]
    made = []
    for k, spec in enumerate(specs):
        sp = float(spec.get("spacing", 0.16))
        dep = float(spec.get("depth", 0.18))
        wid = float(spec.get("width", 0.045))
        off = float(spec.get("offset", 0.25))
        lo, hi = (spec.get("span") or [0.0, 1.0])[:2]
        boxes = []
        for level, z0, wl in _side_walls(b, _sides_of(spec, ("front",)), _floors_of(spec, b)):
            a, c = Vector((*wl.a, 0)), Vector((*wl.b, 0))
            d = (c - a).normalized()
            n = Vector((*wl.outward, 0)).normalized()
            length = (c - a).length
            u0, u1 = float(lo) * length + 0.05, float(hi) * length - 0.05
            h = b.wall_h
            rz = math.degrees(math.atan2(d.y, d.x))
            u = u0
            while u <= u1:
                p = a + d * u + n * (wl.t / 2 + off + dep / 2)
                boxes.append(((p.x, p.y, z0 + h / 2), (wid, dep, h), rz))
                u += sp
            for zz in (z0 + 0.03, z0 + h - 0.03):                   # top and bottom rails hold the fins
                p0, p1 = a + d * u0, a + d * u1
                mid = (p0 + p1) / 2 + n * (wl.t / 2 + off + dep / 2)
                boxes.append(((mid.x, mid.y, zz), ((p1 - p0).length + wid, dep, 0.06), rz))
        if boxes:
            obj = _boxes_mesh(f"Ahşap jaluzi {k + 1}", boxes)
            assign(obj, _cladding_material(spec.get("material", "wood"), spec.get("color")))
            obj["friday_modern"] = True
            made.append(obj)
    return made


# ── terrace, pool, loungers ──────────────────────────────────────────────────

def _rect(r):
    x0, y0, x1, y1 = (float(v) for v in r[:4])
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _rect_poly(r):
    x0, y0, x1, y1 = _rect(r)
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def lounger(name, x, y, rz, mats_frame, mats_pad):
    rot = math.radians(rz)
    def at(u, v):
        return (x + u * math.cos(rot) - v * math.sin(rot), y + u * math.sin(rot) + v * math.cos(rot))
    boxes = []
    for u in (-0.85, 0.85):
        for v in (-0.3, 0.3):
            px, py = at(u, v)
            boxes.append(((px, py, 0.14), (0.05, 0.05, 0.28), rz))
    px, py = at(0, 0)
    frame = _boxes_mesh(f"{name} gövde", boxes + [((px, py, 0.29), (1.9, 0.68, 0.04), rz)])
    assign(frame, mats_frame)
    pad = box(f"{name} minder", (1.3, 0.64, 0.07), (*at(-0.25, 0), 0.345), bevel=0.025, rot=(0, 0, rz))
    back = box(f"{name} sırtlık", (0.6, 0.64, 0.07), (*at(0.72, 0), 0.5), bevel=0.025)
    back.rotation_euler = (0.0, -0.6, rot)                    # tilted up towards the head end
    for o in (pad, back):
        assign(o, mats_pad)
    return [frame, pad, back]


def terrace_and_pool(b, p, mats):
    """A paved platform level with the ground floor, a sunken pool with tiles, coping, water and loungers.
    Returns the rectangles the ground must open for (pool basin)."""
    pool = p.get("pool") if isinstance(p.get("pool"), dict) else None
    ter = p.get("terrace") if isinstance(p.get("terrace"), dict) else None
    if not pool and not ter:
        return []
    holes = []
    deck = float((pool or {}).get("deck", 1.6))
    if ter and ter.get("rect"):
        tpoly = _rect_poly(ter["rect"])
    elif ter and ter.get("poly"):
        tpoly = [tuple(v) for v in ter["poly"]]
    else:
        x0, y0, x1, y1 = _rect(pool["rect"])
        tpoly = _rect_poly((x0 - deck, y0 - deck, x1 + deck, y1 + deck))
    th = float((ter or {}).get("height", b.ts))
    kind = str((ter or {}).get("material", "stone"))
    tmat = cladding_wood("Ahşap deck", (0.45, 0.28, 0.15), 0.14) if kind in ("wood", "ahşap", "deck") else \
        pavers("Teras taşı", tuple((ter or {}).get("color") or (0.74, 0.71, 0.66)))
    platform = _prism("Dış teras", tpoly, -0.3, th)
    made = []
    if pool and pool.get("rect"):
        x0, y0, x1, y1 = _rect(pool["rect"])
        depth = float(pool.get("depth", 1.4))
        cx, cy, w, d = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        _cut(platform, [((cx, cy, 0), (w, d, 4.0), 0)])
        wall_t = 0.25
        zf = th - depth
        shell = _band("Havuz kabuğu", [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)),
                                        ((x0, y1), (x0, y0))], zf, depth, wall_t)
        floor_ = box("Havuz tabanı", (w, d, 0.2), (cx, cy, zf - 0.1), bevel=0)
        tiles = pool_tiles("Havuz mozaiği", tuple(pool.get("tile_color") or (0.1, 0.42, 0.52)))
        for o in (shell, floor_):
            assign(o, tiles)
        wl = th - float(pool.get("freeboard", 0.08))
        wtr = box("Havuz suyu", (w - 2 * wall_t - 0.004, d - 2 * wall_t - 0.004, wl - zf - 0.002),
                  (cx, cy, (wl + zf) / 2), bevel=0)
        assign(wtr, water("Havuz suyu"))
        inf = pool.get("infinity")
        edges = {"front": ((x0, y0), (x1, y0)), "right": ((x1, y0), (x1, y1)),
                 "back": ((x1, y1), (x0, y1)), "left": ((x0, y1), (x0, y0))}
        cop_boxes = []
        for s, ((ax, ay), (bx, by)) in edges.items():
            if s == inf:
                continue
            mx, my = (ax + bx) / 2, (ay + by) / 2
            horiz = abs(by - ay) < 1e-6
            length = abs(bx - ax) if horiz else abs(by - ay)
            nx, ny = {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}[s]
            c = (mx + nx * 0.07, my + ny * 0.07, th + 0.02)
            cop_boxes.append((c, ((length + 0.64) if horiz else 0.4, 0.4 if horiz else (length + 0.64), 0.05), 0))
        if cop_boxes:
            coping = _boxes_mesh("Havuz harpuştası", cop_boxes)
            assign(coping, _mat("coping", lambda: stone("Harpuşta taşı", (0.9, 0.89, 0.86))))
            made.append(coping)
        if inf in edges:                                        # the catch channel below the overflow edge
            (ax, ay), (bx, by) = edges[inf]
            nx, ny = {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}[inf]
            horiz = abs(by - ay) < 1e-6
            length = abs(bx - ax) if horiz else abs(by - ay)
            ch = box("Taşma kanalı", ((length if horiz else 0.35), (0.35 if horiz else length), 0.1),
                     ((ax + bx) / 2 + nx * 0.3, (ay + by) / 2 + ny * 0.3, th - 0.12), bevel=0)
            assign(ch, tiles)
            made.append(ch)
        made += [shell, floor_, wtr]
        holes.append((x0, y0, x1, y1))
        n = int(pool.get("loungers", 0) or 0)
        if n > 0:                                              # in a row on the deck along the pool's long side
            fr = _mat("lounger", lambda: plastic("Şezlong gövdesi", (0.92, 0.92, 0.9), 0.35))
            pad = _mat("pad", lambda: fabric("Şezlong minderi", (0.85, 0.83, 0.78)))
            along_x = w >= d
            for i in range(n):
                if along_x:
                    lx = x0 + w * (i + 0.5) / n
                    far = pool.get("loungers_side", "back") == "back"      # the head end is away from the water
                    made += lounger(f"Şezlong {i + 1}", lx, y1 + 1.4 if far else y0 - 1.4, 90 if far else -90, fr, pad)
                else:
                    ly = y0 + d * (i + 0.5) / n
                    far = pool.get("loungers_side", "right") == "right"
                    made += lounger(f"Şezlong {i + 1}", x1 + 1.4 if far else x0 - 1.4, ly, 0 if far else 180, fr, pad)
    assign(platform, tmat)
    made.append(platform)
    for o in made:
        o["friday_modern"] = True
    return holes


# ── landscape ────────────────────────────────────────────────────────────────

def _leaves(name, spots, size, seed, up=0.35):
    """One mesh of single leaves, a small folded diamond each. spots: [(point, direction the plant's surface faces there)]."""
    rng = random.Random(seed)
    verts, faces = [], []
    for (px, py, pz), (nx, ny, nz) in spots:
        n = Vector((nx + rng.gauss(0, 0.55), ny + rng.gauss(0, 0.55), nz + up + rng.gauss(0, 0.45)))
        n = n.normalized() if n.length > 1e-3 else Vector((0, 0, 1))
        along = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 0.3)))
        along = along - n * along.dot(n)                        # the leaf lies in the surface, its tip hanging a little
        along = along.normalized() if along.length > 1e-3 else n.orthogonal().normalized()
        across, ln = n.cross(along), size * rng.uniform(0.7, 1.35)
        p, k = Vector((px, py, pz)), len(verts)
        half, fold = across * (ln * 0.3), n * (ln * 0.08)
        verts += [p, p + along * (ln * 0.45) + half + fold, p + along * ln, p + along * (ln * 0.45) - half + fold]
        faces += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    return _link(bpy.data.objects.new(name, me))


def _leaf_spots(centre, rx, rz, clusters, each, spread, seed):
    """Where the leaves of a crown sit: in bunches at the ends of twigs, thickest near the outside, with holes between them."""
    rng, out = random.Random(seed), []
    cx, cy, cz = centre
    for _ in range(clusters):
        while True:
            u, v, w = rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)
            d = math.sqrt(u * u + v * v + w * w)
            if 0.3 < d <= 1:
                break
        s = 1 - 0.35 * max(0.0, w) ** 2                          # a crown is narrower at its top
        bx, by, bz = cx + u * rx * s, cy + v * rx * s, cz + w * rz
        r = spread * rng.uniform(0.7, 1.3)
        for _leaf in range(each):
            a, b, c = rng.gauss(0, 0.5), rng.gauss(0, 0.5), rng.gauss(0, 0.38)
            out.append(((bx + a * r, by + b * r, bz + c * r), (a + u * 0.6, b + v * 0.6, c + 0.2)))
    return out


def _crown(name, centre, rx, rz, count, lump, seed):
    """A broken, leafy crown: many small lumps scattered through an ellipsoid (denser inside), one mesh."""
    rng = random.Random(seed)
    parts = []
    cx, cy, cz = centre
    for i in range(count):
        while True:
            u, v, w = rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)
            if u * u + v * v + w * w <= 1:
                break
        k = 0.55 + 0.45 * (u * u + v * v + w * w) ** 0.5            # lumps get smaller towards the edge
        r = lump * rng.uniform(0.7, 1.25) * (1.15 - 0.35 * k)
        parts.append(_blob(f"{name} {i}", (cx + u * rx, cy + v * rx, cz + w * rz), r, seed * 97 + i,
                           subdiv=2, rough=0.3))
    return _merge(parts, name)


def tree(name, x, y, height=6.0, kind="round", seed=1):
    rng = random.Random(seed)
    birch = kind == "birch"
    r0 = 0.1 if birch else 0.16
    trunk_h = height * (0.7 if birch else 0.5)
    trunk = lathe(f"{name} gövde", [(0.0, 0.0), (r0 * 1.3, 0.0), (r0, 0.4), (r0 * 0.45, trunk_h), (0.0, trunk_h)],
                  loc=(x, y, 0.0), steps=16)
    assign(trunk, _mat(("bark", birch), lambda: bark("Gövde", birch)))
    made = [trunk]
    branches = []                                        # a few limbs reach into the crown
    for i in range(4 if birch else 5):
        ang = rng.uniform(0, 6.28) + i * 1.57
        z0 = trunk_h * rng.uniform(0.55, 0.85)
        ln = height * (0.18 if birch else 0.26)
        pts = [(x, y, z0), (x + math.cos(ang) * ln * 0.5, y + math.sin(ang) * ln * 0.5, z0 + ln * 0.55),
               (x + math.cos(ang) * ln, y + math.sin(ang) * ln, z0 + ln * 0.9)]
        br = tube(f"{name} dal {i + 1}", pts, r0 * 0.32, bevel_res=2)
        assign(br, _mat(("bark", birch), lambda: bark("Gövde", birch)))
        branches.append(br)
    made += branches
    if birch:                                            # tall, loose, airy crown
        centre, rx, rz = (x, y, trunk_h * 0.62 + (height - trunk_h * 0.62) * 0.55), height * 0.17, (height - trunk_h * 0.62) * 0.52
        crown = _leaves(f"{name} taç", _leaf_spots(centre, rx, rz, 95, 95, height * 0.05, seed), 0.105, seed)
        leaf = _mat("leaf_birch", lambda: foliage("Huş yaprağı", (0.2, 0.32, 0.06), 0.1, single=True))
    else:
        cr = height * 0.27
        centre = (x, y, trunk_h + cr * 0.75)
        crown = _leaves(f"{name} taç", _leaf_spots(centre, cr, cr * 0.85, 120, 90, cr * 0.3, seed), 0.15, seed)
        leaf = _mat("leaf_round", lambda: foliage("Yaprak", (0.1, 0.2, 0.045), single=True))
        core = _crown(f"{name} iç taç", centre, cr * 0.6, cr * 0.5, 14, cr * 0.3, seed)           # the dark of the inside, so the sky does not show through everywhere
        assign(core, _mat("leaf_inside", lambda: foliage("İç yaprak", (0.03, 0.06, 0.015))))
        made.append(core)
    assign(crown, leaf)
    made.append(crown)
    for o in made:
        o["friday_modern"] = True
        o["friday_plant"] = True
    return made


def hedge(name, rect, height=0.9, seed=3):
    """A clipped hedge: a dark body with its leaves standing on every side of it, so its edge is soft, not geometric."""
    x0, y0, x1, y1 = _rect(rect)
    w, d = max(x1 - x0, 0.3), max(y1 - y0, 0.3)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    core = box(f"{name} gövde", (w * 0.96, d * 0.9, height * 0.94), (cx, cy, height * 0.47), bevel=min(w, d, height) * 0.22)
    assign(core, _mat("leaf_inside", lambda: foliage("İç yaprak", (0.03, 0.06, 0.015))))
    sides = [((0, 0, 1), w * d), ((0, -1, 0), w * height), ((0, 1, 0), w * height), ((-1, 0, 0), d * height), ((1, 0, 0), d * height)]
    whole = sum(a for _n, a in sides)
    each = min(1100.0, 26000.0 / whole)                          # a long hedge gets larger leaves, not a mesh nobody can open
    rng, spots = random.Random(seed), []
    for (nx, ny, nz), area in sides:
        for _ in range(int(area * each)):
            u, v, out = rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.gauss(0.0, 0.025)
            wave = 0.03 * math.sin(u * w * 2.1 + seed) + 0.02 * math.sin(v * 9.0 + u * w * 4.7)
            if nz:
                spots.append(((cx + u * w * 0.97, cy + v * d * 0.95, height * 0.94 + out + wave), (0, 0, 1)))
            elif ny:
                spots.append(((cx + u * w * 0.97, cy + ny * (d / 2 - 0.04 + out + wave), (v + 0.5) * height * 0.95), (0, ny, 0)))
            else:
                spots.append(((cx + nx * (w / 2 - 0.04 + out + wave), cy + u * d * 0.95, (v + 0.5) * height * 0.95), (nx, 0, 0)))
    leaves = _leaves(f"{name} yaprak", spots, 0.075 * math.sqrt(1100.0 / each), seed)
    for v in leaves.data.vertices:                              # clipped: nothing sticks out of its shape or into the ground
        v.co = (min(max(v.co.x, cx - w / 2), cx + w / 2), min(max(v.co.y, cy - d / 2), cy + d / 2), min(max(v.co.z, 0.0), height))
    assign(leaves, _mat("hedge", lambda: foliage("Çit bitkisi", (0.085, 0.18, 0.04), single=True)))
    obj = _merge([core, leaves], name)
    obj["friday_modern"] = True
    obj["friday_plant"] = True
    return obj


def planter(name, rect, height=0.5, seed=5):
    x0, y0, x1, y1 = _rect(rect)
    cx, cy, w, d = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    shell = _band(f"{name} saksı", [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))],
                  0.0, height, 0.12)
    assign(shell, _mat("concrete", lambda: stone("Brüt beton", (0.6, 0.6, 0.58))))
    soil = box(f"{name} toprak", (w - 0.24, d - 0.24, 0.05), (cx, cy, height - 0.08), bevel=0)
    assign(soil, _mat("soil", lambda: stone("Toprak", (0.1, 0.07, 0.05))))
    plants = hedge(f"{name} bitki", (x0 + 0.15, y0 + 0.15, x1 - 0.15, y1 - 0.15), 0.6, seed)
    plants.location.z += height - 0.1
    for o in (shell, soil):
        o["friday_modern"] = True
    return [shell, soil, plants]


def _entrance_point(b):
    for wl in b.levels[0].walls if b.levels else []:
        for o in wl.openings:
            if o.kind == "entrance":
                ax, ay = wl.a
                bx, by = wl.b
                ln = math.dist(wl.a, wl.b) or 1.0
                u = o.u
                px, py = ax + (bx - ax) * u / ln, ay + (by - ay) * u / ln
                return (px, py), wl.outward, o.width
    return None


def landscape(b, p):
    spec = p.get("landscape")
    if not isinstance(spec, dict):
        return []
    made = []
    kind = str(spec.get("tree", "round"))
    for i, t in enumerate(spec.get("trees") or []):
        try:
            x, y = float(t[0]), float(t[1])
            h = float(t[2]) if len(t) > 2 else (7.5 if kind == "birch" else 6.0)
        except (TypeError, ValueError, IndexError):
            continue
        made += tree(f"Ağaç {i + 1}", x, y, h, kind, seed=i + 1)
    for i, r in enumerate(spec.get("hedges") or []):
        made.append(hedge(f"Çit {i + 1}", r, float(spec.get("hedge_height", 0.9)), seed=50 + i * 7))
    for i, r in enumerate(spec.get("planters") or []):
        made += planter(f"Saksı {i + 1}", r, seed=90 + i * 5)
    if spec.get("path"):                                  # stepping stones from the door outwards
        ent = _entrance_point(b)
        if ent:
            (px, py), (nx, ny), w = ent
            length = float(spec.get("path_length", 7.0)) if not isinstance(spec.get("path"), dict) else \
                float(spec["path"].get("length", 7.0))
            stones = []
            rz = math.degrees(math.atan2(ny, nx)) + 90
            k, s = 0, b.t / 2 + 0.75
            while s < length:
                stones.append(((px + nx * s, py + ny * s, 0.02), (max(w + 0.4, 1.4), 0.5, 0.05), rz))
                s += 0.85
                k += 1
            if stones:
                path = _boxes_mesh("Giriş yolu", stones)
                assign(path, _mat("path", lambda: stone("Basamak taşı", (0.72, 0.71, 0.68))))
                path["friday_modern"] = True
                made.append(path)
    return made


WET = ("banyo", "wc", "tuvalet", "duş", "dus", "lavabo", "ıslak", "islak", "bath")


def floor_finish(b, m):
    """Wood floors in the rooms (stone in wet rooms), a centimetre over the slab — what the interior views show."""
    kind = str(m.get("floor", "wood")).lower()
    tag = " bodrum" if b.below else ""
    if kind in ("none", "yok", "false"):
        return []
    wood_ = _mat(("parquet", kind), lambda: parquet("Parke", (0.55, 0.36, 0.2) if kind != "dark" else (0.25, 0.15, 0.08)))
    wet = _mat("wet_floor", lambda: pavers("Seramik zemin", (0.82, 0.8, 0.77), 0.6))
    made = []
    for fl in b.levels:
        for k, r in enumerate(b.rooms_of(fl.level)):
            try:
                x0, y0, x1, y1 = _rect(r["rect"])
            except (KeyError, TypeError, ValueError):
                continue
            name = str(r.get("name", ""))
            pieces = _around_all((x0, y0, x1, y1), b.slab_holes(fl.level))      # never over the stair, the lift or a gallery
            if not pieces:
                continue
            fin = _boxes_mesh(f"Zemin kaplaması {name} {fl.level}{tag}", [(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, fl.z + 0.005), (q[2] - q[0], q[3] - q[1], 0.01), 0)
                                                                     for q in pieces])
            assign(fin, wet if any(w in name.lower() for w in WET) else wood_)
            fin["friday_modern"] = True
            made.append(fin)
    return made


def _around_all(r, holes):
    left = [r]
    for h in holes:
        left = [q for p in left for q in _around(p, h)]
    return left


def _around(r, hole):
    """The rectangles left of r when the hole is taken out of it."""
    x0, y0, x1, y1 = r
    if hole is None or not (x0 < hole[2] and hole[0] < x1 and y0 < hole[3] and hole[1] < y1):
        return [r]
    a, c, b_, d = max(x0, hole[0]), max(y0, hole[1]), min(x1, hole[2]), min(y1, hole[3])
    return [q for q in ((x0, y0, x1, c), (x0, d, x1, y1), (x0, c, a, d), (b_, c, x1, d)) if q[2] - q[0] > 0.02 and q[3] - q[1] > 0.02]


def ceilings(b, material):
    """Plaster under a concrete slab: from inside a room one does not see the raw floor above."""
    made = []
    for fl in b.levels:
        z, boxes = fl.z + b.wall_h, []
        for r in b.rooms_of(fl.level):
            try:
                rect = _rect(r["rect"])
            except (KeyError, TypeError, ValueError):
                continue
            boxes += [(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, z - 0.004), (q[2] - q[0], q[3] - q[1], 0.008), 0)
                      for q in _around_all(rect, b.slab_holes(fl.level + 1) if not b.below else [_rect(b.stairs)] if fl.stairs_up else [])]
        if boxes:
            obj = assign(_boxes_mesh(f"Tavan sıvası {fl.level}", boxes), material)
            obj["friday_hangs"] = True
            made.append(obj)
    return made


def modern_parts(b, p, mats):
    """Everything modern the plan asked for, after the shell stands. Returns the ground holes (pools)."""
    m = b.modern if isinstance(getattr(b, "modern", None), dict) else (p.get("modern") or {})
    if m:
        overhangs(b, m, mats)
        frames(b, m, mats)
        cladding(b, m, mats)
        louvers(b, m, mats)
        if p.get("furniture", True) is False:                  # building() has laid them otherwise
            floor_finish(b, m)
    holes = terrace_and_pool(b, p, mats)
    landscape(b, p)
    return holes


# ── light, sky, cameras (used by outdoor()) ──────────────────────────────────

TIMES = {"day": (38.0, 2.6, 0.075), "morning": (24.0, 2.3, 0.07), "golden": (11.0, 2.0, 0.06), "dusk": (3.0, 0.35, 0.035)}


def sky(time="day", azimuth=-35.0):
    """A physical sky (multiple scattering where Blender has it) and a sun lamp aimed the same way.
    azimuth: where the sun stands seen from the building, measured from its front (-y) towards its right (+x); -35 = front left."""
    scene = bpy.context.scene
    elev, sun_e, strength = TIMES.get(str(time), TIMES["day"])
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    sk = nt.nodes.new("ShaderNodeTexSky")
    ok = False
    for kind in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
        try:
            sk.sky_type = kind
            ok = True
            break
        except (TypeError, ValueError):
            continue
    if ok:
        for attr, val in (("sun_disc", False), ("sun_elevation", math.radians(elev)),
                          ("sun_rotation", math.radians(180 - azimuth)), ("altitude", 200.0)):
            try:
                setattr(sk, attr, val)
            except (AttributeError, TypeError) as exc:            # this Blender's sky has no such setting
                print(f"[yutulan hata] _blender_modern.py gökyüzü {attr}: {exc}")
        if sk.sky_type == "HOSEK_WILKIE":
            try:
                sk.sun_direction = (math.sin(math.radians(azimuth)), -math.cos(math.radians(azimuth)),
                                    math.sin(math.radians(elev)))
                sk.turbidity = 2.5
            except (AttributeError, TypeError) as exc:
                print(f"[yutulan hata] _blender_modern.py gökyüzü yönü: {exc}")
            strength *= 0.6
        nt.links.new(sk.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    sun = next((o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN"), None)
    if sun is None:
        sun = _link(bpy.data.objects.new("Güneş", bpy.data.lights.new("Güneş", "SUN")))
    sun.data.energy = sun_e
    sun.data.angle = math.radians(0.8)
    warm = {"day": (1.0, 0.97, 0.92), "morning": (1.0, 0.93, 0.85), "golden": (1.0, 0.78, 0.55),
            "dusk": (1.0, 0.6, 0.4)}.get(str(time), (1.0, 0.97, 0.92))
    sun.data.color = warm
    # the light travels from the sun towards the ground: tilt from straight down by (90 - elevation). (It was turned by 180° more:
    # the lamp stood behind the house, its front lay in shade and the shadows ran against the sky.)
    sun.rotation_euler = (math.radians(90 - elev), 0.0, math.radians(azimuth))
    return sun


def room_lights(b, warmth=(1.0, 0.8, 0.6), watts_m2=6.0):
    """Ceiling light in every room: warm at dusk, when it makes the glass glow; by day a weak, nearly white one that lifts the corners
    the sky does not reach."""
    made = []
    whole = b
    for b, fl in whole.all_levels():
        for k, r in enumerate(b.rooms_of(fl.level)):
            try:
                x0, y0, x1, y1 = _rect(r["rect"])
            except (KeyError, TypeError, ValueError):
                continue
            w, d = x1 - x0, y1 - y0
            if w * d < 1.0:
                continue
            lt = bpy.data.lights.new(f"Oda ışığı {fl.level}-{k + 1}", "AREA")
            lt.shape = "RECTANGLE"
            lt.size, lt.size_y = w * 0.7, d * 0.7
            lt.energy = watts_m2 * w * d
            lt.color = warmth
            ob = _link(bpy.data.objects.new(lt.name, lt))
            ob.location = ((x0 + x1) / 2, (y0 + y1) / 2, fl.z + b.wall_h - 0.08)
            made.append(ob)
    return made


def eye_camera(lo, hi, yaw=-30.0, lens=24.0, height=1.65, margin=1.12):
    """Two-point perspective from eye height: the camera stays level (vertical lines stay vertical) and the
    lens is shifted up to frame the building — how architectural photographers shoot."""
    scene = bpy.context.scene
    cam = scene.camera
    if cam is None:
        cam = _link(bpy.data.objects.new("Kamera", bpy.data.cameras.new("Kamera")))
        scene.camera = cam
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL"
    aspect = scene.render.resolution_x / max(scene.render.resolution_y, 1)
    tx = math.tan(cam.data.angle_x / 2)
    ty = tx / aspect
    y = math.radians(yaw)
    v = Vector((math.sin(y), -math.cos(y), 0.0))                 # from the target towards the camera
    fwd = -v
    right = fwd.cross(Vector((0, 0, 1))).normalized()
    aim = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, height))
    corners = [Vector((a, b_, c)) for a in (lo.x, hi.x) for b_ in (lo.y, hi.y) for c in (lo.z, hi.z)]
    dist = max((c - aim).dot(v) + abs((c - aim).dot(right)) / tx for c in corners) * margin
    for _ in range(40):                                          # step back until the height fits too
        pos = aim + v * dist
        ys = []
        for c in corners:
            depth = (c - pos).dot(fwd)
            ys.append((c.z - height) / max(depth, 0.1))
        if max(ys) - min(ys) <= 2 * ty / margin:
            break
        dist *= 1.06
    pos = aim + v * dist
    cam.location = pos
    cam.rotation_euler = (math.radians(90), 0.0, math.atan2(fwd.y, fwd.x) - math.radians(90))
    mid = (max(ys) + min(ys)) / 2
    cam.data.shift_x = 0.0
    cam.data.shift_y = max(-0.6, min(0.6, mid / (2 * tx)))
    cam.data.clip_start, cam.data.clip_end = 0.1, dist * 50
    return cam


def interior_camera(b, room=None, floor=0, lens=16.0):
    """In the named room (on whichever floor it is; without a name the largest one of the floor) at 1.3 m, from where its furniture and
    windows show best (core/arch_interior.py:best_view)."""
    ai = _interior()
    scene = bpy.context.scene
    try:
        floor = int(floor or 0)
    except (TypeError, ValueError):
        floor = 0
    if b.cellar and (floor < 0 or room and not ai.has_room(b, room) and ai.has_room(b.cellar, room)):
        b, floor = b.cellar, 0
    level, pick = ai.named_room(b, room, floor)
    if pick is None:
        return None
    if room:
        print(f"[Mimari] iç görünüş: {pick.get('name')} ({b.label(level)})")
    z = next(f.z for f in b.levels if f.level == level)
    cam = scene.camera
    if cam is None:
        cam = _link(bpy.data.objects.new("Kamera", bpy.data.cameras.new("Kamera")))
        scene.camera = cam
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.shift_y = 0.0
    (x, y), (dx, dy) = ai.best_view(b, level, pick, math.degrees(cam.data.angle_x))
    cam.location = (x, y, z + 1.3)
    cam.rotation_euler = (math.radians(90), 0.0, math.atan2(dy, dx) - math.radians(90))
    cam.data.clip_start, cam.data.clip_end = 0.05, 500
    return cam
