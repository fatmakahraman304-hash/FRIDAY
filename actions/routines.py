"""Routines by voice: adding, changing, calling and removing them. The work is core/routines."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from core import outcome

_ME = "routines"


def _at(ts: float) -> str:
    return f"{datetime.fromtimestamp(ts):%Y-%m-%d %H:%M}"


def _trigger(a: dict) -> Optional[dict]:
    """When it should happen, or None when nothing was said about it."""
    from core.routines import rules
    on = str(a.get("on") or "").strip().lower()
    if on == "idle":
        return {"type": "idle", "minutes": int(a.get("idle_minutes") or 15), "cooldown": int(a.get("cooldown_minutes") or 20)}
    if on in ("startup", "command", "manual", "voice", "name"):
        return {"type": "startup" if on == "startup" else "command"}
    if any(a.get(key) for key in ("at", "time", "monthly_day", "every_minutes", "repeat")):
        return {"type": "time", "rule": rules.rule_from_args(a, datetime.now().astimezone().tzinfo)}
    return None


def _row(engine, r: dict) -> str:
    parts = [f"{r['id']} [{'on' if r['enabled'] else 'off'}] {r['name']} ({r['builtin'] or r['kind']})", engine.describe(r)]
    if r["trigger"]["type"] == "time" and r.get("next_ts"):
        parts.append(f"next {_at(r['next_ts'])}")
    if r.get("text"):
        parts.append(f"\"{r['text'][:70]}\"")
    return " · ".join(parts)


def _list(engine, _a: dict) -> str:
    rows = [_row(engine, routine) for routine in engine.list()]
    return "\n".join((*rows, f"quiet hours: {engine.quiet_hours() or 'off'}")) if rows else "No routines."


def _add(engine, a: dict) -> str:
    kind = str(a.get("kind") or "").strip().lower()
    if kind not in ("say", "prompt", "task"):
        return outcome.ask(_ME, "should it say a fixed reminder (say), carry out an instruction when the time comes (prompt), or run a background task (task)?")
    trigger = _trigger(a)
    if trigger is None:
        return outcome.failed(_ME, "say when: at, time (+ days), monthly_day, repeat, every_minutes, or on = startup | idle")
    made = engine.add(name=a.get("name") or a.get("text") or "", kind=kind, text=a.get("text") or "", trigger=trigger, deliver=a.get("deliver") or "voice",
                      agent=a.get("agent") or "general", minutes=a.get("minutes") or 10, quiet=a.get("quiet"))
    return outcome.done(_ME, id=made["id"], name=made["name"], when=engine.describe(made), next=_at(made["next_ts"]) if made["next_ts"] else None)


def _quiet(engine, a: dict) -> str:
    return outcome.done(_ME, quiet_hours=engine.set_quiet_hours(a.get("between") or "") or "off")


def _which(engine, a: dict, action: str) -> str:
    """The id that is meant: given as it is, by its name (also where the id goes), or by the built-in one's own name."""
    rid, name, builtin = (str(a.get(key) or "").strip() for key in ("id", "name", "builtin"))
    if rid and engine.get(rid) is None:
        rid = (engine.find_by_name(rid) or {"id": rid})["id"]
    if not rid and name and not (action == "update" and builtin):
        rid = (engine.find_by_name(name) or {"id": ""})["id"]
        if not rid:
            raise ValueError(f"no routine called '{name}' — list shows them")
    if not rid and builtin:
        rid = (engine.find_builtin(builtin.lower()) or {"id": ""})["id"]
    if not rid:
        raise ValueError("which routine? give its id (list shows them) or builtin")
    return rid


def _update(engine, rid: str, a: dict) -> str:
    from core.routines import desktop
    fields = {key: a[key] for key in ("name", "text", "deliver", "agent", "minutes", "quiet", "enabled") if a.get(key) is not None}
    options = {key: a[key] for key in ("news_topic", "extra", "news") if a.get(key) is not None}
    if focuses := [str(focus) for focus in a.get("focuses") or () if str(focus).strip()]:
        options["focuses"] = focuses
    fields.update({key: value for key, value in (("trigger", _trigger(a)), ("options", options)) if value})
    if not fields:
        return outcome.failed(_ME, "update needs something to change")
    now = engine.update(rid, **fields)
    if now.get("builtin") == "briefing" and "enabled" in fields:
        try:
            desktop.mirror_brief_switch(now["enabled"])
        except Exception as exc:                               # noqa: BLE001 - the routine itself is changed
            print(f"[Routines] ayarlardaki sabah özeti düğmesi güncellenemedi: {exc}")
    return outcome.done(_ME, id=now["id"], name=now["name"], enabled=now["enabled"], when=engine.describe(now), changed=",".join(fields))


