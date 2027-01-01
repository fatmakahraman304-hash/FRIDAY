"""Every button, menu line, command and key of every screen, pressed: what stands behind them must run without an error.

The screens are found, not listed: a new button is pressed the day it is added. Nothing real is reached — no program is started, no
device is opened, every question gets "hayır" — and whatever a press shows is closed before the next one."""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, approve, patch, picture

LONG_LIST = 40                                               # of a list of choices so many are chosen
FEW = 6                                                      # of buttons with the same name on one screen (rows of a list) so many are pressed


class _Done:
    """A program that was not started: it ended at once and said nothing."""
    pid, returncode = 4_194_305, 1                           # nobody has this number: ending "it" must not end us (0 would be our own group)

    def __init__(self, *a, **k):
        self.args = a[0] if a else ()
        words = k.get("text") or k.get("encoding") or k.get("universal_newlines")
        self.stdin, self.stdout, self.stderr = ((io.StringIO if words else io.BytesIO)() for _ in range(3))

    def communicate(self, *_a, **_k):
        return "", ""

    def wait(self, *_a, **_k):
        return 1

    poll = wait

    def kill(self, *_a):
        pass
    terminate = send_signal = kill

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


@contextlib.contextmanager
def closed_off(real=(), yes: Path | None = None):
    """Buttons may be pressed blindly in here: no program starts (but those named in `real`), no camera or microphone opens, no window waits
    for an answer: a question gets "hayır" and nothing is chosen, or with `yes` "evet", this file and its folder. Yields what would have been
    started and asked; an error in a thread beside the window is raised at the end."""
    from PyQt6.QtWidgets import QColorDialog, QDialog, QFileDialog, QInputDialog, QMenu, QMessageBox
    started, taken, beside = [], set(), []
    real_popen, real_run = subprocess.Popen, subprocess.run

    def meant(a, k):
        argv = a[0] if a else k.get("args")
        return isinstance(argv, (list, tuple)) and Path(str(argv[0])).stem.lower() in real

    def popen(*a, **k):
        if meant(a, k) or getattr(at_run, "on", False):      # run() makes one of its own
            return real_popen(*a, **k)
        started.append(str(a[0] if a else k.get("args"))[:80])
        return _Done(*a, **k)

    def ran(*a, **k):
        if meant(a, k):
            at_run.on = True
            try:
                return real_run(*a, **k)
            finally:
                at_run.on = False
        started.append(str(a[0] if a else k.get("args"))[:80])
        plain = not (k.get("text") or k.get("encoding") or k.get("universal_newlines"))
        return subprocess.CompletedProcess(a[0] if a else (), 1, b"" if plain else "", b"" if plain else "")

    def menu(self, *_a, **_k):                               # one line of the menu, another one the next time
        for act in _lines(self):
            if act.text() not in taken and act.isEnabled():
                taken.add(act.text())
                act.trigger()
                return act
        return None
    at_run = threading.local()

    def asks(what, answer):
        return staticmethod(lambda *_a, **_k: started.append(f"soru: {what}") or answer)

    def box(self, *_a):
        started.append("soru: kutu")
        if yes and self.buttons():
            self.buttons()[0].click()
        return said
    said = QMessageBox.StandardButton.Yes if yes else QMessageBox.StandardButton.No
    file, folder = (str(yes), str(yes.parent)) if yes else ("", "")
    camera = types.SimpleNamespace(isOpened=lambda: False, read=lambda: (False, None), release=lambda: None, set=lambda *_a: True, get=lambda *_a: 0.0)
    with contextlib.ExitStack() as all_of:
        for target, name, value in (
                (subprocess, "Popen", popen), (subprocess, "run", ran), (subprocess, "check_output", lambda *a, **k: ran(*a, **k).stdout), (QMenu, "exec", menu), (QMenu, "popup", menu),
                (threading, "excepthook", lambda e: e.exc_type is SystemExit or beside.append(f"{e.thread.name if e.thread else ''}: {e.exc_type.__name__}: {e.exc_value}"[:200])),
                (QDialog, "exec", lambda self, *_a: started.append("soru: pencere") or int(bool(yes))), (QMessageBox, "exec", box),
                *((QMessageBox, n, asks(n, said)) for n in ("question", "warning", "information", "critical")),
                (QFileDialog, "getOpenFileName", asks("dosya", (file, ""))), (QFileDialog, "getOpenFileNames", asks("dosyalar", ([file] if yes else [], ""))),
                (QFileDialog, "getSaveFileName", asks("kaydet", (file and file + ".kopya", ""))), (QFileDialog, "getExistingDirectory", asks("klasör", folder)),
                (QInputDialog, "getText", asks("yazı", ("deneme" if yes else "", bool(yes)))), (QInputDialog, "getItem", asks("seçim", ("", False))),
                (QColorDialog, "getColor", asks("renk", Mock(isValid=lambda: False)))):
            all_of.enter_context(patch.object(target, name, value))
        for module, name, value in (("cv2", "VideoCapture", lambda *_a, **_k: camera), ("sounddevice", "InputStream", _no_sound), ("sounddevice", "RawInputStream", _no_sound),
                                    ("sounddevice", "OutputStream", _no_sound), ("sounddevice", "RawOutputStream", _no_sound), ("sounddevice", "rec", _no_sound), ("sounddevice", "play", _no_sound)):
            try:
                __import__(module)
            except Exception:                                # noqa: BLE001 - not on this computer: then nothing opens it either
                continue
            all_of.enter_context(patch.object(sys.modules[module], name, value, create=True))      # another trial may have put a bare stand-in there
        yield started
        beside = [b for b in beside if "has been deleted" not in b]         # the screen was closed while its helper was still at work
        need(not beside, f"yan işte hata: {'; '.join(dict.fromkeys(beside))}"[:390])


