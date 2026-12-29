"""FRIDAY's Blender toolkit — loaded inside Blender before every script FRIDAY
writes, so a script can say `wood("Ceviz")` or `place_on(leg, floor)` instead of
fighting node trees and bounding boxes. Everything here uses real metres.

The functions (documented for the model in KIT_DOC in _blender_brain.py):
    clear()                                       empty scene
    box(name, size, loc=(0,0,0), bevel=0.004, rot=(0,0,0))        size = full x,y,z extents
    cylinder(name, radius, depth, loc=(0,0,0), bevel=0.002, rot=(0,0,0), verts=64)
    sphere(name, radius, loc=(0,0,0), segments=64)
    tube(name, points, radius, bevel_res=12)      a round bar through 3D points (rails, handles, frames)
    lathe(name, profile, loc=(0,0,0), steps=96)   profile = [(radius, z), ...] turned around z (vases, cups, lamps)
    extrude(name, outline, depth, loc=(0,0,0), bevel=0.003)   2D outline [(x,y),...] made thick along z
    wood(name, color=(0.36,0.2,0.1), grain=1.0)   procedural wood
    metal(name, color=(0.8,0.8,0.82), rough=0.25) brushed metal
    plastic(name, color, rough=0.4) / paint(name, color, rough=0.25, coat=0.6)
    glass(name, tint=(1,1,1), rough=0.0) / fabric(name, color) / rubber(name) / stone(name, color)
    emission(name, color, strength=8)
    assign(obj, material)
    bottom(obj) / top(obj) / size(obj)            world-space bounds
    on_floor(obj)                                 rest the object on z = 0
    place_on(obj, base, x=None, y=None)           rest obj exactly on top of base (optionally at x,y)
    touch(obj, other, axis="z")                   slide obj along an axis until it touches other
    smooth(obj, angle=35)                         smooth shading with sharp edges kept
    join(objs, name)                              one object
    group(name, objs)                             an empty parent for several parts
    studio(target=None, floor=True)               floor, softbox lights, world, framed camera, Cycles
    frame_camera(objs=None)                       camera aimed and framed on the meshes
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Vector


def _link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _mesh_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return _link(bpy.data.objects.new(name, me))


def _bevel(obj, width, segments=3):
    if width and width > 0:
        m = obj.modifiers.new("Pah", "BEVEL")
        m.width = width
        m.segments = segments
        m.limit_method = "ANGLE"
        try:
            m.harden_normals = True
        except Exception as _exc:
            print(f"[yutulan hata] _blender_kit.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
    return obj


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def box(name, size, loc=(0, 0, 0), bevel=0.004, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = [math.radians(a) for a in rot]
    return _bevel(obj, min(bevel, min(size) * 0.45))


def cylinder(name, radius, depth, loc=(0, 0, 0), bevel=0.002, rot=(0, 0, 0), verts=64):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=radius, radius2=radius, depth=depth)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = [math.radians(a) for a in rot]
    smooth(obj)
    return _bevel(obj, min(bevel, radius * 0.4, depth * 0.4))


def sphere(name, radius, loc=(0, 0, 0), segments=64):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=radius)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    return smooth(obj, 80)


def tube(name, points, radius, bevel_res=12):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY" if len(points) < 3 else "NURBS")
    sp.points.add(len(points) - 1)
    for p, c in zip(sp.points, points):
        p.co = (c[0], c[1], c[2], 1)
    if sp.type == "NURBS":
        sp.use_endpoint_u = True
        sp.order_u = 3
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    return _link(bpy.data.objects.new(name, cu))


def lathe(name, profile, loc=(0, 0, 0), steps=96):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        ring = [bm.verts.new((r * math.cos(2 * math.pi * i / steps), r * math.sin(2 * math.pi * i / steps), z))
                for i in range(steps)]
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(steps):
            j = (i + 1) % steps
            bm.faces.new((a[i], a[j], b[j], b[i]))
    obj = _mesh_obj(name, bm)
    obj.location = loc
    bm2 = bmesh.new()
    bm2.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    bm2.to_mesh(obj.data)
    bm2.free()
    sol = obj.modifiers.new("Kalınlık", "SOLIDIFY")
    sol.thickness = 0.003
    return smooth(obj, 60)


def extrude(name, outline, depth, loc=(0, 0, 0), bevel=0.003):
    bm = bmesh.new()
    verts = [bm.verts.new((x, y, 0)) for x, y in outline]
    face = bm.faces.new(verts)
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    moved = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=moved, vec=(0, 0, depth))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    return _bevel(obj, bevel)


# ── materials ────────────────────────────────────────────────────────────────

def _principled(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    return mat, nt, bsdf


def _set(bsdf, key, value):
    if key in bsdf.inputs:
        bsdf.inputs[key].default_value = value


def wood(name, color=(0.36, 0.2, 0.1), grain=1.0, along="x"):
    """Long-fibre grain along the object's x axis (or y, z, or along a UV map's u when `along` names one), darker growth lines, a light varnish."""
    mat, nt, bsdf = _principled(name)
    if along in ("x", "y", "z"):
        tc, coord = nt.nodes.new("ShaderNodeTexCoord"), "Object"
    else:
        tc, coord = nt.nodes.new("ShaderNodeUVMap"), "UV"
        tc.uv_map = along
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = [(1.5 if axis == along or (axis == "x" and coord == "UV") else 40.0) * grain for axis in "xyz"]   # stretched along the fibres
    fib = nt.nodes.new("ShaderNodeTexNoise")
    fib.inputs["Scale"].default_value = 2.0
    fib.inputs["Detail"].default_value = 8.0
    fib.inputs["Roughness"].default_value = 0.65
    rings = nt.nodes.new("ShaderNodeTexWave")
    rings.wave_type = "BANDS"
    rings.bands_direction = "Y"
    rings.inputs["Scale"].default_value = 0.6
    rings.inputs["Distortion"].default_value = 4.0
    rings.inputs["Detail"].default_value = 2.0
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    c = Vector(color)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*(c * 0.5), 1)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (*(c * 1.15), 1)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    L = nt.links
    L.new(tc.outputs[coord], mp.inputs["Vector"])
    L.new(mp.outputs["Vector"], fib.inputs["Vector"])
    L.new(mp.outputs["Vector"], rings.inputs["Vector"])
    L.new(fib.outputs["Fac"], mix.inputs[0])
    L.new(rings.outputs["Fac"], mix.inputs[1])
    L.new(fib.outputs["Fac"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    L.new(mix.outputs[0], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.42)
    _set(bsdf, "Coat Weight", 0.3)
    _set(bsdf, "Coat Roughness", 0.15)
    return mat


def metal(name, color=(0.8, 0.8, 0.82), rough=0.25):
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (*color, 1))
    _set(bsdf, "Metallic", 1.0)
    _set(bsdf, "Roughness", rough)
    _set(bsdf, "Anisotropic", 0.4)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 300.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.02
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def plastic(name, color=(0.1, 0.1, 0.1), rough=0.4):
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (*color, 1))
    _set(bsdf, "Roughness", rough)
    return mat


def paint(name, color=(0.6, 0.02, 0.02), rough=0.25, coat=0.6):
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (*color, 1))
    _set(bsdf, "Metallic", 0.3)
    _set(bsdf, "Roughness", rough)
    _set(bsdf, "Coat Weight", coat)
    _set(bsdf, "Coat Roughness", 0.03)
    return mat


def glass(name, tint=(1, 1, 1), rough=0.0):
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (*tint, 1))
    _set(bsdf, "Roughness", rough)
    _set(bsdf, "Transmission Weight", 1.0)
    _set(bsdf, "IOR", 1.5)
    return mat


def fabric(name, color=(0.3, 0.32, 0.35)):
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (*color, 1))
    _set(bsdf, "Roughness", 0.9)
    _set(bsdf, "Sheen Weight", 0.6)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 600.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def rubber(name, color=(0.02, 0.02, 0.02)):
    return plastic(name, color, 0.8)


def stone(name, color=(0.5, 0.5, 0.48)):
    mat, nt, bsdf = _principled(name)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 12.0
    noise.inputs["Detail"].default_value = 10.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    c = Vector(color)
    ramp.color_ramp.elements[0].color = (*(c * 0.7), 1)
    ramp.color_ramp.elements[1].color = (*(c * 1.15), 1)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.2
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, "Roughness", 0.7)
    return mat


def emission(name, color=(1, 0.9, 0.7), strength=8.0):
    mat, nt, bsdf = _principled(name)
    _set(bsdf, "Base Color", (*color, 1))
    _set(bsdf, "Emission Color", (*color, 1))
    _set(bsdf, "Emission Strength", strength)
    return mat


def assign(obj, mat):
    if obj.data is not None and hasattr(obj.data, "materials"):
        obj.data.materials.clear()
        obj.data.materials.append(mat)
    for child in obj.children:
        assign(child, mat)
    return obj


# ── placement ────────────────────────────────────────────────────────────────

def _bounds(obj):
    bpy.context.view_layer.update()
    objs = [obj] + [c for c in obj.children_recursive if c.type in ("MESH", "CURVE")] if obj.type == "EMPTY" else [obj]
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type in ("MESH", "CURVE", "FONT") for c in o.bound_box]
    if not pts:
        return obj.location.copy(), obj.location.copy()
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def bottom(obj):
    return _bounds(obj)[0].z


def top(obj):
    return _bounds(obj)[1].z


def size(obj):
    lo, hi = _bounds(obj)
    return hi - lo


def on_floor(obj):
    obj.location.z -= bottom(obj)
    bpy.context.view_layer.update()
    return obj


def place_on(obj, base, x=None, y=None):
    if x is not None:
        obj.location.x = x
    if y is not None:
        obj.location.y = y
    obj.location.z += top(base) - bottom(obj)
    bpy.context.view_layer.update()
    return obj


def touch(obj, other, axis="z"):
    i = "xyz".index(axis)
    lo, hi = _bounds(obj)
    olo, ohi = _bounds(other)
    if lo[i] >= ohi[i]:
        obj.location[i] -= lo[i] - ohi[i]
    elif hi[i] <= olo[i]:
        obj.location[i] += olo[i] - hi[i]
    bpy.context.view_layer.update()
    return obj


def smooth(obj, angle=35):
    if obj.type != "MESH":
        return obj
    for p in obj.data.polygons:
        p.use_smooth = True
    try:
        obj.data.set_sharp_from_angle(angle=math.radians(angle))     # 4.1+
    except Exception:
        try:
            obj.data.use_auto_smooth = True
            obj.data.auto_smooth_angle = math.radians(angle)
        except Exception as _exc:
            print(f"[yutulan hata] _blender_kit.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
    return obj


def join(objs, name):
    objs = [o for o in objs if o.type == "MESH"]
    if not objs:
        return None
    ctx = bpy.context
    for o in ctx.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    ctx.view_layer.objects.active = objs[0]
    with ctx.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def group(name, objs):
    root = _link(bpy.data.objects.new(name, None))
    for o in objs:
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
    return root


# ── studio ───────────────────────────────────────────────────────────────────

def _meshes():
    return [o for o in bpy.context.scene.objects if o.type in ("MESH", "CURVE", "FONT") and not (o.get("friday_floor") or o.get("aether_floor"))]


def frame_camera(objs=None, yaw=-35.0, pitch=18.0, lens=60.0, margin=1.08, tight=False):
    scene = bpy.context.scene
    objs = objs or _meshes()
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    if not pts:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    cam = scene.camera
    if cam is None:
        cam = _link(bpy.data.objects.new("Kamera", bpy.data.cameras.new("Kamera")))
        scene.camera = cam
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL"
    aspect = scene.render.resolution_x / max(scene.render.resolution_y, 1)
    tx = math.tan(cam.data.angle_x / 2)
    ty = tx / aspect
    y, p = math.radians(yaw), math.radians(pitch)
    v = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
    fwd = -v
    right = fwd.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(fwd)
    aim = (lo + hi) / 2
    corners = pts if tight else [Vector((a, b, c)) for a in (lo.x, hi.x) for b in (lo.y, hi.y) for c in (lo.z, hi.z)]     # tight: what is there, not the box about it
    xs = [(c - aim).dot(right) for c in corners]
    ys = [(c - aim).dot(up) for c in corners]
    aim = aim + right * (max(xs) + min(xs)) / 2 + up * (max(ys) + min(ys)) / 2
    dist = max(max((c - aim).dot(v) + abs((c - aim).dot(right)) / tx, (c - aim).dot(v) + abs((c - aim).dot(up)) / ty)
               for c in corners) * margin
    cam.location = aim + v * dist
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start, cam.data.clip_end = dist * 0.005, dist * 100
    return cam


def studio(target=None, floor=True, samples=128):
    scene = bpy.context.scene
    objs = [target] if target is not None else _meshes()
    lo = Vector((min(bottom(o) for o in objs), 0, 0)) if objs else Vector((0, 0, 0))
    s = max((size(o).length for o in objs), default=1.0)
    if floor:
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=s * 20)
        fl = _mesh_obj("Zemin", bm)
        fl["friday_floor"] = True
        fl.location.z = min(lo.z, 0.0)
        fl.data.materials.append(plastic("Zemin", (0.16, 0.155, 0.15), 0.55))
    for name, loc, power, sz in (("Ana ışık", (-1.6, -1.4, 1.9), 110, 1.4), ("Dolgu", (1.9, -1.0, 0.9), 30, 2.0),
                                  ("Kontur", (0.5, 2.0, 1.7), 80, 1.0)):
        light = bpy.data.lights.new(name, "AREA")
        light.energy = power * s * s
        light.size = s * sz
        ob = _link(bpy.data.objects.new(name, light))
        ob.location = Vector(loc) * s
        ob.rotation_euler = (Vector((0, 0, s * 0.3)) - ob.location).to_track_quat("-Z", "Y").to_euler()
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.05, 0.05, 0.055, 1)
        bg.inputs["Strength"].default_value = 0.6
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    import _cycles
    scene.cycles.use_denoising = getattr(_cycles, "with_openimagedenoise", True)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception as _exc:
        print(f"[yutulan hata] _blender_kit.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
    frame_camera(objs)
    return scene.camera


# ── one scene that goes on: a change is put into it, a new one is not opened ──
def _node_sig(tree):
    out = []
    for n in sorted(tree.nodes, key=lambda n: n.name) if tree else ():
        vals = []
        for s in n.inputs:
            v = getattr(s, "default_value", None)
            if v is not None and not isinstance(v, bpy.types.ID):
                try:
                    vals.append([round(float(x), 4) for x in v])
                except TypeError:
                    vals.append(round(float(v), 4) if isinstance(v, (int, float)) else str(v))
                except ValueError:
                    vals.append(str(v))
        ramp = [(round(e.position, 4), [round(c, 4) for c in e.color]) for e in n.color_ramp.elements] if getattr(n, "color_ramp", None) else []
        out.append((n.bl_idname, vals, ramp))
    return out


def _digest(value):
    import hashlib
    return hashlib.sha1(repr(value).encode("utf8")).hexdigest()[:20]


def _plain_name(idb):
    return idb.get("friday_name") or idb.name


def _material_sig(m):
    return _digest((_node_sig(m.node_tree), [round(c, 4) for c in m.diffuse_color]))


def _object_sig(o):
    """What an object is, whatever it is called: its place, its shape, its materials, its modifiers."""
    import hashlib
    r = lambda mat: [round(v, 3) + 0.0 for row in mat for v in row]                # noqa: E731
    d = o.data
    data = None
    if o.type == "MESH":
        flat = [0.0] * (len(d.vertices) * 3)
        d.vertices.foreach_get("co", flat)
        data = (len(d.polygons), hashlib.sha1(repr([round(v, 3) + 0.0 for v in flat]).encode("ascii")).hexdigest())
    elif o.type == "LIGHT":
        data = (d.type, round(d.energy, 2), [round(c, 3) for c in d.color], round(getattr(d, "size", 0.0), 3))
    elif o.type == "CAMERA":
        data = (d.type, round(d.lens, 2), round(d.shift_x, 4), round(d.shift_y, 4), round(d.ortho_scale, 3))
    elif o.type in ("CURVE", "FONT"):
        data = (getattr(d, "body", ""), round(d.bevel_depth, 4), round(d.extrude, 4), [[round(v, 3) for v in p.co] for s in getattr(d, "splines", ()) for p in list(s.points) + list(s.bezier_points)])
    mods = []
    for m in o.modifiers:
        for p in m.bl_rna.properties:
            if p.type in ("FLOAT", "INT", "BOOLEAN", "ENUM") and not p.is_readonly and p.identifier not in ("show_expanded", "is_active", "show_viewport", "execution_time"):
                v = getattr(m, p.identifier)
                mods.append((m.type, p.identifier, round(v, 4) if isinstance(v, float) else str(v)))
    return _digest((o.type, r(o.matrix_basis), _plain_name(o.parent) if o.parent else "", r(o.matrix_parent_inverse) if o.parent else "", data,
                    [_plain_name(s.material) if s.material else "" for s in o.material_slots], mods, o.hide_render))


def stamp():
    """Marks what FRIDAY built and how it looked: later one sees what the user changed by hand, moved or deleted."""
    import json as _json
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    for m in {s.material for o in scene.objects for s in o.material_slots if s.material}:
        m["friday_name"], m["friday_sig"] = m.name, _material_sig(m)
    for o in scene.objects:
        o["friday_name"] = o.name
    sigs = []
    for o in scene.objects:
        o["friday_sig"] = _object_sig(o)
        sigs.append(o["friday_sig"])
    if scene.world:
        scene.world["friday_name"], scene.world["friday_sig"] = scene.world.name, _digest(_node_sig(scene.world.node_tree))
    scene["friday_built"] = _json.dumps(sigs)


def _load_scene(path):
    """(the scene in that file, what came with it)."""
    kinds = ("objects", "meshes", "materials", "worlds", "lights", "cameras", "curves", "node_groups", "images", "collections", "textures")
    before = {k: set(getattr(bpy.data, k)) for k in kinds}
    with bpy.data.libraries.load(_own_path(path), link=False) as (src, dst):
        dst.scenes = src.scenes[:1]
    return dst.scenes[0], [(k, x) for k in kinds for x in getattr(bpy.data, k) if x not in before[k]]


def _drop(scene, came):
    keep = {k: {x for kk, x in came if kk == k} for k, _x in came}
    bpy.data.scenes.remove(scene)
    for k in ("objects", "collections", "meshes", "curves", "lights", "cameras", "worlds", "materials", "node_groups", "textures", "images"):
        store = getattr(bpy.data, k)
        for x in keep.get(k, ()):
            try:
                if x.users == 0:
                    store.remove(x)
            except ReferenceError:                                # it went with something removed before it
                continue


def merge_scene(path, base=None, picture=False, save=False):
    """The building in `path` put into the open scene: what changed is replaced where it stands, what did not is not touched. What the user added stays;
    what they moved, painted or deleted by hand stays so unless this very part is what changed now. `base`: how the open scene was built, for one
    from before FRIDAY kept marks. `picture`: the view was what was asked for, so the camera and the light follow too. → what was done."""
    import json as _json
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    if base and not scene.get("friday_built"):
        old, came = _load_scene(base)
        mine = {o.name: o for o in scene.objects}
        for o in old.objects:
            here = mine.get(o.get("friday_name", ""))
            if here is not None:
                here["friday_name"], here["friday_sig"] = o["friday_name"], o["friday_sig"]
        for m in {s.material for o in old.objects for s in o.material_slots if s.material}:
            here = bpy.data.materials.get(m.get("friday_name", ""))
            if here is not None and here is not m:
                here["friday_name"], here["friday_sig"] = m["friday_name"], m["friday_sig"]
        if scene.world and old.world:
            scene.world["friday_name"], scene.world["friday_sig"] = old.world.get("friday_name", ""), old.world.get("friday_sig", "")
        scene["friday_built"] = old["friday_built"]
        _drop(old, came)
    if not scene.get("friday_built"):
        raise ValueError("FRIDAY_NO_MARKS: bu sahnede FRIDAY'ın işaretleri yok")
    new, came = _load_scene(path)
    done = {"kept": 0, "replaced": [], "added": [], "removed": [], "by_hand": [], "left_deleted": 0}
    fresh = list(new.objects)
    taken = {o.name for o in scene.objects}
    # materials first: the same one is used on, a changed one takes its place
    for m in {s.material for o in fresh for s in o.material_slots if s.material}:
        here = bpy.data.materials.get(m.get("friday_name", ""))
        if here is None or here is m:
            continue
        if here.get("friday_sig") == m.get("friday_sig"):
            m.user_remap(here)
        else:
            name = here.name
            here.user_remap(m)
            here.name = name + " eski"
            m.name = name
    mine = [o for o in scene.objects if o.get("friday_sig") and not (o.name != o["friday_name"] and scene.objects.get(o["friday_name"]) is not None)]    # a copy the user made is theirs
    by_sig, by_name = {}, {}
    for o in mine:
        by_sig.setdefault(o["friday_sig"], []).append(o)
    gone = list(_json.loads(scene["friday_built"]))
    for o in mine:
        if o["friday_sig"] in gone:
            gone.remove(o["friday_sig"])
    pairs, rest = [], []
    for o in sorted(fresh, key=lambda o: o.get("friday_name", "")):
        same = by_sig.get(o.get("friday_sig"))
        if same:
            here = next((h for h in same if h["friday_name"] == o["friday_name"]), same[0])
            same.remove(here)
            pairs.append((o, here, True))
        elif o.get("friday_sig") in gone:
            gone.remove(o["friday_sig"])
            done["left_deleted"] += 1                              # they threw it out; it does not come back by itself
        else:
            rest.append(o)
    used = {h for _o, h, _k in pairs}
    by_name = {h["friday_name"]: h for h in mine if h not in used}
    for o in rest:
        here = by_name.pop(o.get("friday_name", ""), None)
        if here is not None and (o.type in ("CAMERA", "LIGHT") and not picture or o.get("friday_block")) and _object_sig(here) != here["friday_sig"]:
            pairs.append((o, here, True))                          # the view they set up themselves, the block they moved themselves
        else:
            pairs.append((o, here, False))
    active = bpy.context.view_layer.objects.active
    active = active.name if active else None
    chosen = {o.name for o in bpy.context.view_layer.objects if o.select_get()}
    old_ones = []
    for o, here, keep in pairs:
        if keep:
            for key in [k for k in here.keys() if k.startswith("friday_") and k not in ("friday_name", "friday_sig")]:
                if key not in o:
                    del here[key]
            for key in [k for k in o.keys() if k.startswith("friday_") and k != "friday_sig"]:
                here[key] = o[key]
            o.user_remap(here)
            done["kept"] += 1
            continue
        name = o.get("friday_name") or o.name
        if here is not None:
            if _object_sig(here) != here["friday_sig"]:
                done["by_hand"].append(name)
            here.name = "FRIDAY eski"
            here.user_remap(o)
            old_ones.append(here)
            done["replaced"].append(name)
        else:
            done["added"].append(name)
        if o.name not in scene.collection.objects and not any(c is not new.collection and c in list(scene.collection.children_recursive) for c in o.users_collection):
            scene.collection.objects.link(o)
        if name not in taken or here is not None:
            o.name = name
    for h in by_name.values():
        done["removed"].append(h["friday_name"])
        old_ones.append(h)
    for h in old_ones:                                              # what the user hung on a part that goes keeps its place
        for child in list(h.children):
            place = child.matrix_world.copy()
            child.parent = None
            child.matrix_world = place
        bpy.data.objects.remove(h, do_unlink=True)
    if new.world is not None and (picture or scene.world is None or
                                  scene.world.get("friday_sig") != new.world.get("friday_sig") and _digest(_node_sig(scene.world.node_tree)) == scene.world.get("friday_sig")):
        scene.world = new.world
    if picture or scene.camera is None:
        if new.camera is not None:
            scene.camera = next((h if k else o for o, h, k in pairs if o == new.camera), new.camera)
    if picture:
        for key in ("exposure",):
            setattr(scene.view_settings, key, getattr(new.view_settings, key))
        scene.render.resolution_x, scene.render.resolution_y = new.render.resolution_x, new.render.resolution_y
    scene["friday_built"] = new["friday_built"]
    _drop(new, came)
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name in chosen)
    if active and active in bpy.context.view_layer.objects:
        bpy.context.view_layer.objects.active = bpy.context.view_layer.objects[active]
    bpy.context.view_layer.update()
    print("FRIDAY_MERGE=" + _json.dumps({k: (v if isinstance(v, int) else len(v)) for k, v in done.items()}))
    if save:
        save_here()
    return done


def _own_path(path):
    """A path in FRIDAY's own Blender folder (plugins/_blender_guard.py knows them); anything else is refused."""
    import sys
    return str(sys.modules["_blender_guard"].safe_path(str(path)))


def open_scene(path):
    """One of FRIDAY's projects opened in this window; scripts inside the file do not run."""
    bpy.ops.wm.open_mainfile(filepath=_own_path(path), load_ui=False, use_scripts=False)


def save_here():
    """The open file saved where it is."""
    if bpy.data.filepath:
        bpy.ops.wm.save_mainfile()
