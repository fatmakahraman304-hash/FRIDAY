"""One brain on every device: joining devices are learnt at once, words said on
one device become context on the others, and the audit checks each device by
what it can do."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import sync_hub, system_audit

ROOT = Path(__file__).resolve().parents[1]


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class OneBrain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.known = Path(self.tmp.name) / "known.json"
        self.p = mock.patch.object(sync_hub, "_known_path", return_value=self.known)
        self.p.start()
        for key in ("known_devices", "was_online", "seen_turns"):
            sync_hub._state.pop(key, None)
        self.events = []
        self.fn = lambda e, d: self.events.append((e, d["id"]))
        sync_hub.on_device_event(self.fn)

    def tearDown(self):
        sync_hub.off_device_event(self.fn)
        self.p.stop()
        self.tmp.cleanup()
        for key in ("known_devices", "was_online", "seen_turns"):
            sync_hub._state.pop(key, None)

    def test_new_device_is_learnt_at_once_and_remembered(self):
        now = time.time()
        tel = {"id": "tel", "name": "Telefonum", "kind": "phone", "seen": iso(now), "caps": ["mic", "speaker"]}
        sync_hub._watch_devices([tel], now)              # first look: quiet
        self.assertEqual(self.events, [])
        tv = {"id": "tv", "name": "Salon TV", "kind": "tv", "seen": iso(now), "caps": ["screen", "speaker"]}
        sync_hub._watch_devices([tel, tv], now)
        self.assertEqual(self.events, [("new", "tv")])
        self.assertIn("tv", json.loads(self.known.read_text()))
        old_tv = dict(tv, seen=iso(now - 600))
        sync_hub._watch_devices([tel, old_tv], now)
        self.assertIn(("offline", "tv"), self.events)
        sync_hub._watch_devices([tel, tv], now)
        self.assertIn(("online", "tv"), self.events)

    def test_words_on_another_device_become_context_here(self):
        got = []
        sync_hub.on_remote_turns(got.append)
        try:
            now = time.time()
            old = [{"ts": iso(now - 30), "device": "Telefonum", "role": "user", "text": "eski"}]
            sync_hub._watch_remote_turns(old)               # start-up history is in the prompt already
            self.assertEqual(got, [])
            mine = {"ts": iso(now), "device": sync_hub.device_name(), "role": "user", "text": "benim"}
            new = {"ts": iso(now), "device": "Telefonum", "role": "user", "text": "salon ışığını kapat demiştim"}
            sync_hub._watch_remote_turns(old + [mine, new])
            self.assertEqual(len(got), 1)
            self.assertEqual([t["text"] for t in got[0]], ["salon ışığını kapat demiştim"])
            note = sync_hub.remote_turns_note(got[0])
            self.assertIn("ORTAK BEYİN", note)
            self.assertIn("Yanıt verme", note)
        finally:
            sync_hub._listeners["turns"].remove(got.append)

    def test_heartbeat_tells_what_this_computer_can_do(self):
        sync_hub._caps_cache.update(at=0.0, caps=[])
        caps = sync_hub.capabilities()
        for c in ("computer", "files", "code", "sync"):
            self.assertIn(c, caps)
        self.assertIn('"caps": capabilities(), "ver": app_version()', (ROOT / "core/sync_hub.py").read_text(encoding="utf-8"))

    def test_audit_checks_each_device_by_what_it_can_do(self):
        now = time.time()
        good = {"id": "tel", "name": "Telefonum", "kind": "phone", "seen": iso(now), "caps": ["mic", "speaker", "screen"], "battery": 80}
        mute = {"id": "tv", "name": "Salon TV", "kind": "tv", "seen": iso(now), "caps": ["screen"]}
        away = {"id": "saat", "name": "Saat", "kind": "watch", "seen": iso(now - 3600), "caps": ["mic"]}
        st, detail, _ = system_audit.device_check(good, live=False)()
        self.assertEqual(st, "ok"); self.assertIn("mikrofon", detail); self.assertIn("pil %80", detail)
        st, _detail, fix = system_audit.device_check(mute, live=False)()
        self.assertEqual(st, "fail"); self.assertIn("hoparlör", fix)
        st, detail, _ = system_audit.device_check(away, live=False)()
        self.assertEqual(st, "skip"); self.assertIn("saat önce", detail)         # switched off: nothing measured

    def test_audit_device_list_without_shared_brain(self):
        with mock.patch.object(sync_hub, "settings", return_value={}):
            items = system_audit.device_items(live=False)
        self.assertIn("bu bilgisayar", items[0][0])
        self.assertEqual(items[1][1]()[0], "fail")

    def test_diag_request_and_answer(self):
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), \
             mock.patch.object(sync_hub, "_save_queues_locked"):
            nonce = sync_hub.request_diag("tel")
        self.assertTrue(nonce)
        self.assertEqual(sync_hub._state["out_cmds"][-1][1]["kind"], "diag")
        sync_hub._state["out_cmds"].pop()
        sync_hub._collect_diags({"diag-tel.json": json.dumps({"nonce": nonce, "checks": []})})
        self.assertEqual(sync_hub.diag_for("tel")["nonce"], nonce)
        own = sync_hub._own_diag("x")
        self.assertEqual((own["nonce"], own["kind"]), ("x", "pc"))

    def test_web_side_shares_caps_context_and_answers_diag(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        for part in ("caps: myCaps(), ver: myVer", "function watchDevices()", "function watchTurns()",
                     "turnComplete: false", "c.kind === 'diag'", "'diag-' + S.id + '.json'",
                     "isActive() ? 10000 : 45000", "isActive() ? 60000 : 150000"):
            self.assertIn(part, app)

    def test_pipeline_context_turn_does_not_answer(self):
        src = (ROOT / "providers/engine_pipeline.py").read_text(encoding="utf-8")
        self.assertIn("if not turn_complete:\n            return", src)
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("sync_hub.on_remote_turns(_on_remote_turns)", main)
        self.assertIn("sync_hub.on_device_event(_on_device)", main)


if __name__ == "__main__":
    unittest.main()


class Hygiene(unittest.TestCase):
    def test_context_only_turns_do_not_arm_the_stall_watchdog(self):
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('if kw.get("turn_complete", True) is not False:\n                            self._arm_stall()', main)
        self.assertIn("never while FRIDAY is talking here", main)
        self.assertIn("if (playing()) { setTimeout(flushCtx, 3000); return; }", (ROOT / "web/app.js").read_text(encoding="utf-8"))

    def test_known_devices_live_with_user_data_not_in_the_program(self):
        self.assertFalse((ROOT / "config/known_devices.json").exists())
        self.assertIn("/config/known_devices.json", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_background_broadcasts_are_kept_alive(self):
        server = (ROOT / "dashboard/server.py").read_text(encoding="utf-8")
        self.assertNotIn("asyncio.create_task(self.broadcast(", server)
        self.assertIn("_BACKGROUND.add(task)", server)

    def test_direct_pushes_to_main_run_the_acceptance_suites(self):
        for name in ("friday-design.yml", "windows-acceptance.yml", "holo-desk.yml", "sync-reliability.yml"):
            text = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
            self.assertIn("on:\n  push:\n    branches: [main]\n", text, name)


class RemoveDevices(unittest.TestCase):
    def setUp(self):
        now = time.time()
        self.files = {"memory.json": "{}",
                      "device-me.json": json.dumps({"id": "me", "name": "Bu PC", "kind": "pc", "seen": iso(now)}),
                      "device-tel.json": json.dumps({"id": "tel", "name": "Telefon", "kind": "phone", "seen": iso(now - 86400)}),
                      "inbox-tel.json": "[]",
                      "device-rx.json": json.dumps({"id": "rx", "name": "Telefon (alıcı)", "kind": "receiver", "seen": iso(now - 9 * 86400)}),
                      "device-tv.json": json.dumps({"id": "tv", "name": "Salon TV", "kind": "tv", "seen": iso(now)})}
        self.written = {}
        patches = [mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}),
                   mock.patch.object(sync_hub, "device_id", return_value="me"),
                   mock.patch.object(sync_hub, "read_gist", side_effect=lambda *a, **k: (dict(self.files), "", "")),
                   mock.patch.object(sync_hub, "write_files", side_effect=lambda t, g, w: self.written.update(w) or True),
                   mock.patch.object(sync_hub, "_save_known_devices")]
        for p in patches:
            p.start(); self.addCleanup(p.stop)

    def test_remove_by_name_deletes_heartbeat_and_mailbox(self):
        removed, message = sync_hub.remove_devices(["Salon TV"])
        self.assertEqual(removed, ["Salon TV"])
        self.assertEqual(self.written, {"device-tv.json": None})

    def test_clean_removes_only_devices_that_are_not_connected(self):
        removed, _ = sync_hub.remove_devices([], stale_only=True)
        self.assertEqual(sorted(removed), ["Telefon", "Telefon (alıcı)"])
        self.assertEqual(self.written, {"device-tel.json": None, "inbox-tel.json": None, "device-rx.json": None})

    def test_this_computer_is_never_removed(self):
        removed, message = sync_hub.remove_devices(["Bu PC"])
        self.assertEqual(removed, [])

    def test_gist_delete_is_sent_as_null(self):
        with mock.patch.object(sync_hub, "_req", return_value=(200, {}, "")) as req:
            mock.patch.stopall()
            sync_hub.write_files("t", "g", {"device-x.json": None, "a.json": "1"})
        self.assertEqual(req.call_args.args[3], {"files": {"device-x.json": None, "a.json": {"content": "1"}}})

    def test_phone_has_remove_buttons_and_cleanup(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        for part in ("data-remove-dev", "devs-clean", "async function removeDevices(ids)", "v === null ? null :"):
            self.assertIn(part, app)
