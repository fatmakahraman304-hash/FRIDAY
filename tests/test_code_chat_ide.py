"""Kod Ajanı's working side: files, editor, terminal, finder, index, and changes judged one by one (code_chat/workbench.py, pty.py, index.py)."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import engine, hub, index, pty
from tests.test_code_chat import Desk, call

ROOT = Path(__file__).resolve().parent.parent


class Room(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve() / "proje"
        self.dir.mkdir()

    def put(self, rel, text):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


class Terminals(Room):
    def test_a_real_shell_runs_shows_and_ends(self):
        said, ended = [], []
        name, argv = pty.shells()[0]
        with patch.dict(os.environ, {"GIZLI_API_KEY": "cok-gizli-deger"}):
            t = pty.Term(self.dir, argv, said.append, ended.append)
        self.addCleanup(t.stop)

        def until(ready, seconds=60):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not ready():
                time.sleep(0.05)
            return ready()
        self.assertTrue(until(lambda: said), name)
        t.resize(120, 30)
        (self.dir / "d.py").write_text("import os, sys\nprint('top', 6 * 7, sys.stdout.isatty(), os.getcwd(), os.environ.get('GIZLI_API_KEY'))\n", encoding="utf-8")
        t.write(("& " if os.name == "nt" else "") + f'"{sys.executable}" d.py\r')
        self.assertTrue(until(lambda: "top 42 True" in "".join(said)), "".join(said)[-600:])
        self.assertNotIn("cok-gizli-deger", "".join(said))
        t.write("exit 3\r")
        self.assertTrue(until(lambda: ended), "".join(said)[-300:])
        self.assertEqual((ended, t.running), ([3], False))

    def test_stopping_ends_what_runs_in_it(self):
        ended, said = [], []
        (self.dir / "d.py").write_text("import time\nprint('basladi', flush=True)\ntime.sleep(120)\n", encoding="utf-8")
        t = pty.Term(self.dir, [sys.executable, "d.py"], said.append, ended.append)
        end = time.monotonic() + 40
        while time.monotonic() < end and "basladi" not in "".join(said):
            time.sleep(0.05)
        t.stop()
        end = time.monotonic() + 15
        while time.monotonic() < end and not ended:
            time.sleep(0.05)
        self.assertEqual(len(ended), 1)

    def test_a_program_that_is_not_there(self):
        with self.assertRaises(OSError):
            pty.Term(self.dir, [str(self.dir / "yok.exe")], print, print)


class Indexed(Room):
    def setUp(self):
        super().setUp()
        self.put("hesap/__init__.py", "")
        self.put("hesap/alan.py", '"""Alan."""\nclass Oda:\n    """Bir oda."""\n    def alan(self):\n        return 1\n\n\ndef daire(r):\n    "daire yazısı"  # daire\n    return r\n\n\ndef bos():\n    return 0\n')
        self.put("main.py", "from hesap.alan import daire\nfrom flask import Flask\napp = Flask(__name__)\n\n\n@app.get('/alan')\ndef sayfa():\n    return daire(2)\n")
        self.put("web/a.ts", "import {b} from './b';\nexport const topla = (x: number) => x;\nexport class Kutu {\n  ac(x) {\n  }\n}\n")
        self.put("web/b.ts", "export function b() {}\n")
        self.put(".env", "KEY=gizli")
        self.put("tests/test_a.py", "def test_daire(): pass\n")
        self.ix = index.Index(self.dir, self.dir.parent / "oda")
        self.ix.refresh()

    def test_definitions_references_and_links(self):
        self.assertEqual([(r["path"], r["line"]) for r in self.ix.find("daire")], [("hesap/alan.py", 8)])
        self.assertEqual(sorted((r["path"], r["line"]) for r in self.ix.references("daire", "main.py")), [("hesap/alan.py", 8), ("main.py", 1), ("main.py", 8)])
        self.assertEqual(self.ix.links()["main.py"], {"hesap/alan.py"})
        self.assertEqual(self.ix.links()["web/a.ts"], {"web/b.ts"})
        self.assertEqual({s["name"] for s in self.ix.symbols("ku")}, {"Kutu"})
        self.assertIn("web/a.ts", {r["path"] for r in self.ix.find("topla")})

    def test_the_map_names_what_matters_and_no_secret(self):
        text = self.ix.map(request="daire alanını düzelt")
        for word in ("main.py", "GET /alan", "tests", "hesap/alan.py", "Python"):
            self.assertIn(word, text)
        self.assertNotIn(".env", self.ix.files)
        self.assertEqual(self.ix.relevant("daire alanını düzelt")[0], "hesap/alan.py")

    def test_only_what_changed_is_read_again(self):
        self.assertEqual(self.ix.refresh(), 0)
        self.assertEqual(index.Index(self.dir, self.dir.parent / "oda").refresh(), 0)      # from the disk
        self.put("main.py", "def yeni(): pass\n")
        (self.dir / "web" / "b.ts").unlink()
        self.assertEqual(self.ix.refresh(), 1)
        self.assertTrue(self.ix.find("yeni") and not self.ix.find("b"))

    def test_a_name_changes_everywhere_but_not_in_words(self):
        got = self.ix.rename("daire", "cember", "main.py")
        self.assertEqual(set(got), {"main.py", "hesap/alan.py"})
        self.assertIn('def cember(r):\n    "daire yazısı"  # daire', got["hesap/alan.py"])
        for bad in ("", "1a", "a b", "daire"):
            with self.assertRaises(ValueError):
                self.ix.rename("daire", bad)

    def test_what_stands_out(self):
        self.assertEqual([x.split()[-1] for x in self.ix.unused() if "bos" in x], ["bos"])
        body = "    a = 1\n    b = 2\n    c = a + b\n    d = c * 2\n    e = d - 1\n    f = e + a\n    return f\n"
        self.put("x.py", f"def bir():\n{body}\n\ndef iki():\n{body}\nimport subprocess\nsubprocess.run('ls', shell=True)\n")
        self.ix.refresh()
        self.assertEqual(len(self.ix.twins()), 1)
        self.assertTrue(any("shell=True" in r for r in self.ix.risks()))


class Files(Room):
    def test_the_editor_keeps_line_ends_and_never_writes_over_somebody(self):
        from code_chat.workbench import Desk as Table
        t = Table(self.dir)
        (self.dir / "w.txt").write_bytes(b"\xef\xbb\xbfbir\r\niki\r\n")
        self.assertEqual(t.read("w.txt"), ("bir\niki\n", True))
        self.assertEqual(t.write("w.txt", "bir\nüç\n"), "")
        self.assertEqual((self.dir / "w.txt").read_bytes(), b"\xef\xbb\xbfbir\r\n" + "üç\r\n".encode())
        time.sleep(0.02)
        (self.dir / "w.txt").write_text("başkası", encoding="utf-8")
        self.assertTrue(t.moved("w.txt"))
        self.assertEqual(t.write("w.txt", "ben"), "stale")
        self.assertEqual((self.dir / "w.txt").read_text(encoding="utf-8"), "başkası")
        t.read("w.txt")
        was = t.path("w.txt").stat()
        t.path("w.txt").write_bytes(b"baska program")
        os.utime(t.path("w.txt"), ns=(was.st_atime_ns, was.st_mtime_ns))         # changed within the same tick of the clock
        self.assertEqual(t.write("w.txt", "ben"), "stale")
        self.assertEqual(t.write("w.txt", "ben", force=True), "")
        (self.dir / "eski.txt").write_bytes("şğı".encode("cp1254"))
        self.assertEqual(t.read("eski.txt"), ("şğı", False))
        (self.dir / "r.bin").write_bytes(b"a\0b")
        for bad in ("../x.txt", ".git/config", "r.bin", "yok.txt"):
            with self.assertRaises(OSError):
                t.read(bad)
        self.assertIn("dışında", t.write("../x.txt", "a"))

    def test_faults_and_tidying(self):
        from code_chat import workbench as w
        self.assertEqual(w.faults("a.py", "def f(:\n")[0]["line"], 1)
        self.assertEqual(w.faults("a.json", '{\n"a": }')[0]["line"], 2)
        self.assertFalse([f for f in w.faults("a.py", "x = 1\n") if f["kind"] == "error"])
        self.assertEqual(w.formatted(self.dir, "a.json", '{"ş":1}'), '{\n  "ş": 1\n}\n')
        with self.assertRaises(RuntimeError):
            w.formatted(self.dir, "a.lua", "x=1")

    def test_the_tree_makes_moves_copies_and_marks(self):
        from PyQt6.QtWidgets import QApplication

        from code_chat.settings import Settings
        from code_chat.workbench import Explorer, git_marks
        app = QApplication.instance() or QApplication(["deneme"])
        self.put("src/a.py", "1")
        self.put(".gizli/x", "1")
        self.put("node_modules/x.js", "1")
        ex, told, moved = Explorer(Settings(self.dir.parent)), [], []
        ex.told.connect(told.append)
        ex.moved.connect(lambda a, b: moved.append((a, b)))
        ex.set_folder(self.dir)
        root = ex.tree.invisibleRootItem()
        names = lambda p=root: [p.child(i).text(0) for i in range(p.childCount())]                        # noqa: E731
        self.assertEqual(names(), ["src"])
        self.assertTrue(ex.create("src/yeni.py", False) and ex.create("belge", True))
        self.assertTrue(ex.move("src/a.py", "belge/b.py") and ex.copy("belge/b.py", "belge") and ex.copy("belge", "src"))
        self.assertTrue((self.dir / "belge" / "b (2).py").is_file() and (self.dir / "src" / "belge" / "b.py").is_file())
        self.assertEqual(moved, [("src/a.py", "belge/b.py")])
        for no in (lambda: ex.create("../x", False), lambda: ex.create("belge", True), lambda: ex.move("belge", "belge/ic/belge"), lambda: ex.copy("src", "src/belge"), lambda: ex.move("src", "../kac")):
            self.assertFalse(no())
        self.assertEqual(len(told), 5)
        ex.reveal("belge/b.py")
        self.assertEqual(ex.picked(), ["belge/b.py"])
        with patch("send2trash.send2trash") as bin_:
            ex.delete(["belge/b.py"])
        bin_.assert_called_once()
        for c in (["init", "-q"], ["add", "belge"], ["-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-qm", "x"]):
            subprocess.run(["git", *c], cwd=self.dir, check=True, capture_output=True)
        self.put("belge/b.py", "2")
        marks = git_marks(self.dir)
        self.assertEqual((marks["belge/b.py"], marks["src/yeni.py"]), ("M", "A"))
        ex._mark(self.dir, marks)
        ex.show()
        app.processEvents()
        end = time.monotonic() + 20
        while time.monotonic() < end and not ex.marks:
            app.processEvents()
            time.sleep(0.01)
        self.put("disaridan.txt", "x")                                            # made by another program
        while time.monotonic() < end and "disaridan.txt" not in names():
            app.processEvents()
            time.sleep(0.01)
        self.assertIn("disaridan.txt", names())
        time.sleep(1)
        self.dir.rename(self.dir.with_name("tasindi"))                            # an open tree does not hold the folder (Windows did)
        ex.hide()
        ex.set_folder(None)


class Judged(Desk):
    LINES = "".join(f"satir{i}\n" for i in range(30))

    def changed(self):
        (self.dir / "a.txt").write_text(self.LINES, encoding="utf-8")
        s = self.session(("", [call("edit_file", path="a.txt", old="satir3\n", new="UC\n"), call("edit_file", path="a.txt", old="satir25\n", new="YB\n"), call("write_file", path="b.txt", content="b")], None), ("Oldu.", [], None))
        self.talk(s, "yap")
        return s, self.last(s, "end")

    def test_one_place_is_refused_and_the_rest_stays(self):
        s, end = self.changed()
        self.assertIn("geri alındı", s.reject_part(end["id"], "a.txt", 0))
        text = (self.dir / "a.txt").read_text(encoding="utf-8")
        self.assertTrue("satir3\n" in text and "YB" in text)
        f = next(f for f in end["files"] if f["path"] == "a.txt")
        self.assertEqual((f["add"], f["del"], f["diff"].count("@@ ")), (1, 1, 1))
        s.reject_part(end["id"], "a.txt", 0)
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), self.LINES)
        self.assertEqual(f["state"], "back")
        self.assertFalse(end["undone"])                        # b.txt is still there

    def test_one_file_is_refused_or_kept(self):
        s, end = self.changed()
        s.accept(end["id"], "a.txt")
        s.undo(end["id"], "b.txt")
        self.assertFalse((self.dir / "b.txt").exists())
        self.assertIn("UC", (self.dir / "a.txt").read_text(encoding="utf-8"))
        self.assertEqual({f["path"]: f["state"] for f in end["files"]}, {"a.txt": "kept", "b.txt": "back"})
        s.undo(end["id"])                                       # what was kept can still be taken back
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), self.LINES)
        self.assertTrue(end["undone"])

    def test_a_place_is_not_taken_back_after_somebody_wrote(self):
        s, end = self.changed()
        (self.dir / "a.txt").write_text("benim", encoding="utf-8")
        self.assertIn("sonradan", s.reject_part(end["id"], "a.txt", 0))
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), "benim")

    def test_a_change_by_hand_is_shown_and_undone_the_same_way(self):
        (self.dir / "a.py").write_text("def x(): pass\n", encoding="utf-8")
        s = self.session()
        self.assertEqual(s.hand_edit({"a.py": "def y(): pass\n"}, "x → y"), "")
        s.undo(self.last(s, "end")["id"])
        self.assertEqual((self.dir / "a.py").read_text(encoding="utf-8"), "def x(): pass\n")

    def test_work_cut_by_closing_can_go_on(self):
        s = self.session(("Tamam.", [], None))
        self.talk(s, "başla")
        s.items = s.items[:-1]
        s.save()
        back = engine.Session.load(self.store / f"{s.id}.json")
        self.assertTrue(back.items[-1]["kind"] == "end" and back.items[-1]["stopped"])
        self.assertEqual(back.again(), "başla")

    def test_a_suggestion_is_only_the_code_that_comes_next(self):
        class B:
            name = "küçük-mini"

            def turn(self, _h):
                return "```python\n    return a + b\n```", [], None
        with patch.object(engine, "load_agent", lambda: type("A", (), {"brains": staticmethod(lambda: []), "BrainError": RuntimeError})):
            self.assertEqual(engine.suggestion([B()], "a.py", "def f(a, b):\n    return", ""), " a + b")


class Screen(Desk):
    def test_the_window_opens_files_finds_and_judges(self):
        from PyQt6.QtWidgets import QApplication, QPushButton

        from code_chat import workbench
        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication(["deneme"])
        (self.dir / "main.py").write_text("def alan(): return 1\n", encoding="utf-8")
        ran = []

        class Flat(workbench.QWidget):                          # the pages themselves are tried by tools/verify_kod_editoru.py
            heard = workbench.pyqtSignal(str, object)
            view, ready = None, True

            def __init__(self, _name, parent=None):
                super().__init__(parent)

            def run(self, fn, *args):
                ran.append((fn, args))

            focused = lambda self: False                                                                  # noqa: E731
            focus = lambda self: None                                                                     # noqa: E731
        s = self.session(("", [call("edit_file", path="main.py", old="return 1", new="return 2")], None), ("Oldu.", [], None), ("Denemedim.", [], None), ("Bak.", [], None))

        def until(ready, seconds=20):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not ready():
                app.processEvents()
                time.sleep(0.01)
            return ready()
        with patch.object(workbench, "Page", Flat):
            view = CodeChatView(store=self.store, brains=lambda: [self.brain])
            hub.adopt(s)
            view._show(s)
            view.resize(1500, 900)
            view.show()
            app.processEvents()
            view.do("bench")
            self.assertTrue(view.bench.isVisible() and view.settings["ide"] and view.explorer.isVisible())
            view.open_code("main.py", 1)
            self.assertTrue(any(f == "ide.open" and a[0]["path"] == "main.py" for f, a in ran))
            view.do("files")
            self.assertTrue(until(lambda: view.finder.list.count() == 1))
            view.finder.entry.setText("#al")
            self.assertTrue(until(lambda: view.finder.list.count() and "alan" in view.finder.list.item(0).text()))
            view.finder.entry.setText("?return")
            self.assertTrue(until(lambda: view.finder.list.count() and "main.py:1" in view.finder.list.item(0).text()))
            view.finder.entry.setText(">terminal")
            self.assertTrue(until(lambda: view.finder.list.count() >= 2))
            view.finder.hide()
            s.send("iki yap")
            self.assertTrue(until(lambda: not s.busy and any(f == "ide.refresh" and "return 2" in a[1] for f, a in ran)))      # the open tab follows the agent
            view.show_changes(self.last(s, "end")["id"])
            next(b for b in view.files.parentWidget().findChildren(QPushButton) if b.text() == "Reddet").click()
            app.processEvents()
            self.assertIn("return 1", (self.dir / "main.py").read_text(encoding="utf-8"))
            view._about_code({"path": "main.py", "from": 1, "to": 1, "text": "def alan(): return 1", "words": "Bunu açıkla."})
            self.assertTrue(until(lambda: len(self.brain.seen) == 4 and not s.busy))
            self.assertIn("@main.py satır 1", self.brain.seen[3][-1]["text"])
            view.settings.set(theme="acik")
            bench = view.bench
            view.rebuild()
            self.assertTrue(view.bench is bench and until(bench.isVisible))
            view.settings.set(theme="koyu")
            view.shutdown()
            view.close()
            hub.forget(s.id)

    def test_the_pages_for_real(self):
        try:
            import PyQt6.QtWebEngineWidgets  # noqa: F401
        except ImportError:
            self.skipTest("PyQt6-WebEngine yok")
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "verify_kod_editoru.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        rows = [x for x in r.stdout.splitlines() if x.startswith("{")]
        self.assertTrue(rows, (r.stdout + r.stderr)[-1500:])
        got = json.loads(rows[-1])
        self.assertTrue(got["ok"], got)


if __name__ == "__main__":
    unittest.main()
