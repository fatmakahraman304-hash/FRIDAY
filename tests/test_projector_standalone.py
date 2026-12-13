"""The projector does multi-step jobs by itself, with the laptop off: the phone
sends 'do' to the FRIDAY Alıcı app, which runs the agent on the projector."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JAVA = ROOT / "android-receiver/app/src/main/java/com/aether/alici"


class Receiver(unittest.TestCase):
    def test_receiver_runs_the_agent_itself(self):
        svc = (JAVA / "ReceiverService.java").read_text(encoding="utf-8")
        agent = (JAVA / "ProjectorAgent.java").read_text(encoding="utf-8")
        self.assertIn('return startAgent(arg, c.optString("key")', svc)
        self.assertIn('case "stop":', svc)
        self.assertIn('.put("kind", "say")', svc)                  # the result goes back to the phone
        self.assertIn("screenshotJpeg", agent)
        self.assertIn("generativelanguage.googleapis.com", agent)
        self.assertIn("RISKY", agent)
        self.assertIn("SECRET", agent)
        self.assertNotIn("putString(\"key\"", svc)                  # the key is never stored on the projector

    def test_phone_sends_do_to_the_receiver_before_the_laptop(self):
        js = (ROOT / "web/app.js").read_text(encoding="utf-8")
        i_rx = js.index("op: 'do', arg, key: S.key")
        i_pc = js.index("Projeksiyonda şunu kendin yap (android_device action=do)")
        self.assertLess(i_rx, i_pc)


if __name__ == "__main__":
    unittest.main()
