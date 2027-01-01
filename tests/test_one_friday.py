"""One FRIDAY, one voice, one goodbye (30.12.2026: five answers to one question, and a voice that went on after she was closed)."""
import asyncio
import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from collections import deque
from pathlib import Path
from unittest import mock

from tests._main_import import load_main

ROOT = Path(__file__).resolve().parent.parent

# What main.py does with core/one_friday.py, without the window. argv: the mood, then how long an unanswered call waits.
MAIN = """
import sys, time
sys.path.insert(0, {root!r})
from core import one_friday as o
o.ANSWER = float(sys.argv[2])
if not o.enter({folder!r}):
    print("GONE", flush=True); raise SystemExit
print("HERE", flush=True)
mood = sys.argv[1]
if mood != "opening":
    o.stage("open")
end = time.time() + 40
while time.time() < end:
    time.sleep(.05)
    if mood == "well" and o.called():
        print("CALLED", flush=True)
    if mood == "closing":
        o.stage("closing"); time.sleep(1.2); break
"""


class Processes(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        (self.dir / "main.py").write_text(MAIN.format(root=str(ROOT), folder=str(self.dir)), encoding="utf-8")
        self.env = {**os.environ, "LOCALAPPDATA": str(self.dir / "veri"), "XDG_DATA_HOME": str(self.dir / "veri"), "PYTHONIOENCODING": "utf-8"}

    def start(self, mood="well", wait=20):
        p = subprocess.Popen([sys.executable, "main.py", mood, str(wait)], cwd=self.dir, env=self.env, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        return p

    def test_five_starts_leave_one_and_it_comes_forward(self):
        first = self.start()
        self.assertEqual(first.stdout.readline().strip(), "HERE")
        for p in [self.start() for _ in range(4)]:
            self.assertEqual(p.stdout.readline().strip(), "GONE")
        self.assertEqual(first.stdout.readline().strip(), "CALLED")
        self.assertIsNone(first.poll())

    def test_two_starts_asking_in_the_same_moment_open_no_second_one(self):
        """Windows gives a file to one program at a time: the refused one took it for a broken disk and opened beside the first."""
        from core import one_friday as o
        call = self.dir / "goster"
        call.write_text("1", encoding="utf-8")
        real = Path.write_text

        def refused(path, *a, **k):
            if path == call:
                raise PermissionError(13, "being used by another process")
            return real(path, *a, **k)
        with mock.patch.object(o, "_call", lambda: call), mock.patch.object(o, "_state", lambda: self.dir / "durum.json"), mock.patch.object(o, "_take", return_value=False), \
                mock.patch.object(Path, "write_text", refused), mock.patch.object(o, "_holder", return_value={"stage": "opening", "at": time.time()}):
            self.assertFalse(o.enter(self.dir))
        with mock.patch.object(o, "_take", side_effect=OSError(30, "read-only")):              # a disk that cannot be written to still keeps nobody out
            self.assertTrue(o.enter(self.dir))

    def test_a_double_click_while_it_opens_waits_for_no_answer(self):
        first = self.start("opening")
        first.stdout.readline()
        at = time.monotonic()
        self.assertEqual(self.start().stdout.readline().strip(), "GONE")
        self.assertLess(time.monotonic() - at, 10)

    def test_one_that_is_closing_is_waited_for(self):
        first = self.start("closing")
        first.stdout.readline()
        self.assertEqual(self.start().stdout.readline().strip(), "HERE")
        self.assertEqual(first.wait(5), 0)

    def test_one_that_hangs_gives_its_place(self):
        first = self.start("hung")
        first.stdout.readline()
        second = self.start("well", 1)
        self.assertIn("cevap vermiyor", second.stdout.readline())
        self.assertEqual(second.stdout.readline().strip(), "HERE")
        self.assertIsNotNone(first.wait(5))

    def test_old_ones_without_the_lock_are_ended_and_nothing_else(self):
        (self.dir / "eski").mkdir()
        for name in ("main.py", "baska.py"):
            (self.dir / "eski" / name).write_text("import time\nprint('x', flush=True)\ntime.sleep(40)", encoding="utf-8")
        old, other = (subprocess.Popen([sys.executable, n], cwd=self.dir / "eski", stdout=subprocess.PIPE) for n in ("main.py", "baska.py"))
        for p in (old, other):
            self.addCleanup(lambda p=p: (p.kill(), p.wait(), p.stdout.close()))
            p.stdout.readline()
        time.sleep(.1)
        code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); from core import one_friday as o; print(o.enter('.'), o.end_the_others({str(self.dir / 'eski')!r}))"
        got = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True, timeout=60)
        entered, ended = got.stdout.strip().splitlines()[-1].split()
        self.assertEqual(entered, "True", got.stderr)
        self.assertGreaterEqual(int(ended), 1)
        self.assertIsNotNone(old.wait(5))
        self.assertIsNone(other.poll())


