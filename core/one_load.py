"""One tool file, one module, whole or not at all — however many threads ask for it at the same moment.

The voice session, the audit's checks and the panels all look the tools up. Python's own import waits until a module another
thread is loading is ready; loading a file by hand does not, and whoever came second got a module without its declaration.
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = threading.RLock()          # hand-loaded files (another folder, or changed on disk): one at a time


def _same(module, path: Path) -> bool:
    where = getattr(module, "__file__", None)
    return bool(where) and Path(where).resolve() == path.resolve()


def _stamp(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_mtime_ns, st.st_size


def load(module_name: str, path: Path, reload_changed: bool = True):
    """The module of this very file: the one in use, or a fresh one when the file changed since. Raises what the file raises.
    reload_changed=False keeps whatever is in use (actions: the rest of the app holds their functions)."""
    with LOCK:
        now, module = _stamp(path), sys.modules.get(module_name)
        ours = path.resolve() == (ROOT / Path(*module_name.split("."))).with_suffix(".py")
        if module is not None and (not reload_changed or (_same(module, path) and getattr(module, "_friday_stamp", now) == now)):
            if ours:
                module = importlib.import_module(module_name)          # waits when another thread is still loading it
            if reload_changed:
                module._friday_stamp = now
            return module
        if ours and module is None:
            module = importlib.import_module(module_name)
        else:
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                raise ImportError("Python cannot load it")
            module = sys.modules[module_name] = importlib.util.module_from_spec(spec)      # known before it runs: it may ask for itself
            try:
                spec.loader.exec_module(module)
            except BaseException:
                sys.modules.pop(module_name, None)
                raise
        module._friday_stamp = now
        return module
