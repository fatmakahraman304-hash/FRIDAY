"""What is where in a project: files, symbols, who imports whom, addresses, tables. Kept on the disk and read again only where a file changed.

The editor jumps with it, the finder searches in it, and the model gets a short map and the files that fit the request instead of the whole
project. Python is read by its own parser; other languages by the shape of their definitions, which finds nearly all of them but can be fooled.
Files of keys and what .gitignore keeps out are never opened here. No Qt.
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import threading
import tokenize
from collections import Counter
from pathlib import Path

from core.swallowed import note as _swallowed

MOST, BIG = 12_000, 1_000_000
LANG = {".py": "Python", ".pyw": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".vue": "JavaScript", ".svelte": "JavaScript",
        ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".swift": "Swift", ".dart": "Dart",
        ".lua": "Lua", ".sql": "SQL", ".html": "HTML", ".css": "CSS", ".scss": "CSS", ".sh": "Shell", ".ps1": "PowerShell"}
WORDS = {*LANG, ".md", ".txt", ".json", ".toml", ".yml", ".yaml", ".ini", ".cfg", ".xml", ".cmd", ".bat", ".gradle", ".csproj", ".svg", ".csv"}
_N = r"([A-Za-z_$][\w$]*)"
_JS = [(rf"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*{_N}", "işlev"), (rf"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+{_N}", "sınıf"),
       (rf"^\s*(?:export\s+)?(?:const|let|var)\s+{_N}\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|{_N})\s*(?::[^=]+)?=>", "işlev"), (rf"^\s*(?:export\s+)?(?:interface|type|enum)\s+{_N}", "tür"),
       (rf"^(?:export\s+)?(?:const|let|var)\s+{_N}\s*(?::[^=]+)?=", "değer"), (rf"^\s+(?:static\s+|async\s+|get\s+|set\s+|public\s+|private\s+|protected\s+)*{_N}\s*\([^)]*\)\s*(?::\s*[\w<>\[\]| ]+)?\s*\{{\s*$", "yöntem")]
_C = [(rf"^\s*(?:public |private |protected |internal |static |final |abstract |sealed |partial |export |template\s*<[^>]*>\s*)*(?:class|struct|interface|enum|record|union|namespace)\s+{_N}", "sınıf"),
      (rf"^\s*(?:[\w<>\[\],.:*&?~]+\s+)+[*&]*{_N}\s*\([^;{{}}]*\)\s*(?:const|override|noexcept|throws [\w, .]+)?\s*(?:\{{|$|=>)", "işlev")]
SHAPES = {"JavaScript": _JS, "TypeScript": _JS, "Java": _C, "C#": _C, "C": _C, "C++": _C, "Kotlin": [(rf"^\s*(?:\w+\s+)*(?:class|interface|object)\s+{_N}", "sınıf"), (rf"^\s*(?:\w+\s+)*fun\s+(?:<[^>]*>\s*)?(?:\w+\.)?{_N}", "işlev")],
          "Dart": _C, "Go": [(rf"^func\s+(?:\([^)]*\)\s*)?{_N}", "işlev"), (rf"^type\s+{_N}", "tür")], "Rust": [(rf"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+|unsafe\s+|const\s+)*fn\s+{_N}", "işlev"),
          (rf"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait|type|mod)\s+{_N}", "tür")], "Ruby": [(rf"^\s*(?:class|module)\s+{_N}", "sınıf"), (r"^\s*def\s+(?:self\.)?([\w?!]+)", "işlev")],
          "PHP": [(rf"^\s*(?:abstract |final )*(?:class|interface|trait|enum)\s+{_N}", "sınıf"), (rf"^\s*(?:\w+\s+)*function\s+&?{_N}", "işlev")], "Swift": [(rf"^\s*(?:\w+\s+)*(?:class|struct|enum|protocol|extension)\s+{_N}", "sınıf"),
          (rf"^\s*(?:\w+\s+)*func\s+{_N}", "işlev")], "Lua": [(r"^\s*(?:local\s+)?function\s+([\w.:]+)", "işlev")], "Shell": [(r"^\s*(?:function\s+)?([\w-]+)\s*\(\)\s*\{", "işlev")], "PowerShell": [(r"^\s*function\s+([\w-]+)", "işlev")],
          "SQL": [(r"(?i)^\s*create\s+(?:or\s+replace\s+)?(?:table|view|function|procedure)\s+(?:if\s+not\s+exists\s+)?[\"`\[]?([\w.]+)", "tablo")]}
SHAPES = {k: [(re.compile(p), kind) for p, kind in v] for k, v in SHAPES.items()}
_NOT = {"if", "for", "while", "switch", "catch", "return", "else", "function", "new", "await", "do", "constructor", "using", "lock", "throw", "sizeof"}
_IMPORTS = {"JavaScript": r"""(?:from\s*|require\(\s*|import\s*\(?\s*)['"]([^'"]+)['"]""", "Java": r"^\s*import\s+(?:static\s+)?([\w.]+)", "Kotlin": r"^\s*import\s+([\w.]+)", "C#": r"^\s*using\s+([\w.]+)\s*;", "Go": r'^\s*(?:import\s+)?(?:\w+\s+)?"([\w./-]+)"\s*$',
            "Rust": r"^\s*(?:pub\s+)?(?:use|mod)\s+([\w:]+)", "C": r'^\s*#\s*include\s*["<]([^">]+)', "PHP": r"^\s*use\s+([\w\\]+)", "Ruby": r"^\s*require(?:_relative)?\s+['\"]([^'\"]+)", "Dart": r"^\s*import\s+'([^']+)'", "CSS": r"@import\s+(?:url\()?['\"]([^'\"]+)",
            "HTML": r"(?:src|href)=[\"']([^\"'#?:]+\.(?:js|mjs|css))"}
_IMPORTS["TypeScript"], _IMPORTS["C++"] = _IMPORTS["JavaScript"], _IMPORTS["C"]
_IMPORTS = {k: re.compile(v, re.M) for k, v in _IMPORTS.items()}
_ROUTES = [re.compile(r"""@\w+\.(route|get|post|put|patch|delete|websocket)\(\s*['"]([^'"]+)"""), re.compile(r"""\b(?:app|router|server|api)\.(get|post|put|patch|delete|all)\(\s*['"`](/[^'"`]*)"""),
           re.compile(r"""@(Get|Post|Put|Patch|Delete|Request)Mapping\(\s*(?:value\s*=\s*)?["']([^"']+)"""), re.compile(r"""\b(?:re_)?(path)\(\s*r?['"]([^'"]*)['"]\s*,\s*\w""")]
_TABLES = [re.compile(r"(?i)\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?[\"`\[]?([\w.]+)"), re.compile(r"__tablename__\s*=\s*['\"](\w+)"), re.compile(r"class\s+(\w+)\([^)]*models\.Model"), re.compile(r"^model\s+(\w+)\s*\{", re.M)]
CONFIG = re.compile(r"(?i)(^|/)(package\.json|pyproject\.toml|setup\.(py|cfg)|requirements[\w-]*\.txt|tsconfig[\w.]*\.json|vite\.config\.\w+|next\.config\.\w+|webpack\.config\.\w+|dockerfile|docker-compose\.ya?ml|makefile|cargo\.toml|go\.mod|pom\.xml|"
                    r"build\.gradle(\.kts)?|composer\.json|gemfile|pubspec\.yaml|cmakelists\.txt|alembic\.ini|[^/]+\.csproj|\.github/workflows/[^/]+)$")
TEST = re.compile(r"(?i)(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]+$|[._-](test|spec)\.\w+$")


def _python(text: str) -> dict:
    tree = ast.parse(text)
    syms, imports = [], []

    def names(body, inside):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                cls = isinstance(n, ast.ClassDef)
                syms.append([n.name, "sınıf" if cls else "yöntem" if inside else "işlev", n.lineno, inside, n.end_lineno, (ast.get_docstring(n) or "").strip().split("\n")[0][:100]])
                if cls:
                    names(n.body, n.name)
            elif isinstance(n, (ast.Assign, ast.AnnAssign)) and not inside:
                for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                    if isinstance(t, ast.Name):
                        syms.append([t.id, "değer", n.lineno, "", n.end_lineno, ""])
            elif isinstance(n, (ast.If, ast.Try)):
                names(n.body, inside)
    names(tree.body, "")
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = "." * n.level + (n.module or "")
            imports += [base] + [base + ("" if base.endswith(".") else ".") + a.name for a in n.names]
    return {"syms": syms, "imports": list(dict.fromkeys(imports))}


def parse(rel: str, text: str) -> dict:
    lang = LANG.get(Path(rel).suffix.lower(), "")
    out = {"lang": lang, "lines": text.count("\n") + 1, "syms": [], "imports": []}
    if lang == "Python":
        try:
            out.update(_python(text))
        except (SyntaxError, ValueError, RecursionError):
            out["broken"] = True
            out["syms"] = [[m[2], "sınıf" if m[1] == "class" else "işlev", text.count("\n", 0, m.start()) + 1, "", 0, ""] for m in re.finditer(r"^[ \t]*(def|class)[ \t]+(\w+)", text, re.M)]
    elif lang in SHAPES:
        for i, line in enumerate(text.splitlines(), 1):
            if len(line) < 400:
                for shape, kind in SHAPES[lang]:
                    m = shape.match(line)
                    if m and m[1] not in _NOT:
                        out["syms"].append([m[1], kind, i, "", 0, ""])
                        break
    if lang in _IMPORTS:
        out["imports"] = list(dict.fromkeys(m[1] for m in _IMPORTS[lang].finditer(text)))
    if lang and not TEST.search(rel):
        out["routes"] = [[m[1].upper(), m[2], text.count("\n", 0, m.start()) + 1] for r in _ROUTES for m in r.finditer(text)][:200]
        out["tables"] = list(dict.fromkeys(m[1] for r in _TABLES for m in r.finditer(text)))[:100]
    return out


def stems(text: str) -> list[str]:
    """What to look for from a sentence: its words of some length, cut a little so Turkish endings do not matter."""
    from core.turkish import fold
    words = [w for w in re.findall(r"[^\W_]+", fold(re.sub(r"([a-z])([A-Z])", r"\1 \2", text))) if len(w) > 2]
    return list(dict.fromkeys(w if len(w) < 5 else w[:max(4, int(len(w) * 0.6))] for w in words))


class Index:
    def __init__(self, folder: Path, room: Path | None = None):
        self.folder = Path(folder).resolve()
        self.path = Path(room) / (hashlib.sha1(str(self.folder).encode()).hexdigest()[:16] + ".json") if room else None
        self.files: dict[str, dict] = {}
        self._lock = threading.RLock()
        if self.path and self.path.is_file():
            try:
                got = json.loads(self.path.read_text(encoding="utf-8"))
                self.files = got["files"] if got.get("v") == 1 else {}
            except (OSError, ValueError, KeyError, TypeError) as exc:
                _swallowed(exc)

    # ── keeping it true ───────────────────────────────────────────────────
    def names(self):
        """(path, rel) of every file that may be shown to a model."""
        from core.code_checks import Protection, _walk
        guard = Protection(self.folder)
        for p in _walk(self.folder, MOST):
            rel = p.relative_to(self.folder).as_posix()
            if not p.is_symlink() and not guard.reason(rel):
                yield p, rel

    def refresh(self, check=lambda: None) -> int:
        """Read what is new or changed. Returns how many files were read."""
        with self._lock:
            seen, read = {}, 0
            for p, rel in self.names():
                check()
                try:
                    st = p.stat()
                    mark = [st.st_mtime_ns, st.st_size]
                    old = self.files.get(rel)
                    if old and old["mark"] == mark:
                        seen[rel] = old
                        continue
                    text = p.read_text(encoding="utf-8", errors="replace") if p.suffix.lower() in LANG and st.st_size <= BIG else ""
                except OSError as exc:
                    _swallowed(exc)
                    continue
                seen[rel] = {"mark": mark, **parse(rel, text)}
                read += 1
            changed, self.files = read or len(seen) != len(self.files), seen
            if changed and self.path:
                from core.statefile import put_text
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    put_text(self.path, json.dumps({"v": 1, "folder": str(self.folder), "files": seen}, ensure_ascii=False))
                except OSError as exc:
                    _swallowed(exc)
            return read

    # ── asking it ─────────────────────────────────────────────────────────
    def find(self, name: str, near: str = "") -> list[dict]:
        """Where a name is defined: the same file first, then the same language."""
        name = name.rsplit(".", 1)[-1]
        rows = [{"path": rel, "line": s[2], "name": s[0], "kind": s[1], "inside": s[3], "about": s[5]} for rel, f in self.files.items() for s in f["syms"] if s[0] == name]
        lang = self.files.get(near, {}).get("lang")
        return sorted(rows, key=lambda r: (r["path"] != near, self.files[r["path"]]["lang"] != lang, bool(TEST.search(r["path"])), r["path"], r["line"]))

    def symbols(self, words: str = "", most: int = 60) -> list[dict]:
        want = words.lower()
        rows = [(s[0].lower() != want, not s[0].lower().startswith(want), len(s[0]), {"path": rel, "line": s[2], "name": s[0], "kind": s[1], "inside": s[3]}) for rel, f in self.files.items() for s in f["syms"] if want in s[0].lower()]
        return [r[3] for r in sorted(rows, key=lambda r: r[:3])[:most]]

    def _texts(self, only=None):
        for rel in list(self.files):
            if only is None or only(rel):
                p = self.folder / rel
                try:
                    if (p.suffix.lower() in WORDS or not p.suffix) and p.stat().st_size <= BIG:
                        yield rel, p.read_bytes().decode("utf-8")
                except (OSError, UnicodeDecodeError):
                    continue

    def grep(self, words: str, most: int = 400, exact: bool = False, regex: bool = False, check=lambda: None) -> list[dict]:
        """[{path, line, text}] of what stands in the files. Raises re.error for a pattern that is none."""
        shape = re.compile(words if regex else re.escape(words), 0 if exact else re.I)
        out = []
        for rel, text in self._texts():
            check()
            for i, line in enumerate(text.splitlines(), 1):
                if len(line) < 4000 and shape.search(line):
                    out.append({"path": rel, "line": i, "text": line.strip()[:240]})
                    if len(out) >= most:
                        return out
        return out

    def references(self, name: str, near: str = "") -> list[dict]:
        """[{path, line, text, cols}] where the name is used as a name. In Python words inside strings and comments do not count."""
        name = name.rsplit(".", 1)[-1]
        lang = self.files.get(near, {}).get("lang")
        family = {"JavaScript", "TypeScript", "HTML"} if lang in ("JavaScript", "TypeScript") else {"C", "C++"} if lang in ("C", "C++") else {lang}
        shape, out = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])"), []
        for rel, text in self._texts(lambda r: not lang or self.files[r]["lang"] in family):
            if name not in text:
                continue
            real = _python_names(text, name) if rel.endswith((".py", ".pyw")) else None
            for i, line in enumerate(text.splitlines(), 1):
                cols = [m.start() for m in shape.finditer(line)] if real is None else real.get(i, [])
                if cols:
                    out.append({"path": rel, "line": i, "text": line.strip()[:240], "cols": cols})
        return out

    def rename(self, name: str, new: str, near: str = "") -> dict[str, str]:
        """{path: the whole new text}. Nothing is written here."""
        if not re.fullmatch(r"[A-Za-z_$][\w$]*", new) or new == name:
            raise ValueError("Yeni ad bir kod adı olmalı: harf, rakam ve alt çizgi.")
        out: dict = {}
        for r in self.references(name, near):
            rows = out.setdefault(r["path"], (self.folder / r["path"]).read_bytes().decode("utf-8").splitlines(keepends=True))
            line = rows[r["line"] - 1]
            for c in reversed(r["cols"]):
                line = line[:c] + new + line[c + len(name):]
            rows[r["line"] - 1] = line
        return {k: "".join(v) for k, v in out.items()}

    def links(self) -> dict[str, set[str]]:
        """{file: the project's own files it uses}"""
        py = {re.sub(r"(/__init__)?\.py$", "", rel).replace("/", "."): rel for rel in self.files if rel.endswith(".py")}
        out = {}
        for rel, f in self.files.items():
            mine, here = set(), Path(rel).parent
            for name in f["imports"]:
                if f["lang"] == "Python":
                    dots = len(name) - len(name.lstrip("."))
                    if dots:
                        base = here
                        for _ in range(dots - 1):
                            base = base.parent
                        name = ".".join([*base.parts, *filter(None, [name.lstrip(".")])])
                    hit = py.get(name) or py.get(name.rpartition(".")[0])
                elif name.startswith(".") or f["lang"] in ("HTML", "CSS", "C", "C++"):
                    at = _tidy((here / name).as_posix())
                    hit = next((c for c in (at, *(at + e for e in (".ts", ".tsx", ".js", ".jsx", ".mjs", "/index.ts", "/index.tsx", "/index.js"))) if c in self.files), None)
                else:
                    hit = None
                if hit and hit != rel:
                    mine.add(hit)
            out[rel] = mine
        return out

    def relevant(self, request: str, most: int = 10) -> list[str]:
        """The files a request is probably about, by its words in their names and symbols."""
        want = stems(request)
        if not want:
            return []
        from core.turkish import fold
        weight, score = Counter(), {}
        hay = {rel: (fold(rel), fold(" ".join(s[0] + " " + s[5] for s in f["syms"]))) for rel, f in self.files.items() if f["lang"]}
        for w in want:
            weight[w] = sum(w in a or w in b for a, b in hay.values())
        for rel, (a, b) in hay.items():
            got = sum((3 * (w in a) + (w in b)) / (1 + weight[w]) ** 0.5 for w in want)
            if got:
                score[rel] = got * (0.6 if TEST.search(rel) else 1)
        return sorted(score, key=lambda r: -score[r])[:most]

    # ── what stands out ───────────────────────────────────────────────────
    def unused(self) -> list[str]:
        """Python functions and classes whose name appears nowhere else in the project."""
        count: Counter = Counter()
        for _rel, text in self._texts():
            count.update(re.findall(r"[A-Za-z_]\w*", text))
        return [f"{rel}:{s[2]} {s[1]} {s[0]}" for rel, f in self.files.items() if f["lang"] == "Python" and not TEST.search(rel) for s in f["syms"]
                if s[1] != "değer" and count[s[0]] == 1 and not s[0].startswith("__") and not re.match(r"(visit|do|test|on)_|(paint|mouse|key|close|show|hide|resize|event|enter|leave|drag|drop|wheel|focus)\w*Event$", s[0])]

    def twins(self) -> list[str]:
        """Python functions of six lines or more with the same body."""
        seen: dict = {}
        for rel, text in self._texts(lambda r: self.files[r]["lang"] == "Python" and not TEST.search(r)):
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError, RecursionError):
                continue
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno >= 6:
                    seen.setdefault(ast.dump(ast.Module(body=n.body, type_ignores=[])), []).append(f"{rel}:{n.lineno} {n.name}")
        return [" = ".join(v) for v in seen.values() if len(v) > 1]

    def risks(self) -> list[str]:
        out = []
        for rel, text in self._texts(lambda r: bool(self.files[r]["lang"]) and not TEST.search(r)):
            for i, line in enumerate(text.splitlines(), 1):
                if len(line) < 2000 and not line.lstrip().startswith(("#", "//", "*")):
                    for shape, why in RISKS:
                        if shape.search(line):
                            out.append(f"{rel}:{i} {why}")
                            break
        return out

    # ── the map ───────────────────────────────────────────────────────────
    def map(self, most: int = 6000, request: str = "") -> str:
        from core.code_checks import detect_stack
        f = self.files
        langs = Counter()
        for v in f.values():
            if v["lang"]:
                langs[v["lang"]] += v["lines"]
        links = self.links()
        used = Counter(t for s in links.values() for t in s)
        stack = detect_stack(self.folder)
        part = lambda title, rows: [f"{title}: " + "; ".join(rows)] if rows else []                    # noqa: E731
        out = [f"{len(f)} dosya, {sum(v['lines'] for v in f.values() if v['lang'])} kod satırı."]
        out += part("Diller", [f"{k} {n} satır" for k, n in langs.most_common(8)])
        out += part("Giriş", stack["entry_points"][:8]) + part("Paketler", stack["frameworks"][:30]) + part("Testler", [stack["test_name"]] if stack["test_name"] else [])
        out += part("Ayar dosyaları", [r for r in f if CONFIG.search(r)][:15]) + part("Test klasörleri", sorted({str(Path(r).parent.as_posix()) for r in f if TEST.search(r) and f[r]["lang"]})[:8])
        out += part("En çok kullanılan modüller", [f"{r} ({n} dosya kullanıyor)" for r, n in used.most_common(30) if not r.endswith("__init__.py")][:12])
        out += part("Adresler", [f"{m} {u} ({r}:{n})" for r, v in f.items() for m, u, n in v.get("routes") or []][:40]) + part("Tablolar", [f"{t} ({r})" for r, v in f.items() for t in v.get("tables") or []][:40])
        near = self.relevant(request) if request else []
        if near:
            out.append("İstekle ilgili olabilecek dosyalar:")
            out += [f"- {r} ({f[r]['lines']} satır): " + ", ".join(f"{s[0]}:{s[2]}" for s in f[r]["syms"] if s[1] not in ("yöntem", "değer"))[:300] for r in near]
        rooms: dict = {}
        for r, v in f.items():
            if v["lang"] and not TEST.search(r):
                rooms.setdefault(Path(r).parent.as_posix(), []).append(r)
        out.append("Klasörler:")
        for room, rows in sorted(rooms.items(), key=lambda kv: (kv[0].count("/"), kv[0])):
            rows.sort(key=lambda r: (-used[r], r))
            out.append(f"- {room}/ ({len(rows)}): " + ", ".join(Path(r).name + (f" [{', '.join(s[0] for s in f[r]['syms'] if s[1] in ('sınıf', 'tür'))[:80]}]" if any(s[1] in ("sınıf", "tür") for s in f[r]["syms"]) else "") for r in rows[:14])
                       + (" …" if len(rows) > 14 else ""))
        text = "\n".join(out)
        return text if len(text) <= most else text[:most].rsplit("\n", 1)[0] + "\n…"

    def outline(self, rel: str) -> str:
        v = self.files.get(rel)
        if v is None:
            return ""
        links = self.links()
        by = sorted(r for r, s in links.items() if rel in s)
        return "\n".join([f"{rel}: {v['lang'] or 'metin'}, {v['lines']} satır" + (", sözdizimi bozuk" if v.get("broken") else ""), "Kullandıkları: " + (", ".join(sorted(links[rel])) or "-"), "Onu kullananlar: " + (", ".join(by[:40]) or "-")]
                         + [f"{s[2]:5} {'  ' if s[3] else ''}{s[1]} {s[0]}" + (f" — {s[5]}" if s[5] else "") for s in v["syms"][:300]])