class OneMouth(unittest.TestCase):
    def live(self, main, **more):
        sent = []

        class Session:
            async def send_client_content(self, turns, turn_complete):
                sent.append(turns["parts"][0]["text"])
        live = types.SimpleNamespace(
            _say_queue=deque(), _last_said_at=float("-inf"), _is_speaking=False, _speaking_lock=threading.Lock(), audio_in_queue=None,
            session=Session(), _last_user_speech=-100.0, _outbox=[], _loop=object(), _leaving=False, _turn_open=0.0, _awake=True, ui=mock.Mock(),
            _hold_for_later=lambda _t: False, _SAY_GAP=0.3, _SAY_CALM=2.5, _SAY_MAX_WAIT=60.0, _TURN_LIMIT=60.0)
        for name in ("plugin_say", "_calm_for_say", "_drain_say", "_flush_outbox", "leave", "wake"):
            setattr(live, name, types.MethodType(getattr(main.FridayLive, name), live))
        for k, v in more.items():
            setattr(live, k, v)
        return live, sent

    def drain(self, live, seconds):
        async def go():
            task = asyncio.create_task(live._drain_say())
            await asyncio.sleep(seconds)
            task.cancel()
        asyncio.run(go())

    def test_five_notes_are_one_reply(self):
        main = load_main()
        live, sent = self.live(main)
        for note in ("bir", "iki", "üç", "dört", "beş", "beş"):
            live.plugin_say(note)
        self.drain(live, 1.0)
        self.assertEqual(len(sent), 1)
        self.assertTrue(all(sent[0].count(f") {n}") == 1 for n in ("bir", "iki", "üç", "dört", "beş")), sent)

    def test_what_waited_for_the_line_is_one_reply(self):
        main = load_main()
        live, sent = self.live(main, _outbox=["a", "b", "c"])
        asyncio.run(live._flush_outbox())
        self.assertEqual((len(sent), live._outbox), (1, []))

    def test_a_line_that_breaks_again_loses_nothing(self):
        main = load_main()
        live, _sent = self.live(main, _outbox=["a", "b"])
        live.session.send_client_content = mock.AsyncMock(side_effect=ConnectionError)
        asyncio.run(live._flush_outbox())
        self.assertEqual(live._outbox, ["a", "b"])

    def test_a_note_waits_until_the_question_is_answered(self):
        main = load_main()
        live, sent = self.live(main, _turn_open=time.monotonic())
        live.plugin_say("indirme bitti")
        self.drain(live, 0.7)
        self.assertEqual(sent, [])
        live._turn_open = 0.0
        self.drain(live, 0.7)
        self.assertEqual(sent, ["indirme bitti"])

    def test_after_the_goodbye_not_a_word(self):
        main = load_main()
        live, sent = self.live(main, interrupt=mock.Mock(), _sky_leave=mock.Mock())
        live.plugin_say("yarım kalan")
        with mock.patch("core.whatsapp_call.leave") as hush:
            live.leave()
            live.leave()
            live._silenced.join(5)
        live.interrupt.assert_called_once_with()
        hush.assert_called_once_with()
        live.plugin_say("geç gelen")
        live.wake()
        self.drain(live, 0.6)
        self.assertEqual((sent, live._awake), ([], False))

    def test_sound_that_still_arrives_is_not_played(self):
        main = load_main()

        async def go(leaving):
            queue = asyncio.Queue()
            live = types.SimpleNamespace(audio_in_queue=queue, _awake=True, _interrupted=False, _playback_epoch=0, _leaving=leaving)
            await main.FridayLive._queue_playback_audio(live, b"\0" * 4800)
            return queue.qsize()
        self.assertEqual([asyncio.run(go(x)) for x in (False, True)], [2, 0])

    def test_everything_volunteered_goes_through_the_queue(self):
        """A turn sent past the queue is a second voice. Those left are the owner's own words, the picture he asked about and the opening greeting."""
        import ast
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        live = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "FridayLive")
        direct = {f.name for f in live.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for n in ast.walk(f) if isinstance(n, ast.Attribute) and n.attr == "send_client_content"}
        self.assertEqual(direct, {"_drain_say", "_flush_outbox", "_owner_wrote", "_flush_pending_vision", "_process_remote_commands",
                                  "_send_startup_briefing", "_tell_the_news", "_begin_conversation", "_join_devices"})
        asks = {f.name for f in live.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                for n in ast.walk(f) if isinstance(n, ast.Attribute) and n.attr == "_owner_wrote"}
        self.assertEqual(asks, {"_on_text_command"})                     # his own words, nothing she came up with


