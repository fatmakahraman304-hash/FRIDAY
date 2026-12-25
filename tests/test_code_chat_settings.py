"""Kod Ajanı settings: each one changes what the agent does; usage, limits, memory, GitHub, keeping."""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import engine, github, hub
from code_chat.settings import Settings, Usage
from core import friday_agent
from tests.test_code_chat import Brain, Desk, call


class Works(Desk):
    def with_settings(self, *turns, brains=None, mode=engine.FULL, choose=None, **values):
        Settings(self.store.parent).set(**values)
        return self.session(*turns, brains=brains, mode=mode, choose=choose)

    def test_what_the_user_wrote_reaches_the_model(self):
        s = self.with_settings(("Tamam.", [], None), about_me="Mimarım", how="Kısa fonksiyon yaz", style="kisa", notes=["Metre kullan"])
        self.talk(s, "selam")
        for words in ("Mimarım", "Kısa fonksiyon yaz", "Çok kısa yaz", "Metre kullan"):
            self.assertIn(words, s._agent.SYSTEM)

    def test_it_remembers_only_when_memory_is_on(self):
        s = self.with_settings(("", [call("remember", note="Hep Türkçe yorum")], None), ("Tamam.", [], None))
        self.talk(s, "bunu hatırla")
        self.assertEqual(s.settings["notes"], ["Hep Türkçe yorum"])
        s = self.with_settings(("Tamam.", [], None), memory=False)
        self.talk(s, "selam")
        self.assertNotIn("Hep Türkçe yorum", s._agent.SYSTEM)
        self.assertNotIn("remember", [t["name"] for t in s._agent.TOOLS])

    def test_the_day_limit_and_step_limit_stop_the_work(self):
        s = self.with_settings(("Bir.", [], None), ("İki.", [], None), day_limit=1)
        self.talk(s, "bir")
        self.talk(s, "iki")
        self.assertIn("istek sınırı doldu", self.last(s, "error")["text"])
        self.assertEqual(len(self.brain.seen), 1)
        s = self.with_settings(*[("", [call("list_files", depth=i % 3 + 1)], None) for i in range(9)], day_limit=0, max_steps=5)
        self.talk(s, "dolaş")
        self.assertIn("5 adım doldu", self.last(s, "error")["text"])

    def test_a_model_switched_off_is_not_used_and_one_at_its_limit_goes_last(self):
        a, b = Brain([("A", [], None)] * 3, "a"), Brain([("B", [], None)] * 3, "b")
        s = self.with_settings(brains=[a, b], off=["a"])
        self.talk(s, "x")
        self.assertEqual(self.last(s, "assistant")["text"], "B")
        s = self.with_settings(brains=[a, b], off=[])
        s.usage.rest("a", "429", 600)
        self.assertEqual([x.name for x in s._pool()], ["b", "a"])
        s.usage.wake("a")
        self.assertEqual([x.name for x in s._pool()], ["a", "b"])

    def test_a_quota_answer_puts_the_model_to_rest(self):
        a, b = Brain([friday_agent.BrainError("429 quota")], "a"), Brain([("B", [], None)], "b")
        s = self.with_settings(brains=[a, b])
        s._agent = engine.load_agent()
        s._agent.BrainError = friday_agent.BrainError
        self.talk(s, "x")
        self.assertIn("a", s.usage.resting())

    def test_the_owners_list_is_not_asked_but_sending_always_is(self):
        (self.dir / "t.py").write_text("print(1)")
        s = self.with_settings(("", [call("run", command="python t.py"), call("run", command="gh pr create --title x --body y"), call("run", command="gh auth token")], None),
                               ("Bitti.", [], None), mode=engine.EDITS, choose="no", allowed=["python"])
        self.talk(s, "yap")
        self.assertEqual([i["status"] for i in s.items if i["kind"] == "tool"], ["ok", "no", "fail"])
        for good in (["python"], ["npm", "test"], ["git", "commit"]):
            self.assertTrue(engine.allowed_name(good), good)
        for bad in (["git", "push"], ["git", "reset"], ["powershell"], ["rm"], ["python;", "x"]):
            self.assertFalse(engine.allowed_name(bad), bad)

    def test_second_look_and_project_rules_can_be_off(self):
        (self.dir / "AGENTS.md").write_text("Kural: sekme kullan")
        big = "".join(f"satır {i}\n" for i in range(30))
        reader = Brain([], "okuyan")
        writer = Brain([("", [call("write_file", path="a.txt", content=big)], None), ("Yazdım.", [], None)], "yazan")
        s = self.with_settings(brains=[writer, reader], second_look=False, rules=False)
        self.talk(s, "yaz")
        self.assertEqual(reader.seen, [])
        self.assertNotIn("sekme kullan", s._agent.SYSTEM)

    def test_summing_up_now_keeps_the_talk_going(self):
        s = self.with_settings(*[("cevap " + "x" * 3000, [], None)] * 12, context=150_000)
        for i in range(10):
            self.talk(s, f"soru {i}")
        before = s.context()
        self.assertIn("şimdi", s.compact())
        self.assertLess(s.context(), before)
        self.talk(s, "devam")
        self.assertEqual(self.last(s, "assistant")["text"][:5], "cevap")

    def test_a_temporary_talk_leaves_nothing(self):
        s = self.session(("Tamam.", [], None))
        s.temporary = True
        self.talk(s, "gizli")
        self.assertEqual(engine.sessions(self.store), [])


