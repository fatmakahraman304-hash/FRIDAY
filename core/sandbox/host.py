"""FRIDAY's side of a sandboxed user plugin.

One plugin = one worker process inside the platform sandbox (posix.py, windows.py). FRIDAY talks
to it over two pipes, one JSON object per line, and trusts nothing that comes back:

  * every message is checked for its exact shape, its session and a sequence number that must
    grow by one — a forged, replayed, reordered or malformed message stops the plugin and puts it
    in quarantine;
  * a request ("call") is answered only after its permission is checked (permissions.py), and the
    work is done here, in FRIDAY, with FRIDAY's own code — the plugin never holds a file, a socket,
    a key or a handle;
  * time, memory and the number of requests are watched; past a limit the worker is killed;
  * a crash, a hang or a dead pipe is a failed call, never a failed FRIDAY.

Nothing secret is ever sent to the worker: no API key, no setting, no environment.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import ipaddress
import json
import os
import queue
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

from core.sandbox import permissions as P

PROTOCOL = 1
MAX_LINE = 1 << 20
WORKER = Path(__file__).with_name("worker.py")
OPS = {"read_text", "list_dir", "write_text", "http_get", "call_tool", "show", "log"}
SHAPES = {
    "ready": {"notes"},
    "call": {"id", "op", "args"},
    "result": {"id", "ok", "text"},
    "fatal": {"error"},
}
_isolation: tuple[bool, str] | None = None


class SandboxUnavailable(RuntimeError):
    """This computer cannot isolate a plugin: it is not started at all."""


class Violation(RuntimeError):
    """The plugin broke the protocol or a hard limit: it is stopped and quarantined."""


def isolation(refresh: bool = False) -> tuple[bool, str]:
    """(works, what) — the real sandbox this platform gives, checked by actually starting it."""
    global _isolation
    if _isolation is None or refresh:
        try:
            if sys.platform.startswith("linux"):
                from core.sandbox import posix
                _isolation = posix.linux_available()
            elif sys.platform == "darwin":
                from core.sandbox import posix
                _isolation = posix.macos_available()
            elif os.name == "nt":
                from core.sandbox import windows
                _isolation = windows.available()
            else:
                _isolation = (False, f"{sys.platform} için yalıtım yok")
        except Exception as exc:
            _isolation = (False, f"yalıtım denetlenemedi: {type(exc).__name__}: {exc}")
    return _isolation


# ── audit log and quarantine (in the user plugin store, next to the approvals) ───────────────
def _store() -> Path:
    from core.user_plugin_approval import directory
    return directory()


def audit(name: str, event: str, **detail) -> None:
    """One line per security-relevant event; never the plugin's data, only what happened."""
    try:
        root = _store()
        root.mkdir(parents=True, exist_ok=True)
        line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "plugin": name, "event": event,
                **{k: (str(v)[:300] if not isinstance(v, (int, float, bool)) else v) for k, v in detail.items()}}
        with (root / "sandbox_audit.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError as _swallowed_exc:
        _swallowed(_swallowed_exc)


def quarantine(name: str, reason: str) -> None:
    """Stop trusting the plugin until the user looks at it and approves it again."""
    try:
        root = _store()
        root.mkdir(parents=True, exist_ok=True)
        (root / f"{name}.quarantine.json").write_text(
            json.dumps({"name": name, "reason": reason[:300], "ts": time.strftime("%Y-%m-%dT%H:%M:%S")},
                       ensure_ascii=False), encoding="utf-8")
    except OSError as _swallowed_exc:
        _swallowed(_swallowed_exc)
    audit(name, "quarantined", reason=reason)


# ── the broker: what a plugin may ask FRIDAY to do ────────────────────────────────────────────
class Broker:
    def __init__(self, name: str, perms: dict, tool_runner=None, show=None):
        self.name, self.perms = name, perms
        self.tool_runner, self.show_fn = tool_runner, show

    def handle(self, op: str, args: dict):
        lim = self.perms["limits"]
        if op == "read_text":
            path = P.may_read(self.perms, args.get("path"))
            if path.stat().st_size > lim["file_mb"] << 20:
                raise P.PermissionError_("dosya boyut sınırını aşıyor")
            return path.read_text(encoding="utf-8", errors="replace")
        if op == "list_dir":
            path = P.may_read(self.perms, args.get("path"))
            return sorted(p.name for p in path.iterdir())[:500]
        if op == "write_text":
            path = P.may_write(self.perms, args.get("path"))
            text = args.get("text")
            if not isinstance(text, str) or len(text.encode("utf-8")) > lim["file_mb"] << 20:
                raise P.PermissionError_("yazı boyut sınırını aşıyor")
            if path.exists() and not path.is_file():
                raise P.PermissionError_("yalnız dosyaya yazılabilir")
            # Never use a predictable sibling name: a pre-created symlink there would
            # make write_text() follow it with FRIDAY's privileges before os.replace().
            import tempfile
            fd, tmp_name = tempfile.mkstemp(prefix=".friday-write-", dir=str(path.parent))
            tmp = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
                    stream.write(text)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp, path)
            finally:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            return len(text)
        if op == "http_get":
            return _fetch(self.perms, args.get("url"), lim["http_kb"] << 10)
        if op == "call_tool":
            tool = P.may_call(self.perms, args.get("name"))
            params = args.get("parameters")
            if not isinstance(params, dict) or self.tool_runner is None:
                raise P.PermissionError_("araç çağrılamadı")
            return str(self.tool_runner(tool, params))[:20000]
        if op == "show":
            title, text = str(args.get("title", ""))[:120], str(args.get("text", ""))[:8000]
            if self.show_fn:
                self.show_fn(f"{title} · {self.name}", text)
            return True
        if op == "log":
            audit(self.name, "log", text=str(args.get("text", ""))[:300])
            return True
        raise P.PermissionError_("bilinmeyen istek")


