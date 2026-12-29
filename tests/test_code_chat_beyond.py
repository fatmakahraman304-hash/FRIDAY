"""Kod Ajanı works beside the project (rivals.py), looks at each file as it is written (tidy.py), reads notes in the code (marks.py), puts a page
on the internet (publish.py), and helps to say what is wanted (engine.improved, dictation.py)."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import commands, dictation, engine, extras, github, hub, marks, publish, studio, tidy
from code_chat.project import Project
from tests.test_code_chat import Brain, Desk, call

NODE = shutil.which("node")
SAID = "Sayfa hazır; adı üstte büyük yazıyor, altında kısa bir tanıtım var."


def maker(name, *turns):
    return Brain(turns, name)


class Written(unittest.TestCase):
    def setUp(self):
        import tempfile
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def put(self, name, text):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return tidy.problems(self.dir, name)

    def test_faults_with_their_lines(self):
        self.assertIn("a.py:2", self.put("a.py", "x = 1\ndef f(:\n")[0])
        self.assertEqual(self.put("b.py", "def f():\n    return 1\n"), [])
        self.assertTrue(self.put("c.json", "{\"a\": }"))
        self.assertTrue(self.put("d.toml", "a = "))
        self.assertEqual(self.put("e.md", "# x"), [])
        self.assertEqual(self.put("yok/f.xyz", "((("), [])

    @unittest.skipUnless(tidy._ruff(), "ruff yok")
    def test_a_name_that_does_not_exist(self):
        self.assertIn("toplam", self.put("a.py", "def f():\n    return toplam\n")[0])
        self.assertEqual(self.put("b.py", "import os\nx=1;y=2\n"), [])           # taste is not a fault

    @unittest.skipUnless(NODE, "node yok")
    def test_scripts_alone_and_inside_a_page(self):
        self.assertIn("a.js:2", self.put("a.js", "let a = 1;\nlet b = ;\n")[0])
        self.assertEqual(self.put("b.js", "import x from './x.js';\nexport const y = x;\n"), [])
        page = "<html>\n<body>\n<script src='x.js'></script>\n<script>\nlet a = 1;\nlet b = ;\n</script>\n<script type='application/ld+json'>{bozuk</script></body></html>"
        got = self.put("c.html", page)
        self.assertEqual(len(got), 1)
        self.assertIn("c.html:6", got[0])
        self.assertEqual(self.put("d.html", "<script>const m = `</b>`; let k = '<b>' + 1;</script>"), [])

    def test_the_form_is_the_projects_and_only_where_it_has_one(self):
        self.put("a.py", "x=1\n")
        self.assertFalse(tidy.shape(self.dir, "a.py", True))
        (self.dir / "package.json").write_text('{"devDependencies": {"prettier": "3"}}')
        exe = self.dir / "node_modules" / ".bin" / ("prettier.cmd" if os.name == "nt" else "prettier")
        exe.parent.mkdir(parents=True)
        exe.write_text("x")
        self.assertTrue(tidy.former(self.dir, "a.css", True))
        self.assertEqual(tidy.former(self.dir, "a.css", False), [])               # a stranger's program is not started for this
        if tidy._ruff():
            (self.dir / "ruff.toml").write_text("line-length = 100\n")
            self.assertTrue(tidy.shape(self.dir, "a.py", False))
            self.assertEqual((self.dir / "a.py").read_text(), "x = 1\n")
            self.put("b.py", "def f(:\n")
            self.assertFalse(tidy.shape(self.dir, "b.py", False))
            self.assertEqual((self.dir / "b.py").read_text(), "def f(:\n")


class Told(Desk):
    def test_the_model_hears_of_a_fault_at_once(self):
        s = self.session(("", [call("write_file", path="a.py", content="def f(:\n")], None), ("", [call("write_file", path="a.py", content="def f():\n    pass\n")], None), ("Tamam.", [], None), ("Tamam.", [], None))
        self.talk(s, "yaz")
        self.assertIn("[Anında denetim]", self.brain.seen[1][-1]["result"])
        self.assertNotIn("[Anında denetim]", self.brain.seen[2][-1]["result"])
        s.settings.set(instant_check=False)
        self.assertEqual(s._look_over(SimpleNamespace(_path=lambda p: self.dir / p, changed={"a.py"}), "a.py"), "")

    def test_rules_written_for_other_agents_are_read(self):
        (self.dir / ".cursor" / "rules").mkdir(parents=True)
        (self.dir / ".cursor" / "rules" / "a.mdc").write_text("Hep tek tırnak kullan", encoding="utf-8")
        (self.dir / "GEMINI.md").write_text("Metre kullan")
        said = Project(self.dir, self.store.parent).notes()
        self.assertIn("tek tırnak", said)
        self.assertIn("Metre", said)


class Race(Desk):
    def race(self, *brains, **kw):
        s = self.session(mode=engine.EDITS, brains=list(brains), **kw)
        with patch.object(studio, "look", side_effect=studio.NoBrowser("yok")):
            self.talk_typed(s, "/race tanıtım sayfası")
        return s

    def talk_typed(self, s, text):
        self.idle.clear()
        self.assertTrue(s.send(text, typed=True))
        self.assertTrue(self.idle.wait(30), s.items[-3:])

    def test_nothing_is_in_the_project_until_one_is_taken(self):
        (self.dir / "a.txt").write_text("eski")
        (self.dir / ".env").write_text("K=gizli")
        one = maker("bir", ("", [call("write_file", path="index.html", content="<html><body><h1>Bir</h1></body></html>")], None), (SAID, [], None), ("Denedim, açılıyor.", [], None))
        two = maker("iki", ("", [call("write_file", path="index.html", content="<html><body><h1>İki</h1></body></html>"), call("edit_file", path="a.txt", old="eski", new="yeni")], None), (SAID, [], None), ("Denedim.", [], None))
        s = self.race(one, two)
        item = self.last(s, "race")
        self.assertTrue(item["done"])
        self.assertFalse((self.dir / "index.html").exists())
        self.assertEqual((self.dir / "a.txt").read_text(), "eski")
        self.assertEqual({r["brain"] for r in item["rows"]}, {"bir", "iki"})
        n = next(n for n, r in enumerate(item["rows"]) if r["brain"] == "iki")
        self.assertFalse((s.race_folder(item["id"], n) / ".env").exists())
        self.assertEqual(item["rows"][n]["files"], ["a.txt", "index.html"])
        one.turns = two.turns = [("Denedim, açılıyor.", [], None)] * 4
        self.talk_typed(s, f"/race-al {item['id']}:{n}")
        self.assertIn("İki", (self.dir / "index.html").read_text(encoding="utf-8"))
        self.assertEqual((self.dir / "a.txt").read_text(), "yeni")
        self.assertEqual(self.last(s, "race")["picked"], n)
        end = next(i for i in s.items if i["kind"] == "end" and i["files"])
        s.undo(end["id"])                                                        # taken back like any other work
        self.assertEqual((self.dir / "a.txt").read_text(), "eski")
        self.assertFalse((self.dir / "index.html").exists())
        self.talk_typed(s, f"/race-al {item['id']}:{n}")
        self.assertIn("artık alınamaz", self.last(s, "error")["text"])

    def test_a_file_changed_meanwhile_stays(self):
        (self.dir / "a.txt").write_text("eski")
        edit = ("", [call("edit_file", path="a.txt", old="eski", new="yeni")], None)
        one, two = maker("bir", edit, (SAID, [], None)), maker("iki", edit, (SAID, [], None))
        s = self.race(one, two)
        (self.dir / "a.txt").write_text("benim")
        one.turns = two.turns = [("Tamam.", [], None)] * 4
        self.talk_typed(s, f"/race-al {self.last(s, 'race')['id']}:0")
        self.assertEqual((self.dir / "a.txt").read_text(), "benim")
        self.assertTrue(any("Alınmayanlar" in i.get("text", "") for i in s.items))

    def test_one_that_fails_and_what_the_evidence_says(self):
        bad = maker("kötü", ("", [call("write_file", path="a.py", content="def f(:\n")], None), (SAID, [], None))
        good = maker("iyi", ("", [call("write_file", path="a.py", content="def f():\n    return 1\n")], None), (SAID, [], None))
        s = self.race(bad, good)
        item = self.last(s, "race")
        self.assertEqual(item["rows"][item["best"]]["brain"], "iyi")
        idle = [maker(n, *[("Ne istediğini anlamadım.", [], None)] * 3) for n in ("x", "y")]
        item = self.last(self.race(*idle), "race")
        self.assertTrue(all(r["failed"] for r in item["rows"]))
        self.assertIsNone(item["best"])

    def test_only_the_owners_fingers_start_it(self):
        s = self.session(("Bu bir istek.", [], None))
        self.talk(s, "/race site yap")                                           # not typed: words from a file or another program
        self.assertFalse([i for i in s.items if i["kind"] == "race"])


class Apart(Desk):
    def test_a_copy_and_its_way_home(self):
        (self.dir / "a.txt").write_text("eski")
        (self.dir / "b.txt").write_text("b")
        (self.dir / ".env").write_text("K=1")
        s = self.session()
        twin = s.copy_off()
        self.assertNotEqual(twin.folder, s.folder)
        self.assertFalse((twin.folder / ".env").exists())
        self.assertEqual(twin.copy_of()["from"], str(self.dir.resolve()))
        self.assertIsNone(s.copy_of())
        self.assertFalse(twin.bring_home(s))
        (twin.folder / "a.txt").write_text("yeni")
        (twin.folder / "b.txt").write_text("kopyada")
        (twin.folder / "c.txt").write_text("c")
        (self.dir / "b.txt").write_text("burada")
        self.idle.clear()
        self.assertTrue(twin.bring_home(s))
        self.assertTrue(self.idle.wait(20))
        self.assertEqual([(self.dir / n).read_text() for n in ("a.txt", "b.txt", "c.txt")], ["yeni", "burada", "c"])
        self.assertEqual(set(twin.copy_changes()), {"b.txt"})
        s.undo(self.last(s, "end")["id"])
        self.assertEqual((self.dir / "a.txt").read_text(), "eski")

    def test_only_a_real_copy_of_this_project_is_taken(self):
        other = Path(self.tmp.name) / "baska" / "x"
        other.mkdir(parents=True)
        s = self.session()
        self.idle.clear()
        s.send(f"/kopyadan-al {other}", typed=True)
        self.assertTrue(self.idle.wait(20))
        self.assertIn("kopya değil", self.last(s, "error")["text"])


class Notes(Desk):
    def test_what_is_a_note(self):
        text = "# AI! boş listede de çalışsın\nx = 1  # neden iki kez AI?\n// ai! düzelt\n-- hız AI!\n<!-- AI! başlık büyük -->\nprint('AI!')\n# HAI! değil\n# AI burada\n"
        self.assertEqual([(n, k) for n, k, _t in marks.read(text)], [(1, "!"), (2, "?"), (3, "!"), (4, "!"), (5, "!")])
        self.assertEqual(marks.read(text)[0][2], "boş listede de çalışsın")
        self.assertEqual(marks.read(text)[1][2], "neden iki kez")

    def test_only_new_ones_count(self):
        (self.dir / "a.py").write_text("# AI! eski\n", encoding="utf-8")
        w = marks.Watch(self.dir)
        self.assertEqual(w.fresh(), [])
        (self.dir / "a.py").write_text("# AI! eski\n# bu ne AI?\n", encoding="utf-8")
        new = w.fresh()
        self.assertEqual([r["text"] for r in new], ["bu ne"])
        self.assertIn("a.py:2 bu ne", marks.wish(new))
        self.assertIn("kod değiştirme", marks.wish(new))
        self.assertEqual(w.fresh(), [])


class Published(Desk):
    """Real git against a repository on this computer; only GitHub's own program is made up."""

    def setUp(self):
        super().setUp()
        if not shutil.which("git"):
            self.skipTest("git yok")
        self.far = Path(self.tmp.name) / "uzak.git"
        subprocess.run(["git", "init", "--quiet", "--bare", str(self.far)], check=True)
        self.repo, self.asked = None, []
        env = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": f"url.{self.far.as_posix()}.insteadOf", "GIT_CONFIG_VALUE_0": "https://github.com/deniz/kafe.git", "GIT_CONFIG_KEY_1": "protocol.file.allow", "GIT_CONFIG_VALUE_1": "always"}

        def gh(*args, **_kw):
            self.asked.append(args)
            if args[:2] == ("repo", "view"):
                if self.repo is None:
                    raise github.GitHubError("Could not resolve to a Repository")
                return json.dumps(self.repo)
            if args[:2] == ("repo", "create"):
                self.repo = {"description": args[args.index("--description") + 1], "isPrivate": False}
            return json.dumps({"html_url": "https://deniz.github.io/kafe/"}) if args[:2] == ("api", "repos/deniz/kafe/pages") else ""
        for p in (patch.dict(os.environ, env), patch.object(github, "_gh", gh), patch.object(github, "state", lambda: {"user": "deniz"}), patch.object(publish, "answers", lambda *_a: True)):
            p.start()
            self.addCleanup(p.stop)

    def there(self):
        return subprocess.run(["git", "--git-dir", str(self.far), "ls-tree", "-r", "--name-only", "gh-pages"], capture_output=True, text=True, encoding="utf-8").stdout.split()

    def test_only_the_page_goes_and_the_second_time_replaces_it(self):
        site = self.dir / "site"
        (site / "resim").mkdir(parents=True)
        for name, text in (("index.html", "<h1>Kafe</h1><script>fetch('menu.json')</script>"), ("stil.css", "a{}"), ("resim/a.svg", "<svg/>"), (".env", "K=1"), ("server.py", "x"), ("anahtar.pem", "x"), ("muhasebe.csv", "x"), ("menu.json", "{}")):
            (site / name).write_text(text)
        s = self.session(("", [call("publish_site", path="site", name="Kafe")], None), ("Yayında.", [], None), choose="yes")
        self.talk(s, "yayınla")
        self.assertIn("https://deniz.github.io/kafe/", self.brain.seen[1][-1]["result"])
        self.assertEqual(self.there(), [".nojekyll", "index.html", "menu.json", "resim/a.svg", "stil.css"])
        asked = [d for k, d in self.events if k == "item" and d.get("status") == "ask"]
        self.assertEqual((asked[0]["ask"], "herkese açık" in asked[0]["why"]), ("send", True))      # also with full power
        (site / "stil.css").unlink()
        publish.publish(publish.gathered(self.dir, "site"), "kafe")
        self.assertEqual(self.there(), [".nojekyll", "index.html", "menu.json", "resim/a.svg"])

    def test_another_repository_is_never_touched_and_a_no_sends_nothing(self):
        (self.dir / "index.html").write_text("x")
        self.repo = {"description": "asıl projem", "isPrivate": False}
        with self.assertRaisesRegex(github.GitHubError, "dokunulmaz"):
            publish.publish(publish.gathered(self.dir, ""), "kafe")
        self.asked.clear()
        s = self.session(("", [call("publish_site", path="index.html", name="kafe")], None), ("Peki.", [], None), choose="no")
        self.talk(s, "yayınla")
        self.assertEqual((self.asked, self.there()), ([], []))

    def test_what_can_be_published(self):
        with self.assertRaisesRegex(ValueError, "index.html"):
            publish.gathered(self.dir, "")
        with self.assertRaises(ValueError):
            publish.gathered(self.dir, "../..")
        (self.dir / "oyun.html").write_text("<img src='a.png'>")
        (self.dir / "a.png").write_bytes(b"x")
        (self.dir / "b.png").write_bytes(b"x")
        self.assertEqual([rel for _f, rel in publish.gathered(self.dir, "oyun.html")], ["index.html", "a.png"])
        self.assertEqual(publish.slug("Çiçek Işığı  Kafe!"), "cicek-isigi-kafe")


