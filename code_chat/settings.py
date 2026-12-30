"""What the user chose for Kod Ajanı, what it was told to remember, and how much each model was used.

Two small files beside the conversations: ayarlar.json and kullanim.json. The keys of the models are not here: they stay in FRIDAY's
own protected settings (memory/config_manager.py). Every value is read when it is needed, so a change counts from the next step on.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

DEFAULTS = {
    # general
    "theme": "koyu", "text_size": 100, "enter_sends": True, "notify": True, "reopen": False, "status_line": True, "details": False, "keys": {"*": ""},
    # what the agent knows and how it answers
    "about_me": "", "how": "", "style": "normal", "memory": True, "notes": [""],
    # models and limits
    "model": "", "off": [""], "second_look": True, "by_task": True, "effort": "medium", "day_limit": 0, "max_steps": 80, "command_seconds": 120, "wait_models": 20, "own_test": "oto", "instant_check": True, "format": True, "plain_end": True,
    # context
    "context": 350_000, "rules": True, "map": True, "project_memory": True,
    # permissions
    "mode": "edits", "allowed": [""], "rules_allow": [""], "rules_ask": [""], "rules_deny": [""],
    # the editor beside the talk
    "ide": False, "autosave": True, "minimap": True, "wrap": False, "editor_size": 14, "design_code": True, "designer": "arena", "hidden_files": False,
    # keeping
    "keep_days": 0,
}
STYLES = {"normal": ("Normal", ""), "kisa": ("Kısa", "Çok kısa yaz: sonuç ve gerekiyorsa tek bir uyarı."),
          "ogretici": ("Öğretici", "Ne yaptığını ve neden öyle yaptığını, kod bilmeyen birinin de anlayacağı şekilde kısaca açıkla."),
          "ayrintili": ("Ayrıntılı", "Yaptığın değişiklikleri, seçenekleri ve denemeleri ayrıntılı anlat.")}
CONTEXTS = {150_000: "Küçük", 350_000: "Normal", 700_000: "Büyük"}
_lock = threading.RLock()


class Settings:
    def __init__(self, room: Path):
        self.path = Path(room) / "ayarlar.json"
        self._seen, self._data = None, {k: [] if isinstance(v, list) else v for k, v in DEFAULTS.items()}

    def all(self) -> dict:
        from core import statefile
        with _lock:
            try:
                now = self.path.stat().st_mtime_ns
            except OSError:
                now = None
            if now != self._seen:
                got = statefile.read(self.path, {}, DEFAULTS) if now else {}
                self._data = {k: got.get(k, [] if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
                self._seen = now
            return dict(self._data)

    def __getitem__(self, key):
        return self.all()[key]

    def set(self, **values) -> bool:
        from core import statefile
        unknown = set(values) - set(DEFAULTS)
        if unknown:
            raise KeyError(", ".join(unknown))
        with _lock:
            data = {**self.all(), **values}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            ok = bool(statefile.write(self.path, data))
            self._seen = None
            return ok

    def remember(self, note: str) -> str:
        note = " ".join(str(note or "").split())[:400]
        if not note:
            return "Hatırlanacak bir şey yazılmadı."
        with _lock:
            notes = self["notes"]
            if note not in notes:
                self.set(notes=(notes + [note])[-100:])
        return "Not edildi."

    def words(self) -> str:
        """The part of the model's instructions that comes from the user."""
        s, parts = self.all(), []
        if s["about_me"].strip():
            parts.append("Kullanıcı kendisi hakkında şunu yazdı:\n" + s["about_me"].strip()[:4000])
        if s["how"].strip():
            parts.append("Kullanıcının nasıl çalışmanı istediği:\n" + s["how"].strip()[:4000])
        if STYLES.get(s["style"], ("", ""))[1]:
            parts.append(STYLES[s["style"]][1])
        if s["memory"] and s["notes"]:
            parts.append("Hatırlamanı istedikleri:\n" + "\n".join("- " + n for n in s["notes"]))
        return "\n\n".join(parts)


