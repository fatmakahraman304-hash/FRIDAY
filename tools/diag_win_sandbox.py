"""Windows sandbox start-up variants, for CI diagnostics only."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.sandbox import windows, permissions as P
lim = P.parse({})["limits"]
src = "import sys\nsys.stdout.write('alive\\n'); sys.stdout.flush()\n"
base = ["PYTHONDONTWRITEBYTECODE=1", "SystemRoot=" + os.environ.get("SystemRoot", r"C:\Windows")]
variants = {
    "inherit-env, caps": (None, True),
    "minimal, caps": (base, True),
    "minimal+profile, caps": (base + ["USERPROFILE=" + os.environ.get("USERPROFILE", ""), "TEMP=" + os.environ.get("TEMP", ""),
                                      "LOCALAPPDATA=" + os.environ.get("LOCALAPPDATA", "")], True),
    "minimal, no caps": (base, False),
}
for label, (entries, caps) in variants.items():
    try:
        proc = windows.start("diag", src, lim, _entries=entries if entries is not None else [], _caps=caps) if entries is not None else None
        if entries is None:
            proc = windows.start("diag", src, lim, _entries=[], _caps=caps)
        out = proc.stdout.read(100)
        proc.wait(10)
        print(label, "->", out, "exit", proc.poll(), "stderr", proc.stderr.read(400))
        proc.close()
    except Exception as exc:
        print(label, "-> FAIL", exc)
