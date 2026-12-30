"""The owner's Chrome for the tests: a real Chromium with the real FRIDAY Köprüsü extension in it, paired with a bridge of this test."""
import datetime
import http.server
import os
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import chrome_bridge


class _Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):                                                  # noqa: N802
        body = b"<title>sayfa</title><p>merhaba</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_a):
        pass


def _https(server, home):
    """Put a server behind https with a certificate of its own: the browser of the test takes it for every site."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "deneme")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=2)).sign(key, hashes.SHA256()))
    pem = Path(home) / "deneme.pem"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
                    + cert.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    server.socket = context.wrap_socket(server.socket, server_side=True)


def _port_free() -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)        # a just-closed test server lingers in TIME_WAIT
        try:
            s.bind(("127.0.0.1", chrome_bridge.PORT))
            return True
        except OSError:
            return False


class OwnChrome:
    """start() / stop(); `bridge` is connected in between, `ctx` is Playwright's look at the same Chrome (sync, this thread only)."""

    def __init__(self):
        self._undo = []

    def start(self) -> "OwnChrome":
        try:
            self._start()
        except BaseException as exc:
            self.stop()
            if isinstance(exc, unittest.SkipTest) and os.environ.get("FRIDAY_REAL_CHROME"):       # where Chromium has to be there, its absence is no excuse
                raise AssertionError(str(exc)) from None
            raise
        return self

    def _start(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("playwright yok") from None
        left, chrome_bridge.Bridge._instance = chrome_bridge.Bridge._instance, None
        if left is not None:                                           # a test before this one woke FRIDAY's own bridge
            left.stop()
        end = time.monotonic() + 240                                   # the extension knows one port only: other tests of this computer take turns
        while not _port_free():
            if time.monotonic() > end:
                raise unittest.SkipTest(f"port {chrome_bridge.PORT} kullanımda (FRIDAY açık mı?)")
            time.sleep(0.5)
        self.bridge = chrome_bridge.Bridge().start()
        self._undo.append(self.bridge.stop)
        pair = mock.patch.object(chrome_bridge, "_saved_secret", return_value="ab" * 32)      # the pairing the owner would have confirmed
        pair.start()
        self._undo.append(pair.stop)
        chrome_bridge.pairing_secret()                                 # writes browser_bridge/pairing.json (git-ignored)
        self._undo.append(lambda: chrome_bridge.PAIRING_FILE.unlink(missing_ok=True))
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self._undo.append(folder.cleanup)
        site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Site)       # youtube.com and WhatsApp stand on this computer
        _https(site, folder.name)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self._undo += [site.server_close, site.shutdown]
        here, ext = f"127.0.0.1:{site.server_port}", str(chrome_bridge.FOLDER)
        pw = sync_playwright().start()
        self._undo.append(pw.stop)
        try:
            self.ctx = pw.chromium.launch_persistent_context(
                str(Path(folder.name) / "profil"), channel="chromium", headless=True,
                args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}", "--ignore-certificate-errors", "--no-proxy-server",
                      f"--host-resolver-rules=MAP www.youtube.com:443 {here}, MAP web.whatsapp.com:443 {here}"])
        except Exception as e:
            raise unittest.SkipTest(f"chromium uzantıyla açılamadı: {e}") from None
        self._undo.append(self.ctx.close)
        end = time.monotonic() + 40
        while not self.bridge.connected():
            if time.monotonic() > end:
                raise AssertionError("uzantı bağlanmadı")
            time.sleep(0.2)

    def stop(self) -> None:
        while self._undo:
            try:
                self._undo.pop()()
            except Exception as exc:                                   # noqa: BLE001 - the rest is still put away
                print(f"[Test] {type(exc).__name__}: {exc}")

    def windows(self) -> dict:
        """{window id: [addresses]} as Chrome itself says it."""
        workers = self.ctx.service_workers or [self.ctx.wait_for_event("serviceworker", timeout=30_000)]      # Playwright may not have noticed it yet
        return workers[0].evaluate(
            "async () => Object.fromEntries((await chrome.windows.getAll({populate: true})).map(w => [w.id, w.tabs.map(t => t.url)]))")


def of(case) -> OwnChrome:
    """For a test class (in setUpClass): started now, closed after its last test, for Playwright keeps a loop running in this thread."""
    chrome = OwnChrome().start()
    case.addClassCleanup(chrome.stop)
    return chrome
