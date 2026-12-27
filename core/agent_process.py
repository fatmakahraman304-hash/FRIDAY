"""Bounded, cancellable command execution for FRIDAY's coding agent.

A shell=False call alone cannot stop a running test when the user presses
Durdur. Start each test in its own process group, poll cancellation, and kill
the entire spawned process tree on cancellation, timeout or excessive output.
The command's output goes to temporary files, not unbounded RAM buffers.
This is a process supervisor, not a sandbox: arbitrary project test scripts
still execute with the user's OS permissions.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable

MAX_CAPTURE = 8_000
MAX_OUTPUT_BYTES = 3_000_000
POLL_SECONDS = .15


class CommandTimedOut(RuntimeError):
    pass


class CommandOutputLimit(RuntimeError):
    pass


def _memory(pid: int) -> int:
    """Bytes the command and everything it started hold now."""
    import psutil
    try:
        top = psutil.Process(pid)
        return sum(p.memory_info().rss for p in [top, *top.children(recursive=True)] if p.is_running())
    except psutil.Error:                                 # ended while it was looked at
        return 0


def _memory_limit() -> int:
    """Half of this computer's memory, at most 6 GB: a test that eats without end must not take the desktop down."""
    import psutil
    return min(6_000_000_000, psutil.virtual_memory().total // 2)


def _tail(stream, cap: int = MAX_CAPTURE) -> str:
    size = os.fstat(stream.fileno()).st_size
    stream.seek(max(0, size - cap * 3))
    return stream.read().decode("utf-8", errors="replace")[-cap:]


def _kill_tree(proc) -> None:
    """Kill children as well as their parent to prevent abandoned test runs."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                shell=False, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as _swallowed_exc:
            _swallowed(_swallowed_exc)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError as _swallowed_exc:
            _swallowed(_swallowed_exc)
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)
    try:
        proc.kill()
    except (OSError, ProcessLookupError) as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        proc.wait(timeout=3)
    except (OSError, subprocess.TimeoutExpired) as _swallowed_exc:
        _swallowed(_swallowed_exc)


def execute(
    argv: list[str], cwd: Path, *, timeout: float,
    cancel_check: Callable[[], None],
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Return exit code, final stdout and stderr, or raise after cleanup.

    cancel_check may raise the caller's cancellation exception. It propagates
    unchanged after the subprocess tree is terminated.
    """
    with tempfile.TemporaryFile(mode="w+b") as out, \
            tempfile.TemporaryFile(mode="w+b") as err:
        proc = subprocess.Popen(
            argv, shell=False, cwd=str(cwd), stdin=subprocess.DEVNULL,
            stdout=out, stderr=err, env=env,
            creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0) |
                           getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            if os.name == "nt" else 0,
            start_new_session=(os.name != "nt"),
        )
        start = time.monotonic()
        limit, looked = _memory_limit(), start
        try:
            while True:
                cancel_check()
                if time.monotonic() - looked > 1.5:
                    looked = time.monotonic()
                    if _memory(proc.pid) > limit:
                        raise CommandOutputLimit(f"Komut {limit // 1_000_000_000 or 1} GB'tan çok bellek kullandı; bilgisayar kilitlenmesin diye durduruldu. " + _tail(err, 350))
                if (os.fstat(out.fileno()).st_size +
                        os.fstat(err.fileno()).st_size > MAX_OUTPUT_BYTES):
                    raise CommandOutputLimit(
                        "Test komutu aşırı çıktı üretti; güvenlik için durduruldu. "
                        + _tail(err, 350))
                remaining = timeout - (time.monotonic() - start)
                if remaining <= 0:
                    raise CommandTimedOut(
                        f"Test komutu {timeout:g} saniyede tamamlanmadı. "
                        + _tail(err, 350))
                try:
                    code = proc.wait(timeout=min(POLL_SECONDS, remaining))
                except subprocess.TimeoutExpired:
                    continue
                cancel_check()
                if (os.fstat(out.fileno()).st_size +
                        os.fstat(err.fileno()).st_size > MAX_OUTPUT_BYTES):
                    raise CommandOutputLimit(
                        "Test komutu çıktı sınırını aştı; çıktı kısaltıldı.")
                return int(code), _tail(out), _tail(err)
        finally:
            if proc.poll() is None:
                _kill_tree(proc)
