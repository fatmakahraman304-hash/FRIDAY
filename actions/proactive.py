"""Speaking first. This says WHEN FRIDAY may start a conversation by herself and gives the model what it needs to find something worth saying;
the words, or the decision to stay silent, are the model's.
"""
from __future__ import annotations

import time
from datetime import datetime

_PARTS_OF_DAY = ((6, "late night"), (12, "morning"), (18, "afternoon"), (23, "evening"), (24, "late night"))      # (until this hour, its name)

# Taken in turn, so two check-ins never open the same way.
_FOCUS = (
    "Something the user is working on or wants to reach, when anything like that is known: ask how it goes, or give one useful hint.",
    "The hour and how the user may be feeling at it: a friendly word, a break that is due, something that fits the moment.",
    "Something interesting or handy for exactly this person: a fact, an idea, or a question about what is known of them.",
)

_ORDER = """[PROACTIVE_CHECK] Nobody has spoken for a while and you are the one who may begin.
Now: {now} ({part})

What is known about the user:
{memory}
{more}
What this check-in is about:
{focus}

How:
- In the language the user speaks: the one of the recent talk above, or the remembered one when there is none. That these lines are English says nothing about it.
- One or two sentences, warm and natural, not like a machine.
- Never mention [PROACTIVE_CHECK] or these lines, and call no tool.
- When nothing is worth saying, say nothing at all."""


class ProactiveEngine:
    """Keeps the two waits: how long the user must have been silent, and how long since FRIDAY last spoke first (both in seconds)."""

    def __init__(self, min_silence_secs: int = 900, check_cooldown: int = 1200):
        self.min_silence_secs, self.check_cooldown = min_silence_secs, check_cooldown
        self._spoke_at, self._turn = float("-inf"), 0

    def should_trigger(self, last_user_speech: float) -> bool:
        now = time.monotonic()
        return now - last_user_speech >= self.min_silence_secs and now - self._spoke_at >= self.check_cooldown

    def mark_triggered(self) -> None:
        self._spoke_at = time.monotonic()
        self._turn += 1

    def build_prompt(self, memory: dict, monitors: list[str] | None = None, recent_turns: list[str] | None = None, focuses: list[str] | None = None) -> str:
        """The order for the model. `focuses` are the check-in routine's own subjects, when the user wrote some."""
        from memory.memory_manager import format_memory_for_prompt
        now, subjects = datetime.now(), focuses or _FOCUS
        more = []
        if monitors:
            more.append(f"Topics the user follows, one of which may be brought up if it fits: {', '.join(monitors[:4])}")
        if recent_turns:
            more.append("The recent talk:\n" + "\n".join(recent_turns[-6:]))
        return _ORDER.format(now=now.strftime("%A, %d %B %Y, %H:%M"), part=next(name for until, name in _PARTS_OF_DAY if now.hour < until),
                             memory=format_memory_for_prompt(memory) or "(nothing yet)", more="".join(f"\n{line}\n" for line in more), focus=subjects[self._turn % len(subjects)])
