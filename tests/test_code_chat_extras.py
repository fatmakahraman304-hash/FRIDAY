"""Kod Ajanı: streamed answers of every kind of model server, pictures, files, skills, connections, git."""
import io
import json
import os
import subprocess
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import engine, extras, hub, wire
from core import friday_agent
from tests.test_code_chat import Brain, Desk, call


def sse(*events, done=False):
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events) + ("data: [DONE]\n\n" if done else "")


class Server:
    def __init__(self, case, *replies, delay=0.0):
        self.bodies, self.paths, self.agents, replies = [], [], [], list(replies)
        me = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                me.bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                me.paths.append(self.path)
                me.agents.append(self.headers.get("User-Agent"))
                reply = replies.pop(0)
                code, kind, text = reply if isinstance(reply, tuple) else (200, "text/event-stream", reply)
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.end_headers()
                for block in text.split("\n\n"):
                    try:
                        self.wfile.write((block + "\n\n").encode())
                        self.wfile.flush()
                    except OSError:
                        return
                    time.sleep(delay)

            def log_message(self, *_a):
                pass
        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        case.addCleanup(self.http.server_close)
        case.addCleanup(self.http.shutdown)


PNG = None


def png() -> bytes:
    global PNG
    if PNG is None:
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (40, 30), "red").save(b, "PNG")
        PNG = b.getvalue()
    return PNG


