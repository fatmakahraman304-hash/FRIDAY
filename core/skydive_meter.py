"""What Skydive costs and what it was doing: measured numbers for "Skydive durumu" and the bench, and the job that a lost line or a
restart interrupted. No Qt, no model."""
from __future__ import annotations

import threading
import time
from collections import deque

from core.screen_secrets import hide
from core.swallowed import note as _swallowed

HALF_DONE_S = 12 * 3600.0                                 # an interrupted job older than this is not offered any more


def _mid(rows) -> float:
    rows = sorted(rows)
    return rows[len(rows) // 2] if rows else 0.0


class Meter:
    """Counted while a session is open. The last 200 of each time are kept, so that a day-long session does not grow."""

    def __init__(self):
        self.ahead = 0                                    # answers that were already on their way when the sentence was over
        self.quick = 0                                    # answered the short way before the long answer came
        self.calls = self.saved = 0                       # models asked; looks answered here because nothing had changed
        self.first: deque = deque(maxlen=200)             # seconds from a question to its first word
        self.looks: deque = deque(maxlen=200)
        self.opened = time.monotonic()
        self._mu = threading.Lock()
        self._me = None
        try:
            import psutil
            self._me = psutil.Process()
            t = self._me.cpu_times()
            self._cpu0, self.rss0 = t.user + t.system, self._me.memory_info().rss
        except Exception as exc:                          # noqa: BLE001 - numbers are extra, never a reason to fail
            _swallowed(exc)

    def asked(self) -> None:
        with self._mu:
            self.calls += 1

    def short(self) -> None:
        with self._mu:
            self.quick += 1

    def spared(self) -> None:
        with self._mu:
            self.saved += 1

    def numbers(self, stream=None) -> dict:
        out = {"calls": self.calls, "spared": self.saved, "ahead": self.ahead, "short": self.quick, "first_word_s": round(_mid(self.first), 2), "look_ms": round(_mid(self.looks) * 1000)}
        if self._me is not None:
            t, up = self._me.cpu_times(), max(0.1, time.monotonic() - self.opened)
            out.update(cpu_percent=round(100 * (t.user + t.system - self._cpu0) / up, 1), ram_mb=round(self._me.memory_info().rss / 1e6),
                       ram_grown_mb=round((self._me.memory_info().rss - self.rss0) / 1e6, 1))
        if stream is not None:
            out.update(stream.stats())
        return out

    def text(self, stream=None) -> str:
        n = self.numbers(stream)
        parts = [f"modele {n['calls']} kez soruldu, {n['spared']} soru gerekmedi, {n['ahead']} cevap cümle biterken hazırdı"]
        if n["short"]:
            parts.append(f"{n['short']} işi hızlı model önce bitirdi")
        if n["first_word_s"]:
            parts.append(f"modelin ilk sözü ortanca {n['first_word_s']:.1f} sn")
        if n["look_ms"]:
            parts.append(f"bir bakış {n['look_ms']} ms")
        if "fps" in n:
            parts.append(f"ekran akışı saniyede {n['fps']:.0f} kare, kare başına {n['grab_ms']:.0f} ms")
        if "cpu_percent" in n:
            parts.append(f"FRIDAY'in tümü bir çekirdeğin %{n['cpu_percent']:.0f}'i, {n['ram_mb']} MB bellek")
        return "; ".join(parts)


# ── the interrupted job ──────────────────────────────────────────────────────
def _path():
    from core.identity import data_home
    return data_home() / "skydive-yarim.json"


def keep(words: list[str], done: list[str]) -> None:
    """The job under way, without card numbers and codes. It stands on the disk only until the job is over."""
    from core import statefile
    if words and not statefile.write(_path(), {"words": [hide(w)[:400] for w in words[-6:]], "done": [hide(d)[:120] for d in done[-12:]], "at": time.time()}):
        print("[Skydive] yarım iş diske yazılamadı")


def drop() -> None:
    path = _path()
    for p in (path, path.with_name(path.name + ".bak"), path.with_suffix(".bak")):       # the spare copy as well, or it would come back
        try:
            p.unlink(missing_ok=True)
        except OSError as exc:
            _swallowed(exc)


def half_done(now: float | None = None) -> dict | None:
    """{"words", "done", "at"} of a job that was cut off, or None."""
    from core import statefile
    got = statefile.read(_path(), {}, {"words": [], "done": [], "at": 0.0})
    words = [str(w) for w in got.get("words") or [] if str(w).strip()]
    if not words or (time.time() if now is None else now) - float(got.get("at") or 0) > HALF_DONE_S:
        return None
    return {**got, "words": words}
