"""What Kod Ajanı knows of a project before it changes something, and what it looks at afterwards.

Any folder may be given: a website, a game, FRIDAY herself. So the languages, the libraries, the way to start it and its own tests are read from its
files, together with the rules it has written down (AGENTS.md and the like). Files with keys in them, and whatever .gitignore keeps out, are neither
read nor changed: a model that rewrites a settings file from memory loses the keys that stood in it. For FRIDAY there are rules no file shows
(`_FridayProfile`): what runs on which thread, and what the tools may use of the window.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from fnmatch import fnmatch
from pathlib import Path

from core.identity import BACKUP_DIR
from core.swallowed import note as _swallowed

_SKIP_DIRS = {*".git .hg .svn node_modules venv .venv env __pycache__ .mypy_cache .pytest_cache dist build .idea .vscode .next target".split(), BACKUP_DIR}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


# ── what is not touched ──────────────────────────────────────────────────────
# A name such as "token" makes a secret only of a file of data; token_utils.py is code like any other.
_SECRET_RE = re.compile(r"(?:^|/)(?:\.env(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519)(?:\.pub)?|[^/]*\.(?:pem|key|p12|pfx|keystore|jks)|"
                        r".*(?:secret|credential|passw(?:or)?d|token|api[_-]?key).*\.(?:json|ya?ml|toml|ini|cfg|conf|txt|env|properties|xml))$", re.I)


def _ignore_patterns(folder: Path) -> list[str]:
    """The lines of .gitignore. One that takes something back ("!") is passed over: that only keeps more out."""
    lines = (re.split(r"\s+#", line.strip(), maxsplit=1)[0] for line in _read(folder / ".gitignore").splitlines())
    return [line for line in lines if line and line[0] not in "#!"]


def _ignored(rel: str, patterns: list[str]) -> bool:
    """Is this file, or a folder it lies in, named there? With a slash in it a pattern means the way from the top, without one any single name."""
    parts = rel.split("/")
    for pattern in patterns:
        folder_only, name = pattern.endswith("/"), pattern.strip("/").replace("**/", "")
        most = len(parts) - folder_only
        tried = ("/".join(parts[:i + 1]) for i in range(most)) if "/" in pattern.strip("/") else parts[:most]
        if any(fnmatch(this, name) for this in tried):
            break
    else:
        return False
    return True


class Protection:
    """What must stay out of a project's files, and why."""

    def __init__(self, folder: Path):
        self.patterns = _ignore_patterns(folder)          # as they are now: the agent may change the file itself later

    def reason(self, rel: str) -> str:
        """Why this file is left alone, or ""."""
        rel = "/".join(filter(None, re.split(r"[\\/]+", rel)))
        if _SECRET_RE.search(rel):
            return "keys or passwords seem to be in it"
        if rel != ".gitignore" and _ignored(rel, self.patterns):
            return "the project's .gitignore leaves it out"
        return ""


# ── files of data ────────────────────────────────────────────────────────────
def _parsed(rel: str, text: str) -> list:
    """What a JSON, TOML or YAML file holds, a list because YAML may hold several; [] for other files. Raises on a mistake in it."""
    kind = Path(rel).suffix.lower()
    if kind == ".json":
        return [json.loads(text)]
    if kind == ".toml":
        import tomllib
        return [tomllib.loads(text)]
    if kind in (".yml", ".yaml"):
        try:
            import yaml
        except ImportError:                                    # then nobody here can say
            return []
        return list(yaml.safe_load_all(text))
    return []


def dropped_data(rel: str, old: str, new: str) -> str:
    """The keys a change of a data file loses, or ''. A model that adds one writes the whole file again, out of what it remembers."""
    def keys(text: str) -> set[str]:
        found = set()
        for data in _parsed(rel, text):
            for key, value in data.items():
                found |= {str(key), *(f"{key}.{inner}" for inner in value)} if isinstance(value, dict) else {str(key)}
        return found
    try:
        return ", ".join(sorted(keys(old) - keys(new))[:12])
    except Exception as exc:                                   # noqa: BLE001 - not a table, or broken before already
        _swallowed(exc)
        return ""


# ── what the project is ──────────────────────────────────────────────────────
_LANGUAGES = {f".{ending}": name for name, endings in {
    "Python": "py", "JavaScript": "js mjs jsx", "TypeScript": "ts tsx", "Java": "java", "Kotlin": "kt", "C#": "cs", "Go": "go", "Rust": "rs", "Ruby": "rb", "PHP": "php", "C++": "cpp",
    "C": "c", "Swift": "swift", "Dart": "dart", "Lua": "lua", "HTML": "html", "CSS": "css", "GDScript": "gd"}.items() for ending in endings.split()}
_STARTS = ("main.py app.py manage.py __main__.py run.py server.py index.js server.js app.js main.js src/main.ts src/index.ts src/main.py main.go src/main.rs Program.cs").split()


def _walk(folder: Path, limit: int = 20_000):
    """The files of a project, without what was made or fetched."""
    for root, folders, files in os.walk(folder):
        folders[:] = [name for name in folders if name not in _SKIP_DIRS]
        for name in files[:max(limit, 0)]:
            yield Path(root, name)
        limit -= len(files)
        if limit <= 0:
            return


