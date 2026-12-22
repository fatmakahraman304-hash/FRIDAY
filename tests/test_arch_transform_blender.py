"""The same in the real 3D model: the turned / mirrored house, built by Blender, has every object of the first one
at its moved place — with the user's own additions and without inside-out faces."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from plugins import _arch_transform as tr
from plugins import blender_studio as studio
from plugins._arch_layout import PlanMap
from tests.arch_scenarios import scenarios

DUMP = """
import bpy, json, sys
from mathutils import Vector
out = []
for o in bpy.data.objects:
    if o.type != "MESH" or not o.data.vertices or o.hide_render:
        continue
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    out.append([o.name, [round(min(p[i] for p in pts), 3) for i in range(3)], [round(max(p[i] for p in pts), 3) for i in range(3)]])
o = bpy.data.objects.get("Kulübe")
good = None
if o:
    c = sum(((o.matrix_world @ v.co) for v in o.data.vertices), Vector()) / len(o.data.vertices)
    n = o.matrix_world.to_3x3().inverted().transposed()
    good = all((n @ p.normal).dot(o.matrix_world @ p.center - c) > 0 for p in o.data.polygons)
open(sys.argv[-1], "w").write(json.dumps({"objects": out, "outward": good}))
"""
EXTRA = """
cube = bpy.ops.mesh.primitive_cube_add(size=2, location=(9, 3, 1))
o = bpy.context.object
o.name = "Kulübe"
o.scale = (1.5, 0.5, 1)
"""


@unittest.skipUnless(shutil.which("blender"), "Blender binary required")
class Real(unittest.TestCase):
    def build(self, plan, folder):
        folder.mkdir()
        studio.building_project(studio.executable(), folder, "ev", json.loads(json.dumps(plan)))
        import subprocess
        script, out = folder / "dump.py", folder / "dump.json"
        script.write_text(DUMP, encoding="utf-8")
        subprocess.run([shutil.which("blender"), "-b", str(folder / "scene.blend"), "--python", str(script), "--", str(out)],
                       check=True, capture_output=True, timeout=300)
        return json.loads(out.read_text(encoding="utf-8"))

    def test_every_object_moves(self):
        plans = scenarios()
        with tempfile.TemporaryDirectory() as tmp:
            for i, name in enumerate(("L kırma", "U merdiven", "kare beşik", "balkonlu", "havuz ve bahçe")):
                plan = plans[name]
                plan["extras"] = [{"name": "Kulübe", "code": EXTRA}]
                old = self.build(plan, Path(tmp) / f"{i}")
                for j, move in enumerate((tr.Move("turn", 90), tr.Move("mirror_x"))):
                    with self.subTest(name, move=move.say()):
                        new = self.build(tr.apply(plan, move), Path(tmp) / f"{i}-{j}")
                        f = PlanMap(move.kind, tr._centre(plan), move.angle / 90)
                        want = [f.rect([*lo[:2], *hi[:2]]) + [lo[2], hi[2]] for _n, lo, hi in old["objects"]]
                        got = [[*lo[:2], *hi[:2], lo[2], hi[2]] for _n, lo, hi in new["objects"]]
                        names = [o[0] for o in old["objects"]]
                        lost = []
                        for n, w in zip(names, want):
                            hit = next((g for g in got if all(abs(a - b) < 0.03 for a, b in zip(w, g))), None)
                            if hit is None:
                                if not n.endswith((" taç", " bitki")):      # leaves are scattered anew each time
                                    lost.append((n, w))
                            else:
                                got.remove(hit)
                        self.assertEqual((lost[:6], len(lost)), ([], 0))
                        self.assertEqual(len(new["objects"]), len(old["objects"]))
                        self.assertTrue(new["outward"])


if __name__ == "__main__":
    unittest.main()
