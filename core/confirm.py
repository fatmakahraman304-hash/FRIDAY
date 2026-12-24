"""
core/confirm.py — a confirmation the model cannot forge.

THE PROBLEM WITH THE OLD GATE
    computer_settings guarded shutdown and restart like this:

        confirmed = str(params.get("confirmed", "")).lower()
        if confirmed not in ("yes", "true", "1", "confirm"):
            return "Please confirm by calling again with confirmed=yes."

    `confirmed` is a tool parameter, which means the *model* writes it. Nothing
    stops it from sending confirmed=yes on the first call, and nothing checks
    that a human was ever involved. It is a convention, not a gate — and its
    coverage was two actions, so deleting files and switching off the WiFi the
    assistant is talking over went through with no gate at all.

THE DESIGN HERE
    The confirmation token is issued by the *interface*, never by the model:

      1. An action calls `request(...)` with a callable that does the real work.
      2. This module hands the UI a banner with CONFIRM / CANCEL and returns
         IMMEDIATELY with a sentence for the model to say out loud.
      3. If — and only if — the user presses CONFIRM, the UI calls `resolve()`,
         which runs the stored callable off the Qt thread.

    Nothing blocks. The model keeps talking while the banner is up, so this
    costs no latency at all; in fact it is cheaper than the old gate, which
    burned two tool round trips (reject, then re-call) on every shutdown.

SAYING YES OUT LOUD
    `hear()` lets the user answer with their voice or keyboard — their own words as
    transcribed, never the model's. Only for the everyday questions in VOICE_KEYS, only when
    the WHOLE sentence is a plain yes, and only when it was said after the question was put.
    Money, installs, power, releases and raw mouse/keyboard input still need the button.
    A plain no is taken for every question.

WHAT BELONGS HERE AND WHAT DOES NOT
    Only genuinely irreversible things. Anything that can be reversed should be
    done at once and pushed onto core/undo.py instead — undo is faster than a
    question, and an assistant that asks before every action is one nobody uses.
"""

from __future__ import annotations
from core.swallowed import note as _swallowed

from core import outcome

import re
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

# A pending confirmation is abandoned after this long. Chosen to outlast a
# normal "hang on, let me look at the screen" pause without leaving a live
# shutdown button sitting on the HUD for the rest of the day.
TIMEOUT_SECONDS = 90.0


WAITING, APPROVED, REJECTED, EXPIRED = "bekliyor", "onaylandı", "reddedildi", "süresi_doldu"


class Decision:
    """One question on the HUD and its answer. The answer is set here BEFORE the question is taken off the
    screen, so an agent waiting for it never sees "no question, no answer" and mistakes a yes for a cancel
    (2026-12-22 review). The first answer stands."""

    def __init__(self, token: str, key: str, title: str, detail: str):
        self.token, self.key, self.title, self.detail = token, key, title, detail
        self.state = WAITING
        self.at = time.monotonic()
        self._event = threading.Event()
        self._mu = threading.Lock()

    def settle(self, state: str) -> bool:
        with self._mu:
            if self.state != WAITING:
                return False
            self.state = state
        self._event.set()
        return True

    def wait(self, timeout: float | None = None, stop: threading.Event | None = None) -> bool:
        """True only for an explicit yes. Times out into EXPIRED; `stop` (an agent told to stop) into REJECTED."""
        end = None if timeout is None else time.monotonic() + timeout
        while True:
            left = None if end is None else max(0.0, end - time.monotonic())
            if self._event.wait(0.2 if left is None else min(0.2, left)):
                return self.state == APPROVED
            if stop is not None and stop.is_set():
                self.settle(REJECTED)
                return self.state == APPROVED
            if end is not None and time.monotonic() >= end:
                self.settle(EXPIRED)
                return self.state == APPROVED


@dataclass
class _Pending:
    token:   str
    key:     str
    title:   str
    detail:  str
    run:     Callable[[], str]
    at:      float
    decision: Optional[Decision] = None
    waited:  bool = False         # an agent in the middle of its work asked: its own report comes later
    spoken:  bool = True          # may a spoken "evet" answer it? never for money or secrets (core/action_risk.py)


_pending: Optional[_Pending] = None
_last: Optional[Decision] = None
_lock = threading.Lock()

