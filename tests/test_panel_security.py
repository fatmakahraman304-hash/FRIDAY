"""The phone panel (nihai 2.6): revoking closes what is already open, and a stranger on the Wi-Fi cannot fill the
memory or leave the uploads folder. Real server on a free port with real sockets."""
import asyncio
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import httpx

from dashboard import server as srv


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(srv._DEPS_OK, "requires FastAPI and uvicorn")
class Panel(unittest.TestCase):
    def setUp(self):
        import uvicorn
        old = srv.ACTIVE
        self.addCleanup(lambda: setattr(srv, "ACTIVE", old))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.panel = srv.DashboardServer()
        self.panel._uploads_dir = Path(self.tmp.name) / "uploads"
        self.panel._uploads_dir.mkdir()
        self.port = free_port()
        self.uv = uvicorn.Server(uvicorn.Config(self.panel.app, host="127.0.0.1", port=self.port, log_level="error"))

        async def main():
            self.panel._loop = asyncio.get_running_loop()
            await self.uv.serve()
        self.thread = threading.Thread(target=lambda: asyncio.run(main()), daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.uv.started:
                break
            time.sleep(0.02)
        self.addCleanup(self._stop)
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=10)
        self.addCleanup(self.http.close)

    def _stop(self):
        self.uv.should_exit = True
        self.thread.join(10)

    def _pair(self):
        r = self.http.post("/login", json={"pin": self.panel.new_key()}).json()
        return r["token"], r["device_token"]

    def _ws(self, path):
        from websockets.sync.client import connect
        ws = connect(f"ws://127.0.0.1:{self.port}{path}", open_timeout=5)
        self.addCleanup(ws.close)
        return ws

    def _closed(self, ws, within=4.0):
        from websockets.exceptions import ConnectionClosed
        end = time.monotonic() + within
        while time.monotonic() < end:
            try:
                ws.recv(timeout=0.3)
            except TimeoutError:
                continue
            except ConnectionClosed as e:
                return e.rcvd.code if e.rcvd else True
        return False

    def test_revoke_closes_idle_phones_screens_and_microphones_at_once(self):
        mine, _d = self._pair()
        lost, lost_device = self._pair()
        hello = self.panel._screens.hello("TV")
        self.panel._screens.approve(hello["code"])
        tv = self.panel._screens.poll(hello["screen_id"])["token"]
        qr_on_show = self.panel.new_key()
        my_ws = self._ws(f"/ws?token={mine}")
        sockets = [self._ws(f"/ws?token={lost}"), self._ws(f"/ws?token={tv}"), self._ws(f"/ws/phone-audio?token={lost}")]
        time.sleep(0.3)
        r = self.http.post("/api/revoke-devices", headers={"Authorization": f"Bearer {mine}"}).json()
        self.assertEqual((r["ok"], r["screens_ended"], r["closed"]), (True, 1, 3))
        for ws in sockets:
            self.assertEqual(self._closed(ws), 4001)               # nothing was broadcast: they were idle
        self.assertFalse(self._closed(my_ws, 0.8))                 # the phone that pressed it stays
        self.assertEqual(self.http.post("/api/device-login", json={"device_token": lost_device}).status_code, 401)
        self.assertEqual(self.http.get("/api/files", headers={"Authorization": f"Bearer {lost}"}).status_code, 401)
        self.assertEqual(self.http.post("/login", json={"pin": qr_on_show}).status_code, 401)

    def test_revoke_from_the_computer_keeps_nobody(self):
        tok, _d = self._pair()
        ws = self._ws(f"/ws?token={tok}")
        time.sleep(0.2)
        from plugins import friday_everywhere
        with mock.patch.object(srv, "ACTIVE", self.panel):
            out = friday_everywhere.run({"action": "revoke_panel"})
        self.assertIn("kestim", out)
        self.assertEqual(self._closed(ws), 4001)
        self.assertEqual(self.panel._tokens, {})

    def test_large_bodies_are_refused_before_pairing(self):
        big = b'{"pin": "' + b"A" * (2 * 1024 * 1024) + b'"}'
        self.assertEqual(self.http.post("/login", content=big).status_code, 413)

        def drip():                                               # no Content-Length: counted as it arrives
            for _ in range(40):
                yield b"A" * 65536
        try:
            self.assertEqual(self.http.post("/login", content=drip()).status_code, 413)
        except httpx.HTTPError:
            pass                                                  # cut off while still sending: refused too
        self.assertEqual(self.http.post("/login", json={"pin": "YANLIS"}).status_code, 401)   # still answers

    def test_uploads_still_work_and_downloads_stay_in_the_folder(self):
        tok, _d = self._pair()
        h = {"Authorization": f"Bearer {tok}"}
        r = self.http.post("/api/upload", headers=h, files={"file": ("plan.txt", b"x" * 600_000)})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(self.http.get("/uploads/plan.txt", params={"token": tok}).content), 600_000)
        (Path(self.tmp.name) / "gizli.txt").write_text("s")
        for name in ("..%2Fgizli.txt", "%2E%2E%5Cgizli.txt", "C:gizli.txt"):
            with self.subTest(name):
                self.assertNotEqual(self.http.get(f"/uploads/{name}", params={"token": tok}).status_code, 200)

    def test_plain_http_is_only_an_explicit_choice(self):
        self.assertTrue(srv.https_wanted({}))
        self.assertFalse(srv.https_wanted({"dashboard_https": False}))


if __name__ == "__main__":
    unittest.main()
