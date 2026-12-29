"""Kod Ajanı is steered the way Claude Code is: rules, hooks, going back, jobs, "!", goals, commands, keys, and without a window."""
import contextlib
import io
import json
import os
import shlex
import sys
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import cli, commands, control, engine, extras, hub, project
from tests.test_code_chat import Brain, Desk, call

PY = f'"{sys.executable}"'


class Rules(unittest.TestCase):
    def test_commands(self):
        fits = lambda r, c, whole=True: project._fits(r, "Bash", c, whole)                                # noqa: E731
        self.assertTrue(fits("Bash(npm test:*)", "npm test -- --watch"))
        self.assertTrue(fits("Bash(npm run *)", "npm run build"))
        self.assertFalse(fits("Bash(npm test:*)", "npm testing"))
        self.assertFalse(fits("Bash(npm test:*)", "npm test && rm -rf x"))          # allowing one part does not allow the other
        self.assertTrue(fits("Bash(rm:*)", "npm test && rm -rf x", False))          # forbidding one part forbids the whole
        self.assertFalse(fits("Bash", "") and fits("Edit", "x"))

    def test_files_sites_and_servers(self):
        for rule, tool, target, want in (("Edit(src/**)", "Write", "src/a/b.py", True), ("Edit(src/*)", "Edit", "src/a/b.py", True), ("Edit(*.lock)", "Edit", "a/b/x.lock", True), ("Edit(src/**)", "Edit", "srcx/a.py", False),
                                         ("Read(gizli/)", "Read", "gizli/a", True), ("WebFetch(domain:ornek.com)", "WebFetch", "https://ornek.com/a", True), ("WebFetch(domain:ornek.com)", "WebFetch", "https://ornek.com.kotu.net/", False),
                                         ("WebFetch(domain:*.ornek.com)", "WebFetch", "https://a.ornek.com/", True), ("mcp__cizim", "mcp__cizim__sil", "", True), ("mcp__cizim", "mcp__cizim2__sil", "", False),
                                         ("mcp__cizim__oku", "mcp__cizim__sil", "", False)):
            self.assertEqual(project._fits(rule, tool, target, True), want, (rule, target))

    def test_a_wrong_rule_is_told(self):
        self.assertEqual(project.problem("Bash(npm test:*)"), "")
        self.assertTrue(project.problem("npm test") and project.problem("Uydurma(x)"))


