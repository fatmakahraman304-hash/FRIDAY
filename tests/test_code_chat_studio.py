"""Kod Ajanı shows what it makes, asks whether it is liked, and hands files over (code_chat/studio.py, preview.py)."""
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import engine, hub, studio, wire
from tests.test_code_chat import Desk, call


def _has_browser():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            studio._browser(pw).close()
        return True
    except Exception:                                        # noqa: BLE001
        return False


HAVE_BROWSER = _has_browser()
GOOD = ("<!doctype html><html lang='tr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>Villa</title></head>"
        "<body><h1>Villa</h1><script src='a.js'></script></body></html>")


class Pages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "site"
        self.dir.mkdir()

    def test_only_what_a_page_needs_is_served_and_only_to_this_computer(self):
        for name in ("index.html", ".env", "gizli.py", "credentials.json"):
            (self.dir / name).write_text("x", encoding="utf-8")
        (self.dir.parent / "disari.html").write_text("x", encoding="utf-8")
        s = studio.shelf(self.dir)

        def status(path, host=None):
            req = urllib.request.Request(s.url("") + path, headers={"Host": host} if host else {})
            try:
                return urllib.request.urlopen(req, timeout=5).status
            except urllib.error.HTTPError as exc:
                return exc.code
        self.assertEqual(status("index.html"), 200)
        self.assertEqual(status(""), 200)
        for path in (".env", "gizli.py", "credentials.json", "%2e%2e/disari.html", "yok.html"):
            self.assertEqual(status(path), 404, path)
        self.assertEqual(status("index.html", "kotu.example:80"), 404)

    def test_which_page_belongs_to_a_change(self):
        (self.dir / "css").mkdir()
        (self.dir / "css" / "s.css").write_text("a{}", encoding="utf-8")
        self.assertEqual(studio.main_page(self.dir, ["css/s.css"]), "")
        (self.dir / "index.html").write_text(GOOD, encoding="utf-8")
        self.assertEqual(studio.main_page(self.dir, ["css/s.css"]), "index.html")
        (self.dir / "index.html").write_text(GOOD.replace("a.js", "/src/main.tsx"), encoding="utf-8")
        self.assertEqual(studio.main_page(self.dir, ["index.html"]), "")          # must be built first
        self.assertEqual(studio.main_page(self.dir, ["a.py"]), "")

    def test_downloads_write_over_nothing_and_leave_keys_out(self):
        to = self.dir.parent / "inen"
        (self.dir / "a.txt").write_text("1", encoding="utf-8")
        (self.dir / ".env").write_text("KEY=1", encoding="utf-8")
        (self.dir / "node_modules").mkdir()
        (self.dir / "node_modules" / "b.js").write_text("1", encoding="utf-8")
        self.assertEqual([studio.take_away(self.dir / "a.txt", to).name for _ in range(2)], ["a.txt", "a (2).txt"])
        with zipfile.ZipFile(studio.take_away(self.dir, to)) as z:
            self.assertEqual(z.namelist(), ["site/a.txt"])
        (self.dir / "a.txt").unlink()
        with self.assertRaises(OSError):
            studio.take_away(self.dir, to)
        self.assertEqual(len(list(to.iterdir())), 3)                              # no half file stays behind

    def test_a_program_stays_up_and_is_stopped(self):
        (self.dir / "sunucu.py").write_text("import time\nprint('ready http://localhost:5123/', flush=True)\ntime.sleep(60)\n", encoding="utf-8")
        app = studio.App(self.dir, [sys.executable, "sunucu.py"], dict(os.environ))
        self.addCleanup(app.stop)
        self.assertEqual(app.wait(20, lambda: None), "http://localhost:5123/")
        self.assertTrue(app.running())
        app.stop()
        self.assertFalse(app.running())


