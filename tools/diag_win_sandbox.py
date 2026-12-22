"""Windows sandbox start-up variants, for CI diagnostics only."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.sandbox import windows, permissions as P
lim = P.parse({})["limits"]
src = "import sys\nsys.stdout.write('alive\\n'); sys.stdout.flush()\n"
base = ["PYTHONDONTWRITEBYTECODE=1", "SystemRoot=" + os.environ.get("SystemRoot", r"C:\Windows")]
prof = base + [f"{k}={os.environ[k]}" for k in ("USERPROFILE", "LOCALAPPDATA", "TEMP", "TMP") if os.environ.get(k)]
prof = base + [f"{k}={os.environ[k]}" for k in ("USERPROFILE", "LOCALAPPDATA", "TEMP", "TMP") if os.environ.get(k)]
import subprocess
rt = windows.ensure_runtime()
r = subprocess.run([str(rt / "python.exe"), "-I", "-S", "-B", "-c", "print('runtime ok')"], capture_output=True, text=True, encoding="utf-8", errors="replace")
print("plain runtime ->", r.returncode, r.stdout.strip(), r.stderr[-300:])
variants = {
    "no caps, no job, no policy": dict(_entries=prof, _caps=False, _ui=0, _job=False, _policy=False),
    "no caps, job, no policy": dict(_entries=prof, _caps=False, _ui=0, _job=True, _policy=False),
    "no caps, no job, policy": dict(_entries=prof, _caps=False, _ui=0, _job=False, _policy=True),
    "caps, no job, no policy": dict(_entries=prof, _caps=True, _ui=0, _job=False, _policy=False),
    "default": dict(),
}
for label, kw in variants.items():
    try:
        proc = windows.start("diag", src, lim, **kw)
        out = proc.stdout.read(100)
        proc.wait(10)
        print(label, "->", out, "exit", proc.poll(), "stderr", proc.stderr.read(400))
        proc.close()
    except Exception as exc:
        print(label, "-> FAIL", exc)
