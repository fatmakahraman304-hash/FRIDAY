"""What a project's .claude folder says, in the form Claude Code uses: permission rules, hooks, its own agents, and memory files.

    .claude/settings.json, settings.local.json    {"permissions": {"allow", "ask", "deny"}, "hooks": {...}}
    .claude/agents/*.md                           a specialist: name, description, tools between --- lines, then what it is told
    CLAUDE.md, CLAUDE.local.md, .claude/CLAUDE.md with @other/file.md lines

The owner's own rules and hooks stand in `room` (kurallar in ayarlar.json, kancalar.json, ajanlar/*.md). A project may always forbid. What it
wants to run or to allow by itself counts only after the owner has read and trusted exactly that text: a cloned folder must not give itself
rights. No Qt.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from core.swallowed import note as _swallowed

EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")
CLAUDE = {"read_file": "Read", "write_file": "Write", "edit_file": "Edit", "run": "Bash", "search": "Grep", "list_files": "Glob", "fetch_url": "WebFetch", "web_search": "WebSearch", "ask_agents": "Task",
          "plan": "TodoWrite", "delete_file": "Edit", "move_file": "Edit", "save_attachment": "Write", "make_image": "Write", "export_page": "Write", "start_app": "Bash", "shell": "Bash", "console": "Bash", "arena_design": "WebFetch", "look_at_screen": "Computer", "use_computer": "Computer"}
_RULE = re.compile(r"^([A-Za-z_][\w*-]*)(?:\((.*)\))?$", re.S)


def _json(path: Path) -> dict:
    try:
        got = json.loads(path.read_text(encoding="utf-8-sig"))
        return got if isinstance(got, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        _swallowed(exc)
        return {}


def _glob(pattern: str):
    """gitignore's stars: * stays inside a folder, ** crosses them."""
    pattern = pattern.strip().replace("\\", "/")
    pattern = pattern[2:] if pattern.startswith("./") else pattern.lstrip("/")
    if pattern.endswith("/"):
        pattern += "**"
    out = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(p, re.escape(p)) for p in re.findall(r"\*\*/|\*\*|\*|\?|[^*?]+", pattern))
    return re.compile(("" if "/" in pattern else "(?:.*/)?") + out + r"(?:/.*)?$", re.I if os.name == "nt" else 0)


def problem(rule: str) -> str:
    """Why this is not a rule, or ''."""
    m = _RULE.match(rule.strip())
    if not m:
        return "Kural Bash(npm test:*), Edit(src/**) ya da Read(gizli/**) gibi yazılır."
    if m[1] not in {*CLAUDE.values(), "NotebookEdit"} and not m[1].startswith("mcp__"):
        return f"{m[1]} diye bir araç yok. Olanlar: " + ", ".join(sorted(set(CLAUDE.values()))) + ", mcp__sunucu__araç."
    return ""


def _fits(rule: str, tool: str, target: str, whole: bool) -> bool:
    """Does the rule speak of this step? `whole`: a command of several parts fits only when every part does (for allowing)."""
    m = _RULE.match(rule.strip())
    if not m:
        return False
    name, inside = m[1], m[2]
    if name.startswith("mcp__"):
        return re.fullmatch(re.escape(name).replace(r"\*", ".*") + ("" if "*" in name or name.count("__") > 1 else "(?:__.*)?"), tool) is not None
    if name != tool and not (name == "Edit" and tool == "Write") and not (name == "Read" and tool in ("Grep", "Glob") and not whole):
        return False
    if inside is None or inside.strip() in ("", "*"):
        return True
    if tool == "Bash":
        parts = [" ".join(p.split()) for p in re.split(r"&&|\|\||[;|&\n]", target) if p.strip()]
        want = " ".join(inside.split())
        prefix = want[:-2].rstrip() if want.endswith(":*") else None
        shape = None if prefix is not None else re.compile(re.escape(want).replace(r"\*", ".*"), re.S)
        hits = [(p == prefix or p.startswith(prefix + " ")) if prefix is not None else bool(shape.fullmatch(p)) for p in parts]
        return bool(hits) and (all(hits) if whole else any(hits))
    if tool == "WebFetch":
        from urllib.parse import urlsplit
        host, want = (urlsplit(target).hostname or "").lower(), inside.strip().removeprefix("domain:").lower()
        return host == want or want.startswith("*.") and host.endswith(want[1:])
    rel = target.replace("\\", "/")
    return bool(_glob(inside).match(rel[2:] if rel.startswith("./") else rel))