def _remove(engine, rid: str, _a: dict) -> str:
    from actions import reminder
    whole = [r for r in reminder.waiting() if rid in r["spoken"]]      # a reminder also waits as a window and on the other devices
    if whole:
        reminder.cancel(whole)
        gone = engine.get(rid) is None
    else:
        gone = engine.remove(rid)
    return outcome.done(_ME, removed=rid) if gone else outcome.failed(_ME, "it could not be removed" if whole else "there is no such routine")


def routines(parameters: dict, player=None) -> str:
    from core.routines import desktop
    engine, a = desktop.engine(), dict(parameters or {})
    if engine is None:
        return outcome.failed(_ME, "routines are not running in this session")
    action = str(a.get("action") or "list").strip().lower()
    try:
        if action in ("list", "add", "quiet_hours"):
            return {"list": _list, "add": _add, "quiet_hours": _quiet}[action](engine, a)
        if action not in ("update", "remove", "run_now"):
            return outcome.failed(_ME, f"unknown action '{action}'")
        rid = _which(engine, a, action)
        return outcome.done(_ME, id=rid, result=engine.run_now(rid)) if action == "run_now" else (_update if action == "update" else _remove)(engine, rid, a)
    except ValueError as why:
        return outcome.failed(_ME, str(why))


def _fields(**kinds) -> dict:
    """{name: its type}; a list stands for the words it may be, a type in a list for several of them."""
    return {name: {"type": "STRING", "enum": kind} if isinstance(kind, list) else {"type": "ARRAY", "items": {"type": kind[0]}} if isinstance(kind, tuple) else {"type": kind}
            for name, kind in kinds.items()}


TOOL = {
    "name": _ME,
    "description": (
        "Routines: what you do by yourself when a moment comes. add with a kind: say = speak a reminder (text: the exact words, in the user's language); prompt = carry out an "
        "instruction then, with your tools (text: 'havayı ve ajandamı söyle'); task = start a background task (text: the task; agent researcher | general; minutes). "
        "When, one of these: at 'YYYY-MM-DD HH:MM' (once) | time 'HH:MM', with days when not every day (numbers, 1=Monday … 7=Sunday) | monthly_day 1-31 + time | "
        "repeat + time for anything else that comes back, in the user's words ('iki günde bir', 'iki haftada bir salı', 'her ayın ilk pazartesi', 'üç ayda bir ayın 5', "
        "'her yıl 4 mayıs' for a birthday) | every_minutes, with between 'HH:MM-HH:MM' | on startup | on idle + idle_minutes | on command = a NAMED routine that runs only when "
        "the user says its name ('akşam modu: ışığı kıs, müzik aç, yarının takvimini oku' → add, kind prompt, on command, name 'akşam modu'; later 'akşam modunu çalıştır' → "
        "run_now with the name). You come with three: builtin briefing (your opening: news_topic, extra, news true/false), checkin (a word of your own: focuses, what it may be "
        "about) and news_watch (headlines on followed subjects). list = all, with ids; update = change one by id, name or builtin (enabled, when, text, the options above); "
        "remove = delete by id or name; run_now = do it now; quiet_hours = between 'HH:MM-HH:MM', when nothing unasked is said (empty: none). For a single reminder at a date and "
        "time the reminder tool also shows a notification of the system."),
    "parameters": {
        "type": "OBJECT",
        "properties": _fields(
            action=["add", "list", "update", "remove", "run_now", "quiet_hours"], id="STRING", builtin=["briefing", "checkin", "news_watch"], name="STRING",
            kind=["say", "prompt", "task"], text="STRING", at="STRING", time="STRING", days=("INTEGER",), monthly_day="INTEGER", repeat="STRING", every_minutes="INTEGER",
            between="STRING", on=["startup", "idle", "command"], idle_minutes="INTEGER", cooldown_minutes="INTEGER", enabled="BOOLEAN", quiet="BOOLEAN",
            deliver=["voice", "panel", "silent"], agent="STRING", minutes="INTEGER", news_topic="STRING", news="BOOLEAN", extra="STRING", focuses=("STRING",)),
        "required": ["action"],
    },
    "handler": routines,
}
