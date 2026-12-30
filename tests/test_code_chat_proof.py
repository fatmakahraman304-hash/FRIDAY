"""Kod Ajanı tries its own work (code_chat/proof.py), begins work at an hour (planned.py), and knows the free models of the day."""
import json
import os
import sys
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import commands, control, engine, planned, proof
from core import free_models
from tests.test_code_chat import Brain, Desk, call

GAME = "<html><body><button onclick=\"go()\">Başla</button><script>function go(){}</script></body></html>"
DONE = "Hesap makinesi hazır. İki sayı yazıp Topla'ya basınca sonucu altta görürsün. Kendim 2 ile 3'ü denedim, 5 yazdı. Eksik bir şey kalmadı, senden bir şey gerekmiyor."


class Kinds(Desk):
    def of(self, **files):
        for name, text in files.items():
            p = self.dir / name.replace("__", "/")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return proof.kind(self.dir, {n.replace("__", "/") for n in files})

    def test_how_each_work_is_tried(self):
        self.assertEqual(self.of(**{"a.md": "x"}), "")
        self.assertEqual(self.of(**{"a.py": "print(1)"}), "run")
        self.assertEqual(self.of(**{"b.py": "import tkinter as tk\n"}), "window")
        self.assertEqual(self.of(**{"c.py": "ad = input('Adın? ')"}), "talk")
        self.assertEqual(self.of(**{"d.html": GAME}), "web")
        self.assertEqual(self.of(**{"e.html": "<h1>Yazı</h1>"}), "")              # nothing to press: it is looked at, as before
        self.assertEqual(self.of(**{"tests__test_x.py": "import tkinter\n"}), "run")
        self.assertEqual(self.of(**{"sunucu.js": "require('http')"}), "run")
        (self.dir / "index.html").write_text("<script src='oyun.js'></script>")
        self.assertEqual(self.of(**{"oyun.js": "let x = 1"}), "web")

    def test_only_the_projects_own_program_starts_by_itself(self):
        (self.dir / "a.py").write_text("x")
        ws = engine._workspace(engine.load_agent(), self.dir)
        for c in ("python a.py", "python -m pytest -q", "npm test", "npm run build", "pytest", "go run ."):
            self.assertTrue(proof.own_program(ws, c), c)
        for c in ("python -m pip install x", "npm install", "npx x", "git push", "python yok.py", "python a.py && npm install", "curl http://x"):
            self.assertFalse(proof.own_program(ws, c), c)

    def test_a_closing_message_that_says_nothing(self):
        self.assertTrue(proof.hard("Bitti."))
        self.assertTrue(proof.hard("`a.py` içindeki `foo()` ve `bar()` için `state` refactor edildi, `b.ts` import düzeltildi, `render` callback eklendi, `c.py` ve `d.py` commit için hazır."))
        self.assertFalse(proof.hard(DONE))


