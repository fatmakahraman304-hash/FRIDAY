"""'Acil dur' has to reach whatever works on by itself. Found 2026-12-23 by listing every background worker: the projector agent
went on pressing, a talk with another AI went on writing, and after a restart the interrupted coding job started again."""
import threading
import types
import unittest
from unittest import mock

from core import hold


class Held(unittest.TestCase):
    def setUp(self):
        self.held = False
        for p in (mock.patch.object(hold, "on", lambda: self.held), mock.patch.object(hold, "_set", lambda v, why="": setattr(self, "held", v)),
                  mock.patch("core.jobs.cancel", return_value=[]), mock.patch("core.tasks.desktop.engine", return_value=None),
                  mock.patch("actions.dev_agent.request_code_agent_cancel", return_value=False), mock.patch("core.mcp_client.close_all")):
            p.start()
            self.addCleanup(p.stop)
        from plugins import web_agent
        self.addCleanup(web_agent._stop.clear)                 # nothing may stay stopped for the next test

    def projector(self, decide):
        from core import projector_agent as pa
        agent = pa.ProjectorAgent("YouTube'u aç", look=lambda: (b"x", "image/png"), decide=decide, adb=mock.MagicMock(), settle=lambda: None)
        agent.pressed = []
        agent._pointer_visible = lambda _v: None
        agent._do = lambda n, action, d, thought: agent.pressed.append(action) or types.SimpleNamespace(n=n, action=action, detail="", ok=True, note="")
        return agent

    def test_the_projector_agent_stops_before_the_next_press(self):
        agent = self.projector(None)

        def decide(*_a):
            if agent.pressed:
                self.held = True                       # said while the model was thinking about the second press
            return {"action": "keys", "keys": ["back"], "thought": ""}
        agent.decide = decide
        got = agent.run()
        self.assertEqual(got.status, "stopped", got.summary)
        self.assertEqual(agent.pressed, ["keys"])

    def test_it_does_not_begin_while_held(self):
        self.held = True
        agent = self.projector(lambda *_a: {"action": "keys", "keys": ["back"]})
        self.assertEqual((agent.run().status, agent.pressed), ("stopped", []))

    def test_engage_names_the_projector_job_and_the_debate(self):
        import importlib

        from core import debate
        dev = importlib.import_module("plugins.android_device")      # the one hold looks at: another test may have loaded it anew
        go = threading.Event()
        t = threading.Thread(target=go.wait, daemon=True)
        t.start()
        self.addCleanup(go.set)
        agent, room = mock.MagicMock(), debate.DebateRoom(brains={})
        room.busy = True
        with mock.patch.dict(dev._agent, agent=agent, thread=t):
            said = hold.engage("acil dur")
        agent.stop.assert_called_once()
        self.assertTrue(room._cancel.is_set())
        self.assertIn("projeksiyondaki iş", said)
        self.assertIn("tartışma", said)

    def test_no_new_message_to_another_ai(self):
        from core import web_chats
        self.held = True
        with mock.patch.object(web_chats, "available", return_value=(True, "")) as looked:
            got = web_chats.ask("chatgpt", "merhaba")
        self.assertFalse(got["ok"])
        self.assertIn("acil dur", got["note"])
        looked.assert_not_called()

    def test_a_restart_does_not_lift_it(self):
        import main
        from datetime import datetime, timezone
        job = {"id": 7, "title": "Kafe sitesi", "status": "yarıda kaldı", "updated": datetime.now(timezone.utc).isoformat()}
        live = main.FridayLive.__new__(main.FridayLive)
        live.ui = mock.MagicMock()
        with mock.patch.object(main.time, "sleep"), mock.patch("memory.continuity.projects", return_value=[job]), \
                mock.patch("actions.dev_agent.resume", return_value="[STARTED]") as start:
            self.held = True
            live._resume_interrupted_work()
            start.assert_not_called()
            self.assertIn("acil dur", live.ui.write_log.call_args.args[0])
            self.held = False
            live._resume_interrupted_work()
            start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
