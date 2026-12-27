"""Checks of the system audit that compute for seconds on end, each in a process of its own (core/system_audit._apart).

    python -m core.audit_apart <module> <function>     →  one line of JSON: [status, detail, fix]
"""
from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Only these: nothing of theirs needs FRIDAY's window or her running session.
MAY = {"core.system_audit": ("code_compile", "chat_lines", "code_hints"),
       "core.function_tests_real": ("t_architect", "t_architect_shapes", "t_arch_project")}
MARK = "DENETIM-SONUC "


def run(module: str, name: str, timeout: float = 420) -> tuple[str, str, str]:
    if name not in MAY.get(module, ()):
        raise ValueError(f"{module}.{name}")
    from core import audit_mode
    from core.self_tests import _HIDE, console_python
    out = audit_mode.child([console_python(), "-X", "utf8", "-m", "core.audit_apart", module, name], cwd=str(ROOT), timeout=timeout,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=-3, **_HIDE)
    line = next((x for x in reversed((out.stdout or "").splitlines()) if x.startswith(MARK)), "")
    if not line:
        last = ((out.stderr or "").strip().splitlines() or [f"kod {out.returncode}"])[-1]
        raise RuntimeError(f"ayrı süreç cevap vermedi: {last[:160]}")
    status, detail, fix = json.loads(line[len(MARK):])
    return status, detail, fix


def main(argv: list[str]) -> int:
    module, name = argv
    if name not in MAY.get(module, ()):
        return 2
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from core import audit_mode
    with audit_mode.running():                              # its questions are the audit's own, as in FRIDAY herself
        got = getattr(importlib.import_module(module), name)()
    print(MARK + json.dumps(list(got), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
