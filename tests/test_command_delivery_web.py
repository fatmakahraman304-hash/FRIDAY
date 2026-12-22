"""The web page's side of command delivery (2026-12-22 review, P0-4)."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node not installed")
class PostCommand(unittest.TestCase):
    def test_own_file_same_id_on_retry_old_inbox_kept(self):
        r = subprocess.run([NODE, str(ROOT / "tests" / "js" / "post_command.js")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        out = json.loads(r.stdout)
        self.assertEqual(out["cmd"], "w1-abc")
        self.assertEqual(out["inboxIds"], ["eski", "w1-abc"])     # not duplicated by the retry, old entry kept
        self.assertEqual(out["writes"], 2)


class Wiring(unittest.TestCase):
    def test_this_device_never_empties_its_old_inbox(self):
        self.assertNotIn("writes[`inbox-${S.id}.json`] = '[]'", APP)

    def test_handled_cmd_files_are_deleted_by_name(self):
        self.assertIn("if (inboxDone.includes(c.id)) writes[name] = null;", APP)

    def test_queues_are_kept_until_the_shared_copy_holds_them(self):
        self.assertNotIn("recentQueue = []; writes['recent.json']", APP)
        self.assertNotIn("writes['images.json'] = JSON.stringify(gallery); galleryNew = [];", APP)
        self.assertIn("recentQueue = recentQueue.filter(t => !haveRecent.has(recentKey(t)));", APP)

    def test_every_sender_uses_post_command(self):
        import re
        rmw = re.findall(r"Cloud\.write\(\{ \[`inbox-", APP)
        self.assertEqual(rmw, [], "a sender still rewrites another device's inbox by itself")
        self.assertGreaterEqual(APP.count("await postCommand("), 5)

    def test_phone_says_received_only_with_proof(self):
        i = APP.index("async function sendToPc(")
        body = APP[i:i + 2600]
        self.assertNotIn("komutu aldı ama henüz yanıt vermedi", body)
        self.assertIn("state === 'calisiyor'", body)
        self.assertIn("komutu henüz almadı", body)

    def test_receiver_app_keeps_and_deletes_by_name(self):
        java = (ROOT / "android-receiver/app/src/main/java/com/aether/alici/ReceiverService.java").read_text(encoding="utf-8")
        self.assertNotIn('writes.put("inbox-" + me + ".json", "[]")', java)
        self.assertIn('writes.put(name, null)', java)
        self.assertIn('"done_ids"', java)


if __name__ == "__main__":
    unittest.main()