class Tries(Desk):
    own = {"plain_end": False}

    def asked(self):
        return [d for k, d in self.events if k == "item" and d.get("status") == "ask"]

    def test_a_page_is_not_done_until_it_was_really_pressed(self):
        said = []
        s = self.session(("", [call("write_file", path="oyun.html", content=GAME)], None), (DONE, [], None), ("", [call("try_page", path="oyun.html", steps=[{"do": "click", "on": "Başla"}])], None),
                         (DONE, [], None), mode=engine.EDITS)

        def page(ws, item, text, _listed):
            said.append(1)
            return "Başla'ya basıldı\nHata görülmedi.", True
        with patch.object(s, "_do_try_page", page), patch.object(s, "_show_page", return_value=False):
            self.talk(s, "oyun yap")
        self.assertIn("try_page ile", self.brain.seen[2][-1]["text"])
        self.assertEqual((len(said), len(self.asked())), (1, 0))
        end = self.last(s, "end")
        self.assertEqual((end["untried"], end["unproven"]), ("", False))

    def test_a_step_without_a_name_proves_nothing(self):
        from code_chat import studio
        (self.dir / "a.html").write_text(GAME, encoding="utf-8")
        ws = engine._workspace(engine.load_agent(), self.dir)
        s = self.session()
        try:
            for steps, fine in (([{"do": "click", "what": "Başla"}], False), ([{"do": "see"}], False), ([{"do": "click", "on": "Başla"}], True)):
                room = self.store / str(len(steps[0]))
                _said, faults, _shot = studio.use(s._address(ws, "a.html"), steps, room)
                self.assertEqual(not faults, fine, steps)
        except (studio.NoBrowser, ImportError) as exc:
            self.skipTest(str(exc))

    def test_a_fault_goes_back_and_the_try_after_the_repair_counts(self):
        s = self.session(("", [call("write_file", path="a.py", content="print(1/0)\n"), call("run", command="python a.py")], None), (DONE, [], None),
                         ("", [call("edit_file", path="a.py", old="1/0", new="1/1")], None), (DONE, [], None), ("", [call("run", command="python a.py")], None), (DONE, [], None), mode=engine.EDITS)
        self.talk(s, "yaz")
        self.assertIn("çalıştırılmadı", self.brain.seen[2][-1]["text"])
        self.assertEqual(self.asked(), [])                                       # begun here: its own program is started without a question
        self.assertEqual(self.last(s, "end")["untried"], "")
        self.assertEqual(self.brain.turns, [])

    def test_it_gives_up_after_a_few_times_and_says_so(self):
        s = self.session(("", [call("write_file", path="a.py", content="x = input()\n"), call("run", command="python a.py")], None), *[(DONE, [], None)] * 9, mode=engine.EDITS)
        self.talk(s, "yaz")
        self.assertLessEqual(len(self.brain.seen), 2 + proof.MOST + engine.MAX_NUDGES)
        self.assertTrue(self.last(s, "end")["untried"])

    def test_a_program_from_elsewhere_is_asked_once_for_the_project(self):
        (self.dir / "README.md").write_text("başkasının", encoding="utf-8")
        steps = [("", [call("write_file", path="a.py", content="print(1)\n"), call("run", command="python a.py")], None), (DONE, [], None)]
        s = self.session(*steps, mode=engine.EDITS, choose="always")
        self.talk(s, "yaz")
        self.assertEqual([a["ask"] for a in self.asked()], ["try"])
        s = self.session(*steps, mode=engine.EDITS, choose="no")                  # another talk about the same project
        self.talk(s, "yaz")
        self.assertEqual(len(self.asked()), 1)

    def test_a_no_ends_it(self):
        (self.dir / "README.md").write_text("başkasının", encoding="utf-8")
        s = self.session(("", [call("write_file", path="a.py", content="print(1)\n"), call("run", command="python a.py")], None), (DONE, [], None), mode=engine.EDITS, choose="no")
        self.talk(s, "yaz")
        self.assertEqual(len(self.brain.seen), 2)
        self.assertIn("Gerçek denemesi yapılmadı", self.last(s, "end")["untried"])

    def test_asking_modes_and_switches_stay_as_they_are(self):
        for mode, own in ((engine.ASK, "oto"), (engine.EDITS, "sor")):
            with self.subTest(mode=mode, own=own):
                self.events.clear()
                s = self.session(("", [call("write_file", path="a.py", content=f"print('{own}')\n"), call("run", command="python a.py")], None), (DONE, [], None), mode=mode, choose="yes")
                s.settings.set(own_test=own)
                self.talk(s, "yaz")
                self.assertIn("run", [a["ask"] for a in self.asked()])