class Streams(Desk):
    def through(self, make, *replies, delay=0.0, text="yaz", files=()):
        server = Server(self, *replies, delay=delay)
        s = self.session()
        s._brains = lambda: [make(s._agent, server.url)]
        s.talk_files = files
        self.idle.clear()
        s.send(text, [s.attach(f)["id"] for f in files])
        self.assertTrue(self.idle.wait(20))
        return s, server

    def test_openai_shape_streams_words_and_a_split_tool_call(self):
        s, server = self.through(lambda a, u: a.OpenAIBrain(u, "k", "gpt-5-x", "yerel"), sse(
            {"choices": [{"delta": {"content": "Yazı"}}]}, {"choices": [{"delta": {"content": "yorum."}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "k1", "function": {"name": "write_file", "arguments": '{"path": "a'}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '.txt", "content": "ş"}'}}]}, "finish_reason": "tool_calls"}]}, done=True),
            sse({"choices": [{"delta": {"content": "Bitti."}, "finish_reason": "stop"}]}, done=True), delay=0.12)
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), "ş")
        self.assertTrue(server.bodies[0]["stream"])
        grown = [d["text"] for k, d in self.events if k == "item" and d["kind"] == "assistant"]
        self.assertEqual(grown[0], "Yazı")                                      # seen before the answer was complete
        self.assertEqual([i["text"] for i in s.items if i["kind"] == "assistant"], ["Yazıyorum.", "Bitti."])

    def test_gemini(self):
        def make(a, u):
            a.GEMINI_API = u
            return a.GeminiBrain("k", "gemini-9")
        part = lambda *p, **k: {"candidates": [{"content": {"parts": list(p)}, **k}]}                      # noqa: E731
        s, server = self.through(make, sse(part({"text": "Tamam", "thought": True}), part({"text": "Mer"}), part({"text": "haba"}),
                                           part({"functionCall": {"name": "list_files", "args": {}}, "thoughtSignature": "imza"}, finishReason="STOP")),
                                 sse(part({"text": "Son."}, finishReason="STOP")))
        self.assertIn(":streamGenerateContent?alt=sse", server.paths[0])
        self.assertEqual(server.bodies[1]["contents"][1]["parts"][-1]["thoughtSignature"], "imza")          # its own thinking goes back unchanged
        self.assertEqual(self.last(s, "assistant")["text"], "Son.")

    def test_claude(self):
        def make(a, u):
            return a.ClaudeBrain("k", "claude-x", base_url=u)
        turn = lambda *e, why: sse({"type": "message_start", "message": {"role": "assistant"}}, *e,                    # noqa: E731
                                   {"type": "message_delta", "delta": {"stop_reason": why}}, {"type": "message_stop"})
        s, server = self.through(make, turn(
            {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "im"}},
            {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t1", "name": "list_files", "input": {}}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"dep'}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": 'th": 1}'}}, why="tool_use"),
            turn({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                 {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Oldu."}}, why="end_turn"))
        back = server.bodies[1]["messages"][1]["content"]
        self.assertEqual((back[0]["signature"], back[1]["input"]), ("im", {"depth": 1}))
        self.assertEqual(self.last(s, "assistant")["text"], "Oldu.")

    def test_responses(self):
        s, _server = self.through(lambda a, u: a.AstraBrain("k", "gpt-x", base_url=u), sse(
            {"type": "response.output_text.delta", "delta": "Se"}, {"type": "response.output_text.delta", "delta": "lam"},
            {"type": "response.completed", "response": {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "Selam"}]}]}}))
        self.assertEqual(self.last(s, "assistant")["text"], "Selam")

    def test_a_cut_answer_is_not_taken_for_a_whole_one(self):
        s, _server = self.through(lambda a, u: a.OpenAIBrain(u, "k", "m", "yerel"), sse({"choices": [{"delta": {"content": "yarım"}}]}), delay=0.2)
        self.assertEqual([i["kind"] for i in s.items], ["user", "end", "error"])
        self.assertIn("drop", [k for k, _d in self.events])

    def test_every_request_says_who_asks_and_a_closed_model_goes_to_the_back(self):
        """A nameless Python-urllib is turned away with 403 by servers behind Cloudflare."""
        ok = sse({"choices": [{"delta": {"content": "Oldu."}, "finish_reason": "stop"}]}, done=True)
        server = Server(self, (403, "text/plain", "error code: 1010"), (404, "application/json", '{"error": {"code": 404}}'), ok)
        s = self.session()
        s._brains = lambda: [s._agent.OpenAIBrain(server.url, "gizli", m, "FREE groq") for m in ("a", "b", "c")]
        self.talk(s, "yaz")
        self.assertEqual(server.agents, [friday_agent.AGENT_NAME] * 3)
        self.assertEqual(self.last(s, "assistant")["text"], "Oldu.")
        self.assertEqual([b.name for b in s._pool()], ["FREE groq (c)", "FREE groq (a)", "FREE groq (b)"])
        said = " ".join(i["text"] for i in s.items if i["kind"] == "notice")
        self.assertIn("(403)", said)
        self.assertIn("hesabına kapalı", said)
        with self.assertRaises(friday_agent.BrainError):                          # the plain way too
            other = Server(self, (403, "text/plain", "x"))
            try:
                friday_agent._http_json(other.url, {}, {})
            finally:
                self.assertEqual(other.agents, [friday_agent.AGENT_NAME])

    def test_why_a_model_did_not_answer_in_plain_words(self):
        for said, word in (('503 {\n "error": {"code": 503}}', "yoğun"), ("404 {}", "kapalı"), ("429 quota", "sınırı"), ("FREE groq (a) API 403", "reddetti"),
                           ("FREE freellmapi (auto) API bağlantı hatası", "FreeLLMAPI"), ("The read operation timed out", "süresinde")):
            why, rest = engine.wire.trouble(said)
            self.assertIn(word, why)
            self.assertNotIn("{", why)
            self.assertGreater(rest, 0)
        self.assertIn("(403, model_not_allowed)", engine.wire.trouble("FREE x (m) API 403 (model_not_allowed)")[0])
        server = Server(self, (403, "application/json", '{"error": {"message": "key sk-gizli123 no", "code": "model_not_allowed"}}'))
        with self.assertRaises(friday_agent.BrainError) as got:
            friday_agent.OpenAIBrain(server.url, "k", "m", "FREE x").turn([{"role": "user", "text": "a"}])
        self.assertEqual(str(got.exception), "FREE x (m) API 403 (model_not_allowed)")          # never the sentence, it may carry a key
        self.assertEqual(engine.wire.trouble("model qwen 404 biçimsiz yanıt")[1], 0)      # a number inside a sentence is not a code
        self.assertFalse(engine.wire.sees("FREE groq (openai/gpt-oss-120b)"))

    def test_a_short_quota_is_waited_for_and_changes_are_told_in_one_line(self):
        ok = sse({"choices": [{"delta": {"content": "Oldu."}, "finish_reason": "stop"}]}, done=True)
        quota = (429, "application/json", '{"error": {"message": "Rate limit reached. Please try again in 450ms.", "code": "rate_limit_exceeded"}}')
        server = Server(self, quota, ok)
        s = self.session()
        s._brains = lambda: [s._agent.OpenAIBrain(server.url, "k", m, "FREE groq") for m in ("a", "b")]
        self.talk(s, "yaz")
        self.assertEqual([b["model"] for b in server.bodies], ["a", "a"])                # the same model goes on, nothing is said
        self.assertNotIn("notice", [i["kind"] for i in s.items])
        cut = sse({"choices": [{"delta": {"content": "yarı"}, "finish_reason": "length"}]}, done=True)
        server = Server(self, cut, (413, "application/json", "{}"), ok)
        s = self.session()
        s._brains = lambda: [s._agent.OpenAIBrain(server.url, "k", m, "FREE cloudflare") for m in ("@cf/openai/x", "b", "c")]
        self.talk(s, "yaz")
        self.assertEqual([i["text"] for i in s.items if i["kind"] == "notice"],
                         ["x (cloudflare): yanıtı yarıda kesildi. b (cloudflare): iş bu ücretsiz modele büyük geldi (413). c (cloudflare) ile sürüyor."])
        self.assertEqual([b.get("max_tokens") for b in server.bodies], [16384, None, None])

    def test_groqs_words_for_how_long(self):
        for said, want in (("Please try again in 7.66s.", 7.66), ("try again in 1m2.5s", 62.5), ("try again in 15m", 900), ("try again in 1h2m3s", 3723),
                           ("try again in 450ms", 1), ("try again in a while", 0), ("retry in 8s", 8)):
            self.assertAlmostEqual(friday_agent._retry_after(said), want, msg=said)

    def test_a_server_that_cannot_stream(self):
        whole = (200, "application/json", json.dumps({"choices": [{"message": {"content": "Bütün."}}]}))
        s, server = self.through(lambda a, u: a.OpenAIBrain(u, "k", "m", "yerel"), (400, "application/json", '{"error": "stream not supported"}'), whole)
        self.assertNotIn("stream", server.bodies[1])
        self.assertEqual(self.last(s, "assistant")["text"], "Bütün.")

    def test_stop_in_the_middle_of_words(self):
        server = Server(self, sse(*({"choices": [{"delta": {"content": f"{i} "}}]} for i in range(200))), delay=0.05)
        s = self.session()
        s._brains = lambda: [s._agent.OpenAIBrain(server.url, "k", "m", "yerel")]
        threading.Timer(1, s.stop).start()
        self.talk(s, "say")
        said = self.last(s, "assistant")
        self.assertTrue(said["cut"] and not said["live"] and said["text"].startswith("0 1"))

    def test_picture_reaches_a_model_that_sees_in_its_own_form(self):
        pic = self.dir.parent / "ekran.png"
        pic.write_bytes(png())
        s, server = self.through(lambda a, u: a.OpenAIBrain(u, "k", "gpt-5-x", "yerel"), sse({"choices": [{"delta": {"content": "Kırmızı."}, "finish_reason": "stop"}]}, done=True),
                                 files=[pic], text="bu ne")
        parts = server.bodies[0]["messages"][1]["content"]
        self.assertTrue(any(p["type"] == "image_url" and p["image_url"]["url"].startswith("data:image/jpeg;base64,") for p in parts))
        self.assertIn("bu ne", parts[0]["text"])
        self.assertEqual(self.last(s, "user")["files"][0]["name"], "ekran.png")

    def test_every_form_of_picture(self):
        mark = "bak [[gorsel:0123456789]]"
        look = lambda _i: ("image/jpeg", b"x")                                      # noqa: E731
        g = wire.with_pictures("u/m:generateContent", {"contents": [{"role": "user", "parts": [{"text": mark}]}]}, look)
        self.assertIn("inlineData", g["contents"][0]["parts"][1])
        r = wire.with_pictures("u/responses", {"input": [{"role": "user", "content": mark}]}, look)
        self.assertEqual(r["input"][0]["content"][1]["type"], "input_image")
        c = wire.with_pictures("u/messages", {"messages": [{"role": "user", "content": [{"type": "text", "text": mark}]}]}, look)
        self.assertEqual(c["messages"][0]["content"][1]["type"], "image")
        t = wire.with_pictures("u/chat/completions", {"messages": [{"role": "user", "content": mark}]}, lambda _i: "(kırmızı)")
        self.assertEqual(t["messages"][0]["content"], "bak \n(kırmızı)")


class Brought(Desk):
    def test_a_blind_model_gets_the_words_of_one_that_sees(self):
        pic = self.dir.parent / "p.png"
        pic.write_bytes(png())
        blind, eyes = Brain([("Anladım.", [], None)], "NVIDIA (glm)"), Brain([("kırmızı bir kare", [], None)], "Gemini (x)")
        s = self.session(brains=[blind, eyes])
        got = s.attach(pic)
        self.idle.clear()
        s.send("", [got["id"]])
        self.assertTrue(self.idle.wait(10))
        self.assertEqual(s.files[got["id"]]["about"], "kırmızı bir kare")
        self.assertIn("kırmızı bir kare", s._look(got["id"]))
        self.assertEqual(self.last(s, "assistant")["text"], "Anladım.")

    def test_a_second_model_reads_a_larger_change_once(self):
        big = "".join(f"satır {i}\n" for i in range(30))
        for said, turns in (("- 3. satır yanlış", 3), ("SORUN YOK.", 2), (friday_agent.BrainError("503"), 2)):
            with self.subTest(said):
                (self.dir / "a.txt").unlink(missing_ok=True)
                writer = Brain([("", [call("write_file", path="a.txt", content=big)], None), ("Yazdım.", [], None), ("Düzelttim.", [], None)], "yazan")
                reader = Brain([said if isinstance(said, Exception) else (said, [], None)], "okuyan")
                s = self.session(brains=[writer, reader])
                s._agent = engine.load_agent()
                s._agent.BrainError = friday_agent.BrainError
                self.talk(s, "yaz")
                self.assertEqual((len(writer.seen), len(reader.seen)), (turns, 1))
                self.assertIn("satır 29", reader.seen[0][0]["text"])

    def test_a_long_file_is_read_in_parts_and_a_picture_goes_into_the_project(self):
        long, pic = self.dir.parent / "uzun.txt", self.dir.parent / "logo.png"
        long.write_text("a" * 13_000 + "SON", encoding="utf-8")
        pic.write_bytes(png())
        s = self.session(lambda h: ("", [call("read_attachment", id=ids[0], start=12_000), call("save_attachment", id=ids[1], path="img/logo.png")], None), ("Oldu.", [], None))
        ids = [s.attach(long)["id"], s.attach(pic)["id"]]
        self.idle.clear()
        s.send("bunları kullan", ids)
        self.assertTrue(self.idle.wait(10))
        self.assertNotIn("SON", self.brain.seen[0][0]["text"])
        self.assertIn("SON", self.brain.seen[1][-2]["result"])
        self.assertEqual((self.dir / "img" / "logo.png").read_bytes(), png())
        s.undo(self.last(s, "end")["id"])
        self.assertFalse((self.dir / "img" / "logo.png").exists())
        again = engine.Session.load(s.store / f"{s.id}.json")
        self.assertEqual(set(again.files), set(ids))

    def test_what_cannot_be_read_is_said(self):
        bad = self.dir.parent / "x.bin"
        bad.write_bytes(b"\0\1\2" * 50)
        s = self.session()
        with self.assertRaises(extras.CannotRead):
            s.attach(bad)
        broken = self.dir.parent / "y.png"
        broken.write_bytes(b"not a picture")
        with self.assertRaises(extras.CannotRead):
            s.attach(broken)
        self.assertEqual(list(s._room().iterdir()), [])

    def test_skills_are_added_chosen_switched_and_kept_inside_their_folder(self):
        s = self.session(("Tamam.", [], None), ("Tamam.", [], None))
        pack = self.dir.parent / "p.skill"
        with zipfile.ZipFile(pack, "w") as z:
            z.writestr("mimar/SKILL.md", "---\nname: Mimar Kod\ndescription: Çizim kodu yazar\n---\nHer ölçüyü metre yaz.")
            z.writestr("mimar/ek.md", "yan dosya")
        self.assertEqual(s.skills.add(pack), "mimar-kod")
        self.assertEqual(s.skills.side_file("mimar-kod", "ek.md"), "yan dosya")
        self.assertEqual(s.skills.side_file("mimar-kod", "../../kayit/x"), "")
        self.talk(s, "/mimar-kod duvar çiz")
        self.assertIn("Her ölçüyü metre yaz.", self.brain.seen[0][0]["text"])
        self.assertIn("mimar-kod: Çizim kodu yazar", s._prompt())
        s.skills.switch("mimar-kod", False)
        self.assertNotIn("mimar-kod", s._prompt())
        self.talk(s, "/mimar-kod duvar çiz")
        self.assertEqual(self.brain.seen[1][-1]["text"], "/mimar-kod duvar çiz")
        evil = self.dir.parent / "e.zip"
        with zipfile.ZipFile(evil, "w") as z:
            z.writestr("SKILL.md", "x")
            z.writestr("../kacak.txt", "x")
        with self.assertRaises(extras.CannotRead):
            s.skills.add(evil)
        self.assertFalse((s.skills.room / "kacak.txt").exists())

    def test_a_connected_tool_is_asked_and_not_used_after_no(self):
        for choice, times in (("no", 0), ("yes", 1)):
            with mock.patch.object(extras, "connections", return_value=[{"kind": "mcp", "name": "x", "tools": 1}]), \
                    mock.patch.object(extras, "use_tool", return_value="gitti") as used, mock.patch.object(extras, "looks_only", return_value=False):
                s = self.session(("", [{"id": "u", "name": "use_connected_tool", "args": {"name": "mcp:x/gonder", "arguments": '{"a": 1}'}}], None), ("Bitti.", [], None), choose=choice)      # full power too
                self.talk(s, "gönder")
                self.assertEqual(used.call_count, times)

    def test_connections_only_appear_when_there_are_any(self):
        with mock.patch.object(extras, "connections", return_value=[]):
            s = self.session(("Tamam.", [], None))
            self.talk(s, "selam")
            self.assertNotIn("use_connected_tool", [t["name"] for t in s._agent.TOOLS])

    def test_git_saves_when_approved_and_never_destroys(self):
        git = lambda *a: subprocess.run(["git", *a], cwd=self.dir, capture_output=True, text=True, encoding="utf-8")              # noqa: E731
        git("init")
        git("config", "user.email", "a@b.c")
        git("config", "user.name", "a")
        (self.dir / "a.txt").write_text("1")
        s = self.session(("", [call("run", command='git add a.txt && git commit -m "ilk kayıt"'), call("run", command="git push --force"),
                               call("run", command="git reset --hard"), call("run", command="git checkout a.txt")], None), ("Oldu.", [], None), mode=engine.EDITS, choose="yes")
        self.talk(s, "kaydet")
        self.assertIn("ilk kayıt", git("log", "--oneline").stdout)
        self.assertEqual([i["status"] for i in s.items if i["kind"] == "tool"], ["ok", "fail", "fail", "fail"])

    def test_push_is_asked_even_with_full_power(self):
        s = self.session(("", [call("run", command="git push")], None), ("Peki.", [], None), choose="no")
        self.talk(s, "yolla")
        self.assertEqual(self.last(s, "tool")["status"], "no")

    def test_git_forms(self):
        for bad in ("push -f", "push origin +main", "push origin :main", "branch -D x", "restore a.txt", "stash clear", "-c x=y status", "clean -fd",
                    "fetch --upload-pack=x", "diff --output=x", "checkout main", "rebase x", "remote add a b"):
            self.assertTrue(engine.git_problem(["git", *bad.split()]), bad)
        for good in ("add .", "commit -m x", "push -u origin dal", "switch -c dal", "checkout -b dal", "pull", "status", "log --oneline -5", "stash", "restore --staged a"):
            self.assertEqual(engine.git_problem(["git", *good.split()]), "", good)

    def test_the_same_folder_gives_the_same_conversation(self):
        a = hub.for_folder(self.dir, self.store)
        self.addCleanup(hub.forget, a.id)
        self.assertIs(hub.for_folder(self.dir, self.store), a)


if __name__ == "__main__":
    unittest.main()
