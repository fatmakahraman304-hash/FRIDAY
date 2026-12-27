"""What the agent keeps about one project from talk to talk: what it is for, what was decided and why, what broke, what was done. No Qt.

One small file for each project beside the conversations, never in the project. The user sees, corrects and deletes every line in Ayarlar.
Only what fits the request goes to the model; keys and passwords are not taken in.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
import uuid
from pathlib import Path

KINDS = {"amac": "Amaç", "karar": "Karar", "tercih": "Tercih", "bilgi": "Bilgi", "hata": "Bilinen hata", "is": "Yapılan iş"}
MOST, WORK = 300, 60                                     # lines kept; of them finished jobs
_SHAPE = {"folder": "", "notes": [{"id": "", "kind": "bilgi", "text": "", "at": 0.0}]}
_SECRET = re.compile(r"(?i)\b(?:sk|pk|ghp|gho|github_pat|xox[bp]|AIza|nvapi|hf)[-_]?[A-Za-z0-9_-]{16,}|(?:şifre|sifre|parola|password|token|secret|api[_ ]?key)\w*\s*[:=]\s*\S{6,}")
_lock = threading.RLock()


class Memory:
    def __init__(self, folder: Path, room: Path):
        self.folder = Path(folder).resolve()
        self.path = Path(room) / "projeler" / (hashlib.sha1(str(self.folder).encode()).hexdigest()[:16] + ".json")

    def all(self) -> list[dict]:
        from core import statefile
        got = statefile.read(self.path, {}, _SHAPE)
        return [n for n in (got.get("notes") or []) if n.get("id") and n.get("text")]

    def _write(self, notes: list[dict]) -> None:
        from core import statefile
        jobs = [n for n in notes if n["kind"] == "is"][-WORK:]
        kept = [n for n in notes if n["kind"] != "is" or n in jobs][-MOST:]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        statefile.write(self.path, {"folder": str(self.folder), "notes": kept})

    def add(self, text: str, kind: str = "bilgi") -> str:
        text = " ".join(str(text or "").split())[:600]
        if not text:
            return "Yazılacak bir şey yok."
        if _SECRET.search(text):
            return "Hata: şifre ya da anahtar hafızaya yazılmaz."
        kind = kind if kind in KINDS else "bilgi"
        with _lock:
            notes = self.all()
            if any(n["text"].casefold() == text.casefold() for n in notes):
                return "Zaten yazılı."
            if kind == "amac":                           # a project has one purpose; the new one takes its place
                notes = [n for n in notes if n["kind"] != "amac"]
            notes.append({"id": uuid.uuid4().hex[:6], "kind": kind, "text": text, "at": time.time()})
            self._write(notes)
        return "Yazıldı."

    def fix(self, note_id: str, text: str) -> str:
        text = " ".join(str(text or "").split())[:600]
        with _lock:
            notes = self.all()
            n = next((n for n in notes if n["id"] == note_id), None)
            if n is None or not text:
                return "Hata: bu kayıt yok." if n is None else "Hata: yeni metin boş."
            if _SECRET.search(text):
                return "Hata: şifre ya da anahtar hafızaya yazılmaz."
            n.update(text=text, at=time.time())
            self._write(notes)
        return "Düzeltildi."

    def forget(self, note_id: str) -> str:
        with _lock:
            notes = self.all()
            left = [n for n in notes if n["id"] != note_id]
            if len(left) == len(notes):
                return "Hata: bu kayıt yok."
            self._write(left)
        return "Silindi."

    def clear(self) -> None:
        with _lock:
            self.path.unlink(missing_ok=True)

    def search(self, words: str, most: int = 12) -> list[dict]:
        from code_chat.index import stems
        from core.turkish import fold
        want = stems(words)
        score = {n["id"]: sum(w in fold(n["text"]) for w in want) for n in self.all()}
        return sorted((n for n in self.all() if score[n["id"]]), key=lambda n: (-score[n["id"]], -n["at"]))[:most]

    def words(self, request: str = "", most: int = 3000) -> str:
        """The lines for the model: purpose, decisions and preferences always, the rest when it fits the request, and the last few jobs."""
        notes = self.all()
        if not notes:
            return ""
        near = {n["id"] for n in self.search(request, 10)}
        last = {n["id"] for n in [n for n in notes if n["kind"] == "is"][-4:]}
        firm = [n for n in reversed(notes) if n["kind"] in ("amac", "tercih", "karar")]
        rows = firm + [n for n in reversed(notes) if n not in firm and n["id"] in near | last]
        out, size = [], 0
        for n in rows:
            line = f"- [{n['id']}] {KINDS[n['kind']]} ({time.strftime('%d.%m.%Y', time.localtime(n['at']))}): {n['text']}"
            size += len(line)
            if size > most:
                break
            out.append(line)
        return "\n".join(out)
