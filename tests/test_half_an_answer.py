"""Half an answer from the internet is told as such: it never empties the shared memory and never becomes a made-up number."""
import contextlib
import io
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from core import open_data
from core import sync_hub as hub
from tests import test_sync_delivery_reliability as delivery

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
GOOD = {"files": {"memory.json": {"content": "{}"}, "big.json": {"truncated": True}}}
HALVES = ({}, {"files": None}, {"files": []}, {"files": {}}, {"message": "Server Error"}, {"files": {"memory.json": None}},
          {"files": {"memory.json": {}}}, {"files": {"memory.json": {"content": None}}}, {**GOOD, "truncated": True})


class SharedMemory(unittest.TestCase):
    def setUp(self):
        self.base = delivery.SyncDeliveryReliability("setUp")
        self.real = hub.read_gist
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        for name, value in (("_local_memory_categories", lambda: {"notes": {"pc": {"value": "laptop", "updated": "2026"}}}),
                            ("_save_local_categories", lambda cats: None)):
            patch = mock.patch.object(hub, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        hub._state["last_memory"] = 0

    def test_half_an_answer_writes_nothing(self):
        for js in HALVES:
            sent = []

            def req(method, path, token, body=None, etag="", timeout=15.0, js=js, sent=sent):
                if method != "GET":
                    sent.append(body)
                return 200, js if method == "GET" else {"id": "x"}, "tag"
            hub._state["last_memory"] = 0
            with self.subTest(js), mock.patch.object(hub, "read_gist", self.real), mock.patch.object(hub, "_req", req):
                hub._cycle()
                self.assertEqual(sent, [])
                self.assertIn("eksik yanıt", hub.status())

    def test_one_damaged_file_does_not_stop_the_rest_and_is_left_alone(self):
        for name, text in (("update.json", "[]"), ("update.json", "null"), ("reminders.json", '[{"id":["x"],"due":9999999999999}]'),
                           ("images.json", '[{"id":["x"],"url":"https://a"}]'), ("device-tv.json", '{"id":["a"]}'),
                           ("memory.json", "{yarım"), ("recent.json", "{yarım")):
            sent = {}
            self.base.files = {"recent.json": "[]", "memory.json": "{}", "reminders.json": "[]", "images.json": "[]", name: text}
            hub._state["last_memory"] = 0
            hub._state["turns"] = [{"sync_id": "t1", "text": "merhaba"}]
            with self.subTest(name=name, text=text), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(hub, "write_files", lambda token, gid, files, sent=sent: sent.update(files) or True):
                hub._cycle()
                self.assertEqual("memory.json" in sent, name != "memory.json")
                self.assertEqual("recent.json" in sent, name != "recent.json")

    @unittest.skipUnless(NODE, "node yok")
    def test_the_phone_keeps_the_same_rule(self):
        for js in HALVES:
            with self.subTest(js):
                self.assertIn("eksik yanıt", self.js(op="files", gist=js)["r"])
        self.assertEqual(self.js(op="files", gist=GOOD)["r"], "ok")
        self.assertTrue(hub._whole(GOOD))
        got = self.js(op="shared", files={"memory.json": "{yarım", "recent.json": '[{"a":1},null]', "images.json": "{}"},
                      ask={"memory.json": {}, "recent.json": [], "images.json": [], "reminders.json": []},
                      writes={"memory.json": "x", "recent.json": "x", "images.json": "x", "reminders.json": "x", "cmd-1.json": None})
        self.assertEqual(got, {"got": {"memory.json": {}, "recent.json": [{"a": 1}], "images.json": [], "reminders.json": []},
                               "keep": ["recent.json", "reminders.json", "cmd-1.json"]})

    def js(self, **given):
        r = subprocess.run([NODE, str(ROOT / "tests/js/vault_cli.js"), json.dumps(given)], capture_output=True, encoding="utf-8",
                           errors="replace", timeout=30)
        return json.loads(r.stdout)

    def test_the_page_uses_it(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertNotIn("g.files || {}", app)
        for name in ("memory", "recent", "images", "reminders"):
            self.assertNotIn(f"J(f['{name}.json']", app)


class NoMadeUpNumbers(unittest.TestCase):
    def test_no_temperature_is_not_zero_degrees(self):
        for js in ({}, {"current": None}, {"current": {"weather_code": 3}}, {"current": {"temperature_2m": "x"}}):
            with self.subTest(js), mock.patch.object(open_data, "_get", lambda *a, js=js, **k: js):
                said = open_data.weather("X", lat=1, lon=2)
                self.assertIn("alınamadı", said)
                self.assertNotIn("°", said)
        with mock.patch.object(open_data, "_get", lambda *a, **k: {"current": {"temperature_2m": 0}}):
            self.assertIn("0°C", open_data.weather("X", lat=1, lon=2))

    def test_garbage_is_told_in_words(self):
        for body in (b"", b"<html>502</html>", b"[]", b"null", bytes(range(256)), b'{"rates": "x"}'):
            with self.subTest(body), mock.patch("urllib.request.urlopen", lambda *a, body=body, **k: io.BytesIO(body)):
                self.assertIn("beklenmeyen bir yanıt", open_data.currency("USD", "TRY"))


if __name__ == "__main__":
    unittest.main()