class Shown(Desk):
    def setUp(self):
        super().setUp()
        (self.dir / "a.js").write_text("")                   # the page asks for it

    def fake(self, *problems):
        """look() without a browser: one list of problems for each time."""
        from PIL import Image
        left = list(problems)

        def look(_url, room):
            room.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (128, 80), "navy").save(room / "masaüstü.png")
            return [("masaüstü", room / "masaüstü.png")], left.pop(0) if left else []
        p = patch.object(studio, "look", look)
        p.start()
        self.addCleanup(p.stop)

    def test_a_page_is_shown_even_when_the_model_forgets(self):
        self.fake()
        s = self.session(("", [call("write_file", path="index.html", content=GOOD)], None), ("Hazır.", [], None))
        self.talk(s, "site yap")
        card = self.last(s, "design")
        self.assertEqual((card["path"], card.get("past")), ("index.html", None))
        self.assertTrue(s.picture_path(card["shot"]).is_file())
        self.assertEqual(s.items[-1]["kind"], "end")
        from actions import dev_agent
        self.assertIn("beğendin mi", dev_agent._outcome(s, 0)[1])                 # asked by voice, FRIDAY says it too

    def test_a_broken_page_goes_back_to_the_model_first(self):
        self.fake(["JavaScript hatası: x"], [])
        s = self.session(("", [call("write_file", path="index.html", content=GOOD)], None), ("Hazır.", [], None),
                         ("", [call("edit_file", path="index.html", old="Villa</h1>", new="Ev</h1>")], None), ("Düzeldi.", [], None))
        self.talk(s, "site yap")
        self.assertIn("JavaScript hatası: x", self.brain.seen[2][-1]["text"])
        self.assertEqual(self.last(s, "design")["problems"], [])
        self.assertEqual(sum(i["kind"] == "design" for i in s.items), 1)

    def test_showing_ends_the_turn_and_the_answer_goes_on(self):
        self.fake()
        s = self.session(("", [call("write_file", path="index.html", content=GOOD), call("show_design", path="index.html", note="Ana sayfa"),
                               call("write_file", path="erken.txt", content="x")], None),
                         ("", [call("write_file", path="iletisim.txt", content="x")], None), ("Bitti.", [], None))
        self.talk(s, "site yap")
        self.assertEqual(len(self.brain.seen), 1)
        self.assertFalse((self.dir / "erken.txt").exists())                       # nothing goes on before the answer
        self.assertEqual(self.last(s, "design")["note"], "Ana sayfa")
        self.talk(s, studio.LIKED)
        self.assertTrue(self.last(s, "design")["past"] and (self.dir / "iletisim.txt").exists())
        calls = [c["id"] for h in s.history for c in h.get("calls") or []]
        self.assertEqual(calls, [h["id"] for h in s.history if h["role"] == "tool"])

    def test_a_seeing_model_gets_its_own_page_and_older_pictures_go(self):
        self.fake()
        s = self.session(("", [call("write_file", path="index.html", content=GOOD), call("look_at_page", path="index.html")], None),
                         ("", [call("edit_file", path="index.html", old="Villa</h1>", new="Ev</h1>"), call("look_at_page", path="index.html")], None),
                         ("Hazır.", [], None))
        self.brain.name = "Gemini (deneme)"
        self.talk(s, "site yap")
        marks = [len(wire.PICTURE.findall(h["text"])) for h in s.history if h["role"] == "user"]
        self.assertEqual(marks, [0, 0, 1])
        self.assertEqual(self.brain.seen[1][-1]["role"], "user")                  # after the results of the step, not between them
        self.assertEqual(self.last(s, "design")["path"], "index.html")

    def test_no_browser_is_said_and_the_page_is_still_shown(self):
        with patch.object(studio, "look", side_effect=studio.NoBrowser("yok")):
            s = self.session(("", [call("write_file", path="index.html", content=GOOD)], None), ("Hazır.", [], None))
            self.talk(s, "site yap")
        self.assertEqual(self.last(s, "design")["unseen"], "yok")

    def test_a_question_with_choices(self):
        s = self.session(("", [call("ask_user", question="Renk?", options=["Mavi", "Yeşil"])], None), ("Peki.", [], None), mode=engine.PLAN)
        self.talk(s, "yap")
        self.assertEqual(self.last(s, "choice")["options"], ["Mavi", "Yeşil"])
        self.talk(s, "Mavi")
        self.assertTrue(self.last(s, "choice")["past"])

    def test_files_are_handed_over_only_when_they_are_there(self):
        s = self.session(("", [call("deliver", paths=["yok.pdf"]), call("write_file", path="r.csv", content="a,b\n"), call("deliver", paths=["r.csv"], note="Tablo")], None),
                         ("Buyur.", [], None))
        self.talk(s, "tablo ver")
        self.assertEqual([i["given"][0]["path"] for i in s.items if i["kind"] == "files"], ["r.csv"])
        self.assertIn("yok", self.brain.seen[1][3 - 1]["result"])

    def test_deleting_is_asked_and_can_be_taken_back(self):
        (self.dir / "a.txt").write_text("değerli", encoding="utf-8")
        (self.dir / "b.txt").write_text("b", encoding="utf-8")
        s = self.session(("", [call("delete_file", path="a.txt"), call("move_file", path="b.txt", to="alt/c.txt")], None), ("Oldu.", [], None), mode=engine.EDITS, choose="yes")
        self.talk(s, "sil")
        self.assertFalse((self.dir / "a.txt").exists() or (self.dir / "b.txt").exists())
        self.assertEqual(sum(k == "item" and d.get("status") == "ask" for k, d in self.events), 1)
        s.undo(self.last(s, "end")["id"])
        self.assertEqual(((self.dir / "a.txt").read_text(encoding="utf-8"), (self.dir / "b.txt").exists(), (self.dir / "alt" / "c.txt").exists()), ("değerli", True, False))
        s = self.session(("", [call("delete_file", path="a.txt")], None), ("Peki.", [], None), mode=engine.EDITS, choose="no")
        self.talk(s, "sil")
        self.assertTrue((self.dir / "a.txt").exists())

    def test_keys_and_the_outside_stay_closed_to_the_new_tools(self):
        (self.dir / ".env").write_text("K=1", encoding="utf-8")
        s = self.session(("", [call("deliver", paths=[".env"]), call("delete_file", path=".env"), call("move_file", path=".env", to="a.txt"), call("show_design", path="../x.html"),
                               call("export_page", path="index.html", out="../x.pdf"), call("start_app", command="git push")], None), ("Tamam.", [], None))
        self.talk(s, "dene")
        self.assertTrue(all(i["status"] == "fail" for i in s.items if i["kind"] == "tool"))
        self.assertTrue((self.dir / ".env").exists())

    def test_starting_a_program_is_asked(self):
        (self.dir / "s.py").write_text("import time\nprint('http://127.0.0.1:5124', flush=True)\ntime.sleep(60)\n", encoding="utf-8")
        self.addCleanup(studio.stop_apps)
        s = self.session(("", [call("start_app", command="python s.py")], None), ("Açıldı.", [], None), mode=engine.EDITS, choose="yes")
        self.talk(s, "aç")
        self.assertEqual(studio.app_of(self.dir).url, "http://localhost:5124/")
        self.assertEqual(sum(k == "item" and d.get("status") == "ask" for k, d in self.events), 1)
        s.delete()
        self.assertIsNone(studio.app_of(self.dir))

    def test_the_screen_shows_asks_and_downloads(self):
        from PyQt6.QtWidgets import QApplication, QPushButton

        from code_chat import preview
        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication(["deneme"])
        self.fake()
        s = self.session(("", [call("write_file", path="index.html", content=GOOD)], None), ("Hazır.", [], None), ("Devam.", [], None))
        with patch.object(preview, "_web", lambda _p, _broke=None: None):
            view = CodeChatView(store=self.store, brains=lambda: [self.brain])
            hub.adopt(s)
            view._show(s)
            view.resize(1300, 800)
            view.show()

            def until(ready):
                end = time.monotonic() + 15
                while time.monotonic() < end and not ready():
                    app.processEvents()
                    time.sleep(0.01)
                return ready()
            s.send("site yap")
            self.assertTrue(until(lambda: not s.busy and view.preview.ask.isVisible()))           # the page opens as soon as it is written, the question comes at the end
            self.assertEqual(view.preview.item["path"], "index.html")
            self.assertTrue(view.preview.ask.isVisible())
            to = self.dir.parent / "inen"
            with patch.object(studio, "downloads", lambda: to):
                view.preview.down_btn.click()
                self.assertTrue(until(lambda: "İndirildi" in view.note.text()))
            self.assertTrue((to / "index.html").is_file())
            next(b for b in view.preview.ask.findChildren(QPushButton) if b.text().startswith("Beğendim")).click()
            self.assertTrue(until(lambda: len(self.brain.seen) == 3 and not s.busy))
            self.assertEqual(self.brain.seen[2][-1]["text"], studio.LIKED)
            self.assertTrue(until(lambda: not view.preview.ask.isVisible()))
            view.shutdown()
            view.close()
            hub.forget(s.id)


