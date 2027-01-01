"""The routines of this computer: where they lie, the three FRIDAY comes with, and the one engine that runs them.

    opening     what she says when she starts (off when the morning brief is off in the settings)
    check-in    a word of her own when the user has been silent for a quarter of an hour
    news watch  the followed subjects, every half hour

The user can move, change or switch them off like any other, but not delete them.
"""
from __future__ import annotations

import threading
from pathlib import Path

_lock = threading.Lock()
_engine = None

DEFAULT_FOCUSES = [                                            # what a check-in may be about, in turn; the user can change them
    "What the user is working on or wants to reach, if you know of it: ask how it is going, or give a tip that fits.",
    "How the user is and what time of day it is: a warm word, a break that is due, something for this hour.",
    "Something truly interesting or useful for this person: a fact, a suggestion or a question.",
]


def routines_path() -> Path:
    return Path(__file__).resolve().parents[2] / "memory" / "routines.json"


def seed_defaults(engine, brief_enabled: bool) -> None:
    """The three of her own, once; whoever has them already keeps them as they are."""
    if engine.seeded:
        return
    for builtin, more in {
        "briefing": {"name": "Opening briefing", "trigger": {"type": "startup"}, "enabled": bool(brief_enabled),
                     "options": {"news": True, "news_topic": "top world news today", "extra": ""}},
        "checkin": {"name": "Check-in", "trigger": {"type": "idle", "minutes": 15, "cooldown": 20}, "quiet": True, "options": {"focuses": list(DEFAULT_FOCUSES)}},
        "news_watch": {"name": "News watch", "trigger": {"type": "time", "rule": {"type": "interval", "minutes": 30, "start": "00:00", "end": "23:59"}}, "quiet": True},
    }.items():
        if engine.find_builtin(builtin) is None:
            engine.add(kind="builtin", builtin=builtin, system=True, **more)
    engine.mark_seeded()


def attach(host, log=print):
    """The engine, started with this host; when it runs already the new host takes over."""
    global _engine
    with _lock:
        if _engine is not None:
            _engine.host = host
            return _engine
        from core.routines.engine import RoutineEngine
        from memory.config_manager import get_brief_enabled
        starting = RoutineEngine(routines_path(), host, log=log, autostart=False)
        seed_defaults(starting, get_brief_enabled())
        starting.start()
        _engine = starting
        return _engine


def engine():
    """The one that runs, None before `attach`."""
    return _engine


# ── the switch for the morning brief in the window, and its routine, tell the same ──
def set_builtin_enabled(name: str, enabled: bool) -> None:
    routine = _engine.find_builtin(name) if _engine else None
    if routine and routine["enabled"] != bool(enabled):
        _engine.update(routine["id"], enabled=bool(enabled))


def mirror_brief_switch(enabled: bool) -> None:
    """The routine was switched; the button in the window follows."""
    from memory import config_manager
    config_manager.save_brief_enabled(bool(enabled))


class CallbackHost:
    """What the engine needs of the program, made of functions of main.py."""

    def __init__(self, ready, idle_seconds, say, prompt, builtin, log):
        vars(self).update(ready=ready, idle_seconds=idle_seconds, say=say, prompt=prompt, builtin=builtin, log=log)

    def start_task(self, text, agent, minutes, deliver):
        from core.tasks import desktop as tasks
        tasks.ensure().start(text, agent=agent, minutes=minutes, deliver=deliver, origin="routine")
