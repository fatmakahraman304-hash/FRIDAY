"""Several checks of the audit read the tool list at the same moment. One that met a tool half loaded dropped it, kept the
short list, and showed the tool as KOPUK until FRIDAY was restarted."""
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLOW = 'import time\ntime.sleep(.4)\n{var} = {{"name": "{name}", "description": "d", "parameters": {{"type": "OBJECT", "properties": {{}}}}}}\n' \
       'def {run}(parameters, player=None, **_k):\n    return "tamam"\n{extra}'


class Together(unittest.TestCase):
    def _both(self, look, module):
        got = []
        try:
            threads = [threading.Thread(target=lambda: got.append(look())) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
        finally:
            sys.modules.pop(module, None)
        self.assertEqual(got, [True] * 4)

    def test_plugins(self):
        from core.plugin_loader import discover_plugins
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "yavas_eklenti.py").write_text(SLOW.format(var="PLUGIN", name="yavas_eklenti", run="run", extra=""), encoding="utf-8")
            self._both(lambda: discover_plugins(Path(d), set(), logger=lambda _m: None).has("yavas_eklenti"), "plugins.yavas_eklenti")

    def test_actions(self):
        from core.action_loader import discover_actions
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "yavas_is.py").write_text(SLOW.format(var="TOOL", name="yavas_is", run="yavas_is", extra='TOOL["handler"] = yavas_is\nTOOL["run"] = yavas_is\n'), encoding="utf-8")
            self._both(lambda: discover_actions(actions_dir=Path(d), reserved_names=set(), logger=lambda _m: None).has("yavas_is"), "actions.yavas_is")

    def test_the_real_tools_while_others_import_them(self):
        code = textwrap.dedent("""
            import importlib, threading
            from core.trials._kit import registry, ROOT
            names = [p.stem for p in sorted((ROOT / "plugins").glob("[!_]*.py"))]
            got = []
            def look():
                a, p = registry()
                got.append(len(a.names()) + len(p.get_tool_declarations()))
            def load(part):
                for n in part:
                    importlib.import_module("plugins." + n)
            ts = [threading.Thread(target=look) for _ in range(3)] + [threading.Thread(target=load, args=(names[::s],)) for s in (1, -1)]
            [t.start() for t in ts]; [t.join() for t in ts]
            look()
            print("SAYI", got)
        """)
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8"), timeout=180)
        line = next((x for x in r.stdout.splitlines() if x.startswith("SAYI")), "")
        self.assertTrue(line, r.stderr[-800:])
        counts = eval(line[5:])                                    # noqa: S307 — our own list of numbers
        self.assertEqual(len(set(counts)), 1, counts)


if __name__ == "__main__":
    unittest.main()
