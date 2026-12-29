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
      * an act that seems to come from something FRIDAY read rather than from the
        owner's own words (core/provenance.py): it is asked, with the reason;
      * switching Tam Yetki on for good — only the switch does that, never a tool, a
        voice command or a page. Switching it OFF is allowed from anywhere.
    Deleting goes to the Recycle Bin, never past it (the agent turns
    shift+delete into delete), so a deletion can still be undone.

The state is kept in the settings (`full_authority`), so it survives a restart,
and the HUD shows a red "TAM YETKİ" mark while it is on.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import threading
import time

KEY = "full_authority"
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
    """Paying, buying, ordering … — the shared rules in core/action_risk.py (Turkish suffixes, İ/I)."""
    from core import action_risk
    return action_risk.money_text(text)



# ── what is said on the phone ──
# The owner is away from this window, so a question here waits for nobody: "ne dersem yapsın" (29.12.2026). His words, sent by his phone as his
# own (web/app.js ownWish: not when a page was read there after he spoke), are the yes for what they lead to — under the same limits as
# Tam Yetki. It ends when he speaks at this computer again, or by itself. The phone's switch is ⚙ › "Onay sormadan yap".
PHONE_S = 30 * 60.0
_phone = [float("-inf")]


def phone_said() -> None:
    _phone[0] = time.monotonic()


def by_phone() -> bool:
    from core import provenance
    return time.monotonic() - _phone[0] < PHONE_S and provenance._heard[0] <= _phone[0]


def standing() -> bool:
    """Is there a yes in advance: the switch, or the owner's words from his phone?"""
    return enabled() or by_phone()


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


def allows(key: str, *texts: str, risk=None) -> bool:
    """Should this question be answered 'yes' without asking? Never for money or secrets.

    `risk` (core.action_risk.Risk) is the structural answer the asking agent worked out from the move
    itself; when given it decides, so an explanatory sentence ("this input could pay …") neither
    blocks a harmless step nor lets a payment through. Without it the words decide."""
    if _suspended[0] > 0 or not standing():
        return False
    if str(key) in ("release-approval", "full-authority") or str(key).startswith("boundary:leak:"):
        return False
    from core import action_risk
    if risk is None:
        risk = action_risk.classify_text(*texts)
        structural = None
    else:
        structural = risk
    if not risk.auto_ok:
        return False
    from core import provenance                      # the standing yes covers the owner's wishes, not a page's
    return not provenance.doubt(str(key), *texts, risk=structural)