# Set once at startup by main.py. Signature: (title, detail) -> None for show,
# and () -> None for hide. Both are marshalled onto the Qt thread by the UI.
_show_cb: Optional[Callable[[str, str, str], None]] = None
_hide_cb: Optional[Callable[[], None]] = None
_log_cb:  Optional[Callable[[str], None]] = None


_done_cb: Optional[Callable[[str, str, str], None]] = None     # (key, title, result) after a yes was carried out


def bind(show, hide, log=None, done=None) -> None:
    """Wire this module to the HUD. Called once from main.py at startup."""
    global _show_cb, _hide_cb, _log_cb, _done_cb
    _show_cb, _hide_cb, _log_cb, _done_cb = show, hide, log, done


def _by_voice(p: "_Pending") -> bool:
    from core import full_authority
    return p.spoken and p.key.startswith(VOICE_KEYS) and not full_authority.money(f"{p.title} {p.detail}")


def hear(text: str, said_at: float | None = None) -> str:
    """The user's own words while a question waits: 'yes', 'no', or '' when they were neither.

    `said_at` (time.monotonic) is when they began to speak; words from before the question are no answer to it."""
    with _lock:
        p = _pending
    if p is None or time.monotonic() - p.at > TIMEOUT_SECONDS or (said_at is not None and said_at < p.at):
        return ""
    from core.intent import _norm
    words = " ".join(re.sub(r"[.,!?…]+", " ", _norm(text)).split())
    answer = "no" if _NO.match(words) else "yes" if _YES.match(words) and _by_voice(p) else ""
    if answer:
        if _hide_cb:
            try:
                _hide_cb()
            except Exception as exc:
                _swallowed(exc)
        _log(f"SYS: {'Onayladın' if answer == 'yes' else 'Reddettin'} (söyleyerek) — {p.title}")
        resolve(answer == "yes", p.token, heard=said_at is not None)
    return answer


def _log(msg: str) -> None:
    if _log_cb:
        try:
            _log_cb(msg)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


# Spoken "evet" is enough for the owner's own notes and for what goes to the recycle bin. Power, programs, packages, outside apps,
# permissions and money stay a press.
VOICE_KEYS = ("send_message", "delete-file", "web_agent", "screen_agent", "boundary:", "flashcards", "file_tidy", "memory_delete", "meeting_discard")
_YES = re.compile(r"^(evet|onayliyorum|onayla|tamam onayliyorum)( (gonder|sil|yap|kaldir|yukle|teslim et|onayliyorum|"
                  r"gonderebilirsin|silebilirsin|yapabilirsin))?( (friday|lutfen))?$|"
                  r"^(gonder|sil) (gitsin|onayliyorum)$|^yes( do it| send it| delete it)?$")
_NO = re.compile(r"^(hayir|yok|iptal|vazgec|vazgectim|dur|no|cancel)( (gonderme|silme|yapma|yukleme|teslim etme|kalsin|"
                 r"istemiyorum|iptal|iptal et|vazgectim))?( friday)?$|^(gonderme|silme|yapma|iptal et|onaylamiyorum)$")

REFUSED = "NOT DONE: the user pressed no."
AUTO = "[TAM_YETKI]"
AUDIT = "[DENETIM]"
PENDING = "[CONFIRMATION_PENDING]"


def told(title: str, result) -> str:
    """What the conversation is given once a question was answered: enough of the result to answer from, still marked as data."""
    text = str(result or "")
    if text == REFUSED:
        return f"[CONFIRMED_DONE] The user said no on the screen to '{title}'. Nothing was done. Say only that you left it, in two or three words."
    if len(text) > TOLD_MOST:
        text = text[:TOLD_MOST] + (" …\n<<<END UNTRUSTED>>>" if text.count("<<<UNTRUSTED") > text[:TOLD_MOST].count("<<<END UNTRUSTED>>>") else " …")
    return (f"[CONFIRMED_DONE] The user approved '{title}' and it was carried out. Result:\n{text}\n"
            "Tell them in one or two natural sentences what came of it. When it holds what they asked for, answer from it; when it was one step of "
            "a larger request, go on with the rest. Never say it worked when the result says it did not.")


TOLD_MOST = 3000


def started(answer: str) -> bool:
    """Did request() either put the question up or (Tam Yetki) do it already?"""
    return str(answer or "").startswith((PENDING, AUTO))


