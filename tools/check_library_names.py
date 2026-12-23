"""Does every name FRIDAY takes from an installed library still exist there?

    python tools/check_library_names.py

A library drops a function in a new version, the call sits inside a try, and the feature is quietly dead: that is how the summaries of
YouTube videos were lost. This looks at every `from library import name` and `library.name` in the shipped code and asks the installed
library itself. Python's own modules are left out (they differ between systems), and so are libraries that are not installed here.
"""
from __future__ import annotations

import ast
import contextlib
import importlib
import io
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
LEFT_OUT = ("tests/", "tools/", "core/trials/")
IN_BLENDER = {"bpy", "bmesh", "mathutils", "gpu", "gpu_extras", "bpy_extras"}
_seen: dict[str, ModuleType | None] = {}


def load(name: str) -> ModuleType | None:
    if name not in _seen:
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                _seen[name] = importlib.import_module(name)
        except BaseException:                    # some end with SystemExit or worse when there is no screen
            _seen[name] = None
    return _seen[name]


def has(owner, name: str) -> bool:
    return hasattr(owner, name) or (hasattr(owner, "__path__") and load(f"{owner.__name__}.{name}") is not None)


def gone(source: str, ours: set[str]) -> list[tuple[int, str]]:
    """[(line, name)] of what the installed libraries do not have."""
    def theirs(module: str) -> bool:
        top = module.split(".")[0]
        return top not in ours and top not in sys.stdlib_module_names and top not in IN_BLENDER
    tree, names, out = ast.parse(source), {}, []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if theirs(a.name) and (module := load(a.name)) is not None:
                    names[a.asname or a.name.split(".")[0]] = module if a.asname else load(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level and theirs(node.module):
            module = load(node.module)
            for a in node.names if module is not None else ():
                if a.name != "*" and not has(module, a.name):
                    out.append((node.lineno, f"{node.module}.{a.name}"))
                elif isinstance(got := getattr(module, a.name, None), (ModuleType, type)):
                    names[a.asname or a.name] = got
    asked = {n.args[1].value for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "hasattr"
             and len(n.args) == 2 and isinstance(n.args[1], ast.Constant)}         # "use it if it is there" is an honest use
    rebound = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)} \
        | {a.arg for a in ast.walk(tree) if isinstance(a, ast.arg)}
    for node in ast.walk(tree):
        chain, base = [], node
        while isinstance(base, ast.Attribute):
            chain.append(base.attr)
            base = base.value
        if not chain or not isinstance(base, ast.Name) or base.id not in names or base.id in rebound:
            continue
        owner, path = names[base.id], base.id
        for part in reversed(chain):
            if not isinstance(owner, (ModuleType, type)):
                break
            path += "." + part
            if not has(owner, part):
                if part not in asked:
                    out.append((node.lineno, path))
                break
            owner = getattr(owner, part, None)
    return sorted(set(out))


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ROOT))
    listed = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout.split()
    ours, bad = {p.split("/")[0].removesuffix(".py") for p in listed}, 0
    for path in listed:
        if not path.startswith(LEFT_OUT) and "_blender" not in path:
            for line, name in gone((ROOT / path).read_text(encoding="utf-8"), ours):
                bad += 1
                print(f"{path}:{line}: {name}")
    print(f"{sum(m is not None for m in _seen.values())} library modules looked at, {bad} names gone; "
          f"not installed here: {', '.join(sorted(n for n, m in _seen.items() if m is None)) or '-'}")
    sys.stdout.flush()
    os._exit(1 if bad else 0)                    # a library left running must not keep this open


if __name__ == "__main__":
    main()
