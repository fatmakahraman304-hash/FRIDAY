"""A version that does not open is put aside by itself, for a Git and for a ZIP installation, and in the real restart helper."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import app_updater as u
from core import boot_watch as bw

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Boot(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "friday"
        self.root.mkdir()
        p = patch.object(bw, "_boot_path", lambda _r: Path(self.temp.name) / "acilis.json")
        p.start()
        self.addCleanup(p.stop)

    def zip_install(self):
        (self.root / "requirements.txt").write_bytes(b"a==1\n")
        old = {"main.py": b"raise SystemExit(0)", "requirements.txt": b"a==1\n", "eski.py": b"1"}
        new = {"main.py": b"raise SystemExit(12)", "requirements.txt": b"a==1\n", "yeni.py": b"2"}
        for sha, files in (("a" * 40, old), ("b" * 40, new)):
            u._apply_zip(self.root, files, sha, "main", marker=self.root / ".friday-update.lock")
            (self.root / ".friday-update.lock").unlink()
        return "a" * 40, "b" * 40

    def test_zip_version_goes_back_and_is_known_as_the_old_one(self):
        old, new = self.zip_install()
        bw.updated(self.root, old, new)
        self.assertIn("geri geldi", u.roll_back(self.root))
        self.assertEqual((self.root / "main.py").read_bytes(), b"raise SystemExit(0)")
        self.assertTrue((self.root / "eski.py").exists())
        self.assertFalse((self.root / "yeni.py").exists())
        self.assertEqual(u._zip_state(self.root)["sha"], old)
        self.assertTrue(bw.went_back(self.root, new))
        with self.assertRaises(RuntimeError):
            u.roll_back(self.root)

    def test_zip_version_with_a_file_the_user_changed_stays(self):
        old, new = self.zip_install()
        bw.updated(self.root, old, new)
        (self.root / "main.py").write_bytes(b"benim")
        self.assertEqual(bw.rescue(self.root), "")
        self.assertEqual((self.root / "main.py").read_bytes(), b"benim")
        self.assertIn("dönemedim", bw.take_note(self.root))

    def test_other_packages_are_never_mixed(self):
        old, new = self.zip_install()
        bw.updated(self.root, old, new)
        kept = u._backup_directory(self.root, u._zip_state(self.root)["backup"])
        (kept / "requirements.txt").write_bytes(b"b==2\n")
        with self.assertRaisesRegex(RuntimeError, "paket"):
            u.roll_back(self.root)
        self.assertEqual((self.root / "main.py").read_bytes(), b"raise SystemExit(12)")

    def test_an_update_writes_the_history(self):
        import json
        (self.root / "requirements.txt").write_text("a==1\n")
        (self.root / "update_channel.json").write_text('{"branch":"main"}')
        files = {"main.py": b"x", "requirements.txt": b"a==1\n", "gui/window.py": b"w"}
        with patch.object(u, "_get", return_value=json.dumps({"sha": "c" * 40}).encode()), patch.object(u, "_archive", return_value=files), \
                patch.object(u, "_verified_release", return_value=(None, None)), patch.object(u, "_publisher_files", return_value=None):
            self.assertTrue(u.update(self.root)[0])
        self.assertEqual([(r["after"], r["state"]) for r in bw.versions(self.root)], [("c" * 40, "new")])

    def test_the_restart_helper_brings_the_old_version_back(self):
        """The real helper, real processes: the new main.py dies twice, then the old one is started and stays."""
        old, new = self.zip_install()
        (self.root / "main.py").write_bytes(b"raise SystemExit(12)")
        kept = u._backup_directory(self.root, u._zip_state(self.root)["backup"])
        self.assertTrue((kept / "main.py").exists())
        bw.updated(self.root, old, new)
        from tools import restart_app
        starts, real = [], subprocess.Popen

        def launch(args, **kw):
            starts.append((self.root / "main.py").read_bytes())
            child = real(args, **{**kw, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "creationflags": FLAGS})
            child.wait(20)
            return child
        done = real([sys.executable, "-c", "pass"], creationflags=FLAGS)
        done.wait(20)
        with patch.object(restart_app.subprocess, "Popen", side_effect=launch), patch.object(restart_app.psutil, "Process") as process:
            process.return_value.wait.return_value = None
            self.assertEqual(restart_app.restart(os.getpid(), str(self.root)), 3)            # the old main.py ends by itself, cleanly
        self.assertEqual(starts, [b"raise SystemExit(12)", b"raise SystemExit(12)", b"raise SystemExit(0)"])

    def test_a_program_closed_cleanly_is_no_crash(self):
        for _ in range(4):
            self.assertFalse(bw.opening(self.root))
            bw.closed(self.root)
        self.assertFalse(bw.SAFE)

    def test_the_old_versions_crashes_are_not_held_against_the_new_one(self):
        old, new = self.zip_install()
        self.assertFalse(bw.opening(self.root))
        self.assertFalse(bw.opening(self.root))                          # the old one died, twice
        bw.updated(self.root, old, new)
        for _ in range(2):
            self.assertFalse(bw.opening(self.root))
        self.assertFalse(bw.SAFE)
        self.assertTrue(bw.opening(self.root))
        self.assertTrue(bw.went_back(self.root, new))

    def test_damaged_records_never_keep_her_closed(self):
        (Path(self.temp.name) / "acilis.json").write_text("[1", encoding="utf-8")
        (self.root / bw.HISTORY).write_text('{"a": 1}', encoding="utf-8")
        self.assertEqual(bw.begin(self.root), 0)
        self.assertEqual(bw.versions(self.root), [])
        self.assertEqual(bw.take_note(self.root), "")

    def test_a_stopped_return_is_finished_by_the_next_start(self):
        """The power goes right after Git moved the version back: the next start sees it is whole."""
        from core.trials.upkeep import _repo
        root = Path(self.temp.name) / "depo"
        git, (old, new) = _repo(root)
        bw.updated(root, old, new)
        real = u._git

        def cut(r, *a):
            out = real(r, *a)
            if a[0] == "reset":
                raise KeyboardInterrupt
            return out
        with patch.object(u, "_git", side_effect=cut), self.assertRaises(KeyboardInterrupt):
            u.roll_back(root)
        self.assertTrue((root / ".friday-update.lock").exists())
        from core.startup_guard import ensure_safe_startup
        self.assertTrue(ensure_safe_startup(root))
        self.assertEqual(git("rev-parse", "HEAD"), old)
        self.assertEqual(len(bw.versions(root)), 1)                       # going back is not an update


class Safe(unittest.TestCase):
    def test_safe_opening_uses_the_computers_own_sound_and_no_user_plugins(self):
        from core.plugin_loader import discover_plugins
        from memory import config_manager as cm
        with tempfile.TemporaryDirectory() as d, patch.object(cm, "load_api_keys", lambda: {"input_device": "Kulaklık", "output_device": "TV"}), \
                patch("core.plugin_loader._discover_user_plugins") as mine:
            self.assertEqual((cm.get_input_device(), cm.get_output_device()), ("Kulaklık", "TV"))
            with patch.object(bw, "SAFE", True):
                self.assertEqual((cm.get_input_device(), cm.get_output_device()), ("", ""))
                discover_plugins(Path(d), set(), lambda _m: None, user_plugins_dir=Path(d))
                self.assertFalse(mine.called)
            discover_plugins(Path(d), set(), lambda _m: None, user_plugins_dir=Path(d))
            self.assertTrue(mine.called)


if __name__ == "__main__":
    unittest.main()
