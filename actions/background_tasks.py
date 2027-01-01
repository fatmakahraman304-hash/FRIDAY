"""Longer work handed over in the background, plans of several steps and the personal agenda, by voice. The work itself is core/tasks."""
from __future__ import annotations

from core import outcome
from core.swallowed import note as _swallowed

_ME = "background_tasks"


def _minutes(task: dict) -> str:
    spent, given = task["used"]["seconds"] / 60, task["budget"]["minutes"]
    return f"{spent:.1f}/{given} min"


def _start(eng, a: dict) -> str:
    from core import turkish
    text, begin = str(a.get("task") or "").strip(), None
    if not text:
        return outcome.failed(_ME, "start needs the whole task, in the user's words")
    if a.get("at") and (begin := turkish.when(a["at"])) is None:       # also "yarın sabah 9", "yarım saat sonra"
        return outcome.failed(_ME, "'at' is written 'YYYY-MM-DD HH:MM' or 'HH:MM'")
    task = eng.start(text, agent=a.get("agent") or "general", minutes=a.get("minutes"), deliver=a.get("deliver") or "voice", not_before=begin.timestamp() if begin else 0.0,
                     files=[a["file_path"]] if a.get("file_path") else None)
    return outcome.started(_ME, task_id=task["id"], agent=task["agent"], minutes=task["budget"]["minutes"], starts=f"{begin:%Y-%m-%d %H:%M}" if begin else "now",
                           note="it is told when it is done; the conversation goes on meanwhile")


def _agents(eng, _a: dict) -> str:
    return "\n".join(f"{agent.name}: {agent.description} (default {agent.minutes} min)" for agent in eng.agents(reload=True).values())


def _list(eng, _a: dict) -> str:
    return "\n".join(f"{t['id']} [{t['status']}] {t['agent']} · {t['title']} · {_minutes(t)}" for t in eng.list(10)) or "No background tasks yet."


def _status(eng, task: dict, _a: dict) -> str:
    lately = [event["text"] for event in task.get("events") or () if event["kind"] in ("progress", "tool")][-4:]
    return outcome.done(_ME, task_id=task["id"], status=task["status"], agent=task["agent"], title=task["title"], time=_minutes(task),
                        rounds=f"{task['used']['rounds']}/{task['budget']['rounds']}", recent=" | ".join(lately) or None, error=task.get("error") or None)


def _result(eng, task: dict, _a: dict) -> str:
    if task["status"] != "done":
        return outcome.done(_ME, task_id=task["id"], status=task["status"], note="not finished yet")
    return outcome.done(_ME, task_id=task["id"], report=task.get("report") or None) + "\n" + outcome.untrusted("task-result", (task.get("result") or "")[:12_000])


def _finish(eng, task: dict, _a: dict) -> str:
    if eng.cancel(task["id"], finish=True):
        return outcome.started(_ME, task_id=task["id"], note="stopping and writing up what was found")
    return outcome.failed(_ME, "that task is not running")


def _cancel(eng, task: dict, _a: dict) -> str:
    return outcome.done(_ME, task_id=task["id"], cancelled=True) if eng.cancel(task["id"]) else outcome.failed(_ME, "that task is not running")


def _steer(eng, task: dict, a: dict) -> str:
    return outcome.done(_ME, task_id=task["id"], note_added=True) if eng.steer(task["id"], a.get("note") or "") else outcome.failed(_ME, "needs a running task and a note")


_WITHOUT_ONE = {"start": _start, "agents": _agents, "list": _list}
_WITH_ONE = {"status": _status, "result": _result, "finish": _finish, "cancel": _cancel, "steer": _steer}


def _meant(eng, tid: str, action: str):
    """The task with this id; without one the last that still works, or for a result the last of all."""
    from core.tasks import ACTIVE
    return eng.get(tid) if tid else next((task for task in eng.list(50) if action == "result" or task["status"] in ACTIVE), None)


