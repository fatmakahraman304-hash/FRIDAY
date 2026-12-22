"""What a model-written Blender script may do (2026-12 security audit, H-4; tightened 2026-12-22).

Blender runs Python with the user's full rights, and the scripts FRIDAY sends it are written by
a model whose context can hold text from web pages and documents. So before any such script
runs — in the live session (_blender_live_addon.py), in a background job (_blender_scene.py)
or as a building's "extras" (_blender_arch.py) — it is read, not run, and refused if it reaches
outside modelling.

The rules are an ALLOW list, not a list of bad names:
  * only the modules below may be used, and of each only the members listed for it;
  * a module is only ever used as `module.member` — never stored in a variable, passed on or
    imported as a submodule alias — so every use can be read in the script itself;
  * no attribute that starts with "_" (that is where modules keep the modules they import),
    and none of the interpreter's frame/code objects;
  * Blender operators only from the modelling categories; nothing that runs Python, installs,
    links, saves or quits;
  * every file path a script hands to Blender (filepath=, directory=, images.load(...),
    .filepath = …, a File Output node's base_path …) is rewritten to pass through
    `_friday_safe_path`, which refuses anything outside FRIDAY's own Blender folder.

This is a guard on model output, not a sandbox: FRIDAY's own kit files are not checked, and
a determined attacker with code already running as the user is out of its scope. The
background Blender job additionally runs without FRIDAY's secrets in its environment
(blender_studio.blender_env); the live Blender session is the user's own program and keeps
whatever rights it was started with (docs/security-blender.md).
Stdlib only, so the Blender side can import it without anything else installed.
"""
from __future__ import annotations

import ast
import os
from pathlib import Path

# ── modules and their members ────────────────────────────────────────────────
ANY = "*"          # every public member (no "_" prefix); used only for Blender's own modelling API
MEMBERS: dict[str, object] = {
    "bpy": {"data", "context", "ops", "types", "props", "app", "utils", "path"},
    "bpy.types": ANY, "bpy.props": ANY,
    "bmesh": {"new", "from_edit_mesh", "update_edit_mesh", "ops", "types", "utils", "geometry"},
    "bmesh.ops": ANY, "bmesh.types": ANY, "bmesh.utils": ANY, "bmesh.geometry": ANY,
    "mathutils": {"Vector", "Matrix", "Euler", "Quaternion", "Color", "noise", "geometry", "bvhtree",
                  "kdtree", "interpolate"},
    "mathutils.noise": ANY, "mathutils.geometry": ANY, "mathutils.bvhtree": ANY, "mathutils.kdtree": ANY,
    "mathutils.interpolate": ANY,
    "math": {"acos", "acosh", "asin", "asinh", "atan", "atan2", "atanh", "cbrt", "ceil", "comb", "copysign",
             "cos", "cosh", "degrees", "dist", "e", "erf", "erfc", "exp", "exp2", "expm1", "fabs", "factorial",
             "floor", "fmod", "frexp", "fsum", "gamma", "gcd", "hypot", "inf", "isclose", "isfinite", "isinf",
             "isnan", "isqrt", "lcm", "ldexp", "lgamma", "log", "log10", "log1p", "log2", "modf", "nan",
             "nextafter", "perm", "pi", "pow", "prod", "radians", "remainder", "sin", "sinh", "sqrt", "sumprod",
             "tan", "tanh", "tau", "trunc", "ulp", "fma"},
    "random": {"random", "uniform", "randint", "randrange", "choice", "choices", "shuffle", "sample", "seed",
               "gauss", "normalvariate", "triangular", "betavariate", "expovariate", "lognormvariate",
               "vonmisesvariate", "gammavariate", "paretovariate", "weibullvariate", "getrandbits", "Random",
               "binomialvariate"},
    "colorsys": {"rgb_to_hsv", "hsv_to_rgb", "rgb_to_hls", "hls_to_rgb", "rgb_to_yiq", "yiq_to_rgb"},
    "itertools": {"chain", "product", "combinations", "combinations_with_replacement", "permutations", "cycle",
                  "count", "repeat", "islice", "accumulate", "zip_longest", "groupby", "starmap", "pairwise",
                  "compress", "dropwhile", "takewhile", "tee", "filterfalse", "batched"},
    "functools": {"reduce", "partial", "lru_cache", "cache", "cmp_to_key"},
    "collections": {"namedtuple", "defaultdict", "deque", "OrderedDict", "Counter", "ChainMap"},
    "statistics": {"mean", "fmean", "median", "median_low", "median_high", "mode", "stdev", "pstdev",
                   "variance", "pvariance", "quantiles"},
    "copy": {"copy", "deepcopy"},
    "json": {"dumps", "loads"},
    "typing": {"Any", "Optional", "Union", "List", "Dict", "Tuple", "Set", "Iterable", "Iterator", "Sequence",
               "Mapping", "Callable", "NamedTuple"},
    "__future__": {"annotations"},
}
ALLOWED_MODULES = {m.split(".")[0] for m in MEMBERS}
# Names the kit's own files bind in the script's globals: they are modules even without an import.
PRESET_MODULES = {"bpy": "bpy", "bmesh": "bmesh", "math": "math", "json": "json", "random": "random",
                  "mathutils": "mathutils"}

