"""Tam Yetki — the owner's standing yes.

When the owner switches it on (only with the switch in FRIDAY's window), every
question FRIDAY would otherwise put on the HUD is answered "yes" at once: the
irreversible actions behind core/confirm.py, the screen agent's risky moves,
the coding agent running what it wrote, installing FRIDAY's own packages,
learned tools waiting for review.

What it never covers, and why
    Anything FRIDAY reads — a web page, an email, a document — can carry hidden
    instructions. With Tam Yetki on, such text could make FRIDAY act without the
    owner seeing it first. So a small set stays the owner's decision even then:
      * paying, buying, ordering, transferring money;
      * typing passwords, card numbers, one-time codes (the screen agent leaves
        those to the owner in every mode);
      * approving a signed FRIDAY release (core/release_approval.py; always a
        click in the window that lists the changes);
      * switching Tam Yetki on — only the switch does that, never a tool, a
        voice command or a page. Switching it OFF is allowed from anywhere.
    Deleting goes to the Recycle Bin, never past it (the agent turns
    shift+delete into delete), so a deletion can still be undone.

The state is kept in the settings (`full_authority`), so it survives a restart,
and the HUD shows a red "TAM YETKİ" mark while it is on.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import re
import threading
import time

KEY = "full_authority"
MONEY = re.compile(
    r"\b(öde|ödeme|ödemeyi|ödeyin|satın|satin|sipariş|siparis|sepete|checkout|purchase|buy|pay|payment|"
    r"bağış|bagis|donate|transfer|havale|eft|iban|kart\w*|card|abone ol|subscribe|kirala|rent|"
    r"fatura öde|bahis|bet)\b", re.I)
_state = {"on": None, "since": 0.0}
_lock = threading.Lock()
_listeners: list = []


def _read() -> bool:
    try:
        from memory.config_manager import read_config
        return bool(read_config().get(KEY))
    except Exception as e:
        _swallowed(e)
        return False


def enabled() -> bool:
    with _lock:
        if _state["on"] is None:
            _state["on"] = _read()
        return bool(_state["on"])


def _write(on: bool) -> None:
    try:
        from memory.config_manager import update_config
        update_config(**{KEY: bool(on)})
    except Exception as e:
        _swallowed(e)
    with _lock:
        _state["on"] = bool(on)
        _state["since"] = time.time() if on else 0.0
    for fn in list(_listeners):
        try:
            fn(bool(on))
        except Exception as e:
            _swallowed(e)


def set_from_switch(on: bool) -> None:
    """The ONLY way to switch it on: the switch in FRIDAY's window (gui/)."""
    _write(on)
    try:
        from core import activity
        activity.record("security", "Tam Yetki açıldı" if on else "Tam Yetki kapatıldı", "warn" if on else "info")
    except Exception as e:
        _swallowed(e)


def turn_off() -> None:
    """Anyone may switch it off: a voice command, a tool, the phone."""
    if enabled():
        _write(False)


def on_change(fn) -> None:
    _listeners.append(fn)


def money(text: str) -> bool:
    return bool(MONEY.search(str(text or "")))


_suspended = [0]


class suspended:
    """While FRIDAY tests itself, every question goes to the HUD as usual: the
    audit relies on the gate stopping (for example) a test shutdown."""

    def __enter__(self):
        with _lock:
            _suspended[0] += 1
        return self

    def __exit__(self, *exc):
        with _lock:
            _suspended[0] -= 1
        return False


def allows(key: str, *texts: str) -> bool:
    """Should this question be answered 'yes' without asking? Never for money."""
    if _suspended[0] > 0 or not enabled():
        return False
    if str(key) in ("release-approval", "full-authority"):
        return False
    return not money(" ".join(str(t or "") for t in texts))
