"""The owner's GitHub, through GitHub's own program (gh). The login stays with gh: no key passes through here or to a model."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

INSTALL = "winget install --id GitHub.cli"
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


class GitHubError(RuntimeError):
    pass


def program() -> str:
    """Where gh is, or ''. A window opened before gh was installed does not have it on its PATH yet."""
    found = shutil.which("gh")
    if found or sys.platform != "win32":
        return found or ""
    for variable, folder in (("ProgramW6432", "GitHub CLI"), ("ProgramFiles", "GitHub CLI"), ("LOCALAPPDATA", "Microsoft/WinGet/Links"), ("ProgramFiles", "WinGet/Links")):
        root = os.environ.get(variable)
        if root and (Path(root) / folder / "gh.exe").is_file():
            return str(Path(root) / folder / "gh.exe")
    return ""


def _run(args: list[str], timeout: float = 40, cwd=None) -> str:
    try:
        r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd,
                           env=dict(os.environ, GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0", NO_COLOR="1"), **_HIDE)
    except subprocess.TimeoutExpired:
        raise GitHubError("GitHub zamanında cevap vermedi.") from None
    except OSError as exc:
        raise GitHubError(f"{Path(args[0]).stem} çalıştırılamadı: {exc}") from None
    if r.returncode:
        raise GitHubError(((r.stderr or r.stdout).strip().splitlines() or ["bilinmeyen hata"])[-1][:300])
    return r.stdout.strip()


def _gh(*args, **kw) -> str:
    exe = program()
    if not exe:
        raise GitHubError("GitHub programı (gh) kurulu değil.")
    return _run([exe, *args], **kw)


def state() -> dict:
    """{"gh": installed?, "git": installed?, "user": account or "", "why": what is in the way}"""
    out = {"gh": bool(program()), "git": bool(shutil.which("git")), "user": "", "why": ""}
    if out["gh"]:
        try:
            out["user"] = str(json.loads(_gh("api", "--hostname", "github.com", "user"))["login"])
        except (GitHubError, ValueError, KeyError) as exc:
            out["why"] = str(exc)
    return out


def connect(tell, stop: threading.Event, seconds: float = 600) -> str:
    """GitHub's own login in the browser. tell(code, address) as soon as the code is there. Returns the account's name."""
    exe = program()
    if not exe:
        raise GitHubError("GitHub programı (gh) kurulu değil.")
    p = subprocess.Popen([exe, "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, GH_PROMPT_DISABLED="1", NO_COLOR="1"), **_HIDE)
    said: list[str] = []

    def read():
        for line in p.stdout:
            said.append(line.strip())
            m = re.search(r"\b([A-Z0-9]{4}-[A-Z0-9]{4})\b", line)
            if m:
                tell(m.group(1), "https://github.com/login/device")
    reader = threading.Thread(target=read, daemon=True, name="kod-github")
    reader.start()
    end = time.monotonic() + seconds
    while p.poll() is None:
        if stop.wait(0.2) or time.monotonic() > end:
            p.kill()
            p.wait(5)
            raise GitHubError("Bağlanma bırakıldı.")
    reader.join(3)
    if p.returncode:
        raise GitHubError((said or ["giriş tamamlanmadı"])[-1][:300])
    _gh("auth", "setup-git", "--hostname", "github.com")              # git push uses this login too
    return state()["user"]


def disconnect(user: str) -> None:
    _gh("auth", "logout", "--hostname", "github.com", "--user", user)


def repos(limit: int = 100) -> list[dict]:
    """[{name: "sahip/depo", private, about, updated}], the last changed first."""
    rows = json.loads(_gh("repo", "list", "--limit", str(limit), "--json", "nameWithOwner,isPrivate,description,updatedAt"))
    return sorted(({"name": r["nameWithOwner"], "private": r["isPrivate"], "about": r.get("description") or "", "updated": r.get("updatedAt") or ""} for r in rows),
                  key=lambda r: r["updated"], reverse=True)


def clone(name: str, home: Path) -> Path:
    """Bring a repository down; one that is there already is opened as it is."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[\w.-]+", name) or name.split("/")[1] in (".", ".."):
        raise GitHubError("Depo adı sahip/depo biçiminde olmalı.")
    folder, n = Path(home) / name.split("/")[1], 1
    while folder.exists():
        try:
            if re.search(rf"[:/]{re.escape(name)}(\.git)?$", _run(["git", "remote", "get-url", "origin"], cwd=folder), re.I):
                return folder
        except GitHubError as exc:                           # another folder of that name, without a repository in it
            _swallowed(exc)
        n += 1
        folder = Path(home) / f"{name.split('/')[1]}_{n}"
    folder.parent.mkdir(parents=True, exist_ok=True)
    _gh("repo", "clone", name, str(folder), timeout=900)
    return folder


def checks(folder: Path) -> str:
    """How the checks of this branch's pull request stand: "green", "red", "running" or "none"."""
    try:
        rows = json.loads(_gh("pr", "checks", "--json", "bucket", cwd=folder))
    except GitHubError as exc:
        if re.search(r"no checks|no pull requests", str(exc), re.I):
            return "none"
        raise
    kinds = {r.get("bucket") for r in rows}
    return "none" if not kinds else "red" if kinds & {"fail", "cancel"} else "running" if "pending" in kinds else "green"


def identity() -> tuple[str, str]:
    """The name and e-mail git writes into a commit."""
    out = []
    for key in ("user.name", "user.email"):
        try:
            out.append(_run(["git", "config", "--global", key]))
        except GitHubError:
            out.append("")
    return out[0], out[1]


def set_identity(name: str, mail: str) -> None:
    name, mail = " ".join(name.split()), mail.strip()
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+", mail):
        raise GitHubError("Bir ad ve geçerli bir e-posta yaz.")
    _run(["git", "config", "--global", "user.name", name])
    _run(["git", "config", "--global", "user.email", mail])