class Counting(unittest.TestCase):
    def test_numbers_of_the_server_or_a_marked_guess(self):
        with tempfile.TemporaryDirectory() as d:
            u = Usage(Path(d))
            u.add("a", {"prompt_tokens": 100, "completion_tokens": 7}, 1, 1)
            u.add("a", {"promptTokenCount": 10, "candidatesTokenCount": 3}, 1, 1)
            u.add("b", None, 400, 40)
            self.assertEqual(u.table(7), [("a", 2, 110, 10, False), ("b", 1, 100, 10, True)])
            self.assertEqual((u.today(), u.by_day(3)[-1][1]), (3, 3))

    def test_damaged_files_give_the_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ayarlar.json").write_text('{"theme": 5, "notes": "x", "day_limit"')
            (Path(d) / "kullanim.json").write_text("[]")
            s = Settings(Path(d))
            self.assertEqual((s["theme"], s["notes"], s["day_limit"]), ("koyu", [], 0))
            self.assertEqual(Usage(Path(d)).table(7), [])


@unittest.skipIf(os.name == "nt", "sahte gh bir kabuk betiği")
class GitHub(unittest.TestCase):
    """Against a gh that answers like the real one."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        exe = self.dir / "gh"
        exe.write_text(f"""#!{sys.executable}
import sys, pathlib, json, subprocess, time
a, here = sys.argv[1:], pathlib.Path({str(self.dir)!r})
if a[:2] == ["auth", "login"]:
    print("! First copy your one-time code: AB12-CD34", flush=True); time.sleep(.3)
    if (here / "slow").exists(): time.sleep(30)
    (here / "in").write_text("x")
elif a[0] == "api":
    if not (here / "in").exists(): sys.exit("not logged in")
    print(json.dumps({{"login": "mimar"}}))
elif a[:2] == ["auth", "logout"]: (here / "in").unlink()
elif a[:2] == ["repo", "list"]: print(json.dumps([{{"nameWithOwner": "m/eski", "isPrivate": True, "description": None, "updatedAt": "2025"}}, {{"nameWithOwner": "m/yeni", "isPrivate": False, "description": "x", "updatedAt": "2026"}}]))
elif a[:2] == ["repo", "clone"]:
    subprocess.run(["git", "init", "-q", a[3]]); subprocess.run(["git", "-C", a[3], "remote", "add", "origin", "https://github.com/" + a[2] + ".git"])
