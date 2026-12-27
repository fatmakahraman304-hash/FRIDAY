"""tests/run_parts.py: shared out over several computers, no test is lost and none runs twice; a red one makes its part red."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import run_parts  # noqa: E402


class Parts(unittest.TestCase):
    def test_every_test_is_in_exactly_one_part(self):
        code = ("import sys; sys.path.insert(0, 'tests'); import run_parts as r\n"
                "f = r.find(); all_ = [u for p in r.share({u: len(t) for u, t in f.items()}, 10) for u in p]\n"
                "whole = sum(1 for _ in r.cases(__import__('unittest').defaultTestLoader.discover('tests', top_level_dir='.')))\n"
                "print('SAID', sorted(all_) == sorted(f), whole == sum(map(len, f.values())), whole > 2500, [u for u in r.SECONDS if u not in f])")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8"), timeout=300)
        self.assertIn("SAID True True True []", out.stdout, out.stderr[-2000:])

    def test_the_run_is_known_as_a_test_run(self):
        """Else tests open the owner's real Chrome and announce themselves."""
        code = "import sys\nfrom core import testing\nm = type(sys)('__main__'); m.__file__ = r'%s'; sys.modules['__main__'] = m\nprint(testing.running_tests())"
        out = subprocess.run([sys.executable, "-c", code % (ROOT / "tests" / "run_parts.py")], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "True", out.stderr[-500:])

    def test_the_work_is_spread_and_the_same_everywhere(self):
        sizes = {f"m{i}.C": 1 + i % 7 for i in range(100)}
        parts = run_parts.share(sizes, 8)
        self.assertEqual(parts, run_parts.share(dict(reversed(sizes.items())), 8))
        loads = [sum(sizes[u] for u in p) for p in parts]
        self.assertLessEqual(max(loads) - min(loads), 7)

    def test_a_red_test_and_a_broken_file_make_the_run_red(self):
        for text, code in (("def test_a(self): pass", 0), ("def test_a(self): self.fail()", 1), ("import nothing_like_this", 1)):
            with self.subTest(text), tempfile.TemporaryDirectory() as d:
                (Path(d) / "tests").mkdir()
                (Path(d) / "tests" / "__init__.py").write_text("")
                (Path(d) / "tests" / "test_x.py").write_text(f"import unittest\nclass X(unittest.TestCase):\n    {text}\n")
                (Path(d) / "tests" / "run_parts.py").write_bytes((ROOT / "tests" / "run_parts.py").read_bytes())
                r = subprocess.run([sys.executable, "tests/run_parts.py"], cwd=d, capture_output=True, timeout=60)
                self.assertEqual(r.returncode, code, r.stderr[-800:])


if __name__ == "__main__":
    unittest.main()
