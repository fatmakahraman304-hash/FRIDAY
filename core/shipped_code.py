"""Which code files FRIDAY ships — the only ones it runs inside its own process.

Any other .py that appears in plugins/ or actions/ (a tool the coding agent wrote there before
learned tools were sandboxed, a file someone dropped in) is NOT imported. A stray plugin is moved
to the user plugin store as a learned tool awaiting the user's approval, so it can only ever run
inside the sandbox (core/sandbox). The lists are plugins/_shipped.txt and actions/_shipped.txt;
tests/test_learned_tools_sandbox.py keeps them equal to the files in the repository, so a new
built-in tool has to be added there on purpose.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def shipped(folder: Path) -> set[str] | None:
    """File names shipped in this folder, or None when the folder has no list (a test folder)."""
    lst = Path(folder) / "_shipped.txt"
    try:
        return {line.strip() for line in lst.read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return None


def is_shipped(path: Path) -> bool:
    names = shipped(Path(path).parent)
    return names is not None and Path(path).name in names


def strays(folder: Path) -> list[Path]:
    """Python files in a shipped folder that FRIDAY did not ship (helpers starting with _ excluded)."""
    names = shipped(folder)
    if names is None:
        return []
    return sorted(p for p in Path(folder).glob("*.py") if not p.name.startswith("_") and p.name not in names)