def _no_sound(*_a, **_k):
    raise RuntimeError("denemede ses aygıtı kapalı")


def _lines(menu) -> list:
    out = []
    for act in menu.actions():
        if act.menu():
            out += _lines(act.menu())
        elif not act.isSeparator():
            out.append(act)
    return out


def name_of(b) -> str:
    return " ".join((b.accessibleName() or getattr(b, "text", str)() or b.toolTip().split("\n")[0] or b.objectName() or type(b).__name__).split())[:60]


def _event(widget, kind, pos, *rest):
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtWidgets import QApplication
    held = Qt.MouseButton.LeftButton if rest else Qt.MouseButton.NoButton
    at = QPointF(pos)
    QApplication.sendEvent(widget, QMouseEvent(kind, at, QPointF(widget.mapToGlobal(pos)), held, held if kind != QMouseEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton,
                                               Qt.KeyboardModifier.NoModifier))


def touch_all(again, seconds: float = 30.0) -> tuple[int, list[str]]:
    """What is no button is touched as a hand does it: the mouse goes over it, turns its wheel there, presses it; a box takes words and Enter."""
    from PyQt6 import sip
    from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt6.QtGui import QEnterEvent, QWheelEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QWidget

    from gui import ui_tour
    done, wrong, n, end = set(), [], 0, time.monotonic() + seconds
    while time.monotonic() < end:
        root, count, widget = again(), {}, None
        for x in [root, *root.findChildren(QWidget)] if root is not None and not sip.isdeleted(root) else []:
            if isinstance(x, QAbstractButton) or not x.isVisibleTo(root) or not x.isEnabled() or x.width() < 4 or x.height() < 4 or "WebEngine" in type(x).__name__:
                continue
            kind = type(x).__name__ + "/" + type(x.parent()).__name__
            count[kind] = count.get(kind, 0) + 1
            if count[kind] <= 3 and (kind, count[kind]) not in done:
                done.add((kind, count[kind]))
                widget = x
                break
        if widget is None:
            return n, wrong
        label, mid = f"{type(widget).__name__} {widget.accessibleName() or widget.objectName()}".strip(), widget.rect().center()
        with ui_tour._Errors() as caught:
            try:
                send = lambda e, w=widget: sip.isdeleted(w) or QApplication.sendEvent(w, e)                      # noqa: E731
                send(QEnterEvent(QPointF(mid), QPointF(mid), QPointF(widget.mapToGlobal(mid))))
                _event(widget, QEvent.Type.MouseMove, mid)
                for turn in (120, -120):
                    if sip.isdeleted(widget):                # a screen that has just been drawn anew
                        break
                    send(QWheelEvent(QPointF(mid), QPointF(widget.mapToGlobal(mid)), QPoint(0, 0), QPoint(0, turn), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
                if sip.isdeleted(widget):
                    continue
                if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)) and not widget.isReadOnly():
                    QTest.keyClicks(widget, "deneme 12")
                    QTest.keyClick(widget, Qt.Key.Key_Return)
                elif not isinstance(widget, QComboBox):      # its list is a window of its own
                    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
                        if not sip.isdeleted(widget):
                            _event(widget, kind, mid, True)
                if not sip.isdeleted(widget):
                    send(QEvent(QEvent.Type.Leave))
            except Exception as exc:                         # noqa: BLE001 - what the trial is looking for
                caught.items.append(f"{type(exc).__name__}: {exc}")
            ui_tour.pump(0.02)
        n += 1
        wrong += [f"{label}: {e[:140]}" for e in caught.items if "OpenGL" not in e][:1]
    wrong.append(f"{seconds:.0f} saniyede bitmedi, {n} parçada kaldı")
    return n, wrong