class Saying(Desk):
    def test_a_wish_is_made_clear_and_a_dead_model_is_passed(self):
        dead = maker("ölü", engine.load_agent().BrainError("503"))
        live = maker("diri", ("Kafem için tek sayfa istiyorum.", [], None))
        self.assertEqual(engine.improved([dead, live], "kafe sitesi", self.dir), "Kafem için tek sayfa istiyorum.")
        self.assertIn("kafe sitesi", live.seen[0][0]["text"])
        with self.assertRaises(RuntimeError):
            engine.improved([maker("ölü", engine.load_agent().BrainError("503"))], "x")

    def test_a_recording(self):
        r = dictation.Recorder()
        r._hear(b"\x00\x10" * 16_000, 0, None, None)
        self.assertAlmostEqual(r.seconds(), 1.0)
        self.assertTrue(r.stop().startswith(b"RIFF"))
        r = dictation.Recorder()
        r._hear(b"\x01\x00" * 32_000, 0, None, None)
        self.assertEqual(r.stop(), b"")                                          # silence is not sent anywhere
        with patch("core.gemini.call", return_value=SimpleNamespace(text=" merhaba ")) as asked:
            self.assertEqual(dictation.written(b"RIFF"), "merhaba")
        self.assertEqual(asked.call_args[0][0][1]["mime_type"], "audio/wav")
        with patch("core.gemini.call", return_value=None), self.assertRaises(RuntimeError):
            dictation.written(b"RIFF")