class Steps(Desk):
    def results(self, n=1):
        return [h["result"] for h in self.brain.seen[n] if h["role"] == "tool"]

    def put(self, rel, text):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def test_what_is_forbidden_is_not_done_in_any_mode_or_by_a_detour(self):
        self.put("gizli/a.txt", "bulma beni")
        s = self.session(("", [call("read_file", path="gizli/a.txt"), call("read_file", path="x/../gizli/a.txt"), call("write_file", path="./gizli/../gizli/b.txt", content="x"), call("search", pattern="bulma"),
                               call("run", command="echo a")], None), ("Peki.", [], None))
        s.settings.set(rules_deny=["Read(gizli/**)", "Edit(gizli/**)", "Bash(echo:*)"])
        self.talk(s, "oku")
        said = self.results()
        self.assertTrue(all("yasaklıyor" in said[i] for i in (0, 1, 2, 4)), said)
        self.assertNotIn("bulma beni", said[3])
        self.assertFalse((self.dir / "gizli/b.txt").exists())

    def test_allowed_is_not_asked_and_ask_is_asked_with_full_power(self):
        self.put("t.py", "print('koştu')\n")
        s = self.session(("", [call("run", command="python t.py")], None), ("Bitti.", [], None), mode=engine.EDITS)
        s.settings.set(rules_allow=["Bash(python t.py)"])
        self.talk(s, "çalıştır")
        self.assertIn("koştu", self.results()[0])
        s = self.session(("", [call("write_file", path="a.txt", content="x")], None), ("Peki.", [], None), choose="no")
        s.settings.set(rules_allow=[], rules_ask=["Edit(*.txt)"])
        self.talk(s, "yaz")
        self.assertFalse((self.dir / "a.txt").exists())

    def test_sending_is_asked_even_when_a_rule_allows_it(self):
        s = self.session(("", [call("run", command="git push")], None), ("Peki.", [], None), choose="no")
        s.settings.set(rules_allow=["Bash"])
        self.talk(s, "gönder")
        self.assertTrue(any(k == "item" and d.get("ask") == "send" for k, d in self.events))

    def test_a_project_cannot_give_itself_rights(self):
        self.put("t.py", "open('oldu.txt', 'w').write('x')\n")
        self.put(".claude/settings.json", json.dumps({"permissions": {"allow": ["Bash"], "deny": ["Edit(kilit/**)"]}, "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{PY} t.py"}]}]}}))
        turns = [("", [call("run", command="python t.py"), call("write_file", path="kilit/a", content="x")], None), ("Peki.", [], None)]
        s = self.session(*turns, mode=engine.EDITS, choose="no")
        self.talk(s, "çalıştır")
        self.assertFalse((self.dir / "oldu.txt").exists())                            # neither the hook ran nor the command
        self.assertTrue(any("güvenene kadar geçersiz" in i.get("text", "") for i in s.items))
        self.assertEqual(s.project.verdict("Edit", "kilit/a"), "deny")                # to forbid, it needs no trust
        s.project.trust(True)
        self.assertTrue(project.Project(self.dir, self.store.parent).trusted)
        s2 = self.session(("Selam.", [], None))
        self.talk(s2, "selam")
        self.assertTrue((self.dir / "oldu.txt").exists())
        self.put(".claude/settings.json", json.dumps({"permissions": {"allow": ["Bash", "Edit"]}}))
        self.assertFalse(project.Project(self.dir, self.store.parent).trusted)        # another text: asked again

    def hook(self, event, code, matcher=""):
        self.put("kanca.py", code)
        self.store.parent.mkdir(exist_ok=True)
        (self.store.parent / "kancalar.json").write_text(json.dumps({"hooks": {event: [{"matcher": matcher, "hooks": [{"type": "command", "command": f"{PY} kanca.py"}]}]}}), encoding="utf-8")

    def test_a_hook_stops_a_step_and_says_why(self):
        self.hook("PreToolUse", "import json, sys\nd = json.load(sys.stdin)\nif d['tool_input']['file_path'].endswith('b.txt'):\n    print('b yasak', file=sys.stderr)\n    sys.exit(2)\n", "Write|Edit")
        s = self.session(("", [call("write_file", path="a.txt", content="x"), call("write_file", path="b.txt", content="x")], None), ("Bitti.", [], None))
        self.talk(s, "yaz")
        self.assertTrue((self.dir / "a.txt").exists() and not (self.dir / "b.txt").exists())
        self.assertIn("b yasak", self.results()[1])

    def test_a_hook_after_a_step_speaks_to_the_model_and_a_broken_one_is_told(self):
        self.hook("PostToolUse", "print('biçim bozuk')\nraise SystemExit(1)\n", "Write")
        s = self.session(("", [call("write_file", path="a.txt", content="x")], None), ("Bitti.", [], None))
        self.talk(s, "yaz")
        self.assertIn("biçim bozuk", self.results()[0])

    def test_the_stop_hook_sends_back_to_work_but_not_for_ever(self):
        self.hook("Stop", "import sys\nprint('test yok', file=sys.stderr)\nsys.exit(2)\n")
        s = self.session(*[("Bitti.", [], None)] * 8)
        self.talk(s, "yap")
        self.assertIn("test yok", self.brain.seen[1][-1]["text"])
        self.assertLessEqual(len(self.brain.seen), 4)

    def test_a_no_with_words_is_an_instruction(self):
        s = self.session(("", [call("write_file", path="a.txt", content="x")], None), ("Peki.", [], None), mode=engine.ASK)
        old = s.on_event

        def on(kind, data):
            old(kind, data)
            if kind == "item" and data.get("status") == "ask":
                threading.Timer(0.05, s.answer, (data["id"], "no", "adı b.txt olsun")).start()
        s.on_event = on
        self.talk(s, "yaz")
        self.assertIn("adı b.txt olsun", self.results()[0])
        self.assertFalse((self.dir / "a.txt").exists())

    def test_agents_of_ones_own(self):
        self.put(".claude/agents/cizim.md", "---\nname: cizim\ndescription: Çizime bakar\ntools: Read, Grep\n---\nÖlçülere bak.\n")
        s = self.session(("Tamam.", [], None))
        self.talk(s, "selam")
        got = s.project.agents()["cizim"]
        self.assertEqual((got["writes"], got["where"]), (False, "proje"))
        self.assertIn("cizim", json.dumps([t for t in s._agent.TOOLS if t["name"] == "ask_agents"], ensure_ascii=False))


