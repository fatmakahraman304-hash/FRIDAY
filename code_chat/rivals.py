"""Work that does not touch the project until the owner says so.

    race    the same wish given to two or three models at the same time, each in a copy of its own; what each made is checked and
            photographed, and the owner takes one of them, or none
    copy    a talk that works in a copy of the project (what Git calls a worktree, without needing Git); its changes come home when asked

Whatever comes into the real project goes the one way everything goes: through its protection, with an end card that can take it back. A file
that changed there in the meantime is left alone and named. No Qt.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from code_chat import crew, studio, tidy
from core.swallowed import note as _swallowed

MOST = 3
STEPS = 45
BASE = ".kopya.json"              # beside the copy, never in it


def _digest(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def lay_out(source: Path, to: Path, check=lambda: None) -> dict[str, str]:
    """Copy the project without keys and installed things. {path: what it was}. Raises RuntimeError when it is too big."""
    n = size = 0
    out = {}
    for p, rel in studio.carried(source):
        check()
        n, size = n + 1, size + p.stat().st_size
        if n > crew.MOST_FILES or size > crew.MOST_BYTES:
            raise RuntimeError("Proje kopyalanamayacak kadar büyük (en çok 6000 dosya, 300 MB).")
        (to / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, to / rel)
        out[rel] = _digest(p)
    to.mkdir(parents=True, exist_ok=True)
    return out


class Racer(crew.Member):
    """One model with the whole wish, in a copy of its own."""

    def __init__(self, session, wish: str, n: int, tell):
        self.s, self.role, self.task, self.tell = session, "yaris", wish, tell
        self.name, self.writes = f"{n + 1}. çözüm", True
        self.duty = ("Kullanıcının isteğini baştan sona sen yapıyorsun; aynı istek başka modellere de verildi, en iyi sonucu veren seçilecek. Yarım iş, TODO ya da sahte veri bırakma. "
                     "Görünen bir şeyse özenli tasarla: konuya uygun renk ve yazı, telefonda da düzgün, bütün düğmeler çalışsın. Sonunda kullanıcıya iki üç cümleyle ne yaptığını gündelik Türkçeyle yaz.")
        self.state, self.brain, self.steps, self.said, self.failed = "bekliyor", "", 0, "", False
        self.folder, self.changed, self.most = session.folder, {}, STEPS


class Rivals:
    """The part of a conversation that works beside the project. Mixed into engine.Session, whose fields it uses."""

    # ── the race ──────────────────────────────────────────────────────────
    def _race_now(self, wish: str) -> None:
        from code_chat import engine
        self._new_turn()
        self._proof_new()
        self._new_here()
        self._read_project()
        self._item("user", text="/race " + wish, files=[])
        if not wish:
            raise RuntimeError("Ne yapılacağını yanına yaz: /race portfolyo sitesi yap")
        if not self.title:
            self.title = " ".join(wish.split())[:200]
            self.on_event("title", self.title)
        why = engine.refusal(self.folder)
        if why:
            raise RuntimeError(why)
        self._ready_agent()
        pool = self._pool()
        if not pool:
            raise RuntimeError("Kullanılabilir bir kod modeli yok.")
        self._wish = wish
        began, count, lock = time.time(), max(2, min(MOST, len({engine.wire.model_name(b.name)[0] for b in pool}))), threading.Lock()
        item, runners = self._item("race", rows=[], picked=None, done=False, wish=wish), []
        self._state("Modeller aynı işi ayrı ayrı yapıyor")
        self._beside(lambda: self.index.refresh(self._check))
        home = self._room() / "yaris" / item["id"]
        self._beside(lambda: shutil.rmtree(home.parent, ignore_errors=True))       # solutions nobody took from an earlier race: only the newest is kept
        for old in self.items:
            if old["kind"] == "race" and old is not item and old.get("picked") is None and not old.get("stopped"):
                self._update(old, stopped=True, done=True)

        def tell():
            with lock:
                self._update(item, rows=[{**r.row(), "name": r.name} for r in runners])
        runners += [Racer(self, wish, n, tell) for n in range(count)]
        tell()
        threads = [threading.Thread(target=r.run, args=(n, home), daemon=True, name=f"kod-yaris-{n}") for n, r in enumerate(runners)]
        for t in threads:
            t.start()
        for t in threads:
            while t.is_alive() and not self._stop.is_set():
                t.join(0.1)
        try:
            self._check()
            rows = [self._weigh(n, r, home / str(n) / self.folder.name) for n, r in enumerate(runners)]
        except BaseException:
            self._update(item, done=True, stopped=True)
            for t in threads:                                # a model may still be writing its last file
                t.join(3)
            shutil.rmtree(home, ignore_errors=True)
            raise
        best = self._best(rows)
        self._update(item, rows=rows, done=True, best=best, secs=round(time.time() - began))
        (home / BASE).write_text(json.dumps({str(n): {rel: _was(c["old"]) for rel, c in r.changed.items()} for n, r in enumerate(runners)}), encoding="utf-8")
        self.history += [{"role": "user", "text": wish}, {"role": "assistant", "text": "[Aynı işi birkaç model ayrı kopyalarda yaptı; hiçbiri henüz projede değil. Kullanıcı birini seçecek.]\n"
                                                          + "\n".join(f"{r['name']} ({r['brain']}): {', '.join(r['files'][:12]) or 'dosya yok'}. {r['said'][:500]}" for r in rows), "calls": []}]

    def _weigh(self, n: int, r: Racer, folder: Path) -> dict:
        """What came out, looked at and tried as far as that is allowed without a question."""
        from code_chat import engine, insight
        self._check()
        self._state(f"{r.name} deneniyor")
        row = {**r.row(), "name": r.name, "faults": [], "tests": "", "shot": "", "page": ""}
        row["files"] = sorted(rel for rel, c in r.changed.items() if c["new"] is not None and c["new"] != c["old"])
        if r.failed or not row["files"]:
            row.update(failed=True, said=r.said or "Hiçbir dosya yazmadı.")
            return row
        for rel in row["files"][:60]:
            row["faults"] += tidy.problems(folder, rel)
        page = studio.main_page(folder, row["files"])
        if page:
            room = self._room() / ("." + uuid.uuid4().hex)
            try:
                pictures, problems = self._beside(lambda: studio.look(studio.shelf(folder).url(page), room))
                row["faults"] += problems
                if pictures:
                    shot = self.attach(pictures[0][1], r.name + " görüntüsü")
                    shot.update(shot=True)
                    row.update(shot=shot["id"], page=page)
            except studio.NoBrowser as exc:
                _swallowed(exc)
            finally:
                shutil.rmtree(room, ignore_errors=True)
        if self._alone() and self._is_own():                 # its tests are code: only where that runs without a question
            ws = engine._workspace(self._agent, folder)
            for _kind, command in insight.checks(folder, "test")[0][:1]:
                said = self._beside(lambda c=command: ws.call("run", {"command": c, "timeout": 180}))
                row["tests"] = "" if re.search(r"no tests ran|Ran 0 tests|exit code 5\b", said) else "geçti" if re.search(r"^exit code 0\b", said, re.M) else "kaldı"
        return row

    @staticmethod
    def _best(rows: list[dict]) -> int | None:
        """The one the evidence speaks for, or None when it speaks for none: looks are the owner's to judge."""
        marks = [None if r["failed"] else (r["tests"] == "kaldı", len(r["faults"]), r["tests"] != "geçti") for r in rows]
        good = sorted((m, n) for n, m in enumerate(marks) if m is not None)
        return good[0][1] if good and (len(good) == 1 or good[0][0] < good[1][0]) else None

    def race_folder(self, item_id: str, n: int) -> Path:
        return self._room() / "yaris" / item_id / str(int(n)) / self.folder.name

    def _race_take(self, item_id: str, n: int) -> None:
        from code_chat import engine
        item = next((i for i in self.items if i["id"] == item_id and i["kind"] == "race"), None)
        home = self._room() / "yaris" / item_id
        if item is None or item.get("picked") is not None or not (0 <= n < len(item["rows"])) or not self.race_folder(item_id, n).is_dir():
            raise RuntimeError("Bu çözüm artık alınamaz.")
        base = json.loads((home / BASE).read_text(encoding="utf-8")).get(str(n)) or {}
        row = item["rows"][n]
        taken, _left = self._land(self.race_folder(item_id, n), {rel: base.get(rel, "") for rel in row["files"]}, f"{row['name']}, {engine.wire.model_name(row['brain'])[0]}, projeye alındı")
        if not taken:                                        # nothing came in: the solution stays where it is, to be taken when the way is free
            return
        self._update(item, picked=n)
        shutil.rmtree(home, ignore_errors=True)
        self.history.append({"role": "user", "text": f"[Kullanıcı {row['name']} çözümünü seçti; dosyaları projede: {', '.join(taken[:40])}]"})
        self._landed = set(taken)
        self._turn({"text": "Seçtiğim çözüm projeye kondu. Şimdi gerçekten dene; hata varsa düzelt, yoksa sonucu bana anlat.", "files": [], "typed": False})

    # ── bringing files into the project ───────────────────────────────────
    def _land(self, source: Path, base: dict[str, str], title: str) -> tuple[list[str], list[str]]:
        """Copy these files into the project. A file that is no longer what it was when the copy was made stays. (taken, left)"""
        from code_chat import engine
        self._new_turn()
        self._proof_new()
        self._read_project()
        self._ready_agent()
        ws, began, taken, left = engine._workspace(self._agent, self.folder), time.time(), [], []
        for rel, was in sorted(base.items()):
            self._check()
            p = source / rel
            says = self.project.verdict("Write", rel) if self.project is not None else ""
            try:
                if says == "deny" or studio._secret(rel) or _digest(ws._path(rel)) != was or not p.is_file() or p.is_symlink():
                    left.append(rel)
                    continue
                ws.save_bytes(rel, p.read_bytes())
                taken.append(rel)
            except (OSError, ValueError) as exc:
                _swallowed(exc)
                left.append(rel)
        self._item("notice", text=f"{title}: {len(taken)} dosya." + (f" Alınmayanlar (projede bu arada değişmiş ya da korunan): {', '.join(left[:12])}." if left else ""))
        self._finish(ws, "", began, False)
        return taken, left

    # ── a talk in a copy ──────────────────────────────────────────────────
    def copy_off(self):
        """A new conversation in a copy of this project."""
        room = self.store.parent / "kopyalar" / uuid.uuid4().hex[:8]
        to = room / self.folder.name
        try:
            base = lay_out(self.folder, to)
        except BaseException:
            shutil.rmtree(room, ignore_errors=True)
            raise
        (room / BASE).write_text(json.dumps({"from": str(self.folder), "files": base}), encoding="utf-8")
        twin = type(self)(to, None, self.store, self._brains)
        twin.title, twin.model, twin.mode = f"{self.folder.name} · ayrı kopya", self.model, self.mode if self.mode != "full" else "edits"
        if self._is_own():
            twin._make_own()
        twin._item("notice", text="Bu sohbet projenin bir kopyasında çalışır; asıl projeye dokunmaz. Beğenince /worktree al yaz, istemezsen /worktree sil. Gizli dosyalar ve kurulu paketler kopyalanmadı.")
        twin.save()
        return twin

    def copy_of(self) -> dict | None:
        """{"from": the real project, "files": …} when this talk works in a copy, else None."""
        try:
            f = self.folder.parent / BASE
            if self.folder.parent.parent != (self.store.parent / "kopyalar").resolve() or not f.is_file():
                return None
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            _swallowed(exc)
            return None

    def copy_changes(self) -> dict[str, str]:
        """{path: what it was in the real project} of what is new or different here."""
        kept = (self.copy_of() or {}).get("files") or {}
        return {rel: kept.get(rel, "") for p, rel in studio.carried(self.folder) if _digest(p) != kept.get(rel, "")}

    def bring_home(self, home) -> bool:
        """Give what changed here to `home`, a conversation about the real project, which takes it as work of its own. False when there is nothing."""
        base = self.copy_changes()
        if not base:
            return False
        home.send(f"/kopyadan-al {self.folder}", typed=True)
        return True

    def _home_take(self, source: str) -> None:
        folder = Path(source).resolve()
        if folder.parent.parent != (self.store.parent / "kopyalar").resolve():
            raise RuntimeError("Bu bir kopya değil.")
        said = json.loads((folder.parent / BASE).read_text(encoding="utf-8"))
        if Path(said["from"]).resolve() != self.folder:
            raise RuntimeError("Bu kopya başka bir projenin.")
        base = {rel: said["files"].get(rel, "") for p, rel in studio.carried(folder) if _digest(p) != said["files"].get(rel, "")}
        gone = sorted(rel for rel in said["files"] if not (folder / rel).is_file())
        taken, _left = self._land(folder, base, "Ayrı kopyadaki iş projeye alındı")
        if gone:
            self._item("notice", text=f"Kopyada silinen {len(gone)} dosya asıl projede duruyor: {', '.join(gone[:12])}. İstemiyorsan ajana sildir.")
        said["files"].update({rel: _digest(folder / rel) for rel in taken})
        (folder.parent / BASE).write_text(json.dumps(said), encoding="utf-8")
        self.history.append({"role": "user", "text": f"[Ayrı kopyada yapılan iş projeye alındı: {', '.join(taken[:40])}]"})


def _was(old: bytes | None) -> str:
    import hashlib
    return "" if old is None else hashlib.sha256(old).hexdigest()


__all__ = ["Racer", "Rivals", "lay_out"]