class Window(Desk):
    def test_the_new_buttons_and_commands(self):
        from PyQt6.QtWidgets import QApplication, QInputDialog, QPushButton

        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication([])

        def until(ready, seconds=20):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not ready():
                app.processEvents()
                time.sleep(0.01)
            return ready()
        brains = [maker("bir", ("", [call("write_file", path="index.html", content="<h1>1</h1>")], None), (SAID, [], None)), maker("iki", ("", [call("write_file", path="index.html", content="<h1>2</h1>")], None), (SAID, [], None))]
        (self.dir / "a.txt").write_text("a\n")
        view = CodeChatView(store=self.store, brains=lambda: brains)
        try:
            view.resize(1200, 800)
            view.show()
            view.open_folder(self.dir)
            view.entry.setPlainText("kafe sitesi")
            with patch.object(engine, "improved", lambda *_a: "Kafem için tek sayfa."):
                view.spark.click()
                self.assertTrue(until(lambda: view.entry.toPlainText() == "Kafem için tek sayfa."))
            view.entry.undo()
            self.assertEqual(view.entry.toPlainText(), "kafe sitesi")

            class Mic:
                start = lambda _s: None                                         # noqa: E731
                seconds = lambda _s: 2.0                                        # noqa: E731
                stop = lambda _s: b"RIFF"                                       # noqa: E731
            with patch.object(dictation, "Recorder", Mic), patch.object(dictation, "written", lambda _r: "yapar mısın"):
                view.speak()
                self.assertIn("Dinliyorum", view.note.text())
                view.speak()
                self.assertTrue(until(lambda: view.entry.toPlainText().endswith("yapar mısın")))
            view.entry.clear()
            with patch.object(studio, "look", side_effect=studio.NoBrowser("yok")):
                view.command("/race sayfa")
                s = view.session
                self.assertTrue(until(lambda: not s.busy and any(i["kind"] == "race" and i["done"] for i in s.items)))
            app.processEvents()
            take = [b for b in view.column.findChildren(QPushButton) if b.text() == "Bunu al"]
            self.assertEqual(len(take), 2)
            for b in brains:
                b.turns = [("Denedim, sayfa açılıyor.", [], None)] * 4
            take[0].click()
            self.assertTrue(until(lambda: (self.dir / "index.html").is_file() and not s.busy))
            end = next(i for i in s.items if i["kind"] == "end" and i["files"])
            view.show_changes(end["id"])
            with patch.object(QInputDialog, "getMultiLineText", return_value=("başlık büyük olsun", True)):
                view._remark(end, "index.html", "@@ x")
            with patch.object(view, "say") as said:
                view._send_remarks(end)
            self.assertIn("başlık büyük olsun", said.call_args[0][0])
            for state, sent in (("green", 0), ("red", 1)):
                with patch.object(github, "checks", return_value=state), patch.object(view, "say_new") as asked:
                    view.command("/autofix-pr")
                    self.assertTrue(until(lambda: view._loop is None if state == "green" else asked.called))
                    self.assertEqual(asked.call_count, sent)
            view.command("/loop stop")
            view.command("/insights")
            self.assertTrue(any(r.item.get("title") == "Son 30 gün" for r in view.rows.values() if r.item["kind"] == "info"))
            view.command("/worktree")
            self.assertTrue(until(lambda: view.session is not s))
            self.assertIn("ayrı kopya", view.facts.text())
            view.command("/watch")
            self.assertTrue(until(lambda: view._watch and view._watch["watch"] is not None and not view._watch["busy"]))
            brains[0].turns, brains[1].turns = [("Yaptım.", [], None)] * 3, [("Yaptım.", [], None)] * 3
            (view.session.folder / "b.py").write_text("# AI! topla\n")
            view._watch_round()
            self.assertTrue(until(lambda: any("b.py:1 topla" in i.get("text", "") for i in view.session.items)))
            self.assertTrue(until(lambda: not view.session.busy))
        finally:
            view.shutdown()
            for x in list(hub._live.values()):
                hub.forget(x.id)

    def test_every_new_skill_and_command_is_listed(self):
        for name in ("spec", "veri", "guncelle", "hizlandir", "erisim", "pr-incele"):
            self.assertIn(name, extras.BUILT_IN)
        have = [n for n, _a in commands.listed("", [])]
        for name in ("/race", "/worktree", "/improve", "/fork", "/watch", "/autofix-pr", "/insights"):
            self.assertIn(name, have)
        self.assertEqual(commands.rewritten("/dataviz a.csv", {"veri"}), "/veri a.csv")
        self.assertIsInstance(threading.current_thread().name, str)

    def test_the_pull_request_states(self):
        for rows, want in (([], "none"), ([{"bucket": "pass"}], "green"), ([{"bucket": "pass"}, {"bucket": "pending"}], "running"), ([{"bucket": "fail"}, {"bucket": "pending"}], "red")):
            with patch.object(github, "_gh", return_value=json.dumps(rows)):
                self.assertEqual(github.checks(self.dir), want)


if __name__ == "__main__":
    sys.exit(unittest.main())