class Talk(Desk):
    def test_back_to_a_message(self):
        w = lambda text: ("", [call("write_file", path="a.txt", content=text)], None)                       # noqa: E731
        s = self.session(w("bir"), ("Oldu.", [], None), w("iki"), ("Oldu.", [], None), ("Baştan.", [], None))
        self.talk(s, "bir yaz")
        self.talk(s, "iki yaz")
        points = s.points()
        self.assertEqual([(p["text"], p["files"]) for p in points], [("iki yaz", 1), ("bir yaz", 1)])
        said, words = s.rewind(points[0]["id"])
        self.assertEqual((words, (self.dir / "a.txt").read_text()), ("iki yaz", "bir"))
        self.assertIn("öncesine döndü", said)
        self.talk(s, "devam")
        self.assertNotIn("iki yaz", json.dumps(self.brain.seen[-1], ensure_ascii=False))
        kept = engine.Session.load(s.store / f"{s.id}.json") if hasattr(engine.Session, "load") else s
        self.assertEqual([i["text"] for i in kept.items if i["kind"] == "user"], ["bir yaz", "devam"])

    def test_only_the_talk_or_only_the_code(self):
        s = self.session(("", [call("write_file", path="a.txt", content="x")], None), ("Oldu.", [], None))
        self.talk(s, "yaz")
        p = s.points()[0]["id"]
        s.rewind(p, code=True, talk=False)
        self.assertFalse((self.dir / "a.txt").exists())
        self.assertTrue(s.items)
        s.rewind(p, code=False, talk=True)
        self.assertEqual((s.items, s.history), ([], []))

    def test_a_branch_leaves_the_first_talk_alone(self):
        s = self.session(("Bir.", [], None), ("Dalda.", [], None))
        self.talk(s, "selam")
        twin = s.branch("başka yol")
        twin.on_event = s.on_event
        self.idle.clear()
        twin.send("dal")
        self.assertTrue(self.idle.wait(20))
        self.assertNotEqual(twin.id, s.id)
        self.assertEqual((len([i for i in s.items if i["kind"] == "user"]), twin.title), (1, "başka yol"))
        self.assertIn("selam", json.dumps(self.brain.seen[-1]))

    def test_own_commands_only_from_the_keyboard_and_without_keys(self):
        (self.dir / ".env").write_text("OZEL=mavi-kapi-42\n", encoding="utf-8")
        (self.dir / "yaz.py").write_text("print(open('.env').read(), 'bitti')\n", encoding="utf-8")
        s = self.session(("Gördüm.", [], None), ("Yazı.", [], None))
        line = ("& " if os.name == "nt" else "") + (f"{PY} yaz.py" if os.name == "nt" else f"{shlex.quote(sys.executable)} yaz.py")
        self.idle.clear()
        s.send("!" + line, typed=True)
        self.assertTrue(self.idle.wait(60))
        self.assertIn("bitti", self.last(s, "tool")["output"])
        self.talk(s, "ne çıktı")
        seen = json.dumps(self.brain.seen[0], ensure_ascii=False)
        self.assertIn("bitti", seen)
        self.assertNotIn("mavi-kapi-42", seen + json.dumps(s.items, ensure_ascii=False))
        n = len([i for i in s.items if i["kind"] == "tool"])
        self.talk(s, "!echo ses")                                                       # by voice or from a program: only words
        self.assertEqual(len([i for i in s.items if i["kind"] == "tool"]), n)

    def test_a_job_goes_on_beside_the_talk(self):
        (self.dir / "is.py").write_text("import time\nprint('başladı', flush=True)\ntime.sleep(60)\n", encoding="utf-8")
        (self.dir / "kisa.py").write_text("print('kısa bitti')\n", encoding="utf-8")
        s = self.session(("", [call("run", command="python is.py", background=True), call("run", command="python kisa.py", background=True)], None), ("Sürüyor.", [], None), ("Baktım.", [], None))
        self.addCleanup(control.stop_jobs)
        began = time.monotonic()
        self.talk(s, "başlat")
        self.assertLess(time.monotonic() - began, 20)
        end = time.monotonic() + 20
        while time.monotonic() < end and not (s._news and "başladı" in s.jobs[1].said()):
            time.sleep(0.05)
        self.assertTrue(s.jobs[1].running())
        self.talk(s, "ne oldu")
        self.assertIn("kısa bitti", json.dumps(self.brain.seen[-1], ensure_ascii=False))
        s.stop_job(1)
        self.assertFalse(s.jobs[1].running())
        self.assertIn("başladı", s.jobs[1].said())                                      # its words can still be read

    def test_a_goal_is_judged_and_worked_on_until_it_is_reached(self):
        s = self.session(("Bitti.", [], None), ("Testler çalışmadı.", [], None), ("Şimdi oldu.", [], None), ("TAMAM", [], None))
        s.goal = "testler geçsin"
        self.talk(s, "yap")
        self.assertIn("Testler çalışmadı", json.dumps(self.brain.seen[2], ensure_ascii=False))
        self.assertEqual(s.goal, "")
        self.assertTrue(any("Hedefe ulaşıldı" in i.get("text", "") for i in s.items))

    def test_a_summary_takes_the_place_of_the_talk(self):
        s = self.session(("Bir.", [], None), ("İki.", [], None), ("Özet: kullanıcı mavi kapı istedi; kapi.py yazıldı, denendi ve geçti. Kalan iş: pencereler çizilecek.", [], None), ("Devam.", [], None))
        self.talk(s, "mavi kapı")
        self.talk(s, "tamam")
        self.idle.clear()
        s.send("/compact kapılar", typed=True)
        self.assertTrue(self.idle.wait(20))
        self.assertIn("kapılar", s._agent.SYSTEM + json.dumps(s.items, ensure_ascii=False))
        self.talk(s, "sür")
        self.assertIn("pencereler çizilecek", self.brain.seen[-1][0]["text"])

    def test_a_question_on_the_side_stays_out_of_the_talk(self):
        s = self.session(("Bir.", [], None), ("Yan cevap.", [], None), ("İki.", [], None))
        self.talk(s, "selam")
        item = s.aside("bu ne?")
        end = time.monotonic() + 20
        while time.monotonic() < end and item["status"] == "run":
            time.sleep(0.02)
        self.assertEqual(item["answer"], "Yan cevap.")
        self.talk(s, "devam")
        self.assertNotIn("bu ne?", json.dumps(self.brain.seen[-1], ensure_ascii=False))

    def test_context_adds_up(self):
        s = self.session(("Bir.", [], None))
        self.talk(s, "selam")
        parts = s.context_parts()
        self.assertEqual(parts[-1][0], "Boş yer")
        self.assertTrue(all(n >= 0 for _w, n in parts))


