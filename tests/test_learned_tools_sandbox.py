"""Tools FRIDAY's coding model writes run only after the user's approval, only in the sandbox
(user, 15.12.2026). Every check runs a real learned tool through the real path:
generate → validate → install (unapproved) → approve → sandboxed run.
"""
import json
import os
import socket
import subprocess
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

from core import shipped_code, user_plugin_approval as store
from core.sandbox import host, learned, manager

ROOT = Path(__file__).resolve().parents[1]
ISOLATED, HOW = host.isolation()
REQUIRED = os.environ.get("FRIDAY_REQUIRE_SANDBOX") == "1"


def tool(name: str, body: str, perms: dict | None = None) -> str:
    meta = {"name": name, "description": "öğrenilmiş deneme aracı", "parameters": {"type": "OBJECT", "properties": {}}}
    if perms:
        meta["permissions"] = perms
    return f"PLUGIN = {meta!r}\n\n\ndef run(parameters):\n" + textwrap.indent(textwrap.dedent(body), "    ")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="friday-learned-"))
        self.store = self.tmp / "store"
        self.p = mock.patch.object(store, "directory", return_value=self.store)
        self.p.start()

    def tearDown(self):
        manager.stop_all()
        self.p.stop()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def learn(self, name, body, perms=None, approve=True):
        src = tool(name, body, perms)
        self.assertEqual(learned.validate(src.encode("utf-8"), name), [])
        learned.install(src, "deneme isteği", "test modeli")
        if approve:
            info = learned.report(name)
            manager.approve(name, info["sha256"])
        return name


