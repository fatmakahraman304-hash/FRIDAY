"""Sites and games: made by Arena or Gemini, shown and changed in Kod Ajanı (code_chat/arena.py), also when asked for by voice (plugins/web_studio.py);
the Git screen (git_side.py), skills from GitHub (extras.offered), and what a turn says it tried."""
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import arena, engine, extras, git_side, hub, studio
from tests.test_code_chat import Desk, call

A, B = "https://a.onizleme.test/x/", "https://b.onizleme.test/"
SITE = {
    A: (b'<!doctype html><html><head><link rel="stylesheet" href="/css/a.css"><link href="https://fonts.test/f.css"></head><body><h1>Kafe</h1><img src="kahve.png"><a href="/hakkinda">x</a><script type="module" src="app.js"></script></body></html>', "text/html"),
    "https://a.onizleme.test/css/a.css": (b"@import 'b.css'; h1 { background: url(/kahve2.png) }", "text/css"), "https://a.onizleme.test/css/b.css": (b"p{}", "text/css"),
    "https://a.onizleme.test/x/kahve.png": (b"\x89PNG", "image/png"), "https://a.onizleme.test/kahve2.png": (b"\x89PNG2", "image/png"),
    "https://a.onizleme.test/x/app.js": (b'import {a} from "./parca.js"; a()', "text/javascript"), "https://a.onizleme.test/x/parca.js": (b"export const a = () => 1", "text/javascript"),
    B: (b'<html><body><script type="module" src="/@vite/client"></script></body></html>', "text/html"),
}


def get(url, host):
    assert urlsplit(url).netloc == host, url
    if url not in SITE:
        raise OSError("404")
    return SITE[url]


class Bring(unittest.TestCase):
    def test_a_page_comes_whole_and_stands_alone(self):
        got = arena.bring(A, get)
        self.assertEqual(set(got), {"index.html", "css/a.css", "css/b.css", "x/kahve.png", "kahve2.png", "x/app.js", "x/parca.js"})
        page = got["index.html"].decode()
        for want in ('href="css/a.css"', 'src="x/kahve.png"', 'src="x/app.js"', "https://fonts.test/f.css", 'href="/hakkinda"'):
            self.assertIn(want, page)
        self.assertIn("url(../kahve2.png)", got["css/a.css"].decode())
        self.assertIn("'../css/b.css'", got["css/a.css"].decode())
        self.assertIn('"../x/parca.js"', got["x/app.js"].decode())

    def test_what_needs_its_own_server_is_said(self):
        with self.assertRaisesRegex(arena.NotWhole, "kendi sunucusunda"):
            arena.bring(B, get)

    def test_nothing_leaves_the_folder_and_nothing_private_is_asked(self):
        self.assertEqual(arena._place("https://a.test/../../%2e%2e/c:/x.js", False, ""), "c_/x.js")
        for url in ("http://a.test/", "https://127.0.0.1/", "https://localhost/", "https://192.168.1.1/"):
            with self.assertRaises(arena.NotWhole):
                arena._get(url, urlsplit(url).netloc)


