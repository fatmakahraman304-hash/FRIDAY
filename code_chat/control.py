"""What the user steers a conversation with, the way Claude Code does it: rules and hooks around every step, going back to an earlier message,
a branch of the talk, commands of one's own with "!", jobs in the background, a goal to be reached, a question on the side, a real summary.

Mixed into engine.Session, whose fields it uses. No Qt.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from code_chat import project, studio
from code_chat.studio import _tool
from core.swallowed import note as _swallowed

EFFORTS = {"low": ("Az", "Kısa düşün, en doğrudan yolu seç, yalnız gereken dosyaları oku."), "medium": ("Orta", ""),
           "high": ("Çok", "Değiştirmeden önce ilgili bütün dosyaları oku, en az iki yolu tart, sınır durumlarını da dene."),
           "max": ("En çok", "Acele etme: ilgili her şeyi oku, seçenekleri tart, planı yaz, her adımı dene, kendi işini baştan okuyup eleştir ve bulduğun her kusuru düzelt.")}
STEPS = {"low": 0.5, "medium": 1, "high": 1.5, "max": 2.5}
MOST_JOBS, GOAL_ROUNDS = 6, 8
TOOLS = [_tool("job_output", "Arka planda çalışan bir komutun şu ana kadarki çıktısı.", ["id"], id={"type": "integer"}),
         _tool("stop_job", "Arka planda çalışan bir komutu durdur.", ["id"], id={"type": "integer"})]
NAMES = {t["name"] for t in TOOLS}
SUMMARY = ("Araç çağırma, yalnız yaz. Aşağıda bir kullanıcı ile kod ajanının konuşması var. Ajan işe bu özetle, konuşmayı görmeden sürecek. Türkçe, başlıklar altında yaz: "
           "1) Kullanıcının istekleri ve sözlerindeki kesin kurallar (kendi sözleriyle) 2) Verilen kararlar ve nedenleri 3) Dokunulan dosyalar ve her birinde ne yapıldığı "
           "4) Çıkan hatalar ve çözümleri, denemelerin sonucu 5) Yarım kalan ve sıradaki iş. Bilmediğini uydurma; dosya adlarını, işlev adlarını ve sayıları aynen yaz.")


class Job(studio.App):
    """A command that goes on while the talk does."""

    def __init__(self, n: int, command: str, folder: Path, argv: list[str], env: dict):
        super().__init__(folder, argv, env)
        self.n, self.command, self.began, self.code, self._last = n, command, time.time(), None, ""

    def said(self) -> str:
        try:
            self._last = super().said()
        except FileNotFoundError:                            # stopped: its file is gone, the last words are kept
            pass
        return self._last

    def stop(self) -> None:
        self.said()
        super().stop()

    def row(self) -> dict:
        return {"n": self.n, "command": self.command, "began": self.began, "running": self.running(), "code": self.proc.poll()}


_jobs: set[Job] = set()


def stop_jobs() -> None:
    for j in list(_jobs):
        _jobs.discard(j)
        if j.running():
            j.stop()


class Control:
    # ── rules and hooks around a step ─────────────────────────────────────
    def _read_project(self) -> None:
        s = self.settings
        self.project = project.Project(self.folder, self.store.parent, {"allow": s["rules_allow"], "ask": s["rules_ask"], "deny": s["rules_deny"]})
        if self.project.wants and not self.project.trusted and not self._told_trust:
            self._told_trust = True
            n, a = len(self.project.their_hooks), len(self.project.theirs["allow"])
            self._item("notice", text="Bu projenin .claude ayarlarında " + " ve ".join(x for x in (f"{n} kanca" if n else "", f"{a} kendiliğinden izin" if a else "") if x)
                       + " var. Sen okuyup güvenene kadar geçersiz: /hooks")

    def _names(self, name: str, args: dict) -> tuple[str, str]:
        """(the tool as Claude Code calls it, what it is about)"""
        if name == "use_connected_tool":
            which = str(args.get("name") or "")
            server, _, tool = which.removeprefix("mcp:").partition("/")
            return ("mcp__" + re.sub(r"[^\w-]", "_", server) + "__" + re.sub(r"[^\w-]", "_", tool) if which.startswith("mcp:") else "mcp__uygulama__" + re.sub(r"[^\w-]", "_", which.removeprefix("app:"))), which
        if name == "arena_design":
            return "WebFetch", "https://arena.ai/"
        target = str(args.get("command") or args.get("goal") or args.get("path") or args.get("url") or args.get("pattern") or args.get("query") or args.get("out") or "")
        tool = project.CLAUDE.get(name, name)
        return tool, self._plain(target) if tool in ("Read", "Write", "Edit") else target

    def _plain(self, path: str) -> str:
        """The path as a rule sees it: from the project's folder, without a/../b and links that would walk around the rule."""
        try:
            return (self.folder / path).resolve().relative_to(self.folder.resolve()).as_posix() if path else ""
        except (ValueError, OSError):
            return path                                      # outside the project: refused by the workspace anyway

    def _safe(self, text: str) -> str:
        """What a program printed, without keys: everything shaped like one, and the values of the project's own .env files."""
        from core.redact import HIDDEN, clean
        for f in self.folder.glob(".env*"):
            try:
                rows = f.read_text(encoding="utf-8", errors="replace").splitlines() if f.is_file() and not re.search(r"example|sample|template|ornek", f.name) else []
            except OSError as exc:
                _swallowed(exc)
                continue
            for value in (r.partition("=")[2].strip().strip("\"'") for r in rows if "=" in r and not r.lstrip().startswith("#")):
                if len(value) >= 6 and not re.fullmatch(r"\d+|true|false|localhost|development|production", value, re.I):
                    text = text.replace(value, HIDDEN)
        return clean(text)

    def _tool(self, ws, name: str, args: dict) -> tuple[str, bool]:
        """One step of the model: the project's and the owner's rules, the hooks before it, the step, the hooks after it."""
        args = args if isinstance(args, dict) else {}
        p = self.project
        if p is None:
            return self._safely(ws, name, args)
        tool, target = self._names(name, args)
        says = p.verdict(tool, target)
        if name == "shell" and says == "allow" and re.search(r"[`$(){}<>]", target):
            says = ""                                        # a rule speaks of whole commands; what is hidden inside one is asked
        if name == "move_file" and says != "deny":
            to = p.verdict(tool, self._plain(str(args.get("to") or "")))
            says = "deny" if to == "deny" else "ask" if "ask" in (to, says) else says if to == says else ""
        if says == "deny":
            self._item("tool", tool=name, target=target, status="fail", output="İzin kuralı buna kapalı.", diff="", add=0)
            return "Reddedildi: kullanıcının izin kuralları bunu yasaklıyor. Başka yoldan aynı şeyi yapma.", True
        data = {"session_id": self.id, "tool_name": tool, "tool_input": self._as_claude(name, args)}
        if p.hooks("PreToolUse", tool):
            why, words = self._beside(lambda: p.fire("PreToolUse", data, tool, self._check))
            if why:
                self._item("tool", tool=name, target=target, status="fail", output="Kanca durdurdu: " + why, diff="", add=0)
                return "Reddedildi: bir kanca bunu durdurdu: " + why, True
        self._ruled, self._why = says, ""
        try:
            if says == "ask" and tool in ("Read", "Grep", "Glob", "WebFetch", "WebSearch", "Task"):
                item = self._item("tool", tool=name, target=target, status="run", output="", diff="", add=0)
                if not self._allowed(item, "look"):
                    return "Kullanıcı buna izin vermedi." + self._reason(), not self._why
                self._update(item, status="ok")
            result, ok = self._safely(ws, name, args)
            if name == "search" and p.rules["deny"]:         # a closed folder is not read through the search either
                result = "\n".join(r for r in result.split("\n") if p.verdict("Read", self._plain(r.split(":", 1)[0])) != "deny") or "Bulunamadı."
        finally:
            self._ruled = ""
        if not ok and self._why:                             # a no with words is an instruction, not the end of the work
            result, ok = result + self._reason(), True
        if ok and p.hooks("PostToolUse", tool):
            why, words = self._beside(lambda: p.fire("PostToolUse", {**data, "tool_response": result[:20_000]}, tool, self._check))
            result += self._safe((f"\n[Kanca: {why}]" if why else "") + (f"\n{words}" if words else ""))
        return result, ok

    def _safely(self, ws, name: str, args: dict) -> tuple[str, bool]:
        """The step; whatever goes wrong in it is a result the model reads, never the end of the work, and no step stays open."""
        first = len(self.items)
        try:
            return self._step(ws, name, args)
        except (Exception, SystemExit) as exc:               # noqa: BLE001 - see above; Durdur alone passes
            if type(exc).__name__ in ("Stopped", "AgentCancelled"):
                raise
            _swallowed(exc)
            said = f"Hata: {type(exc).__name__}: {str(exc)[:300]}"
        finally:
            for i in self.items[first:]:
                if i["kind"] == "tool" and i.get("status") in ("run", "ask") and not self._stop.is_set():
                    self._update(i, status="fail", output=str(i.get("output") or "Bu adım tamamlanamadı."))
        return said, True

    def _reason(self) -> str:
        return f"\nKullanıcı bunun yerine şunu istedi: {self._why}" if self._why else ""

    def _as_claude(self, name: str, args: dict) -> dict:
        out = dict(args)
        if "path" in out:
            out["file_path"] = str(self.folder / str(out.pop("path")))
        for old, new in (("old", "old_string"), ("new", "new_string")):
            if old in out and name == "edit_file":
                out[new] = out.pop(old)
        return out

    # ── jobs in the background ────────────────────────────────────────────
    def _start_job(self, ws, item: dict, command: str) -> str:
        got = ws._commands(command)
        if len(got) != 1:
            return "Hata: arka planda tek bir komut çalışır; && ile birleştirme."
        for n in [n for n, j in self.jobs.items() if not j.running()][:-10]:
            _jobs.discard(self.jobs.pop(n))
        if sum(j.running() for j in self.jobs.values()) >= MOST_JOBS:
            return f"Hata: aynı anda en çok {MOST_JOBS} arka plan işi olur; önce birini durdur."
        n = max(self.jobs, default=0) + 1
        try:
            job = Job(n, command, self.folder, [ws._resolve_python(got[0][0]), *got[0][1:]], ws.child_env())
        except OSError as exc:
            return f"Hata: başlatılamadı: {exc}"
        self.jobs[n] = job
        _jobs.add(job)
        threading.Thread(target=self._mind, args=(job,), daemon=True, name=f"kod-is-{n}").start()
        self.on_event("jobs", [j.row() for j in self.jobs.values()])
        return f"Arka planda başladı: iş {n}. job_output(id={n}) ile bakılır, bitince haber gelir."

    def _mind(self, job: Job) -> None:
        code = job.proc.wait()
        if self.jobs.get(job.n) is not job or job.code == "stopped":
            return
        job.code = code
        text = f"Arka plan işi {job.n} bitti ({job.command[:80]}), çıkış kodu {code}."
        with self._lock:
            self._news.append(f"[{text} Çıktının sonu:]\n{self._safe(job.said())[-3000:]}")
        self._item("notice", text=text)
        self.on_event("jobs", [j.row() for j in self.jobs.values()])

    def stop_job(self, n: int) -> str:
        job = self.jobs.get(n)
        if job is None:
            return "Hata: böyle bir iş yok."
        if job.running():
            job.code = "stopped"
            job.stop()
        self.on_event("jobs", [j.row() for j in self.jobs.values()])
        return f"İş {n} durduruldu."

    def _job_tool(self, name: str, args: dict) -> str:
        try:
            n = int(args.get("id"))
        except (TypeError, ValueError):
            return "Hata: id bir sayı olmalı."
        job = self.jobs.get(n)
        item = self._item("tool", tool=name, target=job.command if job else str(n), status="run", output="", diff="", add=0)
        said = "Hata: böyle bir iş yok." if job is None else self.stop_job(n) if name == "stop_job" else ("Çalışıyor.\n" if job.running() else f"Bitti, çıkış kodu {job.proc.poll()}.\n") + self._safe(job.said())
        self._update(item, status="fail" if said.startswith("Hata") else "ok", output=said[-12000:])
        return said

    def _tell_news(self) -> None:
        with self._lock:
            news, self._news = self._news, []
        if news:
            self.history.append({"role": "user", "text": "\n\n".join(news)})

    # ── "!": the user's own command, in the talk ──────────────────────────
    def _bang(self, command: str) -> None:
        """Run what the user typed, in their own shell, without questions; the model sees it with the next message."""
        command = command.strip()
        self._item("user", text="!" + command, files=[])
        item = self._item("tool", tool="run", target=command, status="run", output="", diff="", add=0)
        self._state("Komutun çalışıyor")
        from code_chat import laptop
        from core.friday_agent import Workspace
        have = laptop.shells()
        kind = next(iter(have), "")
        shell = laptop.argv(kind, have[kind], command) if kind else [os.environ.get("SHELL") or "/bin/sh", "-c", command]
        job = studio.App(self.folder, shell, Workspace.child_env())
        end, stopped, shown = time.monotonic() + 1800, False, ""
        while job.running():
            if self._stop.wait(0.15) or time.monotonic() > end:
                stopped = True
                break
            now = self._safe(job.said())
            if now != shown:
                shown = now
                self._update(item, output=now[-12_000:])
        code, said = job.proc.poll(), self._safe(job.said())
        job.stop()
        self._update(item, status="stop" if stopped else "fail" if code else "ok", output=said[-12_000:] or "(çıktı yok)")
        self.history.append({"role": "user", "text": f"[Kullanıcı kendisi şu komutu çalıştırdı: {command}\n{'durduruldu' if stopped else f'çıkış kodu {code}'}]\n{said[-8000:]}"})
        if not self.title:
            self.title = "!" + command[:80]
            self.on_event("title", self.title)

    # ── going back, and branching ─────────────────────────────────────────
    def points(self) -> list[dict]:
        """The messages one can go back to, newest first: [{id, text, files}], files = how many were changed from there on."""
        out, changed = [], set()
        for i in reversed(self.items):
            if i["kind"] == "end":
                changed |= set(i.get("undo") or {})
            elif i["kind"] == "user" and not i.get("text", "").startswith("!"):
                out.append({"id": i["id"], "text": i.get("text") or "ek", "at": i["at"], "files": len(changed)})
        return out

    def rewind(self, item_id: str, code: bool = True, talk: bool = True) -> tuple[str, str]:
        """Back to just before this message. (what was done, the message's words so that they can be changed and sent again)"""
        with self._lock:
            if self.busy:
                return "Ajan çalışırken geri dönülemez; önce durdur.", ""
            at = next((n for n, i in enumerate(self.items) if i["id"] == item_id and i["kind"] == "user"), None)
            if at is None:
                return "Bu mesaj artık yok.", ""
            text, said = self.items[at].get("text") or "", []
            if code:
                for end in [i for i in reversed(self.items[at:]) if i["kind"] == "end" and i.get("undo")]:
                    said.append(self.undo(end["id"]))
            if talk:
                gone = self.items[at:]
                self.items = self.items[:at]
                n = next((n for n, h in enumerate(self.history) if h.get("mark") == item_id), None)
                self.history = self.history[:n] if n is not None else self._retold()
                self._close_calls("Bu adım geri alındı.")
                for i in gone:
                    if i["kind"] == "end" and code:
                        shutil.rmtree(self._undo_dir(i["id"]), ignore_errors=True)
                said.append("Sohbet bu mesajın öncesine döndü.")
            self.save()
        self.on_event("reload", None)
        return " ".join(x for x in said if x), text if talk else ""

    def _retold(self) -> list[dict]:
        """The model's memory made again from what the screen shows: that part of it had been summed up."""
        out = []
        for i in self.items[-60:]:
            if i["kind"] in ("user", "assistant") and i.get("text"):
                out.append({"role": "user", "text": i["text"], "mark": i["id"]} if i["kind"] == "user" else {"role": "assistant", "text": i["text"], "calls": []})
        while out and out[0]["role"] != "user":
            out.pop(0)
        return out

    def branch(self, name: str = ""):
        """A copy of this conversation that goes its own way; the files are the same ones."""
        with self._lock:
            if self.busy:
                raise RuntimeError("Ajan çalışırken dal açılamaz; önce durdur.")
            twin = type(self)(self.folder, None, self.store, self._brains)
            for key in ("title", "model", "mode", "created", "_last_brain", "goal", "dirs"):
                setattr(twin, key, getattr(self, key))
            twin.items, twin.history, twin.files = (json.loads(json.dumps(x, ensure_ascii=False, default=str)) for x in (self.items, self.history, self.files))
            twin.title = name.strip()[:200] or (self.title or "Sohbet") + " · dal"
            twin.updated = time.time()
            for tail in (".geri", ".ekler"):
                if (self.store / (self.id + tail)).is_dir():
                    shutil.copytree(self.store / (self.id + tail), self.store / (twin.id + tail))
            twin.temporary = self.temporary
            twin.save()
            return twin

    # ── a real summary ────────────────────────────────────────────────────
    def _ask_words(self, brains: list, history: list[dict], quiet_state: str = "") -> str:
        """One answer in words from the first of these models that gives one. '' when none does."""
        if quiet_state:
            self._state(quiet_state)
        for b in brains[:3]:
            began = time.monotonic()
            try:
                said = str(self._think(b, history, quiet=True)[0] or "").strip()
            except self._agent.BrainError as exc:
                self.usage.mark(b.name, False, time.monotonic() - began)
                _swallowed(exc)
                continue
            self.usage.mark(b.name, True, time.monotonic() - began)
            self._count(b, said, [])
            if said:
                return said
        return ""

    def _sum_up(self, pool: list, keep: int, focus: str = "") -> bool:
        """Put a written summary in the place of everything but the last `keep` rows."""
        start = max(0, len(self.history) - keep)
        while start and start < len(self.history) and self.history[start]["role"] == "tool":
            start -= 1
        old = self.history[:start]
        if len(old) < 3:
            return False
        rows = []
        for h in old:
            if h["role"] == "tool":
                rows.append(f"[{h['name']} sonucu] {str(h['result'])[:1500]}")
            else:
                rows.append(("KULLANICI: " if h["role"] == "user" else "AJAN: ") + str(h.get("text") or "")[:6000])
                rows += [f"[{c['name']}] {json.dumps(c['args'], ensure_ascii=False, default=str)[:600]}" for c in h.get("calls") or []]
        text = "\n".join(rows)
        most = max(60_000, int(self.settings["context"] * 0.7))
        if len(text) > most:
            text = text[:most // 4] + "\n… (ortası kısaltıldı) …\n" + text[-most * 3 // 4:]
        tools, system = self._agent.TOOLS, self._agent.SYSTEM
        self._agent.TOOLS, self._agent.SYSTEM = [], SUMMARY + (f"\nKullanıcı özellikle şunun korunmasını istedi: {focus}" if focus else "")
        try:
            said = self._ask_words(pool, [{"role": "user", "text": text}], "Sohbeti özetliyor")
        finally:
            self._agent.TOOLS, self._agent.SYSTEM = tools, system
        if len(said) < 80:
            return False
        self.history[:start] = [{"role": "user", "text": "[Bu sohbetin önceki kısmının özeti:]\n" + said[:30_000]}]
        if len(self.history) > 1 and self.history[1]["role"] == "user" and keep == 0:
            self.history.insert(1, {"role": "assistant", "text": "Anladım.", "calls": []})
        self._item("notice", text="Sohbetin önceki kısmı özetlendi.", summary=said[:30_000])
        return True

    def _compact_now(self, focus: str) -> None:
        before = self.context()
        self._ready_agent()
        if not self._sum_up(self._pool(), 0, focus):
            budget, self._agent.CONTEXT_BUDGET = self._agent.CONTEXT_BUDGET, 0
            try:
                self._agent._shrink(self.history)
            finally:
                self._agent.CONTEXT_BUDGET = budget
        self._item("notice", text=f"Bağlam %{before} doluydu, şimdi %{self.context()}.")

    # ── a goal ────────────────────────────────────────────────────────────
    def _short_of_goal(self, pool: list, brain) -> str:
        """What is still missing for the goal, or '' when it is reached (or cannot be judged)."""
        goal = self.goal
        last = next((i["text"] for i in reversed(self.items) if i["kind"] == "assistant"), "")
        done = [f"{i['tool']} {i.get('target', '')[:120]}: {i['status']} {str(i.get('output') or '')[-400:]}" for i in self.items[-40:] if i["kind"] == "tool"]
        tools, system = self._agent.TOOLS, self._agent.SYSTEM
        self._agent.TOOLS, self._agent.SYSTEM = [], ("Araç çağırma. Bir ajanın hedefe gerçekten ulaşıp ulaşmadığını kanıta bakarak denetliyorsun; ajanın sözü tek başına kanıt değildir. "
                                                    "Ulaştıysa yalnız TAMAM yaz. Ulaşmadıysa eksik kalanı en çok üç cümleyle yaz.")
        try:
            said = self._ask_words([*pool, brain], [{"role": "user", "text": f"HEDEF: {goal}\n\nSON ADIMLAR:\n" + "\n".join(done) + f"\n\nAJANIN SON SÖZÜ:\n{last[:4000]}"}], "Hedefe bakıyor")
        finally:
            self._agent.TOOLS, self._agent.SYSTEM = tools, system
        if not said or re.match(r"\W*TAMAM\b", said.upper()):
            self.goal = ""
            self._item("notice", text=f"Hedefe ulaşıldı: {goal}" if said else "Hedef denetlenemedi; ajan burada durdu.")
            self.on_event("goal", "")
            return ""
        return said[:2000]

    # ── a question on the side ────────────────────────────────────────────
    def aside(self, question: str) -> dict:
        """Answered from what was said so far, at any time, without becoming part of the talk."""
        from code_chat import engine
        item = self._item("btw", text=question, answer="", status="run")
        history = [dict(h) for h in self.history[-80:]]
        while history and history[0]["role"] != "user":
            history.pop(0)
        if history and history[-1].get("calls"):
            history.pop()

        def go():
            try:
                agent = engine.load_agent()
                agent.TOOLS = []
                agent.SYSTEM = "Araç çağırma. Aşağıdaki kod konuşmasını biliyorsun. Kullanıcının araya sıkıştırdığı soruyu yalnız bildiklerinle, kısa ve Türkçe cevapla; bilmiyorsan söyle."
                agent._shrink(history)
                for h in history:
                    for key in [k for k in h if k.startswith("raw_")]:
                        h.pop(key)
                off, said = set(self.settings["off"]), ""
                pool = [b for b in (self._brains() if self._brains else agent.brains()) if b.name not in off]
                pool.sort(key=lambda b: (b.name != self.model, b.name in self.usage.resting()))
                for b in pool[:3]:
                    try:
                        said = str(b.turn([*history, {"role": "user", "text": f"[Yan soru] {question}"}])[0] or "").strip()
                    except agent.BrainError as exc:
                        _swallowed(exc)
                        continue
                    self.usage.add(b.name, None, sum(len(str(h)) for h in history), len(said))
                    if said:
                        break
                self._update(item, answer=said or "Hiçbir model yanıt vermedi.", status="ok" if said else "fail")
            except Exception as exc:                         # noqa: BLE001 - shown where the answer would stand
                self._update(item, answer=f"{type(exc).__name__}: {exc}", status="fail")
            self.save()
        threading.Thread(target=go, daemon=True, name="kod-yan-soru").start()
        return item

    # ── how full, and with what ───────────────────────────────────────────
    def context_parts(self) -> list[tuple[str, int]]:
        """[(what, characters)] of a request as it would go out now; the last row is the room that is left."""
        size = lambda x: len(json.dumps(x, ensure_ascii=False, default=str))                                  # noqa: E731
        from code_chat import crew, engine, insight, laptop
        agent = self._agent or engine.load_agent()
        skills = "\n".join(f"- {s['name']}: {s['about'][:200]}" for s in self.skills.all(self.folder) if s["on"])
        tools = size([t for t in engine._ALL_TOOLS(agent) + self._more() + studio.TOOLS + laptop.TOOLS + insight.TOOLS + [crew.TOOL]])
        talk = sum(size({k: v for k, v in h.items() if not k.startswith("raw_") and k != "result"}) for h in self.history)
        got = sum(size(h["result"]) for h in self.history if h["role"] == "tool")
        rows = [("Temel yönergeler", len(engine.SYSTEM)), ("Araçlar", tools), ("Proje kuralları", len(self._guide)), ("Harita ve hafıza", len(self._room_map)), ("Eklentiler", len(skills)), ("Konuşma", talk), ("Araç sonuçları", got)]
        return rows + [("Boş yer", max(0, self.settings["context"] - talk - got))]


__all__ = ["Control", "EFFORTS", "Job", "NAMES", "TOOLS", "stop_jobs"]
