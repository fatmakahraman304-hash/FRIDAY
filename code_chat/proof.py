"""Kod Ajanı tries its own work before it says it is done, without being told.

When code was changed, the turn does not end until the kind of work was really tried after the last change: a page with something moving on it
in a browser (try_page), a program with a window on the screen (use_computer), a program that talks in a console (console), anything else by
running it. What went wrong goes back to the model, a few times at most; what could not be tried is said openly on the end card.

It may do this without a question only when the owner's setting says so, only for the project's own programs, and only in a project that was
begun here or that the owner has allowed once: a folder that came from somewhere else can do anything when it is started. Installing, sending,
deleting and the like are asked as ever. No Qt.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from core.swallowed import note as _swallowed

MODES = {"oto": "Kendiliğinden dene", "sor": "Dene, ama her seferinde sor", "kapali": "Yalnız çalıştır, uygulamayı kullanma"}
MOST = 3                          # times the work is sent back for a real try
NOTICE = 5                        # seconds between "I take the mouse" and taking it
BUSY = 4.0                        # the owner is at the mouse or keyboard when the last touch is younger than this
PATIENCE = 90                     # seconds to wait for the owner's hands to rest; after that it is asked
PAGE = {".html", ".htm", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte"}
MOVES = re.compile(r"<script|\bon(?:click|input|change|submit)\s*=|<form|<button", re.I)
WINDOW = re.compile(r"^\s*(?:from|import)\s+(?:tkinter|customtkinter|PyQt\d|PySide\d|wx|kivy|pygame|arcade|dearpygui|flet|webview)\b|\busing\s+System\.Windows(?:\.Forms)?\b|javafx\.|\bjavax\.swing\b", re.M)
TALKS = re.compile(r"(?<![\w.])input\s*\(|\breadline\b|\bConsole\.ReadLine\b|\bScanner\s*\(\s*System\.in", re.M)
_TESTS = re.compile(r"(?:^|/)(?:tests?|__tests__)/|(?:^|/)test_[^/]*$|[._-](?:test|spec)\.\w+$", re.I)
_STARTS = re.compile(r"\b(?:python[\d.]*|py|node|npm|pytest|dotnet|go|cargo|java)\b|\.(?:ps1|bat|cmd|exe|sh|py|js)\b", re.I)
_NO_WAY = re.compile(r"yanıt vermedi|kullanılamıyor|kurulu değil|playwright|BrowserType\.launch|Executable doesn't exist|distribution 'chrome'", re.I)
WHAT = {"web": "sayfa tarayıcıda kullanılarak", "window": "program ekranda açılıp kullanılarak", "talk": "program konsolda konuşularak", "run": "kod çalıştırılarak"}
_HOW = {"web": "try_page ile sayfayı aç, düğmelere bas, formu doldur, oyunsa birkaç hamle oyna; çıkması gereken yazıyı ya da sonucu denetle.",
        "window": "Programı run background=true ile aç, look_at_screen window=… ile bak, use_computer ile asıl işini başından sonuna bir kez yaptır (gir, bas, sonucu gör), sonra kapat.",
        "talk": "console start ile başlat, type ile sorularına cevap ver, ekranını oku, stop ile kapat. Yanlış bir cevap da dene.",
        "run": "run ya da check_project ile çalıştır; asıl işini yapıp doğru sonucu verdiğini gör."}


def kind(folder: Path, changed) -> str:
    """How this work is really tried: web, window, talk, run, or '' when there is nothing to run."""
    from code_chat.engine import CODE
    files = [p for p in sorted(changed) if Path(p).suffix.lower() in CODE | PAGE and (folder / p).is_file()]
    if not files:
        return ""
    words = {}
    for p in files[:200]:
        if not _TESTS.search(p):
            try:
                words[p] = (folder / p).read_text(encoding="utf-8", errors="replace")[:400_000]
            except OSError as exc:
                _swallowed(exc)
    if any(WINDOW.search(t) for t in words.values()):
        return "window"
    if any(TALKS.search(t) for p, t in words.items() if Path(p).suffix.lower() not in PAGE):
        return "talk"
    pages = [p for p in words if Path(p).suffix.lower() in PAGE]
    if pages and _shown_in_browser(folder, pages, words):
        return "web"
    return "run" if any(Path(p).suffix.lower() in CODE for p in files) else ""


def _shown_in_browser(folder: Path, pages: list[str], words: dict) -> bool:
    if any(Path(p).suffix.lower() in (".html", ".htm") and MOVES.search(words[p]) or Path(p).suffix.lower() in (".jsx", ".tsx", ".vue", ".svelte") for p in pages):
        return True
    names = [Path(p).name for p in pages if Path(p).suffix.lower() in (".js", ".mjs", ".ts")]
    if not names:
        return False
    for page in [*folder.glob("*.html"), *folder.glob("*/*.html")][:20]:              # a script that a page here loads
        try:
            text = page.read_text(encoding="utf-8", errors="replace")[:400_000]
        except OSError:
            continue
        if any(n in text for n in names):
            return True
    return False


def own_program(ws, command: str) -> bool:
    """Does this only start the project's own code or its own tests? Installing, sending and one-line code are not that."""
    got = ws._commands(command) or []
    if not got:
        return False
    for t in got:
        exe, rest = re.sub(r"\.exe$", "", t[0].lower().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]), t[1:]
        first = rest[0] if rest else ""
        if re.fullmatch(r"python[\d.]*|py", exe):
            if first == "-m":
                if (rest[1:2] or [""])[0] not in ("pytest", "unittest", "compileall", "py_compile"):
                    return False
            elif not _inside(ws.root, first, (".py", ".pyw")):
                return False
        elif exe == "node":
            if first != "--test" and not _inside(ws.root, first, (".js", ".mjs", ".cjs")):
                return False
        elif exe in ("npm", "pnpm", "yarn"):
            if first not in ("test", "start") and not (first == "run" and len(rest) > 1):
                return False
        elif exe in ("cargo", "go", "dotnet"):
            if first not in ("run", "test", "build"):
                return False
        elif exe != "pytest":
            return False
    return True


