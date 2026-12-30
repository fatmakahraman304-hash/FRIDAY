"""Does the audit really look at everything? Measured, not claimed.

While the trials run (core/trials) every tool call and every one of FRIDAY's own functions that starts is written down.
This module lays that beside what exists: each tool with each thing it can be asked, and each code file. What nobody
tried is named, so the audit cannot say "everything works" about something it never touched. A new tool, action or file
that no trial reaches fails tests/test_audit_cover.py until it gets one, or a reason below.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = ("actions", "code_chat", "core", "gui", "memory", "plugins", "security")
_ACTION_KEYS = ("action", "operation", "mode", "view")

# main.py answers these itself, not through the tool registry the trials watch: {tool: the trial that uses it}
IN_SESSION = {"save_memory": "live_session", "recall_memory": "live_session", "screen_process": "live_session", "close_camera": "live_session",
              "system_status": "live_session", "undo": "live_session", "manage_monitor": "topics"}

# {tool or "tool action" or file: why no trial can reach it}: said in the audit as it is
_BLENDER = "Blender'ın kendi içinde çalışır; Blender kuruluysa Blender denemeleri kullanır"
_AUDIT = "denetimin kendi parçası; denetim çalışırken çalışır"
NOT_HERE: dict[str, str] = {
    "core/audit_cover.py": _AUDIT, "core/everything.py": _AUDIT, "core/audit_apart.py": _AUDIT, "core/feature_checks.py": _AUDIT, "core/function_tests_real.py": _AUDIT,
    "core/function_tests_session.py": _AUDIT, "core/self_tests.py": _AUDIT, "core/testing.py": _AUDIT,
    "core/sandbox/windows.py": "yalnız Windows'ta ayrı süreçte çalışır",
    **({"core/sandbox/posix.py": "yalnız Linux ve macOS'ta çalışır"} if sys.platform == "win32" else {}), "core/sandbox/worker.py": "yalıtılmış ayrı süreçte çalışır",
    "gui/globe_page.py": "küreyi FRIDAY'in yanında, ayrı süreçte çizer",
    "gui/holo_page.py": "Holo Masa'nın 3D sayfasını FRIDAY'in yanında, ayrı süreçte çizer; tools/verify_holo_stage.py onu gerçek pencerede dener",
    "gui/draw_page.py": "çekirdeği ve yüzü FRIDAY'in yanında, ayrı süreçte çizer; 'drawn_apart' denemesi onu çalıştırır",
    "gui/line_page.py": "telefon hattının laptoptaki ucu, ayrı süreçte çalışır; phone_line denemesi onu açar",
    "core/phone_screen.py": "telefon hattının ayrı sürecinde ekranı çeker; phone_line denemesi oradan görüntü alır",
    "plugins/_blender_arch.py": _BLENDER, "plugins/_blender_kit.py": _BLENDER, "plugins/_blender_live_addon.py": _BLENDER,
    "plugins/_blender_campus.py": _BLENDER, "plugins/_blender_modern.py": _BLENDER, "plugins/_blender_scene.py": _BLENDER, "plugins/_blender_world.py": _BLENDER,
    "code_chat/__main__.py": "Kod Ajanı'nı FRIDAY olmadan tek başına açan başlangıç dosyası",
    "plugins/_template.py": "çalışan bir parça değil, yeni eklenti için örnek",
}


def _words(text: str) -> list[str]:
    """The choices in a description: "on | off (now) | status — more words" → on, off, status. [] when it lists none."""
    text = re.sub(r"\([^()]*\)", "", str(text or ""))
    if text.count("|") < 1:
        return []
    out = []
    for i, part in enumerate(text.split("|")):
        # a choice stands alone between bars; the first may follow "Action:", the last may be followed by an explanation
        part = part.split(":")[-1] if i == 0 else part
        m = re.match(r"\s*['\"`]?([a-z][a-z0-9_]*)['\"`]?\s*(?:$|[.,;:=—–\n-]|\s)", part)
        if m and m[1] not in out:
            out.append(m[1])
    return out


def choices(declaration: str) -> list[str]:
    """What one tool can be asked to do, from its own declaration."""
    try:
        props = ((json.loads(declaration).get("parameters") or {}).get("properties")) or {}
    except (ValueError, AttributeError):
        return []
    for key in _ACTION_KEYS:
        if key in props:
            return [str(v).lower() for v in props[key].get("enum") or _words(props[key].get("description"))]
    return []


def tools() -> dict[str, list[str]]:
    """FRIDAY's own tools. What the user taught her is theirs: no trial of hers can know what it should do."""
    from core import feature_catalog as fc
    theirs = fc.learned()
    return {name: choices(text) for name, text in fc.declarations().items() if name not in theirs}


@lru_cache(maxsize=1)
def functions() -> dict[str, frozenset]:
    """{file: its functions} for FRIDAY's own code (the trials themselves are not counted)."""
    out = {}
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if "__pycache__" in rel or rel.startswith(("core/trials/", "memory/workspace/")):          # the user's own projects
                continue
            names: set[str] = set()

            def walk(node, prefix="", into=names):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        into.add(prefix + child.name)
                        walk(child, prefix + child.name + ".<locals>.", into)
                    elif isinstance(child, ast.ClassDef):
                        walk(child, prefix + child.name + ".", into)
                    else:
                        walk(child, prefix, into)
            try:
                walk(ast.parse(path.read_text(encoding="utf-8")))
            except (SyntaxError, UnicodeDecodeError) as exc:
                print(f"[Denetim] {rel} okunamadı: {type(exc).__name__}")
            if names:
                out[rel] = frozenset(names)
    return out


