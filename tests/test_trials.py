"""The audit really tries the features (core/trials): each one alone in a copy of FRIDAY, with the internet closed."""
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from core import feature_catalog as fc
from core import trials

ROOT = Path(__file__).resolve().parent.parent
# nothing to try without the thing itself: an account, a program, a shipped file — said as such in the audit
ONLY_CONNECTED = {"Telefonda su terazisi", "Cihaz hesabı", "Tuya / Smart Life", "AutoCAD programı", "Photoshop programı", "Blender programı"}


class Catalog(unittest.TestCase):
    def test_every_feature_is_tried_or_says_why_not(self):
        plain = [t for _l, _s, feats in fc.CATALOG for t, checks in feats
                 if not any(c.split(":")[0] in ("run", "try", "live") for c in checks) and t not in ONLY_CONNECTED]
        self.assertEqual(plain, [])

    def test_names_match(self):
        titles = {t for _l, _s, feats in fc.CATALOG for t, _c in feats}
        self.assertEqual([k for k in fc.TRIED_BY if k not in titles], [])
        used = {c[4:] for v in fc.TRIED_BY.values() for c in v if c.startswith("try:")}
        self.assertEqual(used, set(trials.load()))
        src = "".join((ROOT / "core" / f).read_text(encoding="utf-8") for f in ("function_tests_real.py", "function_tests_session.py", "function_tests.py"))
        for v in fc.TRIED_BY.values():
            for c in v:
                if c.startswith("live:"):
                    self.assertIn(c[5:], src.replace('\\"', '"'))


class Runs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {p: p.stat().st_mtime_ns for d in ("config", "memory") for p in (ROOT / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        cls.got = trials.outcomes(parts=min(3, os.cpu_count() or 1))          # the way the audit runs them: side by side, and once for everyone who asks

    def test_all_pass(self):
        bad = {n: r["detail"] for n, r in self.got.items() if r["ok"] is False}
        self.assertEqual(bad, {})
        self.assertGreater(len(self.got), 90)

    def test_everything_there_is_was_tried(self):
        """A new tool, a new thing a tool can do or a new code file needs a trial (or an honest reason in audit_cover.NOT_HERE)."""
        from core import audit_cover
        row = self.got[trials.COVER]
        got = audit_cover.measure(row)
        self.assertEqual(got["missing"], [], "no trial uses these")
        if got["measured"]:
            self.assertEqual(got["idle"], [], "no trial runs these files")
            self.assertGreater(got["functions"] / got["functions_all"], 0.5)
        ok, text = audit_cover.verdict(row)
        self.assertTrue(ok, text)

    def test_the_users_files_are_not_touched(self):
        after = {p: p.stat().st_mtime_ns for d in ("config", "memory") for p in (ROOT / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        self.assertEqual(after, self.before)

    def test_what_stood_in_is_said(self):
        with mock.patch.object(trials, "outcomes", return_value={"x": {"ok": True, "detail": "tamam", "fake": "sahte TV"}, "y": {"ok": None, "detail": "yok", "fake": ""}}), \
                mock.patch.dict(os.environ):
            os.environ.pop("FRIDAY_SELF_TEST", None)
            self.assertEqual(trials.outcome("x"), (True, "tamam [sahte TV ile]"))
            self.assertIsNone(trials.outcome("y")[0])
            self.assertFalse(trials.outcome("hiç koşmadı")[0])


class Closed(unittest.TestCase):
    def test_there_is_no_way_out(self):
        """In a trial process neither an address nor a name outside this computer can be reached."""
        import subprocess
        import sys
        code = ("from core import trials; trials._guard()\nimport socket\n"
                "for f in (lambda: socket.create_connection(('1.1.1.1', 443), 2), lambda: socket.create_connection(('example.com', 80), 2)):\n"
                "    try:\n        f(); print('OUT')\n    except OSError as e:\n        print('closed' if 'internet kapalı' in str(e) else e)\n")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, errors="replace", encoding="utf-8",
                             env=dict(os.environ, PYTHONIOENCODING="utf-8", FRIDAY_TRIAL="1")).stdout
        self.assertEqual(re.findall(r"\S+", out), ["closed", "closed"])

    def test_a_dead_run_is_a_failure_not_silence(self):
        with mock.patch.object(trials.subprocess, "run", side_effect=OSError("pythonw yok")):
            got = trials.run(["todo"])
        self.assertFalse(got["*"]["ok"])
        self.assertIn("pythonw yok", got["*"]["detail"])


if __name__ == "__main__":
    unittest.main()
