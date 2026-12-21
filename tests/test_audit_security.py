"""Regression tests for the 2026-12-15 security audit (docs: the audit report).

H-2  the phone dashboard: HTTPS unless explicitly switched off, remembered phones expire,
     no desktop screenshot over plain HTTP, upload quota.
H-3  the coding agent: nothing installed or run before the user's on-screen yes; the program
     never inherits FRIDAY's secrets.
H-4  Blender: a model-written script is read before it runs and refused when it reaches outside
     modelling; a scene copy goes only to a new .blend in the temporary folder.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class DashboardTransport(unittest.TestCase):
    def test_https_unless_explicitly_off(self):
        from dashboard.server import https_wanted
        self.assertTrue(https_wanted({}))
        self.assertTrue(https_wanted({"dashboard_https": True}))
        self.assertTrue(https_wanted(None))
        for off in (False, "false", "0", "off", "no"):
            self.assertFalse(https_wanted({"dashboard_https": off}), off)


try:
    import httpx
    from dashboard.server import DashboardServer, _DEPS_OK
except Exception:                                   # pragma: no cover
    _DEPS_OK = False


@unittest.skipUnless(_DEPS_OK, "FastAPI yok")
class DashboardSessions(unittest.IsolatedAsyncioTestCase):
    async def test_remembered_phones_expire_and_are_capped(self):
        from dashboard import server as S
        srv = DashboardServer()
        for i in range(S._DEVICE_MAX + 5):
            srv._remember_device(f"d{i}", "KEY")
        self.assertEqual(len(srv._device_sessions), S._DEVICE_MAX)
        self.assertNotIn("d0", srv._device_sessions)            # the oldest went first
        srv._device_sessions["d23"]["at"] = time.time() - S._DEVICE_TTL_SECONDS - 1
        transport = httpx.ASGITransport(app=srv.app)
        async with httpx.AsyncClient(transport=transport, base_url="https://test") as c:
            self.assertEqual((await c.post("/api/device-login", json={"device_token": "d23"})).status_code, 401)
            self.assertEqual((await c.post("/api/device-login", json={"device_token": "d24"})).status_code, 200)

    async def test_no_desktop_screenshot_over_plain_http(self):
        srv = DashboardServer()
        srv._tokens["tok"] = time.time()
        transport = httpx.ASGITransport(app=srv.app, client=("192.168.1.50", 5555))
        shot = {"action": "screenshot"}
        hdr = {"Authorization": "Bearer tok"}
        with mock.patch("core.remote_control.perform", return_value=(True, "Ekran görüntüsü", {"image": "x"})) as perform:
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                r = await c.post("/api/quick", json=shot, headers=hdr)
                self.assertEqual(r.status_code, 403)
                perform.assert_not_called()
                r = await c.post("https://test/api/quick", json=shot, headers=hdr)
                self.assertEqual(r.status_code, 200)
                r = await c.post("https://test/api/quick", json={"action": "screenshot", "times": "x"}, headers=hdr)
                self.assertEqual(r.status_code, 200)                     # a bad 'times' is no longer a 500


class CodingAgentGate(unittest.TestCase):
    def setUp(self):
        import contextlib, io
        quiet = contextlib.redirect_stdout(io.StringIO())     # the agent prints emoji; a cp1252 console cannot
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        from actions import dev_agent
        self.dev = dev_agent
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "main.py").write_text("print(1)\n", encoding="utf-8")
        dev_agent._APPROVED.clear()

    def test_nothing_runs_or_installs_without_the_users_yes(self):
        with mock.patch.object(self.dev.subprocess, "run") as run, \
                mock.patch("core.confirm.request", return_value="I cannot confirm 'x' right now"):
            out = self.dev._run_project("python main.py", self.tmp)
            self.assertIn("onay", out)
            ok, note = self.dev._smoke_run(self.tmp, {"main.py": ""}, {"python": sys.executable})
            self.assertIsNone(ok)
            self.assertFalse(self.dev._try_auto_install("No module named 'evil_pkg'", self.tmp))
        run.assert_not_called()

    def test_install_waits_for_the_press_and_lists_the_packages(self):
        seen = {}

        def fake_request(key, title, detail, fn):
            seen["detail"] = detail
            fn()                                         # the user pressed CONFIRM
            return "[CONFIRMATION_PENDING] ..."
        with mock.patch("core.confirm.request", side_effect=fake_request), \
                mock.patch.object(self.dev.subprocess, "run") as run:
            run.return_value.returncode = 1              # 'pip show': not installed
            run.return_value.stdout = run.return_value.stderr = ""
            self.dev._install_dependencies(["requestz==1.0"], self.tmp)
        self.assertIn("requestz", seen["detail"])
        pip = run.call_args_list[-1].args[0]
        self.assertEqual(pip[-2:], ["--", "requestz==1.0"])  # a name can never be read as an option

    def test_the_program_never_gets_friday_secrets(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "s", "GITHUB_TOKEN": "t", "MY_PASSWORD": "p", "PATH": os.environ.get("PATH", "")}), \
                mock.patch.object(self.dev, "_approve", return_value=True), \
                mock.patch.object(self.dev.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = run.return_value.stderr = ""
            self.dev._run_project("python main.py", self.tmp)
            env = run.call_args.kwargs["env"]
        for k in ("GEMINI_API_KEY", "GITHUB_TOKEN", "MY_PASSWORD"):
            self.assertNotIn(k, env)
        self.assertIn("PATH", env)

    def test_bad_package_names_are_refused_before_asking(self):
        with mock.patch.object(self.dev, "_approve") as approve:
            self.assertFalse(self.dev._try_auto_install("No module named '--index-url=http://x'", self.tmp))
        approve.assert_not_called()


class BlenderGuard(unittest.TestCase):
    def setUp(self):
        from plugins import _blender_guard
        self.g = _blender_guard

    def test_ordinary_modelling_passes(self):
        ok = ("import bpy, bmesh, math\nfrom mathutils import Vector\nimport random\n"
              "bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))\n"
              "o = bpy.context.active_object\no.name = 'Masa'\no.location += Vector((1, 0, 0))\n"
              "bpy.context.scene.render.filepath = str(OUT / 'r.png')\n"
              "for i in range(3):\n    box(f'k{i}', (i, 0, 0), (1, 1, 1))\n"
              "cam = bpy.data.objects.new('Kamera', bpy.data.cameras.new('K'))\n"
              "bpy.context.collection.objects.link(cam)\n"
              "mat = bpy.data.materials.new('Krom')\no.data.materials.append(mat)\n"
              "bpy.context.preferences.system.memory_cache_limit = 1024\n"
              "if bpy.app.version >= (4, 0, 0):\n    pass\n"
              "bpy.ops.wm.obj_import(filepath=str(OUT / 'm.obj'))\n")
        self.assertEqual(self.g.reason(ok), "")

    def test_reaching_outside_modelling_is_refused(self):
        bad = ["import os\nos.remove('x')",
               "import subprocess",
               "from os import path",
               "__import__('os').system('x')",
               "open('C:/x', 'w').write('x')",
               "eval('1')", "exec('x')",
               "().__class__.__bases__[0].__subclasses__()",
               "getattr(bpy, 'ops')",
               "bpy.ops.wm.save_as_mainfile(filepath='C:/Windows/x.blend')",
               "bpy.ops.script.python_file_run(filepath='x.py')",
               "bpy.app.driver_namespace['x'] = 1",
               "bpy.app.handlers.load_post.append(f)",
               "bpy.ops.preferences.addon_install(filepath='x.zip')",
               "bpy.data.texts['a'].as_module()",
               "bpy.ops.wm.link(filepath='x.blend')",
               "w = bpy.ops.wm\nw.save_as_mainfile(filepath='x')",
               "o = bpy.ops\no.wm.link(filepath='x.blend')",
               "w = bpy.ops.wm",
               "bpy.data.libraries.load('x.blend')",
               "bpy.utils.register_class(X)",
               "x = '__globals__'",
               "from . import y",
               "def f(:"]
        for code in bad:
            with self.subTest(code=code):
                self.assertTrue(self.g.reason(code))

    def test_every_place_that_runs_model_code_checks_it_first(self):
        addon = (ROOT / "plugins/_blender_live_addon.py").read_text(encoding="utf-8")
        i = addon.index('if op == "exec":')
        self.assertLess(addon.index("_guard_reason(req.get(\"code\"", i), addon.index("exec(guard.compile_safe(req.get(\"code\"", i))
        self.assertIn("_copy_target(req.get(\"path\"))", addon)
        scene = (ROOT / "plugins/_blender_scene.py").read_text(encoding="utf-8")
        j = scene.index("def run_script")
        self.assertLess(scene.index("guard.compile_safe(code)", j), scene.index("exec(compiled, env)", j))
        arch = (ROOT / "plugins/_blender_arch.py").read_text(encoding="utf-8")
        self.assertLess(arch.index("_blender_guard.compile_safe(code"), arch.index("exec(compiled, _blender_guard.env_for("))
        live = (ROOT / "plugins/_blender_live.py").read_text(encoding="utf-8")
        self.assertIn("_blender_guard.reason(code)", live)

    def test_scene_copy_only_to_a_new_blend_in_temp(self):
        # _copy_target lives in the Blender add-on (imports bpy): run its source here alone.
        import ast
        src = (ROOT / "plugins/_blender_live_addon.py").read_text(encoding="utf-8")
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "_copy_target")
        ns = {"Path": Path}
        exec(compile(ast.Module([fn], []), "copy_target", "exec"), ns)
        target = ns["_copy_target"]
        tmp = Path(tempfile.gettempdir())
        self.assertTrue(target(tmp / "friday-copy-x.blend"))
        self.assertEqual(target(ROOT / "x.blend"), "")
        self.assertEqual(target(tmp / "x.py"), "")
        fd, name = tempfile.mkstemp(suffix=".blend")
        os.close(fd)
        existing = Path(name)
        self.addCleanup(existing.unlink)
        self.assertEqual(target(existing), "")


if __name__ == "__main__":
    unittest.main()