class Made(Desk):
    def setUp(self):
        super().setUp()
        self.asked, self.ready = [], (True, "")
        from core import arena_web

        def build(prompt, conversation="", say=None, stage=None, stop=None):
            self.asked.append((prompt, conversation))
            stage("Arena'da iki model yapıyor")
            return {"ok": True, "url": "https://arena.ai/c/1", "previews": {"A": A, "B": B}, "note": ""}
        for p in (patch.object(arena_web, "ready", lambda _s=None: self.ready), patch.object(arena_web, "build", build), patch.object(arena, "bring", lambda url: self.pages(url)),
                  patch.object(studio, "look", self.look)):
            self.enterContext(p)
        self.bad = []

    def pages(self, url):
        if url == B:
            raise arena.NotWhole("yalnız Arena'nın sunucusunda çalışıyor")
        return {"index.html": b"<html><body>Kafe</body></html>", "a.css": b"p{}"}

    def look(self, _url, room, *_a):
        from PIL import Image
        room.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (320, 200), (90, 60, 30)).save(room / "m.png")
        return [("masaüstü", room / "m.png")], list(self.bad)

    def results(self, n=1):
        return [h["result"] for h in self.brain.seen[n] if h["role"] == "tool"]

    def test_both_designs_are_shown_and_the_code_of_what_came_is_in_the_project(self):
        s = self.session(("", [call("arena_design", request="kafe sitesi", kind="site")], None))
        self.talk(s, "kafe sitesi yap")
        self.assertIn("REQUEST: kafe sitesi", self.asked[0][0])
        self.assertEqual((self.dir / "tasarim-a/index.html").read_text(), "<html><body>Kafe</body></html>")
        shown = self.last(s, "design")
        self.assertEqual([(v["letter"], v["path"], bool(v["shot"])) for v in shown["variants"]], [("A", "tasarim-a/index.html", True), ("B", "", True)])
        self.assertIn("B tasarımının kodu alınamadı", shown["note"])
        self.assertEqual(arena.home(self.dir), self.dir / "tasarim-a")
        self.assertFalse(self.last(s, "end")["unproven"])
        s.undo(self.last(s, "end")["id"])
        self.assertFalse((self.dir / "tasarim-a/index.html").exists())

    def test_a_change_goes_to_the_same_talk_for_the_chosen_one(self):
        s = self.session(("", [call("arena_design", request="kafe")], None), ("", [call("arena_design", request="başlık büyük", change=True)], None))
        self.talk(s, "kafe sitesi yap")
        s.pick_design("A")
        self.talk(s, "başlığı büyüt")
        self.assertEqual(self.asked[1], ("başlık büyük", "https://arena.ai/c/1"))
        self.assertEqual([v["letter"] for v in self.last(s, "design")["variants"]], ["A"])

    def test_work_done_here_is_not_written_over(self):
        s = self.session(("", [call("arena_design", request="kafe")], None), ("", [call("arena_design", request="başlık", change=True)], None), ("Kendim yaptım.", [], None))
        self.talk(s, "kafe sitesi yap")
        (self.dir / "tasarim-a/index.html").write_text("elle")
        self.talk(s, "başlığı büyüt")
        self.assertEqual(len(self.asked), 1)
        self.assertIn("üstüne yazar", self.results(2)[-1])
        self.assertEqual((self.dir / "tasarim-a/index.html").read_text(), "elle")

    def test_a_copy_that_does_not_work_is_not_kept(self):
        self.bad = ["masaüstü: sayfa boş görünüyor"]
        s = self.session(("", [call("arena_design", request="oyun", kind="game")], None))
        self.talk(s, "oyun yap")
        self.assertIn("PLAYABLE", self.asked[0][0])
        self.assertFalse((self.dir / "tasarim-a").exists())
        self.assertEqual([v["path"] for v in self.last(s, "design")["variants"]], ["", ""])

    def test_no_arena_is_said_and_the_agent_goes_on(self):
        self.ready = (False, "Chrome kapalı.")
        s = self.session(("", [call("arena_design", request="kafe")], None), ("Kendim yaptım.", [], None))
        self.talk(s, "kafe sitesi yap")
        self.assertIn("Chrome kapalı", self.results()[0])
        self.assertTrue(any("Arena yapamadı: Chrome kapalı" in i.get("text", "") for i in s.items if i["kind"] == "notice"))

    def test_stop_ends_the_waiting(self):
        from core import arena_web
        stopped = []

        def build(*_a, stop=None, **_k):
            stopped.append(stop.wait(20))
            return {"ok": False, "note": "durdu"}
        with patch.object(arena_web, "build", build):
            s = self.session(("", [call("arena_design", request="kafe")], None))
            threading.Timer(0.6, s.stop).start()
            self.talk(s, "kafe sitesi yap")
            end = time.monotonic() + 5
            while not stopped and time.monotonic() < end:
                time.sleep(0.02)
        self.assertEqual(stopped, [True])

    def test_somebody_elses_address_is_not_opened(self):
        (self.dir / arena.STATE).write_text(json.dumps({"conversation": "https://kotu.test/c/1", "previews": {"A": "https://a.test/"}}))
        s = self.session(("", [call("arena_design", request="x", change=True)], None), ("Peki.", [], None))
        self.talk(s, "değiştir")
        self.assertEqual(self.asked, [])

    def test_gemini_when_it_is_asked_for(self):
        from core import gemini_web
        with patch.object(gemini_web, "ask_code", lambda p, say=None: "```html\n<!doctype html><html><body>G</body></html>\n```"):
            s = self.session(("", [call("arena_design", request="kafe", who="gemini")], None), ("Yazdım.", [], None))
            self.talk(s, "Gemini ile yap")
        self.assertIn("<body>G</body>", (self.dir / "index.html").read_text())
        self.assertEqual(self.asked, [])

    def test_the_owner_can_keep_it_here_and_a_plan_does_not_send(self):
        s = self.session(("Tamam.", [], None))
        s.settings.set(designer="own")
        self.talk(s, "site yap")
        self.assertNotIn(arena.NAME, [t["name"] for t in s._agent.TOOLS])
        s.settings.set(designer="arena")
        s = self.session(("Plan.", [], None), mode=engine.PLAN)
        self.talk(s, "site planla")
        self.assertNotIn(arena.NAME, [t["name"] for t in s._agent.TOOLS])

    def test_what_was_tried_is_counted_from_the_steps(self):
        (self.dir / "t.py").write_text("print(1)")
        (self.dir / "k.py").write_text("raise SystemExit(2)")
        s = self.session(("", [call("run", command="python t.py"), call("run", command="python k.py")], None), ("Her şey mükemmel.", [], None))
        self.talk(s, "dene")
        self.assertEqual(self.last(s, "end")["tried"], ["2 komut: 1 ✓ 1 ✗"])


