"""No signature before the same commit is green on Windows, security and the dependency lock
(2026-12-22 review, P1 2.3)."""
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows"


def load(name):
    doc = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
    return doc, doc.get("on", doc.get(True))           # YAML 1.1 reads the key `on` as True


class Gate(unittest.TestCase):
    def test_sign_waits_for_windows_security_and_lock(self):
        doc, _ = load("release-sign.yml")
        jobs = doc["jobs"]
        needs = jobs["sign"]["needs"]
        self.assertEqual(set(needs), {"build", "windows", "security", "lock"})
        self.assertEqual(jobs["windows"]["uses"], "./.github/workflows/windows-full.yml")
        self.assertEqual(jobs["security"]["uses"], "./.github/workflows/stability-security.yml")
        self.assertEqual(jobs["lock"]["uses"], "./.github/workflows/dependency-lock.yml")
        # a gate job that could be skipped or allowed to fail would not be a gate
        for name in ("windows", "security", "lock"):
            self.assertNotIn("if", jobs[name])
            self.assertNotIn("continue-on-error", jobs[name])
        self.assertNotIn("always()", str(jobs["sign"].get("if", "")))

    def test_owner_review_stays(self):
        doc, _ = load("release-sign.yml")
        self.assertEqual(doc["jobs"]["sign"]["environment"], "friday-release")

    def test_called_workflows_are_reusable(self):
        for name in ("windows-full.yml", "stability-security.yml", "dependency-lock.yml"):
            _doc, on = load(name)
            with self.subTest(name):
                self.assertIn("workflow_call", on)

    def test_called_workflows_still_guard_main(self):
        for name in ("stability-security.yml", "dependency-lock.yml"):
            _doc, on = load(name)
            self.assertIn("push", on, name)
        self.assertEqual(load("release-sign.yml")[1]["push"], {"branches": ["main"]})      # it calls windows-full on every push: once is enough

    def test_every_part_of_the_windows_tests_runs_and_counts(self):
        job = load("windows-full.yml")[0]["jobs"]["windows"]
        parts = job["strategy"]["matrix"]["part"]
        self.assertEqual(parts, list(range(1, len(parts) + 1)))
        self.assertNotIn("continue-on-error", str(job))
        self.assertIn("run_parts.py --part ${{ matrix.part }} --of ${{ strategy.job-total }}", str(job))


class UpdateScreen(unittest.TestCase):
    def test_checks_are_read_from_the_signing_run(self):
        from core import release_approval as ra
        jobs = {"jobs": [{"name": "build", "conclusion": "success"},
                         {"name": "windows / windows", "conclusion": "success"},
                         {"name": "security / security (ubuntu-latest)", "conclusion": "failure"},
                         {"name": "lock / lock", "conclusion": None}]}
        with mock.patch.object(ra, "_call", return_value=jobs):
            got = ra.checks(5)
        self.assertEqual([c["state"] for c in got], ["geçti", "kaldı", "sürüyor"])

    def test_approval_window_lists_the_tests(self):
        src = (ROOT / "gui" / "window.py").read_text(encoding="utf-8")
        self.assertIn("Bu commit'in testleri", src)


if __name__ == "__main__":
    unittest.main()