def _inside(root: Path, name: str, ends: tuple) -> bool:
    if not name or name.startswith("-") or not name.lower().endswith(ends):
        return False
    try:
        p = (root / name).resolve()
        return p.is_relative_to(root) and p.is_file()
    except (OSError, ValueError):
        return False


class Proof:
    """The part of a conversation that proves its own work. Mixed into engine.Session, whose fields it uses."""

    # ── whose project is it ───────────────────────────────────────────────
    def _own_file(self) -> Path:
        return self.store.parent / "deneme.json"

    def _is_own(self) -> bool:
        from core import statefile
        return bool(statefile.read(self._own_file(), {}, {"*": False}).get(str(self.folder)))

    def _make_own(self) -> None:
        from core import statefile
        self._own_file().parent.mkdir(parents=True, exist_ok=True)
        rows = statefile.read(self._own_file(), {}, {"*": False})
        rows.pop(str(self.folder), None)
        statefile.write(self._own_file(), dict([*rows.items(), (str(self.folder), True)][-500:]))

    def _new_here(self) -> None:
        """A folder that is empty when the work begins is this chat's own project."""
        try:
            if not any(self.folder.iterdir()):
                self._make_own()
        except OSError as exc:
            _swallowed(exc)

    def _alone(self) -> bool:
        """May the agent try its work without a question, as far as settings and mode go?"""
        return self.settings["own_test"] == "oto" and self.mode in ("edits", "full") and self._ruled != "ask"

    def _try_ok(self, ws, item: dict, command: str) -> bool | None:
        """For starting the project's own program: True go on, False the owner said no, None: this is not such a start."""
        if not self._alone() or not ws.changed or not own_program(ws, command):
            return None
        if self._is_own():
            return True
        ok = self._allowed(item, "try")
        if ok and self._said == "always":
            self._make_own()
        return ok

    def _screen_ok(self, item: dict, args: dict) -> bool:
        """May it take the screen and the mouse without a question? Only to try the program it has just written and started, after a short notice."""
        if not (self._alone() and self._is_own() and self._changed_now and any(j.running() for j in self.jobs.values())):
            return False
        if item["tool"] == "look_at_screen" and not str(args.get("window") or "").strip():
            return False                                     # the front window could be anything
        from core.away import input_idle_seconds
        end = time.monotonic() + PATIENCE
        try:
            while (idle := input_idle_seconds()) is not None and idle < BUSY:
                self._state("Bilgisayarı kullanıyorsun; elin durunca deneyeceğim")
                if time.monotonic() > end:
                    return False
                self._check()
                time.sleep(0.25)
            if item["tool"] == "use_computer":
                for left in range(NOTICE, 0, -1):
                    self.on_event("hand", f"{left} saniye sonra programı kendim deneyeceğim. İstemiyorsan Durdur'a bas.")
                    if self._stop.wait(1):
                        self._check()
        finally:
            self.on_event("hand", "")
        self._log(item, "screen", "own_test")
        return True

    # ── was it tried ──────────────────────────────────────────────────────
    def _proof_new(self) -> None:
        self._stamp, self._proved, self._failed, self._asked_proof, self._changed_now, self._why_not = None, set(), "", 0, False, ""
        self._steps_then = -1

    def _mark_now(self, ws):
        from code_chat.engine import CODE
        out = []
        for p in sorted(ws.changed):
            if Path(p).suffix.lower() in CODE | PAGE | {".css"}:
                try:
                    st = (self.folder / p).stat()
                    out.append((p, st.st_mtime_ns, st.st_size))
                except OSError:
                    out.append((p, 0, 0))
        return tuple(out)

    def _note_proof(self, ws, name: str, args: dict, result: str) -> None:
        """After each step: what it changed makes the old tries worthless, what it tried counts."""
        now = self._mark_now(ws)
        if now != self._stamp:
            self._stamp, self._proved, self._failed = now, set(), ""
            self._changed_now = bool(now)
        if name in ("write_file", "edit_file", "move_file") or not self._changed_now:
            return
        item = next((i for i in reversed(self.items) if i["kind"] == "tool" and i.get("tool") == name), {})
        fine, what = item.get("status") == "ok", ""
        if not fine and name in ("try_page", "use_computer") and result.startswith("Hata:") and _NO_WAY.search(result) and "deneme geçmedi" not in result:
            self._why_not = " ".join(result.removeprefix("Hata:").split())[:300]      # this computer cannot, the work is not to blame
            return
        if name == "try_page":
            what = "web" if any(isinstance(x, dict) and x.get("do") in ("click", "fill", "press") for x in args.get("steps") or []) else ""      # looking is not trying
        elif name == "use_computer":
            what = "window"
        elif name == "console":
            if args.get("action") == "type":
                what, fine = "talk", fine and not re.search(r"çıkış kodu (?!0\b|None)", result.split("\n", 1)[0])
        elif name == "check_project" or name in ("run", "shell") and not args.get("background"):
            command = str(args.get("command") or "")
            starts = name == "check_project" or (own_program(ws, command) if name == "run" else bool(_STARTS.search(command)))
            if starts and (not ws.dirty_since_test if fine else item.get("status") == "fail" and "İzin verilmedi" not in str(item.get("output"))):
                what = "run"
        if not what:
            return
        if fine:
            self._proved.add(what)
            self._failed = ""
            ws.dirty_since_test = False
        else:
            self._failed = " ".join(result.split())[:600]

    def _unproved(self, ws) -> str:
        """What the model is told when its work was not really tried, or ''."""
        if self.settings["own_test"] == "kapali" or self.mode == "plan" or not self._changed_now:
            return ""
        want = kind(self.folder, ws.changed)
        if not want:
            return ""
        if self._failed:
            return ("[Otomatik denetim] Son deneme hata verdi ve hâlâ düzelmiş görünmüyor: " + self._failed
                    + "\nNedenini bul, düzelt ve aynı denemeyi yeniden yap. Hata programında değil denemendeyse denemeyi düzelt.")
        if want in self._proved:
            return ""
        if want in ("window", "web", "talk") and self._cannot(want):
            return "" if self._proved else self._ask_for("run")
        return self._ask_for(want)

    @staticmethod
    def _ask_for(want: str) -> str:
        return ("[Otomatik denetim] Son değişiklikten sonra yaptığın iş gerçekten denenmedi. Kullanıcı senden bunu kendiliğinden yapmanı istiyor. " + _HOW[want]
                + " Hata çıkarsa kök nedeni düzelt ve yeniden dene; hata yoksa sonucu yaz. Gerçekten denenemiyorsa nedenini tek cümleyle söyle.")

    def _cannot(self, want: str) -> str:
        """Why this computer cannot try such work, or ''. Kept for the end card."""
        if want == "window" and not self._why_not:
            try:
                from core import screenact
                fine, why = screenact.available()
                self._why_not = "" if fine else f"bu bilgisayarda fare ve klavye kullanılamıyor ({why})"
            except (Exception, SystemExit) as exc:           # noqa: BLE001 - no screen here at all
                self._why_not = f"ekran kullanılamıyor ({type(exc).__name__})"
        return self._why_not

    def _untried(self, ws) -> str:
        """For the end card: what was not really tried, in the owner's words; '' when all is well."""
        if self.settings["own_test"] == "kapali" or not self._changed_now:
            return ""
        want = kind(self.folder, ws.changed)
        if self._failed:
            return "Son deneme hata verdi, düzelmedi."
        if not want or want in self._proved:
            return ""
        return f"Gerçek denemesi yapılmadı: {WHAT[want]} denenmesi gerekirdi" + (f"; {self._why_not}" if self._why_not else "") + "."

    def _once_more(self) -> bool:
        """Send the work back for a try? Not for ever, and not when the last time brought no step at all: then the model has said why it cannot."""
        steps = sum(i["kind"] == "tool" for i in self.items)
        if self._asked_proof >= MOST or steps == self._steps_then:
            return False
        self._asked_proof, self._steps_then = self._asked_proof + 1, steps
        self._take_back()
        self._item("notice", text="Son deneme hata verdi; ajan düzeltip yeniden deniyor." if self._failed else "Ajan yaptığını şimdi kendisi deniyor.")
        return True

    def _take_back(self) -> None:
        """"It is ready", said before it was tried, leaves the screen; the model keeps it in its memory."""
        with self._lock:
            early = self.items[-1] if self.items and self.items[-1]["kind"] == "assistant" else None
            if early:
                self.items.remove(early)
        if early:
            self.on_event("drop", early["id"])

    # ── words the owner understands ───────────────────────────────────────
    def _plainly(self, ws, brain, pool) -> None:
        """A closing message that is too thin or too technical is written once more, from what really happened."""
        said = next((i for i in reversed(self.items) if i["kind"] in ("assistant", "user")), None)
        if not self.settings["plain_end"] or not said or said["kind"] != "assistant" or not ws.changed or not hard(said["text"]):
            return
        files = ", ".join(sorted(ws.changed)[:20])
        ask = PLAIN.format(wish=self._wish[:3000], said=said["text"][:6000], files=files, tried="; ".join(self._tried()) or "hiçbir şey denenmedi", missing=self._untried(ws) or "yok")
        self._state("Sonucu anlatıyor")
        other = next((b for b in pool if b.name != brain.name), brain)
        try:
            new = str(self._think(other, [{"role": "user", "text": ask}], quiet=True)[0] or "").strip()
            self._count(other, new, [])
        except Exception as exc:                             # noqa: BLE001 - the work is done: only Durdur may still end the turn here
            if type(exc).__name__ in ("Stopped", "AgentCancelled"):
                raise
            _swallowed(exc)
            return
        if len(new) < 80 or re.match(r"\s*[{\[]", new):
            return
        self._update(said, text=new, first=said["text"])
        row = next((h for h in reversed(self.history) if h["role"] == "assistant"), None)
        if row is not None:
            row["text"] = new