class Project:
    def __init__(self, folder: Path, room: Path, mine: dict | None = None):
        """mine: the owner's own {"allow": [...], "ask": [...], "deny": [...]}"""
        self.folder, self.room = Path(folder).resolve(), Path(room)
        both = [_json(self.folder / ".claude" / n) for n in ("settings.json", "settings.local.json")]
        self.rules: dict[str, list[str]] = {}
        self.theirs: dict[str, list[str]] = {}
        for k in ("deny", "ask", "allow"):
            self.theirs[k] = [r for d in both for r in _strings((d.get("permissions") or {}).get(k) if isinstance(d.get("permissions"), dict) else None)]
        self.their_hooks = [h for d in both for h in _hooks(d.get("hooks"))]
        self.my_hooks = _hooks(_json(self.room / "kancalar.json").get("hooks"))
        self.wants = bool(self.their_hooks or self.theirs["allow"])
        self.trusted = self.wants and _json(self.room / "guven.json").get(str(self.folder)) == self._mark()
        for k in ("deny", "ask", "allow"):
            self.rules[k] = [*((mine or {}).get(k) or []), *(self.theirs[k] if k != "allow" or self.trusted else [])]

    def _mark(self) -> str:
        return hashlib.sha256(json.dumps([self.their_hooks, self.theirs["allow"]], sort_keys=True).encode()).hexdigest()

    def trust(self, on: bool) -> None:
        """The owner has read what this project wants to run and allow. A changed file is asked about again."""
        from core import statefile
        got = _json(self.room / "guven.json")
        got.pop(str(self.folder), None)
        if on:
            got[str(self.folder)] = self._mark()
        self.room.mkdir(parents=True, exist_ok=True)
        statefile.write(self.room / "guven.json", got)
        self.trusted = on and self.wants

    def verdict(self, tool: str, target: str) -> str:
        """"deny" | "ask" | "allow" | "" for a step named as Claude Code names it."""
        for k in ("deny", "ask", "allow"):
            if any(_fits(r, tool, target, k == "allow") for r in self.rules[k]):
                return k
        return ""

    # ── hooks ─────────────────────────────────────────────────────────────
    def hooks(self, event: str, tool: str = "") -> list[dict]:
        out = []
        for h in self.my_hooks + (self.their_hooks if self.trusted else []):
            if h["event"] == event and (not h["matcher"] or h["matcher"] == "*" or not tool or _matches(h["matcher"], tool)):
                out.append(h)
        return out

    def fire(self, event: str, data: dict, tool: str = "", check=lambda: None) -> tuple[str, str]:
        """Run the hooks of an event. (why the step is stopped or '', words for the model or '')"""
        words = []
        for h in self.hooks(event, tool):
            check()
            code, out, err = _run(h, {"hook_event_name": event, "cwd": str(self.folder), **data}, self.folder)
            try:
                said = json.loads(out) if out.lstrip().startswith("{") else {}
            except ValueError:
                said = {}
            said = said if isinstance(said, dict) else {}
            more = said.get("hookSpecificOutput") if isinstance(said.get("hookSpecificOutput"), dict) else {}
            if code == 2 or said.get("decision") == "block" or more.get("permissionDecision") == "deny":
                return str(said.get("reason") or more.get("permissionDecisionReason") or err.strip() or out.strip() or "bir kanca durdurdu")[:4000], "\n".join(words)
            if code:
                words.append(f"[Kanca hata verdi ({h['command'][:80]}): {(err or out).strip()[-600:]}]")
            elif more.get("additionalContext"):
                words.append(str(more["additionalContext"])[:8000])
            elif not said and out.strip() and event in ("SessionStart", "UserPromptSubmit"):
                words.append(out.strip()[:8000])
        return "", "\n".join(words)

    # ── agents ────────────────────────────────────────────────────────────
    def agents(self) -> dict[str, dict]:
        """{name: {about, writes, duty, where, path}}: the owner's, then the project's of the same name in front."""
        from code_chat.extras import _front, _name
        out = {}
        for where, root in (("senin", self.room / "ajanlar"), ("proje", self.folder / ".claude" / "agents")):
            for f in sorted(root.glob("*.md")):
                try:
                    if where == "proje" and self.folder not in f.resolve().parents:
                        continue
                    head, body = _front(f.read_text(encoding="utf-8", errors="replace")[:60_000])
                except OSError as exc:
                    _swallowed(exc)
                    continue
                if body.strip():
                    tools = head.get("tools", "")
                    out[_name(head.get("name") or f.stem)] = {"about": head.get("description", "")[:300], "writes": not tools or bool(re.search(r"\b(Write|Edit)\b", tools)), "duty": body.strip()[:12_000], "where": where, "path": f}
        return out

    # ── memory files ──────────────────────────────────────────────────────
    def notes(self, already: str = "") -> str:
        """CLAUDE.local.md, .claude/CLAUDE.md, and what the memory files bring in with @file. `already`: what the reader has."""
        from core.code_checks import Protection
        guard, out, seen = Protection(self.folder), [], set()

        def add(p: Path, depth: int, brought: bool) -> None:
            p = p.resolve()
            if p in seen or depth > 4 or self.folder not in p.parents or not p.is_file():
                return
            seen.add(p)
            rel = p.relative_to(self.folder).as_posix()
            if guard.reason(rel) and rel != "CLAUDE.local.md":
                return
            text = p.read_text(encoding="utf-8", errors="replace")[:40_000]
            if brought or text.strip()[:200] not in already:
                out.append(f"### {rel}\n{text.strip()}")
            for m in re.finditer(r"(?m)(?:^|\s)@([\w./~-]+\.\w+)", re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.S)):
                add(p.parent / m[1], depth + 1, True)
        others = sorted(p.relative_to(self.folder).as_posix() for p in (self.folder / ".cursor" / "rules").glob("*.md*"))[:20]      # what was written for another agent counts here too
        for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "GEMINI.md", ".windsurfrules", ".clinerules", *others):
            try:
                add(self.folder / name, 0, False)
            except OSError as exc:
                _swallowed(exc)
        return "\n\n".join(out)[:30_000]


