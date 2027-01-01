"""Installing a missing Python package: only one FRIDAY itself depends on (requirements.txt), and only after the owner says yes."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from typing import Callable

from core.swallowed import note as _swallowed


def _pip(package: str, log: Callable | None = None, extra_packages: tuple[str, ...] = ()) -> bool:
    say = log or (lambda _line: None)
    say(f"SYS: {package} kuruluyor…")
    command = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", package, *extra_packages]
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        why = done.stderr.strip()[:140] if done.returncode else ""
        failed = done.returncode != 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        failed, why = True, type(exc).__name__
    if failed:
        say(f"ERR: {package} kurulamadı: {why}")
    return not failed


# ── Missing packages found while working ──────────────────────────────────
# A tool that fails because a library is missing says "pip install X". FRIDAY
# offers to install it — but only a package FRIDAY itself depends on (requirements.txt): a tool result is text, and text must never be able
# to make the assistant install an arbitrary package.

def known_packages() -> set[str]:
    import re
    from pathlib import Path
    names = {"mediapipe", "openwakeword"}                 # asked for by Holo Masa and "Hey FRIDAY" when first used
    try:
        req = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text(encoding="utf-8")
        for line in req.splitlines():
            m = re.match(r"\s*([A-Za-z0-9_.\-\[\]]+)", line.split("#")[0])
            if m:
                names.add(m.group(1))
    except OSError as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return {_base(n) for n in names}


def _base(pkg: str) -> str:
    import re
    return re.split(r"[<>=!~\[ ]", pkg.strip().lower(), maxsplit=1)[0].replace("_", "-")


def missing_package(text: str) -> str:
    """The package a tool result asks for ('pip install pyautogui'), if FRIDAY may install it; else ''."""
    import re
    m = re.search(r"pip install ([A-Za-z0-9_.\-\[\]<>=]+)", str(text or ""))
    if not m:
        return ""
    pkg = m.group(1).strip(".,;:'\"")
    return pkg if _base(pkg) in known_packages() else ""


def allowed(pkg: str) -> bool:
    """Is this one of FRIDAY's own dependencies (the only packages it may install)?"""
    return _base(pkg) in known_packages()


def install(pkg: str, log: Callable | None = None) -> tuple[bool, str]:
    if _base(pkg) not in known_packages():
        return False, f"'{pkg}' FRIDAY'ın kendi paketlerinden değil; güvenlik için kurmuyorum."
    ok = _pip(pkg, log)
    importlib.invalidate_caches()
    return ok, (f"'{pkg}' kuruldu." if ok else f"'{pkg}' kurulamadı (pip hata verdi).")
