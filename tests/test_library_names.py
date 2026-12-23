"""What FRIDAY calls in other people's libraries is really there, in the version that is installed."""
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LibraryNames(unittest.TestCase):
    def test_every_name_exists_in_the_installed_library(self):
        done = subprocess.run([sys.executable, str(ROOT / "tools/check_library_names.py")], cwd=ROOT, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=600, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-1000:])
        self.assertIn("library modules looked at", done.stdout)
        print("\n" + done.stdout.strip().splitlines()[-1])

    def test_a_dropped_name_is_noticed(self):
        spec = importlib.util.spec_from_file_location("check_library_names", ROOT / "tools/check_library_names.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        code = ("import numpy as np\nfrom numpy import nothing_here\nfrom numpy import array\nimport os\nos.nothing\n"
                "np.linalg.norm\nnp.linalg.nothing\nnp.ndarray.nothing\nnp.pi.nothing\nif hasattr(np, \"maybe\"):\n    np.maybe\nimport not_installed_lib\nnot_installed_lib.x\n")
        self.assertEqual(tool.gone(code, {"core"}), [(2, "numpy.nothing_here"), (7, "np.linalg.nothing"), (8, "np.ndarray.nothing")])


if __name__ == "__main__":
    unittest.main()
