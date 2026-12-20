"""Concurrency regression tests for the dashboard's total upload quota."""
import asyncio
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock, IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import httpx

from dashboard import server as dashboard


@unittest.skipUnless(
    dashboard._DEPS_OK and dashboard._UPLOAD_OK,
    "requires FastAPI, httpx and python-multipart",
)
class UploadQuotaConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_unauthenticated_request_is_rejected_before_multipart_parsing(self):
        app = dashboard.DashboardServer()
        route = next(
            route for route in app.app.routes
            if getattr(route, "path", None) == "/api/upload"
            and "POST" in getattr(route, "methods", set())
        )
        scope = {
            "type": "http", "method": "POST", "scheme": "https",
            "path": "/api/upload", "raw_path": b"/api/upload",
            "query_string": b"", "headers": [(b"content-length", b"1000000")],
            "client": ("127.0.0.1", 12345), "server": ("test", 443),
        }
        request = dashboard.Request(scope)
        with mock.patch.object(
            dashboard.Request, "form",
            new=AsyncMock(side_effect=AssertionError("multipart parsed before auth")),
        ) as parse_form:
            response = await route.endpoint(request)
        self.assertEqual(response.status_code, 401)
        parse_form.assert_not_awaited()

    async def test_oversized_content_length_is_rejected_before_multipart_parsing(self):
        app = dashboard.DashboardServer()
        app._tokens["test-token"] = time.time()
        route = next(
            route for route in app.app.routes
            if getattr(route, "path", None) == "/api/upload"
            and "POST" in getattr(route, "methods", set())
        )
        scope = {
            "type": "http", "method": "POST", "scheme": "https",
            "path": "/api/upload", "raw_path": b"/api/upload",
            "query_string": b"",
            "headers": [
                (b"authorization", b"Bearer test-token"),
                (b"content-length", str(3 * 1024 * 1024).encode()),
            ],
            "client": ("127.0.0.1", 12345), "server": ("test", 443),
        }
        request = dashboard.Request(scope)
        with mock.patch.object(
            dashboard.Request, "form",
            new=AsyncMock(side_effect=AssertionError("oversized multipart parsed")),
        ) as parse_form, mock.patch.object(dashboard, "MAX_UPLOAD_MB", 2):
            response = await route.endpoint(request)
        self.assertEqual(response.status_code, 413)
        parse_form.assert_not_awaited()

    async def test_parallel_uploads_cannot_overrun_total_storage_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            app = dashboard.DashboardServer()
            app._uploads_dir = Path(folder)
            app._tokens["test-token"] = time.time()
            transport = httpx.ASGITransport(app=app.app)

            async def upload(client, name):
                return await client.post(
                    "/api/upload",
                    headers={"Authorization": "Bearer test-token"},
                    files={"file": (name, b"x" * 1_400_000, "application/octet-stream")},
                )

            with mock.patch.object(dashboard, "MAX_UPLOADS_TOTAL_MB", 2), \
                 mock.patch.object(dashboard, "MAX_UPLOAD_MB", 1), \
                 mock.patch("dashboard.server._spawn", side_effect=lambda coro: coro.close()):
                async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
                    responses = await asyncio.gather(
                        upload(client, "first.bin"),
                        upload(client, "second.bin"),
                    )

            self.assertEqual(sorted(response.status_code for response in responses), [200, 413])
            saved = [path for path in Path(folder).iterdir() if path.is_file()]
            self.assertEqual(len(saved), 1)
            self.assertLessEqual(
                sum(path.stat().st_size for path in saved),
                2 * 1024 * 1024,
            )


if __name__ == "__main__":
    unittest.main()
