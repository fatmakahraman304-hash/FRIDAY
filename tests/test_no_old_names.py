"""No name FRIDAY had before stands anywhere in the project: not in a line, not in a file's name (user, 1.1.2027).

The words themselves are not written here either, only their digests.
"""
import hashlib
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GONE = {"1063854bbf5155bc", "ba6bfacdaa194d04", "03c89ce8d8791b5d"}
# CamelCase, snake_case and words written together with others: every run of one case is a word of its own
WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def old_words(text):
    return {w for w in set(WORD.findall(text)) if hashlib.sha256(w.lower().encode()).hexdigest()[:16] in GONE}


class NoOldNames(unittest.TestCase):
    def test_nowhere(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()
        self.assertGreater(len(files), 500)
        bad = []
        for rel in files:
            if old_words(rel):
                bad.append(rel)
            try:
                text = (ROOT / rel).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if old_words(text):
                bad += [f"{rel}:{n}" for n, line in enumerate(text.splitlines(), 1) if old_words(line)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
