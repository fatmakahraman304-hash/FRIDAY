"""What FRIDAY finds out by herself about a device the owner gave only the address of: which way it can be driven, and what usually
goes wrong with that model, so that the owner is not asked for a brand and not sent to look for an answer.

Its own words (names, page titles) and the web's are somebody else's: they go to the model as material, and only a known way, one
short step and a few short warnings come back. Nothing here is ever needed: without the internet or a model the answer is {}.
"""
from __future__ import annotations

import re

from core.swallowed import note as _swallowed

ONE_STEP = ("Return JSON: {\"way\": one of %s or \"\", \"step\": \"\", \"likely\": []}. way: how this exact device is controlled over the local network. "
            "step: ONE thing only its owner can do at the device (a button on the remote, a switch in its menu), in Turkish, under 200 characters, \"\" when nothing is needed. "
            "likely: at most 3 faults this model is known for when it is controlled over the network, each with its remedy, in Turkish, under 120 characters. "
            "Use only what the material says; never invent a menu name.")


def _line(text, most: int) -> str:
    text = re.sub(r"https?://\S+", "", str(text or ""))
    return re.sub(r"\s+", " ", re.sub(r"[<>{}\[\]|`]", " ", text)).strip()[:most]


def ask(device: str, trouble: str = "", ways: tuple = ()) -> dict:
    """{"way", "step", "likely"} for what is known of a device; {} when nothing could be found out."""
    device = _line(device, 160)
    if not device:
        return {}
    try:
        from actions.web_search import web_search
        from core import gemini
        from core.outcome import untrusted
        found = web_search({"query": f"{device} {trouble[:80] or 'local network control API'}".strip(), "mode": "search"})
        said = gemini.as_json([f"A device on the owner's home network: {untrusted('device', device)}\nTrouble so far: {untrusted('device', _line(trouble, 300)) if trouble else 'none yet'}\n"
                               f"Found on the web:\n{untrusted('web', str(found)[:9000])}\n\n" + ONE_STEP % list(ways)], tier=gemini.SMART, timeout_ms=40000)
    except Exception as exc:                                 # noqa: BLE001 - only ever a help
        _swallowed(exc)
        return {}
    if not isinstance(said, dict):
        return {}
    likely = said.get("likely") if isinstance(said.get("likely"), list) else []
    return {"way": said.get("way") if said.get("way") in ways else "", "step": _line(said.get("step"), 200), "likely": [x for x in (_line(t, 120) for t in likely[:3] if isinstance(t, str)) if x]}
