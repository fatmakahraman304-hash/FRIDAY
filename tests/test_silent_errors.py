"""Swallowed errors may not grow (security audit L-5).

`except ...: pass` hides disk-full, permission and network failures. The codebase had 368 of
(the strict "except: pass" form; 460 counting every handler that only passes) when this was written; removing them one by one is ongoing work. This ratchet makes sure
no NEW one is added: a new handler must at least log what it caught. When you remove some,
lower BASELINE to the new count.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRS = ("core", "plugins", "actions", "gui", "dashboard", "memory", "providers")
BASELINE = 460


def count() -> int:
    files = [p for d in DIRS for p in (ROOT / d).rglob("*.py")] + [ROOT / "main.py", ROOT / "ui.py"]
    n = 0
    for p in files:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        for i, line in enumerate(lines[:-1]):
            if re.match(r"\s+except\b[^:]*:\s*$", line) and re.match(r"\s+pass\s*$", lines[i + 1]):
                n += 1
            elif re.match(r"\s+except\b[^:]*:\s*pass\s*$", line):
                n += 1
    return n


class SilentErrors(unittest.TestCase):
    def test_no_new_swallowed_errors(self):
        found = count()
        self.assertLessEqual(found, BASELINE, f"{found - BASELINE} yeni 'except: pass' eklenmiş; hatayı günlüğe yazın")


if __name__ == "__main__":
    print(count())