class Hands(Desk):
    own = {"plain_end": False}

    def ready(self, *turns, choose=None):
        s = self.session(*turns, mode=engine.EDITS, choose=choose)
        s._ruled = ""
        s._make_own()
        s._changed_now = True
        s.jobs = {1: SimpleNamespace(running=lambda: True)}
        return s

    def test_the_mouse_is_taken_only_for_its_own_running_program_after_a_notice(self):
        s, item = self.ready(), {"tool": "use_computer", "id": "x"}
        with patch.object(proof, "NOTICE", 1), patch("core.away.input_idle_seconds", return_value=60.0):
            self.assertTrue(s._screen_ok(item, {"goal": "dene"}))
            self.assertIn("1 saniye sonra", [d for k, d in self.events if k == "hand"][0])
            self.assertFalse(s._screen_ok({"tool": "look_at_screen", "id": "x"}, {}))      # no window named: it could be anything
            self.assertTrue(s._screen_ok({"tool": "look_at_screen", "id": "x"}, {"window": "Hesap"}))
            for breaks in ({"jobs": {}}, {"_changed_now": False}, {"mode": engine.ASK}, {"_ruled": "ask"}):
                s = self.ready()
                for k, v in breaks.items():
                    setattr(s, k, v)
                self.assertFalse(s._screen_ok(item, {}), breaks)

    def test_it_waits_while_the_owner_is_at_the_mouse(self):
        s, idle = self.ready(), iter([0.1, 0.2, 9.0])
        with patch.object(proof, "NOTICE", 0), patch("core.away.input_idle_seconds", lambda: next(idle)):
            self.assertTrue(s._screen_ok({"tool": "use_computer", "id": "x"}, {}))
        with patch.object(proof, "PATIENCE", 0), patch("core.away.input_idle_seconds", return_value=0.0):
            self.assertFalse(s._screen_ok({"tool": "use_computer", "id": "x"}, {}))          # then it is asked as ever

    def test_stop_in_the_notice_takes_nothing(self):
        s = self.ready()
        s._stop.set()
        with patch("core.away.input_idle_seconds", return_value=60.0), self.assertRaises(engine.Stopped):
            s._screen_ok({"tool": "use_computer", "id": "x"}, {})

    def test_a_window_program_must_be_used_and_a_computer_without_a_screen_is_said(self):
        s = self.session(("", [call("write_file", path="a.py", content="import tkinter\n"), call("run", command="python -m py_compile a.py")], None), (DONE, [], None), (DONE, [], None), (DONE, [], None), (DONE, [], None), mode=engine.EDITS)
        with patch("core.screenact.available", return_value=(True, "")):
            self.talk(s, "yaz")
        self.assertIn("use_computer", self.brain.seen[2][-1]["text"])
        s = self.session(("", [call("write_file", path="b.py", content="import tkinter as tk\n"), call("run", command="python -m py_compile b.py")], None), (DONE, [], None), mode=engine.EDITS)
        with patch("core.screenact.available", return_value=(False, "ekran yok")):
            self.talk(s, "yaz")
        self.assertIn("ekran yok", self.last(s, "end")["untried"])


class Words(Desk):
    own = {"own_test": "kapali"}

    def test_a_thin_ending_is_told_again_from_what_happened(self):
        s = self.session(("", [call("write_file", path="a.py", content="print(1)\n"), call("run", command="python a.py")], None), ("Bitti.", [], None), (DONE, [], None))
        self.talk(s, "yaz")
        asked = self.brain.seen[2][-1]["text"]
        self.assertIn("a.py", asked)
        self.assertIn("komut ✓", asked)
        self.assertEqual(self.last(s, "assistant")["text"], DONE)
        self.assertEqual([h["text"] for h in s.history if h["role"] == "assistant"][-1], DONE)

    def test_a_clear_ending_and_a_failing_model_leave_it(self):
        s = self.session(("", [call("write_file", path="a.txt", content="x")], None), (DONE, [], None))
        self.talk(s, "yaz")
        self.assertEqual(len(self.brain.seen), 2)
        s = self.session(("", [call("write_file", path="b.txt", content="x")], None), ("Bitti.", [], None), engine.load_agent().BrainError("503"))
        self.talk(s, "yaz")
        self.assertEqual(self.last(s, "assistant")["text"], "Bitti.")


