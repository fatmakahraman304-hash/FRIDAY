"""FRIDAY's tests, all in one go or as one of several equal parts on different computers.

  python tools/run_tests.py                     every test, here
  python tools/run_tests.py --part 3 --of 8     the third of eight parts

Nothing is chosen by hand: every test unittest finds under tests/ is in exactly one part (tests/test_run_tests.py proves it), so
eight green parts say what one green run of all of them says. The tests of a class stay together, for they share what the class
set up. SECONDS holds how long the slow classes take on GitHub's Windows; it only spreads the work evenly. A class that is not
in it, or whose time has changed, is still run.
"""
from __future__ import annotations

import argparse
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECONDS: dict[str, float] = {}
TOGETHER = {"test_feature_catalog.Catalog": "test_trials.Runs"}      # both ask for the same minutes-long trials; in one process they are run once
A_TEST = 0.15                                  # what a test takes that is not in SECONDS


def cases(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from cases(t)
        else:
            yield t


def unit(test) -> str:
    """What stays together: "test_trials.Runs". A file that could not be imported is a unit too, and fails in its part."""
    kind = type(test)
    if kind.__module__.startswith("unittest."):
        return test.id()
    name = f"{kind.__module__.removeprefix('tests.')}.{kind.__qualname__}"
    return TOGETHER.get(name, name)


def share(sizes: dict[str, int], parts: int) -> list[list[str]]:
    """{unit: number of tests} → the units of each part. The longest first, each to the part with the least work; the same on every computer."""
    cost = {u: SECONDS.get(u, n * A_TEST) for u, n in sizes.items()}
    out, load = [[] for _ in range(parts)], [0.0] * parts
    for u in sorted(cost, key=lambda u: (-cost[u], u)):
        at = min(range(parts), key=lambda i: (load[i], i))
        out[at].append(u)
        load[at] += cost[u]
    return out


def find() -> dict[str, list]:
    found: dict[str, list] = {}
    for t in cases(unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))):
        found.setdefault(unit(t), []).append(t)
    return found


class Timed(unittest.TextTestResult):
    """Remembers how long each class took, set-up included."""
    spent: dict[str, float] = {}
    _at = None

    def stopTest(self, test):                             # noqa: N802 - unittest's name
        super().stopTest(test)
        now = time.monotonic()
        self.spent[unit(test)] = self.spent.get(unit(test), 0.0) + now - Timed._at
        Timed._at = now


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--part", type=int, default=1)
    ap.add_argument("--of", type=int, default=1)
    a = ap.parse_args(argv)
    if not 1 <= a.part <= a.of:
        ap.error("--part must be between 1 and --of")
    sys.path.insert(0, str(ROOT))
    found = find()
    mine = set(share({u: len(t) for u, t in found.items()}, a.of)[a.part - 1])
    suite = unittest.TestSuite(unittest.TestSuite(tests) for u, tests in found.items() if u in mine)      # in the order they were found
    print(f"Part {a.part} of {a.of}: {suite.countTestCases()} of {sum(map(len, found.values()))} tests", flush=True)
    Timed._at = time.monotonic()
    result = unittest.TextTestRunner(resultclass=Timed).run(suite)
    print("Slowest:")
    for u, s in sorted(Timed.spent.items(), key=lambda x: -x[1])[:40]:
        if s >= 2:
            print(f"  TIME {s:7.1f} {u}")
    sys.stdout.flush()
    if not result.testsRun:
        print("No test was run.")
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
