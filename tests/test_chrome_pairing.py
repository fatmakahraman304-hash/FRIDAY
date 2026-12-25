"""The Chrome bridge: both ends prove they hold the owner's pairing secret (2026-12-22 review, P1 2.1).

Fake clients against FRIDAY's real server, and the real extension code (under node) against a fake
FRIDAY. Nothing here opens Chrome.
"""
import asyncio
import json
import secrets
import shutil
import socket
import subprocess
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import chrome_bridge as cb

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
SECRET = "cd" * 32


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeExtension:
    """A client that speaks the extension's side, with whatever secret it is given."""

    def __init__(self, port, secret, origin=cb.ORIGIN, answer=True):
        from websockets.sync.client import connect
        self.ws = connect(f"ws://127.0.0.1:{port}/bridge", origin=origin)
        self.challenge = json.loads(self.ws.recv(5))["challenge"]
        self.nonce = secrets.token_hex(16)
        hello = {"hello": "friday-bridge", "version": cb.shipped_version(), "nonce": self.nonce}
        if secret:
            hello["proof"] = cb.proof(secret, "ext", self.challenge, self.nonce)
        self.ws.send(json.dumps(hello))
        self.secret = secret
        self.answer = answer

    def first(self):
        return json.loads(self.ws.recv(5))

    def serve(self):
        def loop():
            try:
                for raw in self.ws:
                    msg = json.loads(raw)
                    if "id" in msg and self.answer:
                        self.ws.send(json.dumps({"id": msg["id"], "ok": True, "result": {"version": "fake"}}))
            except Exception:
                pass
        threading.Thread(target=loop, daemon=True).start()


class Server(unittest.TestCase):
    def setUp(self):
        self.port = free_port()
        self.p = mock.patch.object(cb, "pairing_secret", return_value=SECRET)
        self.p.start()
        self.bridge = cb.Bridge(port=self.port).start()

    def tearDown(self):
        self.bridge.stop()
        self.p.stop()

    def test_right_secret_both_ways(self):
        ext = FakeExtension(self.port, SECRET)
        welcome = ext.first()["welcome"]
        self.assertEqual(welcome, cb.proof(SECRET, "srv", ext.nonce, ext.challenge))   # FRIDAY proved itself
        ext.serve()
        for _ in range(50):
            if self.bridge.connected():
                break
            time.sleep(0.05)
        self.assertEqual(self.bridge.call("ping", 5), {"version": "fake"})

    def test_wrong_secret_is_closed_and_cannot_push_the_real_one_aside(self):
        good = FakeExtension(self.port, SECRET)
        good.first()
        good.serve()
        time.sleep(0.2)
        bad = FakeExtension(self.port, "ef" * 32)
        with self.assertRaises(Exception):
            bad.first()                                       # closed without a welcome
        self.assertTrue(self.bridge.connected())
        self.assertEqual(self.bridge.call("ping", 5), {"version": "fake"})

    def test_no_proof_gets_nothing_and_is_never_used(self):
        anon = FakeExtension(self.port, "")
        anon.ws.send(json.dumps({"id": 1, "ok": True, "result": "x"}))
        time.sleep(0.3)
        self.assertFalse(self.bridge.connected())

    def test_unpaired_computer_asks_the_owner(self):
        with mock.patch.object(cb, "pairing_secret", return_value=""), \
                mock.patch("core.confirm.request", return_value="[CONFIRMATION_PENDING]") as ask:
            anon = FakeExtension(self.port, "")
            self.assertEqual(anon.first(), {"pair": "needed"})
            end = time.monotonic() + 5
            while not ask.called and time.monotonic() < end:
                time.sleep(0.05)
        self.assertFalse(self.bridge.connected())
        self.assertEqual(ask.call_args.args[0], "chrome-pairing")

    def test_web_page_origin_still_refused(self):
        from websockets.exceptions import InvalidStatus
        with self.assertRaises(InvalidStatus):
            FakeExtension(self.port, SECRET, origin="https://evil.example")


class Pairing(unittest.TestCase):
    def test_secret_is_created_only_on_yes_and_written_for_the_extension(self):
        saved = {}
        with mock.patch.object(cb, "PAIRING_FILE", Path(self._tmp()) / "pairing.json"), \
                mock.patch("memory.config_manager.save_plugin_config", side_effect=lambda ns, v: saved.update(v)):
            s = cb.create_pairing()
            self.assertEqual(json.loads(cb.PAIRING_FILE.read_text())["secret"], s)
        self.assertEqual(saved["pairing_secret"], s)
        self.assertEqual(len(s), 64)

    def test_pairing_file_is_never_committed(self):
        self.assertIn("browser_bridge/pairing.json", (ROOT / ".gitignore").read_text())

    def _tmp(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        return d


@unittest.skipUnless(NODE, "node not installed")
class ExtensionSide(unittest.TestCase):
    """The real background.js against a fake FRIDAY."""

    def _run(self, secret, server_secret, welcome_ok=True):
        """On a busy machine node may not have started its first call when its time is up: then it gets more of it."""
        for milliseconds in ("2500", "12000"):
            result = self._once(secret, server_secret, welcome_ok, milliseconds)
            if "hello" in result:
                break
        return result

    def _once(self, secret, server_secret, welcome_ok, milliseconds):
        port = free_port()
        result = {}

        async def handler(conn):
            challenge = secrets.token_hex(16)
            await conn.send(json.dumps({"challenge": challenge}))
            hello = json.loads(await conn.recv())
            result["hello"] = hello
            nonce = hello.get("nonce", "")
            welcome = cb.proof(server_secret, "srv", nonce, challenge) if welcome_ok else "00" * 32
            try:                                     # hanging up on a fake FRIDAY, before or after the ping, is no answer either
                await conn.send(json.dumps({"welcome": welcome}))
                await conn.send(json.dumps({"id": 7, "op": "ping"}))
                result["reply"] = json.loads(await asyncio.wait_for(conn.recv(), 1.5))
            except Exception as e:
                result["reply"] = None

        async def main():
            from websockets.asyncio.server import serve
            async with serve(handler, "127.0.0.1", port):
                proc = await asyncio.create_subprocess_exec(
                    NODE, str(ROOT / "tests" / "js" / "bridge_extension.js"), str(port), secret, milliseconds,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                out, err = await proc.communicate()
                result["carried"] = json.loads(out.decode() or "[]")
                result["err"] = err.decode()[-400:]
        asyncio.run(main())
        return result

    def test_extension_proves_itself_and_works_with_the_real_friday(self):
        r = self._run(SECRET, SECRET)
        self.assertTrue(r["hello"].get("proof"), r.get("err"))
        self.assertEqual(r["reply"]["id"], 7)

    def test_extension_ignores_a_fake_friday(self):
        r = self._run(SECRET, "ef" * 32)                       # the server does not know the secret
        self.assertIn("hello", r, r.get("err"))                # it did meet the fake one
        self.assertIsNone(r["reply"])
        self.assertEqual(r["carried"], [])

    def test_unpaired_extension_sends_no_proof(self):
        r = self._run("", SECRET)
        self.assertNotIn("proof", r["hello"])
        self.assertIsNone(r["reply"])


class SiteLimits(unittest.TestCase):
    def test_cookies_and_file_ops_only_where_needed(self):
        js = (ROOT / "browser_bridge" / "background.js").read_text(encoding="utf-8")
        self.assertIn("if (!COOKIE_HOSTS.test(hostOf(msg.url))) throw", js)
        self.assertIn("inPage((await attachTab(job)).id, opAttached", js)
        self.assertIn("if (!trusted) return;", js)


if __name__ == "__main__":
    unittest.main()
