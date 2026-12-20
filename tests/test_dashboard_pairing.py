"""Security regression tests for the dashboard's one-time QR pairing route."""
import unittest
from unittest import mock

import httpx

from dashboard.server import DashboardServer, _DEPS_OK, _LOGIN_MAX_TRIES


@unittest.skipUnless(_DEPS_OK, "requires FastAPI and uvicorn")
class DashboardQrThrottleTests(unittest.IsolatedAsyncioTestCase):
    async def test_auto_login_throttles_invalid_qr_keys_by_client_address(self):
        server = DashboardServer()
        server.new_key()
        transport = httpx.ASGITransport(app=server.app)
        with mock.patch("dashboard.server._spawn", side_effect=lambda coro: coro.close()):
            async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
                for _ in range(_LOGIN_MAX_TRIES):
                    response = await client.get("/auto-login", params={"key": "NOT-A-VALID-KEY"})
                    self.assertEqual(response.status_code, 401)
                blocked = await client.get("/auto-login", params={"key": "NOT-A-VALID-KEY"})
                self.assertEqual(blocked.status_code, 429)
                self.assertEqual(blocked.headers["cache-control"], "no-store")
                self.assertEqual(blocked.headers["referrer-policy"], "no-referrer")

    async def test_successful_qr_pairing_clears_failed_attempts_and_is_not_cached(self):
        server = DashboardServer()
        key = server.new_key()
        for _ in range(_LOGIN_MAX_TRIES - 1):
            server._throttle.record_failure("127.0.0.1")
        server._remember_device = mock.Mock()
        server._aes_key = mock.Mock(return_value=b"derived")
        transport = httpx.ASGITransport(app=server.app)
        with mock.patch("dashboard.server._spawn", side_effect=lambda coro: coro.close()):
            async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
                response = await client.get("/auto-login", params={"key": key.lower()})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["referrer-policy"], "no-referrer")
        self.assertEqual(server._throttle.blocked_for("127.0.0.1"), 0)
        self.assertNotIn(key, server._pending_keys)
        self.assertEqual(len(server._tokens), 1)
        server._remember_device.assert_called_once()


if __name__ == "__main__":
    unittest.main()
