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
        return str(acts.run(name, dict(parameters or {}), player=player))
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
    """A web server on this computer. answer(method, path, body, headers) -> (code, bytes | str | dict[, type[, more heads]]).
    Yields (address, requests)."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def _go(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            seen.append((self.command, self.path, body, dict(self.headers)))
            code, data, *kind = answer(self.command, self.path, body, dict(self.headers))
            more = kind[1] if len(kind) > 1 else {}
            kind = kind[0] if kind else "application/json"
            if isinstance(data, (dict, list)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            for name, value in more.items():
                self.send_header(name, value)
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


def paper(path: Path, pages: list, extra: dict | None = None) -> Path:
    """A PDF written by hand. Each page is a list of (x, y from the top, size, text) and of (x0, y0, x1, y1) lines on A4; `extra` is
    {page number from 1: [annotation dictionaries as text]} for a form or notes."""
    objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R /AcroForm << /Fields [%s] /DR << /Font << /F1 3 0 R >> >> /DA (/F1 10 Tf 0 g) >> >>", b"",
                         b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding "
                         b"/Differences [208 /Gbreve 221 /Idotaccent 222 /Scedilla 240 /gbreve 253 /dotlessi 254 /scedilla] >> >>"]
    kids, fields = [], []
    for n, items in enumerate(pages, 1):
        body = b""
        for item in items:
            if isinstance(item[3], str):
                x, y, size, text = item
                words = text.encode("cp1254").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
                body += b"BT /F1 %g Tf %g %g Td (%s) Tj ET\n" % (size, x, 842 - y, words)
            else:
                body += b"%g %g m %g %g l S\n" % (item[0], 842 - item[1], item[2], 842 - item[3])
        marks = []
        for mark in (extra or {}).get(n, []):
            objs.append(mark.encode("cp1254"))
            marks.append(b"%d 0 R" % len(objs))
            if "/Widget" in mark:
                fields.append(marks[-1])
        objs.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body))
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Annots [%s] /Resources << /Font << /F1 3 0 R >> >> >>" % (len(objs), b" ".join(marks)))
        kids.append(b"%d 0 R" % len(objs))
    objs[0] = objs[0] % b" ".join(fields)
    objs[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, o)
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
    path.write_bytes(out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, x))
    return path


def grid(rows: list, left=72.0, top=200.0, wide=(180, 80, 80, 90), high=18.0, lines=True, size=10) -> list:
    """A table for `paper`: its words, and its lines where it has them."""
    edges = [left + sum(wide[:k]) for k in range(len(wide) + 1)]
    out: list = [(edges[k] + 4, top + high * n + 13, size, cell) for n, row in enumerate(rows) for k, cell in enumerate(row) if cell]
    if lines:
        out += [(edges[0], top + high * n, edges[-1], top + high * n) for n in range(len(rows) + 1)]
        out += [(x, top, x, top + high * len(rows)) for x in edges]
    return out