# ── the trial process's side ─────────────────────────────────────────────────
def watch_code(root: Path, ran: dict, number: int | None = None) -> bool:
    """Write down each function of ours the first time it starts: {file: {names}}. Costs next to nothing, because
    Python stops reporting a function after its first start. False where this Python cannot do it (before 3.12)."""
    mon = getattr(sys, "monitoring", None)
    if mon is None:
        return False
    base, tool = str(root.resolve()), mon.PROFILER_ID if number is None else number

    def started(code, _offset):
        name = code.co_filename
        if name.startswith(base):
            ran.setdefault(name[len(base) + 1:].replace("\\", "/"), set()).add(code.co_qualname)
        return mon.DISABLE
    try:
        mon.use_tool_id(tool, "friday-denetim")
        mon.register_callback(tool, mon.events.PY_START, started)
        mon.set_events(tool, mon.events.PY_START)
    except ValueError:                                        # another profiler is at work
        return False
    return True


# ── the audit's side ─────────────────────────────────────────────────────────
def measure(row: dict) -> dict:
    """What the trials reached: {"tools", "tools_all", "missing", "files", "files_all", "idle", "functions", "functions_all"}."""
    used: dict[str, set] = {}
    for tool, action in row.get("calls") or []:
        used.setdefault(tool, set()).add(action)
    missing, hit, total = [], 0, 0
    for tool, acts in tools().items():
        if tool in NOT_HERE:
            continue
        if not acts or tool in IN_SESSION:
            total += 1
            if tool in used or tool in IN_SESSION:
                hit += 1
            else:
                missing.append(tool)
            continue
        for act in acts:
            if f"{tool} {act}" in NOT_HERE:
                continue
            total += 1
            if act in used.get(tool, ()):
                hit += 1
            else:
                missing.append(f"{tool} {act}")
    ran, have = row.get("code") or {}, functions()
    files = {f: names & set(ran.get(f, ())) for f, names in have.items()}
    return {"tools": hit, "tools_all": total, "missing": missing, "measured": bool(ran), "files": sum(1 for n in files.values() if n), "files_all": len(have),
            "idle": [f for f, n in files.items() if not n and f not in NOT_HERE], "functions": sum(map(len, files.values())), "functions_all": sum(map(len, have.values()))}


def verdict(row: dict) -> tuple[bool | None, str]:
    """(ok, text) for the audit. Something new that no trial reaches is a finding, not a pass."""
    if not row or not row.get("calls"):
        return None, "kapsam ölçülemedi: denemeler çalışmadı"
    m = measure(row)
    text = f"{m['tools']}/{m['tools_all']} araç işlemi denendi"
    if m["measured"]:
        text += f"; {m['files']}/{m['files_all']} kod dosyası ve {m['functions']}/{m['functions_all']} işlev denemelerde gerçekten çalıştı"
    left = m["missing"] + (m["idle"] if m["measured"] else [])
    if left:
        text += f" · denenmeyen: {', '.join(left[:12])}" + (f" ve {len(left) - 12} tane daha" if len(left) > 12 else "")
    if NOT_HERE:
        text += f" · burada denenemeyen {len(NOT_HERE)} parça: " + ", ".join(sorted(NOT_HERE)[:8])
    return not left, text


# ── FRIDAY's own process ─────────────────────────────────────────────────────
_LIVE = 4                                                    # its number among Python's watchers
_live: dict[str, set] = {}


def begin_live() -> None:
    """The audit's real work (the sound turned, the screen read, a page opened) runs in FRIDAY herself: what starts while it does counts too."""
    _live.clear()
    if watch_code(ROOT, _live, _LIVE):
        sys.monitoring.restart_events()                      # else what ran before the audit would stay unreported


def end_live() -> None:
    mon = getattr(sys, "monitoring", None)
    if mon is not None and mon.get_tool(_LIVE):
        mon.set_events(_LIVE, 0)
        mon.free_tool_id(_LIVE)


def live() -> dict[str, set]:
    return {f: set(names) for f, names in dict(_live).items()}


# ── the self-tests' side ─────────────────────────────────────────────────────
REACHED = "FRIDAY_REACHED"                                    # a folder: each process of tests leaves there what it ran


def watch_tests() -> None:
    """Called when the tests are loaded (tests/__init__.py): in a run that asks for it, each process leaves what it started."""
    import atexit
    import os
    room, ran = os.environ.get(REACHED), {}
    if not room or not watch_code(ROOT, ran, 5):              # another number than the trials' watcher, which the tests try too
        return

    def leave():
        Path(room, f"{os.getpid()}.json").write_text(json.dumps({k: sorted(v) for k, v in dict(ran).items()}), encoding="utf-8")
    atexit.register(leave)


def gathered(room: Path) -> dict[str, list[str]]:
    """What all the processes of tests ran."""
    out: dict[str, set] = {}
    for path in Path(room).glob("*.json"):
        try:
            for file, names in json.loads(path.read_text(encoding="utf-8")).items():
                out.setdefault(file, set()).update(names)
        except (OSError, ValueError) as exc:                  # a process that was stopped while writing
            print(f"[Denetim] {path.name} okunamadı: {type(exc).__name__}")
    return {k: sorted(v) for k, v in sorted(out.items())}

