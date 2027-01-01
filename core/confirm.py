"""Asking the user before something that cannot be taken back. (What can be taken back is done at once: core/undo.py.)

The answer never comes from the model. A tool hands the work itself to `request`; the question goes up on the screen and the tool answers at once, so she can go on
talking. Only the user's press, or for everyday things his own spoken "evet" (`hear`), carries the work out, on a thread of its own. Money, installing, switching the
computer off, releases and raw mouse and keyboard moves always want the press; a "hayır" counts everywhere.
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from core import outcome
from core.swallowed import note as _swallowed

TIMEOUT_SECONDS = 90.0                           # a question nobody answers goes away: time to look for the screen, but no live button left for the day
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
    """The question on the screen and what a yes will run."""
    token: str
    key: str                      # of two with the same key the later one takes the earlier one's place
    title: str
    detail: str
    run: Callable[[], str]
    at: float                     # when it was asked
    decision: Optional[Decision] = None
    waited: bool = False          # an agent in the middle of its work asked: its own report comes later
    spoken: bool = True           # may a spoken "evet" answer it? never for money or secrets (core/action_risk.py)


_pending: Optional[_Pending] = None              # one question at a time
_last: Optional[Decision] = None
_lock = threading.Lock()

# The window's side, given once at the start by main.py: put the question up (title, detail, token), take it down, write a line, tell what came of a yes.
_show_cb: Optional[Callable[[str, str, str], None]] = None
_hide_cb: Optional[Callable[[], None]] = None
_log_cb: Optional[Callable[[str], None]] = None
_done_cb: Optional[Callable[[str, str, str], None]] = None


def bind(show, hide, log=None, done=None) -> None:
    global _show_cb, _hide_cb, _log_cb, _done_cb
    _show_cb, _hide_cb, _log_cb, _done_cb = show, hide, log, done


def _call(window, *said) -> None:
    """Something of the window's; a fault there does not change what was decided here."""
    if window is not None:
        try:
            window(*said)
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)


def _log(line: str) -> None:
    _call(_log_cb, line)


def _take_down() -> None:
    _call(_hide_cb)


def _open() -> Optional[_Pending]:
    """The question that still waits (hold _lock)."""
    return _pending if _pending is not None and time.monotonic() - _pending.at <= TIMEOUT_SECONDS else None


# Spoken "evet" is enough for the owner's own notes and for what goes to the recycle bin. Power, programs, packages, outside apps,
# permissions and money stay a press.
VOICE_KEYS = ("send_message", "delete-file", "web_agent", "screen_agent", "boundary:", "flashcards", "file_tidy", "memory_delete", "meeting_discard")
_YES = re.compile(r"^(evet|onayliyorum|onayla|tamam onayliyorum)( (gonder|sil|yap|kaldir|yukle|teslim et|onayliyorum|"
                  r"gonderebilirsin|silebilirsin|yapabilirsin))?( (friday|lutfen))?$|"
                  r"^(gonder|sil) (gitsin|onayliyorum)$|^yes( do it| send it| delete it)?$")
_NO = re.compile(r"^(hayir|yok|iptal|vazgec|vazgectim|dur|no|cancel)( (gonderme|silme|yapma|yukleme|teslim etme|kalsin|"
                 r"istemiyorum|iptal|iptal et|vazgectim))?( friday)?$|^(gonderme|silme|yapma|iptal et|onaylamiyorum)$")


def _by_voice(p: "_Pending") -> bool:
    from core import full_authority
    return p.spoken and p.key.startswith(VOICE_KEYS) and not full_authority.money(f"{p.title} {p.detail}")


def hear(text: str, said_at: float | None = None) -> str:
    """The user's own words while a question waits: 'yes', 'no', or '' when they were neither.

    `said_at` (time.monotonic) is when they began to speak; words from before the question are no answer to it."""
    with _lock:
        p = _open()
    if p is None or (said_at is not None and said_at < p.at):
        return ""
    from core.intent import _norm
    words = " ".join(re.sub(r"[.,!?…]+", " ", _norm(text)).split())
    answer = "no" if _NO.match(words) else "yes" if _YES.match(words) and _by_voice(p) else ""
    if answer:
        _take_down()
        _log(f"SYS: {'Onayladın' if answer == 'yes' else 'Reddettin'} (söyleyerek) — {p.title}")
        resolve(answer == "yes", p.token, heard=said_at is not None)
    return answer