# Blender operator categories that build, shape, animate, light or render a scene.
OPS_ALLOWED = {"action", "anim", "armature", "boid", "brush", "camera", "cloth", "collection", "constraint",
               "curve", "curves", "cycles", "dpaint", "export_anim", "export_scene", "fluid", "font", "geometry",
               "gpencil", "graph", "grease_pencil", "image", "import_anim", "import_curve", "import_scene",
               "lattice", "marker", "material", "mball", "mesh", "nla", "node", "object", "paint", "particle",
               "pointcloud", "pose", "ptcache", "render", "rigidbody", "scene", "sculpt", "sculpt_curves",
               "surface", "texture", "transform", "uv", "view3d", "world"}
ALLOWED_PATHS = ("bpy.app.version", "bpy.app.version_string", "bpy.app.version_file", "bpy.utils.units",
                 "bpy.path.abspath", "bpy.path.basename", "bpy.path.clean_name", "bpy.path.display_name",
                 "bpy.path.ensure_ext", "bpy.path.relpath",
                 # importing / exporting a model is part of modelling (_blender_brain.py's guide); the path
                 # itself goes through _friday_safe_path
                 "bpy.ops.wm.obj_import", "bpy.ops.wm.obj_export", "bpy.ops.wm.stl_import",
                 "bpy.ops.wm.stl_export", "bpy.ops.wm.ply_import", "bpy.ops.wm.ply_export",
                 "bpy.ops.wm.usd_import", "bpy.ops.wm.usd_export")
# A chain that stops here hands out a whole namespace: it must be read to its end.
MUST_CONTINUE = {"bpy.ops", "bpy.app", "bpy.utils", "bpy.path", "bpy.ops.wm"}

BANNED_NAMES = {"__import__", "exec", "eval", "compile", "open", "globals", "locals", "vars",
                "breakpoint", "input", "help", "memoryview", "__builtins__", "getattr", "setattr",
                "delattr", "exit", "quit", "__loader__", "__spec__"}
# Attributes refused on any object: the interpreter's frames and code, and Blender calls that run,
# install, link, save or quit — so `w = bpy.data.texts["x"]; w.as_module()` is refused too.
BANNED_ATTRS = {"gi_frame", "gi_code", "cr_frame", "cr_code", "ag_frame", "ag_code", "f_globals", "f_locals",
                "f_builtins", "f_back", "f_code", "tb_frame", "tb_next", "co_code", "func_globals",
                "save_as_mainfile", "save_mainfile", "open_mainfile", "read_homefile", "read_factory_settings",
                "python_file_run", "execfile", "run_script", "as_module", "use_module", "driver_namespace",
                "handlers", "timers", "addon_install", "addon_enable", "addon_remove", "lib_relocate",
                "quit_blender", "url_open", "popen", "subprocess", "libraries", "driver_add", "drivers",
                "filepaths", "addons", "use_scripts_auto_execute", "autoexec_paths", "script_directories",
                "script_directory", "use_preferences_save", "extensions"}
# File paths: keyword arguments and attributes whose value Blender reads from or writes to disk.
PATH_KEYWORDS = {"filepath", "filepath_raw", "directory", "base_path", "dirpath", "cache_directory"}
PATH_ATTRS = PATH_KEYWORDS | {"temporary_directory", "render_cache_directory", "font_directory",
                              "texture_directory", "sound_directory", "image_editor", "i18n_branches_directory"}
PATH_FIRST_ARG = {"load", "save_render"}           # images.load(path), image.save_render(path) …
SAFE_PATH = "_friday_safe_path"


class UnsafeScript(ValueError):
    pass


def _dotted(node) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _members(module: str):
    return MEMBERS.get(module, set())


def _allowed_member(module: str, name: str) -> bool:
    allowed = _members(module)
    return not name.startswith("_") and (allowed == ANY or name in allowed)