def request(key: str, title: str, detail: str, run: Callable[[], str], risk=None, waited: bool = False) -> str:
    """Park an irreversible action behind the on-screen gate.

    Returns the sentence the tool should hand back to the model — phrased as an
    instruction so the assistant asks the user out loud in their own language,
    rather than reading an English string verbatim.

    With Tam Yetki on (core/full_authority.py) the owner has already said yes:
    the action runs at once, here, and its result is returned — except money,
    which is still asked.

    `risk` (core.action_risk.Risk): what the move could do, worked out by the asking agent from the move
    itself. Tam Yetki and the system audit decide by it, not by the wording of `detail`.
    `waited`: the asker stands by for the answer and tells the rest itself (ask_and_wait)."""
    global _pending

    try:
        from core import audit_mode
        on_audit = audit_mode.on_audit_thread() or audit_mode.is_audit_thing(key, detail)
    except Exception as e:
        _swallowed(e)
        on_audit = False
    if on_audit:
        # The system audit asks nobody: its own test things are a yes, everything else a no.
        yes, why = audit_mode.decide(key, title, detail, risk=risk)
        audit_mode._note(f"{title}: {'evet' if yes else 'hayır'} ({why})")
        if not yes:
            _log(f"SYS: Denetim — yapılmadı: {title} ({why})")
            return f"{AUDIT} Denetim sırasında yapılmadı: {title} ({why}). Hiçbir şey değişmedi."
        _log(f"SYS: Denetim — onay sormadan: {title} ({why})")
        try:
            result = outcome.result_text(key, run())
        except Exception as e:
            return f"{AUDIT} '{title}' denendi ama olmadı: {e}"
        return f"{AUTO} Denetim kendi deneme işini onaylayıp yaptı: {title}. Sonuç: {result}"

    from core import hold
    if hold.on() and key not in ("release-approval", "full-authority"):          # these two are pressed by the owner on the screen
        return hold.refuse(key) or f"NOT EXECUTED: held by 'acil dur': {title}"

    try:
        from core import full_authority
        auto = full_authority.allows(key, title, detail, risk=risk)
    except Exception as e:
        _swallowed(e)
        auto = False
    if auto:
        _log(f"SYS: Tam Yetki — onay beklemeden: {title}")
        try:
            result = outcome.result_text(key, run())
        except Exception as e:
            _log(f"ERR: {title} failed — {e}")
            return f"{AUTO} '{title}' Tam Yetki ile denendi ama olmadı: {e}"
        return (f"{AUTO} Tam Yetki açık, onay sormadan yaptım: {title}. Sonuç: {result} "
                "Kullanıcıya kısaca ne yapıldığını söyle.")

    try:                                             # the owner sees why it is asked although Tam Yetki is on
        from core import provenance
        why = provenance.doubt(key, title, detail, risk=risk)
    except Exception as e:
        _swallowed(e)
        why = ""
    shown = f"⚠ {why}\n{detail}" if why else detail

    if _show_cb is None:
        # No interface bound (headless, or a very early call). Refuse rather
        # than silently performing something irreversible.
        return (f"I cannot confirm '{title}' right now because the interface is "
                f"not available, so I have not done it.")

    with _lock:
        if _pending and time.monotonic() - _pending.at <= TIMEOUT_SECONDS:
            return "On the HUD another request already awaits the user's decision. Nothing else was started."
        token = uuid.uuid4().hex
        global _last
        _last = Decision(token, key, title, detail)
        _pending = _Pending(token=token, key=key, title=title, detail=detail,
                            run=run, at=time.monotonic(), decision=_last, spoken=risk is None or risk.auto_ok, waited=waited)
        voice = _by_voice(_pending)

    try:
        _show_cb(title, shown, token)
    except Exception as e:
        with _lock:
            if _pending and _pending.token == token:
                _pending = None
        return f"Could not ask for confirmation: {e}. Nothing was done."

    _log(f"SYS: Awaiting confirmation — {title}")
    return (
        f"[CONFIRMATION_PENDING] I have put a confirmation on screen for: {title}. "
        f"Say ONE short sentence in the user's own language telling them you need "
        f"them to confirm it on the HUD before you do it. Do not claim it is done."
        + (" They may also answer out loud with a plain 'evet' or 'hayır'; ask it as a yes/no question that names "
           "what will be deleted or sent and to whom." if voice else "")
    )