REFUSED = "NOT DONE: the user pressed no."
AUTO = "[TAM_YETKI]"
AUDIT = "[DENETIM]"
PENDING = "[CONFIRMATION_PENDING]"


def told(title: str, result) -> str:
    """What the conversation is given once a question was answered: enough of the result to answer from, still marked as data."""
    text = str(result or "")
    if text == REFUSED:
        return f"[CONFIRMED_DONE] The user said no on the screen to '{title}'. Nothing was done. Say only that you left it, in two or three words."
    text = outcome.clip(text, TOLD_MOST)
    return (f"[CONFIRMED_DONE] The user approved '{title}' and it was carried out. Result:\n{text}\n"
            "Tell them in one or two natural sentences what came of it. When it holds what they asked for, answer from it; when it was one step of "
            "a larger request, go on with the rest. Never say it worked when the result says it did not.")


TOLD_MOST = 3000


def started(answer: str) -> bool:
    """Did request() either put the question up or (Tam Yetki) do it already?"""
    return str(answer or "").startswith((PENDING, AUTO))


# ── asking ───────────────────────────────────────────────────────────────────
def _for_the_audit(key: str, title: str, detail: str, run, risk) -> str | None:
    """The system audit asks nobody: its own test things are a yes, everything else a no. None when it is not the audit that asks."""
    try:
        from core import audit_mode
        if not (audit_mode.on_audit_thread() or audit_mode.is_audit_thing(key, detail)):
            return None
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        return None
    yes, why = audit_mode.decide(key, title, detail, risk=risk)
    audit_mode._note(f"{title}: {'evet' if yes else 'hayır'} ({why})")
    _log(f"SYS: Denetim — {'onay sormadan' if yes else 'yapılmadı'}: {title} ({why})")
    if not yes:
        return f"{AUDIT} Denetim sırasında yapılmadı: {title} ({why}). Hiçbir şey değişmedi."
    try:
        return f"{AUTO} Denetim kendi deneme işini onaylayıp yaptı: {title}. Sonuç: {outcome.result_text(key, run())}"
    except Exception as exc:                     # noqa: BLE001
        return f"{AUDIT} '{title}' denendi ama olmadı: {exc}"


def _already_allowed(key: str, title: str, detail: str, run, risk) -> str | None:
    """Tam Yetki, or an order from the owner's own phone: the yes was given beforehand. None when it must be asked."""
    try:
        from core import full_authority
        if not full_authority.allows(key, title, detail, risk=risk):
            return None
        always = full_authority.enabled()
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        return None
    _log(f"SYS: {'Tam Yetki' if always else 'Telefondan istedin'} — onay beklemeden: {title}")
    try:
        result = outcome.result_text(key, run())
    except Exception as exc:                     # noqa: BLE001
        _log(f"ERR: {title} failed — {exc}")
        return f"{AUTO} '{title}' Tam Yetki ile denendi ama olmadı: {exc}"
    return (f"{AUTO} {'Tam Yetki açık' if always else 'Kullanıcı telefondan istedi'}, onay sormadan yaptım: {title}. Sonuç: {result} "
            "Kullanıcıya kısaca ne yapıldığını söyle.")


def _why_asked(key: str, title: str, detail: str, risk) -> str:
    """The owner sees why it is asked although Tam Yetki is on."""
    try:
        from core import provenance
        return provenance.doubt(key, title, detail, risk=risk)
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        return ""


