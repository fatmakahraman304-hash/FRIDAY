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
"""
from __future__ import annotations

import json
import socket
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
            "frame": scene.frame_current, "dirty": bool(bpy.data.is_dirty)}


def _snapshot():
    """What every object looks like now — to tell afterwards exactly what FRIDAY changed."""
    snap = {}
    for o in bpy.context.scene.objects:
        mw = o.matrix_world
        snap[o.name] = (tuple(round(v, 4) for row in mw for v in row), tuple(round(v, 4) for v in o.dimensions),
                        tuple(s.material.name if s.material else "" for s in o.material_slots),
                        len(o.data.vertices) if o.type == "MESH" and o.data else 0, o.hide_viewport)
    return snap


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
            try:
                import sys
                guard = sys.modules["_blender_guard"]           # registered by _guard_reason
                exec(guard.compile_safe(req.get("code", "")), guard.env_for(env))
                bpy.context.view_layer.update()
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
            return {"ok": True, "state": _state(), "diff": _diff(before, _snapshot())}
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
    if not bpy.app.timers.is_registered(serve_once):
        bpy.app.timers.register(serve_once, first_interval=1.0, persistent=True)


def unregister():
    global _server
    if bpy.app.timers.is_registered(serve_once):
        bpy.app.timers.unregister(serve_once)
    if _server is not None:
        _server.close()
        _server = None
