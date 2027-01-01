"""Kod Ajanı (code_chat/): the conversation goes on, asks, stops, undoes and survives a restart."""
import gc
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import engine
from core import friday_agent


def call(name, /, **args):
    return {"id": f"{name}-{time.monotonic_ns()}", "name": name, "args": args}


class Brain:
    def __init__(self, turns, name="deneme"):
        self.turns, self.name, self.seen = list(turns), name, []

    def turn(self, history):
        self.seen.append(history)
        t = self.turns.pop(0)
        if callable(t):
            t = t(history)
        if isinstance(t, Exception):
            raise t
        return t


class Desk(unittest.TestCase):
    """A project folder, a scripted model and a conversation."""
    own = {"own_test": "kapali", "plain_end": False, "wait_models": 0}     # those two ask the model once more; tests/test_code_chat_proof.py is about them

    def setUp(self):
        self.addCleanup(gc.collect)                          # a window nobody holds any more goes here, on Qt's own thread, not whenever a worker's collector runs
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "proje"
        self.dir.mkdir()
        self.store = Path(self.tmp.name) / "kayit"
        self.idle = threading.Event()
        self.events = []
        engine.Settings(self.store.parent).set(**self.own)

    def session(self, *turns, mode=engine.FULL, brains=None, choose=None):
        self.brain = Brain(turns)
        s = engine.Session(self.dir, None, self.store, lambda: brains or [self.brain])
        s.mode = mode

        def on(kind, data):
            self.events.append((kind, data))
            if kind == "state" and not data["busy"]:
                self.idle.set()
            if kind == "item" and data.get("status") == "ask" and choose:
                threading.Timer(0.05, s.answer, (data["id"], choose)).start()
        s.on_event = on
        return s

    def talk(self, s, text):
        self.idle.clear()
        s.send(text)
<<<<<<< HEAD
        self.assertTrue(self.idle.wait(90), s.items[-3:])
=======
        self.assertTrue(self.idle.wait(90), s.items[-3:])          # the limit for a real Chrome on a slow machine; done sooner, it goes on at once
>>>>>>> origin/main

    def last(self, s, kind):
        return [i for i in s.items if i["kind"] == kind][-1]


