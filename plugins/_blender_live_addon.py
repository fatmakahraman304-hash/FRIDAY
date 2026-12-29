"""FRIDAY live link — runs INSIDE the user's open Blender.

FRIDAY copies this file into Blender's scripts/startup folder, so every Blender
the user opens listens on 127.0.0.1 for FRIDAY (with a token only FRIDAY knows).
FRIDAY can then read what the user has selected and change the open scene in
place: "şunu kırmızı yap" means the selected object, the result appears in the
window at once, and Ctrl+Z (or "geri al") undoes it like any other edit.

Everything runs on Blender's main thread from a timer; one request at a time.
Requests and replies are one JSON object per connection:
    {"token": ..., "op": "state"}                 -> scene, selection, file
    {"token": ..., "op": "exec", "code": "..."}   -> runs code with FRIDAY's toolkit; error = traceback
    {"token": ..., "op": "undo"} / {"op": "redo"}
    {"token": ..., "op": "issues"}                -> floating / disconnected parts
    {"token": ..., "op": "show", "path": "...", "seconds": 24}   -> opens one of FRIDAY's scenes and puts it together before the user's eyes:
                                                    ground, walls, roof, windows, furniture, garden. After a change only what is new or different.
    {"token": ..., "op": "progress"}              -> how far that is
"""
from __future__ import annotations

import json
import socket
import time
import traceback
from pathlib import Path

import bpy

# filled in by FRIDAY when it installs the file
FRIDAY_DIR = r"__FRIDAY_DIR__"
FRIDAY_WORK = r"__FRIDAY_WORK__"                  # FRIDAY's Blender folder: the only place scripts may write
PORT = 47863

_server = None


def _token():
    try:
        return (Path(FRIDAY_DIR) / "memory" / "blender_live.token").read_text(encoding="utf8").strip()
    except OSError:
        return ""


def _kit_env():
    _guard_reason("")                                   # registers _blender_guard for the kit
    env = {"__name__": "friday_kit", "bpy": bpy}
    import sys
    import types
    for lay, modname in ((Path(FRIDAY_DIR) / "plugins" / "_arch_layout.py", "_arch_layout"),
                         (Path(FRIDAY_DIR) / "plugins" / "_arch_parts.py", "_arch_parts"),
                         (Path(FRIDAY_DIR) / "plugins" / "_arch_campus.py", "_arch_campus"),
                         (Path(FRIDAY_DIR) / "core" / "arch_interior.py", "_arch_interior")):
        if lay.is_file():                               # building geometry and interiors, as their own modules
            mod = types.ModuleType(modname)
            mod.__file__ = str(lay)
            sys.modules[modname] = mod
            exec(compile(lay.read_text(encoding="utf8"), str(lay), "exec"), mod.__dict__)
    for name in ("_blender_kit.py", "_blender_arch.py", "_blender_modern.py", "_blender_campus.py"):
        f = Path(FRIDAY_DIR) / "plugins" / name
        if f.is_file():
            exec(compile(f.read_text(encoding="utf8"), str(f), "exec"), env)
    env["__name__"] = "__main__"
    return env


def _state():
    ctx = bpy.context
    scene = ctx.scene
    sel = [o.name for o in ctx.view_layer.objects if o.select_get()] if ctx.view_layer else []
    active = ctx.view_layer.objects.active.name if ctx.view_layer and ctx.view_layer.objects.active else None
    objs = []
    for o in list(scene.objects)[:300]:
        objs.append({"name": o.name, "type": o.type, "location": [round(v, 3) for v in o.location],
                     "dimensions": [round(v, 3) for v in o.dimensions], "parent": o.parent.name if o.parent else None,
                     "materials": [s.name for s in o.material_slots][:4]})
    return {"version": bpy.app.version_string, "file": bpy.data.filepath, "selected": sel, "active": active,
            "count": len(scene.objects), "objects": objs, "camera": scene.camera.name if scene.camera else None,
            "frame": scene.frame_current, "dirty": _unsaved()}


def _snapshot():
    """What every object looks like now — to tell afterwards exactly what FRIDAY changed."""
    snap = {}
    for o in bpy.context.scene.objects:
        mw = o.matrix_world
        snap[o.name] = (tuple(round(v, 4) for row in mw for v in row), tuple(round(v, 4) for v in o.dimensions),
                        tuple(s.material.name if s.material else "" for s in o.material_slots),
                        len(o.data.vertices) if o.type == "MESH" and o.data else 0, o.hide_viewport)
    return snap


