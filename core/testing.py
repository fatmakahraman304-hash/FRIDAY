"""Is this process a test run? (never true inside the running FRIDAY app)

Several modules refuse to open a real Chrome or announce presence while tests run. They used
to ask `"unittest" in sys.modules` — but the system audit's own component checks import
unittest.mock inside the running app, and from then on Gemini drawing silently stopped for
the whole session. A test run is recognised by its runner instead: pytest, `python -m
unittest`, or a test file run directly.
"""
from __future__ import annotations

import os
import sys


def running_tests() -> bool:
    if "pytest" in sys.modules or "_pytest" in sys.modules:
        return True
    main = sys.modules.get("__main__")
    spec = getattr(getattr(main, "__spec__", None), "name", "") or ""
    if spec.startswith("unittest"):
        return True
    path = str(getattr(main, "__file__", "") or "").replace("\\", "/")
    name = os.path.basename(path)
    return name.startswith("test_") or name == "_tests.py" or "/tests/" in path