def _public_ip(host: str, port: int = 443) -> str:
    """The address FRIDAY will connect to — never this computer, the local network or a cloud
    metadata address (the plugin cannot use FRIDAY to reach what the sandbox hid from it)."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
                or ip.is_unspecified or not ip.is_global):
            raise P.PermissionError_("yerel ağ / bu bilgisayar adresine bağlanılamaz")
    return infos[0][4][0]


def _fetch(perms: dict, url, limit: int) -> str:
    import http.client
    import ssl
    from urllib.parse import urlsplit
    host = P.may_fetch(perms, url)
    ip = _public_ip(host)
    u = urlsplit(url)
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    ctx = ssl.create_default_context()
    conn = http.client.HTTPSConnection(host, 443, timeout=10, context=ctx)
    # connect to the checked address, verify the certificate for the asked name
    conn.sock = ctx.wrap_socket(socket.create_connection((ip, 443), timeout=10), server_hostname=host)
    try:
        conn.request("GET", path, headers={"User-Agent": "FRIDAY-plugin/1", "Accept": "*/*"})
        r = conn.getresponse()
        if 300 <= r.status < 400:
            raise P.PermissionError_("yönlendirme izlenmez")
        body = r.read(limit + 1)
        if len(body) > limit:
            raise P.PermissionError_("yanıt boyut sınırını aşıyor")
        return f"HTTP {r.status}\n" + body.decode("utf-8", errors="replace")
    finally:
        conn.close()


# ── one sandboxed plugin ──────────────────────────────────────────────────────────────────────
class SandboxedPlugin:
    def __init__(self, name: str, source: str, perms: dict, tool_runner=None, show=None):
        self.name, self.source, self.perms = name, source, perms
        self.broker = Broker(name, perms, tool_runner, show)
        self.proc = None
        self._lock = threading.Lock()
        self._q: queue.Queue = queue.Queue()
        self._stderr = bytearray()
        self.notes: list[str] = []
        self.started_at = 0.0

    # wire ----------------------------------------------------------------------------------
    def _reader(self, stream):
        buf = bytearray()
        read = getattr(stream, "read1", stream.read)       # whatever is there, not a full block
        try:
            while True:
                chunk = read(65536)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, _, buf = buf.partition(b"\n")
                    self._q.put(bytes(line))
                if len(buf) > MAX_LINE:
                    self._q.put(b"\x00too-long")
                    break
        except (OSError, ValueError) as _swallowed_exc:
            _swallowed(_swallowed_exc)
        self._q.put(None)

    def _err_reader(self, stream):
        read = getattr(stream, "read1", stream.read)
        try:
            while True:
                chunk = read(4096)
                if not chunk:
                    break
                self._stderr = (self._stderr + chunk)[-8192:]
        except (OSError, ValueError) as _swallowed_exc:
            _swallowed(_swallowed_exc)

    def _send(self, msg: dict) -> None:
        self._out_seq += 1
        data = dict(msg, v=PROTOCOL, seq=self._out_seq, session=self.session)
        self.proc.stdin.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
        self.proc.stdin.flush()

    def _next(self, deadline: float) -> dict:
        """The next message from the worker, checked; Violation for anything malformed."""
        while True:
            self._watch()
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            try:
                line = self._q.get(timeout=min(0.2, left))
            except queue.Empty:
                continue
            if line is None:
                raise EOFError
            return self._check(line)

    def _check(self, line: bytes) -> dict:
        if line.startswith(b"\x00"):
            raise Violation("çok uzun mesaj")
        try:
            msg = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise Violation("bozuk mesaj") from None
        if not isinstance(msg, dict):
            raise Violation("bozuk mesaj")
        kind = msg.get("type")
        if kind not in SHAPES or set(msg) != SHAPES[kind] | {"v", "seq", "session", "type"}:
            raise Violation(f"beklenmeyen mesaj biçimi: {str(kind)[:20]}")
        if msg["v"] != PROTOCOL or msg["session"] != self.session:
            raise Violation("yanlış oturum")
        if type(msg["seq"]) is not int or msg["seq"] != self._in_seq + 1:
            raise Violation("sıra numarası tutmuyor (tekrar ya da sahte mesaj)")
        self._in_seq = msg["seq"]
        if kind == "call":
            if (type(msg["id"]) is not int or msg["id"] <= self._last_call or msg["op"] not in OPS
                    or not isinstance(msg["args"], dict)):
                raise Violation("geçersiz istek")
            self._last_call = msg["id"]
        if kind == "result" and (type(msg["ok"]) is not bool or not isinstance(msg["text"], str)):
            raise Violation("geçersiz sonuç")
        if kind == "ready" and not (isinstance(msg["notes"], list) and all(isinstance(n, str) for n in msg["notes"])):
            raise Violation("geçersiz hazır mesajı")
        return msg

    def _watch(self) -> None:
        """Memory, watched from outside on every platform (the OS limit is the first line)."""
        try:
            import psutil
            proc = psutil.Process(self.proc.pid)
            rss = sum(p.memory_info().rss for p in [proc, *proc.children(recursive=True)])
        except Exception:
            return
        if rss > (self.perms["limits"]["memory_mb"] + 32) << 20:
            raise Violation(f"bellek sınırı aşıldı ({rss >> 20} MB)")

    # life ----------------------------------------------------------------------------------
    def start(self) -> None:
        ok, what = isolation()
        if not ok:
            audit(self.name, "refused_no_sandbox", reason=what)
            raise SandboxUnavailable(what)
        source = WORKER.read_text(encoding="utf-8")
        lim = self.perms["limits"]
        self.session = secrets.token_hex(16)
        self._out_seq = self._in_seq = self._last_call = 0
        self._q = queue.Queue()
        t0 = time.monotonic()
        if os.name == "nt":
            from core.sandbox import windows
            self.proc = windows.start(self.name, source, lim)
        else:
            from core.sandbox import posix
            cmd = posix.linux_command(source, lim) if sys.platform.startswith("linux") else posix.macos_command(source, lim)
            self.proc = posix.popen(cmd, lim)
        threading.Thread(target=self._reader, args=(self.proc.stdout,), daemon=True).start()
        threading.Thread(target=self._err_reader, args=(self.proc.stderr,), daemon=True).start()
        try:
            self._send({"type": "init", "name": self.name, "source": self.source})
            msg = self._next(time.monotonic() + 20)
        except Exception as exc:
            self.kill()
            if isinstance(exc, Violation):
                quarantine(self.name, str(exc))
            raise RuntimeError(f"eklenti başlatılamadı: {self._why(exc)}") from None
        if msg["type"] == "fatal":
            self.kill()
            raise RuntimeError(msg["error"][:300])
        if msg["type"] != "ready":
            self.kill()
            quarantine(self.name, "hazır mesajı yerine başka mesaj")
            raise RuntimeError("eklenti protokole uymadı")
        self.notes = msg["notes"]
        self.started_at = time.monotonic()
        self.start_ms = (self.started_at - t0) * 1000
        audit(self.name, "started", sandbox=what, ms=round(self.start_ms))

    def _why(self, exc) -> str:
        if isinstance(exc, TimeoutError):
            return "zaman aşımı"
        if isinstance(exc, EOFError):
            tail = bytes(self._stderr).decode("utf-8", errors="replace").strip().splitlines()[-1:] or [""]
            return "süreç kapandı " + tail[0][:200]
        return str(exc)[:200]

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def kill(self) -> None:
        if self.proc is None:
            return
        try:
            self.proc.kill()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        try:
            self.proc.wait(timeout=5)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        if hasattr(self.proc, "close"):
            try:
                self.proc.close()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        self.proc = None

    def stop(self) -> None:
        if self.alive():
            try:
                self._send({"type": "stop"})
                self.proc.wait(timeout=2)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        self.kill()
        audit(self.name, "stopped")

    def invoke(self, params: dict) -> str:
        """Run the plugin once. Always returns text: a failure is a sentence, never an exception."""
        with self._lock:
            lim = self.perms["limits"]
            if not self.alive():
                self.start()
            self._run_id = getattr(self, "_run_id", 0) + 1
            deadline = time.monotonic() + lim["timeout_seconds"]
            calls = 0
            try:
                self._send({"type": "run", "id": self._run_id, "params": params})
                while True:
                    msg = self._next(deadline)
                    if msg["type"] == "result":
                        if msg["id"] != self._run_id:
                            raise Violation("başka bir çağrının sonucu")
                        return msg["text"] if msg["ok"] else f"Eklenti hata verdi: {msg['text'][:300]}"
                    if msg["type"] == "call":
                        calls += 1
                        if calls > lim["calls"]:
                            raise Violation("istek sayısı sınırı aşıldı")
                        self._answer(msg)
                    elif msg["type"] == "fatal":
                        raise EOFError
                    else:
                        raise Violation("çalışırken beklenmeyen mesaj")
            except TimeoutError:
                self.kill()
                audit(self.name, "timeout", seconds=lim["timeout_seconds"])
                return f"Eklenti {lim['timeout_seconds']} saniyede bitmedi; durduruldu."
            except EOFError:
                code = self.proc.poll() if self.proc else None
                self.kill()
                audit(self.name, "crashed", code=code)
                return "Eklenti çöktü ya da bir sınıra takıldı (bellek/işlemci); durduruldu. FRIDAY çalışmaya devam ediyor."
            except Violation as exc:
                self.kill()
                quarantine(self.name, str(exc))
                return f"Eklenti güvenlik kuralını çiğnedi ({exc}); durduruldu ve karantinaya alındı."
            except (OSError, ValueError) as exc:
                self.kill()
                audit(self.name, "pipe_error", error=type(exc).__name__)
                return "Eklentiyle bağlantı koptu; durduruldu."

    def _answer(self, msg: dict) -> None:
        op, args = msg["op"], msg["args"]
        try:
            value = self.broker.handle(op, args)
            audit(self.name, "allowed", op=op, target=_target(op, args))
            self._send({"type": "reply", "id": msg["id"], "ok": True, "value": value})
        except P.PermissionError_ as exc:
            audit(self.name, "denied", op=op, target=_target(op, args), reason=str(exc))
            self._send({"type": "reply", "id": msg["id"], "ok": False, "error": str(exc)})
        except Exception as exc:
            self._send({"type": "reply", "id": msg["id"], "ok": False, "error": f"{type(exc).__name__}"})


def _target(op: str, args: dict) -> str:
    key = {"read_text": "path", "list_dir": "path", "write_text": "path", "http_get": "url", "call_tool": "name"}.get(op)
    return str(args.get(key, ""))[:200] if key else ""
