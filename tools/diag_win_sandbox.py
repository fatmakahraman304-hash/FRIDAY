"""Windows sandbox start-up variants, for CI diagnostics only."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.sandbox import windows, permissions as P
lim = P.parse({})["limits"]
src = "import sys\nsys.stdout.write('alive\\n'); sys.stdout.flush()\n"
base = ["PYTHONDONTWRITEBYTECODE=1", "SystemRoot=" + os.environ.get("SystemRoot", r"C:\Windows")]
prof = base + [f"{k}={os.environ[k]}" for k in ("USERPROFILE", "LOCALAPPDATA", "TEMP", "TMP") if os.environ.get(k)]
variants = {
    "default (caps, ui limits)": (None, True, None),
    "caps, no ui limits": (prof, True, 0),
    "no caps, no ui limits": (prof, False, 0),
    "caps, all ui limits": (prof, True, 0xFF),
}
for label, (entries, caps, ui) in variants.items():
    try:
        proc = windows.start("diag", src, lim, _entries=entries, _caps=caps, _ui=ui)
        out = proc.stdout.read(100)
        proc.wait(10)
        print(label, "->", out, "exit", proc.poll(), "stderr", proc.stderr.read(400))
        proc.close()
    except Exception as exc:
        print(label, "-> FAIL", exc)