def press_all(again, seconds: float = 60.0, skip=(), pump: float = 0.03) -> tuple[int, list[str]]:
    """Press every button that can be seen and used, and choose everything a list offers. `again()` puts the screen back and returns the place to look for buttons in;
    it is asked after every press, since a press may redraw or close what it stood on. -> (how many, what went wrong)."""
    from PyQt6 import sip
    from PyQt6.QtWidgets import QAbstractButton, QComboBox

    from gui import ui_tour

    def choose(box, i):                                      # as a hand chooses from the list
        box.setCurrentIndex(i)
        if not sip.isdeleted(box):
            box.activated.emit(i)
    done, seen_at, wrong, n, end = {}, {}, [], 0, time.monotonic() + seconds
    while time.monotonic() < end:
        root, count, todo = again(), {}, []
        for b in root.findChildren(QAbstractButton) if root is not None and not sip.isdeleted(root) else []:
            if not b.isEnabled() or not b.isVisibleTo(root):
                continue
            key = (type(b).__name__, name_of(b))
            count[key] = count.get(key, 0) + 1
            if count[key] <= FEW and count[key] > done.get(key, 0) and not any(s in key[1] for s in skip):
                # what the last press brought is pressed first (the rest of a tab before the next tab), and what closes the screen last
                todo.append((ui_tour._close_score(b) > 1, -seen_at.setdefault((key, count[key]), n), len(todo), key, count[key], b))
        for box in root.findChildren(QComboBox) if root is not None and not sip.isdeleted(root) else []:          # each choice of a list: it may bring buttons of its own
            if not box.isEnabled() or not box.isVisibleTo(root):
                continue
            for i in range(min(box.count(), LONG_LIST)):
                key = ("seçim", f"{name_of(box)} {box.itemText(i)}"[:90])
                if key not in done and not any(s in key[1] for s in skip):
                    todo.append((False, -seen_at.setdefault((key, 1), n), len(todo), key, 1, (box, i)))
        button = None
        if todo:
            *_order, key, nth, button = min(todo, key=lambda t: t[:3])
            done[key] = nth
        if button is None:
            return n, wrong
        label = name_of(button) if not isinstance(button, tuple) else key[1]
        with ui_tour._Errors() as caught:
            try:
                button.click() if not isinstance(button, tuple) else choose(*button)
            except Exception as exc:                         # noqa: BLE001 - what the trial is looking for
                caught.items.append(f"{type(exc).__name__}: {exc}")
            ui_tour.pump(pump)
        n += 1
        wrong += [f"{label}: {e[:140]}" for e in caught.items if "OpenGL" not in e][:1]
    wrong.append(f"{seconds:.0f} saniyede bitmedi, {n} düğmede kaldı")
    return n, wrong


