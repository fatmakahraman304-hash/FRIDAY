"""What FRIDAY does by herself when its moment comes: the routines on the disk, and the clock that looks after them.

    time     when the next moment of its rule (rules.py) has passed
    startup  once each time the program runs, as soon as she can speak
    idle     when the user has been silent for some minutes, and not again too soon
    command  only when the user says its name

What speaks needs her awake, connected and silent. Until then it waits, as long as it still makes sense (GRACE); after that it is left out, the log says
so, and its next moment counts. It is the same when the computer was off. In the quiet hours nothing that comes unasked is said; what the user has set for
a time is, because it was meant that way.

What the engine needs of the program is the `host`: ready(), idle_seconds(), say(text), prompt(text), builtin(name, options),
start_task(text, agent, minutes, deliver), log(text).
"""
from __future__ import annotations

import copy
import secrets
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.routines import rules as R

KINDS = ("say", "prompt", "task", "builtin")
GRACE = {"say": 2 * 3600, "prompt": 45 * 60, "builtin": 45 * 60, "task": 6 * 3600}      # seconds it may be late
UNHEARD = ("night_review", "night_briefing", "youtube_daily")      # built-in work that needs nobody listening
LATE = {"youtube_daily": 14 * 3600}      # the day's film is still made in the evening when the computer was off in the morning
LATE_ONCE_LIMIT = 7 * 24 * 3600                                # a reminder that comes once, or seldom, is still told within a week
STARTUP_WINDOW = 3 * 60                                        # for the opening routines; a briefing in the middle of the work is none
CALM_SECONDS = 10                                              # no routine cuts into what the user is saying


def local_dt(ts: float) -> datetime:
    return datetime.fromtimestamp(ts).astimezone()


