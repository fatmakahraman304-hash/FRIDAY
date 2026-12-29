"""The Blender script guard is an allow list (2026-12-22 review, P0-1).

The escapes below were all accepted by the earlier deny-list version: modules carry other modules
inside them, and a script could hand Blender any file path on the disk. Each must now be refused,
while the ordinary modelling scripts FRIDAY's models write keep working.
"""
import importlib
import os
import tempfile
import types
import unittest
from pathlib import Path

from plugins import _blender_guard as g

ESCAPES = {
    # a module's own imports, by attribute, by import, by alias and by storing the module
    "private attribute": "import random\nrandom._os.getcwd()",
    "private from-import": "from random import _os",
    "module inside module": "import typing\ntyping.sys.modules",
    "collections internals": "import collections\ncollections._sys",
    "alias then private": "import random as r\nr._inst",
    "store module": "import random\nm = random\nm._os",
    "pass module on": "import json\nprint(json)",
    "preset module stored": "j = json\nj.decoder",
    "unlisted member": "import json\njson.decoder.scanstring",
    "codecs via json": "import json\njson.codecs",
    "star import": "from math import *",
    "unlisted submodule": "import bpy.app.handlers as h",
    "dropped module re": "import re",
    "dropped module time": "import time\ntime.sleep(1e9)",
    "dropped module string": "import string",
    "dropped module enum": "import enum",
    "os": "import os",
    "frame globals": "def f():\n    yield 1\ng = f()\ng.gi_frame.f_globals",
    "traceback frame": "try:\n    1/0\nexcept Exception as e:\n    t = e.with_traceback(None)\n    t.tb_frame",
    "safe-path override": "_friday_safe_path = str",
    "bpy stored": "b = bpy\nb.app.handlers",
    "ops stored": "o = bpy.ops\no.console.execute()",
    "from bpy import ops": "from bpy import ops",
    "console op": "bpy.ops.console.execute()",
    "text op": "bpy.ops.text.run_script()",
    "file op": "bpy.ops.file.pack_all()",
    "wm other op": "bpy.ops.wm.read_factory_userpref()",
    "app timers": "bpy.app.timers.register(f)",
    "utils": "bpy.utils.execfile('x.py')",
    "text module": "bpy.data.texts['a'].use_module = True",
    "driver": "bpy.data.objects['a'].driver_add('location')",
    "prefs scripts": "bpy.context.preferences.filepaths.script_directories.new()",
    "prefs autoexec": "bpy.context.preferences.filepaths.use_scripts_auto_execute = True",
    "module attr write": "import math\nmath.pi = 3",
    "path +=": "s = bpy.context.scene\ns.render.filepath += 'x'",
}

GOOD = [
    "import bpy, bmesh, math\nfrom mathutils import Vector, Matrix\nimport random\n"
    "bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))\n"
    "o = bpy.context.active_object\no.name = 'Masa'\no.location += Vector((1, 0, 0))\n"
    "for i in range(3):\n    o.scale.x = random.uniform(0.9, 1.1) * math.cos(math.radians(10))\n",
    "C = bpy.context\nD = bpy.data\nm = D.materials.new('Krom')\nm.use_nodes = True\n"
    "bsdf = m.node_tree.nodes.get('Principled BSDF')\nbsdf.inputs['Metallic'].default_value = 1.0\n",
    "import bmesh\nbm = bmesh.new()\nbmesh.ops.create_cube(bm, size=1)\nme = bpy.data.meshes.new('k')\n"
    "bm.to_mesh(me)\nbm.free()\n",
    "from mathutils import noise\nh = noise.noise((1, 2, 3))\n",
    "from collections import defaultdict\nd = defaultdict(list)\nimport itertools\n"
    "for a, b in itertools.product(range(2), repeat=2):\n    d[a].append(b)\n",
    "if bpy.app.version >= (4, 0, 0):\n    bpy.context.scene.unit_settings.system = 'METRIC'\n",
    "bpy.ops.object.modifier_add(type='BEVEL')\nbpy.context.object.modifiers['Bevel'].width = 0.02\n",
    "json.dumps({'a': 1})\n",
    "random = 3\n",                         # reusing a name for its own value is fine
    "bpy.ops.export_scene.gltf(filepath=str(OUT / 'm.glb'), export_format='GLB')\n",
    "bpy.context.scene.render.filepath = str(OUT / 'r.png')\n",
    "bpy.context.preferences.system.memory_cache_limit = 1024\n",
]


class AllowList(unittest.TestCase):
    def test_every_known_escape_is_refused(self):
        for name, code in ESCAPES.items():
            with self.subTest(name):
                self.assertTrue(g.reason(code), f"geçmemeliydi: {name}")

    def test_ordinary_modelling_still_passes(self):
        for code in GOOD:
            with self.subTest(code=code[:40]):
                self.assertEqual(g.reason(code), "")

    def test_no_listed_member_is_itself_a_module(self):
        # a module member that is a module would be a way out to whatever that module holds
        for module, members in g.MEMBERS.items():
            if module.split(".")[0] in ("bpy", "bmesh", "mathutils") or members == g.ANY:
                continue
            mod = importlib.import_module(module)
            for name in members:
                with self.subTest(f"{module}.{name}"):
                    self.assertNotIsInstance(getattr(mod, name, None), types.ModuleType)

    def test_kit_files_bind_no_module_the_guard_does_not_know(self):
        # the kit's globals are the script's globals: a module imported there must be policed
        import ast
        for name in ("_blender_kit.py", "_blender_arch.py", "_blender_modern.py"):
            tree = ast.parse((Path(__file__).parent.parent / "plugins" / name).read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.Import):
                    for a in node.names:
                        with self.subTest(f"{name}: import {a.name}"):
                            self.assertIn(a.asname or a.name, g.PRESET_MODULES)


