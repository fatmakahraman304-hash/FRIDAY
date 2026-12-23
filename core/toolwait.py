"""Run a blocking tool without letting it hold the conversation hostage.

`await run(name, fn, wait, on_late)` returns the tool's result if it finishes
within `wait` seconds. Otherwise the tool keeps running in its thread, a
STILL RUNNING note is returned at once (so FRIDAY can speak and listen again),
and `on_late(name, result_text)` is called when it does finish.

Every tool has a thread of its own. The loop's shared pool also carries the voice and the address lookups:
tools that never come back would fill it, FRIDAY would fall silent, and a tool that had not even begun would
be told as "still running". Past MOST unfinished tools a new one is refused, with the names of those in the way.
"""
from __future__ import annotations

from core import outcome

import asyncio
import threading
import time
from concurrent.futures import Future

DEFAULT = 45.0
WAITS = {"install_package": 240.0, "dev_agent": 90.0, "web_search": 60.0, "application_learning": 90.0, "browser_control": 75.0}

MOST = 40
_open: dict[Future, tuple[str, float]] = {}
_guard = threading.Lock()


def unfinished() -> list[tuple[str, float]]:
    """(tool, seconds) of everything that has begun and not come back, the oldest first."""
    now = time.monotonic()
    with _guard:
        return sorted(((name, now - since) for name, since in _open.values()), key=lambda x: -x[1])


def _begin(name: str, fn) -> Future | None:
    job: Future = Future()

    def work():
        try:
            result = fn()
        except BaseException as exc:             # what the tool raised belongs to whoever waits for it
            outcome_of, value = job.set_exception, exc
        else:
            outcome_of, value = job.set_result, result
        with _guard:
            _open.pop(job, None)
        outcome_of(value)
    with _guard:
        if len(_open) >= MOST:
            return None
        _open[job] = (name, time.monotonic())
    job.set_running_or_notify_cancel()
    try:
        threading.Thread(target=work, daemon=True, name=f"tool-{name}").start()
    except RuntimeError:                         # the system gives no more threads
        with _guard:
            _open.pop(job, None)
        raise
    return job


def still_running(name: str, wait: float) -> str:
    return (f"STILL RUNNING: '{name}' is taking longer than {wait:.0f} seconds and continues in the background. "
            "Tell the user so in one short sentence; its result will be reported automatically when it finishes. "
            "Do not call it again.")


async def run(name: str, fn, wait: float | None = None, on_late=None):
    job = _begin(name, fn)
    if job is None:
        stuck = ", ".join(dict.fromkeys(n for n, _ in unfinished()[:8]))
        return (f"failed: '{name}' was NOT started. {MOST} earlier tools have not finished ({stuck}). "
                "Tell the user which ones are stuck and that restarting FRIDAY clears them.")
    fut = asyncio.wrap_future(job)
    wait = WAITS.get(name, DEFAULT) if wait is None else wait
    try:
        return outcome.result_text(name, await asyncio.wait_for(asyncio.shield(fut), timeout=wait))
    except asyncio.TimeoutError:
        if fut.done():
            # A tool's own TimeoutError is not our waiting deadline. Surface
            # its failure instead of announcing that finished work is running.
            return outcome.result_text(name, fut.result())
        def done(f):
            try:
                result = f.result()
            except BaseException as exc:
                result = f"failed: {exc}"
            if on_late is not None:
                on_late(name, outcome.result_text(name, result)[:1500])
        fut.add_done_callback(done)
        return still_running(name, wait)