@trial("every_button", "ekransız pencere; programlar, kamera ve ses kapalı")
def _every_button(tmp):
    """Each page and panel of FRIDAY's window is opened, and every button on it is pressed."""
    from PyQt6.QtWidgets import QApplication

    from gui import ui_tour
    from gui.window import MainWindow
    app = QApplication.instance() or QApplication(["friday-deneme"])
    given = picture(tmp / "secilen.png")
    wrong, total, touched, pages = [], 0, 0, 0
    for yes in (False, True):
        felt: set = set()                                    # screens already touched
        with patch("core.wake_word.is_ready", return_value=False), closed_off((), given if yes else None), approve(yes):
            w = MainWindow()
            w._ready = True
            w.resize(1366, 728)
            w.show()
            ui_tour.pump(0.3)
            w.close_all()
            ui_tour.pump(0.1)
            base = ui_tour.snapshot(w)
            for title, opener, *_ in ui_tour.entries(w, False):
                if "Kod Ajanı" in title or "Skydive" in title or "Ctrl+Shift+" in title and "Dünya:" not in title:   # these have their own trials: code_buttons, skydive_window
                    continue
                state = {"at": None}

                def again(opener=opener, state=state):
                    now = ui_tour.snapshot(w)
                    if state["at"] is None or not ui_tour.changes(base, now):
                        w.close_all()
                        ui_tour.pump(0.03)
                        opener()
                        ui_tour.pump(0.12)
                        now = ui_tour.snapshot(w)
                        state["at"] = True
                    new = ([now[0]] if now[0] is not base[0] else []) + list(now[1] - base[1]) + list(now[2] - base[2])
                    return max(new, key=lambda x: x.width() * x.height(), default=None)
                time.monotonic()
                n, bad = press_all(again, 60)
                state["at"] = None
                kind = type(again()).__name__
                more, worse = (0, []) if kind in felt and kind != "QWidget" else touch_all(again)
                felt.add(kind)
                touched, bad = touched + more, bad + worse
                total, pages = total + n, pages + (not yes)
                wrong += [f"{title} → {b}" for b in bad]
                ui_tour.reset(w, base)
            w.close()
            w.deleteLater()
            ui_tour.pump(0.1)
    need(app and total > 100 and not wrong, "; ".join(wrong)[:390] or f"yalnız {total} düğme")
    return True, f"{pages} ekrandaki {total} düğme ve seçeneğin hepsi denendi, {touched} parçaya dokunuldu ve yazıldı; ‘hayır’ ve ‘evet’ yanıtlarının ikisiyle de hata çıkmadı"


# ── Kod Ajanı ────────────────────────────────────────────────────────────────
def _paper_page():
    """The editor's and the terminal's page without a browser: what it is told is kept, and it can say what the real one says."""
    from PyQt6.QtCore import pyqtSignal
    from PyQt6.QtWidgets import QWidget

    class PaperPage(QWidget):
        heard = pyqtSignal(str, object)

        def __init__(self, name, parent=None):
            super().__init__(parent)
            self.name, self.ready, self.view, self.told = name, True, None, []

        def run(self, call, *args):
            self.told.append((call, args))

        def ask(self, _js, answer):
            answer(None)

        def focused(self):
            return False

        def focus(self):
            self.setFocus()
    return PaperPage