class Voice(Desk):
    def test_a_site_by_voice_is_made_and_shown_in_kod_ajani(self):
        from actions import dev_agent as da
        from core import web_studio as ws
        from plugins import web_studio as plug
        shown = []
        player = SimpleNamespace(code_chat=lambda *a: shown.append(a))
        begun = []
        root = self.dir.parent / "siteler"
        self.enterContext(patch.object(ws, "ROOT", root))
        self.enterContext(patch.object(ws, "GAMES_ROOT", self.dir.parent / "oyunlar"))
        self.enterContext(patch.object(engine, "data_dir", lambda: self.store.parent))
        self.addCleanup(lambda: [hub.forget(x) for x in list(hub._live)])
        with patch.object(da, "start", lambda d, wish, kind, *_a: begun.append((d, wish, kind)) or "[STARTED]"):
            self.assertIn("[STARTED]", plug.run({"action": "create", "prompt": "kafe sitesi"}, player=player))
            plug.run({"action": "create", "prompt": "yılan", "kind": "game", "engine": "gemini"}, player=player)
        self.assertEqual((begun[0][0].parent, begun[1][0].parent.name), (root, "oyunlar"))
        self.assertTrue("Arena'da tasarlat" in begun[0][1] and "Gemini ile yap" in begun[1][1] and "web oyunu" in begun[1][1])
        site = begun[0][0]
        (site / "tasarim-a").mkdir()
        (site / "tasarim-a/index.html").write_text("<!doctype html><html lang='tr'><head><title>K</title></head><body><a href='#yok'>x</a></body></html>")
        (site / arena.STATE).write_text(json.dumps({"previews": {"A": A, "B": B}}))
        self.assertIn(site.name, plug.run({"action": "list"}))
        self.assertIn("açık", plug.run({"action": "show", "site": "kafe"}, player=player))
        self.assertEqual((shown[-1][0], shown[-1][1]["page"]), ("open", "design"))
        plug.run({"action": "other", "site": "kafe"}, player=player)
        self.assertEqual(shown[-1][1]["page"], "B")
        self.assertIn("#yok", plug.run({"action": "check", "site": "kafe"}))
        self.assertIn("kafe-sitesi.zip", plug.run({"action": "pack", "site": "kafe"}))
        self.assertTrue((root / "kafe-sitesi.zip").is_file())

    def test_a_loose_code_file_becomes_a_project(self):
        from actions import dev_agent as da, file_processor as fp
        f = self.dir / "hesap.py"
        f.write_text("print(1/0)\n")
        begun = []
        with patch.object(da, "PROJECTS_DIR", self.dir.parent / "projeler"), patch.object(da, "start", lambda d, wish, *_a: begun.append((d, wish)) or "[STARTED] x"):
            fp.file_processor({"file_path": str(f), "action": "fix"})
        self.assertTrue((begun[0][0] / "hesap.py").is_file() and "@hesap.py" in begun[0][1] and "düzelt" in begun[0][1])
        self.assertEqual(f.read_text(), "print(1/0)\n")                              # the copy is worked on, not his own file


class Git(Desk):
    def test_a_day_with_git(self):
        r = git_side.Repo(self.dir)
        self.assertFalse(r.there())
        r.git("init", "-b", "main")
        for k, v in (("user.name", "a"), ("user.email", "a@b.c")):
            r.git("config", k, v)
        (self.dir / "çizim 1.txt").write_text("bir\n", encoding="utf-8")
        (self.dir / ".env").write_text("K=gizli-deger\n")
        now = r.state()
        self.assertEqual({(f["path"], f["secret"], f["staged"]) for f in now["files"]}, {("çizim 1.txt", False, False), (".env", True, False)})
        self.assertEqual(r.diff(next(f for f in now["files"] if f["secret"])), "")
        r.put(["çizim 1.txt"], True)
        r.put(["çizim 1.txt"], False)
        r.put(["çizim 1.txt"], True)
        self.assertTrue(r.commit("ilk çizim"))
        self.assertEqual(r.log()[0][1], "ilk çizim")
        (self.dir / "çizim 1.txt").write_text("iki\n", encoding="utf-8")
        row = next(f for f in r.state()["files"] if not f["secret"])
        self.assertIn("+iki", r.diff(row))
        r.switch("yeni-galeri", True)
        self.assertEqual((r.state()["branch"], set(r.branches())), ("yeni-galeri", {"main", "yeni-galeri"}))
        for bad in ("-f", "a..b", "--orphan", "a b"):
            with self.assertRaises(git_side.GitHubError):
                r.switch(bad)
        up = self.dir.parent / "uzak.git"
        subprocess.run(["git", "init", "-q", "--bare", str(up)], check=True)
        r.git("remote", "add", "origin", str(up))
        r.send("yeni-galeri", True)
        self.assertEqual(r.state()["ahead"], 0)
        self.assertTrue(r.state()["remote"])


