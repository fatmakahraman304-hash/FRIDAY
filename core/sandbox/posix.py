"""Linux and macOS: how the sandboxed worker is started.

Linux — bubblewrap (namespaces): a fresh user, mount, PID, network, IPC, UTS and cgroup
namespace; a file system holding only the system libraries and Python's own standard library,
read-only, and a small empty /tmp; no network device at all; every capability dropped; then the
worker adds seccomp (no exec, fork, ptrace or sockets) and rlimits cap memory, CPU time, file size
and open files. Without bubblewrap (or user namespaces) there is NO sandbox: start() refuses.

macOS — sandbox-exec with a deny-by-default profile: reads only the system and Python's standard
library, writes nowhere, no network, no new processes; rlimits cap CPU time and file size (macOS
does not enforce an address-space limit, so FRIDAY watches memory from outside and stops the
plugin when it passes its limit).
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path


def _python() -> str:
    # the base interpreter, not a venv shim: the sandbox binds only the standard library
    base = getattr(sys, "_base_executable", "") or sys.executable
    return os.path.realpath(base)


def _stdlib_dirs() -> list[str]:
    dirs = {os.path.realpath(sys.base_prefix)}
    for key in ("stdlib", "platstdlib"):
        p = sysconfig.get_paths().get(key)
        if p:
            dirs.add(os.path.realpath(p))
    return sorted(dirs)


def linux_available() -> tuple[bool, str]:
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return False, "bubblewrap (bwrap) kurulu değil: 'sudo apt install bubblewrap'"
    try:
        r = subprocess.run([bwrap, "--unshare-all", "--ro-bind", "/", "/", "true"],
                           capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"bubblewrap çalışmadı: {exc}"
    if r.returncode != 0:
        return False, "bu çekirdekte kullanıcı ad alanları kapalı: " + (r.stderr or b"").decode(errors="replace")[:160]
    return True, "bubblewrap + seccomp + rlimit"


# The macOS profile has not yet passed the malicious-plugin tests on a real Mac (CI). Until it
# has, FRIDAY does not run user plugins on macOS. CI sets FRIDAY_SANDBOX_TRY_MACOS=1 to put the
# profile itself to the test; that turns ON an untested sandbox, it never turns a sandbox off.
MACOS_VERIFIED = False


def macos_available() -> tuple[bool, str]:
    if not MACOS_VERIFIED and os.environ.get("FRIDAY_SANDBOX_TRY_MACOS") != "1":
        return False, "macOS yalıtımı henüz gerçek bir Mac'te doğrulanmadı; kullanıcı eklentileri başlatılmıyor"
    if not Path("/usr/bin/sandbox-exec").exists():
        return False, "sandbox-exec bulunamadı"
    try:
        r = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                           capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"sandbox-exec çalışmadı: {exc}"
    return (r.returncode == 0), ("sandbox-exec + rlimit" if r.returncode == 0 else "sandbox-exec reddetti")


def _limits(limits: dict):
    """preexec_fn: caps that the kernel enforces on the worker and everything it could start."""
    import resource
    mem = int(limits["memory_mb"]) << 20
    cpu = int(limits["cpu_seconds"])
    fsize = int(limits["file_mb"]) << 20

    def apply():
        os.setsid()
        for res, value in ((resource.RLIMIT_CPU, cpu), (resource.RLIMIT_FSIZE, fsize),
                           (resource.RLIMIT_NOFILE, 64), (resource.RLIMIT_CORE, 0)):
            try:
                resource.setrlimit(res, (value, value))
            except (ValueError, OSError) as _swallowed_exc:
                _swallowed(_swallowed_exc)
        if sys.platform.startswith("linux"):
            try:
                resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            except (ValueError, OSError) as _swallowed_exc:
                _swallowed(_swallowed_exc)
        try:
            os.nice(10)
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return apply


def linux_command(worker_source: str, limits: dict) -> list[str]:
    bwrap = shutil.which("bwrap") or "bwrap"
    py = _python()
    cmd = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
           "--clearenv", "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--setenv", "LANG", "C.UTF-8"]
    seen = set()

    def ro(path):
        real = os.path.realpath(path)
        if real in seen or not os.path.exists(real):
            return
        seen.add(real)
        cmd.extend(["--ro-bind", real, real])

    for p in ("/usr/lib", "/usr/lib64", "/usr/lib32", "/lib", "/lib64", "/etc/ld.so.cache",
              "/etc/ld.so.conf", "/etc/ld.so.conf.d", "/usr/share/zoneinfo"):
        ro(p)
    for p in ("/lib", "/lib64"):                # merged-/usr systems: keep the symlinks the loader expects
        if os.path.islink(p):
            cmd.extend(["--symlink", os.readlink(p), p])
    ro(os.path.dirname(py))
    ro(py)
    for d in _stdlib_dirs():
        ro(d)
    libdir = sysconfig.get_config_var("LIBDIR")
    if libdir:
        ro(libdir)
    cmd += ["--proc", "/proc", "--dev", "/dev", "--size", str(int(limits["file_mb"]) << 20), "--tmpfs", "/tmp",
            "--chdir", "/tmp", py, "-I", "-S", "-B", "-c", worker_source]
    return cmd


def macos_command(worker_source: str, limits: dict) -> list[str]:
    py = _python()
    reads = sorted({os.path.dirname(py), *_stdlib_dirs()})
    allow_reads = " ".join(f'(subpath "{_q(p)}")' for p in reads)
    profile = f"""(version 1)
(deny default)
(allow process-exec (literal "{_q(py)}"))
(allow file-read* {allow_reads} (subpath "/usr/lib") (subpath "/System") (subpath "/Library/Apple")
       (subpath "/private/var/db/dyld") (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))
(allow file-read-metadata)
(allow file-write* (literal "/dev/null"))
(allow sysctl-read)
(allow signal (target self))
(deny network*)
(deny process-fork)
"""
    return ["/usr/bin/sandbox-exec", "-p", profile, py, "-I", "-S", "-B", "-c", worker_source]


def _q(path: str) -> str:
    return path.replace("\\", "\\\\").replace('"', '\\"')


def popen(cmd: list[str], limits: dict) -> subprocess.Popen:
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, close_fds=True,
                            preexec_fn=_limits(limits), cwd="/")