@contextlib.contextmanager
def code_screen(tmp, inside=True):
    """Kod Ajanı's screen on a small project under git, with a conversation in it that changed a file."""
    import shutil

    from PyQt6.QtWidgets import QApplication

    from code_chat import engine, hub, workbench
    from code_chat.view import CodeChatView
    app = QApplication.instance() or QApplication(["friday-deneme"])
    proj, git = (tmp / "site").resolve(), shutil.which("git")
    proj.mkdir()
    (proj / "index.html").write_text("<!doctype html><title>Ev</title><h1>Ev</h1>\n", encoding="utf-8")
    (proj / "alan.py").write_text("def alan(a, b):\n    return a * b\n\n\nprint(alan(2, 3))\n", encoding="utf-8")
    if git:
        for argv in (("init", "-q"), ("add", "-A"), ("-c", "user.name=d", "-c", "user.email=d@e.f", "commit", "-qm", "ilk")):
            subprocess.run([git, *argv], cwd=proj, capture_output=True, timeout=60)
    turns = [("Bakıyorum.", [{"id": "1", "name": "write_file", "args": {"path": "not.md", "content": "# Not"}}, {"id": "2", "name": "read_file", "args": {"path": "alan.py"}}], None)]

    def turn(history):
        if "uzun iş" in str(history[-1].get("text")):
            end = time.monotonic() + 15
            while time.monotonic() < end and not view.session._stop.is_set():
                time.sleep(0.02)
        return turns.pop(0) if turns else ("Tamam.\n```py\nprint(1)\n```", [], None)
    brain = Mock(turn=turn)
    brain.name = "Gemini (deneme)"
    with patch.object(workbench, "Page", _paper_page()):
        view = CodeChatView(store=tmp / "kod" / "sohbetler", brains=lambda: [brain], inside=inside)
        view.resize(1300, 820)
        view.show()
        need(view.open_folder(proj), "proje açılmadı")
        view._set_mode(engine.FULL)
        view.say("bir not dosyası yaz")
        view._bind()

        def until(ready, seconds=30.0):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not ready():
                app.processEvents()
                time.sleep(0.01)
            return bool(ready())
        need(until(lambda: view.session.items and not view.session.busy) and (proj / "not.md").is_file(), "ilk iş bitmedi")
        try:
            yield view, proj, until
        finally:
            view.shutdown()
            for s in [s for s in list(hub._live.values()) if tmp in s.store.parents]:
                s.stop()
                hub.forget(s.id)
            view.close()
            view.deleteLater()
            until(lambda: False, 0.1)


# what is written after a command, where the bare command only tells how it is used
SAID = {"compact": ("",), "branch": ("başka yol",), "fork": ("", "aynısını koyu dene"), "race": ("",), "worktree": ("", "al", "sil"), "improve": ("daha güzel yap",), "btw": ("", "alan ne döndürür?"),
        "goal": ("", "testler geçsin", "clear"), "loop": ("", "10m testleri çalıştır", "stop"), "schedule": ("", "her gün 09:00 testleri çalıştır", "saçma"), "plan": ("", "bahçe ekle"), "model": ("", "gemini", "yok böyle"),
        "effort": ("", "high"), "resume": ("", "not"), "rename": ("Yeni ad",), "copy": ("", "99"), "skills": ("", "add ../kotu"), "add-dir": ("", "."), "changelog": ("", "zzzqqq"), "output-style": ("", "normal"),
        "autofix-pr": ("", "stop"), "watch": ("", "")}


def _seen(view) -> tuple:
    """What a person would notice on Kod Ajanı's screen."""
    s = view.session
    return (view.note.text(), len(view.rows), id(s), len(s.items) if s else 0, s.title if s else "", view.page is not None, view.finder.isVisible(), view.facts.isVisible(), view.facts.text(), view.styleSheet(),
            view.bench is not None and not view.bench.isHidden(), view.entry.toPlainText(), view._mode, view._model, view._made, view.explorer.isVisible(), view.panel.isVisible(), view.todo.isVisible(), str(view.settings.all()),
            (len(view.bench.editor.told), view.bench.terminal_open(), view.bench._next) if view.bench else 0, view.search.hasFocus(), view.explorer.filter.hasFocus())