def _modules_bound(tree) -> dict[str, str]:
    """Every name that refers to a module in this script: the kit's presets and each import."""
    bound = dict(PRESET_MODULES)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bound[alias.asname] = alias.name
                else:
                    top = alias.name.split(".")[0]
                    bound[top] = top
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                full = f"{node.module}.{alias.name}"
                if full in MEMBERS:                         # from mathutils import noise
                    bound[alias.asname or alias.name] = full
    return bound


def _refuse(line, what):
    raise UnsafeScript(f"satır {line}: {what}")


def check(code: str, *, filename: str = "friday_script.py") -> None:
    """Raise UnsafeScript (with a Turkish reason) when the script reaches outside modelling."""
    try:
        tree = ast.parse(code or "", filename=filename)
    except SyntaxError as exc:
        raise UnsafeScript(f"betik okunamadı: {exc.msg} (satır {exc.lineno})") from None
    bound = _modules_bound(tree)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node

    def attr_base(node) -> bool:                       # is node the `.value` of an attribute access?
        parent = parents.get(id(node))
        return isinstance(parent, ast.Attribute) and parent.value is node

    for node in ast.walk(tree):
        line = getattr(node, "lineno", "?")
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_MODULES:
                    _refuse(line, f"'{alias.name}' modülü kullanılamaz")
                if "." in alias.name and alias.name not in MEMBERS:
                    _refuse(line, f"'{alias.name}' alt modülü kullanılamaz")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level or module not in MEMBERS:
                _refuse(line, f"'{module or '.'}' modülü kullanılamaz")
            for alias in node.names:
                if alias.name == "*":
                    _refuse(line, f"'from {module} import *' kullanılamaz; adları tek tek yaz")
                if not _allowed_member(module, alias.name):
                    _refuse(line, f"'{module}.{alias.name}' kullanılamaz")
                if f"{module}.{alias.name}" in MUST_CONTINUE:
                    _refuse(line, f"'{module}.{alias.name}' bir değişkene alınamaz; tam yolunu yaz")
        elif isinstance(node, ast.Name):
            if node.id in BANNED_NAMES or node.id.startswith(SAFE_PATH):
                _refuse(line, f"'{node.id}' kullanılamaz")
            if node.id in bound and not attr_base(node):
                if not isinstance(node.ctx, ast.Load):
                    continue                            # the script reuses the name for its own value
                _refuse(line, f"'{node.id}' modülü yalnızca '{node.id}.ad' biçiminde kullanılabilir")
        elif isinstance(node, ast.Attribute):
            attr = node.attr
            if attr.startswith("_"):
                _refuse(line, f"'.{attr}' kullanılamaz (alt çizgiyle başlayan adlar kapalı)")
            if attr in BANNED_ATTRS:
                _refuse(line, f"'.{attr}' kullanılamaz")
            base = node.value
            if isinstance(base, ast.Name) and base.id in bound:
                module = bound[base.id]
                if not isinstance(node.ctx, ast.Load):
                    _refuse(line, f"'{base.id}.{attr}' değiştirilemez")
                if not _allowed_member(module, attr):
                    _refuse(line, f"'{module}.{attr}' kullanılamaz")
            path = _dotted(node)
            if bound.get(path.split(".")[0]) == "bpy":
                path = "bpy" + path[len(path.split(".")[0]):]
            if path.startswith("bpy."):
                _check_bpy_path(path, node, attr_base(node), line)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("__") \
                and node.value.endswith("__"):
            _refuse(line, f"'{node.value}' kullanılamaz")


def _check_bpy_path(path: str, node, continues: bool, line) -> None:
    parts = path.split(".")
    if path in MUST_CONTINUE or (len(parts) == 3 and parts[1] == "ops"):
        if not continues:
            _refuse(line, f"'{path}' bir değişkene alınamaz; tam yolunu yaz")
        if path == "bpy.ops.wm" or path in MUST_CONTINUE:
            return
    if parts[1] in ("app", "utils", "path") and len(parts) >= 3:
        prefix = ".".join(parts[:3])
        if prefix not in ALLOWED_PATHS:
            _refuse(line, f"'{prefix}' kullanılamaz")
    if parts[1] == "ops" and len(parts) >= 3:
        if parts[2] == "wm":
            if len(parts) >= 4 and ".".join(parts[:4]) not in ALLOWED_PATHS:
                _refuse(line, f"'{'.'.join(parts[:4])}' kullanılamaz")
        elif parts[2] not in OPS_ALLOWED:
            _refuse(line, f"'bpy.ops.{parts[2]}' işlemleri kullanılamaz")