class Beside(Desk):
    def test_another_folder_is_read_never_written(self):
        other = Path(self.tmp.name) / "eski iş"
        other.mkdir()
        (other / "not.py").write_text("SAYI = 41\n", encoding="utf-8")
        (other / ".env").write_text("KEY=gizli-deger")
        s = self.session(("", [call("read_file", path="@eski_iş/not.py"), call("search", pattern="SAYI", glob="@eski_iş/*.py"), call("list_files", path="@eski_iş"), call("read_file", path="@eski_iş/.env"),
                               call("read_file", path="@eski_iş/../proje/x"), call("read_file", path="@yok/a"), call("write_file", path="@eski_iş/yeni.py", content="x")], None), ("Tamam.", [], None))
        self.assertIn("@eski_iş", s.add_dir(other))
        self.assertIn("zaten", s.add_dir(other))
        self.assertTrue(s.add_dir(Path(self.tmp.name) / "yok"))
        self.assertIn("projenin içinde", s.add_dir(self.dir))
        self.talk(s, "bak")
        got = [h["result"] for h in self.brain.seen[1] if h["role"] == "tool"]
        self.assertIn("SAYI = 41", got[0])
        self.assertIn("not.py", got[1])
        self.assertIn("not.py", got[2])
        self.assertNotIn("gizli-deger", "".join(got))
        self.assertIn("ek klasör yok", got[5])
        self.assertFalse((other / "yeni.py").exists())
        self.assertEqual(engine.Session.load(s.store / (s.id + ".json"), None, None).dirs, s.dirs)


class Clock(Desk):
    def test_words_for_a_time(self):
        for words, at, days, hours in (("09:00 testleri çalıştır", "09:00", [], 0), ("hafta içi 9:30 dene", "09:30", [0, 1, 2, 3, 4], 0), ("Pzt cum saat 18.05'te dene", "18:05", [0, 4], 0), ("3 saatte bir dene", "", [], 3),
                                       ("her gün 07:00 dene", "07:00", [], 0), ("hafta sonu 10:00 dene", "10:00", [5, 6], 0)):
            got = planned.understood(words)
            self.assertEqual((got["at"], got["days"], got["hours"]), (at, days, hours), words)
        for bad in ("testleri çalıştır", "25:00 dene", "yarın 09:00 dene", "09:00"):
            with self.assertRaises(ValueError, msg=bad):
                planned.understood(bad)

    def test_when_it_is_due(self):
        day = datetime(2026, 12, 28, 0, 0)                                       # a Monday
        at = lambda h, m=0, d=0: day.replace(day=day.day + d, hour=h, minute=m).timestamp()      # noqa: E731
        row = {"at": "09:00", "days": [0], "hours": 0, "on": True, "last": 0.0, "made": at(8)}
        self.assertFalse(planned.due(row, at(8, 59)))
        self.assertTrue(planned.due(row, at(14)))                                # FRIDAY was closed at nine: once, the same day
        self.assertFalse(planned.due({**row, "last": at(9, 1)}, at(14)))
        self.assertFalse(planned.due(row, at(10, d=1)))                          # not a Monday
        self.assertFalse(planned.due({**row, "made": at(10)}, at(14)))           # written after nine: from next week on
        self.assertTrue(planned.due({**row, "at": "", "hours": 2}, at(10)))
        self.assertEqual(planned.following({**row, "days": []}, at(10)), at(9, d=1))

    def test_it_starts_once_in_a_talk_of_its_own(self):
        row = planned.add("00:00 testleri çalıştır", self.dir, self.store)
        planned.change(row["id"], self.store, made=0.0)
        brain = Brain([("Hepsi geçti.", [], None)])
        ids = planned.round_(self.store, lambda: [brain])
        self.assertEqual(len(ids), 1)
        s = engine_get(ids[0])
        end = time.monotonic() + 10
        while (s.busy or not brain.seen) and time.monotonic() < end:
            time.sleep(0.02)
        self.assertIn("testleri çalıştır", brain.seen[0][-1]["text"])
        self.assertEqual(planned.round_(self.store, lambda: [brain]), [])
        planned.remove(row["id"], self.store)
        self.assertEqual(planned.rows(self.store), [])


def engine_get(session_id):
    from code_chat import hub
    return hub.get(session_id)