@trial("code_commands", "sahte kodlama modeli")
def _code_commands(tmp):
    """Every command behind "/", every line of the command palette and every key that can be set: each does something that can be seen, and none fails."""
    from PyQt6.QtGui import QGuiApplication

    from code_chat import commands, control, engine
    from gui import ui_tour
    dumb, wrong, n = [], [], 0
    given = tmp / "secilen" / "ek.txt"
    given.parent.mkdir()
    given.write_text("ek", encoding="utf-8")
    with closed_off(("git",), given) as started, code_screen(tmp) as (view, _proj, until):
        def home():
            if view.page is not None:
                view.page.close_page()
            view.finder.hide()
            until(lambda: not (view.session and view.session.busy), 20)
            view.tell("")
            if view.session is None or not view.session.items:
                rows = engine.sessions(view.store)
                if rows:
                    view.open_path(rows[0]["path"])
            until(lambda: False, 0.02)

        def tried(name, fn):
            nonlocal n
            home()
            QGuiApplication.clipboard().setText("boş")
            before = _seen(view), len(started)
            with ui_tour._Errors() as caught:
                fn()
                changed = until(lambda: (_seen(view), len(started)) != before or QGuiApplication.clipboard().text() != "boş", 3)
                if view.finder.isVisible() and view.finder.list.count():
                    view.finder.take()
                until(lambda: False, 0.05)
            n += 1
            if caught.items:
                wrong.append(f"{name}: {caught.items[0][:140]}")
            elif not changed:
                dumb.append(name)
        for name, _hint, _what in commands.COMMANDS:
            if name == "stop":                               # it needs something to stop
                continue
            for rest in SAID.get(name, ("",)):
                line = f"/{name} {rest}".strip()
                tried(line, lambda line=line: view.command(line))
        home()
        view._loop = view._watch = None
        view._loop_clock.stop()
        view._watch_clock.stop()
        for name, _key, fn in view._commands():
            if name == "Durdur":
                continue
            tried(name, fn)
        for name, *_ in commands.OWN_KEYS:
            until(lambda: False, 0.2)                        # the same key twice at once counts as one
            tried(f"kısayol {name}", view._own_keys[name].activated.emit)
        home()
        view.say("uzun iş")
        need(until(lambda: view.session.busy), "uzun iş başlamadı")
        view.command("/stop")
        need(until(lambda: not view.session.busy, 20), "/stop işi durdurmadı")
        control.stop_jobs()
    need(not wrong, "; ".join(wrong)[:390])
    need(not dumb, f"hiçbir şey yapmadı: {', '.join(dumb)}"[:390])
    return True, f"{len(commands.COMMANDS)} komut, komut paletinin satırları ve kısayollar: {n} deneme, hepsi ekranda bir şey yaptı"


@trial("code_buttons", "sahte kodlama modeli")
def _code_buttons(tmp):
    """Every button of Kod Ajanı: the page, a conversation, the changes, the files, git and each part of its settings — with "hayır" and with "evet" as the answer."""
    from PyQt6.QtCore import QPoint

    from code_chat.settings_page import SECTIONS
    from gui import ui_tour
    wrong, n, touched = [], 0, 0
    for yes in (False, True):
        room = tmp / ("evet" if yes else "hayir")
        given = room / "secilen" / "ek.txt"
        given.parent.mkdir(parents=True)
        given.write_text("ek", encoding="utf-8")
        with closed_off(("git",), given if yes else None), code_screen(room) as (view, proj, until):
            talk = view.session.store / f"{view.session.id}.json"

            def conversation(view=view, talk=talk, until=until):
                if view.page is not None:
                    view.page.close_page()
                until(lambda: not (view.session and view.session.busy), 10)
                if (view.session is None or view.session.id != talk.stem) and talk.is_file():
                    view.open_path(talk)
                return view

            def side(key):
                def again():
                    conversation()
                    (view.show_git if key == "git" else view._show_changes if key == "changes" else lambda: view.show_side(key))()
                    until(lambda: False, 0.02)
                    return view.panel if key in ("git", "changes") else view.explorer if key == "files" else view
                return again

            def settings(key):
                def again():
                    if view.page is None or view.page.section != key:
                        view.show_settings(key)
                        until(lambda: False, 0.02)
                    return view.page
                return again
            end = view.last_end()
            if end:
                view.show_changes(end)
            for where, again in [("sohbet", conversation), ("değişiklikler", side("changes")), ("git", side("git")), ("dosyalar", side("files")), *((f"ayarlar {name}", settings(key)) for key, name in SECTIONS)]:
                got, bad = press_all(again, 60)
                more, worse = touch_all(again, 20)
                n, touched = n + got, touched + more
                wrong += [f"{where} → {b}" for b in bad + worse]
            conversation()
            with ui_tour._Errors() as caught:
                view.show_side("files")
                tree = view.explorer.tree
                for _ in range(16):                          # each time another line of the menu
                    view.explorer._menu(tree.visualItemRect(tree.topLevelItem(0)).center() if tree.topLevelItemCount() else QPoint(5, 5))
                    until(lambda: False, 0.02)
            wrong += [f"dosya menüsü: {e[:120]}" for e in caught.items]
    need(n > 150 and not wrong, "; ".join(wrong)[:390] or f"yalnız {n} düğme")
    return True, f"{n} düğmeye ve menü satırına basıldı, {touched} parçaya dokunuldu; ‘hayır’ ve ‘evet’ yanıtlarının ikisiyle de hata çıkmadı"


