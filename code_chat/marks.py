"""Notes left in the code for the agent, as aider reads them: a comment that begins or ends with AI! is work, with AI? a question.

    # AI! bu işlev boş listede de çalışsın          // neden iki kez çağrılıyor AI?

They are looked for only while the owner has /watch on, and only those written after that count: what stood in the files before, or came with a
project, starts nothing. No Qt.
"""
from __future__ import annotations

import re
from pathlib import Path

from core.swallowed import note as _swallowed

_NOTE = re.compile(r"(?:^|\s)(?:#+|//+|--|;+|%|/\*+|<!--|\*)\s*(.*?)\s*(?:\*/|-->)?\s*$")
_CALL = re.compile(r"^(?:AI([!?]))[\s:]*(.*)$|^(.*?)[\s:]*\bAI([!?])$", re.I)
MOST_FILES, MOST_BYTES = 4000, 400_000


def read(text: str) -> list[tuple[int, str, str]]:
    """[(line, "!" or "?", what is asked)]"""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if "ai!" not in line.lower() and "ai?" not in line.lower():
            continue
        m = _NOTE.search(line)
        c = _CALL.match(m[1].strip()) if m else None
        if c:
            said = (c[2] if c[1] else c[3] or "").strip()
            out.append((n, c[1] or c[4], said[:600]))
    return out


class Watch:
    """The files of one project, looked at again and again; a file is read only when it changed."""

    def __init__(self, folder: Path):
        self.folder, self._stamps, self._old = Path(folder), {}, set()
        self._old = {self._key(r) for r in self._all()}

    @staticmethod
    def _key(row: dict) -> tuple:
        return row["path"], row["kind"], row["text"]

    def _all(self) -> list[dict]:
        from code_chat import studio
        from code_chat.engine import CODE
        out, seen = [], {}
        for n, (p, rel) in enumerate(studio.carried(self.folder)):
            if n > MOST_FILES:
                break
            if p.suffix.lower() not in CODE | {".html", ".css", ".vue", ".svelte", ".sql", ".yaml", ".yml"}:
                continue
            try:
                st = p.stat()
                if st.st_size > MOST_BYTES:
                    continue
                stamp, had = (st.st_mtime_ns, st.st_size), self._stamps.get(rel)
                rows = had[1] if had and had[0] == stamp else [{"path": rel, "line": line, "kind": kind, "text": text} for line, kind, text in read(p.read_text(encoding="utf-8", errors="replace"))]
            except OSError as exc:
                _swallowed(exc)
                continue
            seen[rel] = (stamp, rows)
            out += rows
        self._stamps = seen
        return out

    def fresh(self) -> list[dict]:
        """The notes that were not there at the last look."""
        known = set(self._stamps)
        rows = self._all()
        many = len(set(self._stamps) - known) > 1            # several files at once were put here, not written: a download, another branch
        new = [r for r in rows if self._key(r) not in self._old and not (many and r["path"] not in known)]
        self._old = {self._key(r) for r in rows}
        return new


def wish(rows: list[dict]) -> str:
    """The message these notes make."""
    work, ask = [r for r in rows if r["kind"] == "!"], [r for r in rows if r["kind"] == "?"]
    line = lambda r: f"- {r['path']}:{r['line']} {r['text'] or '(notun çevresindeki kodda anlatılan)'}"                                                       # noqa: E731
    parts = []
    if work:
        parts.append("Kodun içine senin için şu notları bıraktım; yap, bitince bu AI notlarını koddan sil:\n" + "\n".join(map(line, work)))
    if ask:
        parts.append("Kodun içinde sorduğum şu sorulara yalnız cevap ver, bunun için kod değiştirme:\n" + "\n".join(map(line, ask)))
    return "\n\n".join(parts)


__all__ = ["Watch", "read", "wish"]
