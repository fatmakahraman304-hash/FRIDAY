"""The working side of Kod Ajanı: the project's files, an editor with tabs, real terminals, and the finder (Ctrl+P, Ctrl+Shift+P, Ctrl+Shift+F).

The editor and the terminal are pages of our own (web/, built by tools/kod_editoru) in Qt's browser; they show text and send keys, and this side
alone reads and writes files. view.py puts the pieces into its window.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QFile, QIODevice, QObject, QSize, Qt, QTimer, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from code_chat import index, pty, studio
from code_chat.look import MONO_CSS, P, font, glyph_button, icon, label, menu, scroll_css, shorten
from core.swallowed import note as _swallowed

WEB = Path(__file__).resolve().parent / "web"
HIDDEN = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".idea", ".vs"}
BIG = 4_000_000
PATH, FOLDER = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _tell(signal, *args) -> None:
    """Emit from a worker thread; a window that was closed meanwhile needs no answer."""
    try:
        signal.emit(*args)
    except RuntimeError:
        print("[KodAjani] pencere kapandı, sonuç bırakıldı")


def _print(data: bytes) -> bytes:
    return hashlib.blake2b(data, digest_size=16).digest()


# ── files, as the editor needs them ──────────────────────────────────────────
class Desk:
    """Reads and writes the open files of one folder. Line ends and the mark at the beginning stay as they were; a file changed by somebody else is not written over."""

    def __init__(self, folder: Path):
        self.folder, self.known = Path(folder).resolve(), {}

    def path(self, rel: str) -> Path:
        p = (self.folder / rel).resolve()
        if self.folder not in p.parents or ".git" in p.relative_to(self.folder).parts:
            raise OSError("Bu yol proje klasörünün dışında.")
        return p

    def read(self, rel: str) -> tuple[str, bool]:
        """(text, may it be changed). Raises OSError with the reason."""
        p = self.path(rel)
        if p.stat().st_size > BIG:
            raise OSError("Dosya editör için çok büyük.")
        mark, data = p.stat().st_mtime_ns, p.read_bytes()
        if b"\0" in data[:8000] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise OSError("Bu bir metin dosyası değil.")
        bom = data.startswith(b"\xef\xbb\xbf")
        try:
            text, sure = data.decode("utf-8-sig"), True
        except UnicodeDecodeError:
            text, sure = data.decode("cp1254", "replace"), False           # shown; saving it as UTF-8 would change every Turkish letter for other programs
        self.known[rel] = (mark, "\r\n" in text, bom, _print(data))
        return text.replace("\r\n", "\n"), sure

    def write(self, rel: str, text: str, force: bool = False) -> str:
        """'' when saved, "stale" when the file on the disk is no longer the one that was read, else the reason."""
        try:
            p = self.path(rel)
            _mark, crlf, bom, was = self.known.get(rel, (0, False, False, b""))
            if p.exists() and not force and _print(p.read_bytes()) != was:      # by what is in it: two saves within one tick of the clock carry the same time
                return "stale"
            data = (b"\xef\xbb\xbf" if bom else b"") + (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")
            p.parent.mkdir(parents=True, exist_ok=True)
            handle, name = tempfile.mkstemp(prefix=".kod-", suffix=".yaziliyor", dir=p.parent)
            try:
                with os.fdopen(handle, "wb") as f:
                    f.write(data)
                if p.exists():
                    shutil.copymode(p, name)
                os.replace(name, p)
            finally:
                Path(name).unlink(missing_ok=True)
            self.known[rel] = (p.stat().st_mtime_ns, crlf, bom, _print(data))
            return ""
        except (OSError, UnicodeEncodeError) as exc:
            return str(exc)[:200] or type(exc).__name__

    def moved(self, rel: str) -> bool:
        """Did the file change since it was read?"""
        try:
            return rel in self.known and self.path(rel).stat().st_mtime_ns != self.known[rel][0]
        except OSError:
            return False


def git_marks(folder: Path) -> dict[str, str]:
    """{path: "M" changed | "A" new | "D" deleted | "R" moved | "U" conflict}; {} where there is no git."""
    if not shutil.which("git"):
        return {}
    try:
        r = subprocess.run(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, **_HIDE)
        top = subprocess.run(["git", "rev-parse", "--show-prefix"], cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, **_HIDE).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        _swallowed(exc)
        return {}
    out, rows = {}, r.stdout.decode("utf-8", "replace").split("\0") if not r.returncode else []
    i = 0
    while i < len(rows):
        row = rows[i]
        i += 1
        if len(row) < 4:
            continue
        code, rel = row[:2], row[3:]
        if code[0] in "RC":
            i += 1
        kind = "U" if "U" in code or code in ("AA", "DD") else "A" if "?" in code or "A" in code else "D" if "D" in code else "R" if "R" in code else "M"
        if rel.startswith(top):
            out[rel[len(top):]] = kind
    return out


def _ruff() -> str:
    beside = Path(os.sys.executable).with_name("ruff.exe" if os.name == "nt" else "ruff")
    return str(beside) if beside.is_file() else shutil.which("ruff") or ""


def faults(rel: str, text: str) -> list[dict]:
    """[{line, col, kind, text}] of one file as it stands in the editor. Nothing of it is run."""
    end, out = Path(rel).suffix.lower(), []
    if end in (".py", ".pyw"):
        try:
            import ast
            ast.parse(text)
        except SyntaxError as exc:
            return [{"line": exc.lineno or 1, "col": exc.offset or 1, "kind": "error", "text": f"Sözdizimi: {exc.msg}"}]
        except ValueError as exc:
            return [{"line": 1, "col": 1, "kind": "error", "text": str(exc)}]
        exe = _ruff()
        if exe:
            r = subprocess.run([exe, "check", "--quiet", "--output-format", "json", "--stdin-filename", Path(rel).name, "-"], input=text, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, **_HIDE)
            for x in json.loads(r.stdout or "[]")[:200]:
                out.append({"line": x["location"]["row"], "col": x["location"]["column"], "kind": "warning", "text": f"{x['message']} ({x['code']})"})
    elif end in (".json", ".webmanifest"):
        try:
            json.loads(text or "null")
        except ValueError as exc:
            out.append({"line": getattr(exc, "lineno", 1), "col": getattr(exc, "colno", 1), "kind": "error", "text": f"JSON: {getattr(exc, 'msg', exc)}"})
    elif end in (".js", ".mjs", ".cjs") and shutil.which("node"):
        with tempfile.TemporaryDirectory() as room:
            f = Path(room) / ("a.mjs" if end == ".mjs" or re.search(r"^\s*(?:import|export)\s", text, re.M) else "a.cjs")
            f.write_text(text, encoding="utf-8")
            r = subprocess.run([shutil.which("node"), "--check", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, **_HIDE)
        m = re.search(r"a\.[mc]js:(\d+)", r.stderr)
        if r.returncode and m:
            out.append({"line": int(m[1]), "col": 1, "kind": "error", "text": next((x for x in r.stderr.splitlines() if "Error" in x), "Sözdizimi hatası")})
    return out


def formatted(folder: Path, rel: str, text: str) -> str:
    """The text tidied by the tool of its language. Raises RuntimeError with the reason."""
    end, argv = Path(rel).suffix.lower(), None
    if end in (".json", ".webmanifest"):
        try:
            return json.dumps(json.loads(text), ensure_ascii=False, indent=2) + "\n"
        except ValueError as exc:
            raise RuntimeError(f"JSON bozuk: {exc}") from None
    if end in (".py", ".pyw"):
        argv = [_ruff(), "format", "--quiet", "--stdin-filename", Path(rel).name, "-"] if _ruff() else [shutil.which("black"), "-q", "-"] if shutil.which("black") else None
    elif end in (".js", ".mjs", ".jsx", ".ts", ".tsx", ".css", ".scss", ".html", ".vue", ".md", ".yml", ".yaml"):
        mine = Path(folder) / "node_modules" / ".bin" / ("prettier.cmd" if os.name == "nt" else "prettier")
        exe = str(mine) if mine.is_file() else shutil.which("prettier")
        argv = [exe, "--stdin-filepath", rel] if exe else None
    elif end == ".go" and shutil.which("gofmt"):
        argv = [shutil.which("gofmt")]
    elif end == ".rs" and shutil.which("rustfmt"):
        argv = [shutil.which("rustfmt"), "--emit", "stdout"]
    if not argv:
        raise RuntimeError("Bu dil için biçimlendirici kurulu değil" + (" (terminalde: pip install ruff)." if end == ".py" else " (terminalde: npm install -g prettier)." if end in (".js", ".ts", ".tsx", ".jsx", ".css", ".html") else "."))
    r = subprocess.run(argv, input=text, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=folder, timeout=30, **_HIDE)
    if r.returncode or not r.stdout and text.strip():
        raise RuntimeError("Biçimlendirilemedi: " + (r.stderr.strip().splitlines() or ["sözdizimi hatası olabilir"])[-1][:200])
    return r.stdout


# ── a page of our own ────────────────────────────────────────────────────────
class _Ear(QObject):
    heard = pyqtSignal(str, object)

    @pyqtSlot(str, str)
    def said(self, what: str, data: str):
        self.heard.emit(what, json.loads(data))


class Page(QWidget):
    """web/<name>.html. run() before it is ready waits its turn."""
    heard = pyqtSignal(str, object)

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.ready, self._wait, self.view = False, [], None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        try:
            from PyQt6.QtWebChannel import QWebChannel
            from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
            from PyQt6.QtWebEngineWidgets import QWebEngineView
        except ImportError:
            note = label("Editör ve terminal için PyQt6-WebEngine gerekiyor:\npip install PyQt6-WebEngine", 14, P.DIM, wrap=True)
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(note)
            return
        home = QUrl.fromLocalFile(str(WEB / (name + ".html")))

        class Own(QWebEnginePage):
            def acceptNavigationRequest(self, url, _kind, _main):
                return url == home

            def javaScriptConsoleMessage(self, level, text, line, _source):
                if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                    print(f"[KodAjani] {name}.html:{line} {text[:300]}")
        self.view = QWebEngineView(self)
        self._profile = QWebEngineProfile(self.view)
        page = Own(self._profile, self.view)
        page.setBackgroundColor(QColor(P.PAGE))
        script, f = QWebEngineScript(), QFile(":/qtwebchannel/qwebchannel.js")
        f.open(QIODevice.OpenModeFlag.ReadOnly)
        script.setSourceCode(bytes(f.readAll()).decode())
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        page.scripts().insert(script)
        self._ear, channel = _Ear(self), QWebChannel(page)
        self._ear.heard.connect(self._heard)
        channel.registerObject("py", self._ear)
        page.setWebChannel(channel)
        self.view.setPage(page)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.setUrl(home)
        lay.addWidget(self.view)

    def _heard(self, what, data):
        if what == "ready":
            self.ready = True
            for js in self._wait:
                self.view.page().runJavaScript(js)
            self._wait.clear()
        self.heard.emit(what, data)

    def run(self, call: str, *args) -> None:
        js = f"{call}({', '.join(json.dumps(a, ensure_ascii=False) for a in args)})"
        if self.ready:
            self.view.page().runJavaScript(js)
        elif self.view is not None:
            self._wait.append(js)

    def ask(self, js: str, answer) -> None:
        if self.ready:
            self.view.page().runJavaScript(js, answer)

    def focused(self) -> bool:
        w = QApplication.focusWidget()
        return bool(self.view is not None and w is not None and (w is self.view or self.view.isAncestorOf(w)))

    def focus(self) -> None:
        if self.view is not None:
            self.view.setFocus()


def _look() -> dict:
    return {k.lower(): getattr(P, k) for k in ("PAGE", "SIDE", "RAISED", "HOVER", "LINE", "TEXT", "SOFT", "DIM", "ACCENT", "GREEN", "RED", "WORD", "NUMBER")} | {"mono": MONO_CSS}


def _light() -> bool:
    return QColor(P.PAGE).lightness() > 128


# ── editor above, terminals below ────────────────────────────────────────────
class Bench(QWidget):
    """Signals carry what the window decides about: command(name), ai(request), show_page(path), found(title, rows), told(text), edited()."""
    command, show_page, told = pyqtSignal(str), pyqtSignal(str), pyqtSignal(str)
    ai, found, edited, suggest = pyqtSignal(dict), pyqtSignal(str, list), pyqtSignal(), pyqtSignal(dict)
    rename, reveal = pyqtSignal(str, str), pyqtSignal(str)
    _later = pyqtSignal(object)                              # a call to be made on the Qt thread

    def __init__(self, settings, room: Path, parent=None):
        super().__init__(parent)
        self.settings, self.room = settings, Path(room)
        self.desk: Desk | None = None
        self.open: list[dict] = []
        self.now, self.dirty, self._closing = "", set(), None
        self._terms: dict[int, object] = {}
        self._told_stale: dict[str, str] = {}
        self._next, self._out, self._out_lock = 0, {}, threading.Lock()
        self._later.connect(lambda fn: fn())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Orientation.Vertical, self)
        self.split.setHandleWidth(1)
        lay.addWidget(self.split)
        self.editor = Page("editor")
        self.editor.heard.connect(self._editor_said)
        self.split.addWidget(self.editor)
        self.terminal: Page | None = None
        self._look = QTimer(self)                            # looked at, not watched by Windows: a watch keeps the project's folder locked against moving and deleting
        self._look.setInterval(1000)
        self._look.timeout.connect(self.look_again)
        self._flush = QTimer(self)                           # output comes in small pieces from another thread; the page gets it a few times a second
        self._flush.setInterval(25)
        self._flush.timeout.connect(self._pour)
        self.wear()

    def wear(self) -> None:
        s = self.settings
        self.split.setStyleSheet(f"QSplitter::handle {{ background: {P.LINE}; }}")
        look = _look() | {"size": f"{s['editor_size']}px"}
        self.editor.run("ide.wear", look, {"light": _light(), "autosave": s["autosave"], "minimap": s["minimap"], "wrap": s["wrap"]})
        if self.terminal is not None:
            self.terminal.run("term.wear", look, {"light": _light(), "size": max(10, s["editor_size"] - 1), "font": MONO_CSS})

    # ── the folder ────────────────────────────────────────────────────────
    def _file(self) -> Path:
        return self.room / "acik-dosyalar.json"

    def _all_open(self) -> dict:
        from core import statefile
        got = statefile.read(self._file(), {}, {"*": {"open": [{"path": statefile.Must(""), "pinned": False}], "now": ""}})
        return got if isinstance(got, dict) else {}

    def set_folder(self, folder: Path | None) -> None:
        if folder is not None and self.desk is not None and self.desk.folder == Path(folder).resolve():
            return
        self.save_all()
        self.desk = None                                     # what the page says while it empties is about no folder
        self.editor.run("ide.reset")
        self.open, self.now, self.dirty = [], "", set()
        if folder is None:
            return
        self.desk = Desk(folder)
        mine = self._all_open().get(str(self.desk.folder)) or {}
        for row in mine.get("open") or []:
            self.open_file(row["path"], quiet=True)
        if mine.get("now"):
            self.open_file(mine["now"], quiet=True)

    def index(self) -> index.Index:
        return index.of(self.desk.folder, self.room / "dizin")

    def refresh_index(self) -> None:
        """Read the project beside the window, then give the editor its names."""
        if self.desk is None:
            return
        desk, ix = self.desk, self.index()

        def work():
            ix.refresh()
            kinds = {"işlev": "function", "yöntem": "method", "sınıf": "class", "tür": "type", "değer": "variable", "tablo": "type"}
            names = list({s[0]: kinds[s[1]] for f in list(ix.files.values()) for s in f["syms"] if len(s[0]) > 2}.items())[:4000]
            _tell(self._later, lambda: desk is self.desk and self.editor.run("ide.names", names))
        threading.Thread(target=work, daemon=True, name="kod-dizini").start()

    # ── files ─────────────────────────────────────────────────────────────
    def open_file(self, rel: str, line: int = 0, quiet: bool = False) -> bool:
        if self.desk is None:
            return False
        if any(t["path"] == rel for t in self.open) and rel in self.desk.known:
            self.editor.run("ide.open", {"path": rel, "text": "", "line": line})
            return True
        if Path(rel).suffix.lower() in studio.SHOWN and Path(rel).suffix.lower() not in (*studio.PAGES, ".svg"):
            self.show_page.emit(rel)
            return True
        try:
            text, sure = self.desk.read(rel)
        except OSError as exc:
            if not quiet:
                self.told.emit(f"{rel} açılamadı: {exc}")
            return False
        self.open.append({"path": rel, "pinned": False})
        self.editor.run("ide.open", {"path": rel, "text": text, "line": line, "readonly": not sure})
        if not sure and not quiet:
            self.told.emit(f"{Path(rel).name} UTF-8 değil; bozulmasın diye yalnız okunuyor.")
        return True

    def showEvent(self, e):
        super().showEvent(e)
        self.look_again()
        self._look.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._look.stop()

    def look_again(self) -> None:
        """Files on the disk changed (the agent, git, another program): the tabs follow, unless there is unsaved work in them."""
        if self.desk is None:
            return
        for t in list(self.open):
            rel = t["path"]
            if self.desk.moved(rel):
                old = self.desk.known.get(rel)
                try:
                    text, _sure = self.desk.read(rel)
                except OSError as exc:
                    _swallowed(exc)
                    continue
                if rel in self.dirty:                        # its old mark stays, so that saving it says "changed on the disk"
                    self.desk.known[rel] = old
                    if self._told_stale.get(rel) == text:
                        continue                             # said once
                    self._told_stale[rel] = text
                self.editor.run("ide.refresh", rel, text)

    def save_all(self) -> None:
        if self.dirty:
            self.editor.run("ide.saveAll")

    def _editor_said(self, what: str, d) -> None:
        if what == "command":
            self.command.emit(d["name"])
        elif what == "copy":
            QApplication.clipboard().setText(d["text"])
        elif what == "paste":
            self.editor.run("ide.paste", QApplication.clipboard().text().replace("\r\n", "\n"))
        elif self.desk is None or what == "ready":
            return
        elif what == "save":
            why = self.desk.write(d["path"], d["text"], d.get("force", False))
            self.editor.run("ide.saved", d["path"], why)
            if why and why != "stale":
                self.told.emit(f"{d['path']} kaydedilemedi: {why}")
            elif not why:
                self.edited.emit()
                if self._closing == d["path"]:
                    self._closing = None
                    self.editor.run("ide.close", d["path"], True)
        elif what == "reload":
            try:
                self.editor.run("ide.take", d["path"], self.desk.read(d["path"])[0])
            except OSError as exc:
                self.told.emit(str(exc))
        elif what == "dirty":
            (self.dirty.add if d["dirty"] else self.dirty.discard)(d["path"])
        elif what == "tabs":
            self.open, self.now = d["open"], d["now"]
            self._remember()
        elif what == "close":
            box = QMessageBox(QMessageBox.Icon.Question, "Kod Ajanı", f"{Path(d['path']).name} kaydedilsin mi?", parent=self)
            yes, no = box.addButton("Kaydet", QMessageBox.ButtonRole.AcceptRole), box.addButton("Kaydetme", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is yes:
                self._closing = d["path"]
                self.editor.run("ide.save")
            elif box.clickedButton() is no:
                self.editor.run("ide.close", d["path"], True)
        elif what == "lint":
            self._beside(lambda: faults(d["path"], d["text"]), lambda rows: self.editor.run("ide.problems", d["path"], rows))
        elif what == "format":
            self._beside(lambda: formatted(self.desk.folder, d["path"], d["text"]), lambda text: self.editor.run("ide.reformat", d["path"], text), loud=True)
        elif what in ("definition", "references"):
            self.jump(what, d["word"], d["path"], d.get("line", 0))
        elif what == "rename":
            self.rename.emit(d["word"], d["path"])
        elif what == "reveal":
            self.reveal.emit(d["path"])
        elif what == "ai":
            self.editor.run("ide.save")
            self.ai.emit(d)
        elif what == "suggest":
            self.editor.run("ide.note", "Öneri hazırlanıyor…")
            self.suggest.emit(d)

    def _remember(self) -> None:
        from core import statefile
        got = self._all_open()
        got.pop(str(self.desk.folder), None)
        got[str(self.desk.folder)] = {"open": self.open[:40], "now": self.now}
        self.room.mkdir(parents=True, exist_ok=True)
        statefile.write(self._file(), dict(list(got.items())[-40:]))

    def _beside(self, fn, then, loud: bool = False) -> None:
        def work():
            try:
                got = fn()
            except Exception as exc:                         # noqa: BLE001 - a helper of the editor that failed is said, or only noted
                if loud:
                    _tell(self.told, str(exc)[:300])
                else:
                    _swallowed(exc)
                return
            _tell(self._later, lambda: then(got))
        threading.Thread(target=work, daemon=True, name="kod-editor").start()

    def jump(self, what: str, word: str, near: str = "", line: int = 0) -> None:
        ix = self.index()

        def look():
            ix.refresh()
            return ix.find(word, near) if what == "definition" else ix.references(word, near)

        def then(rows):
            rows = [r for r in rows if (r["path"], r["line"]) != (near, line)] or rows
            if not rows:
                self.told.emit(f"“{word}” projede bulunamadı.")
            elif len(rows) == 1 or what == "definition" and rows[0]["path"] == near:
                self.open_file(rows[0]["path"], rows[0]["line"])
            else:
                self.found.emit(f"{word} · {'tanımları' if what == 'definition' else str(len(rows)) + ' kullanım'}", rows)
        self._beside(look, then, loud=True)

    # ── terminals ─────────────────────────────────────────────────────────
    def show_terminal(self, on: bool) -> None:
        if on and self.terminal is None:
            self.terminal = Page("terminal")
            self.terminal.heard.connect(self._terminal_said)
            self.split.addWidget(self.terminal)
            self.split.setSizes([620, 260])
            self.wear()
        if self.terminal is not None:
            self.terminal.setVisible(on)
            if on:
                if not self._terms:
                    self.new_terminal()
                self.terminal.focus()
                self.terminal.run("term.focus")

    def terminal_open(self) -> bool:
        return self.terminal is not None and not self.terminal.isHidden()

    def new_terminal(self, name: str = "", argv=None) -> int:
        have = pty.shells()
        if argv is None:
            name, argv = next((s for s in have if s[0] == name), have[0] if have else ("", None))
        if not argv:
            self.told.emit("Bu bilgisayarda bir kabuk bulunamadı.")
            return 0
        self._next += 1
        n = self._next
        try:
            folder = self.desk.folder if self.desk else Path.home()
            term = pty.Term(folder, argv, lambda text: self._heap(n, text), lambda code: _tell(self._later, lambda: self._over(n, code)))
        except OSError as exc:
            self.told.emit(f"Terminal açılamadı: {exc}")
            return 0
        self._terms[n] = term
        self.terminal.run("term.start", n, name)
        self._flush.start()
        return n

    def _heap(self, n: int, text: str) -> None:
        with self._out_lock:
            rows = self._out.setdefault(n, [])
            rows.append(text)
            if len(rows) > 4000:                             # faster than anyone reads: the middle goes, the end stays
                rows[:-1000] = ["\r\n… (çıktı kısaltıldı) …\r\n"]

    def _pour(self) -> None:
        with self._out_lock:
            out, self._out = self._out, {}
        for n, rows in out.items():
            self.terminal.run("term.write", n, "".join(rows))

    def _over(self, n: int, code) -> None:
        self._pour()
        if self._terms.pop(n, None) is not None:
            self.terminal.run("term.ended", n, code)
        if not self._terms:
            self._flush.stop()

    def _terminal_said(self, what: str, d) -> None:
        t = self._terms.get(d.get("id")) if isinstance(d, dict) else None
        if what == "command":
            self.command.emit(d["name"])
        elif what == "copy":
            QApplication.clipboard().setText(d["text"])
        elif what == "paste":
            self.terminal.run("term.paste", QApplication.clipboard().text())
        elif what == "shells":
            m, have = menu(self), pty.shells()
            for name, argv in have:
                m.addAction(name, lambda n=name, a=argv: self.new_terminal(n, a))
            m.popup(self.terminal.mapToGlobal(self.terminal.rect().topRight()))
        elif t is None:
            return
        elif what == "type":
            t.write(d["data"])
        elif what == "resize":
            t.resize(d["cols"], d["rows"])
        elif what == "kill":
            self._terms.pop(d["id"])
            threading.Thread(target=t.stop, daemon=True, name="kod-terminal-kapat").start()

    def shutdown(self) -> None:
        """Every shell ends with the window. Unsaved text is saved by the window before."""
        self._flush.stop()
        self._look.stop()
        terms, self._terms = list(self._terms.values()), {}
        for t in terms:
            t.stop()


# ── the files of the project ─────────────────────────────────────────────────
class Explorer(QWidget):
    opened, changed, told = pyqtSignal(str), pyqtSignal(), pyqtSignal(str)
    moved = pyqtSignal(str, str)                             # from, to: open tabs follow
    _marked = pyqtSignal(object, object)
    COLOURS = {"M": "NUMBER", "A": "GREEN", "D": "RED", "R": "ACCENT", "U": "RED"}
    SAYS = {"M": "değişti", "A": "yeni", "D": "silindi", "R": "taşındı", "U": "çakışma"}

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings, self.folder, self.marks, self._cut = settings, None, {}, None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(8, 0, 0, 0)
        top.setSpacing(0)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Dosya süz")
        self.filter.setFont(font(13))
        self.filter.setFixedHeight(30)
        self.filter.setClearButtonEnabled(True)
        self.filter.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {P.TEXT}; }}")
        self.filter.textChanged.connect(lambda: self._wait.start())
        top.addWidget(self.filter, 1)
        for glyph, tip, fn in (("write", "Yeni dosya", lambda: self._new(False)), ("folder", "Yeni klasör", lambda: self._new(True)), ("sliders", "Gizli dosyalar", self._hidden)):
            b = glyph_button(glyph, tip, 28, P.DIM)
            b.clicked.connect(fn)
            top.addWidget(b)
        lay.addLayout(top)
        self.tree = _Tree(self)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setFont(font(13))
        self.tree.setIconSize(QSize(15, 15))
        self.tree.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setStyleSheet(f"QTreeWidget {{ background: transparent; border: none; outline: none; color: {P.SOFT}; }} QTreeWidget::item {{ height: 26px; border-radius: 6px; }} QTreeWidget::item:hover {{ background: {P.PAGE}; }}"
                                f"QTreeWidget::item:selected {{ background: {P.RAISED}; color: {P.TEXT}; }} QTreeWidget::branch {{ background: transparent; image: none; border-image: none; }}" + scroll_css())
        self.tree.itemExpanded.connect(self._expand)
        self.tree.itemCollapsed.connect(lambda i: i.setIcon(0, icon("right", P.DIM, 15)))
        self.tree.itemClicked.connect(self._click)
        self.tree.itemActivated.connect(lambda i, _c: None if i.data(0, FOLDER) else self.opened.emit(i.data(0, PATH)))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.tree, 1)
        self.seen: dict[str, int] = {}                       # open folders and when each last changed; looked at while the tree is on the screen
        self._look = QTimer(self)
        self._look.setInterval(1500)
        self._look.timeout.connect(self._stirred)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(250)
        self._wait.timeout.connect(self.refresh)
        self._marked.connect(self._mark)

    def set_folder(self, folder: Path | None) -> None:
        folder = Path(folder).resolve() if folder else None
        if folder == self.folder:
            return
        self.folder, self.marks = folder, {}
        self.tree.clear()
        self.seen.clear()
        self.refresh()

    def soon(self) -> None:
        self._wait.start()

    def _stirred(self) -> None:
        for path, mark in list(self.seen.items()):
            try:
                now = os.stat(path).st_mtime_ns
            except OSError:
                now = 0
            if now != mark:
                self.seen.pop(path)
                self._wait.start()

    def showEvent(self, e):
        super().showEvent(e)
        self._look.start()
        self._wait.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._look.stop()

    def rows(self, rel: str) -> list[tuple[str, bool]]:
        """[(name, is it a folder)] inside one folder."""
        out, all_ = [], self.settings["hidden_files"]
        try:
            for e in os.scandir(self.folder / rel):
                if all_ and e.name != ".git" or not all_ and e.name not in HIDDEN and (not e.name.startswith(".") or e.name in (".github", ".gitignore", ".claude", ".env.example")):
                    out.append((e.name, e.is_dir()))
        except OSError as exc:
            _swallowed(exc)
        return sorted(out, key=lambda r: (not r[1], r[0].lower()))

    def refresh(self) -> None:
        if self.folder is None or not self.folder.is_dir():
            return
        want = self.filter.text().strip().lower()
        if want:
            self._filtered(want)
        else:
            if self.tree.topLevelItemCount() and self.tree.topLevelItem(0).data(0, PATH + 2):
                self.tree.clear()
            self._fill(self.tree.invisibleRootItem(), "")
        folder = self.folder
        if self.isVisible():                                 # git stands in the folder while it looks: not for a tree nobody sees
            threading.Thread(target=lambda: _tell(self._marked, folder, git_marks(folder)), daemon=True, name="kod-git").start()

    def _filtered(self, want: str) -> None:
        self.tree.clear()
        n = 0
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = sorted(d for d in dirs if d not in HIDDEN and not d.startswith("."))
            for f in sorted(files):
                rel = (Path(root) / f).relative_to(self.folder).as_posix()
                if want in rel.lower():
                    i = self._item(rel, rel, False)
                    i.setData(0, PATH + 2, True)
                    self.tree.addTopLevelItem(i)
                    n += 1
                    if n >= 300:
                        return

    def _item(self, name: str, rel: str, folder: bool) -> QTreeWidgetItem:
        i = QTreeWidgetItem([name])
        i.setData(0, PATH, rel)
        i.setData(0, FOLDER, folder)
        i.setToolTip(0, rel)
        i.setIcon(0, icon("right" if folder else "file", P.DIM if folder else kind_colour(name), 15))
        if folder:
            i.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicator)
        return i

    def _fill(self, parent, rel: str) -> None:
        """Bring one folder's lines up to date; what is open stays open."""
        there = self.folder / rel
        try:
            self.seen[str(there)] = there.stat().st_mtime_ns
        except OSError as exc:
            _swallowed(exc)
        have = {parent.child(n).data(0, PATH): parent.child(n) for n in range(parent.childCount())}
        want = [(name, f"{rel}/{name}".lstrip("/"), folder) for name, folder in self.rows(rel)]
        keep = {r for _n, r, f in want if r in have and have[r].data(0, FOLDER) == f}
        for r, i in have.items():
            if r not in keep:
                parent.removeChild(i)
        for at, (name, r, folder) in enumerate(want):
            if r not in keep:
                parent.insertChild(at, self._item(name, r, folder))
            elif folder and have[r].isExpanded():
                self._fill(have[r], r)

    def _expand(self, i) -> None:
        i.setIcon(0, icon("down", P.DIM, 15))
        self._fill(i, i.data(0, PATH))
        self._mark(self.folder, self.marks)

    def _click(self, i, _c) -> None:
        if QApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return
        i.setExpanded(not i.isExpanded()) if i.data(0, FOLDER) else self.opened.emit(i.data(0, PATH))

    def _mark(self, folder, marks) -> None:
        if folder != self.folder:
            return
        self.marks = marks
        rooms = {"/".join(p.split("/")[:n]) for p in marks for n in range(1, p.count("/") + 1)}

        def walk(parent):
            for n in range(parent.childCount()):
                i = parent.child(n)
                rel = i.data(0, PATH)
                kind = marks.get(rel)
                colour = getattr(P, self.COLOURS[kind]) if kind else P.NUMBER if rel in rooms else P.SOFT
                i.setForeground(0, QColor(colour))
                i.setToolTip(0, rel + (f" · {self.SAYS[kind]}" if kind else ""))
                walk(i)
        walk(self.tree.invisibleRootItem())

    def reveal(self, rel: str) -> None:
        self.filter.clear()
        parent, at = self.tree.invisibleRootItem(), ""
        for part in rel.split("/"):
            at = f"{at}/{part}".lstrip("/")
            hit = next((parent.child(n) for n in range(parent.childCount()) if parent.child(n).data(0, PATH) == at), None)
            if hit is None:
                return
            parent = hit
            if hit.data(0, FOLDER) and at != rel:
                hit.setExpanded(True)
        self.tree.setCurrentItem(parent)
        self.tree.scrollToItem(parent)

    # ── doing things with files ───────────────────────────────────────────
    def picked(self) -> list[str]:
        return [i.data(0, PATH) for i in self.tree.selectedItems()]

    def _room(self) -> str:
        i = self.tree.currentItem()
        if i is None or not i.isSelected():
            return ""
        rel = i.data(0, PATH)
        return rel if i.data(0, FOLDER) else rel.rpartition("/")[0]

    def _place(self, rel: str) -> Path:
        """Where a name typed or dropped may go. Raises OSError."""
        p = (self.folder / rel).resolve()
        if self.folder not in p.parents or ".git" in p.relative_to(self.folder).parts:
            raise OSError("Bu yer proje klasörünün dışında.")
        return p

    def _do(self, fn) -> bool:
        try:
            fn()
        except OSError as exc:
            self.told.emit(f"Yapılamadı: {exc}")
            return False
        self.refresh()
        self.changed.emit()
        return True

    def create(self, rel: str, folder: bool) -> bool:
        def go():
            p = self._place(rel)
            if p.exists():
                raise OSError(f"{rel} zaten var.")
            if folder:
                p.mkdir(parents=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.touch()
        return self._do(go)

    def move(self, rel: str, to: str) -> bool:
        def go():
            a, b = self._place(rel), self._place(to)
            if b.exists() and not (os.name == "nt" and rel.lower() == to.lower()):
                raise OSError(f"{to} zaten var.")
            if a in b.parents:
                raise OSError("Bir klasör kendi içine taşınamaz.")
            b.parent.mkdir(parents=True, exist_ok=True)
            os.rename(a, b)
        done = self._do(go)
        if done:
            self.moved.emit(rel, to)
        return done

    def copy(self, rel: str, room: str) -> bool:
        def go():
            a = self._place(rel)
            if a == self.folder / room or a in (self.folder / room).resolve().parents:
                raise OSError("Bir klasör kendi içine kopyalanamaz.")
            b = studio._free(self._place(f"{room}/{a.name}".lstrip("/")))
            shutil.copytree(a, b, symlinks=True) if a.is_dir() else shutil.copy2(a, b)
        return self._do(go)

    def delete(self, rels: list[str]) -> bool:
        """Into the recycle bin, never for good."""
        def go():
            from send2trash import send2trash
            for r in rels:
                send2trash(str(self._place(r)))
        return self._do(go)

    def _new(self, folder: bool) -> None:
        if self.folder is None:
            return
        room = self._room()
        name, ok = QInputDialog.getText(self, "Yeni klasör" if folder else "Yeni dosya", (room + "/" if room else "") + " içinde ad:")
        if ok and name.strip():
            rel = f"{room}/{name.strip()}".lstrip("/").replace("\\", "/")
            if self.create(rel, folder):
                self.reveal(rel)
                if not folder:
                    self.opened.emit(rel)

    def _hidden(self) -> None:
        self.settings.set(hidden_files=not self.settings["hidden_files"])
        self.told.emit("Gizli dosyalar gösteriliyor." if self.settings["hidden_files"] else "Gizli dosyalar gizlendi.")
        self.refresh()

    def _rename(self, rel: str) -> None:
        old = rel.rsplit("/", 1)[-1]
        name, ok = QInputDialog.getText(self, "Adını değiştir", "Yeni ad:", text=old)
        if ok and name.strip() and name.strip() != old:
            self.move(rel, f"{rel.rpartition('/')[0]}/{name.strip()}".lstrip("/"))

    def _ask_delete(self) -> None:
        rels = self.picked()
        if rels and QMessageBox.question(self, "Sil", (f"{rels[0]}" if len(rels) == 1 else f"{len(rels)} öğe") + " Geri Dönüşüm Kutusu'na taşınsın mı?") == QMessageBox.StandardButton.Yes:
            self.delete(rels)

    def _menu(self, pos) -> None:
        if self.folder is None:
            return
        i, m = self.tree.itemAt(pos), menu(self)
        if i is None:
            self.tree.clearSelection()
        room = self._room()
        m.addAction("Yeni dosya…", lambda: self._new(False))
        m.addAction("Yeni klasör…", lambda: self._new(True))
        if self._cut:
            m.addAction("Buraya yapıştır", lambda: self.paste(room))
        if i is not None:
            rel = i.data(0, PATH)
            m.addSeparator()
            m.addAction("Kes", lambda: setattr(self, "_cut", (True, self.picked())))
            m.addAction("Kopyala", lambda: setattr(self, "_cut", (False, self.picked())))
            m.addAction("Adını değiştir…\tF2", lambda: self._rename(rel))
            m.addAction("Yolunu kopyala", lambda: QApplication.clipboard().setText(rel))
            m.addAction("Klasörde göster", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str((self.folder / rel).parent))))
            m.addSeparator()
            m.addAction("Sil\tDel", self._ask_delete)
        m.popup(self.tree.viewport().mapToGlobal(pos))

    def paste(self, room: str) -> None:
        if self._cut:
            cut, rels = self._cut
            for r in rels:
                self.move(r, f"{room}/{r.rsplit('/', 1)[-1]}".lstrip("/")) if cut else self.copy(r, room)
            if cut:
                self._cut = None

    def key(self, e) -> bool:
        ctrl, i = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier), self.tree.currentItem()
        if e.key() == Qt.Key.Key_Delete:
            self._ask_delete()
        elif e.key() == Qt.Key.Key_F2 and i is not None:
            self._rename(i.data(0, PATH))
        elif ctrl and e.key() in (Qt.Key.Key_C, Qt.Key.Key_X):
            self._cut = (e.key() == Qt.Key.Key_X, self.picked())
        elif ctrl and e.key() == Qt.Key.Key_V:
            self.paste(self._room())
        else:
            return False
        return True


