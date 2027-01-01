"""An empty plugin. Copy it under a new name without the underscore in front, fill in PLUGIN and run(); FRIDAY finds it at the next start.

A question for a model goes through core.gemini, never through a client of its own: there it has a time limit, another model when the first is out of quota, and the
services the user has connected.

    from core import gemini
    short = gemini.text("…", tier=gemini.FAST)
    long = gemini.text("…", tier=gemini.SMART, timeout_ms=60_000)
    data = gemini.as_json("… answer as JSON …")
"""
from __future__ import annotations

PLUGIN = {
    "name": "my_plugin",                         # its own, in letters, digits and _
    "description": "What it does and with which words the user asks for it, in one or two sentences; also which tool to use instead when another is near.",
    "parameters": {"type": "OBJECT", "required": [], "properties": {
        "what": {"type": "STRING", "description": "What this field means"},
    }},
}


def run(parameters: dict, player=None) -> str:
    """The answer is read by the model, which tells the user: facts, short. A fault is told the same way ("status=failed …"), with its reason.
    `player` is the window, or None: player.write_log("…") writes a line in the conversation."""
    what = str(parameters.get("what") or "").strip()
    if not what:
        return "status=ask Which one? Ask the user."
    if player:
        player.write_log(f"FRIDAY: {what}")
    return f"status=done {what}"
