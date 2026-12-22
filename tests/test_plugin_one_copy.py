"""One plugin, one module. The system audit and a rebuilt session discover the plugins again; a second copy would have
its own locks and its own 'what am I doing' — 'dur' would then reach the copy that does nothing."""
import importlib
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class OneCopy(unittest.TestCase):
    def test_discovering_again_keeps_the_running_plugins(self):
        code = textwrap.dedent("""
            import sys
            from core.trials._kit import registry, ROOT
            from core.plugin_loader import discover_plugins
            acts, _first = registry()
            before = {k: id(m) for k, m in sys.modules.items() if k.startswith("plugins.")}
            again = discover_plugins(ROOT / "plugins", set(acts.names()), logger=lambda _m: None)
            twice = sorted(k for k in before if id(sys.modules[k]) != before[k])
            from plugins import blender_studio as bs
            bs._status = "BURADAYIM"
            print("IKI", twice[:5], again.run("blender_studio", {"action": "status"}))
        """)
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, errors="replace", encoding="utf-8",
                           env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8"), timeout=180)
        self.assertIn("IKI [] BURADAYIM", r.stdout, r.stdout[-400:] + r.stderr[-800:])

    def test_a_plugin_changed_on_disk_is_loaded_fresh(self):
        from core.plugin_loader import discover_plugins
        body = 'PLUGIN = {{"name": "kopya_deneme", "description": "d", "parameters": {{"type": "OBJECT", "properties": {{}}}}}}\n' \
               'def run(parameters, player=None, session_memory=None):\n    return "{}"\n'
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kopya_deneme.py"
            p.write_text(body.format("bir"), encoding="utf-8")
            try:
                one = discover_plugins(Path(tmp), set(), logger=lambda _m: None)
                self.assertEqual(one.run("kopya_deneme", {}), "bir")
                p.write_text(body.format("ikinci"), encoding="utf-8")
                importlib.invalidate_caches()
                two = discover_plugins(Path(tmp), set(), logger=lambda _m: None)
                self.assertEqual(two.run("kopya_deneme", {}), "ikinci")
            finally:
                sys.modules.pop("plugins.kopya_deneme", None)


if __name__ == "__main__":
    unittest.main()
