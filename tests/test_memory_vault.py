"""The shared memory is encrypted on the device (nihai 2.4): one format in three languages, a wrong key never
destroys anything, and the move from the readable gist loses nothing."""
import base64
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import memory_vault as v
from core import sync_hub as hub

ROOT = Path(__file__).resolve().parent.parent
NODE, JAVAC, JAVA = shutil.which("node"), shutil.which("javac"), shutil.which("java")
KEY, OTHER = "ab" * 32, "cd" * 32
TEXT = 'Türkçe ğüşıöç İ — "annem Ayşe" 🙂\n' * 40


def js(**a):
    r = subprocess.run([NODE, str(ROOT / "tests/js/vault_cli.js"), json.dumps(a)], capture_output=True, text=True, errors="replace",
                       encoding="utf-8", timeout=60)
    return json.loads(r.stdout or json.dumps({"error": r.stderr}))


class Format(unittest.TestCase):
    def test_round_trip_and_no_readable_text(self):
        s = v.seal(KEY, "memory.json", TEXT)
        self.assertNotIn("annem".encode(), base64.urlsafe_b64decode(s.split(".")[3] + "=="))
        self.assertEqual(v.unseal(KEY, "memory.json", s), TEXT)
        self.assertNotEqual(s, v.seal(KEY, "memory.json", TEXT))                 # a fresh nonce every time

    def test_wrong_key_other_name_and_one_changed_letter_do_not_open(self):
        s = v.seal(KEY, "cmd-pc-1.json", "{}")
        head, tail = s.rsplit(".", 1)
        broken = head + "." + ("A" if tail[0] != "A" else "B") + tail[1:]
        for key, name, text in ((OTHER, "cmd-pc-1.json", s), (KEY, "cmd-pc-2.json", s), (KEY, "cmd-pc-1.json", broken),
                                ("", "cmd-pc-1.json", s), (KEY, "cmd-pc-1.json", "FRIDAY1.x")):
            with self.subTest(name=name, key=key[:2]), self.assertRaises(v.VaultError):
                v.unseal(key, name, text)

    def test_recovery_code(self):
        code = v.recovery_code(KEY)
        self.assertEqual(v.from_recovery(code.lower().replace("-", " ")), KEY)
        with self.assertRaises(v.VaultError):
            v.from_recovery("B" + code[1:] if code[0] != "B" else "C" + code[1:])

    @unittest.skipUnless(NODE, "node not installed")
    def test_web_and_desktop_open_each_other(self):
        self.assertEqual(v.unseal(KEY, "a.json", js(op="seal", key=KEY, name="a.json", text=TEXT)["r"]), TEXT)
        self.assertEqual(js(op="open", key=KEY, name="a.json", text=v.seal(KEY, "a.json", TEXT))["r"], TEXT)
        self.assertIn("başka bir anahtarla", js(op="open", key=OTHER, name="a.json", text=v.seal(KEY, "a.json", "x"))["error"])

    @unittest.skipUnless(JAVAC and JAVA, "JDK not installed")
    def test_receiver_and_desktop_open_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = [ROOT / "android-receiver/app/src/main/java/com/aether/alici/Vault.java",
                   ROOT / "tests/java/android/util/Base64.java", ROOT / "tests/java/com/aether/alici/VaultCli.java"]
            r = subprocess.run([JAVAC, "-encoding", "UTF-8", "-d", tmp, *map(str, src)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)

            def run(op, text):
                r = subprocess.run([JAVA, "-cp", tmp, "com.aether.alici.VaultCli", op, KEY, "a.json",
                                    base64.b64encode(text.encode()).decode()], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                return base64.b64decode(r.stdout).decode()
            self.assertEqual(v.unseal(KEY, "a.json", run("seal", TEXT)), TEXT)
            self.assertEqual(run("open", v.seal(KEY, "a.json", TEXT)), TEXT)


@unittest.skipUnless(NODE, "node not installed")
class WebCloud(unittest.TestCase):
    def test_what_the_page_sends_is_sealed(self):
        r = js(op="cloud", key=KEY, store={"memory.json": v.seal(KEY, "memory.json", '{"a":1}')},
               write={"recent.json": "ÇOK GİZLİ SÖZ", "cmd-x-1.json": None})
        self.assertEqual(r["read"]["memory.json"], '{"a":1}')
        self.assertNotIn("GİZLİ", r["sent"])
        self.assertEqual(v.unseal(KEY, "recent.json", r["store"]["recent.json"]), "ÇOK GİZLİ SÖZ")

    def test_wrong_or_missing_key_fails_the_read_and_nothing_is_sent(self):
        sealed = {"memory.json": v.seal(KEY, "memory.json", "{}")}
        for key in (OTHER, ""):
            r = js(op="cloud", key=key, store=dict(sealed), write={"memory.json": "{}"})
            self.assertTrue(r["readError"])
            self.assertEqual(r["sent"], "")
            self.assertEqual(r["store"], sealed)

    def test_moved_memory_tells_the_phone_to_pair_again(self):
        r = js(op="cloud", key="", store={"memory.json": "{}", "moved.json": "{}"}, write={"memory.json": "{}"})
        self.assertIn("karekod", r["readError"])
        self.assertEqual(r["sent"], "")

    def test_a_new_memory_is_sealed_from_the_first_byte(self):
        r = js(op="cloud", key="", store={}, create=True)
        self.assertTrue(v.valid_key(r["memKey"]))
        self.assertEqual(v.unseal(r["memKey"], "memory.json", r["store"]["memory.json"]), "{}")


class FakeGitHub:
    def __init__(self, gists):
        self.gists, self.n, self.fail_patch, self.on_patch = gists, 0, None, None

    def req(self, method, path, token, body=None, etag="", timeout=15.0):
        gid = path.rsplit("/", 1)[-1]
        if method == "POST":
            self.n += 1
            gid = f"new{self.n}"
            self.gists[gid] = {}
        elif gid not in self.gists:
            return 404, {"message": "Not Found"}, ""
        if method == "DELETE":
            del self.gists[gid]
            return 204, None, ""
        if method == "PATCH" and self.fail_patch and self.fail_patch(gid):
            return 502, {"message": "bad gateway"}, ""
        for name, f in ((body or {}).get("files") or {}).items():
            if f is None:
                self.gists[gid].pop(name, None)
            else:
                self.gists[gid][name] = f["content"]
        if method == "PATCH" and self.on_patch:
            self.on_patch(gid)
        return (201 if method == "POST" else 200), {
            "id": gid, "files": {n: {"content": t} for n, t in self.gists[gid].items()}}, "tag"


class Migration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = {"README.md": "x", "memory.json": '{"notes":{"anne":{"value":"Ayşe"}}}', "recent.json": '[{"text":"merhaba"}]',
                    "archive.json": '{"gist": "arch"}', "reminders.json": "[1]", "cmd-pc-1.json": '{"id":"1"}'}
        self.arch = {"README.md": "x", "history-2026-11.json": '[{"text":"eski"}]', "history-2026-12.json": '[{"text":"yeni"}]'}
        self.gh = FakeGitHub({"old": dict(self.old), "arch": dict(self.arch)})
        self.cfg = {"github_token": "t", "gist_id": "old"}
        for p in (mock.patch.object(hub, "_req", side_effect=self.gh.req),
                  mock.patch.object(hub, "settings", side_effect=lambda: dict(self.cfg)),
                  mock.patch.object(hub, "save_settings", side_effect=lambda **k: self.cfg.update(k)),
                  mock.patch.object(hub, "_backup_folder", return_value=Path(self.tmp.name))):
            p.start()
            self.addCleanup(p.stop)

    def test_everything_arrives_sealed_and_the_old_copy_stays(self):
        ok, message = hub.encrypt_memory()
        self.assertTrue(ok, message)
        new = self.cfg["gist_id"]
        for gid, files in self.gh.gists.items():
            if gid.startswith("new"):
                for name, text in files.items():
                    if name != "README.md":
                        self.assertTrue(v.is_sealed(text), f"{gid}/{name} readable on GitHub")
        files, _t, err = hub.read_gist("t", new)
        self.assertEqual(err, "")
        for name in ("memory.json", "recent.json", "reminders.json", "cmd-pc-1.json"):
            self.assertEqual(files[name], self.old[name])
        arch = json.loads(files["archive.json"])["gist"]
        self.assertEqual(hub.read_gist("t", arch)[0]["history-2026-11.json"], self.arch["history-2026-11.json"])
        self.assertEqual({k: t for k, t in self.gh.gists["old"].items() if k != "moved.json"}, self.old)
        self.assertEqual(json.loads(next(Path(self.tmp.name).glob("*.json")).read_text("utf-8"))["hafiza"], self.old)
        # the key is on this computer and in the link, nowhere on GitHub
        self.assertNotIn(self.cfg["memory_secret"], json.dumps(self.gh.gists))

    def test_a_command_sent_during_the_move_is_not_lost(self):
        def late(gid):
            self.gh.gists["old"]["cmd-pc-2.json"] = '{"id":"2"}'
        self.gh.on_patch = late
        self.assertTrue(hub.encrypt_memory()[0])
        self.assertEqual(hub.read_gist("t", self.cfg["gist_id"])[0]["cmd-pc-2.json"], '{"id":"2"}')

    def test_a_failure_leaves_the_old_memory_in_use(self):
        self.gh.fail_patch = lambda gid: gid == "new2"
        ok, message = hub.encrypt_memory()
        self.assertFalse(ok)
        self.assertEqual(self.cfg["gist_id"], "old")
        self.assertFalse(self.cfg.get("memory_secret"))
        self.assertEqual(set(self.gh.gists), {"old", "arch"})
        self.assertEqual(self.gh.gists["old"], self.old)

    def test_wrong_key_on_this_computer_writes_nothing(self):
        hub.encrypt_memory()
        before = json.dumps(self.gh.gists)
        self.cfg["memory_secret"] = OTHER
        files, _t, err = hub.read_gist("t", self.cfg["gist_id"])
        self.assertEqual(files, {})
        self.assertIn("anahtar", err)
        hub._cycle()
        self.assertIn("hata", hub._state["status"])
        self.assertEqual(json.dumps(self.gh.gists), before)

    def test_recovery_text_brings_the_memory_back_and_a_wrong_one_changes_nothing(self):
        gid = "0123456789abcdef0123456789abcdef"
        self.gh.gists[gid] = {"memory.json": v.seal(KEY, "memory.json", "{}")}
        ok, _m = hub.restore_memory(f"{v.recovery_code(OTHER)}\nkimlik: {gid}")
        self.assertFalse(ok)
        self.assertEqual(self.cfg["gist_id"], "old")
        ok, message = hub.restore_memory(f"{v.recovery_code(KEY)}\n\nOrtak hafıza kimliği: {gid}")
        self.assertTrue(ok, message)
        self.assertEqual((self.cfg["gist_id"], self.cfg["memory_secret"]), (gid, KEY))

    def test_an_unreadable_archive_is_never_overwritten(self):
        saved = {k: hub._state[k] for k in ("arch_queue", "arch_last", "arch_id")}
        self.addCleanup(hub._state.update, saved)
        line = {"ts": "2026-12-22T10:00:00", "device": "pc", "text": "son"}
        for broken in ("{bozuk", None):
            hub._state.update(arch_queue=[line], arch_last=0.0, arch_id="arch" if broken else "yok")
            if broken:
                self.gh.gists["arch"]["history-2026-12.json"] = broken
            with mock.patch.object(hub, "write_files") as w:
                hub._archive_flush("t", {}, 1e9)
            w.assert_not_called()
            self.assertEqual(hub._state["arch_queue"], [line])

    def test_setup_link_carries_the_key_and_the_key_is_protected_at_rest(self):
        self.cfg["memory_secret"] = KEY
        with mock.patch.object(hub, "github_login", return_value="u"):
            blob = hub.setup_link("").split("#s=")[1]
        self.assertEqual(json.loads(base64.urlsafe_b64decode(blob + "=" * (-len(blob) % 4)))["m"], KEY)
        from memory import secret_storage
        self.assertTrue(secret_storage._sensitive("memory_secret"))
        self.assertTrue(secret_storage._sensitive("pairing_secret"))


class BackupFolder(unittest.TestCase):
    def test_is_in_fridays_own_folder(self):
        self.assertEqual(hub._backup_folder().name, "yedek")
        self.assertEqual(hub._backup_folder().parent.parent, Path.home())


class Publishing(unittest.TestCase):
    def test_every_script_of_the_page_gets_the_build_stamp(self):
        """setup_link.js had an underscore the stamping pattern missed: a phone could run last week's copy."""
        import re
        wf = (ROOT / ".github/workflows/pages.yml").read_text("utf-8")
        pattern = re.search(r's#src=\\"(.+?)\\"#src=', wf).group(1)
        page = (ROOT / "web/index.html").read_text("utf-8")
        for name in re.findall(r'<script src="([^"]+)"', page):
            self.assertRegex(name, f"^{pattern}$")


class SetupNeverReplacesAWorkingMemory(unittest.TestCase):
    def test_a_temporary_error_does_not_open_a_new_empty_memory(self):
        from plugins import friday_everywhere as fe
        with mock.patch.object(hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), \
                mock.patch.object(hub, "read_gist", return_value=({}, "", "timed out")), \
                mock.patch.object(hub, "create_gist") as create, mock.patch.object(hub, "save_settings") as save:
            out = fe.run({"action": "setup"})
        create.assert_not_called()
        save.assert_not_called()
        self.assertIn("değiştirmedim", out)


if __name__ == "__main__":
    unittest.main()