def background_tasks(parameters: dict, player=None) -> str:
    """What the model may do with them: see TOOL."""
    from core.tasks.desktop import ensure
    eng, a = ensure(player), {**(parameters or {})}
    action = str(a.get("action") or "").strip().lower() or "list"

    if action in ("agenda_add", "agenda_complete", "agenda_reschedule", "agenda_week_review", "agenda_week", "agenda_day"):
        try:
            from core.tasks.agenda import agenda
            return agenda(eng, action, a, player)
        except Exception as exc:
            return outcome.failed(action, f"personal agenda: {str(exc)[:160] if isinstance(exc, ValueError) else type(exc).__name__}")

    if action in ("task_checkpoint", "task_checkpoint_limit", "task_checkpoint_history", "task_checkpoint_verify", "task_checkpoint_recover"):
        try:
            from core.tasks import secure_checkpoint
            if action == "task_checkpoint_limit":
                with secure_checkpoint.TaskCheckpoint(eng.store.root / "_encrypted_checkpoint") as archive:
                    archive.set_limit(a.get("limit_mib"))
                return outcome.done(action, limit_mib=a["limit_mib"], note="applies to encrypted snapshot payloads; all versions retained")
            if action == "task_checkpoint":
                include = a.get("include_artifacts", False)
                if type(include) is not bool:
                    raise ValueError("include_artifacts must be boolean")
                if include and not callable(getattr(player, "show_content", None)):
                    return outcome.failed(action, "local desktop required for workspace file backup")
                info = secure_checkpoint.checkpoint(eng, include_artifacts=include)
                return outcome.done("task_checkpoint", files=info["files"], bytes=info["bytes"],
                                    artifacts_included=info["artifacts_included"],
                                    encrypted_live_records=info["encrypted_live_records"],
                                    note="encrypted local copy created; live records unchanged; external reports excluded")
            if action == "task_checkpoint_history":
                return outcome.done("task_checkpoint_history", versions=secure_checkpoint.history(eng), note="history contains previous encrypted snapshots")
            version = a.get("checkpoint_version")
            if version is not None and (isinstance(version, bool) or not isinstance(version, int) or version < 1):
                raise ValueError("invalid checkpoint version")
            if action == "task_checkpoint_verify":
                info = secure_checkpoint.verify(eng, version)
                return outcome.done("task_checkpoint_verify", files=info["files"], bytes=info["bytes"],
                                    artifacts_included=info["artifacts_included"],
                                    encrypted_live_records=info["encrypted_live_records"],
                                    note="integrity checked; external reports excluded")
            if player is None:
                return outcome.failed("task_checkpoint_recover", "the local desktop interface is unavailable")
            selected = secure_checkpoint.verify(eng, version)
            from core import confirm
            def recover():
                path = secure_checkpoint.recover_to_isolated_folder(
                    eng, version, expected_fingerprint=selected["fingerprint"])
                shown = False
                try:
                    player.show_content("GÖREV KURTARMA KOPYASI", str(path))
                    shown = True
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
                return outcome.done("task_checkpoint_recover", folder_shown=shown, live_tasks_changed=False,
                                    note="isolated plaintext recovery copy; no tasks were started")
            return confirm.request("task_checkpoint_recover", "Görev kurtarma kopyası oluştur",
                f"Kişisel ajanda dahil olabilecek şifreli yedek sürümü {version if version is not None else 'son'} yerel bir klasöre okunabilir dosyalar olarak çıkarılacak. "
                "Canlı görevler değiştirilmez veya çalıştırılmaz. "
                + ("Görev klasörlerindeki ekler ve çıktılar da çıkarılacak; otomatik açılmayacak."
                   if selected["artifacts_included"] else "Ekler ve üretilen dosyalar dahil değildir.")
                + " Harici raporlar dahil değildir.", recover)
        except ValueError as e:
            return outcome.failed("task_checkpoint", str(e)[:160] or type(e).__name__)
        except Exception as e:
            return outcome.failed("task_checkpoint", f"checkpoint unavailable: {type(e).__name__}")

    if action == "cognitive_auto":
        try:
            from core.tasks.cognitive_planner import create_workflow
            doc = create_workflow(eng, a.get("task"), deliver=a.get("deliver") or "voice",
                                  limits=a.get("limits"), max_replans=a.get("max_replans", 1))
        except (ValueError, TypeError) as e:
            return outcome.failed("cognitive_workflow", str(e))
        except Exception as e:
            return outcome.failed("cognitive_workflow", f"planner unavailable: {type(e).__name__}")
        return outcome.started("cognitive_workflow", workflow_id=doc["id"], nodes=len(doc["nodes"]),
                               note="model-generated graph started; final outcome is not independently verified")

    if action == "cognitive_start":
        try:
            nodes = eng.cognitive.in_order(a["steps"]) if a.get("steps") and not a.get("nodes") else a.get("nodes")
            doc = eng.cognitive.create(a.get("task"), nodes, a.get("deliver") or "voice",
                                       limits=a.get("limits"), max_replans=a.get("max_replans", 0))
        except (ValueError, TypeError) as e:
            return outcome.failed("cognitive_workflow", str(e))
        return outcome.started("cognitive_workflow", workflow_id=doc["id"], nodes=len(doc["nodes"]),
                               note="independent nodes may run in parallel; final result is not independently verified")

    if action == "cognitive_list":
        docs = eng.cognitive.all()[:10]
        return ("\n".join(f"{p['id']} [{p['status']}] {p['goal'][:150]}" for p in docs)
                if docs else "No cognitive workflows yet.")

    if action == "cognitive_review":
        try:
            from core.tasks.cognitive_review import review_node
            ident = str(a.get("workflow_id") or "").strip()
            node_id = str(a.get("node_id") or "").strip()
            review = review_node(eng, ident, node_id)
        except (ValueError, TypeError) as e:
            return outcome.failed("cognitive_review", str(e))
        except Exception as e:
            return outcome.failed("cognitive_review", f"review unavailable: {type(e).__name__}")
        counts = review["file_counts"]
        return (outcome.unverified("cognitive_review", "model opinion is not independent proof of truth",
                    opinion=review["opinion"], files_verified=counts["verified"],
                    files_changed=counts["changed"], files_unavailable=counts["unavailable"],
                    result_truncated=review["result_truncated"])
                + "\n" + outcome.untrusted("review-opinion", review["reason"]))

    if action in ("cognitive_status", "cognitive_cancel", "cognitive_revise"):
        try:
            wid = str(a.get("workflow_id") or "").strip()
            docs = eng.cognitive.all() if not wid else []
            doc = eng.cognitive.get(wid) if wid else (docs[0] if docs else None)
            if not doc:
                return outcome.failed("cognitive_workflow", "no such workflow")
            if action == "cognitive_cancel":
                if not eng.cognitive.cancel(doc["id"]):
                    return outcome.failed("cognitive_workflow", "workflow is not active")
                return outcome.started("cognitive_cancel", workflow_id=doc["id"],
                                       note="cancellation requested; an in-flight tool may still be stopping")
            if action == "cognitive_revise":
                if not eng.cognitive.revise(doc["id"], str(a.get("node_id") or ""), a.get("note")):
                    return outcome.failed("cognitive_workflow", "only an unstarted node can be revised")
                return outcome.done("cognitive_revise", workflow_id=doc["id"], node=a.get("node_id"))
        except (ValueError, TypeError) as e:
            return outcome.failed("cognitive_workflow", str(e))
        lines = [f"workflow_id={doc['id']} workflow_status={doc['status']}",
                 "Task reports do not independently verify the overall goal; monetary costs are not capped."]
        for node in doc["nodes"]:
            child = eng.get(node["task_id"])
            lines.append(f"{node['id']} · {node['status']} · {node['agent']} · attempt {node['attempt'] + 1}")
            if child:
                budget = child.get("cognitive_budget") or {}
                lines.append(f"  tool_calls={budget.get('used_calls', 0)}/{budget.get('max_calls', 0)}")
                if child.get("result"):
                    lines.append(outcome.untrusted("node-result", child["result"][:2000]))
            if node.get("review"):
                lines.append(f"  model_review={node['review'].get('opinion', 'unknown')} (not proof of truth)")
            for artifact in node.get("artifacts") or []:
                lines.append(f"  file={artifact.get('location') or artifact.get('path')} verification={artifact.get('status')}")
        if doc.get("error"):
            lines.append("error=" + str(doc["error"])[:300])
        return "\n".join(lines)

    try:
        if action in _WITHOUT_ONE:
            return _WITHOUT_ONE[action](eng, a)
        if action not in _WITH_ONE:
            return outcome.failed(_ME, f"unknown action '{action}'")
        tid = str(a.get("task_id") or "").strip()
        task = _meant(eng, tid, action)
        return _WITH_ONE[action](eng, task, a) if task else outcome.failed(_ME, "no such task" if tid else "there is no task to act on")
    except ValueError as why:
        return outcome.failed(_ME, str(why))