class RoutineEngine:
    def __init__(self, path, host, clock=time.time, mono=time.monotonic, tick: float = 5.0, log=print, autostart: bool = True):
        self.path, self.host = Path(path), host
        self._clock, self._mono, self._tick, self._log = clock, mono, tick, log
        self._lock, self._stop, self._wake = threading.RLock(), threading.Event(), threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._doc = self._load()
        self._began: Optional[float] = None                    # when the assistant first connected in this run
        self._began_awake = False
        self._opened: set[str] = set()                         # opening routines this run is done with
        self._idle_at: dict[str, float] = {}
        self._odd: set[str] = set()                            # routines whose trouble was already written down
        if autostart:
            self.start()

    # ── on the disk ──────────────────────────────────────────────────────────
    def _load(self) -> dict:
        """A damaged file does not mean "no routines": the last good copy is used, or the next save would have wiped
        every routine the user has."""
        from core import statefile
        must, may = statefile.Must, statefile.Maybe
        doc = statefile.read(self.path, {}, {"version": 1, "quiet_hours": "", "seeded": may(False), "routines": [{
            "id": must(""), "name": "", "kind": must(""), "builtin": "", "text": "", "trigger": must({"type": must("")}), "options": {}, "deliver": "voice",
            "agent": "general", "minutes": 10, "quiet": False, "system": False, "enabled": True, "source": "", "created": 0.0, "next_ts": 0.0, "last_run": 0.0,
            "runs": 0, "last_result": ""}]})
        doc["routines"] = [r for r in doc["routines"] if r["kind"] in KINDS]
        for r in doc["routines"]:
            try:
                r["trigger"] = self._check_trigger(r["trigger"])
            except (ValueError, TypeError, KeyError, OverflowError) as exc:      # kept, and callable by its name; never at a guessed time
                r.update(trigger={"type": "command"}, enabled=False, last_result=f"switched off: its time could not be read ({exc})"[:200])
                self._log(f"[Routines] '{r['name']}' switched off: its time could not be read ({exc})")
        return doc

    def _save(self) -> None:
        from core import statefile
        if not statefile.write(self.path, self._doc):
            self._log("[Routines] rutinler diske yazılamadı (disk dolu ya da klasör salt okunur olabilir)")

    @property
    def seeded(self) -> bool:
        return bool(self._doc.get("seeded"))

    def mark_seeded(self) -> None:
        with self._lock:
            self._doc["seeded"] = True
            self._save()

    # ── running ──────────────────────────────────────────────────────────────
    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="routines", daemon=True)
            self._thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        self._wake.set()

    def poke(self) -> None:
        """Look again at once: she can speak now."""
        self._wake.set()

    def session_started(self, awake: bool) -> None:
        """She has connected. Only the first time of a run is a beginning; connected asleep, she does not begin with a briefing."""
        if self._began is None:
            self._began, self._began_awake = self._mono(), bool(awake)
        self._wake.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:                                  # noqa: BLE001 - it looks again in a few seconds
                traceback.print_exc()
            self._wake.wait(self._tick)
            self._wake.clear()

    # ── which there are ──────────────────────────────────────────────────────
    def list(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._doc["routines"])

    def _find(self, rid: str) -> Optional[dict]:
        return next((r for r in self._doc["routines"] if r["id"] == rid), None)

    def _must_find(self, rid: str) -> dict:
        if (r := self._find(rid)) is None:
            raise ValueError("there is no such routine")
        return r

    def get(self, rid: str) -> Optional[dict]:
        with self._lock:
            return copy.deepcopy(self._find(rid))

    def find_builtin(self, name: str) -> Optional[dict]:
        return next((r for r in self.list() if r.get("builtin") == name), None)

    def find_by_name(self, name: str) -> dict | None:
        """The routine the user means by its name ('akşam modu', 'akşam modunu çalıştır')."""
        import unicodedata

        def norm(t):
            t = unicodedata.normalize("NFKD", str(t or "").replace("ı", "i").replace("İ", "i").lower())
            return " ".join("".join(c for c in t if not unicodedata.combining(c) and (c.isalnum() or c == " ")).split())
        want = norm(name)
        if not want:
            return None
        with self._lock:
            rows = [dict(r) for r in self._doc["routines"] if not r.get("system")]
        for r in rows:
            if norm(r["name"]) == want:
                return r
        hits = [r for r in rows if norm(r["name"]) and (norm(r["name"]) in want or want in norm(r["name"]))]
        if not hits:                                # Turkish endings: 'akşam modunu' still means 'akşam modu'
            stem = lambda t: " ".join(w[:max(4, len(w) - 3)] for w in t.split())
            hits = [r for r in rows if stem(norm(r["name"])) and stem(norm(r["name"])) in stem(want)]
        hits.sort(key=lambda r: -len(r["name"]))
        return hits[0] if hits else None

    # ── adding and changing ──────────────────────────────────────────────────
    @staticmethod
    def _check_trigger(trigger: dict) -> dict:
        """The trigger with nothing missing; ValueError when it is none."""
        kind = trigger.get("type")
        if kind in ("startup", "command"):
            return {"type": kind}
        if kind == "idle":
            return {"type": "idle", **{key: max(int(trigger.get(key) or usual), 1) for key, usual in (("minutes", 15), ("cooldown", 20))}}
        if kind != "time" or not isinstance(trigger.get("rule"), dict):
            raise ValueError("trigger must be time (with a rule), startup, idle or command")
        R.next_fire(trigger["rule"], local_dt(time.time()))    # raises when the rule is not one
        return {"type": "time", "rule": dict(trigger["rule"])}

    def _next_ts(self, trigger: dict) -> float:
        following = R.next_fire(trigger["rule"], local_dt(self._clock()))
        if following is None:
            raise ValueError("that moment is over")
        return following.timestamp()

    def add(self, name: str, kind: str, text: str = "", trigger: dict | None = None, options: dict | None = None, deliver: str = "voice", agent: str = "general",
            minutes: int = 10, quiet: bool | None = None, builtin: str = "", system: bool = False, enabled: bool = True, source: str = "", next_ts: float = 0.0) -> dict:
        """`next_ts`: its next moment, when that is already known (a routine taken over from elsewhere)."""
        text = str(text or "").strip()
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        if kind != "builtin" and not text:
            raise ValueError("a routine needs a text to say or something to do")
        trigger = self._check_trigger(trigger or {})
        when = (float(next_ts) or self._next_ts(trigger)) if trigger["type"] == "time" else 0.0
        routine = {"id": "r" + secrets.token_hex(3), "name": " ".join(str(name or text or builtin).split())[:80], "kind": kind, "builtin": builtin, "text": text,
                   "trigger": trigger, "options": dict(options or {}), "deliver": deliver if deliver in ("panel", "silent") else "voice", "agent": agent or "general",
                   "minutes": min(max(int(minutes or 10), 1), 720), "quiet": trigger["type"] == "idle" if quiet is None else bool(quiet), "system": bool(system),
                   "enabled": bool(enabled), "source": source, "created": self._clock(), "next_ts": when, "last_run": 0.0, "runs": 0, "last_result": ""}
        with self._lock:
            self._doc["routines"].append(routine)
            self._save()
        self._wake.set()
        return copy.deepcopy(routine)

    def update(self, rid: str, **fields) -> dict:
        """The given fields; None leaves one as it is, and `options` are added to those there are."""
        with self._lock:
            routine = copy.deepcopy(self._must_find(rid))
            if fields.get("trigger"):
                routine.update(trigger=self._check_trigger(fields["trigger"]), next_ts=0.0)
            routine["options"] = {**(routine.get("options") or {}), **(fields.get("options") or {})}
            routine.update({key: fields[key] for key in ("name", "text", "deliver", "agent", "minutes", "quiet", "enabled") if fields.get(key) is not None})
            if routine["trigger"]["type"] == "time" and (fields.get("enabled") or not routine["next_ts"]):
                routine["next_ts"] = self._next_ts(routine["trigger"])
            self._must_find(rid).update(routine)
            self._save()
        self._wake.set()
        return routine

    def remove(self, rid: str) -> bool:
        with self._lock:
            routine = self._find(rid)
            if routine is None:
                return False
            if routine.get("system"):
                raise ValueError("this one belongs to FRIDAY: it can be switched off but not deleted")
            self._doc["routines"].remove(routine)
            self._save()
            return True

    def run_now(self, rid: str) -> str:
        with self._lock:
            routine = copy.deepcopy(self._must_find(rid))
        return self._fire(routine, manual=True)

    def describe(self, r: dict) -> str:
        trigger = r["trigger"]
        return {"startup": lambda: "when the assistant starts", "command": lambda: "when the user says its name", "time": lambda: R.describe_rule(trigger["rule"]),
                "idle": lambda: f"after {trigger['minutes']} min of quiet, at most every {trigger['cooldown']} min"}[trigger["type"]]()

    # ── quiet hours ──────────────────────────────────────────────────────────
    def quiet_hours(self) -> str:
        return self._doc.get("quiet_hours") or ""

    def set_quiet_hours(self, between: str) -> str:
        """"23:00-07:00" or "gece 11'den sabah 7'ye"; '' for none."""
        from core import turkish
        said = str(between or "").strip()
        span = turkish.span(said) if said else ()
        if span is None:
            raise ValueError("quiet hours are written 'HH:MM-HH:MM'")
        with self._lock:
            self._doc["quiet_hours"] = "-".join(span)
            self._save()
        return self.quiet_hours()

    def in_quiet(self, dt: datetime) -> bool:
        if not self.quiet_hours():
            return False
        first, last = map(R.parse_hhmm, self.quiet_hours().split("-"))
        since, until = (dt.hour, dt.minute) >= first, (dt.hour, dt.minute) < last
        return since and until if first < last else since or until

    # ── the clock ────────────────────────────────────────────────────────────
    def _host(self, method: str, *args, default=None):
        try:
            ask = getattr(self.host, method, None)
            return ask(*args) if callable(ask) else default
        except Exception as exc:                               # noqa: BLE001
            self._log(f"[Routines] {method} sorulamadı: {exc}")
            return default

    def tick(self) -> None:
        now, ready = self._clock(), bool(self._host("ready", default=False))
        idle = float(self._host("idle_seconds", default=0.0) or 0.0)
        for routine in self.list():
            look = {"startup": self._look_startup, "idle": self._look_idle, "time": self._look_time}.get(routine["trigger"]["type"])
            if not routine["enabled"] or look is None:
                continue
            try:
                look(routine, now, ready, idle)
            except Exception as exc:                           # noqa: BLE001 - one odd routine must not keep the others from their time
                if routine["id"] not in self._odd:
                    self._odd.add(routine["id"])
                    self._log(f"[Routines] '{routine['name']}' could not be looked at: {type(exc).__name__}: {exc}")

    def _look_startup(self, r: dict, _now: float, ready: bool, _idle: float) -> None:
        if self._began is None or r["id"] in self._opened:
            return
        too_late = self._mono() - self._began > STARTUP_WINDOW
        if self._began_awake and not ready and not too_late:
            return                                             # in a moment, perhaps
        self._opened.add(r["id"])
        if self._began_awake and ready:
            self._fire(r)
        elif self._began_awake:
            self._log(f"[Routines] '{r['name']}' left out: FRIDAY was not ready in time")

    def _look_idle(self, r: dict, now: float, ready: bool, idle: float) -> None:
        since = self._mono() - self._idle_at.get(r["id"], float("-inf"))
        if ready and idle >= 60 * r["trigger"]["minutes"] and since >= 60 * r["trigger"]["cooldown"] and not (r["quiet"] and self.in_quiet(local_dt(now))):
            self._idle_at[r["id"]] = self._mono()
            self._fire(r)

    def _look_time(self, r: dict, now: float, ready: bool, idle: float) -> None:
        due, ready = float(r.get("next_ts") or 0), ready and idle >= CALM_SECONDS
        if not due:
            self._advance(r["id"])
            return
        if now < due:
            return
        seldom = r["kind"] == "say" and r["trigger"]["rule"].get("type") in ("once", *R.SELDOM)
        if r["quiet"] and self.in_quiet(local_dt(now)):
            if not seldom:                                     # it has no next time, or one far away: said when the quiet hours end, never dropped
                self._advance(r["id"], note="held back by quiet hours")
            return
        late = now - due
        if late > LATE.get(r.get("builtin") or "", GRACE[r["kind"]]):
            if not seldom or late > LATE_ONCE_LIMIT:
                self._advance(r["id"], note=f"missed by {late / 60:.0f} min")
                return
            r["text"] = f"(Kaçırılan hatırlatma, {local_dt(due):%d.%m %H:%M} için kurulmuştu) {r['text']}"
        if ready or r["kind"] == "task" or r.get("builtin") in UNHEARD:
            self._fire(r)
            self._advance(r["id"])

    def _advance(self, rid: str, note: str = "") -> None:
        """On to its next moment. One that was for once is gone then; a built-in one is only switched off."""
        with self._lock:
            routine = self._find(rid)
            if routine is None:
                return
            if note:
                routine["last_result"] = f"skipped: {note}"
                self._log(f"[Routines] '{routine['name']}' skipped — {note}")
            following = R.next_fire(routine["trigger"]["rule"], local_dt(self._clock()))
            if following is not None:
                routine["next_ts"] = following.timestamp()
            elif routine.get("system"):
                routine["enabled"] = False
            else:
                self._doc["routines"].remove(routine)
            self._save()

    # ── doing it ─────────────────────────────────────────────────────────────
    def _do(self, r: dict, manual: bool) -> None:
        from core import hold
        if r["kind"] != "say" and hold.on():                   # a reminder is still told while everything else is held
            raise RuntimeError("acil dur: tutuluyor")
        if r["kind"] == "say":
            self.host.say(r["text"])
        elif r["kind"] == "prompt":
            self.host.prompt(self.prompt_text(r, asked=manual))
        elif r["kind"] == "task":
            self.host.start_task(r["text"], r.get("agent") or "general", int(r.get("minutes") or 10), r.get("deliver") or "voice")
        else:
            self.host.builtin(r["builtin"], dict(r.get("options") or {}))

    def _fire(self, r: dict, manual: bool = False) -> str:
        """"ran", or why it did not."""
        try:
            self._do(r, manual)
            result = "ran"
        except Exception as exc:                               # noqa: BLE001 - kept with the routine and told when it was asked for
            result = f"failed: {type(exc).__name__}: {exc}"
            self._log(f"[Routines] '{r['name']}' {result}")
        seldom = r["trigger"].get("rule", {}).get("type") != "interval" or r.get("builtin") not in UNHEARD      # built-in work looked at all day long tells by itself what it does
        if manual or seldom and not r.get("system"):
            self._host("log", f"SYS: Routine — {r['name']}")
        with self._lock:
            kept = self._find(r["id"])
            if kept is not None:
                kept.update(last_run=self._clock(), runs=int(kept.get("runs") or 0) + 1, last_result=result)
                self._save()
        return result

    def prompt_text(self, r: dict, asked: bool = False) -> str:
        who = "the user asked for it just now" if asked else "set up by the user earlier; nobody asked just now"
        return (f"[ROUTINE '{r['name']}' — {who}]\nFor the user it is {local_dt(self._clock()):%A %d %B %Y, %H:%M}.\n{r['text']}\n"
                "Do this now, with your tools where it needs them, and tell the user in their own language. Keep it short unless it asks for more.")
