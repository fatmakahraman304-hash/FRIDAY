"""'Acil dur': what is heard as one, what is held, who may lift it, and that held work goes on afterwards."""
import collections
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core import confirm, hold
from core.trials import _kit


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        for p in (patch.object(hold, "_path", lambda: self.tmp / "hold.json"), patch.object(hold, "_state", None)):
            p.start()
            self.addCleanup(p.stop)
        from plugins import web_agent
        self.addCleanup(web_agent._stop.clear)                 # nothing may stay stopped for the next test


class Words(Base):
    def test_only_the_whole_sentence_counts(self):
        for said in ("Acil dur!", "Friday, acil dur.", "Her şeyi durdur Friday", "HER ŞEYİ DURDUR"):
            with self.subTest(said):
                self.assertEqual(hold.hear(said), "held")
                self.assertEqual(hold.hear("Tamam, çalışmaya devam et."), "released")
        for said in ("Acil durum çantası hazırla", "dur", "acil durdurma düğmesi nasıl çalışır", "ona acil dur dedim", "müziği durdur"):
            self.assertEqual((hold.hear(said), hold.on()), ("", False), said)

    def test_nothing_else_lifts_it_and_a_restart_does_not(self):
        hold.hear("acil dur")
        for said in ("tamam", "evet", "devam", "dosyayı sil"):
            self.assertEqual(hold.hear(said), "")
        hold._state = None                                         # FRIDAY closed and opened
        self.assertTrue(hold.on())
        _kit.use("job_control", {"action": "release"})
        _kit.use("job_control", {"action": "resume"})
        self.assertTrue(hold.on())


class Held(Base):
    def test_changing_is_refused_looking_is_not(self):
        with patch("plugins.todo_list.run", return_value="x"):
            hold.hear("acil dur")
            self.assertTrue(_kit.use("todo_list", {"action": "add", "text": "a"}).startswith("NOT EXECUTED"))
            self.assertFalse(_kit.use("todo_list", {"action": "list"}).startswith("NOT EXECUTED"))

    def test_the_question_on_the_screen_becomes_a_no_and_none_is_asked_after(self):
        ran, hidden = [], []
        with patch.object(confirm, "_show_cb", lambda *_a: None), patch.object(confirm, "_hide_cb", lambda: hidden.append(1)), \
                patch("core.full_authority.allows", return_value=False):
            confirm.request("send_message", "Gönderilsin mi?", "", lambda: ran.append(1) or "")
            token = confirm._pending.token
            self.assertIn("ekrandaki soru (hayır sayıldı)", hold.engage())
            confirm.resolve(True, token)
            with patch("core.full_authority.allows", return_value=True):
                self.assertTrue(confirm.request("send_message", "Bir daha?", "", lambda: ran.append(2) or "").startswith("NOT EXECUTED"))
        time.sleep(.05)
        self.assertEqual((ran, hidden, confirm.pending_title()), ([], [1], ""))

    def test_a_routine_still_reminds_but_does_no_work(self):
        from core.routines.engine import RoutineEngine
        said, did = [], []

        class Host:
            def say(self, t):
                said.append(t)

            def prompt(self, t):
                did.append(t)

            def __getattr__(self, _n):
                return lambda *_a, **_k: None
        eng = RoutineEngine(self.tmp / "r.json", Host())
        hold.hear("acil dur")
        for kind in ("say", "prompt"):
            eng._fire({"id": kind, "name": kind, "kind": kind, "text": "ilaç", "trigger": {"type": "idle"}})
        self.assertEqual((said, did), (["ilaç"], []))

    def test_home_timers_wait(self):
        from plugins import smart_home
        with patch.object(smart_home, "_load_timers", return_value=[{"at": 1, "params": {"action": "on"}}]), patch.object(smart_home, "_save_timers") as save:
            hold.hear("acil dur")
            self.assertEqual((smart_home.run_due_timers(), save.called), ([], False))


class Conversation(Base):
    def live(self, said=""):
        from types import SimpleNamespace
        from unittest.mock import Mock

        from tests._main_import import load_main
        main = load_main()
        me = SimpleNamespace(ui=Mock(), _engine_mode=lambda: "live", _session_realtime=False, _last_user_text=said, _last_user_at=time.monotonic(),
                             ran=[], _hud_card=Mock(), _bring_to_front=Mock(), _cleaned_args=lambda _n, a: dict(a or {}), _not_used=lambda *_a: "")
        me._hear_hold = lambda t: main.FridayLive._hear_hold(me, t)

        async def inner(fc):
            me.ran.append(fc.name)
            raise RuntimeError("çalıştı")
        me._execute_tool_inner = inner
        return main.FridayLive, me

    def test_written_it_goes_no_further_and_says_so_on_the_screen(self):
        cls, me = self.live()
        cls._on_text_command(me, "Acil dur")
        self.assertTrue(hold.on())
        self.assertIn("ACİL DUR", me.ui.write_log.call_args[0][0])
        cls._on_text_command(me, "çalışmaya devam et")
        self.assertFalse(hold.on())

    def test_spoken_it_counts_before_the_tool_of_the_same_sentence_runs(self):
        import asyncio
        from types import SimpleNamespace
        cls, me = self.live("Friday acil dur")
        got = asyncio.run(cls._execute_tool(me, SimpleNamespace(name="open_app", args={"app_name": "x"}, id="1")))
        self.assertTrue(got.response["result"].startswith("NOT EXECUTED"))
        self.assertEqual((me.ran, hold.on()), ([], True))
        cls, me = self.live("spotify aç")
        hold.release()
        with self.assertRaises(RuntimeError):
            asyncio.run(cls._execute_tool(me, SimpleNamespace(name="open_app", args={"app_name": "x"}, id="1")))
        self.assertEqual(me.ran, ["open_app"])


class Tasks(Base):
    def test_a_background_task_stops_and_goes_on_from_there(self):
        from core.tasks.engine import TaskEngine
        asked, used, go = [], [], threading.Event()

        class Tools:
            has_web = False

            def declarations(self):
                return []

            def execute(self, *_a, **_k):
                used.append(hold.on())
                return "tamam"

        def ask(*_a, **_k):
            asked.append(1)
            go.wait(5)
            return {"text": "", "calls": [{"id": "1", "name": "bak", "args": {}}]} if len(asked) == 1 else {"text": "Bitti: sonuç bu.", "calls": []}
        eng = TaskEngine(self.tmp / "t", self.tmp / "r", [], ask_fn=ask, tools_factory=lambda *_a: Tools(), tick=.02, context_fn=lambda: collections.defaultdict(str))
        self.addCleanup(eng.close)
        got = eng.start("bir şey araştır")
        tid = got["id"] if isinstance(got, dict) else got

        def until(what):
            end = time.monotonic() + 8
            while not what() and time.monotonic() < end:
                time.sleep(.02)
            return what()
        self.assertTrue(until(lambda: asked))
        with patch("core.tasks.desktop.engine", return_value=eng):
            hold.hear("acil dur")
            go.set()
            until(lambda: not any(w.is_alive() for w in eng._workers.values()))
            time.sleep(.3)
            self.assertEqual((len(asked), used, eng.get(tid)["status"]), (1, [], "running"))
            hold.hear("çalışmaya devam et")
            self.assertTrue(until(lambda: eng.get(tid)["status"] == "done"), eng.get(tid))
            self.assertNotIn(True, used)
            self.assertEqual(int(eng.get(tid).get("attempts") or 0), 0)


if __name__ == "__main__":
    unittest.main()