""")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        p = mock.patch.object(github, "program", return_value=str(exe))
        p.start()
        self.addCleanup(p.stop)

    def test_login_repositories_and_opening_one(self):
        self.assertEqual(github.state()["user"], "")
        told = []
        self.assertEqual(github.connect(lambda *a: told.append(a), threading.Event()), "mimar")
        self.assertEqual(told, [("AB12-CD34", "https://github.com/login/device")])
        self.assertEqual([r["name"] for r in github.repos()], ["m/yeni", "m/eski"])
        first = github.clone("m/yeni", self.dir / "projeler")
        self.assertEqual(github.clone("m/yeni", self.dir / "projeler"), first)              # there already: opened, not fetched twice
        self.assertEqual(github.clone("x/yeni", self.dir / "projeler").name, "yeni_2")      # another owner's of the same name
        for bad in ("yeni", "../x/y", "../x", "-x/y", "m/..", "m/y;rm"):
            with self.assertRaises(github.GitHubError):
                github.clone(bad, self.dir)
        github.disconnect("mimar")
        self.assertEqual(github.state()["user"], "")

    def test_leaving_the_page_ends_the_login(self):
        (self.dir / "slow").write_text("")
        stop = threading.Event()
        threading.Timer(0.6, stop.set).start()
        began = time.monotonic()
        with self.assertRaises(github.GitHubError):
            github.connect(lambda *a: None, stop)
        self.assertLess(time.monotonic() - began, 5)

    def test_identity_is_checked(self):
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(self.dir / "cfg")}):
            with self.assertRaises(github.GitHubError):
                github.set_identity("Ad", "yanlış")
            github.set_identity("Ad Soyad", "a@b.c")
            self.assertEqual(github.identity(), ("Ad Soyad", "a@b.c"))


class Page(unittest.TestCase):
    def test_every_section_opens_and_choices_are_kept(self):
        from PyQt6.QtWidgets import QApplication, QPlainTextEdit
        from code_chat.look import P, Switch
        from code_chat.settings_page import SECTIONS, export, tidy
        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, mock.patch.object(github, "state", return_value={"gh": False, "git": True, "user": "", "why": ""}):
            folder, store = Path(d) / "p", Path(d) / "k" / "s"
            folder.mkdir()
            view = CodeChatView(store=store, brains=lambda: [Brain([("Kırmızı kapı.", [], None)], "NVIDIA (x/y)")])
            view.show()
            end = time.monotonic() + 10
            while time.monotonic() < end and not view.names:
                app.processEvents()
            view.show_settings()
            for key, _n in SECTIONS:
                view.page.show_section(key)
                app.processEvents()
            view.page.show_section("genel")
            view.page.findChildren(Switch)[0].click()
            self.assertFalse(view.settings["enter_sends"])
            view.page.show_section("kisisel")
            view.page.findChildren(QPlainTextEdit)[0].setPlainText("Mimarım")
            self.assertEqual(view.settings["about_me"], "Mimarım")
            dark = P.PAGE
            view.entry.setPlainText("yarım yazı")
            view.settings.set(theme="acik")
            view.rebuild()
            self.assertNotEqual(P.PAGE, dark)
            self.assertEqual((view.entry.toPlainText(), view.page.section), ("yarım yazı", "kisisel"))
            view.page.close_page()
            self.assertFalse(view.entry.enter_sends)
            view.settings.set(theme="koyu")
            view.rebuild()
            view.open_folder(folder)
            view.entry.setPlainText("Kapı ne renk?")
            view.send()
            while time.monotonic() < end and (view.session.busy or len(view.rows) < 3):
                app.processEvents()
            for want, found in (("kırmızı", 1), ("mavi", 0)):                    # searched in what was said, not only in titles
                view.search.setText(want)
                self.assertEqual(view.list.count(), found)
            view.search.clear()
            self.assertEqual(export(store, Path(d) / "x.zip"), 1)
            with zipfile.ZipFile(Path(d) / "x.zip") as z:
                self.assertIn("Kırmızı kapı.", z.read(z.namelist()[0]).decode())
            self.assertEqual(tidy(store, 30), 0)
            path = engine.sessions(store)[0]["path"]
            hub.forget(path.stem)
            path.write_text(json.dumps({**json.loads(path.read_text()), "updated": time.time() - 40 * 86400}))
            self.assertEqual(tidy(store, 30), 1)
            view.forget_all()
            self.assertEqual((view.session, list(store.glob("*.json"))), (None, []))
            view.shutdown()


if __name__ == "__main__":
    unittest.main()