class Keys(Desk):
    def test_own_keys(self):
        self.assertEqual(commands.keys({})["new"], "Ctrl+N")
        self.assertEqual(commands.keys({"new": "Ctrl+Alt+N"})["new"], "Ctrl+Alt+N")
        self.assertEqual(commands.keys({"new": "Ctrl+E"})["bench"], "")
        self.assertIn("Editörü", commands.key_problem("new", "Ctrl+E", {}))
        self.assertTrue(commands.key_problem("new", "Ctrl+C", {}) and commands.key_problem("new", "A", {}))
        self.assertEqual(commands.key_problem("git", "Ctrl+G", {}), "")
        self.assertIn("## ", commands.news("schedule"))
        self.assertEqual(commands.news("böyle bir şey yok").strip(), "")

    def test_the_window_takes_new_keys_and_the_effort(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QApplication

        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication([])
        view = CodeChatView(store=self.store, brains=lambda: [Brain([])])
        view.show()
        view.settings.set(keys={"new": "Ctrl+Alt+N"})
        view.lay_keys()
        self.assertEqual(view._own_keys["new"].key().toString(), "Ctrl+Alt+N")
        before = list(control.EFFORTS).index(view.settings["effort"])
        QTest.keyClick(view.entry, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(list(control.EFFORTS).index(view.settings["effort"]), before + 1)
        view.open_folder(self.dir)
        for section in ("zamanli", "kisayollar", "izinler", "kisisel"):
            view.show_settings(section)
            app.processEvents()
        view.close_settings() if hasattr(view, "close_settings") else view.escape()
        view.command("/schedule hafta içi 09:00 testleri çalıştır")
        self.assertEqual([planned.said(r) for r in planned.rows(self.store)], ["hafta içi 09:00"])
        view.shutdown()


class Models(unittest.TestCase):
    def row(self, name, price="0", room=1_000_000, tools=True):
        return {"id": name, "context_length": room, "pricing": {"prompt": price, "completion": price}, "supported_parameters": ["tools"] if tools else []}

    def test_only_free_ones_that_use_tools_best_first(self):
        rows = [self.row("prime-intellect/intellect-4:free"), self.row("z-ai/glm-5.3:free"), self.row("z-ai/glm-5.3"), self.row("moonshotai/kimi-k4:free", "0.1"), self.row("deepseek/deepseek-v5:free"), self.row("~z-ai/glm-latest:free"),
                self.row("particle-ai/particle-1:free"), self.row("scaledown/toolcall:free"), self.row("a/glm-6:free", tools=False), self.row("b/glm-6:free", room=8000), {"id": None}, "x"]
        self.assertEqual(free_models.openrouter(rows), ("z-ai/glm-5.3:free", "particle-ai/particle-1:free", "prime-intellect/intellect-4:free", "openrouter/free"))
        self.assertEqual(free_models.openrouter([]), ("openrouter/free",))
        self.assertEqual(free_models.mistral([{"id": "mistral-small-latest"}, {"id": "mistral-large-latest", "capabilities": {"function_calling": True}}]), ("mistral-large-latest", "mistral-small-latest"))

    def test_the_list_is_read_without_the_key_and_nobody_waits(self):
        import io
        sent = []

        def answer(req, timeout=0):
            sent.append(req)
            return io.BytesIO(json.dumps({"data": [self.row("z-ai/glm-6:free")]}).encode())
        with patch.object(free_models, "_have", {}), patch.object(free_models, "_asking", set()), patch.object(free_models.urllib.request, "urlopen", answer):
            self.assertEqual(free_models.coding("openrouter", "sk-or-gizli"), free_models.KNOWN["openrouter"])      # at once, the names known here
            end = time.monotonic() + 5
            while free_models.coding("openrouter", "sk-or-gizli")[0] != "z-ai/glm-6:free" and time.monotonic() < end:
                time.sleep(0.02)
            self.assertEqual(free_models.coding("openrouter", "sk-or-gizli"), ("z-ai/glm-6:free", "openrouter/free"))
        self.assertEqual(len(sent), 1)
        self.assertNotIn("gizli", str(sent[0].header_items()))

    def test_the_newest_free_gemini_leads(self):
        from core.friday_agent import rank_gemini
        self.assertEqual(rank_gemini(["gemini-2.5-flash", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-helium", "gemini-4-carbon", "gemini-3.1-pro-preview"])[:3], ["gemini-helium", "gemini-4-hydrogen", "gemini-3.1-pro-preview"])


if __name__ == "__main__":
    sys.exit(unittest.main())
