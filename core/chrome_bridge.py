"""The owner's own Chrome, through the FRIDAY Köprüsü extension (browser_bridge/).

Chrome (136+) refuses remote control of a person's everyday profile, so that
malware cannot read its cookies. The supported way to work inside it — with
every site the owner is signed in to — is an extension. This module is
FRIDAY's end of that extension:

    * a WebSocket server on 127.0.0.1:47115 (this computer only);
    * it accepts ONLY the FRIDAY Köprüsü extension: the connection's Origin
      must be chrome-extension://<its fixed ID> (the ID comes from the public
      key in browser_bridge/manifest.json), so no web page can connect;
    * it sends named operations (open, state, type, send, fetch, show, hide,
      close). The extension carries the code for each one itself and never
      runs code it is sent.
    * PAIRING (2026-12-22): the Origin is only an extra check. Both ends hold a
      secret the owner agreed to create (FRIDAY: its protected settings; the
      extension: browser_bridge/pairing.json, written by FRIDAY, never in git).
      Each connection proves itself both ways with HMAC-SHA256 over fresh
      nonces; a connection that has not proved itself cannot replace the working
      one and is sent nothing but the challenge. Limit: a program already running
      under the owner's Windows account can read that file — no local scheme
      stops that (docs/security-chrome-bridge.md).

`available()` says whether the extension is connected right now, `ready()` waits
for it and says what is missing. There is no second way: FRIDAY has no Chrome of
her own, and what cannot be done in the owner's is said, not done elsewhere.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import asyncio
import hashlib
import hmac
import secrets
import itertools
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

PORT = 47115
EXTENSION_ID = "jjakholollndjidffommjdkdfekhbkfo"
ORIGIN = f"chrome-extension://{EXTENSION_ID}"
FOLDER = Path(__file__).resolve().parent.parent / "browser_bridge"


class BridgeError(RuntimeError):
    """A sentence for the user, in Turkish."""


PAIRING_FILE = FOLDER / "pairing.json"           # read by the extension; listed in .gitignore
SETTINGS = "chrome_bridge"


def _saved_secret() -> str:
    try:
        from memory.config_manager import get_plugin_config
        return str((get_plugin_config(SETTINGS) or {}).get("pairing_secret") or "")
    except Exception as e:                       # noqa: BLE001 — no settings yet: not paired
        _swallowed(e)
        return ""


def pairing_secret() -> str:
    """The shared secret, or '' while the owner has not paired Chrome yet. The extension's copy is
    rewritten from FRIDAY's when it is missing (a reinstalled extension folder)."""
    secret = _saved_secret()
    if secret and _file_secret() != secret:
        _write_file(secret)
    return secret


def _file_secret() -> str:
    try:
        return str(json.loads(PAIRING_FILE.read_text("utf-8")).get("secret") or "")
    except (OSError, ValueError):
        return ""


def _write_file(secret: str) -> None:
    try:
        tmp = PAIRING_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"secret": secret, "note": "FRIDAY eşleştirme sırrı. Paylaşma."}), "utf-8")
        tmp.replace(PAIRING_FILE)
    except OSError as e:
        _swallowed(e)


def create_pairing() -> str:
    """Make a new secret (after the owner said yes) and give the extension its copy."""
    secret = secrets.token_hex(32)
    from memory.config_manager import save_plugin_config
    save_plugin_config(SETTINGS, {"pairing_secret": secret})
    _write_file(secret)
    return secret


def proof(secret: str, role: str, first: str, second: str) -> str:
    """HMAC-SHA256 that only a holder of the secret can make: role 'ext' (the extension) or 'srv' (FRIDAY)."""
    return hmac.new(bytes.fromhex(secret), f"{role}|{first}|{second}".encode(), hashlib.sha256).hexdigest()