def _strings(rows) -> list[str]:
    return [r.strip() for r in rows if isinstance(r, str) and _RULE.match(r.strip())] if isinstance(rows, list) else []


def _hooks(said) -> list[dict]:
    """The nested form of Claude Code's settings, flat: [{event, matcher, command, timeout}]"""
    out = []
    for event, groups in (said.items() if isinstance(said, dict) else ()):
        for g in groups if isinstance(groups, list) and event in EVENTS else []:
            for h in (g.get("hooks") or []) if isinstance(g, dict) and isinstance(g.get("hooks"), list) else []:
                if isinstance(h, dict) and h.get("type", "command") == "command" and str(h.get("command") or "").strip():
                    wait = h.get("timeout")
                    out.append({"event": event, "matcher": str(g.get("matcher") or ""), "command": str(h["command"]), "timeout": min(600, max(1, wait)) if isinstance(wait, (int, float)) else 60})
    return out


def _matches(matcher: str, tool: str) -> bool:
    try:
        return re.fullmatch(matcher, tool) is not None
    except re.error:
        return matcher == tool


def _run(hook: dict, data: dict, folder: Path) -> tuple[int, str, str]:
    from core.agent_process import _kill_tree
    from core.friday_agent import Workspace
    more = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    try:
        p = subprocess.Popen(hook["command"], shell=True, cwd=folder, env={**Workspace.child_env(), "CLAUDE_PROJECT_DIR": str(folder)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,       # noqa: S602 - the owner's own command
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **more)
    except OSError as exc:
        return 1, "", str(exc)
    try:
        out, err = p.communicate(json.dumps(data, ensure_ascii=False, default=str), timeout=hook["timeout"])
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        return 1, "", f"{hook['timeout']} saniyede bitmedi"
    return p.returncode, out[-60_000:], err[-20_000:]


SAMPLE = """{
  "hooks": {
    "PostToolUse": [
      {"matcher": "Write|Edit", "hooks": [{"type": "command", "command": "python -m ruff check .", "timeout": 60}]}
    ]
  }
}
"""