def request(key: str, title: str, detail: str, run: Callable[[], str], risk=None, waited: bool = False) -> str:
    """Let `run` wait for the user's yes, and give back what the model is to say meanwhile. Where the yes was given beforehand it runs here and now.

    `risk` (core.action_risk.Risk): what the move could do, worked out by the asking agent from the move itself. Tam Yetki and the system audit decide by it, not
    by the wording of `detail`. `waited`: the asker stands by for the answer and tells the rest itself (ask_and_wait)."""
    global _pending, _last
    from core import hold
    if (answer := _for_the_audit(key, title, detail, run, risk)) is not None:
        return answer
    if hold.on() and key not in ("release-approval", "full-authority"):          # these two are pressed by the owner on the screen
        return hold.refuse(key) or f"NOT EXECUTED: held by 'acil dur': {title}"
    if (answer := _already_allowed(key, title, detail, run, risk)) is not None:
        return answer
    if _show_cb is None:
        return f"'{title}' needs the user's yes and there is no window to ask in, so it was not done."
    why = _why_asked(key, title, detail, risk)
    with _lock:
        if _open() is not None:
            return "On the HUD another request already awaits the user's decision. Nothing else was started."
        asked = Decision(uuid.uuid4().hex, key, title, detail)
        mine = _Pending(asked.token, key, title, detail, run, time.monotonic(), asked, waited, risk is None or risk.auto_ok)
        _pending, _last = mine, asked
    try:
        _show_cb(title, f"⚠ {why}\n{detail}" if why else detail, asked.token)
    except Exception as exc:                     # noqa: BLE001
        with _lock:
            if _pending is mine:
                _pending = None
        return f"NOT DONE: the question could not be put on the screen: {exc}."
    _log(f"SYS: Onay bekliyor — {title}")
    return (f"{PENDING} A question stands on the screen: {title}. Ask the user for it in ONE short sentence in their own language, and that they answer it on the HUD. "
            "It is not done; do not say that it is."
            + (" They may also answer out loud with a plain 'evet' or 'hayır'; ask it as a yes/no question that names what will be deleted or sent and to whom."
               if _by_voice(mine) else ""))


# ── the answer ───────────────────────────────────────────────────────────────
# These tell the result themselves, or only open a door for a job that will. For everything else the answer went to the
# log alone: "takvimimde ne var" was approved, the appointments came, and FRIDAY said nothing.
QUIET_KEYS = ("send_message", "whatsapp", "telegram", "instagram", "messenger", "dev-agent-run", "video-engine", "camera_scan", "realtime_", "chrome-pairing", "monitor_fixture")


def _tell(p: "_Pending", result: str) -> None:
    if not p.waited and not p.key.startswith(QUIET_KEYS):
        _call(_done_cb, p.key, p.title, result)


def _carry_out(p: _Pending) -> None:
    try:
        result = outcome.result_text(p.key, p.run())
        _log(f"SYS: Onaylandı — {p.title}. {result}")
    except Exception as exc:                     # noqa: BLE001
        result = f"failed: {exc}"
        _log(f"ERR: {p.title} failed — {exc}")
    _tell(p, result)


def resolve(accepted: bool, token: str, heard: bool = False) -> None:
    """The user's answer to the question with this token; an answer to any other is no answer. `heard`: it was spoken, so the conversation knows it already.
    The work runs on a thread of its own, since the button is pressed on the window's."""
    global _pending
    with _lock:
        p = _pending
        if p is None or p.token != token:
            return
        state = EXPIRED if _open() is None else APPROVED if accepted else REJECTED
        if p.decision is not None:               # the answer first, then the question goes away
            p.decision.settle(state)
        _pending = None
    if state == APPROVED:
        threading.Thread(target=_carry_out, args=(p,), name=f"confirm-{p.key}", daemon=True).start()
        return
    _log(f"SYS: {'Onayın süresi doldu' if state == EXPIRED else 'Vazgeçildi'} — {p.title}")
    if state == REJECTED and not heard:
        _tell(p, REFUSED)


def waiting() -> tuple[str, str, str] | None:
    """(token, title, detail) of the question on the screen, for a second place that shows it (gui/skydive.py)."""
    with _lock:
        p = _open()
    return (p.token, p.title, p.detail) if p else None


def pending_title() -> str:
    """The question on the screen, "" when there is none."""
    return (waiting() or ("", "", ""))[1]


def press(accepted: bool, token: str) -> None:
    """The owner pressed the answer in that second place: the banner goes away and the answer counts as his press."""
    with _lock:
        if _pending is None or _pending.token != token:
            return
    _take_down()
    resolve(accepted, token)


def reject() -> bool:
    """Answer a waiting question with no and take it down (core/hold.py). True when there was one."""
    with _lock:
        p = _pending
    if p is None:
        return False
    _take_down()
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
        _take_down()
    return ok
