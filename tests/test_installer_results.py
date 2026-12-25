"""Failed installs must never be reported as a ready runtime."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from core import installer


class InstallerResults(unittest.TestCase):
    def run_install(self, available, pip=True, processes=None):
        logs = []
        with patch.object(installer, '_CORE', [('example', 'example')]), \
             patch.object(installer, '_STT', {}), patch.object(installer, '_TTS', {}), \
             patch.object(installer.platform, 'system', return_value='Linux'), \
             patch.object(installer, '_available', side_effect=available), \
             patch.object(installer, '_pip', return_value=pip), \
             patch.object(installer.subprocess, 'run', side_effect=processes) as run:
            result = installer.install_for_config({}, logs.append)
        return result, logs, run

    def test_failed_pip_returns_false_without_a_success_message(self):
        result, logs, _ = self.run_install(lambda name: name == 'playwright', pip=False,
                                         processes=lambda *a, **k: SimpleNamespace(returncode=0))
        self.assertFalse(result)
        self.assertFalse(any(line.startswith('SYS:') and ('ready' in line or 'already installed' in line) for line in logs))

    def test_pip_zero_exit_without_the_module_is_not_success(self):
        result, logs, _ = self.run_install(lambda name: name == 'playwright',
                                         processes=lambda *a, **k: SimpleNamespace(returncode=0))
        self.assertFalse(result)
        self.assertTrue(any('example' in line and 'ERR:' in line for line in logs))

    def test_failed_browser_download_is_not_ready(self):
        seen = set()
        def available(name):
            if name == 'example': return True
            if name in seen: return True
            seen.add(name)
            return False
        result, logs, _ = self.run_install(available, processes=lambda *a, **k: SimpleNamespace(returncode=1, stderr=b'download failed'))
        self.assertFalse(result)
        self.assertFalse(any(line.startswith('SYS:') and 'ready' in line for line in logs))

    def test_existing_package_with_missing_browsers_is_not_ready(self):
        result, logs, _ = self.run_install(lambda name: True, processes=lambda *a, **k: SimpleNamespace(returncode=1, stderr=b'missing executable'))
        self.assertFalse(result)
        self.assertFalse(any(line.startswith('SYS:') and ('ready' in line or 'already installed' in line) for line in logs))

    def test_process_timeout_is_reported_and_does_not_raise(self):
        result, logs, _ = self.run_install(lambda name: True,
            processes=installer.subprocess.TimeoutExpired('browser probe', 60))
        self.assertFalse(result)
        self.assertTrue(any('ERR:' in line for line in logs))

    def test_ready_only_after_packages_and_real_browser_probe(self):
        result, logs, run = self.run_install(lambda name: True, processes=lambda *a, **k: SimpleNamespace(returncode=0))
        self.assertTrue(result)
        self.assertTrue(any(line.startswith('SYS:') and 'ready' in line for line in logs))
        self.assertIn('launch', run.call_args.args[0][-1])
        self.assertIn('firefox', run.call_args.args[0][-1])


class PipDeadline(unittest.TestCase):
    def test_whisper_install_resolves_pyav_compatibility_in_the_same_pip_call(self):
        with patch.object(installer.subprocess, 'run',
                          return_value=SimpleNamespace(returncode=0)) as run:
            self.assertTrue(installer._pip('faster-whisper', extra_packages=('example-extra',)))
        argv = run.call_args.args[0]
        self.assertIn('faster-whisper', argv)
        self.assertIn('av>=11,<19', argv)
        self.assertIn('example-extra', argv)
        self.assertEqual(run.call_count, 1)

    def test_unrelated_installs_do_not_change_pyav(self):
        self.assertEqual(installer.pip_packages('piper-tts'), ('piper-tts',))
        self.assertIn('av>=11,<19', installer.pip_packages('faster_whisper==1.2.1'))

    def test_pip_timeout_returns_failure_with_a_log(self):
        logs = []
        with patch.object(installer.subprocess, 'run',
                          side_effect=installer.subprocess.TimeoutExpired('pip', 300)) as run:
            self.assertFalse(installer._pip('pillow', logs.append))
        self.assertEqual(run.call_args.kwargs['timeout'], 300)
        self.assertTrue(any('ERR:' in line for line in logs))


class FirstInstallation(unittest.TestCase):
    """setup.py on a real Windows, 25.12.2026: everything was installed, and it said pywin32 was broken and named a file that was not there."""

    def said(self, works: bool) -> tuple[str, list]:
        import contextlib
        import importlib.util
        import io
        import tempfile
        from pathlib import Path
        spec = importlib.util.spec_from_file_location("friday_setup", Path(__file__).resolve().parents[1] / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        asked = []

        def run(cmd, **_k):
            asked.append(cmd)
            return SimpleNamespace(returncode=0 if works else 1)
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "Scripts"
            scripts.mkdir()
            (scripts / "pywin32_postinstall.py").touch()
            with patch.object(setup, "OS", "Windows"), patch.object(setup, "_run"), patch.object(setup.subprocess, "run", run), patch.object(setup.sys, "executable", str(scripts / "python.exe")), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                setup.main()
            text = out.getvalue()
            self.assertNotIn(str(Path("Scripts") / "Scripts"), text)
        return text, asked

    def test_a_new_python_is_asked_and_all_is_well(self):
        text, asked = self.said(True)
        self.assertNotIn("pywin32", text)
        self.assertTrue(any("win32com.client" in " ".join(cmd) for cmd in asked))

    def test_when_it_is_broken_the_right_file_is_named(self):
        text, _asked = self.said(False)
        self.assertIn("AutoCAD", text)
        self.assertIn("pywin32_postinstall.py", text)


if __name__ == "__main__":
    unittest.main()