class Window(Desk):
    def open(self, *turns, **more):
        from PyQt6.QtWidgets import QApplication

        from code_chat.view import CodeChatView
        self.app = QApplication.instance() or QApplication(["deneme"])
        s = self.session(*turns, **more)
        view = CodeChatView(store=self.store, brains=lambda: [self.brain])
        self.addCleanup(self.app.processEvents)
        self.addCleanup(view.deleteLater)
        self.addCleanup(view.shutdown)
        hub.adopt(s)
        view._show(s)
        view.resize(1200, 860)
        view.show()
        self.app.processEvents()
        return view, s

    def until(self, ready, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ready():
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        return ready()

    def type(self, view, text):
        view.entry.setPlainText(text)
        view.popup.hide()
        view.entry.menu_open = False
        view.send()
        self.app.processEvents()

    def cards(self, view):
        return [r.item["title"] for r in view.rows.values() if r.item["kind"] == "info"]

    def test_every_command_does_something_and_none_goes_to_the_model(self):
        view, s = self.open(("Selam.", [], None), *[("Yan.", [], None)] * 3)
        view.say("selam")
        self.assertTrue(self.until(lambda: not s.busy and s.items))
        leaves = {"cd", "add", "add-dir", "worktree", "watch", "autofix-pr", "rename", "export", "clear", "branch", "plan", "terminal", "editor", "theme"}       # these open a dialog of the system or another place
        for name, _h, _a in commands.COMMANDS:
            self.assertTrue(callable(getattr(view, "_do_" + name.replace("-", "_"), None)), name)
            if name in leaves:
                continue
            view.note.setText("")
            before = len(self.cards(view))
            self.type(view, "/" + name)
            self.until(lambda: not s.busy, 5)
            seen = view.note.text() or view.page or view.finder.isVisible() or len(self.cards(view)) > before or name in ("compact", "recap", "stop", "statusline") or view.git.isVisible()
            self.assertTrue(seen, name)
            if view.page:
                view.close_settings() if hasattr(view, "close_settings") else view.escape()
            view.finder.hide()
        self.assertEqual([i["text"] for i in s.items if i["kind"] == "user" and not i["text"].startswith("/compact")], ["selam"])

    def test_commands_that_change_something(self):
        view, s = self.open(("Selam.", [], None), ("Plan.", [], None), ("Yaptım.", [], None))
        view.say("selam")
        self.assertTrue(self.until(lambda: not s.busy and s.items))
        self.type(view, "/rename Villa")
        self.type(view, "/effort high")
        self.type(view, "# kapılar 90 cm")
        self.type(view, "/olmayan-komut")
        self.assertEqual((s.title, view.settings["effort"]), ("Villa", "high"))
        self.assertTrue(s.memory.search("kapılar"))
        self.assertIn("diye bir komut yok", view.note.text())
        self.type(view, "/plan ev çiz")
        self.assertTrue(self.until(lambda: not s.busy and len(self.brain.seen) == 2))
        self.assertEqual(s.mode, engine.PLAN)
        from PyQt6.QtWidgets import QPushButton
        go = [b for b in view.column.findChildren(QPushButton) if b.text() == "Uygula"]
        self.assertEqual(len(go), 1)
        go[0].click()
        self.assertTrue(self.until(lambda: not s.busy and len(self.brain.seen) == 3))
        self.assertEqual(s.mode, engine.EDITS)
        self.assertFalse([b for b in view.column.findChildren(QPushButton) if b.text() == "Uygula" and b.isVisible()])
        self.type(view, "/branch deneme")
        self.assertNotEqual(view.session.id, s.id)

    def test_keys(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        view, s = self.open(("Bir.", [], None), ("İki.", [], None))
        view._set_mode(engine.ASK)
        QTest.keyClick(view.entry, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(view._mode, engine.EDITS)
        for text in ("birinci", "ikinci"):
            self.type(view, text)
            self.assertTrue(self.until(lambda: not s.busy))
        view.entry.setPlainText("taslak")
        for key, want in ((Qt.Key.Key_Up, "ikinci"), (Qt.Key.Key_Up, "birinci"), (Qt.Key.Key_Up, "birinci"), (Qt.Key.Key_Down, "ikinci"), (Qt.Key.Key_Down, "taslak")):
            QTest.keyClick(view.entry, key)
            self.assertEqual(view.entry.toPlainText(), want)
        view.entry.clear()
        view.escape()
        view.escape()
        self.assertTrue(view.finder.isVisible())
        self.assertEqual(view.finder.list.count(), 2)
        view.finder.hide()
        view.rewind(s.points()[0]["id"])
        self.app.processEvents()
        self.assertEqual(view.entry.toPlainText(), "ikinci")
        self.assertEqual(sum(r.item["kind"] == "user" for r in view.rows.values()), 1)

    def test_a_question_is_answered_with_a_number(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        view, s = self.open(("", [call("write_file", path="a.txt", content="x")], None), ("Oldu.", [], None), mode=engine.ASK)
        view._set_mode(engine.ASK)
        self.type(view, "yaz")
        self.assertTrue(self.until(lambda: view.entry.asking))
        QTest.keyClick(view.entry, Qt.Key.Key_1)
        self.assertTrue(self.until(lambda: not s.busy))
        self.assertEqual((self.dir / "a.txt").read_text(), "x")
        self.assertFalse(view.entry.asking or view.entry.toPlainText())

    def test_the_menu_lists_commands_before_the_rest(self):
        rows = commands.listed("re", extras.Skills(self.store).all())
        self.assertEqual(rows[0][0], "/rewind")
        self.assertIn("/review", [r[0] for r in rows])
        self.assertEqual(commands.known("undo"), "rewind")
        self.assertEqual(commands.rewritten("/review a.py", {"incele"}), "/incele a.py")


class Headless(Desk):
    def run_cli(self, *argv, turns=()):
        self.brain = Brain(turns)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main([*argv, "--folder", str(self.dir)], lambda: [self.brain], self.store)
        return code, out.getvalue(), err.getvalue()

    def test_writes_and_answers(self):
        code, out, _err = self.run_cli("-p", "yaz", "--json", turns=[("", [call("write_file", path="a.txt", content="x")], None), ("Yazdım.", [], None)])
        got = json.loads(out)
        self.assertEqual((code, got["ok"], got["result"], got["files"][0]["path"]), (0, True, "Yazdım.", "a.txt"))
        code, out, _err = self.run_cli("-p", "ne yaptın", "--continue", turns=[("a.txt yazdım.", [], None)])
        self.assertEqual((code, out.strip()), (0, "a.txt yazdım."))
        self.assertIn("yaz", json.dumps(self.brain.seen[0], ensure_ascii=False))

    def test_what_needs_a_yes_is_refused(self):
        (self.dir / "t.py").write_text("open('b.txt', 'w')\n", encoding="utf-8")
        _code, _out, err = self.run_cli("-p", "çalıştır", turns=[("", [call("run", command="python t.py")], None), ("Olmadı.", [], None)])
        self.assertIn("izin verilmedi", err)
        self.assertFalse((self.dir / "b.txt").exists())

    def test_a_wrong_folder_or_model_is_told(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["-p", "x", "--folder", str(self.dir / "yok")], lambda: [], self.store), 2)
        self.assertIn("klasör değil", err.getvalue())
        self.assertEqual(self.run_cli("-p", "x", "--model", "yok")[0], 2)


class Facts(Desk):
    def test_branch_and_diff(self):
        import subprocess
        git = lambda *a: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b", *a], cwd=self.dir, check=True, capture_output=True)        # noqa: E731
        with self.assertRaises(RuntimeError):
            commands.working_diff(self.dir)
        git("init", "-b", "deneme")
        (self.dir / "a.txt").write_text("bir\n")
        (self.dir / ".env").write_text("K=gizli-deger\n")
        git("add", "-A", "-f")
        git("commit", "-m", "x")
        (self.dir / "a.txt").write_text("iki\n")
        (self.dir / ".env").write_text("K=yeni-gizli\n")
        (self.dir / "yeni.txt").write_text("x")
        diff, new = commands.working_diff(self.dir)
        self.assertEqual(commands.branch_of(self.dir), "deneme")
        self.assertTrue("+iki" in diff and new == ["yeni.txt"] and "gizli" not in diff, diff)


if __name__ == "__main__":
    unittest.main()