# ── file paths ───────────────────────────────────────────────────────────────
# FRIDAY's Blender folder; the runners add the real one (core.identity.artifact_home, which this
# stdlib-only file cannot import inside Blender) and the job's own folder with allow().
ROOTS: list[Path] = [Path.home() / "FRIDAY" / "Blender"]


def allow(folder) -> None:
    """A folder this Blender run may also read and write (the job's own folder)."""
    try:
        p = Path(os.fspath(folder)).resolve()
    except (TypeError, OSError, ValueError):
        return
    if p not in ROOTS:
        ROOTS.append(p)


def safe_path(value):
    """The path a script gave Blender, if it lies inside FRIDAY's folders; otherwise refused."""
    raw = os.fspath(value) if not isinstance(value, str) else value
    text = str(raw)
    if not text:
        return value
    if text.startswith("//"):                               # Blender: relative to the open .blend
        try:
            import bpy                                      # only inside Blender
            text = bpy.path.abspath(text)
        except ImportError:
            text = text[2:]
    try:
        p = Path(text).expanduser().resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        raise PermissionError(f"FRIDAY_UNSAFE_PATH: yol okunamadı: {exc}") from None
    for root in ROOTS:
        if p == root or root in p.parents:
            return value
    raise PermissionError(f"FRIDAY_UNSAFE_PATH: '{text}' FRIDAY'ın Blender klasörü dışında; dosyaları "
                          f"{ROOTS[-1]} içine yaz")


class _PathWrap(ast.NodeTransformer):
    @staticmethod
    def _wrap(value):
        return ast.copy_location(ast.Call(func=ast.Name(id=SAFE_PATH, ctx=ast.Load()), args=[value],
                                          keywords=[]), value)

    def visit_Call(self, node):
        self.generic_visit(node)
        for kw in node.keywords:
            if kw.arg in PATH_KEYWORDS:
                kw.value = self._wrap(kw.value)
        if isinstance(node.func, ast.Attribute) and node.func.attr in PATH_FIRST_ARG and node.args:
            node.args[0] = self._wrap(node.args[0])
        return node

    def _wrap_targets(self, targets, value):
        for t in targets:
            if isinstance(t, ast.Attribute) and (t.attr in PATH_ATTRS or t.attr.endswith("_directory")):
                return self._wrap(value)
        return value

    def visit_Assign(self, node):
        self.generic_visit(node)
        node.value = self._wrap_targets(node.targets, node.value)
        return node

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        if isinstance(node.target, ast.Attribute) and node.target.attr in PATH_ATTRS:
            _refuse(node.lineno, f"'.{node.target.attr} +=' kullanılamaz; yolu tek seferde yaz")
        return node

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        if node.value is not None:
            node.value = self._wrap_targets([node.target], node.value)
        return node


def compile_safe(code: str, filename: str = "friday_script.py"):
    """Check the script, route its file paths through `_friday_safe_path`, and compile it. The caller
    runs the result with `env[SAFE_PATH] = safe_path` (env_for() does both)."""
    check(code, filename=filename)
    tree = _PathWrap().visit(ast.parse(code or "", filename=filename))
    ast.fix_missing_locations(tree)
    return compile(tree, filename, "exec")


class OutDir(str):
    """The job's output folder as a script sees it: a path you join with '/', and that can write and read
    a text or binary file — always inside the folder FRIDAY gave the job, never anywhere else. Nothing
    else a pathlib.Path offers (unlink, rename, iterdir, open …) is there."""

    def __new__(cls, path, root=None):
        obj = super().__new__(cls, os.fspath(path))
        obj.root = Path(os.fspath(root if root is not None else path)).resolve()
        return obj

    def __truediv__(self, other):
        return OutDir(os.path.join(str(self), str(other)), self.root)

    def __fspath__(self):
        return str(self)

    def _inside(self) -> Path:
        p = Path(str(self)).resolve()
        if p != self.root and self.root not in p.parents:
            raise PermissionError(f"FRIDAY_UNSAFE_PATH: '{self}' OUT klasörünün dışında")
        return p

    def write_text(self, data, encoding="utf-8"):
        p = self._inside()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p.write_text(str(data), encoding=encoding)

    def write_bytes(self, data):
        p = self._inside()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p.write_bytes(bytes(data))

    def read_text(self, encoding="utf-8"):
        return self._inside().read_text(encoding=encoding)

    def exists(self):
        return self._inside().exists()


def env_for(env: dict) -> dict:
    env[SAFE_PATH] = safe_path
    return env


def reason(code: str) -> str:
    """'' when the script may run, otherwise why not."""
    try:
        compile_safe(code)
        return ""
    except UnsafeScript as exc:
        return str(exc)
