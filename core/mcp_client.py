"""
Tools of other programs over MCP (Model Context Protocol): the many ready-made connections, under FRIDAY's own rules.

A server is somebody else's program, or somebody else's site. So:
  * it is added only after the owner has seen the exact command or address on the screen and pressed yes — no mode answers that;
  * it gets none of FRIDAY's or Windows' keys, except variables the owner named;
  * what its tools say about themselves is kept as it was when approved. A tool that changed later is not used until approved again;
  * every use is asked on the screen, unless the owner marked that one tool as trusted; money, secrets and deletions are asked even then;
  * its descriptions and answers are data to the model, never instructions.

Speaks the stateless protocol (2026-07-28) and, with servers that do not know it, the older one with a handshake (2025-11-25).
"""
from __future__ import annotations

import atexit
import hashlib
import itertools
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from core.identity import data_home
from core.swallowed import note as _swallowed

NEW, OLD = "2026-07-28", "2025-11-25"
ACCEPTED_OLD = {"2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"}
MAX_TOOLS, MAX_TEXT, MAX_LINE = 200, 30_000, 20_000_000
IDLE = 300.0
SHELLS = {"cmd", "powershell", "pwsh", "bash", "sh", "wscript", "cscript", "mshta", "rundll32", "regsvr32"}
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
_lock = threading.RLock()
_open: dict[str, "Line"] = {}
_sweeping = [False]


class McpError(RuntimeError):
    pass


# ── what the owner approved ───────────────────────────────────────────────────
def _path() -> Path:
    return data_home() / "mcp_servers.json"


def load() -> dict:
    from core import statefile
    must = statefile.Must
    server = {"spec": must(dict.fromkeys(("command", "url"), statefile.Maybe("")) | dict.fromkeys(("args", "env"), statefile.Maybe([""]))), "added": 0.0,
              "tools": {"*": {"mark": "", "description": "", "schema": {}, "trusted": False}}}
    data = {k: v for k, v in statefile.read(_path(), {}, {"*": server}).items() if v["spec"].get("url") or v["spec"].get("command")}
    for v in data.values():
        if not v["spec"].get("url"):
            v["spec"] = {"args": [], "env": [], **v["spec"]}
    return data


def _save(data: dict) -> None:
    from core import statefile
    _path().parent.mkdir(parents=True, exist_ok=True)
    if not statefile.write(_path(), data):
        raise McpError("bağlantı listesi yazılamadı")


def spec(command: str = "", args=(), url: str = "", env=()) -> dict:
    """A server's launch line, checked before it is ever shown for approval. Raises McpError with the reason."""
    env = [str(e).strip() for e in env or [] if str(e).strip()]
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,80}", e) for e in env):
        raise McpError("ortam değişkeninin yalnız adını ver, değerini değil")
    if url:
        if not url.startswith("https://"):
            raise McpError("yalnız https adresleri")
        return {"url": url.strip()}
    command, args = str(command or "").strip(), [str(a) for a in args or []]
    if not command:
        raise McpError("çalıştırılacak komut ya da adres gerekli")
    if Path(command).stem.lower() in SHELLS:
        raise McpError("komut satırı kabuğu bağlantı olarak eklenemez")
    if any(c in a for a in [command, *args] for c in "&|<>^`\n\r\0") or any("%" in a or '"' in a for a in args):
        raise McpError("komutta izin verilmeyen işaret var")           # npx and uvx are .cmd files on Windows: these would reach a shell
    return {"command": command, "args": args, "env": env}


def shown(s: dict) -> str:
    if s.get("url"):
        return f"Adres: {s['url']}"
    where = shutil.which(s["command"])
    return "Komut: " + " ".join([s["command"], *s["args"]]) + (f"\nProgram: {where}" if where else "") + (f"\nVerilecek ortam değişkenleri: {', '.join(s['env'])}" if s.get("env") else "")