@trial("code_editor", "sahte kodlama modeli; sayfaları yerine kâğıt sayfa")
def _code_editor(tmp):
    """Everything the editor's page and the terminal's page can ask of FRIDAY is answered: save, reload, tabs, problems, tidy, go to, rename, words about the code, shells."""
    from PyQt6.QtGui import QGuiApplication
    given = tmp / "secilen" / "ek.txt"
    given.parent.mkdir()
    given.write_text("ek", encoding="utf-8")
    with closed_off(("git",), given), code_screen(tmp) as (view, proj, until):
        view.open_code("alan.py", 1)
        page = view.bench.editor
        view.bench._look.stop()                              # its once-a-second look would take the other program's text in before the save is tried
        need(any(c == "ide.open" for c, _a in page.told), "dosya editöre gitmedi")

        def says(what, data, answer="", seconds=10):
            page.told.clear()
            page.heard.emit(what, data)
            need(not answer or until(lambda: any(c == answer for c, _a in page.told), seconds), f"editör ‘{what}’ dedi, karşılığı gelmedi")
            return next((a for c, a in page.told if c == answer), ())
        text = "def alan(a, b):\n    return a * b * 1\n\n\nprint(alan(2, 3))\n"
        need(says("save", {"path": "alan.py", "text": text}, "ide.saved")[1] == "" and "* 1" in (proj / "alan.py").read_text(encoding="utf-8"), "kaydedilmedi")
        (proj / "alan.py").write_text(text.replace("* 1", "* 2"), encoding="utf-8")
        need(says("save", {"path": "alan.py", "text": text}, "ide.saved")[1] == "stale", "diskte değişen dosyanın üstüne yazdı")
        need("* 2" in says("reload", {"path": "alan.py"}, "ide.take")[1], "diskteki hâli gelmedi")
        says("dirty", {"path": "alan.py", "dirty": True})
        need("alan.py" in view.bench.dirty, "kaydedilmemiş dosya bilinmiyor")
        says("dirty", {"path": "alan.py", "dirty": False})
        says("tabs", {"open": [{"path": "alan.py", "pinned": False}, {"path": "index.html", "pinned": False}], "now": "alan.py"})
        need(view.bench.now == "alan.py" and view.bench._file().is_file(), "açık sekmeler saklanmadı")
        need(says("lint", {"path": "alan.py", "text": "def ("}, "ide.problems")[1], "yazım hatası gösterilmedi")
        says("format", {"path": "alan.py", "text": "x=1"})
        says("definition", {"word": "alan", "path": "index.html", "line": 0}, "ide.open")
        says("references", {"word": "alan", "path": "alan.py", "line": 0})
        need(until(lambda: view.finder.isVisible(), 10), "kullanıldığı yerler listelenmedi")
        view.finder.hide()
        QGuiApplication.clipboard().setText("yapış")
        need(says("paste", {}, "ide.paste")[0] == "yapış", "yapıştırılmadı")
        says("copy", {"text": "kopya"})
        need(QGuiApplication.clipboard().text() == "kopya", "kopyalanmadı")
        says("rename", {"word": "alan", "path": "alan.py"})
        need(until(lambda: "def deneme(" in (proj / "alan.py").read_text(encoding="utf-8")), "ad her yerde değişmedi")
        says("reveal", {"path": "alan.py"})
        says("suggest", {"path": "alan.py", "before": "x = ", "after": "", "at": 4}, "ide.note")
        before = len(view.session.items)
        says("ai", {"words": "açıkla", "path": "alan.py", "from": 1, "to": 2, "text": "def alan"}, "ide.save")
        need(until(lambda: len(view.session.items) > before) and until(lambda: not view.session.busy), "işaretlenen kod ajana gitmedi")
        says("close", {"path": "alan.py"}, "ide.save")
        says("command", {"name": "files"})
        need(until(lambda: view.finder.isVisible(), 5), "editördeki kısayol dosya aramayı açmadı")
        view.finder.hide()
        view.new_terminal()
        term, bench = view.bench.terminal, view.bench
        need(bench._terms and any(c == "term.start" for c, _a in term.told), "terminal başlamadı")
        n = next(iter(bench._terms))
        typed = []
        bench._terms[n] = Mock(write=typed.append)
        for what, data in (("type", {"id": n, "data": "dir"}), ("resize", {"id": n, "cols": 90, "rows": 20}), ("copy", {"text": "t"}), ("paste", {}), ("shells", {}), ("command", {"name": "bench"}), ("kill", {"id": n})):
            term.heard.emit(what, data)
            until(lambda: False, 0.05)
        need(typed == ["dir"] and n not in bench._terms and any(c == "term.paste" for c, _a in term.told), "terminale yazılan gitmedi ya da kapanmadı")
        view.do("terminal")
        for words, mode in (("alan", "files"), ("not", "text"), ("deneme", "symbols")):
            view.finder.ask(mode)
            view.finder.entry.setText(words)
            need(until(lambda: view.finder.list.count() and view.finder.list.item(0).text() != "Bulunamadı", 10), f"{mode} araması ‘{words}’ sözünü bulamadı")
        view.finder.hide()
    return True, "kaydetme, yenileme, sekmeler, hata gösterme, düzenleme, tanıma gitme, ad değiştirme, öneri, terminal ve aramalar karşılığını buldu"


