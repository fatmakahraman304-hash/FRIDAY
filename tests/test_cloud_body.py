"""The second FRIDAY on a server gets only the files of core/cloud.py MANIFEST. It is started here with those and nothing else, and used:
a file added to the program and forgotten in that list stopped its installation, or its first task at three in the morning."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from core import cloud

ROOT = Path(__file__).resolve().parent.parent
USE = r'''
import json, pathlib, sys
out = {}
from memory import config_manager, memory_manager as mm
config_manager.load_api_keys()
mm.remember("kahve", "filtre"); out["memory"] = "filtre" in mm.search_memory("kahve")
class Host:
    def __getattr__(self, _n): return lambda *_a, **_k: 0
from core.routines.engine import RoutineEngine
r = RoutineEngine("r.json", Host(), autostart=False, log=lambda _m: None); r.add("x", "say", "merhaba", {"type": "command"}); r.tick()
out["routine"] = [x["name"] for x in RoutineEngine("r.json", Host(), autostart=False, log=lambda _m: None).list()]
from core.action_loader import discover_actions
acts = discover_actions(pathlib.Path("actions"), reserved_names=set(), logger=lambda _m: None); out["tools"] = sorted(acts.names())
p = pathlib.Path("workspace/a.csv").resolve(); p.write_text("a;b\n1;2\n", encoding="utf-8")
out["file"] = "Statistics" in str(acts.run("file_processor", {"file_path": str(p), "action": "stats"}, {}))
from core import confirm
out["asks"] = "not done" in confirm.request("t", "Sil", "x", lambda: "ok")
from core.tasks.engine import TaskEngine
e = TaskEngine(pathlib.Path("workspace/isler"), pathlib.Path("workspace/reports"), [pathlib.Path("agents")], autostart=False, ask_fn=lambda *_a, **_k: {"text": "tamam"}, log=lambda *_a: None)
t = e.start("deneme", agent="general"); e._flags.setdefault(t["id"], {"cancel": False, "finish": False, "halt": False}); e._run(t["id"])
out["task"] = e.get(t["id"])["status"]
print("SONUC" + json.dumps(out))
'''


class Body(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        for rel in cloud.MANIFEST:
            (cls.dir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, cls.dir / rel)
        for sub in ("config", "memory", "cloud_state", "workspace"):
            (cls.dir / sub).mkdir(exist_ok=True)

    def run_there(self, *args):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "FRIDAY_SELF_TEST", "FRIDAY_TRIAL")}
        env.update(HOME=str(self.dir), USERPROFILE=str(self.dir), LOCALAPPDATA=str(self.dir), APPDATA=str(self.dir), XDG_DATA_HOME=str(self.dir), PYTHONUTF8="1")
        return subprocess.run([sys.executable, "-B", *args], cwd=self.dir, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)

    def test_the_check_the_installer_makes(self):
        got = self.run_there("-c", cloud._IMPORT_CHECK_CODE, *[n for n in cloud.IMPORT_CHECK if n.split(".")[0] in ("core", "actions", "providers")])
        self.assertEqual(got.returncode, 0, got.stderr[-600:])

    def test_it_works_on_its_own(self):
        got = self.run_there("-c", USE)
        self.assertIn("SONUC", got.stdout, got.stderr[-800:])
        out = json.loads(got.stdout.split("SONUC")[1])
        self.assertEqual(out, {"memory": True, "routine": ["x"], "tools": ["file_processor", "web_search"], "file": True, "asks": True, "task": "done"})
        self.assertNotRegex(got.stdout + got.stderr, r"No module named '(?:core|memory|actions)")

    def test_the_desktops_hands_stay_at_home(self):
        self.assertEqual([f for f in cloud.MANIFEST if re.search(r"computer_control|open_app|send_message|desktop_control|computer_settings|dev_agent|file_controller|windows_executive", f)], [])


if __name__ == "__main__":
    unittest.main()