class _Tree(QTreeWidget):
    """Lines can be dragged into folders."""

    def __init__(self, owner: Explorer):
        super().__init__(owner)
        self.owner = owner
        self.setDragDropMode(QTreeWidget.DragDropMode.InternalMove)
        self.setDropIndicatorShown(False)

    def dropEvent(self, e):
        to = self.itemAt(e.position().toPoint())
        room = "" if to is None else to.data(0, PATH) if to.data(0, FOLDER) else to.data(0, PATH).rpartition("/")[0]
        e.setDropAction(Qt.DropAction.IgnoreAction)               # the files are moved, and the tree follows the disk
        e.accept()
        for r in self.owner.picked():
            if r.rpartition("/")[0] != room and r != room:
                self.owner.move(r, f"{room}/{r.rsplit('/', 1)[-1]}".lstrip("/"))

    def keyPressEvent(self, e):
        if not self.owner.key(e):
            super().keyPressEvent(e)


def kind_colour(name: str) -> str:
    end = Path(name).suffix.lower()
    return P.ACCENT if end in (".py", ".ts", ".tsx", ".go", ".css", ".scss") else P.NUMBER if end in (".js", ".mjs", ".jsx", ".json", ".html", ".java", ".rs") else P.GREEN if end in (".md", ".txt", ".vue", ".sh", ".ps1", ".csv") else P.WORD if end in (
        ".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp", ".ico", ".pdf", ".cs", ".php") else P.DIM


