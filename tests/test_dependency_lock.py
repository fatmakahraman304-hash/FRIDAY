"""requirements.lock pins, hashes and respects every direct dependency bound."""
import re
import unittest
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]


def _requirements():
    result = []
    for raw in (ROOT / "requirements.txt").read_text("utf-8").splitlines():
        line = raw.partition("#")[0].strip()
        if line:
            result.append(Requirement(line))
    return result


def _locked_versions():
    lock = (ROOT / "requirements.lock").read_text("utf-8")
    return {
        canonicalize_name(name): Version(version)
        for name, version in re.findall(
            r"^([A-Za-z0-9_.-]+)==([^\\s;\\\\]+)", lock, re.M
        )
    }


class DependencyLock(unittest.TestCase):
    def test_every_requirement_is_pinned_with_hashes(self):
        wanted = {canonicalize_name(req.name) for req in _requirements()}
        lock = (ROOT / "requirements.lock").read_text("utf-8")
        entries = re.findall(r"^([A-Za-z0-9_.-]+)==([^\\s;\\\\]+)", lock, re.M)
        pinned = {canonicalize_name(name) for name, _ in entries}
        self.assertEqual(
            wanted - pinned, set(),
            "requirements.lock'u yeniden üretin (setup.py'deki komut)",
        )
        blocks = re.split(r"\\n(?=[A-Za-z0-9_.-]+==)", lock.split("\\n", 2)[2])
        for block in blocks:
            if re.match(r"[A-Za-z0-9_.-]+==", block):
                self.assertRegex(block, r"--hash=sha256:[0-9a-f]{64}")

    def test_locked_versions_respect_direct_requirement_bounds(self):
        locked = _locked_versions()
        for requirement in _requirements():
            name = canonicalize_name(requirement.name)
            self.assertIn(name, locked, f"{name} requirements.lock içinde yok")
            self.assertTrue(
                requirement.specifier.contains(locked[name], prereleases=True),
                f"{name} kilit sürümü {locked[name]} şu aralığa uymuyor: "
                f"{requirement.specifier or '(sınırsız)'}",
            )

    def test_setup_installs_with_hashes(self):
        src = (ROOT / "setup.py").read_text("utf-8")
        self.assertIn('"--require-hashes", "-r", str(lock)', src)


if __name__ == "__main__":
    unittest.main()
