"""Does anything notice when a feature breaks? Every check of core/feature_catalog.py is broken on purpose, one at a
time, in a throw-away copy, and the tests that mention it are run there.

    python tools/audit_mutations.py out.json [letter or text ...]            with the tests
    python tools/audit_mutations.py --trials out.json [letter or text ...]   with the audit's own trials (core/trials)

A function returns None instead of its answer, a tool's action answers nothing. "yakalandı" = at least one test failed,
so the feature really is tried; "yakalanmadı" = it could stop working and nobody would know.
Nothing in the real folder is touched; HOME is a temporary folder; it opens nothing and sends nothing.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def copy(dest: Path):
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, check=True).stdout.decode().split("\0")
    for n in filter(None, names):
        if (ROOT / n).is_file():
            (dest / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / n, dest / n)


def tool_files() -> dict:
    out = {}
    for folder in ("plugins", "actions"):
        for p in sorted((ROOT / folder).glob("*.py")):
            m = re.search(r"^(PLUGIN|TOOL)\s*=\s*\{.*?[\"']name[\"']:\s*[\"'](\w+)[\"']", p.read_text(encoding="utf-8"), re.S | re.M)
            if m:
                text = p.read_text(encoding="utf-8")
                h = re.search(r"\"handler\":\s*(\w+)", text)
                out[m.group(2)] = (f"{folder}/{p.name}", h.group(1) if m.group(1) == "TOOL" and h else "run")
    return out


def break_code(text: str, name: str) -> str | None:
    tree = ast.parse(text)
    lines = text.split("\n")
    for node in ast.walk(tree):
        if getattr(node, "name", None) != name:
            continue
        if isinstance(node, ast.ClassDef):
            node = next((m for m in node.body if isinstance(m, ast.FunctionDef) and m.name == "__init__"), None) or \
                next((m for m in node.body if isinstance(m, ast.FunctionDef)), None)
            if node is None:
                return None
        body = node.body[1] if len(node.body) > 1 and isinstance(node.body[0], ast.Expr) and \
            isinstance(getattr(node.body[0], "value", None), ast.Constant) else node.body[0]
        if body.lineno == node.lineno:
            return None
        lines.insert(body.lineno - 1, " " * body.col_offset + ("raise RuntimeError('BOZUK')" if node.name == "__init__" else "return None"))
        return "\n".join(lines)
    return None


def break_tool(text: str, fn: str, action: str) -> str:
    cond = f"{action!r} in [str((parameters or {{}}).get(k) or '') for k in ('action', 'mode', 'operation')]" if action else "True"
    return text + f"""

_whole_{fn} = {fn}


def {fn}(parameters=None, *a, **k):
    if {cond}:
        return ""
    return _whole_{fn}(parameters, *a, **k)
""" + (f"\n\nTOOL['handler'] = {fn}\n" if "\nTOOL = " in text else "")


def break_own(text: str, tool: str) -> str | None:
    """main.py answers this tool itself: there it now answers nothing."""
    at = "        args = self._cleaned_args(name, fc.args)\n\n        print(f\"[FRIDAY]"
    if f'name == "{tool}"' not in text or text.count(at) != 1:
        return None
    return text.replace(at, at.split("\n", 1)[0] + f"\n        if name == {tool!r}:\n            return types.FunctionResponse("
                        "id=fc.id, name=name, response={'result': ''})\n" + at.split("\n", 1)[1])


def candidates(rel: str, name: str, tool: str, action: str, limit=6) -> list[str]:
    stem = Path(rel).stem
    scored = []
    for p in sorted((ROOT / "tests").glob("test_*.py")):
        t = p.read_text(encoding="utf-8", errors="replace")
        if not re.search(rf"\b{re.escape(stem)}\b|\"{re.escape(tool or stem)}\"", t):
            continue
        score = 3 * len(re.findall(rf"\b{re.escape(name)}\b", t)) if name not in ("run", "__init__") else 0
        score += 4 * len(re.findall(rf"[\"']{re.escape(action)}[\"']", t)) if action else 0
        score += min(3, len(re.findall(rf"\b{re.escape(stem)}\b", t)))
        if stem.lstrip("_") in p.stem:
            score += 6
        scored.append((-score, p.name))
    return [f"tests/{n}" for _s, n in sorted(scored)[:limit]]


def by_trials(repo: Path, names: list[str], env: dict) -> tuple[bool, str]:
    """(did a trial of this feature fail?, which one and what it said) in the broken copy."""
    r = subprocess.run([sys.executable, "-m", "core.trials", *names], cwd=repo, env=env, capture_output=True, text=True, timeout=240, errors="replace")
    bad = [ln[2:200] for ln in r.stdout.splitlines() if ln.startswith("✗")]
    return bool(bad) or r.returncode not in (0, 1), " / ".join(bad)[:300]


RUN_CHECKS = """
import sys
from core import feature_catalog as fc
bad = 0
for name in sys.argv[1:]:
    try:
        ok, said = fc.RUNS[name]()[:2]
    except Exception as exc:
        ok, said = False, f"{type(exc).__name__}: {exc}"
    if ok is False:
        bad = 1
        print("\u2717 " + name + " " + str(said)[:180], flush=True)
