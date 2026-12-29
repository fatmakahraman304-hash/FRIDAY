"""The live construction in a real Blender window, for the log: a villa is designed, opened and put together; three pictures of the window on the way.

    xvfb-run -s "-screen 0 1280x800x24" python tools/blender_live_preview.py
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

INSIDE = """
import bpy, sys
from pathlib import Path
root, folder = sys.argv[sys.argv.index("--") + 1:]
env = {"__name__": "friday_live"}
code = Path(root, "plugins", "_blender_live_addon.py").read_text(encoding="utf8").replace("__FRIDAY_DIR__", root).replace("__FRIDAY_WORK__", folder)
exec(compile(code, "friday_live", "exec"), env)
at = []
def begin():
    print("SHOW", {k: v for k, v in env["show"]({"path": folder + "/scene.blend", "seconds": 24}).items() if k != "new"}, flush=True)
    bpy.app.timers.register(shoot, first_interval=5.0, persistent=True)
def shoot():
    s = env["_show"]
    n = len(at)
    at.append(1)
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen, area=win.screen.areas[0]):
        bpy.ops.screen.screenshot(filepath=f"{folder}/an{n}.png")
    print("AT", s.get("i"), s.get("total"), s.get("words"), "gizli", sum(o.hide_get() for o in bpy.context.scene.objects), flush=True)
    if n >= 4:
        bpy.ops.wm.quit_blender()
        return None
    return 7.0
bpy.app.timers.register(begin, first_interval=2.0, persistent=True)
"""


def main() -> int:
    import shutil

    from PIL import Image
    from plugins import blender_studio as studio
    from plugins._arch_templates import fallback_plan
    folder = Path(tempfile.mkdtemp())
    blender = shutil.which("blender")
    studio.building_project(blender, folder, "villa", fallback_plan("iki katlı modern villa, havuzlu, bahçeli, balkonlu"))
    script = folder / "ic.py"
    script.write_text(INSIDE, encoding="utf8")
    got = subprocess.run([blender, "--factory-startup", "--window-geometry", "0", "0", "1280", "800", "--python", str(script), "--", str(ROOT), str(folder)],
                         capture_output=True, encoding="utf8", errors="replace", timeout=300, env={**os.environ, "LIBGL_ALWAYS_SOFTWARE": "1"})
    print("\n".join(x for x in (got.stdout + got.stderr).splitlines() if x.startswith(("SHOW", "AT", "[yutulan", "Traceback", "Error", "  File"))))
    pictures = sorted(folder.glob("an*.png"))
    for p in pictures:
        small = folder / (p.stem + ".jpg")
        im = Image.open(p).convert("RGB")
        im.thumbnail((960, 600))
        im.save(small, quality=60)
        print(f"RESIM {p.stem} " + base64.b64encode(small.read_bytes()).decode())
    print(json.dumps({"resim": len(pictures)}))
    return 0 if len(pictures) >= 3 else 1


if __name__ == "__main__":
    sys.exit(main())