RISKS = [(re.compile(p), why) for p, why in (
    (r"(?<![\w.])(?:eval|exec)\(\s*(?!['\"])", "dışarıdan gelen metni kod olarak çalıştırabilir (eval/exec)"), (r"shell\s*=\s*True", "kabukla komut çalıştırıyor (shell=True)"), (r"\bos\.system\(", "kabukla komut çalıştırıyor (os.system)"),
    (r"\bpickle\.loads?\(|\byaml\.load\((?!.*Safe)", "güvenilmeyen veriyi nesneye çeviriyor"), (r"verify\s*=\s*False|rejectUnauthorized:\s*false|CERT_NONE", "sertifika denetimi kapalı"),
    (r"(?i)\b(?:execute|query)\(\s*(?:f['\"]|['\"][^'\"]*['\"]\s*(?:%|\+)|`[^`]*\$\{)", "SQL metne değer yapıştırılarak kuruluyor"), (r"\.innerHTML\s*=\s*(?!['\"`][^$]*['\"`]\s*;?$)|dangerouslySetInnerHTML|v-html=", "sayfaya denetlenmemiş HTML koyuyor"),
    (r"""(?i)(?:api_?key|secret|passw(?:or)?d|token)\s*[:=]\s*['"][A-Za-z0-9_\-/+]{16,}['"]""", "kodun içinde anahtar ya da şifre var gibi"), (r"\bhashlib\.(?:md5|sha1)\(.*passw|\bcreateHash\(['\"](?:md5|sha1)", "zayıf şifreleme"), (r"(?i)debug\s*=\s*True\b", "hata ayıklama açık"))]


def _python_names(text: str, name: str) -> dict[int, list[int]]:
    out: dict = {}
    try:
        for t in tokenize.generate_tokens(io.StringIO(text).readline):
            if t.type == tokenize.NAME and t.string == name:
                out.setdefault(t.start[0], []).append(t.start[1])
    except (tokenize.TokenError, SyntaxError, IndentationError):
        for m in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text):
            line = text.count("\n", 0, m.start()) + 1
            out.setdefault(line, []).append(m.start() - (text.rfind("\n", 0, m.start()) + 1))
    return out


def _tidy(path: str) -> str:
    out: list = []
    for p in path.split("/"):
        if p == ".." and out:
            out.pop()
        elif p not in (".", ""):
            out.append(p)
    return "/".join(out)


_kept: dict[Path, Index] = {}
_lock = threading.Lock()


def of(folder: Path, room: Path | None = None) -> Index:
    """The one index of a folder in this process."""
    folder = Path(folder).resolve()
    with _lock:
        if folder not in _kept:
            _kept[folder] = Index(folder, room)
        return _kept[folder]
