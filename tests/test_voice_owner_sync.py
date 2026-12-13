import pathlib
import re
import unittest
from unittest import mock

from core import sync_hub

ROOT = pathlib.Path(__file__).resolve().parents[1]


class OneVoice(unittest.TestCase):
    def test_phone_and_laptop_use_the_same_timings(self):
        js = (ROOT / "web/app.js").read_text(encoding="utf-8")
        m = re.search(r"const ALIVE_MS = (\d+), CLAIM_MS = (\d+);", js)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), int(sync_hub.ALIVE_SECONDS * 1000))
        self.assertEqual(int(m.group(2)), int(sync_hub.CLAIM_SECONDS * 1000))
        self.assertGreater(sync_hub.ALIVE_SECONDS, sync_hub.HEARTBEAT_EVERY * 2)

    def test_goodbye_marks_this_computer_inactive_once(self):
        sent = []
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), \
             mock.patch.object(sync_hub, "write_files", side_effect=lambda t, g, f: sent.append(f) or True):
            sync_hub._state["goodbye_sent"] = False
            sync_hub.say_goodbye()
            sync_hub.say_goodbye()
        self.assertEqual(len(sent), 1)
        import json
        beat = json.loads(next(iter(sent[0].values())))
        self.assertFalse(beat["active"])

    def test_phone_says_goodbye_on_pagehide(self):
        js = (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("sayGoodbye()", js)
        self.assertIn("keepalive: true", js)


class Presence(unittest.TestCase):
    def test_same_topic_scheme_on_both_sides(self):
        js = (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("`aether-presence:${S.gist}:${S.tok}`", js)
        self.assertIn("'aether-p-' +", js)
        t = sync_hub.presence_topic("g1", "t1")
        self.assertTrue(t.startswith("aether-p-") and len(t) == len("aether-p-") + 40)
        self.assertEqual(sync_hub.presence_topic("", "t1"), "")

    def test_fresh_presence_overrides_stale_gist_entry(self):
        old = {"id": "ph", "kind": "phone", "active": True, "seen": "2026-12-13T10:00:00+00:00", "claim": ""}
        sync_hub._state["presence"] = {"ph": {"id": "ph", "kind": "phone", "active": False,
                                              "seen": "2026-12-13T10:05:00+00:00", "claim": ""}}
        try:
            out = sync_hub._with_presence([old])
        finally:
            sync_hub._state["presence"] = {}
        self.assertFalse(out[0]["active"])


class LaptopHearsPresence(unittest.TestCase):
    def test_phone_claim_silences_laptop_and_goodbye_gives_it_back(self):
        calls = []
        saved = {k: sync_hub._state.get(k) for k in ("devices", "presence", "owner", "on_owner", "active", "claim")}
        try:
            sync_hub._state.update(devices=[], presence={}, owner=None, active=True, claim="",
                                   on_owner=lambda mine, name: calls.append(mine))
            with mock.patch.object(sync_hub, "device_id", return_value="pcME"):
                now = sync_hub._now()
                sync_hub._presence_seen({"v": 1, "id": "ph", "kind": "phone", "name": "iPhone",
                                         "seen": now, "active": True, "claim": now})
                self.assertEqual(calls[-1], False)
                sync_hub._presence_seen({"v": 1, "id": "ph", "kind": "phone", "seen": sync_hub._now(),
                                         "active": False, "claim": "", "bye": True})
                self.assertEqual(calls[-1], True)
        finally:
            sync_hub._state.update(saved)
