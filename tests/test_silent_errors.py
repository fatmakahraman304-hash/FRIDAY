"""Swallowed errors stay written down (security audit L-5).

`except ...: pass` hid disk-full, permission and network failures. All 476 such handlers in
FRIDAY's own process now call core.swallowed.note(), which writes one rate-limited line to the
log. Blender-side files print the same line to Blender's output; the one left is in the sandbox worker,
whose output is not kept. No new silent handler may be added.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRS = ("core", "code_chat", "plugins", "actions", "gui", "dashboard", "memory", "providers")
BASELINE = 1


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
    def test_note_writes_once_per_place_and_never_raises(self):
        import contextlib, io
        from core import swallowed
        swallowed._seen.clear()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            for _ in range(5):
                swallowed.note(OSError(28, "No space left on device"))
            swallowed.note(None)
        lines = buf.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("OSError", lines[0])
        self.assertIn("test_silent_errors.py", lines[0])

    def test_no_new_swallowed_errors(self):
        found = count()
        self.assertLessEqual(found, BASELINE, f"{found - BASELINE} yeni 'except: pass' eklenmiş; hatayı günlüğe yazın")


if __name__ == "__main__":
    print(count())