class FilePaths(unittest.TestCase):
    def setUp(self):
        self.job = Path(tempfile.mkdtemp())
        self._roots = list(g.ROOTS)
        g.allow(self.job)

    def tearDown(self):
        g.ROOTS[:] = self._roots

    def _run(self, code):
        seen = []

        class Img:
            def load(self, path, check_existing=False):
                seen.append(path)

        class Ops:
            def obj_export(self, filepath=""):
                seen.append(filepath)

        render = types.SimpleNamespace(filepath="")
        env = g.env_for({"OUT": g.OutDir(self.job / "out"), "imgs": Img(), "exporter": Ops(), "render": render})
        exec(g.compile_safe(code), env)
        return seen, render

    def test_paths_inside_the_job_folder_are_used(self):
        seen, render = self._run("imgs.load(str(OUT / 'a.png'))\nexporter.obj_export(filepath=OUT / 'm.obj')\n"
                                 "render.filepath = str(OUT / 'r.png')")
        self.assertEqual(len(seen), 2)
        self.assertTrue(render.filepath.endswith("r.png"))

    def test_paths_outside_are_refused_before_blender_sees_them(self):
        outside = os.path.join(tempfile.gettempdir(), "baska", "x.png")
        for code in (f"imgs.load({outside!r})",
                     f"exporter.obj_export(filepath={outside!r})",
                     f"render.filepath = {outside!r}",
                     "imgs.load(str(OUT / '..' / '..' / 'x.png'))",
                     "p = 'C:/Windows/System32/x.dll'\nexporter.obj_export(filepath=p)"):
            with self.subTest(code=code):
                with self.assertRaises(PermissionError):
                    self._run(code)

    def test_out_dir_writes_only_inside_itself(self):
        out = g.OutDir(self.job)
        for name in ("unlink", "open", "mkdir", "iterdir", "rename", "glob", "chmod", "touch", "rmdir"):
            self.assertFalse(hasattr(out, name), name)
        self.assertTrue(str(out / "a" / "b.png").endswith(os.path.join("a", "b.png")))
        (out / "not.txt").write_text("tamam")
        self.assertEqual((self.job / "not.txt").read_text(encoding="utf-8"), "tamam")
        with self.assertRaises(PermissionError):
            (out / ".." / "disari.txt").write_text("x")
        self.assertFalse((self.job.parent / "disari.txt").exists())


class RunnersUseTheGuard(unittest.TestCase):
    def test_all_three_runners_compile_through_the_guard(self):
        root = Path(__file__).parent.parent / "plugins"
        for name, needle in (("_blender_scene.py", "guard.compile_safe(code)"),
                             ("_blender_arch.py", "_blender_guard.compile_safe(code"),
                             ("_blender_live_addon.py", "guard.compile_safe(req.get(\"code\"")):
            src = (root / name).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertIn(needle, src)
                self.assertIn("env_for(", src)
                self.assertNotIn('exec(compile(code, "friday_script.py"', src)


if __name__ == "__main__":
    unittest.main()


class BlenderStartsWithoutSecrets(unittest.TestCase):
    def test_keys_and_tokens_are_not_passed_to_blender(self):
        from plugins import blender_studio
        env = blender_studio.blender_env({
            "PATH": "/bin", "SYSTEMROOT": "C:/Windows", "TEMP": "/t", "APPDATA": "/a", "PWD": "/w",
            "GEMINI_API_KEY": "x", "GITHUB_TOKEN": "x", "GH_TOKEN": "x", "OPENAI_API_KEY": "x",
            "ANTHROPIC_API_KEY": "x", "COMPOSIO_API_KEY": "x", "AWS_SECRET_ACCESS_KEY": "x",
            "MY_PASSWORD": "x", "HF_TOKEN": "x", "GOOGLE_APPLICATION_CREDENTIALS": "x"})
        self.assertEqual(set(env), {"PATH", "SYSTEMROOT", "TEMP", "APPDATA", "PWD"})

    def test_every_blender_start_uses_the_clean_environment(self):
        src = "\n".join((Path(__file__).parent.parent / "plugins" / name).read_text(encoding="utf-8") for name in ("blender_studio.py", "_blender_same.py"))     # every window is opened by the second one
        import re
        starts = re.findall(r"subprocess\.Popen\(\[?(?:cmd|binary)[^\n]*(?:\n[^\n]*){0,1}", src)
        self.assertEqual(len(starts), src.count("subprocess.Popen("))
        self.assertGreaterEqual(len(starts), 2)
        for s in starts:
            self.assertRegex(s, r"env=(?:bs\.)?blender_env\(\)")
        live = (Path(__file__).parent.parent / "plugins" / "_blender_live.py").read_text(encoding="utf-8")
        self.assertIn("env=_clean_env()", live)