class WhileAToolWorks(unittest.TestCase):
    """The question asked again while the first one is still being worked on."""

    def run_script(self, script, tool=0.3, change=False):
        from google.genai import types as t
        main = load_main()
        ran, sent, told, heard = [], [], [], []

        class Session:
            async def receive(self):
                for wait, message in script(t):
                    await asyncio.sleep(wait)
                    yield message
                await asyncio.sleep(1.0)
                raise EOFError

            async def send_tool_response(self, function_responses):
                sent.extend((r.id, r.response["result"]) for r in function_responses)
        live = main.FridayLive.__new__(main.FridayLive)

        async def execute(fc):
            ran.append(fc.id)
            await asyncio.sleep(tool)
            return t.FunctionResponse(id=fc.id, name=fc.name, response={"result": "18 derece"})
        live.ui, live.session = mock.Mock(muted=False), Session()
        live.__dict__.update(_awake=True, _say_queue=deque(), _outbox=[], _loop=object(), _is_speaking=False, _yield_voice=False, _session_log=[],
                             _speaking_lock=threading.Lock(), audio_in_queue=asyncio.Queue(), _turn_done_event=None, _interrupted=False, _pending_vision=None,
                             _vision_close_pending=False, _resume_handle=None, _asst_name="FRIDAY", _execute_tool=execute, _last_out_logged="",
                             _visemes=mock.Mock(), _playback_epoch=0, _play_cursor=0.0, _late_result=lambda n, r: told.append(r),
                             _persist_turn=lambda *_a: None, _hear_hold=lambda _t: "", _whatsapp_order=lambda _t: False)
        live._hear_correction = heard.append
        with self.assertRaises(EOFError), mock.patch("core.intent.is_read_only", return_value=not change), mock.patch("traceback.print_exc"):
            asyncio.run(live._receive_audio())
        return ran, sent, told, heard

    @staticmethod
    def call(t, ident, place="Girne"):
        return t.LiveServerMessage(tool_call=t.LiveServerToolCall(function_calls=[t.FunctionCall(id=ident, name="weather", args={"city": place})]))

    @staticmethod
    def off(t, ident):
        return t.LiveServerMessage(tool_call_cancellation=t.LiveServerToolCallCancellation(ids=[ident]))

    def test_five_times_the_same_question_is_one_run_and_one_answer(self):
        def script(t):
            for n in range(5):
                yield 0.02, self.call(t, f"k{n}")
                if n < 4:
                    yield 0.02, self.off(t, f"k{n}")
        ran, sent, told, _ = self.run_script(script, tool=0.8)      # still at work when the fifth arrives, on a slow computer too
        self.assertEqual((ran, sent, told), (["k0"], [("k4", "18 derece")], []))

    def test_what_was_changed_is_told_even_when_the_question_is_over(self):
        def script(t):
            yield 0.02, self.call(t, "k0")
            yield 0.02, self.off(t, "k0")
        self.assertEqual(self.run_script(script, change=True)[1:3], ([], ["18 derece"]))
        self.assertEqual(self.run_script(script)[1:3], ([], []))

    def test_a_line_made_again_under_a_tool_keeps_its_result(self):
        from google.genai import types as t
        main = load_main()
        live, told = main.FridayLive.__new__(main.FridayLive), []
        old = mock.Mock(send_tool_response=mock.AsyncMock())

        async def execute(fc):
            live.session = mock.Mock()                       # the reconnect
            return t.FunctionResponse(id=fc.id, name=fc.name, response={"result": "kaydedildi"})
        live.ui, live.session, live._execute_tool, live._late_result = mock.Mock(), old, execute, lambda _n, r: told.append(r)
        with mock.patch("core.intent.is_read_only", return_value=False):
            asyncio.run(live._answer_calls(old, [t.FunctionCall(id="1", name="file_controller", args={})]))
        self.assertEqual(told, ["kaydedildi"])
        old.send_tool_response.assert_not_called()

    def test_she_hears_while_a_tool_works(self):
        def script(t):
            yield 0.02, self.call(t, "k0")
            yield 0.02, t.LiveServerMessage(server_content=t.LiveServerContent(input_transcription=t.Transcription(text="dur bir dakika")))
            yield 0.02, t.LiveServerMessage(server_content=t.LiveServerContent(turn_complete=True))
        _ran, sent, _told, heard = self.run_script(script)
        self.assertEqual((heard, len(sent)), (["dur bir dakika"], 1))


class TheWindow(unittest.TestCase):
    def test_closing_says_so_before_it_fades_and_ends_the_program_after(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.window import MainWindow
        w, told = MainWindow(), []
        w._film.stop = mock.Mock()
        w.leaving.connect(lambda: told.append("leaving"))
        w.gone.connect(lambda: told.append("gone"))
        w.show()
        with mock.patch.object(QApplication, "platformName", return_value="windows"):
            w.close()
            self.assertEqual(told, ["leaving"])
            w._film.stop.assert_called()
            end = time.monotonic() + 5
            while "gone" not in told and time.monotonic() < end:
                app.processEvents()
                time.sleep(.01)
        self.assertEqual(told[-1], "gone")


if __name__ == "__main__":
    unittest.main()