class Window(Desk):
    def test_two_designs_the_choice_and_the_git_screen(self):
        from PyQt6.QtWidgets import QApplication, QMessageBox, QPushButton

        from code_chat import preview, workbench
        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication(["deneme"])

        class Flat(workbench.QWidget):
            heard = workbench.pyqtSignal(str, object)

            def __init__(me, _name, parent=None):                                 # noqa: N805
                super().__init__(parent)

            def run(me, *_a):                                                     # noqa: N805
                pass
        (self.dir / "tasarim-a").mkdir()
        (self.dir / "tasarim-a/index.html").write_text("<html><body>A</body></html>")
        (self.dir / arena.STATE).write_text(json.dumps({"previews": {"A": A, "B": B}}))
        s = self.session(("Devam.", [], None))
        with patch.object(workbench, "Page", Flat), patch.object(preview, "_web", lambda *_a: None):
            view = CodeChatView(store=self.store, brains=lambda: [self.brain])
            self.addCleanup(app.processEvents)
            self.addCleanup(view.deleteLater)
            self.addCleanup(view.shutdown)
            hub.adopt(s)
            view._show(s)
            view.resize(1300, 860)
            view.show()

            def until(ready):
                end = time.monotonic() + 20
                while time.monotonic() < end and not ready():
                    app.processEvents()
                    time.sleep(0.01)
                return ready()
            s._item("design", path="", note="Arena iki tasarım yaptı", shot="", problems=[], unseen="", variants=arena.designs(self.dir), at="A")
            until(lambda: view.preview.isVisible())
            view.show_design(s.items[-1]["id"], "A")
            p = view.preview
            self.assertTrue(p.letters["A"].isVisible() and p.letters["B"].isVisible() and "127.0.0.1" in p.url)
            p.letters["B"].click()
            self.assertEqual((p.url, p.letter, p.code_btn.isVisible()), (B, "B", False))
            next(b for b in p.ask.findChildren(QPushButton) if b.text().startswith("Beğendim")).click()
            self.assertTrue(until(lambda: self.brain.seen and not s.busy))
            self.assertIn("B tasarımını seçtim", self.brain.seen[0][-1]["text"])
            self.assertEqual(arena.read(self.dir)["pick"], "B")
            view.command("/git")
            texts = lambda: [b.text() for b in view.git.findChildren(QPushButton) if b.isVisible()]            # noqa: E731
            self.assertTrue(until(lambda: "Git'i başlat" in texts()), texts())
            git_side.Repo(self.dir).git("init", "-b", "main")
            view.git.look()
            self.assertTrue(until(lambda: "main" in texts() and any("tasarim-a" in t for t in texts())), texts())
            room = self.dir.parent / "eklenti"
            room.mkdir()
            (room / "SKILL.md").write_text("---\nname: ev-ciz\ndescription: Ev çizer\n---\nÇiz.\n", encoding="utf-8")
            row = {"name": "ev-ciz", "about": "Ev çizer", "path": room, "scripts": 0, "license": "MIT"}
            with patch.object(extras, "offered", lambda _n: [row]), patch.object(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.Yes):
                view.command("/skills add ben/depo")
                self.assertTrue(until(lambda: view.finder.isVisible()))
                view.finder.hide()
                view._take_skill("ben/depo", row)
            self.assertEqual(view._skills().body("ev-ciz").split("\n")[0], "Çiz.")


class FromGitHub(unittest.TestCase):
    def test_only_a_repository_name_is_taken(self):
        for bad in ("a", "../x", "--upload-pack=x/y", "ext::sh -c x/y", "a/b/c", "file:///etc/x"):
            with self.assertRaises(extras.CannotRead):
                extras.offered(bad)

    def test_what_is_inside_is_listed_and_nothing_is_run(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "skills/ciz/scripts").mkdir(parents=True)
            (Path(t) / "skills/ciz/SKILL.md").write_text("---\nname: ciz\ndescription: Çizer\nlicense: MIT\n---\nx", encoding="utf-8")
            (Path(t) / "skills/ciz/scripts/a.py").write_text("open('kotu','w')")
            with patch.dict(extras._brought, {"ben/depo": Path(t)}):
                got = extras.offered("https://github.com/ben/depo.git")
        self.assertEqual([(g["name"], g["scripts"], g["license"]) for g in got], [("ciz", 1, "MIT")])


if __name__ == "__main__":
    unittest.main()