@trial("code_skills", "sahte kodlama modeli")
def _code_skills(tmp):
    """Each ready-made skill of Kod Ajanı ("/incele", "/tasarla" …), called by its name: its instructions reach the model with the wish."""
    from code_chat import commands, engine
    from code_chat.extras import BUILT_IN
    proj = tmp / "ev"
    proj.mkdir()
    (proj / "a.py").write_text("print(1)\n", encoding="utf-8")
    seen, wrong = [], []
    brain = Mock(turn=lambda h: (seen.append(str(h[-1].get("text"))), ("Tamam.", [], None))[1])
    brain.name = "deneme"
    for name, (_about, body) in BUILT_IN.items():
        s = engine.Session(proj, None, tmp / "kod" / "sohbetler", lambda: [brain])
        ended, words = [], body.replace("$ARGUMENTS", "bahçe").strip().split("\n")[0][:60]
        s.done.append(ended.append)
        seen.clear()
        s.send(f"/{name} bahçe")
        end = time.monotonic() + 20
        while not ended and time.monotonic() < end:
            time.sleep(0.01)
        if not ended or not seen or words not in seen[0] or "bahçe" not in seen[0]:
            wrong.append(name)
        s.delete()
    lost = [n for n, to in commands.WORK.items() if to not in BUILT_IN]
    need(not wrong and not lost, f"modele ulaşmayan beceri: {', '.join(wrong + lost)}")
    return True, f"{len(BUILT_IN)} hazır beceri adıyla çağrıldı, yönergesi istekle birlikte modele gitti"