class Usage:
    """Counted here, on this computer. What a free provider still allows is not told by it, so it is never guessed."""

    def __init__(self, room: Path):
        self.path = Path(room) / "kullanim.json"

    def _read(self) -> dict:
        from core import statefile
        got = statefile.read(self.path, {}, {"days": {"*": {"*": {"n": 0, "in": 0, "out": 0, "about": False}}},
                                             "rest": {"*": {"until": statefile.Must(0.0), "why": "", "at": 0.0}}, "did": {"*": {"ok": 0, "bad": 0, "secs": 0.0}}})
        return {"days": got.get("days") or {}, "rest": got.get("rest") or {}, "did": got.get("did") or {}}

    def _write(self, data) -> None:
        from core import statefile
        self.path.parent.mkdir(parents=True, exist_ok=True)
        statefile.write(self.path, data)

    def add(self, model: str, told: dict | None, sent: int, got: int) -> None:
        """One answered request. `told` is the server's own count; without it the letters are divided by four and marked as about."""
        told = told or {}
        many_in = next((told[k] for k in ("prompt_tokens", "input_tokens", "promptTokenCount") if isinstance(told.get(k), int)), None)
        many_out = next((told[k] for k in ("completion_tokens", "output_tokens", "candidatesTokenCount") if isinstance(told.get(k), int)), None)
        with _lock:
            data = self._read()
            row = data["days"].setdefault(time.strftime("%Y-%m-%d"), {}).setdefault(model, {"n": 0, "in": 0, "out": 0, "about": False})
            row["n"] += 1
            row["in"] += sent // 4 if many_in is None else many_in
            row["out"] += got // 4 if many_out is None else many_out
            row["about"] = bool(row["about"] or many_in is None or many_out is None)
            for day in sorted(data["days"])[:-31]:
                del data["days"][day]
            data["rest"].pop(model, None)
            self._write(data)

    def mark(self, model: str, ok: bool, seconds: float) -> None:
        """How a model does its work: answers, failures, and how long an answer takes (the newer ones count more)."""
        with _lock:
            data = self._read()
            row = data["did"].setdefault(model, {"ok": 0, "bad": 0, "secs": 0.0})
            row["ok" if ok else "bad"] += 1
            if ok:
                row["secs"] = round(seconds if row["ok"] == 1 else row["secs"] * 0.8 + seconds * 0.2, 2)
            self._write(data)

    def did(self) -> dict:
        return self._read()["did"]

    def rest(self, model: str, why: str, seconds: float) -> None:
        """This model said it is at its limit: the others go first until then."""
        with _lock:
            data = self._read()
            data["rest"][model] = {"until": time.time() + seconds, "why": str(why)[:200], "at": time.time()}
            self._write(data)

    def wake(self, model: str) -> None:
        with _lock:
            data = self._read()
            if data["rest"].pop(model, None):
                self._write(data)

    def resting(self) -> dict:
        now = time.time()
        return {m: r for m, r in self._read()["rest"].items() if r["until"] > now}

    def today(self) -> int:
        return sum(r["n"] for r in (self._read()["days"].get(time.strftime("%Y-%m-%d")) or {}).values())

    def table(self, days: int) -> list[tuple]:
        """[(model, requests, tokens in, tokens out, about?)] of the last `days`, the most used first."""
        since = time.strftime("%Y-%m-%d", time.localtime(time.time() - (days - 1) * 86400))
        out: dict = {}
        for day, rows in self._read()["days"].items():
            if day >= since:
                for m, r in rows.items():
                    o = out.setdefault(m, [0, 0, 0, False])
                    o[0], o[1], o[2], o[3] = o[0] + r["n"], o[1] + r["in"], o[2] + r["out"], o[3] or r["about"]
        return sorted(((m, *v) for m, v in out.items()), key=lambda r: -r[1])

    def by_day(self, days: int = 14) -> list[tuple]:
        """[(day, requests)], the oldest first."""
        got = self._read()["days"]
        names = [time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 86400)) for i in range(days - 1, -1, -1)]
        return [(d, sum(r["n"] for r in (got.get(d) or {}).values())) for d in names]