@unittest.skipUnless(HAVE_BROWSER, "no browser here")
class Browser(Desk):
    def test_faults_are_found_and_a_whole_page_is_not_blamed(self):
        (self.dir / "a.js").write_text("yokBoyle()", encoding="utf-8")
        (self.dir / "index.html").write_text(GOOD.replace("<h1>", "<div class='genis' style='width:700px'>x</div><img src='yok.png'><h1>"), encoding="utf-8")
        shots, bad = studio.look(studio.shelf(self.dir).url("index.html"), self.dir.parent / "g")
        said = "\n".join(bad)
        for word in ("yokBoyle", "telefon: sayfa", ".genis", "yok.png"):
            self.assertIn(word, said)
        self.assertEqual([w for w, _p in shots], ["masaüstü", "telefon"])
        (self.dir / "a.js").write_text("1", encoding="utf-8")
        (self.dir / "index.html").write_text(GOOD, encoding="utf-8")
        self.assertEqual(studio.look(studio.shelf(self.dir).url("index.html"), self.dir.parent / "g")[1], [])

    def test_a_script_that_ran_in_the_page_counts_as_tried_and_a_pdf_is_made(self):
        s = self.session(("", [call("write_file", path="a.js", content="document.title = 'x'\n"), call("write_file", path="index.html", content=GOOD),
                               call("look_at_page", path="index.html"), call("export_page", path="index.html", out="cikti/s.pdf")], None), ("Hazır.", [], None))
        self.talk(s, "yap")
        self.assertFalse(self.last(s, "end")["unproven"])
        self.assertTrue((self.dir / "cikti" / "s.pdf").read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
