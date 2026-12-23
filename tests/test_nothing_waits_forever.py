"""Something that never answers — a tool, a website, a pulled-out headset — must not take the voice down with it."""
import asyncio
import http.server
import sys
import threading
import time
import types
import unittest
from unittest import mock

from core import audio_devices, toolwait
from core.tasks import web


class Drip(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        try:
            for _ in range(100):
                self.wfile.write(b"a")
                self.wfile.flush()
                time.sleep(0.1)
        except OSError:
            return                                      # the reader hung up, as it should

    def log_message(self, *args):
        """Quiet."""


class NothingWaitsForever(unittest.TestCase):
    def test_stuck_tools_leave_the_voice_and_new_tools_alone(self):
        let_go = threading.Event()

        async def main():
            for i in range(35):                          # more than the 32 threads FRIDAY's shared pool has
                asyncio.create_task(toolwait.run(f"takılan{i}", lambda: let_go.wait(30), wait=0.2))
            await asyncio.sleep(0.5)
            new = await toolwait.run("saat", lambda: "12:00", wait=2)
            shared = await asyncio.wait_for(asyncio.to_thread(lambda: "ses"), 2)
            names = {n for n, _ in toolwait.unfinished()}
            let_go.set()
            return new, shared, names
        try:
            new, shared, names = asyncio.run(main())
        finally:
            let_go.set()
        self.assertEqual((new, shared), ("12:00", "ses"))
        self.assertIn("takılan0", names)
        self.assertNotIn("saat", names)

    def test_too_many_stuck_tools_is_said_not_hidden(self):
        let_go, ran = threading.Event(), []
        until = time.monotonic() + 10
        while toolwait.unfinished() and time.monotonic() < until:      # those of the test before are still on their way out
            time.sleep(0.02)

        async def main():
            asyncio.create_task(toolwait.run("video", lambda: let_go.wait(30), wait=0.1))
            await asyncio.sleep(0.3)
            return await toolwait.run("saat", lambda: ran.append(1), wait=1)
        with mock.patch.object(toolwait, "MOST", len(toolwait.unfinished()) + 1):
            try:
                out = asyncio.run(main())
            finally:
                let_go.set()
        self.assertIn("NOT started", out)
        self.assertIn("video", out)
        self.assertEqual(ran, [])

    def test_a_dripping_site_is_given_up(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Drip)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        began = time.monotonic()
        with mock.patch.object(web, "check_url", lambda u: u), mock.patch.object(web, "_WHOLE", 1), \
                self.assertRaisesRegex(web.FetchError, "too slow"):
            web.fetch_document(f"http://127.0.0.1:{server.server_port}/")
        self.assertLess(time.monotonic() - began, 6)

    def test_a_speaker_that_never_finishes_is_given_up(self):
        stopped = []
        sd = types.SimpleNamespace(get_stream=lambda: types.SimpleNamespace(active=True), stop=lambda: stopped.append(1))
        with mock.patch.dict(sys.modules, {"sounddevice": sd}):
            self.assertFalse(audio_devices.wait_played(0.1, grace=0.1))
            self.assertEqual(stopped, [1])
            sd.get_stream = lambda: types.SimpleNamespace(active=False)
            self.assertTrue(audio_devices.wait_played(5))


if __name__ == "__main__":
    unittest.main()
