"""Right after a file is written: is it whole, and is it in the project's own form?

Language servers give an agent this, at the price of hundreds of megabytes for each language. The same faults are found here by the small tools
that are on the computer anyway, on the one file that changed: ruff or Python's own reader, node --check (also for the scripts inside a page),
JSON and TOML. Nothing of the project is started by that. Its formatter is used only where the project has set one up. No Qt.
"""
from __future__ import annotations

import ast
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

from core.swallowed import note as _swallowed

_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
PRETTY = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".css", ".scss", ".html", ".vue", ".json", ".md", ".yaml", ".yml"}
_RUFF = "E9,F402,F502,F503,F504,F506,F507,F601,F602,F621,F622,F63,F7,F811,F82"      # what breaks when it runs, not matters of taste


def _run(argv: list[str], cwd: Path, seconds: float = 12) -> tuple[int, str]:
    from core.friday_agent import Workspace
    try:
        r = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, env=Workspace.child_env(), **_HIDE)
        return r.returncode, (r.stdout + "\n" + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        _swallowed(exc)
        return -1, ""


def _ruff() -> list[str]:
    import importlib.util
    exe = shutil.which("ruff")
    return [exe] if exe else [sys.executable, "-m", "ruff"] if importlib.util.find_spec("ruff") else []


class _Scripts(html.parser.HTMLParser):
    """The scripts written inside a page: (line it begins at, kind, text)."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.found, self._in = [], None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            a = dict(attrs)
            kind = (a.get("type") or "").lower()
            self._in = kind if "src" not in a and kind in ("", "text/javascript", "application/javascript", "module") else None

    def handle_data(self, data):
        if self._in is not None and data.strip():
            self.found.append((self.getpos()[0], self._in, data))

    def handle_endtag(self, tag):
        if tag == "script":
            self._in = None


def _script(text: str, module: bool, name: str, above: int) -> list[str]:
    """What node says about this text without running it. `above`: lines of the page over it."""
    node = shutil.which("node")
    if not node:
        return []
    with tempfile.TemporaryDirectory(prefix="kod-bak-", ignore_cleanup_errors=True) as d:
        p = Path(d) / ("a.mjs" if module else "a.cjs")
        p.write_text(text, encoding="utf-8")
        code, said = _run([node, "--check", str(p)], Path(d))
    if code <= 0:
        return []
    what = re.search(r"^(\w*Error: .*)$", said, re.M)
    line = re.search(r"a\.[mc]js:(\d+)", said)
    if what and re.search(r"Cannot use (?:'import\.meta'|import statement)|Unexpected token 'export'|await is only valid", what[1]) and not module:
        return _script(text, True, name, above)              # written as a module: read as one
    if what and "Unexpected token '<'" in what[1] and re.search(r"</?[A-Za-z][\w.]*[\s/>]", text) and re.search(r"\bfrom\s+['\"](?:react|preact|solid-js)|require\(['\"]react", text):
        return []                                            # JSX in a .js file: a build step reads that, node does not
    return [f"{name}:{int(line[1]) + above if line else '?'}: {what[1] if what else said[:200]}"]


def problems(folder: Path, rel: str) -> list[str]:
    """Faults of this one file that would stop it, with their lines. [] when there are none, or nothing here can tell."""
    p = Path(folder) / rel
    end = p.suffix.lower()
    try:
        if not p.is_file() or p.stat().st_size > 1_500_000:
            return []
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return []
    try:
        if end in (".py", ".pyi", ".pyw"):
            ast.parse(text, filename=rel)
            ruff = _ruff()
            if not ruff:
                return []
            code, said = _run([*ruff, "check", "--isolated", "--no-cache", "--quiet", "--select", _RUFF, "--output-format", "concise", str(p)], Path(folder))
            rows = re.findall(r":(\d+):\d+: ([A-Z]\d+)(?: \[\*\])? (.+)", said) if code == 1 else []
            return [f"{rel}:{n}: {what} ({rule})" for n, rule, what in rows[:8]]
        if end == ".json" and p.name not in ("tsconfig.json", "jsconfig.json") and ".vscode" not in p.parts:
            if not re.search(r"^\s*(?://|/\*)", text, re.M):   # with comments it is a settings file whose program allows them
                json.loads(text)
        elif end == ".toml":
            import tomllib
            tomllib.loads(text)
        elif end in (".js", ".mjs", ".cjs"):
            return _script(text, end == ".mjs", rel, 0)
        elif end in (".html", ".htm") and "{%" not in text and "{{" not in text:
            reader = _Scripts()
            reader.feed(text)
            return [x for line, kind, script in reader.found[:12] for x in _script(script, kind == "module", rel, line - 1)][:6]
    except RecursionError:
        return []
    except SyntaxError as exc:
        return [f"{rel}:{exc.lineno}: {exc.msg}"]
    except ValueError as exc:
        return [f"{rel}: {str(exc)[:200]}"]
    return []


class _Links(html.parser.HTMLParser):
    """The files a page needs from beside it."""

    def __init__(self):
        super().__init__()
        self.found: list[tuple[int, str]] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        want = a.get("src") if tag in ("script", "img", "audio", "video", "source", "iframe") else a.get("href") if tag == "link" and "stylesheet" in (a.get("rel") or "") else a.get("href") if tag == "a" else None
        if want:
            self.found.append((self.getpos()[0], want))


def missing(folder: Path, rel: str) -> list[str]:
    """What this page loads or leads to that is not in the project. Asked when the work is done: before that a file may simply not be written yet."""
    page = Path(folder) / rel
    if page.suffix.lower() not in (".html", ".htm") or not page.is_file() or page.stat().st_size > 1_500_000:
        return []
    text = page.read_text(encoding="utf-8", errors="replace")
    if "{%" in text or "{{" in text or (Path(folder) / "package.json").is_file():       # a template, or a page that a build puts together
        return []
    reader = _Links()
    reader.feed(text)
    out = []
    for line, want in reader.found:
        name = unquote(want.split("#")[0].split("?")[0]).strip()
        if not name or re.match(r"[a-z][a-z0-9+.-]*:|//|/", name, re.I) or not re.search(r"\.\w{1,8}$", name):
            continue
        p = page.parent / name
        if not p.exists():
            out.append(f"{rel}:{line}: {name} diye bir dosya yok")
        elif p.name not in {x.name for x in p.parent.iterdir()}:                         # Windows opens it, the internet does not
            out.append(f"{rel}:{line}: {name} adının büyük ve küçük harfleri dosyanınkiyle aynı değil")
    return list(dict.fromkeys(out))[:8]


def former(folder: Path, rel: str, own: bool) -> list[str]:
    """The project's own formatter for this file, or []. One that is code of the project itself (prettier) only where its code may run."""
    folder, end = Path(folder), Path(rel).suffix.lower()
    if end in (".py", ".pyi"):
        try:
            text = (folder / "pyproject.toml").read_text(encoding="utf-8", errors="replace") if (folder / "pyproject.toml").is_file() else ""
        except OSError:
            text = ""
        if "[tool.black]" in text and shutil.which("black"):
            return ["black", "-q", rel]
        if ("[tool.ruff" in text or any((folder / n).is_file() for n in ("ruff.toml", ".ruff.toml"))) and _ruff():
            return [*_ruff(), "format", "-q", rel]
    elif end == ".go" and shutil.which("gofmt"):
        return ["gofmt", "-w", rel]
    elif end == ".rs" and shutil.which("rustfmt"):
        return ["rustfmt", "--edition", "2021", rel]
    elif end in PRETTY and own:
        exe = folder / "node_modules" / ".bin" / ("prettier.cmd" if os.name == "nt" else "prettier")
        try:
            pack = (folder / "package.json").read_text(encoding="utf-8", errors="replace") if (folder / "package.json").is_file() else ""
        except OSError:
            pack = ""
        if '"prettier"' in pack and exe.is_file():
            return [str(exe), "--log-level", "silent", "--write", rel]
    return []


def shape(folder: Path, rel: str, own: bool) -> bool:
    """Put the file into the project's form. Did that change it?"""
    argv, p = former(folder, rel, own), Path(folder) / rel
    if not argv:
        return False
    before = p.read_bytes()
    code, _said = _run(argv, Path(folder), 20)
    after = p.read_bytes() if p.is_file() else b""
    if code or not after and before:                         # a tool that failed half way leaves nothing behind
        if after != before:
            p.write_bytes(before)
        return False
    return after != before


__all__ = ["former", "missing", "problems", "shape"]
