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
BANNED_ATTRS = {"save_as_mainfile", "save_mainfile", "open_mainfile", "read_homefile",
                "read_factory_settings", "python_file_run", "execfile", "run_script", "as_module",
                "driver_namespace", "handlers", "addon_install", "addon_enable", "addon_remove",
                "script", "preferences", "link", "append", "lib_relocate", "quit_blender",
                "url_open", "system", "popen", "subprocess"}


class UnsafeScript(ValueError):
    pass


def check(code: str, *, filename: str = "friday_script.py") -> None:
    """Raise UnsafeScript (with a Turkish reason) when the script reaches outside modelling."""
    try:
        tree = ast.parse(code or "", filename=filename)
    except SyntaxError as exc:
        raise UnsafeScript(f"betik okunamadı: {exc.msg} (satır {exc.lineno})") from None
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
