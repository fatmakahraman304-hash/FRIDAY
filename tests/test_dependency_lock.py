"""requirements.lock pins and hashes every dependency (security audit M-10)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _name(line):
    return re.split(r"[<>=!~;\[ ]", line, maxsplit=1)[0].strip().lower().replace("_", "-")


class DependencyLock(unittest.TestCase):
    def test_every_requirement_is_pinned_with_hashes(self):
        wanted = {_name(l.partition("#")[0]) for l in (ROOT / "requirements.txt").read_text("utf-8").splitlines()
                  if l.partition("#")[0].strip()}
        lock = (ROOT / "requirements.lock").read_text("utf-8")
        entries = re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;\\]+)", lock, re.M)
        pinned = {n.lower().replace("_", "-") for n, _ in entries}
        self.assertEqual(wanted - pinned, set(), "requirements.lock'u yeniden üretin (setup.py'deki komut)")
        blocks = re.split(r"\n(?=[A-Za-z0-9_.-]+==)", lock.split("\n", 2)[2])
        for block in blocks:
            if re.match(r"[A-Za-z0-9_.-]+==", block):
                self.assertIn("--hash=sha256:", block, block.splitlines()[0])

    def test_setup_installs_with_hashes(self):
        src = (ROOT / "setup.py").read_text("utf-8")
        self.assertIn('"--require-hashes", "-r", str(lock)', src)


if __name__ == "__main__":
    unittest.main()
