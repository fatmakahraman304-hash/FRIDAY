"""A website open in the browser here, or a stranger on the Wi-Fi, gets nothing from FRIDAY's own little servers."""
import asyncio
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import httpx

from core import web_studio
from dashboard import devices
from dashboard import server as ds

BASE = "https://127.0.0.1:8001"


@unittest.skipUnless(ds._DEPS_OK, "requires FastAPI and uvicorn")
class PhoneServer(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.server = ds.DashboardServer()

    def client(self, base=BASE, who="127.0.0.1"):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.server.app, client=(who, 5)), base_url=base)

    async def hello(self, base=BASE, who="127.0.0.1", **headers):
        async with self.client(base, who) as c:
            return await c.post("/api/screen/hello", content='{"local":true}', headers=headers)

    async def test_a_website_cannot_call_itself_this_computers_screen(self):
        for base, headers in ((BASE, {"Origin": "https://kotu.example"}), (BASE, {"Origin": "null"}),
                              (BASE, {"Origin": "http://127.0.0.1:5555"}),                       # a page from another local server
                              ("https://kotu.example:8001", {"Origin": "https://kotu.example:8001"}),   # its name points here
                              ("https://kotu.example:8001", {})):
            with self.subTest(base=base, headers=headers):
                r = await self.hello(base, **headers)
                self.assertEqual(r.status_code, 403)
                self.assertNotIn("token", r.json())
        self.assertEqual(self.server._screens.listing(), [])

    async def test_our_own_page_still_can(self):
        for headers in ({"Origin": BASE}, {}):
            r = await self.hello(**headers)
            self.assertTrue(self.server._screens.screen_for_token(r.json()["token"]))

    async def test_a_tv_elsewhere_still_gets_only_a_code(self):
        r = await self.hello("https://192.168.1.5:8001", "192.168.1.9", Origin="https://192.168.1.5:8001")
        self.assertEqual((r.status_code, r.json()["state"], "token" in r.json()), (200, "waiting", False))

    async def test_nothing_private_without_a_session(self):
        known_open = {"/", "/login", "/auto-login", "/tv", "/api/info", "/api/screen/hello", "/api/screen/poll", "/assets/{name}", "/api/device-login"}
        seen = 0
        async with self.client(who="192.168.1.9") as c:
            for route in self.server.app.routes:
                for method in getattr(route, "methods", None) or ():
                    if route.path in known_open or method in ("HEAD", "OPTIONS"):
                        continue
                    r = await c.request(method, route.path.replace("{task_id}", "1").replace("{filename}", "a.txt"), content="{}")
                    seen += 1
                    self.assertIn(r.status_code, (401, 403), f"{method} {route.path}")
        self.assertGreater(seen, 12)

    async def test_a_sleeping_phone_does_not_keep_the_others_waiting(self):
        got = []

        class Phone:
            def __init__(self, asleep):
                self.asleep = asleep

            async def send_json(self, msg):
                if self.asleep:
                    await asyncio.sleep(60)
                got.append(msg)

            async def close(self, code=1000):
                """Nothing to close."""
        asleep, awake = Phone(True), Phone(False)
        self.server._tokens["t"] = time.time()
        self.server._clients = {asleep: "t", awake: "t"}
        with mock.patch.object(ds, "_SEND_WAIT", 0.3):
            began = time.monotonic()
            await self.server.broadcast({"type": "x"})
        self.assertLess(time.monotonic() - began, 3)
        self.assertEqual((got, list(self.server._clients)), ([{"type": "x"}], [awake]))

    def test_made_up_names_do_not_pile_up(self):
        found, screens = devices.Discovery(dict), devices.ScreenRegistry()
        for i in range(200):
            found.note({"id": f"sahte{i}", "name": "x"})
        self.assertEqual(len(found.peers()), devices.MOST_PEERS)
        with mock.patch.object(devices.time, "time", return_value=1000.0):
            for _ in range(5):
                screens.hello()
        screens.add_local()
        screens.hello()
        self.assertEqual(len(screens._screens), 2)


class Preview(unittest.TestCase):
    def test_only_the_opened_site_and_only_from_here(self):
        root = Path(tempfile.mkdtemp())
        site = root / "Web" / "site"
        site.mkdir(parents=True)
        (site / "index.html").write_text("merhaba", "utf-8")
        (root / "Toplantilar").mkdir()
        (root / "Toplantilar" / "not.txt").write_text("gizli", "utf-8")
        url = web_studio.url_for(site)
        base = url.split("/Web/")[0]
        self.addCleanup(web_studio._shown.discard, site.resolve())
        self.assertEqual(self.get(url), 200)
        for path in ("/", "/Toplantilar/", "/Toplantilar/not.txt", "/Web/site/../../Toplantilar/not.txt", "/Web/site/%2e%2e/%2e%2e/Toplantilar/not.txt", "/Web/"):
            with self.subTest(path):
                self.assertEqual(self.get(base + path), 404)
        self.assertEqual(self.get(url, Host="kotu.example"), 404)

    def get(self, url, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            exc.close()
            return exc.code


if __name__ == "__main__":
    unittest.main()
