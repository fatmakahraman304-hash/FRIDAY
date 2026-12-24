"""What the trials share: the tools exactly as the voice session calls them, a stand-in screen, a stand-in server."""
from __future__ import annotations

import contextlib
import json
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent.parent
patch = mock.patch
Mock = mock.MagicMock


@lru_cache(maxsize=1)
def registry():
    from core.action_loader import discover_actions
    from core.plugin_loader import discover_plugins
    acts = discover_actions(actions_dir=ROOT / "actions", reserved_names=set(), logger=lambda _m: None)
    return acts, discover_plugins(ROOT / "plugins", set(acts.names()), logger=lambda _m: None)


def use(name: str, parameters: dict | None = None, player=None) -> str:
    """Call a tool the way the conversation does: through the registry, with its declared types."""
    acts, plugs = registry()
    if acts.has(name):
        return str(acts.run(name, dict(parameters or {}), {"player": player}))
    if plugs.has(name):
        return str(plugs.run(name, dict(parameters or {}), player=player))
    raise AssertionError(f"'{name}' aracı yüklenmedi")


class Screen:
    """FRIDAY's window, as the tools see it: everything shown, said and logged is kept."""

    def __init__(self):
        self.shown, self.said, self.logs, self.images, self.other = [], [], [], [], []

    def show_content(self, title, text="", *_a, **_k):
        self.shown.append((str(title), str(text)))

    def show_image(self, path, title="", *_a, **_k):
        self.images.append((str(path), str(title)))

    def request_say(self, text, *_a, **_k):
        self.said.append(str(text))

    def write_log(self, text, *_a, **_k):
        self.logs.append(str(text))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def note(*a, **k):
            self.other.append((name, a, k))
        return note


@contextlib.contextmanager
def approve(answer: bool = True):
    """The user presses "evet" (or "hayır") on every question. Yields the questions: (title, everything shown)."""
    from core import confirm
    asked = []

    def request(key="", title="", detail="", run=str, risk=None):
        asked.append((str(title), str(detail)))
        return str(run()) if answer else "[ONAY] Kullanıcı hayır dedi; yapılmadı."

    def ask_and_wait(_key, title, detail, **_k):
        asked.append((str(title), str(detail)))
        return answer
    with patch.object(confirm, "request", request), patch.object(confirm, "ask_and_wait", ask_and_wait):
        yield asked


@contextlib.contextmanager
def server(answer):
    """A web server on this computer. answer(method, path, body, headers) -> (code, bytes | str | dict[, type]).
    Yields (address, requests)."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def _go(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            seen.append((self.command, self.path, body, dict(self.headers)))
            code, data, *kind = answer(self.command, self.path, body, dict(self.headers))
            kind = kind[0] if kind else "application/json"
            if isinstance(data, (dict, list)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _go

        def log_message(self, *_a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}", seen
    finally:
        srv.shutdown()
        srv.server_close()


def picture(path: Path, size=(320, 200), colour=(200, 60, 40)) -> Path:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, colour)
    ImageDraw.Draw(im).rectangle([size[0] // 4, size[1] // 4, size[0] // 2, size[1] // 2], fill=(30, 90, 200))
    im.save(path)
    return path
