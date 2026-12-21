"""Commands between devices are never lost and never run twice (2026-12-22 review, P0-4).

A fake gist with GitHub's PATCH rules (each named file replaced, None deletes it, others untouched).
Two phones send 200 commands at the same time — each also on the old inbox file the way an older
FRIDAY did, with stale reads — while writes randomly fail, or succeed but report failure.
"""
import json
import random
import threading
import time
import unittest
from unittest import mock

from core import sync_hub


class FakeGist:
    def __init__(self, rng):
        self.files = {"memory.json": "{}", "recent.json": "[]"}
        self.lock = threading.Lock()
        self.rng = rng

    def read(self, *_a, **_k):
        with self.lock:
            return dict(self.files), "etag", ""

    def write(self, _token, _gid, changes, fail_rate=0.15):
        roll = self.rng.random()
        if roll < fail_rate / 2:
            return False                              # refused: nothing written
        with self.lock:
            for k, v in changes.items():
                if v is None:
                    self.files.pop(k, None)
                else:
                    self.files[k] = v
        return roll >= fail_rate                      # sometimes written but reported as failed


def phone_send(gist, phone, n, rng, pc="pc1"):
    """What web/app.js does: a cmd- file of its own, plus (for old computers) a read-modify-write of
    the legacy inbox from a snapshot that may already be stale."""
    sent = []
    for i in range(n):
        cid = f"{phone}-{i:03d}"
        snap = gist.read()[0]
        time.sleep(rng.random() * 0.001)
        box = json.loads(snap.get(f"inbox-{pc}.json") or "[]")
        item = {"id": cid, "text": f"komut {cid}", "from": phone}
        box.append(item)
        while not gist.write("t", "g", {sync_hub.cmd_file(pc, cid): json.dumps(item),
                                         f"inbox-{pc}.json": json.dumps(box[-20:])}, fail_rate=0.1):
            snap = gist.read()[0]                      # retry the same command id until it is acknowledged
        sent.append(cid)
    return sent


class Delivery(unittest.TestCase):
    def test_two_phones_200_commands_flaky_writes(self):
        rng = random.Random(20261222)
        gist = FakeGist(rng)
        ran = []
        sync_hub._state.update(pending=[], done=set(), etag="", last_memory=time.time(), last_beat=time.time(),
                               turns=[], out_cmds=[], img_new=[], rem_new=[], journal=None,
                               inject=lambda text: ran.append(text))
        sent = {}

        def phone(name):
            sent[name] = phone_send(gist, name, 100, random.Random(hash(name) & 0xffff))
        threads = [threading.Thread(target=phone, args=(p,)) for p in ("telefon", "tablet")]
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), \
                mock.patch.object(sync_hub, "device_id", return_value="pc1"), \
                mock.patch.object(sync_hub, "read_gist", side_effect=gist.read), \
                mock.patch.object(sync_hub, "write_files", side_effect=lambda t, g, f: gist.write(t, g, f)), \
                mock.patch.object(sync_hub, "_archive_flush"), mock.patch.object(sync_hub, "_battery_watch"):
            for t in threads:
                t.start()
            deadline = time.time() + 60
            while (any(t.is_alive() for t in threads) or
                   any(k.startswith("cmd-pc1-") for k in gist.read()[0])) and time.time() < deadline:
                sync_hub._cycle()
            for _ in range(5):
                sync_hub._cycle()
        expected = sorted(f"komut {c}" for v in sent.values() for c in v)
        got = sorted(t.split("] ", 1)[1] for t in ran)
        self.assertEqual(len(expected), 200)
        self.assertEqual(sorted(set(got)), expected, "lost commands")
        self.assertEqual(len(got), len(set(got)), "a command ran twice")
        self.assertEqual([k for k in gist.read()[0] if k.startswith("cmd-pc1-")], [])
        outbox = json.loads(gist.read()[0].get("outbox-pc1.json") or "[]")
        self.assertTrue(all(o.get("state") for o in outbox))

    def test_only_handled_files_are_deleted(self):
        files = {sync_hub.cmd_file("pc1", "a"): json.dumps({"id": "a", "text": "x"}),
                 sync_hub.cmd_file("tablet9", "b"): json.dumps({"id": "b", "text": "y"}),
                 "cmd-pc1-bozuk.json": "{not json", "memory.json": "{}"}
        writes = []
        sync_hub._state.update(pending=[], done=set(), etag="", last_memory=time.time(), last_beat=time.time(),
                               turns=[], out_cmds=[], journal=None, inject=lambda t: None)
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), \
                mock.patch.object(sync_hub, "device_id", return_value="pc1"), \
                mock.patch.object(sync_hub, "read_gist", return_value=(files, "e", "")), \
                mock.patch.object(sync_hub, "write_files", side_effect=lambda t, g, f: writes.append(f) or True), \
                mock.patch.object(sync_hub, "_archive_flush"):
            sync_hub._cycle()
        deleted = {k for k, v in writes[-1].items() if v is None}
        self.assertEqual(deleted, {sync_hub.cmd_file("pc1", "a")})

    def test_outgoing_commands_get_their_own_file(self):
        writes = {}
        entry = ("tel7", {"id": "pc-1", "kind": "say", "text": "merhaba"})
        with sync_hub._state["lock"]:
            sync_hub._state["out_cmds"] = [entry]
        delivered = sync_hub._deliver_out({}, writes)
        self.assertEqual(delivered, [entry])
        self.assertIn(sync_hub.cmd_file("tel7", "pc-1"), writes)
        sync_hub._state["out_cmds"] = []


if __name__ == "__main__":
    unittest.main()