_kept = [None]                                              # how the open file looked when it was opened or saved from here


def _look_of_it():
    """The whole scene, down to where the points of a mesh and the colours of a material are."""
    import hashlib
    from array import array
    bpy.context.view_layer.update()                        # right after a file is opened nothing has its place yet
    h = hashlib.sha256(repr((bpy.data.filepath, sorted(_snapshot().items()))).encode("utf8"))
    for me in sorted({o.data for o in bpy.context.scene.objects if o.type == "MESH" and o.data and o.mode == "OBJECT"}, key=lambda m: m.name):
        at = array("f", bytes(12 * len(me.vertices)))
        me.vertices.foreach_get("co", at)
        h.update(at.tobytes())
    for m in sorted({s.material for o in bpy.context.scene.objects for s in o.material_slots if s.material}, key=lambda m: m.name):
        for n in (m.node_tree.nodes if m.node_tree else ()):
            h.update(repr((m.name, n.name, [tuple(i.default_value) if hasattr(i.default_value, "__len__") and not isinstance(i.default_value, str) else i.default_value
                                            for i in n.inputs if hasattr(i, "default_value") and i.type in ("RGBA", "VALUE", "VECTOR")])).encode("utf8"))
    return h.hexdigest()


_fresh = [False]


def _file_done(*_a):
    """The window and its file are the same now. Only noted here: inside Blender's own opening and saving nothing is worked out."""
    _fresh[0], _kept[0] = True, None


_file_done._bpy_persistent = None                          # what bpy.app.handlers.persistent does: it stays when another file is opened


def _listen_to_files():
    for hooks in (bpy.app.handlers.save_post, bpy.app.handlers.load_post):
        if _file_done not in hooks:
            hooks.append(_file_done)


def _keep_look():
    """After FRIDAY's own step: when it saved or opened a file, this is how that file looks."""
    if not _fresh[0]:
        return
    _fresh[0] = False
    try:
        _kept[0] = _look_of_it()
    except Exception as _exc:                              # then Blender's own sign decides
        print(f"[yutulan hata] _blender_live_addon.py: {type(_exc).__name__}: {_exc}")


def _unsaved():
    """Is there work in this window that is in no file? Blender's own sign also comes on when FRIDAY only looked at or showed something."""
    return bool(bpy.data.is_dirty) and (any(o.mode != "OBJECT" for o in bpy.context.scene.objects) or _kept[0] is None or _kept[0] != _look_of_it())


def _diff(before, after):
    added = [n for n in after if n not in before]
    removed = [n for n in before if n not in after]
    changed = [n for n in after if n in before and after[n] != before[n]]
    return {"added": added[:60], "removed": removed[:60], "changed": changed[:60]}


def _issues():
    from mathutils import Vector
    ctx = bpy.context
    ctx.view_layer.update()
    boxes = []
    terrain = []
    for o in ctx.scene.objects:
        if o.type not in ("MESH", "CURVE", "FONT") or o.hide_render:
            continue
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        if o.get("friday_floor") or o.get("aether_floor"):
            terrain.append(hi.z)                        # parts standing on the ground are supported
            continue
        boxes.append((o.name, lo, hi))
    if len(boxes) < 2:
        return []
    span = max(max(b[2][i] for b in boxes) - min(b[1][i] for b in boxes) for i in range(3))
    tol = max(span * 0.004, 0.002)
    out = []
    for i, a in enumerate(boxes):
        if any(a[1].z <= t + tol for t in terrain):
            continue
        if not any(j != i and all(a[1][k] - tol <= b[2][k] and b[1][k] - tol <= a[2][k] for k in range(3))
                   for j, b in enumerate(boxes)):
            out.append(f"'{a[0]}' hiçbir parçaya değmiyor (havada / kopuk).")
    return out[:30]


