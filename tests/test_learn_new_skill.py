"""learn_new_skill: the coding model writes a sandboxed tool; it waits for the user's approval."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import user_plugin_approval as store
from plugins import learn_new_skill as L


class Player:
    def __init__(self):
        self.said, self.logs, self.reloaded, self.asked = [], [], [], []

    def request_say(self, text):
        self.said.append(text)

    def write_log(self, text):
        self.logs.append(text)

    def reload_plugins(self, announce=""):
        self.reloaded.append(announce)

    def request_tool_approval(self, report, decided):
        self.asked.append(report)


class Names(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(L.slug("Döviz alarmı kur!"), "doviz_alarmi_kur")
        self.assertEqual(L.slug("123"), "yeni_yetenek")

    def test_free_name_avoids_built_in_and_stored_tools(self):
        self.assertNotEqual(L.free_name("learn_new_skill"), "learn_new_skill")


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(store, "directory", return_value=self.tmp)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nothing_is_written_into_fridays_folder(self):
        src = 'PLUGIN = {"name": "kur_alarmi", "description": "d", "parameters": {"type": "OBJECT", "properties": {}}}\n\ndef run(p):\n    return "tamam"\n'
        pl = Player()
        self.assertEqual(L.finish("kur_alarmi", "kur alarmı", src, [], "test modeli", pl), "")
        self.assertFalse((L.PLUGINS / "kur_alarmi.py").exists())
        self.assertTrue((self.tmp / "kur_alarmi.py").exists())
        self.assertEqual(len(pl.asked), 1)                # shown to the person…
        self.assertFalse(pl.reloaded)                     # …and nothing loaded before they answer

    def test_a_failed_generation_is_said_honestly(self):
        pl = Player()
        self.assertIn("paket", L.finish("x", "x", "import requests\n", ["sandbox'ta olmayan paket: requests"], "m", pl))
        self.assertIn("LEARN_SKILL_FAILED", pl.said[0])
        self.assertFalse(pl.asked)

    def test_run_starts_in_the_background_only_with_a_sandbox(self):
        from core.sandbox import host
        with mock.patch.object(host, "isolation", return_value=(False, "yok")):
            self.assertIn("yalıtımı yok", L.run({"request": "x"}, player=Player()))
        started = []
        with mock.patch.object(host, "isolation", return_value=(True, "test")), \
                mock.patch("threading.Thread.start", lambda self: started.append(self.name)):
            out = L.run({"request": "hava kalitesini söyle", "skill": "hava kalitesi"}, player=Player())
        L._busy.release() if L._busy.locked() else None
        self.assertIn("[STARTED]", out)
        self.assertIn("friday-learn-skill", started)


if __name__ == "__main__":
    unittest.main()