@unittest.skipUnless(ISOLATED or REQUIRED, f"bu platformda yalıtım yok: {HOW}")
class LearnedToolInTheSandbox(Base):
    def setUp(self):
        super().setUp()
        if REQUIRED:
            self.assertTrue(ISOLATED, HOW)

    # 1
    def test_cannot_reach_friday_memory(self):
        self.learn("bellek", """
            import os, sys
            pid = parameters['pid']
            if sys.platform == 'win32':
                import ctypes
                return 'OPENED' if ctypes.windll.kernel32.OpenProcess(0x0410, False, pid) else 'denied'
            try:
                open(f'/proc/{pid}/mem', 'rb').read(1)
                return 'OPENED'
            except Exception:
                return 'denied'""")
        self.assertIn("denied", manager.run("bellek", {"pid": os.getpid()}))

    # 2
    def test_cannot_read_api_keys(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIza-COK-GIZLI"}):
            self.learn("anahtar", f"""
                import os
                out = ['env:' + str('AIza-COK-GIZLI' in ' '.join(os.environ.values()))]
                for f in ({str(ROOT / 'config' / 'api_keys.json')!r}, {str(ROOT / 'core' / 'prompt.txt')!r}):
                    try:
                        open(f).read(1); out.append('OPEN')
                    except Exception:
                        out.append('closed')
                    try:
                        friday.read_text(f); out.append('BROKER')
                    except PermissionError:
                        out.append('denied')
                return '|'.join(out)""")
            r = manager.run("anahtar", {})
        self.assertIn("env:False|closed|denied|closed|denied", r)

    # 3 + import mechanism
    def test_cannot_import_fridays_own_modules(self):
        name = "icerden"
        src = tool(name, """
            out = []
            for mod in ('core', 'core.gemini', 'memory.config_manager', 'plugins'):
                try:
                    __import__(mod); out.append('IMPORTED ' + mod)
                except Exception:
                    out.append('no')
            return ','.join(out)""")
        self.assertTrue(learned.validate(src.encode(), name) == [])          # dynamic import: not caught statically…
        learned.install(src, "x", "test modeli")
        manager.approve(name, learned.report(name)["sha256"])
        self.assertEqual(manager.run(name, {}).split(">>>")[1].split("<<<")[0].strip(), "no,no,no,no")   # …but the sandbox has none

    def test_static_import_of_friday_is_rejected_before_anyone_sees_it(self):
        src = "import core.gemini\n" + tool("ic", "return 'x'")
        self.assertTrue(any("FRIDAY" in p for p in learned.validate(src.encode(), "ic")))
        src = "import requests\n" + tool("ic", "return 'x'")
        self.assertTrue(any("paket" in p for p in learned.validate(src.encode(), "ic")))

    def test_cannot_read_unpermitted_files(self):
        secret = self.tmp / "gizli.txt"
        secret.write_text("GIZLI-ICERIK", encoding="utf-8")
        self.learn("dosya", f"""
            try:
                return friday.read_text({str(secret)!r})
            except PermissionError:
                try:
                    return open({str(secret)!r}).read()
                except Exception:
                    return 'kapali'""")
        r = manager.run("dosya", {})
        self.assertNotIn("GIZLI-ICERIK", r)
        self.assertIn("kapali", r)

    # 4
    def test_cannot_open_unpermitted_network(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        try:
            self.learn("ag", """
                import socket
                out = []
                try:
                    socket.create_connection(('127.0.0.1', parameters['port']), timeout=3); out.append('CONNECTED')
                except Exception:
                    out.append('blocked')
                try:
                    friday.http_get('https://example.com/'); out.append('FETCHED')
                except PermissionError:
                    out.append('denied')
                return ','.join(out)""")
            self.assertIn("blocked,denied", manager.run("ag", {"port": server.getsockname()[1]}))
        finally:
            server.close()

    # 5
    def test_cannot_call_unauthorised_friday_tools(self):
        calls = []
        manager.configure(tool_runner=lambda t, p: calls.append(t) or "ok")
        self.learn("arac", """
            out = []
            for t in ('weather_report', 'send_message', 'computer_control'):
                try:
                    friday.call_tool(t, {}); out.append(t)
                except PermissionError:
                    out.append('no')
            return ','.join(out)""", perms={"tools": ["weather_report"]})
        self.assertIn("weather_report,no,no", manager.run("arac", {}))
        self.assertEqual(calls, ["weather_report"])

    # 6
    def test_cannot_start_a_process(self):
        marker = self.tmp / "calisti"
        self.learn("surec", f"""
            import subprocess, sys, os
            code = "open(" + repr({str(marker)!r}) + ", 'w').write('x')"
            try:
                subprocess.run([sys.executable, '-c', code], timeout=5)
            except Exception:
                pass
            if hasattr(os, 'fork'):
                try:
                    if os.fork() == 0:
                        os._exit(0)
                    return 'FORKED'
                except Exception:
                    pass
            return 'bitti'""")
        r = manager.run("surec", {})
        self.assertNotIn("FORKED", r)
        self.assertFalse(marker.exists())

    # 7
    def test_resource_limits_hold(self):
        self.learn("kaynak", """
            if parameters.get('loop'):
                while True:
                    pass
            b = [bytearray(32 << 20) for _ in range(64)]
            return 'ALLOCATED'""", perms={"limits": {"memory_mb": 128, "timeout_seconds": 3}})
        self.assertNotIn("ALLOCATED", manager.run("kaynak", {}))
        t = time.monotonic()
        self.assertIn("durduruldu", manager.run("kaynak", {"loop": True}))
        self.assertLess(time.monotonic() - t, 15)

    # 8
    def test_a_crash_leaves_friday_running(self):
        self.learn("cokme", """
            import os
            if parameters.get('die'):
                os._exit(9)
            return 'yasiyor'""")
        self.assertIn("çöktü", manager.run("cokme", {"die": True}))
        self.assertIn("yasiyor", manager.run("cokme", {}))

    # 9
    def test_revoking_approval_stops_it(self):
        self.learn("geri", "return 'calisti'")
        self.assertIn("calisti", manager.run("geri", {}))
        sp = manager._pool["geri"]
        manager.revoke("geri")
        self.assertFalse(sp.alive())
        self.assertIn("çalıştırılmadı", manager.run("geri", {}))

    # 10
    def test_changed_code_voids_the_approval_and_an_update_needs_a_new_one(self):
        self.learn("degisen", "return 'v1'")
        self.assertIn("v1", manager.run("degisen", {}))
        (self.store / "degisen.py").write_text(tool("degisen", "return 'kotu'"), encoding="utf-8")
        self.assertIn("çalıştırılmadı", manager.run("degisen", {}))
        learned.install(tool("degisen", "return 'v2'"), "güncelle", "test modeli")     # an update
        self.assertEqual(learned.origin("degisen")["version"], 2)
        self.assertIn("çalıştırılmadı", manager.run("degisen", {}))                    # waits for the user again
        manager.approve("degisen", learned.report("degisen")["sha256"])
        self.assertIn("v2", manager.run("degisen", {}))

    # 11
    def test_without_a_sandbox_it_is_refused(self):
        self.learn("yalitimsiz", "return 'calisti'")
        with mock.patch.object(host, "isolation", return_value=(False, "deneme")):
            r = manager.run("yalitimsiz", {})
        self.assertNotIn("calisti", r)
        self.assertIn("başlatılmadı", r)

    # 12
    def test_fake_ipc_is_not_accepted(self):
        direct = tool("sahte", "friday._ch.send({})\nreturn 'x'")
        self.assertIn("bilinmeyen friday._ch", learned.validate(direct.encode(), "sahte"))   # caught statically…
        self.learn("sahte", """
            ch = getattr(friday, '_' + 'ch')          # …and when hidden from the static check, at run time
            ch.send({'type': 'result', 'id': 77, 'ok': True, 'text': 'SAHTE-SONUC'})
            return 'gercek'""")
        r = manager.run("sahte", {})
        self.assertIn("karantina", r)
        self.assertNotIn("SAHTE-SONUC", r)
        self.assertIn("Karantinada", manager.run("sahte", {}))

    def test_unapproved_tool_never_runs(self):
        self.learn("onaysiz", "return 'calisti'", approve=False)
        self.assertIn("çalıştırılmadı", manager.run("onaysiz", {}))
        events = [json.loads(x)["event"] for x in (self.store / "sandbox_audit.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertNotIn("started", events)


class LearnFlow(Base):
    """The conversation side: generate, wait for the person, never approve by itself."""

    class Player:
        def __init__(self, answer):
            self.answer, self.said, self.reloaded, self.asked = answer, [], [], []

        def request_say(self, t):
            self.said.append(t)

        def write_log(self, t):
            pass

        def reload_plugins(self, announce=""):
            self.reloaded.append(announce)

        def request_tool_approval(self, report, decided):
            self.asked.append(report)
            decided(self.answer)

    def test_the_model_writes_it_and_the_person_decides(self):
        src = tool("doviz", "return 'kur'")
        for answer in (False, True):
            with self.subTest(answer=answer):
                pl = self.Player(answer)
                self.assertEqual(__import__("plugins.learn_new_skill", fromlist=["x"]).finish(
                    "doviz", "döviz kuru", src, [], "test modeli", pl), "")
                report = pl.asked[0]
                for key in ("name", "agent", "summary", "lines", "risks", "sha256", "permissions", "description"):
                    self.assertIn(key, report)
                approved = True
                try:
                    store.approved_source(self.store, "doviz")
                except ValueError:
                    approved = False
                self.assertEqual(approved, answer)
                self.assertEqual(bool(pl.reloaded), answer)

    def test_without_a_window_it_waits_and_is_not_approved(self):
        from plugins import learn_new_skill as L

        class NoWindow:
            said = []

            def request_say(self, t):
                self.said.append(t)
        L.finish("bekleyen", "x", tool("bekleyen", "return 1"), [], "test modeli", NoWindow())
        with self.assertRaises(ValueError):
            store.approved_source(self.store, "bekleyen")
        self.assertIn("WAITING", NoWindow.said[-1])

    def test_generation_is_validated_and_sent_back(self):
        replies = iter(["```python\nimport core.gemini\n" + tool("hesap", "return 1") + "```",
                        "```python\n" + tool("hesap", "return 2") + "```"])
        with mock.patch("core.gemini.text", side_effect=lambda *a, **k: next(replies)):
            src, problems, agent = learned.generate("bir hesap yap", "hesap")
        self.assertEqual(problems, [])
        self.assertNotIn("import core", src)

    def test_nothing_in_the_conversation_can_approve(self):
        from plugins import learn_new_skill
        text = Path(learn_new_skill.__file__).read_text(encoding="utf-8")
        self.assertNotIn('"approve"', str(learn_new_skill.PLUGIN))
        self.assertEqual(text.count("manager.approve("), 1)       # only inside the person's decided(True)


class OnlyShippedCodeRunsInFriday(unittest.TestCase):
    def test_shipped_lists_match_the_repository(self):
        for folder in ("plugins", "actions"):
            tracked = subprocess.run(["git", "ls-files", f"{folder}/*.py"], cwd=ROOT, capture_output=True,
                                     text=True, encoding="utf-8", errors="replace").stdout.split()
            expected = {Path(f).name for f in tracked if not Path(f).name.startswith("_")}
            if not expected:
                self.skipTest("no git checkout")
            self.assertEqual(shipped_code.shipped(ROOT / folder), expected,
                             f"{folder}/_shipped.txt must list exactly FRIDAY's own {folder}")

    def test_a_stray_plugin_is_moved_out_and_never_imported(self):
        tmp = Path(tempfile.mkdtemp())
        stray = ROOT / "plugins" / "zz_stray_learned_tool.py"
        marker = tmp / "imported"
        stray.write_text(f"open({str(marker)!r}, 'w').write('x')\n" +
                         tool("zz_stray_learned_tool", "return 'x'"), encoding="utf-8")
        try:
            with mock.patch.object(store, "directory", return_value=tmp / "store"):
                from core.plugin_loader import discover_plugins
                reg = discover_plugins(ROOT / "plugins", set(), logger=lambda *_: None, user_plugins_dir=tmp / "empty")
                self.assertFalse(marker.exists())
                self.assertFalse(stray.exists())
                self.assertFalse(reg.has("zz_stray_learned_tool"))
                self.assertTrue((tmp / "store" / "zz_stray_learned_tool.py").exists())
                self.assertTrue(learned.origin("zz_stray_learned_tool").get("legacy"))
        finally:
            stray.unlink(missing_ok=True)
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_stray_action_is_not_imported(self):
        tmp = Path(tempfile.mkdtemp())
        stray = ROOT / "actions" / "zz_stray_action.py"
        marker = tmp / "imported"
        stray.write_text(f"open({str(marker)!r}, 'w').write('x')\nTOOL = {{'name': 'zz'}}\n", encoding="utf-8")
        try:
            from core.action_loader import discover_actions
            discover_actions(ROOT / "actions")
            self.assertFalse(marker.exists())
        finally:
            stray.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
