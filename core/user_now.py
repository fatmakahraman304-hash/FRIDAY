"""
[THE USER RIGHT NOW] — what FRIDAY knows about the user's moment when a conversation starts.

An assistant answers the person, not only the sentence. For that the model needs the moment: what hour it is for them,
how long they have been at it, what is due, what they last talked about. Everything here is measured or was written down
by the user; a fact that is not known is left out, never guessed. web/plan.js builds the same block on the phone.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from core.swallowed import note as _swallowed

RULE = ("Use this silently to shape what you say: the length, the tone, what you offer, what you leave out. Bring up at most one "
        "of these, only when it helps right now, in your own words; never read it out as a list, never mention that you were given it.")


def part_of_day(hour: int) -> str:
    for upto, name in ((5, "gece geç saat"), (11, "sabah"), (14, "öğle"), (18, "öğleden sonra"), (23, "akşam")):
        if hour < upto:
            return name
    return "gece"


def _span(minutes: float) -> str:
    m = int(minutes)
    return f"{m} dakika" if m < 60 else f"{m // 60} saat" if m < 48 * 60 else f"{m // 1440} gün"


def facts(memory: dict | None, now: datetime, *, worked_min: float = 0, reminders=(), last_spoke: float | None = None,
          jobs=()) -> list[str]:
    from core import deadlines as dl
    from plugins.todo_list import PREFIX as TODO
    out = [f"It is {part_of_day(now.hour)} for them ({now:%H:%M}, {dl.DAYS[now.weekday()]})."]
    if worked_min >= 60:
        out.append(f"At the computer for {_span(worked_min)} without a real break.")
    if last_spoke is not None and now.timestamp() - last_spoke >= 6 * 3600:
        out.append(f"You last talked {_span((now.timestamp() - last_spoke) / 60)} ago.")
    soon = [(n, d) for n, d in dl.entries(memory) if -3 <= (d - now.date()).days <= 14][:4]
    if soon:
        out.append("Hand-ins: " + "; ".join(f"{n} — {dl.say_day(d)}, {dl.left(d, now.date())}" for n, d in soon) + ".")
    ahead = sorted((float(r.get("due") or 0) / 1000, str(r.get("text") or "")) for r in reminders if not r.get("cancelled"))
    ahead = [(t, x) for t, x in ahead if now.timestamp() < t < (now + timedelta(hours=18)).timestamp() and x][:3]
    if ahead:
        out.append("Coming up: " + "; ".join(f"{datetime.fromtimestamp(t):%H:%M} {x[:80]}" for t, x in ahead) + ".")
    todos = [str(k)[len(TODO):] for k in ((memory or {}).get("notes") or {}) if str(k).startswith(TODO)]
    if todos:
        out.append(f"Open on their list ({len(todos)}): " + ", ".join(t[:60] for t in todos[-3:]) + ".")
    if jobs:
        out.append("Running for them now: " + ", ".join(str(j)[:60] for j in list(jobs)[:3]) + ".")
    return out


def calendar_facts(today) -> list[str]:
    """A public holiday today or in the next three days, and what stands on the user's own work programmes today."""
    out = []
    try:
        from core import work_programme, workdays
        where = workdays.land()
        near = [h for h in workdays.next_ones(today, "", where, 2) if (h[1] - today).days <= 3]
        if near:
            name, a, b = near[0]
            when = "today" if a <= today else "tomorrow" if (a - today).days == 1 else f"in {(a - today).days} days"
            out.append(f"Public holiday {when}: {name}" + (f", until {b.day}.{b.month:02d}" if b > max(a, today) else "") + ".")
        for plan in list(work_programme.load().values())[:3]:
            rows = work_programme.days_of(plan)
            on = [r["name"] for r in rows if not r["done"] and r["begin"] <= today <= r["end"]]
            late = [r["name"] for r in rows if not r["done"] and r["end"] < today]
            if on or late:
                out.append(f"Work programme “{plan['name']}”: " + "; ".join(([f"now {', '.join(on[:3])}"] if on else []) + ([f"should be finished but not said so: {', '.join(late[:3])}"] if late else [])) + ".")
    except Exception as exc:
        _swallowed(exc)
    return out


def block(vigil=None) -> str:
    """The block for the session's instructions, from this computer's real state."""
    memory, reminders, last, running = {}, (), None, ()
    try:
        from memory.memory_manager import load_memory
        memory = load_memory()
    except Exception as exc:
        _swallowed(exc)
    try:
        from core import sync_hub
        reminders = list(sync_hub._state.get("reminders") or [])
        times = [sync_hub._ts(str(t.get("ts", ""))) for t in sync_hub._state.get("recent") or [] if t.get("role") == "user"]
        last = max((t for t in times if t), default=None)
    except Exception as exc:
        _swallowed(exc)
    try:
        from core import jobs
        running = [str(j.get("name") or "") for j in jobs.current()]
    except Exception as exc:
        _swallowed(exc)
    worked = 0.0
    if vigil is not None and vigil.last_active is not None and time.monotonic() - vigil.last_active < 20 * 60:
        worked = vigil.stretch(time.monotonic()) / 60
    rows = facts(memory, datetime.now(), worked_min=worked, reminders=reminders, last_spoke=last, jobs=[j for j in running if j])
    rows += calendar_facts(datetime.now().date())
    return "\n[THE USER RIGHT NOW]\n" + "\n".join("- " + r for r in rows) + "\n" + RULE + "\n"