TOOL = {
    "name": "background_tasks",
    "description": (
        "Longer work done in the background on this computer while the talk goes on: real research, comparing many sources, a report, a list to work through. An answer the "
        "user is waiting for now is web_search's. start = give it to an agent: researcher (plans, reads the sources in full, looks every quote up on its page, writes a report with "
        "sources), general (everything else) or system_diagnostics (looks at the state of this computer, changes nothing). task: the whole request in the user's words, "
        "understandable by itself. minutes: the time the user gives ('10 dakika araştır' → 10); if none, 10 for research and 20-40 when it should be thorough. at: begin later, "
        "local time ('gece 2'de' → '02:00'). file_path: a file to work from. After start say in one short sentence that it is under way; the result is told by itself. "
        "list = the tasks and their state; status = how one is going; result = what a finished one says; finish = stop now and write up what there is; cancel = stop without a "
        "result; steer = tell a running one something more (note); agents = which there are. "
        "cognitive_start = actually run an explicitly requested multi-step goal, not merely draft a plan: give steps (1-12, done in "
        "that order, each waiting for the one before) or nodes with explicit depends_on ids, 1-12; model_tier fast only for "
        "simple extraction or formatting, smart for reasoning and all research. The user's "
        "existing provider preferences and model fallback remain in effect. "
        "cognitive_auto independently asks the configured model to generate "
        "and run a graph for the user's goal, using existing agent permissions; "
        "independent nodes can run in parallel. Provide bounded alternatives where useful, "
        "cognitive_auto may request one model-generated alternative after a failure if budget "
        "allows; max_replans sets 0-2. Completed or uncertain writes require user inspection. "
        "without expanding tool permissions; uncertain operations are not repeated. Each node has minutes, rounds and max_calls; report or "
        "file_written selects the evidence check. Monetary costs are not capped. "
        "cognitive_list/status/cancel manage workflows; cognitive_revise updates only an unstarted "
        "node when the user asks. cognitive_review separately rechecks file bytes and asks the "
        "configured model to critique a completed node; it requires the user's task review "
        "sharing preference, off by default, and sends that node's task and result to the provider. "
        "Nodes using private memory or hardware tools are blocked. Its opinion does not independently prove the result. "
        "agenda_day displays personal tasks and next scheduled routines locally. agenda_add saves a personal task for a day or an hour, kept on this computer only (a plain to-do or shopping item is todo_list); "
        "agenda_week_review asks for desktop consent to send weekly counts for a specialist review. agenda_week displays progress for the week containing day. agenda_reschedule updates the specified task only when requested; agenda_complete marks it done by task_id. "
        "Do not treat generated reports as independently verified. task_checkpoint makes an encrypted "
        "local copy of task records and research notes, not live encrypted storage. Only when explicitly requested, "
        "include_artifacts=true includes files inside known task input/output directories, from the local desktop; "
        "external reports are always excluded. task_checkpoint_history lists previous versions; checkpoint_version selects one for verify or recover. task_checkpoint_verify checks its integrity. "
        "task_checkpoint_recover asks the user before exporting plaintext into an isolated folder; "
        "it never restarts tasks or overwrites the active store. "
        "Background tasks have only their own few tools: they do not operate the computer, send messages or buy anything, and their results are reports, not proof that something "
        "happened. Without a task_id the latest task is meant."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "enum": ["agenda_day", "agenda_reschedule", "agenda_week_review", "agenda_week", "agenda_add", "agenda_complete", "start", "list", "status", "result", "finish", "cancel", "steer", "agents", "cognitive_auto", "cognitive_start", "cognitive_list", "cognitive_status", "cognitive_cancel", "cognitive_revise", "cognitive_review", "task_checkpoint", "task_checkpoint_limit", "task_checkpoint_history", "task_checkpoint_verify", "task_checkpoint_recover"]},
            "priority": {"type": "STRING", "enum": ["high", "normal", "low"]},
            "start_time": {"type": "STRING", "description": "Personal task start HH:MM; requires duration"},
            "duration": {"type": "INTEGER", "description": "Personal task duration in minutes"},
            "day": {"type": "STRING", "description": "Local YYYY-MM-DD for personal agenda, defaults to today"},
            "limit_mib": {"type": "INTEGER", "description": "For task_checkpoint_limit, maximum total encrypted snapshot payload size in MiB, from 1 to 65536. No history is removed."},
            "include_artifacts": {"type": "BOOLEAN", "description": "For task_checkpoint only: include task workspace inputs and outputs when explicitly requested; default false"},
            "checkpoint_version": {"type": "INTEGER", "description": "historical checkpoint ID from task_checkpoint_history; omit for latest"},
            "task": {"type": "STRING", "description": "start: the whole task, understandable by itself"},
            "agent": {"type": "STRING", "description": "start: researcher | general | system_diagnostics"},
            "minutes": {"type": "INTEGER", "description": "start: how many minutes it may take"},
            "at": {"type": "STRING", "description": "start: when to begin, in local time"},
            "deliver": {"type": "STRING", "enum": ["voice", "panel", "silent"],
                        "description": "start: how the result is told (voice)"},
            "file_path": {"type": "STRING", "description": "start: a file it works from"},
            "task_id": {"type": "STRING"},
            "note": {"type": "STRING", "description": "steer: what it should mind from now on"},
            "workflow_id": {"type": "STRING", "description": "for cognitive workflow actions"},
            "node_id": {"type": "STRING", "description": "for cognitive_revise: unstarted node; cognitive_review: completed node"},
            "max_replans": {"type": "INTEGER", "description": "0-2 automatic model replans; cognitive_auto defaults to 1, cognitive_start to 0"},
            "limits": {"type": "OBJECT", "description": "optional cognitive workflow limits; alternatives count against totals",
                       "properties": {"max_nodes": {"type": "INTEGER", "description": "1-12"},
                                      "max_minutes": {"type": "INTEGER", "description": "1-360 total node minutes"},
                                      "max_calls": {"type": "INTEGER", "description": "1-300 total tool calls"}}},
            "nodes": {"type": "ARRAY", "description": "for cognitive_start: 1-12 dependency graph nodes",
                      "items": {"type": "OBJECT", "properties": {
                          "id": {"type": "STRING"}, "task": {"type": "STRING"},
                          "agent": {"type": "STRING"},
                          "depends_on": {"type": "ARRAY", "items": {"type": "STRING"}},
                          "alternatives": {"type": "ARRAY", "items": {"type": "STRING"}},
                          "minutes": {"type": "INTEGER"}, "rounds": {"type": "INTEGER"},
                          "max_calls": {"type": "INTEGER"},
                          "model_tier": {"type": "STRING", "enum": ["fast", "smart"]},
                          "verification": {"type": "STRING", "enum": ["report", "file_written"]}},
                          "required": ["id", "task"]}},
            "steps": {"type": "ARRAY", "description": "for cognitive_start: 1-12 steps done in this order (instead of nodes)",
                      "items": {"type": "OBJECT", "properties": {
                          "task": {"type": "STRING"},
                          "agent": {"type": "STRING", "description": "available agent, e.g. general, researcher or system_diagnostics"},
                          "minutes": {"type": "INTEGER"},
                          "model_tier": {"type": "STRING", "enum": ["fast", "smart"]}}, "required": ["task"]}},
        },
        "required": ["action"],
    },
    "handler": background_tasks,
}