PLAIN = ("Araç çağırma, yalnız metin yaz. Bir kod işi bitti; kapanış mesajını kod bilmeyen kullanıcı için yeniden yaz. Yalnız aşağıdaki bilgilere dayan, hiçbir şey ekleme ya da "
         "olduğundan iyi gösterme; denenmeyeni denenmiş gibi yazma. Sıra: 1) sonuç, 2) onun için ne değişti, nereden açılır, nasıl kullanılır, 3) nasıl denendi ve ne görüldü, 4) eksik ya da emin "
         "olunmayan şey, 5) ondan bir şey gerekiyorsa adım adım. Kısa cümleler, gündelik Türkçe, en çok 12 satır. Başlık atma, övünme.\n\n"
         "İSTEK:\n{wish}\n\nAJANIN YAZDIĞI:\n{said}\n\nDEĞİŞEN DOSYALAR: {files}\nADIMLARDAN GERÇEK DENEMELER: {tried}\nDENENMEYEN: {missing}")
_JARGON = re.compile(r"`[^`\n]+`|\b\w+\.(?:py|js|ts|tsx|jsx|css|html|json)\b|\b\w+\(\)|\b(?:refactor|commit|endpoint|callback|state|props|render|import|class|async|regex|handler|util|module|backend|frontend)\w*\b", re.I)


def hard(text: str) -> bool:
    """Too thin to tell anything, or so full of technical words that only a programmer could follow."""
    plain = re.sub(r"```.*?```", " ", text, flags=re.S)
    words = len(plain.split())
    return words < 18 or len(_JARGON.findall(plain)) > max(5, words * 0.12)


__all__ = ["MODES", "Proof", "hard", "kind", "own_program"]
