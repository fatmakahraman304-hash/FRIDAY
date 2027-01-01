"""Every feature really tried, where trying it can do no harm.

A row of the feature catalog that says `try:<name>` is backed by a trial here: a small function that uses the feature
the way the user does and looks at what came out. All of them run once, together, in another process, inside a
throw-away copy of FRIDAY with an empty home folder:

  * the user's settings, memory, lists and files are not there, so nothing of theirs is read or changed;
  * the internet is closed (only this computer's own fake servers answer), so nothing can be sent, bought or posted;
  * mouse, keyboard, messages and power are stand-ins that only write down what they were asked to do.

What a trial cannot show is said by its label: "sahte servisle denendi" is not "WhatsApp'ta denendi".

    python -m core.trials                    run them all here and print the table (developer)
    core.trials.outcomes()                   {name: {"ok", "detail", "fake", "seconds"}} (the audit; cached)
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MODULES = ("assistant", "voice", "computer", "web", "office", "home", "home_net", "studio", "system", "deep", "desk", "safeguards", "every", "every_more", "phone", "inner", "rest", "hidden", "papers", "sky", "more", "last_round", "programs", "upkeep", "press", "orders", "hands_on", "filled")
KEEP_S = 1800.0
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
# only the program itself: never the user's settings, memory, tasks or logs
CODE = ("actions", "agents", "browser_bridge", "code_chat", "core", "gui", "plugins", "security", "tools",
        "video_engine", "web", "config", "memory", "android-receiver")
_SKIP = shutil.ignore_patterns("__pycache__", "node_modules", "*.json.bak", "*.log", "*.db", "*.db-*", "*.tmp", "voices", "*.onnx",
                               "build", "dist", "models")
RUN = "run-"                                                 # a catalog check that needs a process of its own (feature_catalog.ISOLATED);
                                                             # the name also names a folder, so no ":" (Windows)
_TRIALS: dict = {}
_lock = threading.Lock()
_cache: tuple[float, dict] = (0.0, {})


def trial(name: str, fake: str = ""):
    """Register a trial. `fake` says what stood in for the real thing ("" = the real thing itself was tried)."""
    def keep(fn):
        if name in _TRIALS:
            raise ValueError(f"iki deneme aynı adda: {name}")
        _TRIALS[name] = (fn, fake)
        return fn
    return keep


def load() -> dict:
    for m in MODULES:
        importlib.import_module(f"core.trials.{m}")
    return _TRIALS


def _apart() -> dict:
    from core import feature_catalog as fc
    return {RUN + name: ((lambda _tmp, fn=fc.RUNS[name]: fn()), "") for name in fc.ISOLATED}


# ── the audit's side ─────────────────────────────────────────────────────────
def _copy(dest: Path):
    for name in CODE:
        src = ROOT / name
        if not src.is_dir():
            continue
        if name in ("config", "memory"):                      # code only: their data is the user's
            (dest / name).mkdir(parents=True)
            for p in src.glob("*.py"):
                shutil.copy2(p, dest / name / p.name)
        else:
            shutil.copytree(src, dest / name, ignore=_SKIP)
    for p in ROOT.iterdir():
        if p.is_file() and p.suffix in (".py", ".txt", ".lock", ".json", ".md") and "key" not in p.name.lower():
            shutil.copy2(p, dest / p.name)


def run(names=(), timeout: float = 1800.0) -> dict:
    """The trials in their own process and copy. Never raises: a run that dies says so for every trial it did not reach."""
    from core import audit_mode
    from core.redact import clean, clean_env
    from core.self_tests import console_python
    work = Path(tempfile.mkdtemp(prefix="friday-deneme-"))
    out = work / "sonuc.jsonl"
    try:
        repo, home, temp = work / "friday", work / "ev", work / "gecici"
        repo.mkdir()
        temp.mkdir()
        for sub in ("AppData/Roaming", "AppData/Local", ".config", "Desktop", "Documents", "Downloads"):
            (home / sub).mkdir(parents=True)
        _copy(repo)
        env = clean_env(dict(os.environ))
        env.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "AppData/Roaming"), LOCALAPPDATA=str(home / "AppData/Local"),
                   XDG_CONFIG_HOME=str(home / ".config"), TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp), QT_QPA_PLATFORM="offscreen",
                   PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="0", FRIDAY_TRIAL="1", FRIDAY_SELF_TEST="1")
        # PYTHONUTF8 off, as FRIDAY itself runs: with it on, a file read in the computer's own letters (Turkish Windows: cp1254) looks fine here only
        for key in ("PYTHONPATH", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            env.pop(key, None)
        if os.name == "nt":                                  # an unseen window has no letters of its own there, and nothing drawn in it can be measured
            env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
        try:                                                 # the user's own choice of Blender lives in their settings
            from plugins import blender_studio
            env["FRIDAY_BLENDER_EXE"] = str(blender_studio.executable())
        except Exception as exc:
            print(f"[Deneme] Blender bulunamadı: {type(exc).__name__}")
        tail, code = "", None
        try:
            r = audit_mode.child([console_python(), "-m", "core.trials", str(out), *names], cwd=repo, env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **_HIDE)
            tail, code = "\n".join((r.stderr or r.stdout or "").strip().splitlines()[-3:]), r.returncode
        except subprocess.TimeoutExpired:
            tail = f"{timeout:.0f} saniyede bitmedi"
        except audit_mode.Stopped:
            tail = "durduruldu"
        got = {}
        if out.is_file():
            for line in out.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                got[row.pop("name")] = row
        got["*"] = {"ok": code == 0, "detail": clean(tail)[:400]}
        return got
    except Exception as exc:
        return {"*": {"ok": False, "detail": f"{type(exc).__name__}: {str(exc)[:200]}"}}
    finally:
        shutil.rmtree(work, ignore_errors=True)


_LONG = ("every_button", "phone_buttons", "code_buttons", "phone_tools", "every_page", "phone_kinds", "everything_shown", "architect_tool", "architect_rest", "arch_rules", "second_voice")


def run_side_by_side(parts: int | None = None) -> dict:
    """All trials, shared out over a few processes (each its own copy): the audit's other rows wait for them, and on the
    owner's laptop one after another takes minutes. The long ones are dealt out first so no process gets them all."""
    from concurrent.futures import ThreadPoolExecutor
    parts = max(1, min(2, (os.cpu_count() or 2) // 4)) if parts is None else parts
    if parts == 1:
        return run()
    names = [*load(), *_apart()]
    names.sort(key=lambda n: _LONG.index(n) if n in _LONG else len(_LONG))
    with ThreadPoolExecutor(parts) as pool:
        got = list(pool.map(run, [names[i::parts] for i in range(parts)]))
    return _joined(got)


def _joined(results: list[dict]) -> dict:
    """The rows of several runs as one: all must have ended well, and what they reached is added up."""
    out: dict = {}
    for got in results:
        out.update({n: r for n, r in got.items() if n not in ("*", COVER)})
    ends = [got.get("*", {}) for got in results]
    out["*"] = {"ok": all(e.get("ok") for e in ends), "detail": " · ".join(e.get("detail", "") for e in ends if not e.get("ok"))[:400]}
    covers = [got[COVER] for got in results if COVER in got]
    if covers:
        calls = sorted({tuple(c) for row in covers for c in row.get("calls", [])})
        code: dict = {}
        for row in covers:
            for file, names in (row.get("code") or {}).items():
                code.setdefault(file, set()).update(names)
        web: dict = {}
        for row in covers:
            for file, names in (row.get("web") or {}).items():
                known = web.setdefault(file, {})
                for name, did in names.items():
                    known[name] = known.get(name, False) or did
        out[COVER] = {"ok": True, "detail": f"{len(calls)} araç işlemi", "calls": calls, "code": {f: sorted(n) for f, n in sorted(code.items())}, "web": web}
    return out


def outcomes(refresh: bool = False, parts: int | None = None) -> dict:
    global _cache
    with _lock:
        at, got = _cache
        if refresh or not got or time.monotonic() - at > KEEP_S:
            got = run_side_by_side(parts)
            _cache = (time.monotonic(), got)
        return got


def outcome(name: str) -> tuple[bool | None, str]:
    """(ok, what to say) for one trial. Inside a trial or a test run nothing starts another copy."""
    if os.environ.get("FRIDAY_TRIAL") or os.environ.get("FRIDAY_SELF_TEST"):
        fn, fake = load()[name]
        return True, "deneme tanımlı (bu ortamda çalıştırılmadı)"
    got = outcomes()
    row = got.get(name)
    if row is None:
        return False, "deneme çalışmadı: " + (got.get("*", {}).get("detail") or "sonuç yok")
    label = row["detail"] + (f" [{row['fake']} ile]" if row.get("fake") and row["ok"] else "")
    return row["ok"], label


# ── the child's side ─────────────────────────────────────────────────────────
class Closed(OSError):
    pass


def _guard():
    """No way out of this computer, and no real mouse, keyboard, browser or power command."""
    import socket
    real, real_ex, lookup = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def inside(address):
        host = address[0] if isinstance(address, tuple) else ""
        return not isinstance(address, tuple) or str(host) in ("127.0.0.1", "::1", "localhost", "0.0.0.0")

    def connect(self, address):
        if not inside(address):
            raise Closed(f"denemede internet kapalı: {address[0]}")
        return real(self, address)

    def connect_ex(self, address):
        return real_ex(self, address) if inside(address) else 111

    def getaddrinfo(host, *a, **k):
        name = host.decode() if isinstance(host, bytes) else host
        if name not in (None, "", "localhost", "127.0.0.1", "::1", "0.0.0.0") and name != socket.gethostname():
            raise socket.gaierror(-2, "denemede internet kapalı")
        return lookup(host, *a, **k)
    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo
    import webbrowser
    webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = lambda *_a, **_k: True
    from core import open_page
    open_page.subprocess = types.SimpleNamespace(DEVNULL=-3, Popen=lambda *_a, **_k: None)          # no program is really started
    if hasattr(os, "startfile"):
        os.startfile = lambda *_a, **_k: None


WEB_RAN: dict[str, dict[str, bool]] = {}                      # {web/x.js: {function: did it run}}, from the phone page's trials (core/trials/phone.py)
COVER = "*denenen"                                            # the row that says which tools, with which action, were used


def _watch_tools(seen: set):
    """Write down every tool call the trials make, so that what nobody tries can be named (core/audit_cover.py)."""
    from core.action_loader import ActionRegistry
    from core.plugin_loader import PluginRegistry
    for kind in (ActionRegistry, PluginRegistry):
        real = kind.run

        def run(self, name, parameters, *a, _real=real, **k):
            p = parameters if isinstance(parameters, dict) else {}
            seen.add((str(name), str(p.get("action") or p.get("operation") or p.get("mode") or p.get("view") or "").strip().lower()))
            return _real(self, name, parameters, *a, **k)
        kind.run = run


def main(argv) -> int:
    out = Path(argv[0]) if argv and argv[0].endswith(".jsonl") else None
    names = [a for a in argv if not a.endswith(".jsonl")]
    if not os.environ.get("FRIDAY_TRIAL"):                    # a developer's run: same copy, same guard
        got = run(names)
        for name, row in sorted(got.items()):
            print(f"{'✓' if row['ok'] else '·' if row['ok'] is None else '✗'} {name:28} {row.get('seconds', '')!s:6} {row['detail']}")
        bad = [n for n, r in got.items() if r["ok"] is False]
        print(f"\n{len(got) - 1} deneme, {len(bad)} başarısız")
        return 1 if bad else 0
    _guard()
    used: set = set()
    ran: dict = {}
    from core import audit_cover
    audit_cover.watch_code(ROOT, ran)
    _watch_tools(used)
    from core.trials._kit import registry
    registry()                                               # first: the trials then meet the very modules the tools run in
    todo = {n: v for n, v in {**load(), **_apart()}.items() if not names or n in names}
    with open(out, "a", encoding="utf-8") if out else sys.stdout as f:
        for name, (fn, fake) in todo.items():
            t0 = time.monotonic()
            tmp = Path(tempfile.mkdtemp(prefix=name[:20] + "-"))
            try:
                ok, detail = fn(tmp)
            except Exception as exc:
                import traceback
                last = traceback.extract_tb(exc.__traceback__)[-1]
                ok, detail = False, f"{type(exc).__name__}: {str(exc)[:200]} ({Path(last.filename).name}:{last.lineno})"
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            f.write(json.dumps({"name": name, "ok": None if ok is None else bool(ok), "detail": str(detail)[:400], "fake": fake,
                                "seconds": round(time.monotonic() - t0, 2)}, ensure_ascii=False) + "\n")
            f.flush()
        f.write(json.dumps({"name": COVER, "ok": True, "detail": f"{len(used)} araç işlemi", "calls": sorted(used),
                            "code": {k: sorted(v) for k, v in sorted(dict(ran).items())}, "web": WEB_RAN}, ensure_ascii=False) + "\n")
    return 0                                                 # what failed is in the rows; the exit code says the run finished


def need(condition, text: str):
    """A trial's own check: what should have been seen."""
    if not condition:
        raise AssertionError(text)
