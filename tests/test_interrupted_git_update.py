"""The laptop goes off in the middle of an update. Found 2026-12-23 by killing the real updater again and again: nothing had
been changed yet, and still FRIDAY refused to open, refused to retry and refused --recover."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import app_updater as u, startup_guard

ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.test", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.test"}


class Interrupted(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "friday"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.put({"main.py": "eski\n" * 50, "core/a.py": "a = 1\n", "gidecek.py": "x\n", "ayni.py": "ayni\n"})
        self.before = self.commit()
        self.put({"main.py": "yeni\n" * 60, "core/a.py": "a = 2\n", "core/yeni dosya.py": "yepyeni\n" * 20})
        (self.root / "gidecek.py").unlink()
        self.after = self.commit()
        self.git("reset", "-q", "--hard", self.before)
        self.git("branch", "aether-backup/1", self.before)
        (self.root / "notlarim.txt").write_text("benim", encoding="utf-8")
        self.marker = self.root / ".aether-update.lock"

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True, text=True, env=ENV).stdout.strip()

    def put(self, files):
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(text.encode())

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")

    def record(self):
        self.marker.write_bytes(u._GIT_MARKER + json.dumps({"branch": "main", "before": self.before, "after": self.after, "backup": "aether-backup/1"}).encode())

    def recover(self):
        return u._recover_transaction(self.root, self.marker, self.marker.read_bytes(), lambda _m: None)

    def is_old_version(self):
        self.assertEqual(self.git("rev-parse", "HEAD"), self.before)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        self.assertFalse((self.root / "core/yeni dosya.py").exists())
        self.assertEqual((self.root / "main.py").read_text(), "eski\n" * 50)
        self.assertEqual((self.root / "notlarim.txt").read_text(encoding="utf-8"), "benim")
        self.assertFalse(self.marker.exists())
        self.assertFalse((self.root / ".git/index.lock").exists())

    def half_way(self):
        self.record()
        self.put({"core/a.py": "a = 2\n", "core/yeni dosya.py": "yepyeni\n" * 7 + "yep", "main.py": ""})
        (self.root / "gidecek.py").unlink()
        (self.root / ".git/index.lock").write_bytes(b"")

    def test_stopped_before_anything_was_written(self):
        self.record()
        changed, said = self.recover()
        self.assertFalse(changed)
        self.assertIn("yeniden deneyebilirsin", said)
        self.is_old_version()

    def test_stopped_between_the_files(self):
        self.half_way()
        self.recover()
        self.is_old_version()

    def test_friday_opens_by_itself_afterwards(self):
        for state in (self.half_way, lambda: self.marker.write_bytes(b"AETHER/1 applying")):
            state()
            self.assertTrue(startup_guard.ensure_safe_startup(self.root))
            self.is_old_version()
            self.assertFalse(startup_guard.ensure_safe_startup(self.root))

    def test_the_next_press_of_the_button_works(self):
        self.half_way()
        real = u._git

        def git(root, *a):
            if a[0] == "fetch":
                a = ("fetch", "-q", ".", self.after)
            return real(root, *a)
        with mock.patch.object(u, "_git", git), mock.patch.object(u, "_verified_release", return_value=(None, None)), \
                mock.patch.object(u, "_publisher_files", return_value=None), mock.patch.object(u, "_needs_dependency_install", return_value=False):
            self.put({"requirements.txt": ""})
            self.assertFalse(u.update(self.root)[0])                 # tidied up, and says so
            self.assertEqual(self.git("rev-parse", "HEAD"), self.before)

    def test_somebodys_edit_is_never_undone(self):
        for name, text in (("core/a.py", "a = 1  # benim\n"), ("core/yeni dosya.py", "bambaşka\n"), ("ayni.py", "benim\n")):
            with self.subTest(name):
                self.half_way()
                self.put({name: text})
                kept = {p: p.read_bytes() for p in self.root.rglob("*.py")}
                with self.assertRaises(u._RecoveryRequired):
                    self.recover()
                self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*.py")}, kept)
                self.assertTrue(self.marker.exists() and (self.root / ".git/index.lock").exists())
                (self.root / ".git/index.lock").unlink()
                self.git("reset", "-q", "--hard", self.before)
                (self.root / "core/yeni dosya.py").unlink(missing_ok=True)

    def test_a_git_job_older_than_the_update_is_left_alone(self):
        self.half_way()
        old = time.time() - 600
        os.utime(self.root / ".git/index.lock", (old, old))
        with self.assertRaises(u._RecoveryRequired):
            self.recover()
        self.assertTrue((self.root / ".git/index.lock").exists())

    def test_windows_line_ends_are_no_edit(self):
        self.half_way()
        self.put({"core/a.py": "a = 2\r\n"})
        self.recover()
        self.is_old_version()

    def test_edits_that_were_being_set_aside_are_named(self):
        self.put({"ayni.py": "benim\n"})
        self.git("stash", "push", "-m", "friday-update 2026-12-23 10:00:00")
        self.marker.write_bytes(b"AETHER/1 applying")
        self.assertIn("friday-update", self.recover()[1])
        self.assertIn("friday-update", self.git("stash", "list"))
        self.marker.write_bytes(b"AETHER/1 applying")
        (self.root / ".git/index.lock").write_bytes(b"")
        with self.assertRaises(u._RecoveryRequired):
            self.recover()

    def test_a_finished_update_is_still_confirmed(self):
        self.git("merge", "-q", "--ff-only", self.after)
        self.record()
        self.assertTrue(self.recover()[0])
        self.assertFalse(self.marker.exists())


if __name__ == "__main__":
    unittest.main()