class Bridge:
    _instance: "Bridge | None" = None
    _ilock = threading.Lock()

    @classmethod
    def get(cls) -> "Bridge":
        with cls._ilock:
            if cls._instance is None:
                cls._instance = cls()
                cls._instance.start()
            return cls._instance

    def __init__(self, port: int = PORT, origin: str = ORIGIN):
        self.port = port
        self.origin = origin
        self._loop = asyncio.new_event_loop()
        self._conn = None
        self._waiting: dict = {}
        self._ids = itertools.count(1)
        self.version = ""
        self.old_seen = ("", 0.0)                # an older extension that knocked: (its version, when)
        self.error = ""
        self._ready = threading.Event()
        self._server = None
        self.listeners: dict = {}                # event name -> function(data), called on the bridge's loop: be quick

    # ── server ──
    def start(self) -> "Bridge":
        threading.Thread(target=self._run, name="chrome-bridge", daemon=True).start()
        self._ready.wait(5)
        return self

    def _run(self):
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._serve())
        except Exception as e:
            self.error = str(e)
            _swallowed(e)
        self._ready.set()
        self._loop.run_forever()

    async def _serve(self):
        from websockets.asyncio.server import serve
        from websockets.http11 import Response
        from websockets.datastructures import Headers

        def gate(connection, request):
            if request.path != "/bridge" or request.headers.get("Origin") != self.origin:
                return Response(403, "Forbidden", Headers(), b"FRIDAY: yalniz FRIDAY Koprusu\n")
            return None

        self._server = await serve(self._handler, "127.0.0.1", self.port, process_request=gate,
                                   max_size=32 * 1024 * 1024, ping_interval=20)
        self._ready.set()

    async def _handler(self, conn):
        """A new connection must prove it holds the pairing secret before it becomes THE connection;
        until then it cannot push the working one aside and is sent nothing but the challenge."""
        challenge = secrets.token_hex(16)
        verified = False
        await conn.send(json.dumps({"challenge": challenge}))
        try:
            async for raw in conn:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if not verified:
                    if not msg.get("hello"):
                        continue                             # nothing is answered before the proof
                    version = str(msg.get("version") or "")
                    want = shipped_version()
                    if want and version != want:
                        # an older extension reloads its own files from disk and comes back as `want`
                        self.old_seen = (version, time.monotonic())
                        await conn.send(json.dumps({"want": want}))
                        continue
                    secret = pairing_secret()
                    if not secret:
                        self.error = "eşleştirme gerekli"
                        await conn.send(json.dumps({"pair": "needed"}))
                        self._ask_to_pair()
                        continue
                    nonce = str(msg.get("nonce") or "")
                    given = str(msg.get("proof") or "")
                    if len(nonce) < 16 or not hmac.compare_digest(given, proof(secret, "ext", challenge, nonce)):
                        self.error = "eşleştirme doğrulanamadı"
                        await conn.close(4401, "eslestirme")
                        return
                    verified = True
                    await conn.send(json.dumps({"welcome": proof(secret, "srv", nonce, challenge)}))
                    old, self._conn = self._conn, conn
                    self.version, self.error = version, ""
                    if old is not None and old is not conn:
                        try:
                            await old.close()
                        except Exception as e:
                            _swallowed(e)
                    continue
                if msg.get("hello"):
                    continue
                if msg.get("event"):
                    heard = self.listeners.get(str(msg["event"]))
                    if heard is not None:
                        try:
                            heard(msg.get("data"))
                        except Exception as e:           # noqa: BLE001 — a listener's trouble is not the bridge's
                            _swallowed(e)
                    continue
                fut = self._waiting.pop(msg.get("id"), None)
                if fut is not None and not fut.done():
                    fut.set_result(msg)
        finally:
            if self._conn is conn:
                self._conn = None
                for fut in self._waiting.values():
                    if not fut.done():
                        fut.set_exception(BridgeError("FRIDAY Köprüsü bağlantısı koptu."))
                self._waiting.clear()

    _asked_at = float("-inf")            # never yet (0 would mean "when the computer was switched on")

    def _ask_to_pair(self):
        """The extension is there but Chrome is not paired yet: put the question on the HUD (at most every
        ten minutes). Only the owner's CONFIRM creates the secret."""
        if time.monotonic() - self._asked_at < 600:
            return
        self._asked_at = time.monotonic()

        def ask():
            try:
                from core import confirm
                confirm.request("chrome-pairing", "Chrome'u FRIDAY ile eşleştir",
                                "FRIDAY Köprüsü uzantısı bağlanmak istiyor. Onaylarsan FRIDAY ile uzantı arasında "
                                "ortak bir sır oluşturulur; bundan sonra yalnız bu ikisi birbirini tanır.",
                                lambda: (create_pairing(), "Chrome eşleştirildi.")[1])
            except Exception as e:                   # noqa: BLE001
                _swallowed(e)
        threading.Thread(target=ask, name="chrome-pair-ask", daemon=True).start()

    def stop(self):
        async def down():
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()
        try:
            asyncio.run_coroutine_threadsafe(down(), self._loop).result(5)
        except Exception as e:
            _swallowed(e)
        self._loop.call_soon_threadsafe(self._loop.stop)

    # ── use ──
    def connected(self) -> bool:
        return self._conn is not None

    async def _call(self, op: str, timeout: float, **args):
        conn = self._conn
        if conn is None:
            raise BridgeError("FRIDAY Köprüsü uzantısı bağlı değil.")
        mid = next(self._ids)
        fut = self._loop.create_future()
        self._waiting[mid] = fut
        if op in ("go", "show", "wa_show", "tg_show") or args.get("show"):
            _let_forward()
        await conn.send(json.dumps({"id": mid, "op": op, **args}))
        try:
            msg = await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            self._waiting.pop(mid, None)
            raise BridgeError(f"Chrome '{op}' işlemine zamanında cevap vermedi.") from None
        if not msg.get("ok"):
            raise BridgeError(f"Chrome: {msg.get('error') or 'olmadı'}")
        return msg.get("result")

    def call(self, op: str, timeout: float = 60, **args):
        """Blocking, from any thread except the bridge's own."""
        return asyncio.run_coroutine_threadsafe(self._call(op, timeout, **args), self._loop).result(timeout + 5)

    async def acall(self, op: str, timeout: float = 60, **args):
        """Awaitable from ANOTHER event loop (e.g. core/gemini_web.py's)."""
        fut = asyncio.run_coroutine_threadsafe(self._call(op, timeout, **args), self._loop)
        return await asyncio.wrap_future(fut)