# ── the finder ───────────────────────────────────────────────────────────────
class Finder(QFrame):
    """One box for files, commands, names in the code and words in the project. ">" "#" and "?" at the beginning change what is looked for."""
    chosen = pyqtSignal(str, int)
    _got = pyqtSignal(int, object)
    HINTS = {"files": "Dosya adı · > komut · # işlev ya da sınıf · ? metin", "commands": "Komut", "symbols": "İşlev ya da sınıf adı", "text": "Projede geçen metin", "list": "Süz", "pick": "Seç"}

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("finder")
        self.setStyleSheet(f"#finder {{ background: {P.RAISED}; border: 1px solid {P.LINE}; border-radius: 14px; }}")
        self.index, self.commands, self.given, self.mode, self._turn = None, [], [], "files", 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        self.title = label("", 12, P.DIM)
        self.title.setContentsMargins(8, 0, 0, 0)
        lay.addWidget(self.title)
        self.entry = QLineEdit()
        self.entry.setFont(font(16))
        self.entry.setFixedHeight(38)
        self.entry.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {P.TEXT}; padding: 0 6px; }}")
        self.entry.textChanged.connect(lambda: self._wait.start(160 if self._what()[0] == "text" else 0))
        self.entry.installEventFilter(self)
        lay.addWidget(self.entry)
        self.list = QListWidget()
        self.list.setFont(font(14))
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setStyleSheet(f"QListWidget {{ background: transparent; border: none; outline: none; color: {P.SOFT}; }} QListWidget::item {{ padding: 6px 8px; border-radius: 7px; }}"
                                f"QListWidget::item:selected {{ background: {P.HOVER}; color: {P.TEXT}; }}" + scroll_css())
        self.list.itemClicked.connect(lambda _i: self.take())
        lay.addWidget(self.list, 1)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.timeout.connect(self._look)
        self._got.connect(self._fill)
        self.hide()

    def ask(self, mode: str, title: str = "", given: list | None = None) -> None:
        self.mode, self.given = mode, given or []
        self.title.setText(title)
        self.title.setVisible(bool(title))
        self.entry.setPlaceholderText(self.HINTS[mode])
        self.entry.setText("")
        w = min(680, self.parent().width() - 60)
        self.setGeometry((self.parent().width() - w) // 2, 56, w, min(480, self.parent().height() - 120))
        self.show()
        self.raise_()
        self.entry.setFocus()
        self._look()

    def _what(self) -> tuple[str, str]:
        text = self.entry.text()
        return ({">": "commands", "#": "symbols", "?": "text"}[text[0]], text[1:].strip()) if self.mode == "files" and text[:1] in (">", "#", "?") and text else (self.mode, text.strip())

    def _look(self) -> None:
        self._turn += 1
        turn, (mode, words), ix = self._turn, self._what(), self.index
        low = words.lower().split()
        if mode == "pick":
            self._fill(turn, [(name, fn, 0) for name, fn in self.given if all(w in name.lower() for w in low)])
        elif mode == "commands":
            self._fill(turn, [(name + (f"   {key}" if key else ""), fn, 0) for name, key, fn in self.commands if all(w in name.lower() for w in low)])
        elif mode == "list":
            self._fill(turn, [(f"{r['path']}:{r['line']}   {r.get('text') or r.get('kind', '')}", r["path"], r["line"]) for r in self.given if all(w in f"{r['path']} {r.get('text', '')}".lower() for w in low)])
        elif ix is None:
            self._fill(turn, [])
        else:
            def work():
                def check():
                    if turn != self._turn:
                        raise InterruptedError
                try:
                    if not ix.files or mode == "text":
                        ix.refresh(check)
                    if mode == "files":
                        rows = [r for r in list(ix.files) if all(w in r.lower() for w in low)]
                        rows.sort(key=lambda r: (not all(w in r.rsplit("/", 1)[-1].lower() for w in low), len(r)))
                        rows = [(r, r, 0) for r in rows[:80]]
                    elif mode == "symbols":
                        rows = [(f"{s['name']}   {s['kind']} · {s['path']}:{s['line']}", s["path"], s["line"]) for s in ix.symbols(words)] if words else []
                    else:
                        rows = [(f"{r['path']}:{r['line']}   {r['text']}", r["path"], r["line"]) for r in ix.grep(words, 200, check=check)] if len(words) > 1 else []
                except InterruptedError:
                    return
                _tell(self._got, turn, rows)
            threading.Thread(target=work, daemon=True, name="kod-bul").start()

    def _fill(self, turn: int, rows) -> None:
        if turn != self._turn:
            return
        self.list.clear()
        for text, what, line in rows:
            i = QListWidgetItem(shorten(text, self.list.font(), self.width() - 60, Qt.TextElideMode.ElideRight))
            i.setToolTip(text[:300])
            i.setData(PATH, (what, line))
            self.list.addItem(i)
        if not rows and self._what()[1]:
            self.list.addItem("Bulunamadı")
            self.list.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
        self.list.setCurrentRow(0)

    def take(self) -> None:
        i = self.list.currentItem()
        got = i.data(PATH) if i is not None else None
        if got is None:
            return
        self.hide()
        got[0]() if callable(got[0]) else self.chosen.emit(got[0], got[1])

    def eventFilter(self, thing, e):
        if thing is self.entry and e.type() == QEvent.Type.KeyPress:
            k, n = e.key(), self.list.count()
            if k == Qt.Key.Key_Escape:
                self.hide()
            elif k in (Qt.Key.Key_Down, Qt.Key.Key_Up) and n:
                self.list.setCurrentRow((self.list.currentRow() + (1 if k == Qt.Key.Key_Down else -1)) % n)
            elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.take()
            else:
                return super().eventFilter(thing, e)
            return True
        if thing is self.entry and e.type() == QEvent.Type.FocusOut:
            QTimer.singleShot(120, self._left)               # a method, not a lambda: when this window is gone by then, nothing is called
        return super().eventFilter(thing, e)

    def _left(self) -> None:
        if not (self.entry.hasFocus() or self.list.underMouse()):
            self.hide()


class Once:
    """A key reaches us from the page and from Qt at the same time; the second one is dropped."""

    def __init__(self):
        self.last = ("", 0.0)

    def __call__(self, name: str) -> bool:
        now = time.monotonic()
        again = self.last[0] == name and now - self.last[1] < 0.2
        self.last = (name, now)
        return not again