# ── putting it together before the user's eyes ──────────────────────────────
# What a part is, by its name: (order, what is said about it). The first that fits; whatever has no word here comes with the furniture,
# and the furniture comes while its storey is still open above: under a finished roof nobody would see it.
_KINDS = (
    (r"arazi|zemin$|çim|toprak|site|ground", 0, "Arazi"),
    (r"temel|su basman|döşeme(?!.*kapla)|bodrum", 1, "Döşemeler"),
    (r"dış duvar|perde|kolon|kiriş", 2, "Dış duvarlar"),
    (r"iç duvar|galeri|asansör", 3, "İç duvarlar"),
    (r"merdiven \d|merdiven$|rampa", 4, "Merdiven"),
    (r"çatı|parapet|saçak|kalkan|alın duvarı|mahya|baca", 6, "Çatı"),
    (r"pencere|vitrin|cam|giydirme|panjur|jaluzi|güneş kırıcı|cephe", 7, "Pencereler"),
    (r"kapı", 8, "Kapılar"),
    (r"korkuluk|korkuluğu|küpeşte|balkon|teras|pergola|sundurma", 9, "Balkon ve korkuluklar"),
    (r"tavan|armatür|avize|sarkıt|spot", 6.5, "Tavan ve aydınlatma"),
    (r"kaplama|seramiğ|süpürgelik", 4.5, "Kaplamalar"),
    (r"ağaç|çit|bahçe|çalı|çiçek|havuz|şezlong|yol|taşma|peyzaj|araba|otopark|saksı", 12, "Bahçe ve havuz"),
)
_REST = (5, "Eşyalar")
_show = {}


