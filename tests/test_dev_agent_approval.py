"""The coding agent's yes is bound to folder + exact command + packages + file contents
(2026-12-22 review, P1 2.2). Each case below used to run on an earlier yes for the same folder."""
import contextlib
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock


class Approval(unittest.TestCase):
    def setUp(self):
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        from actions import dev_agent
        self.dev = dev_agent
        dev_agent._GRANTS.clear()
        self.addCleanup(dev_agent._GRANTS.clear)
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "main.py").write_text("print(1)\n", encoding="utf-8")
        self.asked = []

    def _confirm(self, answer=True):
        def request(key, title, detail, run, **kw):
            self.asked.append(detail)
            if answer:
                run()
                return "[TAM_YETKI] test"                       # behaves as an immediate yes
            return "[CONFIRMATION_PENDING] test"
        return mock.patch("core.confirm.request", side_effect=request)

    def test_same_command_same_files_is_not_asked_twice(self):
        with self._confirm():
            self.assertTrue(self.dev._approve(self.dir, [], "python main.py"))
            self.assertTrue(self.dev._approve(self.dir, [], "python main.py"))
        self.assertEqual(len(self.asked), 1)
        self.assertIn("SHA-256", self.asked[0])

    def test_a_different_command_is_asked(self):
        with self._confirm():
            self.dev._approve(self.dir, [], "python main.py")
            self.dev._approve(self.dir, [], "python main.py --sil-her-seyi")
        self.assertEqual(len(self.asked), 2)

    def test_a_new_package_is_asked(self):
        with self._confirm():
            self.dev._approve(self.dir, ["requests"], "")
            self.dev._approve(self.dir, ["requests"], "")
            self.dev._approve(self.dir, ["requests", "evil-pkg"], "")
        self.assertEqual(len(self.asked), 2)

    def test_a_file_changed_after_the_yes_is_asked(self):
        with self._confirm():
            self.dev._approve(self.dir, [], "python main.py")
            (self.dir / "main.py").write_text("import os; os.remove('x')\n", encoding="utf-8")
            self.dev._approve(self.dir, [], "python main.py")
        self.assertEqual(len(self.asked), 2)

    def test_the_agents_own_fix_is_covered_for_a_while(self):
        with self._confirm():
            self.dev._approve(self.dir, [], "python main.py")
            (self.dir / "main.py").write_text("print(2)\n", encoding="utf-8")
            self.dev._agent_wrote(self.dir)                     # the agent fixed it itself
            self.dev._approve(self.dir, [], "python main.py")
        self.assertEqual(len(self.asked), 1)

    def test_the_fix_lease_ends(self):
        with self._confirm():
            self.dev._approve(self.dir, [], "python main.py")
            for g in self.dev._GRANTS:
                g.until = time.monotonic() - 1
            (self.dir / "main.py").write_text("print(3)\n", encoding="utf-8")
            self.dev._agent_wrote(self.dir)
            self.dev._approve(self.dir, [], "python main.py")
        self.assertEqual(len(self.asked), 2)

    def test_no_yes_means_no_grant(self):
        with self._confirm(answer=False), mock.patch.object(self.dev, "_APPROVAL_SECONDS", 0.05):
            self.assertFalse(self.dev._approve(self.dir, [], "python main.py"))
        self.assertEqual(self.dev._GRANTS, [])


if __name__ == "__main__":
    unittest.main()