NEEDED = "1.16.0"


def shipped_version() -> str:
    """The version of browser_bridge/ that came with this FRIDAY."""
    try:
        return str(json.loads((FOLDER / "manifest.json").read_text("utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


def outdated(version: str) -> bool:
    try:
        return tuple(int(x) for x in str(version).split(".")) < tuple(int(x) for x in NEEDED.split("."))
    except ValueError:
        return True


def _let_forward() -> None:
    """Windows lets only the program in front bring another one forward. FRIDAY is in front when she is spoken to:
    she passes that on, else Chrome would only blink in the taskbar."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    except Exception as e:
        _swallowed(e)


def show_page(url: str) -> dict | None:
    """Open a page for the owner in the Chrome window they already have (the tab it is open in, when it is).
    {"url", "title", "loaded", "reused"}, or None when that cannot be done and the address has to be handed to the system."""
    if not available():
        return None
    try:
        return Bridge.get().call("go", 25, url=url) or None
    except Exception as e:
        _swallowed(e)
        if "zamanında" in str(e):                       # Chrome has it and is slow: a second page must not be opened
            return {"url": url, "title": "", "loaded": False, "reused": False}
        return None


def available() -> bool:
    """Connected right now? Never starts the server (main.py does that at start-up)."""
    b = Bridge._instance
    return bool(b is not None and b.connected())


def chrome_exe() -> str | None:
    """The installed Google Chrome (not Playwright's bundled Chromium)."""
    if sys.platform == "win32":
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for root in filter(None, roots):
            p = Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if p.exists():
                return str(p)
        return shutil.which("chrome") or shutil.which("chrome.exe")
    if sys.platform == "darwin":
        p = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        return str(p) if p.exists() else None
    for name in ("google-chrome", "google-chrome-stable", "chromium-browser", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _chrome_running() -> bool:
    try:
        import psutil
        for p in psutil.process_iter(["name"]):
            if str(p.info.get("name") or "").lower() in ("chrome.exe", "chrome", "google chrome"):
                return True
    except Exception as e:
        _swallowed(e)
    return False


def ensure(timeout: float = 25.0) -> bool:
    """The owner's Chrome with the bridge, ready: when Chrome is closed it is opened — the owner's
    own profile, minimised, nothing in front — and the extension is waited for. True when connected."""
    if available():
        return True
    b = Bridge._instance
    if b is None:
        return False
    if not _chrome_running():
        try:
            exe = chrome_exe()
            if exe:
                import subprocess
                flags = 0x08000000 if os.name == "nt" else 0          # no console window
                subprocess.Popen([exe, "--start-minimized"], creationflags=flags,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # Chrome logs to its own files
        except Exception as e:
            _swallowed(e)
            return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if available():
            return True
        time.sleep(0.5)
    return available()


def ready(timeout: float = 25.0) -> str:
    """'' when a step can be done in the owner's Chrome now, else what the owner has to do. An extension that is just fetching
    its new version is waited for."""
    end = time.monotonic() + timeout
    ensure(timeout)
    while (why := why_not()) and available() and time.monotonic() < end:
        time.sleep(0.5)
    return why


def why_not() -> str:
    """Why FRIDAY cannot use the owner's Chrome right now ('' when it can)."""
    b = Bridge._instance
    if b is None:
        return "FRIDAY Köprüsü henüz başlamadı."
    if not b.connected():
        version, when = b.old_seen
        if version and time.monotonic() - when < 120:
            return (f"Chrome'daki FRIDAY Köprüsü eski sürümde kalmış ({version}, gereken {shipped_version()}). "
                    "chrome://extensions sayfasında FRIDAY Köprüsü'nün ⟳ düğmesine bas, sonra yeniden söyle.")
        return ("Chrome'daki FRIDAY Köprüsü uzantısı bağlı değil. Chrome açık mı? Değilse aç; açıksa "
                "chrome://extensions sayfasında FRIDAY Köprüsü'nün açık olduğuna bak.")
    if outdated(b.version):
        return (f"Chrome'daki FRIDAY Köprüsü eski sürümde ({b.version or '?'}). Kendini yenilemesi için "
                "birkaç saniye bekle; olmazsa chrome://extensions sayfasında ⟳'ye bas.")
    return ""


def status() -> str:
    b = Bridge._instance
    if b is None:
        return "FRIDAY Köprüsü henüz başlatılmadı (FRIDAY açılırken başlar)."
    if b.error:
        return f"FRIDAY Köprüsü dinleyemiyor ({b.error[:80]})."
    if b.connected():
        if outdated(b.version):
            return (f"FRIDAY Köprüsü bağlı ama uzantı eski ({b.version or '?'}, gereken {NEEDED}). Chrome'da "
                    "chrome://extensions sayfasında FRIDAY Köprüsü kartındaki ⟳ (yenile) düğmesine bas.")
        return f"FRIDAY Köprüsü bağlı (uzantı {b.version or '?'}); siteler senin Chrome'unda açılıyor."
    return ("FRIDAY Köprüsü uzantısı bağlı değil. Chrome'da chrome://extensions sayfasında Geliştirici modu'nu "
            f"aç, 'Paketlenmemiş öğe yükle' ile şu klasörü seç: {FOLDER}")