class Chat(Desk):
    def test_plain_answer_changes_nothing_and_the_next_message_remembers(self):
        s = self.session(("Merhaba.", [], None), ("Hatırlıyorum.", [], None))
        self.talk(s, "selam")
        self.talk(s, "ne demiştim?")
        self.assertEqual([h["text"] for h in self.brain.seen[1]], ["selam", "Merhaba.", "ne demiştim?"])
        self.assertEqual(self.last(s, "end")["files"], [])
        self.assertEqual(s.title, "selam")

    def test_writes_runs_and_undoes_exactly(self):
        (self.dir / "a.py").write_bytes(b"x = 1\r\nprint(x)\r\n")
        s = self.session(("Bakıyorum.", [call("read_file", path="a.py")], None),
                         ("", [call("edit_file", path="a.py", old="x = 1", new="x = 2"),
                               call("write_file", path="yeni.py", content="print('ş')\n")], None),
                         ("", [call("run", command="python a.py")], None), ("Bitti.", [], None))
        self.talk(s, "2 yap")
        self.assertEqual((self.dir / "a.py").read_bytes(), b"x = 2\r\nprint(x)\r\n")      # Windows line endings stay
        end = self.last(s, "end")
        self.assertEqual([(f["path"], f["add"], f["del"], f["new"]) for f in end["files"]],
                         [("a.py", 1, 1, False), ("yeni.py", 1, 0, True)])
        s.undo(end["id"])
        self.assertEqual((self.dir / "a.py").read_bytes(), b"x = 1\r\nprint(x)\r\n")
        self.assertFalse((self.dir / "yeni.py").exists())

    def test_undo_leaves_a_file_changed_since(self):
        s = self.session(("", [call("write_file", path="n.txt", content="ajan")], None), ("Oldu.", [], None))
        self.talk(s, "yaz")
        (self.dir / "n.txt").write_text("benim")
        self.assertIn("dokunulmadı", s.undo(self.last(s, "end")["id"]))
        self.assertEqual((self.dir / "n.txt").read_text(), "benim")

    def test_a_refused_change_is_not_written(self):
        s = self.session(("", [call("write_file", path="n.txt", content="x")], None), ("Peki.", [], None), mode=engine.ASK, choose="no")
        self.talk(s, "yaz")
        self.assertFalse((self.dir / "n.txt").exists())
        self.assertIn("reddetti", self.brain.seen[1][-1]["result"])

    def test_edits_mode_asks_only_for_commands_and_always_is_remembered(self):
        turns = [("", [call("write_file", path="t.py", content="print(1)\n")], None), ("", [call("run", command="python t.py")], None),
                 ("", [call("run", command="python t.py")], None), ("Bitti.", [], None)]
        s = self.session(*turns, mode=engine.EDITS, choose="always")
        self.talk(s, "yaz")
        self.assertEqual(sum(k == "item" and d.get("status") == "ask" for k, d in self.events), 1)
        self.assertIn("exit code 0", self.last(s, "tool")["output"])

    def test_plan_mode_cannot_change_anything(self):
        s = self.session(("", [call("write_file", path="n.txt", content="x")], None), ("Plan.", [], None), mode=engine.PLAN)
        self.talk(s, "yaz")
        self.assertFalse((self.dir / "n.txt").exists())
        self.assertNotIn("write_file", [t["name"] for t in s._agent.TOOLS])

    def test_untried_code_is_sent_back_once_and_then_said_openly(self):
        s = self.session(("", [call("write_file", path="t.py", content="print(1)\n")], None), ("Bitti.", [], None), ("Denemedim.", [], None))
        self.talk(s, "yaz")
        self.assertIn("çalıştırılmadı", self.brain.seen[2][-1]["text"])
        self.assertTrue(self.last(s, "end")["unproven"])

    def test_secrets_and_the_outside_stay_closed(self):
        (self.dir / ".env").write_text("KEY=gizli-deger")
        s = self.session(("", [call("read_file", path=".env"), call("run", command="cat .env"), call("run", command="cat ../../etc/passwd"),
                               call("run", command="find . -delete"), call("write_file", path="../kac.txt", content="x")], None), ("Tamam.", [], None))
        self.talk(s, "oku")
        said = [h["result"] for h in self.brain.seen[1] if h["role"] == "tool"]
        self.assertEqual(len(said), 5)
        self.assertNotIn("gizli-deger", "".join(said))
        self.assertTrue(all(i["status"] == "fail" for i in s.items if i["kind"] == "tool"))
        self.assertTrue((self.dir / ".env").exists() and not (Path(self.tmp.name) / "kac.txt").exists())

    def test_stop_works_while_the_model_thinks_and_the_talk_goes_on(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        s = self.session(lambda h: (gate.wait(10), ("geç", [], None))[1], ("Buradayım.", [], None))
        threading.Timer(0.3, s.stop).start()
        began = time.monotonic()
        self.talk(s, "uzun iş")
        self.assertLess(time.monotonic() - began, 3)
        self.assertTrue(self.last(s, "end")["stopped"])
        self.talk(s, "orada mısın")
        self.assertEqual(self.last(s, "assistant")["text"], "Buradayım.")

    def test_stop_kills_a_running_command_and_every_call_gets_its_result(self):
        (self.dir / "uyu.py").write_text("import time\ntime.sleep(30)\n")
        s = self.session(("", [call("run", command="python uyu.py"), call("read_file", path="uyu.py")], None), ("Tamam.", [], None))
        threading.Timer(1, s.stop).start()
        began = time.monotonic()
        self.talk(s, "çalıştır")
        self.assertLess(time.monotonic() - began, 8)
        self.assertEqual([h["role"] for h in s.history], ["user", "assistant", "tool", "tool", "user"])

    def test_stop_while_waiting_for_approval(self):
        s = self.session(("", [call("write_file", path="n.txt", content="x")], None), mode=engine.ASK)
        threading.Timer(0.4, s.stop).start()
        self.talk(s, "yaz")
        self.assertFalse((self.dir / "n.txt").exists())

    def test_a_message_sent_meanwhile_is_read_at_the_next_step(self):
        def slow(_h):
            s.send("mavi olsun")
            return "", [call("list_files")], None
        s = self.session(slow, ("Mavi yapıyorum.", [], None))
        self.talk(s, "renk seç")
        self.assertEqual(self.brain.seen[1][-1]["text"], "mavi olsun")

    def test_next_model_continues_when_one_fails(self):
        first = Brain([friday_agent.BrainError("503")], "bir")
        second = Brain([("Ben sürdürdüm.", [], None)], "iki")
        s = self.session(brains=[first, second])
        real, engine.load_agent = engine.load_agent, lambda: friday_agent       # the scripted error is this module's class
        self.addCleanup(setattr, engine, "load_agent", real)
        self.addCleanup(setattr, friday_agent, "SYSTEM", friday_agent.SYSTEM)
        self.addCleanup(setattr, friday_agent, "TOOLS", friday_agent.TOOLS)
        self.talk(s, "yap")
        self.assertEqual(self.last(s, "assistant")["text"], "Ben sürdürdüm.")

    def test_reopened_after_a_crash(self):
        s = self.session(("Merhaba.", [], None))
        self.talk(s, "selam")
        s.history.append({"role": "assistant", "text": "", "calls": [{"id": "z", "name": "run", "args": {}}]})
        s.mode = engine.FULL
        s.save()
        again = engine.Session.load(engine.sessions(self.store)[0]["path"], None, lambda: [Brain([("Devam.", [], None)])])
        self.assertEqual(again.history[-1]["role"], "tool")
        self.assertEqual(again.mode, engine.EDITS)                              # full power is not carried over
        self.assertEqual(again.items, s.items)

    def test_conversations_do_not_share_their_prompt_tools_or_stop(self):
        prompt = friday_agent.SYSTEM
        s = self.session(("Merhaba.", [], None))
        self.talk(s, "selam")
        s.stop()
        self.assertFalse(friday_agent.cancel_requested())
        self.assertEqual(friday_agent.SYSTEM, prompt)
        self.assertNotEqual(s._agent.SYSTEM, prompt)

    def test_through_a_real_http_model_server(self):
        bodies = []

        class Server(BaseHTTPRequestHandler):
            def do_POST(self):
                bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                msg = {"content": "", "tool_calls": [{"id": "k1", "function": {"name": "write_file", "arguments": json.dumps(
                    {"path": "s.txt", "content": "selam"})}}]} if len(bodies) == 1 else {"content": "Yazdım."}
                out = json.dumps({"choices": [{"message": msg}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *_a):
                pass
        server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        s = self.session()
        s._agent = engine.load_agent()
        s._brains = lambda: [s._agent.OpenAIBrain(f"http://127.0.0.1:{server.server_port}/v1", "k", "m", "yerel")]
        self.talk(s, "yaz")
        self.assertEqual((self.dir / "s.txt").read_text(), "selam")
        self.assertIn("sohbet penceresinde", bodies[0]["messages"][0]["content"])
        self.assertNotIn("finish", [t["function"]["name"] for t in bodies[0]["tools"]])
        self.assertEqual(bodies[1]["messages"][-1]["tool_call_id"], "k1")

    def test_whole_disk_and_home_are_refused(self):
        self.assertTrue(engine.refusal(Path("/")))
        self.assertTrue(engine.refusal(Path.home()))
        self.assertFalse(engine.refusal(self.dir))


class Screen(unittest.TestCase):
    def test_fences(self):
        from code_chat.view import pieces
        self.assertEqual(pieces("önce\n```py\na\n```\nsonra\n```\nb"), [("text", "", "önce"), ("code", "py", "a"), ("text", "", "sonra"), ("code", "", "b")])

    def test_a_message_without_a_folder_starts_a_project_and_an_unused_one_is_taken_back(self):
        from unittest import mock

        from PyQt6.QtWidgets import QApplication
        from code_chat.view import CodeChatView, model_name, summary
        app = QApplication.instance() or QApplication([])
        self.assertEqual([model_name(n) for n in ("NVIDIA (z-ai/glm-5.3)", "FREE groq (llama-4)", "Anthropic claude-x", "deneme")],
                         [("glm-5.3", "NVIDIA"), ("llama-4", "groq"), ("claude-x", "Anthropic"), ("deneme", "")])
        self.assertEqual(summary([{"tool": "read_file"}, {"tool": "read_file"}, {"tool": "run"}]), "2 dosya okudu, 1 komut çalıştırdı")
        with tempfile.TemporaryDirectory() as d, mock.patch("core.identity.projects_home", return_value=Path(d) / "projeler"):
            home, note = Path(d) / "projeler", Path(d) / "not.txt"
            note.write_text("x")
            view = CodeChatView(store=Path(d) / "k" / "s", brains=lambda: [Brain([("Tamam.", [], None)])])
            view.take([str(note)])                                       # a file first: it needs a conversation to be kept in
            end = time.monotonic() + 10
            while time.monotonic() < end and not view.ready:
                app.processEvents()
            self.assertEqual([p.name for p in home.iterdir()], ["yeni_proje"])
            view.new()
            self.assertEqual(list(home.iterdir()), [])                   # nothing was said: nothing stays behind
            view.entry.setPlainText("Bana hesap makinesi yap lütfen")
            view.send()
            while time.monotonic() < end and (view.session.busy or len(view.rows) < 3):
                app.processEvents()
            self.assertEqual([p.name for p in home.iterdir()], ["hesap_makinesi"])
            view.new()
            self.assertTrue((home / "hesap_makinesi").is_dir())
            view.shutdown()

    def test_a_turn_is_drawn_and_approved_with_the_button(self):
        from PyQt6.QtWidgets import QApplication, QPushButton
        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "p"
            folder.mkdir()
            engine.Settings(Path(d)).set(**Desk.own)
            brain = Brain([("", [call("write_file", path="n.py", content="print(1)\n")], None), ("", [call("run", command="python n.py")], None),
                           ("**Bitti**\n```py\nprint(1)\n```", [], None)])
            view = CodeChatView(store=Path(d) / "k", brains=lambda: [brain])
            view.resize(1200, 800)
            view.show()
            view.open_folder(folder)
            view.entry.setPlainText("yaz")
            view.send()
            end = time.monotonic() + 20
            while time.monotonic() < end and (view.session.busy or len(view.rows) < 5):
                app.processEvents()
                for b in view.column.findChildren(QPushButton):
                    if b.text() == "Evet" and b.isVisible():
                        b.click()
                time.sleep(0.01)
            app.processEvents()
            self.assertEqual([r.item["kind"] for r in view.rows.values()], ["user", "tool", "tool", "assistant", "end"])
            self.assertIn("exit code 0", list(view.rows.values())[2].item["output"])
            self.assertFalse(view.stop_btn.isVisible())
            view.shutdown()
            view.close()


class Letters(unittest.TestCase):
    def test_a_new_project_is_named_after_what_was_asked(self):
        from code_chat.view import _free_name
        with tempfile.TemporaryDirectory() as d:
            names = [_free_name(Path(d), t).name for t in ("bana bir hesap makinesi yap", "İki kat: ev planı!", "", "../../x")]
            self.assertEqual(names, ["hesap_makinesi", "iki_kat_ev_planı", "yeni_proje", "x"])
            (Path(d) / "x").mkdir()
            self.assertEqual(_free_name(Path(d), "x").name, "x_2")

    def test_code_inside_a_sentence_has_the_letters_of_code_boxes(self):
        from PyQt6.QtWidgets import QApplication
        from code_chat.look import MONO
        from code_chat.view import Words
        _app = QApplication.instance() or QApplication([])
        shown = Words("Dosya `calc.py` **hazır**.\n\n- `a b` bir\n- iki `c`").text()
        self.assertEqual(shown.count(f"font-family:'{MONO[0]}'"), 3)
        self.assertNotIn("Courier", shown)
        self.assertNotIn("'monospace'", shown)


if __name__ == "__main__":
    unittest.main()