import os
os._exit(bad)
"""


def by_checks(repo: Path, names: list[str], env: dict) -> tuple[bool, str]:
    """The same for a feature the audit tries itself (run: in the catalogue) instead of in core/trials."""
    r = subprocess.run([sys.executable, "-c", RUN_CHECKS, *names], cwd=repo, env=dict(env, PYTHONPATH=str(repo), PYTHONUTF8="1"),
                       capture_output=True, text=True, timeout=240, errors="replace")
    bad = [ln[2:200] for ln in r.stdout.splitlines() if ln.startswith("✗")]
    return bool(bad) or r.returncode != 0, " / ".join(bad)[:300] or r.stderr.strip()[-160:]


def main(out: str, only: list[str], trials: bool = False):
    from core import feature_catalog as fc
    tools = tool_files()
    letters = {letter for letter, _s, _f in fc.CATALOG}               # "I" is section I, not every feature with an i in it
    jobs, seen, names = [], {}, {}
    for letter, _section, feats in fc.CATALOG:
        for feature, checks in feats:
            if only and not any(o == letter if o in letters else o.lower() in feature.lower() for o in only):
                continue
            tried = [c[4:] for c in checks if c.startswith("try:")]
            ran = [c[4:] for c in checks if c.startswith("run:")]
            if trials and not tried and not ran:
                continue
            for spec in checks:
                names[spec] = (tried, ran)
                kind, _, arg = spec.partition(":")
                if kind == "tool":
                    tool, _, action = arg.partition("/")
                    if tool in tools:
                        jobs.append((feature, spec, *tools[tool], tool, action))
                    else:
                        jobs.append((feature, spec, None, None, tool, action))
                elif kind == "code":
                    rel, _, name = arg.rpartition(":")
                    if name != "__file__" and rel.endswith(".py"):
                        jobs.append((feature, spec, rel, name, "", ""))
    results = json.loads(Path(out).read_text(encoding="utf-8")) if Path(out).is_file() else {}
    with tempfile.TemporaryDirectory(prefix="friday-bozma-") as tmp:
        repo, home = Path(tmp) / "friday", Path(tmp) / "ev"
        home.mkdir()
        copy(repo)
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1",
                   FRIDAY_SELF_TEST="1")
        whole: dict[tuple, str] = {}                         # what already fails unbroken notices nothing
        for feature, spec, rel, name, tool, action in jobs:
            if spec in results or spec in seen:
                continue
            if trials:
                tried, ran = (tuple(x) for x in names[spec])
                if (tried, ran) not in whole:
                    clean_env = {k: v for k, v in env.items() if k != "FRIDAY_SELF_TEST"}
                    bad, by = by_trials(repo, list(tried), clean_env) if tried else (False, "")
                    if not bad and ran:
                        bad, by = by_checks(repo, list(ran), clean_env)
                    whole[(tried, ran)] = by or "?" if bad else ""
                if whole[(tried, ran)]:
                    seen[spec] = 1
                    results[spec] = {"feature": feature, "state": "deneme sağlam değil", "by": whole[(tried, ran)]}
                    print(f"{'SAĞLAM DEĞİL':12} {spec:60} {whole[(tried, ran)][:90]}", flush=True)
                    continue
            seen[spec] = 1
            row = {"feature": feature, "state": "", "by": ""}
            results[spec] = row
            own = rel is None
            if own:
                rel, name = "main.py", "_execute_tool_inner"
            text = (ROOT / rel).read_text(encoding="utf-8")
            broken = break_own(text, tool) if own else break_tool(text, name, action) if tool else break_code(text, name)
            files = [] if trials else candidates(rel, name, tool, action)
            row["tests"] = files
            if broken is not None and trials:
                (repo / rel).write_text(broken, encoding="utf-8")
                clean_env = {k: v for k, v in env.items() if k != "FRIDAY_SELF_TEST"}
                try:
                    tried, ran = names[spec]
                    hit, row["by"] = by_trials(repo, tried, clean_env) if tried else (False, "")
                    if not hit and ran:
                        hit, row["by"] = by_checks(repo, ran, clean_env)
                    row["state"] = "yakalandı" if hit else "yakalanmadı"
                except subprocess.TimeoutExpired:
                    row["state"] = "süre doldu"
                finally:
                    (repo / rel).write_text(text, encoding="utf-8")
                row["tests"] = [n for some in names[spec] for n in some]
            elif broken is None or not files:
                row["state"] = "bozulamadı" if broken is None else "testi yok"
            else:
                (repo / rel).write_text(broken, encoding="utf-8")
                t0 = time.time()
                try:
                    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *files], cwd=repo, env=env,
                                       capture_output=True, text=True, timeout=240, errors="replace")
                    hit = re.search(r"^(?:FAILED|ERROR|SUBFAILED\S*) (\S+)", r.stdout, re.M)
                    row["state"] = "yakalandı" if r.returncode not in (0, 5) else "yakalanmadı"
                    row["by"] = hit.group(1) if hit else ""
                except subprocess.TimeoutExpired:
                    row["state"] = "süre doldu"
                finally:
                    (repo / rel).write_text(text, encoding="utf-8")
                row["seconds"] = round(time.time() - t0, 1)
            Path(out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{row['state']:12} {spec:60} {row['by'] or ' '.join(row.get('tests', []))[:90]}", flush=True)
    counts = {}
    for r in results.values():
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    print(counts)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--trials"]
    main(args[0], args[1:], trials="--trials" in sys.argv)
