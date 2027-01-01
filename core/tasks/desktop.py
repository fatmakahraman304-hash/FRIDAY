"""The background tasks as FRIDAY runs them on this computer: where they lie, and how the user hears of them.

A finished task goes into the log and the content panel, to the phone when the user is on it, and is told: through `request_say`, as an order to the
voice, so that it is said in the user's language and in her own words. main.py calls `attach` once the window is there; whoever needs the engine
without a window calls `ensure`.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

_BASE = Path(__file__).resolve().parents[2]
_lock = threading.Lock()
_engine = _player = None


def tasks_dir() -> Path:
    """Their records; kept with the memory, as they tell as much of the user."""
    return _BASE.joinpath("memory", "tasks")


def reports_dir() -> Path:
    """What they have written, for the user to open."""
    return _BASE.joinpath("reports")


def agents_dir() -> Path:
    return _BASE.joinpath("agents")


def _max_parallel() -> int:
    """How many at the same time, one to four; two unless the settings say otherwise."""
    from memory import config_manager
    said = str(config_manager.load_api_keys().get("tasks_max_parallel") or "")
    return min(max(int(said), 1), 4) if said.isdecimal() else 2


def ensure(player=None):
    """The one engine, made when it is first wanted. `player`: the window to tell things to."""
    global _engine, _player
    with _lock:
        _player = player if player is not None else _player
        if _engine is None:
            from core.tasks.engine import TaskEngine
            _engine = TaskEngine(tasks_dir(), reports_dir(), [agents_dir()], notify=_notify, max_parallel=_max_parallel())
        return _engine


attach = ensure


def engine():
    return _engine


# ── telling the user ─────────────────────────────────────────────────────────
def _call(method: str, *args) -> None:
    """Something the window can do, when there is one."""
    try:
        getattr(_player, method, lambda *_a: None)(*args)
    except Exception as exc:                                   # noqa: BLE001 - the task itself is done
        print(f"[Tasks] {method} olmadı: {exc}")


def _say(event: str, order: str, source: str = "", words: str = "") -> None:
    from core import outcome
    said = f"[{event}] {order} Speak in the user's language, and call no tool for this."
    _call("request_say", f"{said}\n{outcome.untrusted(source, words[:3000])}" if words else said)


def _show(title: str, heading: str, body: str, most: int) -> None:
    """In the panel, and on the phone when that is where the user is."""
    _call("show_content", title, body[:most])
    try:
        from core import sync_hub
        sync_hub.deliver_to_voice(heading, body)
    except Exception as exc:                                   # noqa: BLE001
        print(f"[Tasks] öteki cihaza gönderilemedi: {exc}")


_FILE_STATE = {"verified": "doğrulandı", "changed": "değişmiş", "unavailable": "erişilemedi"}


def _plan_results(plan: dict) -> str:
    parts = [plan.get("goal") or ""]
    for number, step in enumerate(plan.get("steps") or (), 1):
        done = (_engine.get(step.get("task_id")) if _engine else None) or {}
        parts.append(f"{number}. {step.get('task', '')}\n{(done.get('result') or 'Sonuç bulunamadı.')[:1200]}")
        for file in step.get("artifacts") or ():
            seen = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(file.get("checked_at") or 0))
            parts.append(f"Dosya: {file.get('location') or file.get('path', '')} · {_FILE_STATE.get(file.get('status'), 'bilinmiyor')} · kontrol: {seen}")
    return "\n\n".join((*parts, "Adımlar tamamlandı; sonuçların doğruluğu ayrıca değerlendirilmelidir."))


def _plan_ended(plan: dict, why: str, stopped: bool) -> None:
    goal, how = (plan.get("goal") or "")[:120], plan.get("deliver")
    if stopped:
        _call("write_log", f"ERR: Plan stopped — {goal}: {why[:160]}")
        if how != "silent":
            _say("BACKGROUND PLAN STOPPED", f"The plan stopped before all its steps were done. Say that it stopped and why, and do not call it finished. Reason: {why[:200]}")
        return
    _call("write_log", f"SYS: Plan steps finished — {goal}; outcome not independently verified")
    if how == "silent":
        return
    results = _plan_results(plan)
    _show("PLAN SONUÇLARI", "Plan sonuçları hazır", results, 6000)
    if how == "voice":
        _say("BACKGROUND PLAN FINISHED", "The steps are done; the outcome has not been independently verified. Say that the results are ready, and do not claim "
             "that anything in the real world succeeded.", "plan-results", results)


def _task_done(task: dict, title: str) -> None:
    _call("write_log", f"SYS: Arka plan görevi bitti: {title}")
    if task.get("deliver") == "silent":
        return
    result = (task.get("result") or "").strip()
    _show("BACKGROUND TASK", f"Görev bitti: {title}", "\n\n".join(filter(None, (title, result, task.get("report") and f"— Full report: {task['report']}"))), 4000)
    if task.get("deliver") != "panel":
        _say("BACKGROUND TASK FINISHED", f"Something the user gave you earlier is done: '{(task.get('task') or '')[:200]}'. Tell in one or two sentences what came of it, the main "
             "thing only, and that all of it is on the screen and saved as a report.", "task-result", result)


def _notify(event: str, task: dict | None, text: str) -> None:
    if not task:
        return
    if event in ("plan_finished_unverified", "plan_failed"):
        _plan_ended(task, text, event == "plan_failed")
        return
    title, why = task.get("title") or "", task.get("error") or ""
    if event == "done":
        _task_done(task, title)
    elif event == "failed":
        _call("write_log", f"ERR: Background task failed — {title}: {why[:160]}")
        if task.get("deliver") != "silent":
            _say("BACKGROUND TASK FAILED", f"The background task '{title[:120]}' could not finish: {why[:200] or 'unknown reason'}. Say so in one short sentence.")
    elif event in ("started", "waiting", "cancelled"):
        _call("write_log", f"SYS: Background task {'waiting for a model (quota)' if event == 'waiting' else event} — {title}")