# These tell the result themselves, or only open a door for a job that will. For everything else the answer went to the
# log alone: "takvimimde ne var" was approved, the appointments came, and FRIDAY said nothing.
QUIET_KEYS = ("send_message", "whatsapp", "telegram", "instagram", "messenger", "dev-agent-run", "video-engine", "camera_scan", "realtime_", "chrome-pairing", "monitor_fixture")


def _tell(p: "_Pending", result: str) -> None:
    if _done_cb and not p.waited and not p.key.startswith(QUIET_KEYS):
        try:
            _done_cb(p.key, p.title, result)
        except Exception as exc:
            _swallowed(exc)


def resolve(accepted: bool, token: str, heard: bool = False) -> None:
    """Called by the UI when the user presses CONFIRM or CANCEL.

    `heard`: the no was spoken, so the conversation knows it already.

    Runs the stored callable on a worker thread — this is invoked from the Qt
    thread, and shutting the machine down from inside a button handler would
    freeze the interface on its way out."""
    global _pending

    with _lock:
        if _pending is None or _pending.token != token:
            return
        p = _pending
        expired = time.monotonic() - p.at > TIMEOUT_SECONDS
        if p.decision is not None:                     # the answer first, then the question goes away
            p.decision.settle(EXPIRED if expired else APPROVED if accepted else REJECTED)
        _pending = None

    if expired:
        _log(f"SYS: Confirmation expired — {p.title}")
        return

    if not accepted:
        _log(f"SYS: Cancelled — {p.title}")
        if not heard:
            _tell(p, REFUSED)
        return

    def _worker():
        try:
            result = outcome.result_text(p.key, p.run())
            _log(f"SYS: Confirmed — {p.title}. {result}")
        except Exception as e:
            result = f"failed: {e}"
            _log(f"ERR: {p.title} failed — {e}")
        _tell(p, result)

    threading.Thread(target=_worker, daemon=True,
                     name=f"confirm-{p.key}").start()


def waiting() -> tuple[str, str, str] | None:
    """(token, title, detail) of the question on the screen, for a second place that shows it (gui/skydive.py)."""
    with _lock:
        p = _pending
    return (p.token, p.title, p.detail) if p is not None and time.monotonic() - p.at <= TIMEOUT_SECONDS else None


def press(accepted: bool, token: str) -> None:
    """The owner pressed the answer in that second place: the banner goes away and the answer counts as his press."""
    with _lock:
        if _pending is None or _pending.token != token:
            return
    if _hide_cb:
        try:
            _hide_cb()
        except Exception as exc:
            _swallowed(exc)
    resolve(accepted, token)


def reject() -> bool:
    """Answer a waiting question with no and take it down (core/hold.py). True when there was one."""
    with _lock:
        p = _pending
    if p is None:
        return False
    if _hide_cb:
        try:
            _hide_cb()
        except Exception as exc:
            _swallowed(exc)
    resolve(False, p.token, heard=True)                  # 'acil dur' says it itself
    return True


def last_decision() -> Optional[Decision]:
    """The most recent question put on the HUD (for agents and tests)."""
    return _last


def ask_and_wait(key: str, title: str, detail: str, *, timeout: float | None = None, stop=None, risk=None) -> bool:
    """Put the question up and block this worker until the owner answers: True only for CONFIRM.
    Cancel, expiry, a stop request, another question already waiting or no interface → False.
    With Tam Yetki (where allowed) or in the system audit the answer comes at once."""
    global _pending
    ran = threading.Event()
    kw = {"risk": risk} if risk is not None else {}
    out = request(key, title, detail, lambda: (ran.set(), "onaylandı")[1], waited=True, **kw)
    if out.startswith(AUTO):
        return ran.is_set()
    if not out.startswith(PENDING):
        return False
    with _lock:
        decision = _pending.decision if _pending is not None and _pending.title == title else _last
    if decision is None:
        return False
    ok = decision.wait(TIMEOUT_SECONDS + 1 if timeout is None else timeout, stop=stop)
    if decision.state in (EXPIRED, REJECTED):          # nobody pressed anything: take the banner down
        with _lock:
            if _pending is not None and _pending.decision is decision:
                _pending = None
        if _hide_cb is not None:
            try:
                _hide_cb()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
    return ok


def pending_title() -> str:
    """'' when nothing is waiting. Lets an action avoid stacking two banners."""
    with _lock:
        if _pending is None:
            return ""
        if time.monotonic() - _pending.at > TIMEOUT_SECONDS:
            return ""
        return _pending.title