def _project_python(folder: Path) -> str:
    """The Python of the project's own environment, where its libraries are; else the one running this (never the one without a console)."""
    for env in (".venv", "venv", "env"):
        for exe in (folder / env / "Scripts" / "python.exe", folder / env / "bin" / "python"):
            if exe.is_file():
                return str(exe)
    own = Path(sys.executable)
    console = own.with_name("python.exe")
    return str(console if own.name.lower() == "pythonw.exe" and console.is_file() else own)


def _has_module(python: str, module: str) -> bool:
    try:
        return subprocess.run([python, "-c", f"import {module}"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        _swallowed(exc)
        return False


def _libraries(folder: Path, package: dict) -> list[str]:
    named = {found[1] for line in _read(folder / "requirements.txt").splitlines() if (found := re.match(r"\s*([\w.-]+)", line))}
    named.update(re.findall(r'^\s*"([A-Za-z0-9_.\-]+)', _read(folder / "pyproject.toml"), re.M))
    for key in ("dependencies", "devDependencies"):
        named.update(package.get(key) or {})
    return sorted(named)[:40]


def _python_tests(folder: Path, python: str) -> tuple[list[str], str]:
    if _has_module(python, "pytest"):
        return [python, "-m", "pytest", "-q", "-p", "no:cacheprovider"], "pytest"
    tests = folder / "tests"
    where = ["-s", "tests"] if tests.is_dir() and not (tests / "__init__.py").is_file() else []
    return [python, "-m", "unittest", "discover", "-q", *where], "unittest"


def detect_stack(folder: Path) -> dict:
    """Its languages, libraries, beginnings and tests."""
    files = list(_walk(folder))
    languages = [name for name, _n in Counter(_LANGUAGES[file.suffix.lower()] for file in files if file.suffix.lower() in _LANGUAGES).most_common()]
    try:
        package = json.loads(_read(folder / "package.json") or "{}")
    except ValueError:
        package = {}
    stack = {"languages": languages, "frameworks": _libraries(folder, package), "entry_points": [name for name in _STARTS if (folder / name).is_file()], "python": None,
             "test_cmd": None, "test_name": "", "node": False, "notes": [], "profiles": [profile.name for profile in _PROFILES if profile.detect(folder)]}
    if package.get("main"):
        stack["entry_points"].append(str(package["main"]))
    if "Python" in languages:
        python = stack["python"] = _project_python(folder)
        if Path(python).is_relative_to(folder):
            stack["notes"].append(f"Uses its own virtual environment ({Path(python).parent.parent.name}).")
        if (folder / "tests").is_dir() or any(re.fullmatch(r"test_.*\.py|.*_test\.py", file.name.lower()) for file in files):
            stack["test_cmd"], stack["test_name"] = _python_tests(folder, python)
    if package:
        script, fetched = str((package.get("scripts") or {}).get("test") or ""), (folder / "node_modules").is_dir()
        stack["node"] = bool(shutil.which("node"))
        if script and not fetched:
            stack["notes"].append("Has an npm test script, but dependencies are not installed (no node_modules), so it cannot be run.")
        elif script and "no test specified" not in script and not stack["test_cmd"] and (npm := shutil.which("npm")):
            stack["test_cmd"], stack["test_name"] = [npm, "test", "--silent"], "npm test"
    return stack


def fingerprint(folder: Path) -> str:
    """Another one when a file came, went or changed its size: then the project is looked at again."""
    seen = hashlib.sha1()
    for file in sorted(_walk(folder, 5000)):
        try:
            seen.update(f"{file.relative_to(folder).as_posix()}:{file.stat().st_size}\n".encode())
        except OSError as exc:
            _swallowed(exc)
    return seen.hexdigest()


# ── what the model is told of it ─────────────────────────────────────────────
def rules_file(folder: Path) -> Path | None:
    named = ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", ".github/CONTRIBUTING.md", ".cursorrules", ".github/copilot-instructions.md")
    return next((folder / name for name in named if (folder / name).is_file()), None)


def project_guide(folder: Path, stack: dict | None = None) -> str:
    """The project's own rules, what its files say, and what is known of this kind of project."""
    stack, rules = stack or detect_stack(folder), rules_file(folder)
    facts = ["## What this project is (read from its files)", f"- Languages: {', '.join(stack['languages']) or 'unknown'}"]
    if stack["frameworks"]:
        facts.append(f"- Libraries: {', '.join(stack['frameworks'])}. Use these; add another only when the request cannot do without.")
    if stack["entry_points"]:
        facts.append(f"- It starts from: {', '.join(stack['entry_points'])}")
    if stack["test_cmd"]:
        facts.append(f"- Its tests run with {stack['test_name']}: they have to pass afterwards, and what is new gets a test written like the others.")
    facts += (f"- {note}" for note in stack["notes"])
    parts = [f"## The project's own rules ({rules.name})\n\n{_read(rules)[:40_000]}" if rules else "", "\n".join(facts)]
    parts += (profile.guide(folder) for profile in _PROFILES if profile.name in stack["profiles"])
    return "\n\n".join(filter(None, parts))


# ── what is looked at afterwards ─────────────────────────────────────────────
def syntax_problems(folder: Path, written: dict[str, str]) -> dict[str, str]:
    """{file: mistake} for what can be read without running anything."""
    wrong, node = {}, shutil.which("node")
    for rel, text in written.items():
        try:
            if rel.lower().endswith(".py"):
                compile(text, rel, "exec")
            elif node and rel.lower().endswith((".js", ".mjs", ".cjs")):
                said = subprocess.run([node, "--check", str(folder / rel)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
                if said.returncode:
                    wrong[rel] = f"JavaScript syntax error: {(said.stderr or said.stdout).strip()[-600:]}"
            else:
                _parsed(rel, text)
        except SyntaxError as exc:
            wrong[rel] = f"{type(exc).__name__}: {exc.msg} (line {exc.lineno})"
        except Exception as exc:                               # noqa: BLE001 - what each reader calls a mistake
            wrong[rel] = f"{type(exc).__name__}: {str(exc)[:300]}"
    return wrong


class _FridayProfile:
    """FRIDAY's own code. The full rules are in AGENTS.md; here are the two that break most often, and what tools may ask of the window."""
    name = "friday"

    def detect(self, folder: Path) -> bool:
        return (folder / "ui.py").is_file() and (folder / "core" / "plugin_loader.py").is_file()

    def guide(self, folder: Path) -> str:
        offered = self._player_api(folder / "ui.py")
        return ("## Tests with windows\n\nEvery file under tests/ runs in a process of its own. A test may make its QApplication (QApplication.instance() or QApplication([])) and has to "
                "keep hold of it; the program's own is made in ui.py and nowhere else.") + (f"\n\n## What a tool can ask of `player`, from any thread (read from ui.py)\n\n```\n{offered}\n```" if offered else "")

    @staticmethod
    def _player_api(ui_file: Path) -> str:
        """The methods of the window that may be called from any thread, as they stand in its file."""
        try:
            ui = next((node for node in ast.parse(_read(ui_file)).body if isinstance(node, ast.ClassDef) and node.name == "FridayUI"), None)
        except SyntaxError:
            ui = None
        lines = []
        for method in ui.body if ui else ():
            if not isinstance(method, ast.FunctionDef) or method.name.startswith("_"):
                continue
            said = ast.get_docstring(method) or ("Thread-safe: append a line to the activity log." if method.name == "write_log" else "")
            if said.lower().startswith("thread-safe"):
                lines.append(f"player.{method.name}({re.sub(r'^self(, )?', '', ast.unparse(method.args))})")
                lines += (f"    {line}" for line in said.splitlines())
        return "\n".join(lines)

    def static(self, _folder: Path, written: dict[str, str]) -> dict[str, str]:
        wrong: dict[str, list[str]] = {}
        for rel, text in written.items():
            try:
                nodes = list(ast.walk(ast.parse(text))) if rel.endswith(".py") else []
            except SyntaxError:                                # said by syntax_problems
                continue
            of, name = wrong.setdefault(rel, []), rel.rsplit("/", 1)[-1]
            modules = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names} | {node.module or "" for node in nodes if isinstance(node, ast.ImportFrom)}
            if rel.startswith(("plugins/", "actions/")) and any(module.startswith(("PyQt6.QtWidgets", "PyQt6.QtGui")) for module in modules):
                of.append("It imports PyQt6 widgets, but plugins/ and actions/ run on worker threads: a widget made there fails with 'Cannot set parent, new parent is in a different "
                          "thread' and nothing is seen. Take every PyQt6 import out and show things through the player's thread-safe methods (a quiz: player.show_quiz). See AGENTS.md.")
            makes_app = any(isinstance(node, ast.Call) and getattr(node.func, "id", "") == "QApplication" for node in nodes)
            if makes_app and rel != "ui.py" and not (rel.startswith("tests/") and name.startswith("test_")):
                of.append("It creates a QApplication; the program has its only one in ui.py, and a second breaks the window. Remove it.")
            defined = {getattr(target, "id", "") for node in nodes if isinstance(node, ast.Assign) and node.col_offset == 0 for target in node.targets}
            defined |= {node.name for node in nodes if isinstance(node, ast.FunctionDef) and node.col_offset == 0}
            if nodes and rel.startswith("plugins/") and not name.startswith("_") and not {"PLUGIN", "run"} <= defined:
                of.append("A plugin needs a module-level PLUGIN dict and a module-level def run(parameters, player=None) -> str. See plugins/_template.py.")
        return {rel: " ".join(said) for rel, said in wrong.items() if said}


_PROFILES = [_FridayProfile()]


def static_problems(folder: Path, written: dict[str, str], stack: dict) -> dict[str, str]:
    """Mistakes in how it is written, and against the rules of this kind of project."""
    wrong = syntax_problems(folder, written)
    for profile in _PROFILES:
        if profile.name in stack["profiles"]:
            for rel, said in profile.static(folder, written).items():
                wrong[rel] = " ".join(filter(None, (wrong.get(rel), said)))
    return wrong
