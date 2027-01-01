"""1.1.2027: the laptop was on, and the phone said "5 gün önce". Connecting was tried once; now it is kept."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core import sync_hub as hub
from core.neural_journal import NeuralJournal
from core.trials._hub import seen, shared, until


class Connected(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def test_the_one_before_is_still_closing(self):
        """After an update the new FRIDAY starts while the old one still holds the record."""
        old = NeuralJournal(self.tmp, "g")
        old.claim("pc1", "yapildi")
        with shared(self.tmp) as gist:
            hub.keep(lambda _t: None)
            time.sleep(0.6)
            self.assertEqual(seen(gist), {})
            old.close()
            self.assertTrue(until(lambda: seen(gist).get("commands")))
            self.assertFalse(hub._state["journal"].claim("pc1", "yapildi"))          # the same record: nothing is done twice
        self.assertFalse(list(self.tmp.glob("neural_sync-acilmayan-*")))

    def test_a_record_that_does_not_open(self):
        NeuralJournal(self.tmp, "g").close()
        (self.tmp / "neural_sync.key").write_bytes(b"bozuk")
        ran = []
        cmd = {"id": "c1", "text": "quick:mute", "from": "Telefon"}
        with shared(self.tmp, {"cmd-pc1-c1.json": json.dumps(cmd)}) as gist, patch.object(hub, "_run_command", lambda *a, **_k: ran.append(a)):
            hub.keep(lambda _t: None)
            self.assertTrue(until(lambda: seen(gist).get("commands")))
            self.assertTrue(until(lambda: "yeniden iste" in gist.get("outbox-pc1.json", "")))
            self.assertEqual(ran, [])
            self.assertTrue(until(lambda: "cmd-pc1-c1.json" not in gist))
        aside = list(self.tmp.glob("neural_sync-acilmayan-*"))
        self.assertEqual((aside[0] / "neural_sync.key").read_bytes(), b"bozuk")

    def test_one_refused_file_does_not_hide_the_computer(self):
        with shared(self.tmp, said={"refuse": "projects-pc1.json"}) as gist:
            hub.keep(lambda _t: None)
            self.assertTrue(until(lambda: seen(gist).get("commands")))
            self.assertTrue(until(hub.connected))
            self.assertIn("422", hub.status())

    def test_a_lost_address_is_found(self):
        saved = {"github_token": "t"}
        with shared(self.tmp, {"device-tel.json": "{}"}, saved=saved) as gist:
            hub.keep(lambda _t: None)
            self.assertTrue(until(lambda: seen(gist).get("commands")))
        self.assertEqual(saved["gist_id"], "g")

    def test_it_is_said_once_and_again_when_it_is_right(self):
        told, said = [], {"status": 401}
        with shared(self.tmp, said=said) as gist, patch.object(hub, "SILENT_TOO_LONG", 0.3):
            hub.keep(lambda _t: None, lambda text, ok: told.append((ok, text)))
            self.assertTrue(until(lambda: told))
            time.sleep(0.4)
            self.assertEqual(len(told), 1)
            self.assertIn("süresi dolmuş", told[0][1])
            ok, text = hub.reconnect(wait=1)
            self.assertFalse(ok)
            self.assertIn("süresi dolmuş", text)
            said.clear()
            self.assertEqual(hub.reconnect(wait=10)[0], True)
            self.assertTrue(until(lambda: told[-1][0]))
            self.assertTrue(seen(gist)["commands"])

    def test_who_never_set_it_up_is_left_alone(self):
        told = []
        with shared(self.tmp, saved={}), patch.object(hub, "SILENT_TOO_LONG", 0.1):
            hub.keep(lambda _t: None, lambda *a: told.append(a))
            time.sleep(0.5)
        self.assertEqual(told, [])


if __name__ == "__main__":
    unittest.main()
