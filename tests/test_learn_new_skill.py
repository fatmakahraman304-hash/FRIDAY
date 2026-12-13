"""learn_new_skill: coding agent writes a tool, FRIDAY loads it and says it can now."""
import unittest
from pathlib import Path
from unittest import mock

from plugins import learn_new_skill as L

GOOD = '''PLUGIN = {"name": "%s", "description": "Test aracı.", "parameters": {"type": "OBJECT", "properties": {}}}


def run(parameters, player=None, session_memory=None):
    return "tamam"
'''


class Player:
    def __init__(self):
        self.said, self.logs, self.reloaded = [], [], []

    def request_say(self, text):
        self.said.append(text)

    def write_log(self, text):
        self.logs.append(text)

    def reload_plugins(self, announce=""):
        self.reloaded.append(announce)
        return []


class Names(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(L.slug("Döviz alarmı kur!"), "doviz_alarmi_kur")
        self.assertEqual(L.slug("123"), "yeni_yetenek")

    def test_instruction_keeps_rules(self):
        text = L.instruction_for("X yap", "x_yap")
        for must in ("plugins/x_yap.py", "AGENTS.md", "never raises", "Do NOT modify"):
            self.assertIn(must, text)


class Finish(unittest.TestCase):
    def setUp(self):
        self.name = L.free_name("zz_test_skill")
        self.path = L.PLUGINS / f"{self.name}.py"

    def tearDown(self):
        self.path.unlink(missing_ok=True)

    def test_good_tool_is_loaded_and_announced(self):
        self.path.write_text(GOOD % self.name, encoding="utf-8")
        pl = Player()
        self.assertEqual(L.finish(self.name, "döviz alarmı", "ok", pl), "")
        self.assertIn("yapamıyordum ama şimdi yapabiliyorum", pl.reloaded[0])
        self.assertTrue(self.path.exists())

    def test_broken_tool_is_removed_and_failure_said(self):
        self.path.write_text("def run(:\n", encoding="utf-8")
        pl = Player()
        self.assertIn("derlenmiyor", L.finish(self.name, "x", "", pl))
        self.assertFalse(self.path.exists())
        self.assertFalse(pl.reloaded)
        self.assertIn("LEARN_SKILL_FAILED", pl.said[0])

    def test_missing_file(self):
        pl = Player()
        self.assertIn("yazmadı", L.finish(self.name, "x", "", pl))


class Run(unittest.TestCase):
    def test_starts_coding_agent_on_fridays_folder(self):
        calls = {}

        def fake_start(folder, instruction, speak=None, player=None):
            calls.update(folder=folder, instruction=instruction, speak=speak)
            return "[STARTED] ok"
        with mock.patch("actions.dev_agent._start_improve", side_effect=fake_start):
            out = L.run({"request": "hava kalitesini söyle", "skill": "hava kalitesi"}, player=Player())
        self.assertIn("[STARTED]", out)
        self.assertEqual(Path(calls["folder"]), L.ROOT)
        self.assertIn("plugins/hava_kalitesi.py", calls["instruction"])
        with mock.patch.object(L, "finish", return_value=""):
            calls["speak"]("[DEV_AGENT_DONE] bitti")             # completion releases the lock
        self.assertFalse(L._busy.locked())

    def test_no_player_or_request(self):
        self.assertIn("masaüstü", L.run({"request": "x"}, player=None))
        self.assertIn("öğrenmem", L.run({}, player=Player()))