def order_of(name, low=0.0):
    """(order, storey, words) of one part. A storey goes up with its floor, walls, stairs, furniture and ceiling; then the roof, the windows and the garden."""
    import re
    said = name.replace("İ", "i").replace("I", "ı").lower()
    rank, words = next(((r, w) for rx, r, w in _KINDS if re.search(rx, said)), _REST)
    storey = int(max(0.0, low + 0.6) // 2.6)
    if rank == 6.5:                                        # it hangs at the top of its storey
        storey = int(max(0.0, low - 1.0) // 2.8)
    if 1 <= rank <= 5 or rank == 6.5:
        return (1, storey, rank), f"{words} ({storey}. kat)" if storey else f"{words} (zemin kat)"
    return (rank, storey if rank != 6 else 0, 0), words


def _stages(objects):
    """[(words, [names])] in the order of building; a window comes with its frame and its glass."""
    from mathutils import Vector
    groups = {}
    for o in objects:
        top = o
        while top.parent is not None:
            top = top.parent
        groups.setdefault(top.name, []).append(o)
    rows = []
    for name, parts in groups.items():
        corners = [o.matrix_world @ Vector(c) for o in parts if o.type in ("MESH", "CURVE", "FONT") for c in o.bound_box] or [parts[0].matrix_world.translation]
        low = min(c.z for c in corners)
        key, words = order_of(name, low)
        rows.append((key, round(sum(c.x for c in corners) / len(corners), 2), name, words, [o.name for o in parts]))
    rows.sort(key=lambda r: r[:3])
    # a wall is worth a longer look than the twelfth chair
    return [(r[3], r[4], 4.0 if r[0][0] == 6 or r[0][0] <= 1 and r[0][2] <= 4 else 1.4 if r[0][0] in (7, 9, 12) else 0.6) for r in rows]


def _hide(name, off):
    o = bpy.context.scene.objects.get(name)
    if o is None:
        return
    for layer in bpy.context.scene.view_layers:
        try:
            o.hide_set(off, view_layer=layer)
        except RuntimeError as _exc:                       # in a collection that is switched off: nobody sees it anyway
            print(f"[yutulan hata] _blender_live_addon.py: {_exc}")


def _paint(objects):
    """The plain view shows each part in the colour of its own material instead of all grey; a colour somebody chose stays."""
    for m in {slot.material for o in objects for slot in o.material_slots if slot.material}:
        if m.node_tree is None or any(abs(c - 0.8) > 0.01 for c in m.diffuse_color[:3]):
            continue
        node = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node is None:
            continue
        given = node.inputs.get("Base Color")
        colour, seen = tuple(given.default_value)[:3], 0
        while given is not None and given.is_linked and seen < 6:      # through the pattern nodes to the colours they are made of
            seen += 1
            src = given.links[0].from_node
            ramp = getattr(src, "color_ramp", None)
            if ramp is not None:
                n = len(ramp.elements)
                colour = tuple(sum(e.color[i] for e in ramp.elements) / n for i in range(3))
                break
            if src.type == "TEX_IMAGE" and src.image is not None and src.image.size[0]:
                px = src.image.pixels
                count = len(px) // 4
                at = range(0, count, max(1, count // 64))
                colour = tuple(sum(px[k * 4 + i] for k in at) / len(at) for i in range(3))
                break
            mine = [i for i in src.inputs if i.type == "RGBA"]
            if not mine:
                break
            given = next((i for i in mine if i.is_linked), mine[0])
            if not given.is_linked:
                colour = tuple(sum(i.default_value[c] for i in mine) / len(mine) for c in range(3))
        clear = node.inputs.get("Transmission Weight") or node.inputs.get("Transmission")
        glass = clear is not None and not clear.is_linked and clear.default_value > 0.5
        m.diffuse_color = (0.45, 0.65, 0.8, 0.35) if glass else (*colour, 1.0)


def _views():
    wm = bpy.context.window_manager
    return [(a, a.spaces.active) for w in (wm.windows if wm else []) for a in w.screen.areas if a.type == "VIEW_3D"]


def _finish_show():
    """Everything stands at once: something else is asked for, or it is done."""
    if not _show.get("stages"):
        return
    for _words, names, _weight in _show["stages"][_show["i"]:]:
        for n in names:
            _hide(n, False)
    _show.update(i=len(_show["stages"]), stages=[], words="", done=True)
    for w in (bpy.context.window_manager.windows if bpy.context.window_manager else []):
        w.workspace.status_text_set(None)
    for _area, space in _views():
        space.shading.type = "MATERIAL"


def begin_show(names, seconds, whole):
    """The named parts vanish and come back one after another."""
    import math

    from mathutils import Euler, Vector
    _finish_show()
    scene = bpy.context.scene
    objects = [o for o in scene.objects if o.name in names and o.type not in ("CAMERA", "LIGHT", "LIGHT_PROBE", "SPEAKER") and not o.hide_viewport]
    stages = _stages(objects)
    if not stages:
        return 0
    for o in objects:
        _hide(o.name, True)
    try:
        _paint(objects)
    except Exception:                                      # grey is no reason not to show it
        print(f"[yutulan hata] _blender_live_addon.py: {traceback.format_exc()}")
    solid = [o for o in objects if o.type == "MESH" and not (o.get("friday_floor") or o.get("aether_floor")) and order_of(o.name)[0][0] not in (0, 12)] or objects
    corners = [o.matrix_world @ Vector(c) for o in solid for c in o.bound_box]
    low = Vector(min(c[i] for c in corners) for i in range(3))
    high = Vector(max(c[i] for c in corners) for i in range(3))
    size = max((high - low).length, 0.5)
    _show.clear()
    _show.update(stages=stages, i=0, words=stages[0][0], step=seconds / sum(s[2] for s in stages), done=False, total=len(stages),
                 due=time.monotonic() + 0.4, centre=(low + high) / 2, far=size * (0.95 if whole else 1.6), turn=math.radians(-35), last=None, his=False, tilt=Euler((math.radians(57), 0, 0)))
    for _area, space in _views():
        space.shading.type = "SOLID"                       # quick to draw while it grows; the real materials come at the end
        space.shading.color_type = "MATERIAL"
        space.region_3d.view_perspective = "PERSP"
    _turn_view()
    if not bpy.app.timers.is_registered(show_tick):
        bpy.app.timers.register(show_tick, first_interval=0.4, persistent=True)
    return len(stages)


def _turn_view():
    """The view goes slowly round what is being built; once the user turns it himself it is his."""
    import math

    from mathutils import Euler
    if _show.get("his"):
        return
    for _area, space in _views():
        r = space.region_3d
        if _show["last"] is not None and r.view_rotation.rotation_difference(_show["last"]).angle > 0.02:
            _show["his"] = True
            return
        r.view_location, r.view_distance = _show["centre"], _show["far"]
        r.view_rotation = Euler((_show["tilt"].x, 0, _show["turn"])).to_quaternion()
        _show["last"] = r.view_rotation.copy()
        break
    _show["turn"] += math.radians(70) / max(8, _show["total"])


def show_tick():
    if not _show.get("stages"):
        return None
    try:
        if _show["i"] >= _show["total"]:
            _finish_show()
            return None
        for _n in range(12):                               # a slow computer shows several parts at once: the whole takes as long as it should
            words, names, weight = _show["stages"][_show["i"]]
            for n in names:
                _hide(n, False)
            _show["i"] += 1
            _show["words"] = words
            _turn_view()
            _show["due"] += _show["step"] * weight
            if _show["i"] >= _show["total"] or _show["due"] > time.monotonic():
                break
        for w in (bpy.context.window_manager.windows if bpy.context.window_manager else []):
            w.workspace.status_text_set(f"FRIDAY kuruyor: {words}   {_show['i']}/{_show['total']}")
        for area, _space in _views():
            area.tag_redraw()
        return max(0.03, min(1.2, _show["due"] - time.monotonic()))
    except Exception:                                      # the parts must never stay hidden
        print(f"[yutulan hata] _blender_live_addon.py: {traceback.format_exc()}")
        _finish_show()
        return None


def _own_scene(path) -> str:
    """Only a finished scene in FRIDAY's own Blender folder is opened here."""
    try:
        p = Path(str(path)).resolve()
        home = Path(FRIDAY_WORK).resolve()
    except Exception:
        return ""
    return str(p) if not FRIDAY_WORK.startswith("__") and p.suffix.lower() == ".blend" and home in p.parents and p.is_file() else ""


def show(req):
    path = _own_scene(req.get("path"))
    if not path:
        return {"ok": False, "error": "yalnız FRIDAY'ın kendi sahnesi açılır"}
    open_now = bpy.data.filepath
    if (open_now or len(bpy.context.scene.objects) > 3) and _unsaved():      # work that is not saved, in his own file or by hand in
        #                                                    one of FRIDAY's: it is not thrown away for a show
        return {"ok": False, "error": "KAYDEDILMEMIS"}
    _finish_show()
    before = _snapshot() if _own_scene(open_now) else {}
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    _keep_look()
    after = _snapshot()
    names = [n for n in after if after[n] != before.get(n)]
    whole = len(names) > len(after) * 0.6 or not names
    n = begin_show(set(after if whole else names), float(req.get("seconds") or 24) if whole else min(10.0, 1.0 + 0.4 * len(names)), whole)
    return {"ok": True, "stages": n, "whole": whole, "new": names[:40]}


def _in_window(fn):
    """Run an operator that needs a window (undo) from a timer: borrow the first window and a 3D view."""
    wm = bpy.context.window_manager
    if wm is None or not wm.windows:
        return fn()
    win = wm.windows[0]
    area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), win.screen.areas[0])
    with bpy.context.temp_override(window=win, screen=win.screen, area=area):
        return fn()


def _guard_reason(code: str) -> str:
    """Model-written code is read before it runs (plugins/_blender_guard.py). No guard file: refuse."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_friday_blender_guard",
                                                      str(Path(FRIDAY_DIR) / "plugins" / "_blender_guard.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        import sys
        sys.modules["_blender_guard"] = mod              # the kit's building extras use it too
        if not FRIDAY_WORK.startswith("__"):
            mod.allow(FRIDAY_WORK)
        return mod.reason(code)
    except Exception as exc:
        return f"güvenlik denetimi yüklenemedi: {exc}"


def _copy_target(path) -> str:
    """A scene copy goes only to a new .blend file in the temporary folder."""
    import tempfile
    try:
        p = Path(str(path)).resolve()
        tmp = Path(tempfile.gettempdir()).resolve()
    except Exception:
        return ""
    if p.suffix.lower() != ".blend" or tmp not in p.parents or p.exists():
        return ""
    return str(p)


def handle(req: dict) -> dict:
    if req.get("token") != _token() or not req.get("token"):
        return {"ok": False, "error": "token"}
    op = req.get("op")
    try:
        _listen_to_files()
        if op == "progress":
            return {"ok": True, "i": _show.get("i", 0), "total": _show.get("total", 0), "words": _show.get("words", ""), "done": _show.get("done", True)}
        if op == "show":
            return show(req)
        if op != "state":
            _finish_show()
        if op == "state":
            return {"ok": True, "state": _state()}
        if op == "issues":
            return {"ok": True, "issues": _issues()}
        if op in ("undo", "redo"):
            try:
                _in_window(getattr(bpy.ops.ed, op))
            except Exception as exc:
                return {"ok": False, "error": f"{op}: {exc}"}
            return {"ok": True, "state": _state()}
        if op == "exec":
            env = _kit_env()
            try:
                _in_window(lambda: bpy.ops.ed.undo_push(message="FRIDAY öncesi"))
            except Exception as _exc:
                print(f"[yutulan hata] _blender_live_addon.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
            before = _snapshot()
            why = _guard_reason(req.get("code", ""))
            if why:
                return {"ok": False, "error": "FRIDAY_UNSAFE_SCRIPT: " + why}
            _fresh[0] = False                               # what he saved or opened himself before this step is not this step's
            try:
                import sys
                guard = sys.modules["_blender_guard"]           # registered by _guard_reason
                exec(guard.compile_safe(req.get("code", "")), guard.env_for(env))
                bpy.context.view_layer.update()
                _keep_look()
            except Exception:
                tb = traceback.format_exc()
                lines = req.get("code", "").splitlines()
                import re
                hit = [int(n) for n in re.findall(r'friday_script.py", line (\d+)', tb)]
                if hit and 0 < hit[-1] <= len(lines):
                    tb += f"\nFailing line {hit[-1]}: {lines[hit[-1] - 1].strip()}"
                return {"ok": False, "error": tb}
            try:
                _in_window(lambda: bpy.ops.ed.undo_push(message="FRIDAY: " + (req.get("label") or "değişiklik")[:60]))
            except Exception as _exc:
                print(f"[yutulan hata] _blender_live_addon.py: {type(_exc).__name__}: {_exc}")   # Blender: written to its output (audit L-5)
            diff = _diff(before, _snapshot())
            if req.get("show") and len(diff["added"]) > 2:     # what was just made is put together once more, piece by piece
                try:
                    begin_show(set(n for n in _snapshot() if n not in before), min(12.0, 1.0 + 0.3 * len(diff["added"])), len(diff["added"]) > len(before))
                except Exception as _exc:
                    print(f"[yutulan hata] _blender_live_addon.py: {type(_exc).__name__}: {_exc}")
                    _finish_show()
            return {"ok": True, "state": _state(), "diff": diff}
        if op == "copy":                                  # a copy of the open scene, for renders and checks
            path = _copy_target(req.get("path"))
            if not path:
                return {"ok": False, "error": "kopya yalnız geçici klasörde yeni bir .blend dosyasına yazılır"}
            bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, check_existing=False)
            return {"ok": True, "path": path}
        return {"ok": False, "error": f"unknown op {op}"}
    except Exception:
        return {"ok": False, "error": traceback.format_exc()}


def serve_once() -> float:
    """Handle at most one waiting request; returns the delay until the next poll (a bpy timer)."""
    global _server
    if _server is None:
        try:
            _server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            _server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            _server.bind(("127.0.0.1", PORT))
            _server.listen(4)
            _server.setblocking(False)
        except OSError:
            _server = None                         # another Blender already listens: stay quiet
            return 5.0
    try:
        conn, _addr = _server.accept()
    except (BlockingIOError, OSError):
        return 0.15
    try:
        conn.settimeout(5.0)
        data = b""
        while not data.endswith(b"\n"):
            chunk = conn.recv(65536)
            if not chunk:
                break
            data += chunk
        reply = handle(json.loads(data.decode("utf8") or "{}"))
    except Exception:
        reply = {"ok": False, "error": traceback.format_exc()}
    try:
        conn.sendall((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf8"))
    finally:
        conn.close()
    return 0.02


def register():
    _listen_to_files()
    if not bpy.app.timers.is_registered(serve_once):
        bpy.app.timers.register(serve_once, first_interval=1.0, persistent=True)


def unregister():
    global _server
    for hooks in (bpy.app.handlers.save_post, bpy.app.handlers.load_post):
        if _file_done in hooks:
            hooks.remove(_file_done)
    if bpy.app.timers.is_registered(serve_once):
        bpy.app.timers.unregister(serve_once)
    if _server is not None:
        _server.close()
        _server = None
