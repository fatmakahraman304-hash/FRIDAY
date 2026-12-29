"""The live construction in a real Blender window, for the log: a villa is designed, opened and put together; five pictures of the screen on the way.

    xvfb-run -s "-screen 0 1280x800x24" python tools/blender_live_preview.py
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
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
    bpy.app.timers.register(shoot, first_interval=7.0, persistent=True)
def shoot():
    s = env["_show"]
    n = len(at)
    at.append(1)
    Path(folder, f"an{n}.now").touch()                    # the picture is taken from outside: what the screen really shows
    print("AT", s.get("i"), s.get("total"), s.get("words"), "gizli", sum(o.hide_get() for o in bpy.context.scene.objects), flush=True)
    if n >= 4:
        bpy.ops.wm.quit_blender()
        return None
    return 5.5
bpy.app.timers.register(begin, first_interval=2.0, persistent=True)
"""


def main() -> int:
    import shutil

    from PIL import Image, ImageGrab
    from plugins import blender_studio as studio
    from plugins._arch_templates import fallback_plan
    folder = Path(tempfile.mkdtemp())
    blender = shutil.which("blender")
    studio.building_project(blender, folder, "villa", fallback_plan("iki katlı modern villa, havuzlu, bahçeli, balkonlu"))
    script = folder / "ic.py"
    script.write_text(INSIDE, encoding="utf8")
    got = subprocess.Popen([blender, "--factory-startup", "--window-geometry", "0", "0", "1280", "800", "--python", str(script), "--", str(ROOT), str(folder)],
                           stdout=(folder / "log.txt").open("w"), stderr=subprocess.STDOUT, env={**os.environ, "LIBGL_ALWAYS_SOFTWARE": "1"})
    end = time.monotonic() + 300
    while got.poll() is None and time.monotonic() < end:
        for now in folder.glob("an*.now"):
            now.unlink()
            ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(folder / (now.stem + ".png"))
        time.sleep(0.1)
    if got.poll() is None:
        got.kill()
    print("\n".join(x for x in (folder / "log.txt").read_text(encoding="utf8", errors="replace").splitlines() if x.startswith(("SHOW", "AT", "[yutulan", "Traceback", "Error", "  File"))))
    pictures = sorted(folder.glob("an*.png"))
    for p in pictures:
        small = folder / (p.stem + ".jpg")
        im = Image.open(p).convert("RGB")
        im.thumbnail((960, 600))
        im.save(small, quality=60)
        print(f"RESIM {p.stem} " + base64.b64encode(small.read_bytes()).decode())
    print(json.dumps({"resim": len(pictures)}))
    seen = [p for p in pictures if max(hi for _lo, hi in Image.open(p).convert("RGB").getextrema()) > 40]      # a black picture shows nothing
    return 0 if len(seen) >= 3 else 1


if __name__ == "__main__":
    sys.exit(main())