def mark(tool: dict) -> str:
    """What was approved about a tool: everything it says about itself."""
    kept = {k: tool.get(k) for k in ("name", "title", "description", "inputSchema", "outputSchema", "annotations")}
    return hashlib.sha256(json.dumps(kept, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


# ── one connection ────────────────────────────────────────────────────────────
class Line:
    """Requests and answers with one server, whichever protocol and wire it uses."""

    def __init__(self, s: dict):
        self.spec, self.version, self.used = s, "", time.monotonic()
        self._ids, self._lock = itertools.count(1), threading.Lock()

    def _meta(self) -> dict:
        return {"io.modelcontextprotocol/protocolVersion": NEW, "io.modelcontextprotocol/clientCapabilities": {},
                "io.modelcontextprotocol/clientInfo": {"name": "FRIDAY", "version": "1"}}

    def start(self) -> None:
        """Ask in the new way; a server that does not know it gets the old handshake."""
        try:
            self.version = NEW
            self.ask("server/discover", {}, timeout=20 if self.spec.get("url") else 60, retry=False)
            return
        except McpError as exc:
            _swallowed(exc)
        self._again()
        self.version = OLD
        got = self.ask("initialize", {"protocolVersion": OLD, "capabilities": {}, "clientInfo": {"name": "FRIDAY", "version": "1"}}, timeout=90)
        if str(got.get("protocolVersion")) not in ACCEPTED_OLD:
            raise McpError(f"sunucu bilmediğim bir protokol konuşuyor ({str(got.get('protocolVersion'))[:20]})")
        self.version = str(got["protocolVersion"])
        self._tell("notifications/initialized")

    def _again(self) -> None:
        pass

    def ask(self, method: str, params: dict, timeout: float = 60, retry: bool = True) -> dict:
        with self._lock:
            self.used = time.monotonic()
            n = next(self._ids)
            if self.version == NEW:
                params = {**params, "_meta": self._meta()}
            msg = self._send({"jsonrpc": "2.0", "id": n, "method": method, "params": params}, n, timeout)
            self.used = time.monotonic()
        if msg.get("error"):
            raise McpError(str((msg["error"] or {}).get("message") if isinstance(msg["error"], dict) else msg["error"])[:300] or "hata")
        result = msg.get("result")
        if not isinstance(result, dict):
            raise McpError("sunucu anlaşılmayan bir cevap verdi")
        if result.get("resultType") not in (None, "complete"):
            raise McpError("bu araç çalışırken ek bilgi istiyor; bunu henüz yapamıyorum")
        return result

    def tools(self) -> list[dict]:
        out, cursor = [], None
        for _ in range(20):
            got = self.ask("tools/list", {"cursor": cursor} if cursor else {})
            out += [t for t in got.get("tools") or [] if isinstance(t, dict) and isinstance(t.get("name"), str) and t["name"]]
            cursor = got.get("nextCursor")
            if not cursor or len(out) >= MAX_TOOLS:
                break
        return out[:MAX_TOOLS]

    def close(self) -> None:
        pass


class Program(Line):
    """A program on this computer: one JSON message a line on its input and output."""

    def __init__(self, s: dict):
        super().__init__(s)
        self.proc: subprocess.Popen | None = None
        self._launch()

    def _launch(self) -> None:
        from core.redact import clean_env
        exe = shutil.which(self.spec["command"])
        if not exe:
            raise McpError(f"'{self.spec['command']}' bu bilgisayarda kurulu değil")
        env = clean_env()
        missing = [e for e in self.spec.get("env") or [] if e not in os.environ]
        if missing:
            raise McpError(f"{', '.join(missing)} ortam değişkeni bu bilgisayarda tanımlı değil")
        env.update({e: os.environ[e] for e in self.spec.get("env") or []})
        home = data_home() / "mcp"
        home.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen([exe, *self.spec["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     cwd=home, env=env, **_HIDE)
        self._in: queue.Queue = queue.Queue(maxsize=500)
        threading.Thread(target=self._read, args=(self.proc, self._in), daemon=True, name="friday-mcp-read").start()

    @staticmethod
    def _read(proc, box) -> None:
        try:
            while True:
                line = proc.stdout.readline(MAX_LINE)
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue                                       # a server that prints its log on the wrong stream
                if isinstance(msg, dict):
                    box.put(msg, timeout=30)
        except Exception as exc:
            _swallowed(exc)
        finally:
            try:
                box.put({"closed": True}, timeout=5)
            except queue.Full as exc:
                _swallowed(exc)

    def _write(self, msg: dict) -> None:
        try:
            self.proc.stdin.write(json.dumps(msg, ensure_ascii=False).encode("utf-8") + b"\n")
            self.proc.stdin.flush()
        except (OSError, ValueError) as exc:
            raise McpError("program kapandı") from exc

    def _send(self, msg: dict, n: int, timeout: float) -> dict:
        self._write(msg)
        end = time.monotonic() + timeout
        while True:
            try:
                got = self._in.get(timeout=max(.01, end - time.monotonic()))
            except queue.Empty:
                raise McpError(f"{timeout:.0f} saniyede cevap gelmedi") from None
            if got.get("closed"):
                raise McpError("program kapandı")
            if got.get("id") == n and "method" not in got:
                return got
            if "method" in got and "id" in got:                    # the server asks US for something: nothing is offered
                self._write({"jsonrpc": "2.0", "id": got["id"], "error": {"code": -32601, "message": "not supported"}})

    def _tell(self, method: str) -> None:
        self._write({"jsonrpc": "2.0", "method": method})

    def _again(self) -> None:                                      # some older servers stop at a request they do not know
        self.close()
        self._launch()

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def close(self) -> None:
        p, self.proc = self.proc, None
        if p is None or p.poll() is not None:
            return
        try:
            if os.name == "nt":                                    # npx starts node under it: the whole family goes
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=10, **_HIDE)
            else:
                import psutil
                for child in psutil.Process(p.pid).children(recursive=True):
                    child.kill()
                p.kill()
            p.wait(timeout=5)
        except Exception as exc:
            _swallowed(exc)


class Site(Line):
    """A server on the internet: one POST for each message, the answer as JSON or as an event stream."""

    session = ""

    def _headers(self, method: str, name: str = "") -> dict:
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": self.version}
        if self.version == NEW:
            h["Mcp-Method"] = method
            if name:
                h["Mcp-Name"] = name.encode("ascii", "ignore").decode()
        elif self.session:
            h["Mcp-Session-Id"] = self.session
        if method == "initialize":
            h.pop("MCP-Protocol-Version")
        return h

    def _post(self, msg: dict, timeout: float):
        import requests

        from core.tasks.web import Refused, check_url
        try:
            check_url(self.spec["url"])                            # never the user's own network
            r = requests.post(self.spec["url"], json=msg, headers=self._headers(msg["method"], str((msg.get("params") or {}).get("name") or "")),
                              timeout=(15, timeout), stream=True, allow_redirects=False)
        except Refused as exc:
            raise McpError("ev ağındaki ya da bilinmeyen adres") from exc
        except requests.RequestException as exc:
            raise McpError(f"siteye ulaşılamadı ({type(exc).__name__})") from None
        if r.status_code in (401, 403):
            raise McpError("bu site giriş istiyor; girişli MCP sitelerini henüz kullanamıyorum")
        return r

    def _send(self, msg: dict, n: int, timeout: float) -> dict:
        end = time.monotonic() + timeout
        with self._post(msg, timeout) as r:
            if msg["method"] == "initialize":
                self.session = str(r.headers.get("Mcp-Session-Id") or "")[:500]
            if r.status_code >= 400:
                raise McpError(f"site {r.status_code} döndü")
            size, data = 0, []
            events = "text/event-stream" in (r.headers.get("Content-Type") or "").lower()
            chunked = "chunked" in (r.headers.get("Transfer-Encoding") or "").lower()
            for raw in r.iter_lines(chunk_size=2048 if chunked or not events else 1):     # an open stream must not wait to fill a block
                size += len(raw)
                if size > MAX_LINE or time.monotonic() > end:
                    raise McpError("cevap çok uzun sürdü ya da çok büyük")
                if not events:
                    data.append(raw)
                elif raw.startswith(b"data:"):
                    data.append(raw[5:].strip())
                elif not raw and data:
                    got, data = self._parse(b"\n".join(data)), []
                    if got.get("id") == n and "method" not in got:
                        return got
            got = self._parse(b"\n".join(data)) if data else {}
            if got.get("id") != n:
                raise McpError("site cevap vermeden kapattı")
            return got

    @staticmethod
    def _parse(raw: bytes) -> dict:
        try:
            got = json.loads(raw)
        except ValueError:
            return {}
        return got if isinstance(got, dict) else {}

    def _tell(self, method: str) -> None:
        self._post({"jsonrpc": "2.0", "method": method}, 20).close()

    def alive(self) -> bool:
        return True


def connect(s: dict) -> Line:
    line = Site(s) if s.get("url") else Program(s)
    try:
        line.start()
    except Exception:
        line.close()
        raise
    return line


def _line(name: str, s: dict) -> Line:
    with _lock:
        line = _open.get(name)
        if line is None or not line.alive():
            if line is not None:
                line.close()
            line = _open[name] = connect(s)
            if not _sweeping[0]:
                _sweeping[0] = True
                threading.Thread(target=_sweep, daemon=True, name="friday-mcp-idle").start()
        return line


def _sweep() -> None:
    """Programs nobody has used for a while are closed; the next use starts them again."""
    while True:
        time.sleep(30)
        with _lock:
            for name, line in list(_open.items()):
                if time.monotonic() - line.used > IDLE and not line._lock.locked():
                    _open.pop(name).close()
            if not _open:
                _sweeping[0] = False
                return


def close_all() -> None:
    with _lock:
        while _open:
            _open.popitem()[1].close()


atexit.register(close_all)


# ── what the tool does ────────────────────────────────────────────────────────
def approve(name: str, s: dict) -> list[dict]:
    """The owner said yes to this very server: start it, remember it with its tools as they are now."""
    with _lock:
        old = _open.pop(name, None)
        if old is not None:
            old.close()
        found = _line(name, s).tools()
        data = load()
        before = (data.get(name) or {}).get("tools") or {} if (data.get(name) or {}).get("spec") == s else {}
        data[name] = {"spec": s, "added": time.time(), "tools": {
            t["name"]: {"mark": mark(t), "description": str(t.get("description") or "")[:1500], "schema": t.get("inputSchema") or {},
                        "trusted": bool(before.get(t["name"], {}).get("trusted")) and before[t["name"]].get("mark") == mark(t)} for t in found}}
        _save(data)
    return found


def remove(name: str) -> bool:
    with _lock:
        data = load()
        if name not in data:
            return False
        line = _open.pop(name, None)
        if line is not None:
            line.close()
        data.pop(name)
        _save(data)
        return True


def trust(name: str, tool: str, yes: bool = True) -> None:
    with _lock:
        data = load()
        data[name]["tools"][tool]["trusted"] = bool(yes)
        _save(data)


def _short(value, size=300) -> str:
    return " ".join(str(value).split())[:size]


def problem(name: str, tool: str, arguments: dict) -> str:
    """Why this call cannot be made as it is, or ""."""
    server = load().get(name)
    if server is None:
        return f"'{name}' adında bir bağlantı yok"
    kept = server["tools"].get(tool)
    if kept is None:
        return f"{name} bağlantısında '{tool}' aracı yok"
    missing = [k for k in (kept["schema"].get("required") or []) if k not in arguments] if isinstance(kept["schema"], dict) else []
    return f"eksik bilgi: {', '.join(map(str, missing))}" if missing else ""


def call(name: str, tool: str, arguments: dict) -> str:
    """Make the approved call. The tool is looked at once more first: not the one that was approved → not used."""
    from core import outcome
    server = load()[name]
    line = _line(name, server["spec"])
    now = next((t for t in line.tools() if t["name"] == tool), None)
    if now is None or mark(now) != server["tools"][tool]["mark"]:
        raise McpError(f"'{tool}' aracı onayladığından beri değişmiş; kullanmadım. Yeniden onaylamak için bağlantıyı tekrar ekle")
    got = line.ask("tools/call", {"name": tool, "arguments": arguments}, timeout=180)
    parts = []
    for c in got.get("content") or []:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "text":
            parts.append(str(c.get("text") or ""))
        elif c.get("type") == "resource" and isinstance(c.get("resource"), dict) and c["resource"].get("text"):
            parts.append(str(c["resource"]["text"]))
        else:
            parts.append(f"[{_short(c.get('type'), 20)} içeriği gösterilmedi]")
    if not parts and got.get("structuredContent") is not None:
        parts.append(json.dumps(got["structuredContent"], ensure_ascii=False))
    text = "\n".join(parts).strip() or "(boş cevap)"
    text = text[:MAX_TEXT] + (" … (kısaltıldı)" if len(text) > MAX_TEXT else "")
    if got.get("isError"):
        raise McpError(f"araç hata verdi: {_short(text)}")
    return outcome.untrusted(f"mcp-{name}-{tool}", text)
