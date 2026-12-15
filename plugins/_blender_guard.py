"""What a model-written Blender script may do (2026-12 security audit, H-4).

Blender runs Python with the user's full rights, and the scripts FRIDAY sends it are written by
a model whose context can hold text from web pages and documents. So before any such script
runs — in the live session (_blender_live_addon.py), in a background job (_blender_scene.py)
or as a building's "extras" (_blender_arch.py) — it is read, not run, and refused if it reaches
outside modelling: other modules (os, subprocess, socket …), files, code-from-strings, the
interpreter's internals, or the few Blender operations that open, save, install or run things.

This is a guard on model output, not a sandbox: FRIDAY's own kit files are not checked.
Stdlib only, so the Blender side can import it without anything else installed.
"""
from __future__ import annotations

import ast

ALLOWED_MODULES = {"bpy", "bmesh", "mathutils", "math", "random", "colorsys", "itertools",
                   "functools", "collections", "statistics", "string", "re", "json", "time",
                   "dataclasses", "typing", "enum", "decimal", "fractions", "copy", "__future__"}
BANNED_NAMES = {"__import__", "exec", "eval", "compile", "open", "globals", "locals", "vars",
                "breakpoint", "input", "help", "memoryview", "__builtins__", "getattr", "setattr",
                "delattr", "exit", "quit"}
# Blender calls that open, save, install, link or run something outside the scene being built.
# Names that never appear in ordinary modelling are refused wherever they occur (an alias such
# as `w = bpy.ops.wm` does not get round them); common words (link, append …) only on the
# Blender paths where they load or run files, so objects.link() and materials.append() still work.
BANNED_ATTRS = {"save_as_mainfile", "save_mainfile", "open_mainfile", "read_homefile",
                "read_factory_settings", "python_file_run", "execfile", "run_script", "as_module",
                "driver_namespace", "handlers", "addon_install", "addon_enable", "addon_remove",
                "lib_relocate", "quit_blender", "url_open", "popen", "subprocess", "libraries"}
BANNED_PATHS = ("bpy.ops.wm.", "bpy.ops.script.", "bpy.ops.preferences.", "bpy.ops.text.",
                "bpy.ops.file.", "bpy.data.libraries.", "bpy.utils.", "bpy.app.")
ALLOWED_PATHS = ("bpy.app.version", "bpy.app.version_string", "bpy.utils.units",
                 # importing / exporting a model is part of modelling (_blender_brain.py's guide)
                 "bpy.ops.wm.obj_import.", "bpy.ops.wm.obj_export.", "bpy.ops.wm.stl_import.",
                 "bpy.ops.wm.stl_export.", "bpy.ops.wm.ply_import.", "bpy.ops.wm.ply_export.",
                 "bpy.ops.wm.usd_import.", "bpy.ops.wm.usd_export.")


def _dotted(node) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


class UnsafeScript(ValueError):
    pass


def check(code: str, *, filename: str = "friday_script.py") -> None:
    """Raise UnsafeScript (with a Turkish reason) when the script reaches outside modelling."""
    try:
        tree = ast.parse(code or "", filename=filename)
    except SyntaxError as exc:
        raise UnsafeScript(f"betik okunamadı: {exc.msg} (satır {exc.lineno})") from None
    inner = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}   # judge whole chains
    for node in ast.walk(tree):
        line = getattr(node, "lineno", "?")
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_MODULES:
                    raise UnsafeScript(f"satır {line}: '{alias.name}' modülü kullanılamaz")
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_MODULES:
                raise UnsafeScript(f"satır {line}: '{node.module}' modülü kullanılamaz")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            raise UnsafeScript(f"satır {line}: '{node.id}' kullanılamaz")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") or node.attr in BANNED_ATTRS:
                raise UnsafeScript(f"satır {line}: '.{node.attr}' kullanılamaz")
            if (node.attr in ("link", "append", "open_mainfile") and isinstance(node.value, ast.Attribute)
                    and node.value.attr == "wm"):
                raise UnsafeScript(f"satır {line}: '.wm.{node.attr}' kullanılamaz")
            path = _dotted(node) + "."
            if id(node) not in inner and path.startswith(BANNED_PATHS) and not path.startswith(ALLOWED_PATHS):
                raise UnsafeScript(f"satır {line}: '{path[:-1]}' kullanılamaz")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("__") \
                and node.value.endswith("__"):
            raise UnsafeScript(f"satır {line}: '{node.value}' kullanılamaz")


def reason(code: str) -> str:
    """'' when the script may run, otherwise why not."""
    try:
        check(code)
        return ""
    except UnsafeScript as exc:
        return str(exc)
