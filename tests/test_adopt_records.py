"""The records of a version that kept them under another name go on under FRIDAY's: nothing in them is lost, a stopped update is still finished."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import app_updater as u
from core import boot_watch, adopt_records, startup_guard


class CarryOver(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def under_another_name(self):
        """As the version before would have left them."""
        for p in list(self.root.iterdir()):
            if p.name.startswith((".friday-update", ".friday-backups")):
                data = p.read_bytes() if p.name.endswith(".lock") else None
                p.rename(p.with_name(p.name.replace("friday", "onceki")))
                if data is not None:
                    (self.root / ".onceki-update.lock").write_bytes(data.replace(b"FRIDAY/", b"ONCEKI/", 1))

    def installed(self):
        for sha, text in (("a" * 40, b"1"), ("b" * 40, b"2")):
            u._apply_zip(self.root, {"main.py": text}, sha, "main", marker=self.root / ".friday-update.lock")
            (self.root / ".friday-update.lock").unlink()
            boot_watch._write(self.root / boot_watch.HISTORY, [{"at": 1, "before": "a" * 40, "after": "b" * 40, "state": "new"}])

    def names(self):
        return sorted(p.name for p in self.root.iterdir())

    def test_what_is_installed_stays_known(self):
        self.installed()
        before = {n: (self.root / n).read_bytes() for n in (".friday-update.json", ".friday-update-history.json")}
        (self.root / ".friday-update.guard").touch()
        self.under_another_name()
        self.assertIsNone(startup_guard.ensure_safe_startup(self.root))
        self.assertEqual(self.names(), [".friday-backups", ".friday-update-history.json", ".friday-update.json", "main.py"])
        self.assertEqual({n: (self.root / n).read_bytes() for n in before}, before)
        self.assertEqual(adopt_records.records(self.root), [])
        u.rollback_zip(self.root, lambda _m: None)                     # its backup still belongs to it
        self.assertEqual((self.root / "main.py").read_bytes(), b"1")

    def stopped(self):
        self.installed()
        real = u.os.replace

        def stop(src, dst):
            real(src, dst)
            if Path(dst).name == "main.py":
                raise KeyboardInterrupt
        with patch.object(u.os, "replace", side_effect=stop), self.assertRaises(KeyboardInterrupt):
            u._apply_zip(self.root, {"main.py": b"3", "z.py": b"z"}, "c" * 40, "main", marker=self.root / ".friday-update.lock")
        self.assertEqual((self.root / "main.py").read_bytes(), b"3")
        self.under_another_name()

    def test_a_stopped_update_is_put_back(self):
        self.stopped()
        self.assertTrue(startup_guard.ensure_safe_startup(self.root))
        self.assertEqual((self.root / "main.py").read_bytes(), b"2")
        self.assertEqual(json.loads((self.root / ".friday-update.json").read_bytes())["sha"], "b" * 40)
        self.assertFalse(any("onceki" in n or n.endswith(".lock") for n in self.names()), self.names())

    def test_also_when_the_start_up_check_is_still_the_one_before(self):
        self.stopped()
        marker = self.root / ".onceki-update.lock"
        u._recover_transaction(self.root, marker, marker.read_bytes(), lambda _m: None)
        self.assertEqual((self.root / "main.py").read_bytes(), b"2")
        self.assertFalse(any("onceki" in n for n in self.names()), self.names())

    def test_nothing_moves_while_another_one_updates(self):
        self.installed()
        self.under_another_name()
        before = self.names()
        code = ("import sys,os\nh=open(sys.argv[1],'a+b')\nh.seek(0)\n"
                "if os.name=='nt':\n import msvcrt; msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)\n"
                "else:\n import fcntl; fcntl.flock(h, fcntl.LOCK_EX)\nprint('held', flush=True)\nsys.stdin.read()")
        other = subprocess.Popen([__import__("sys").executable, "-c", code, str(self.root / ".onceki-update.guard")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(other.stdout.close)
        other.stdout.readline()
        with self.assertRaises(RuntimeError):
            startup_guard.ensure_safe_startup(self.root)
        self.assertEqual(self.names(), sorted([*before, ".onceki-update.guard"]))
        other.communicate()
        self.assertEqual(len(adopt_records.records(self.root)), 4)

    def test_his_own_files_are_not_touched(self):
        for n in (".site-update.json.txt", "site-update.json", ".my-update.sh"):
            (self.root / n).write_text("x")
        self.assertEqual(adopt_records.records(self.root), [])

    def test_the_later_record_counts(self):
        import os
        ours, other = self.root / ".friday-update.json", self.root / ".onceki-update.json"
        for first, second, left in ((ours, other, b"other"), (other, ours, b"ours")):
            for p, at in ((first, 1_000_000), (second, 2_000_000)):
                p.write_bytes(b"ours" if p is ours else b"other")
                os.utime(p, (at, at))
            adopt_records.records(self.root)
            self.assertEqual((ours.read_bytes(), other.exists()), (left, False))

    def test_backup_branches(self):
        git = lambda *a: subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True, text=True).stdout
        git("init", "-q", "-b", "main")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")
        for b in ("onceki-backup/12", "friday-backup/13", "my-backup/notes"):
            git("branch", b)
        u._own_backups(self.root)
        self.assertEqual(git("branch", "--format=%(refname:short)").split(), ["friday-backup/12", "friday-backup/13", "main", "my-backup/notes"])


if __name__ == "__main__":
    unittest.main()
