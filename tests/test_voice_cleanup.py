"""Only FRIDAY's and JARVIS's voices; the user's recorded voice is deleted."""
import json
import tempfile
import unittest
from pathlib import Path

from core import voice_cleanup


class Purge(unittest.TestCase):
    def test_deletes_clone_jobs_their_output_and_the_recording_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root / "outputs"
            out.mkdir()
            (out / "benim-sesim.wav").write_bytes(b"voice")
            (out / "j1-cloned.wav").write_bytes(b"clone")
            (out / "baska-ses.wav").write_bytes(b"keep")          # unrelated audio stays
            outside = root.parent / (root.name + "-outside.wav")
            outside.write_bytes(b"keep")
            (root / "j1-clone.json").write_text(json.dumps(
                {"reference": str(out / "benim-sesim.wav"), "output": str(out / "j1-cloned.wav")}))
            (root / "j2-clone.json").write_text(json.dumps({"reference": str(outside)}))
            gone = voice_cleanup.purge_user_voice([root])
            self.assertIn("benim-sesim.wav", gone)
            self.assertFalse((out / "benim-sesim.wav").exists())
            self.assertFalse((out / "j1-cloned.wav").exists())
            self.assertFalse(list(root.glob("*-clone.json")))
            self.assertTrue((out / "baska-ses.wav").exists())
            self.assertTrue(outside.exists())                     # never outside FRIDAY's folder
            outside.unlink()
            self.assertEqual(voice_cleanup.purge_user_voice([root]), [])   # idempotent


class Voices(unittest.TestCase):
    def test_only_friday_and_jarvis(self):
        from memory import config_manager as cm
        from providers import tts_gemini
        self.assertEqual(cm.AVAILABLE_VOICES, ["Aoede", "Charon"])
        self.assertEqual(cm.VOICE_LABELS, {"Aoede": "FRIDAY", "Charon": "JARVIS"})
        self.assertEqual(set(tts_gemini.VOICES), {"Aoede", "Charon"})
        self.assertEqual(cm.FRIDAY_VOICE, "Aoede")
        self.assertEqual(cm.JARVIS_VOICE, "Charon")
        self.assertEqual(tts_gemini.GeminiTTS({"voice_id": "Kore"}).voice_id, "Aoede")

    def test_clone_feature_is_gone(self):
        root = Path(voice_cleanup.ROOT)
        self.assertFalse((root / "integrations" / "workspace" / "clone_voice.py").exists())
        self.assertNotIn("voice_clone", (root / "integrations" / "workspace" / "dist" / "local.js").read_text(encoding="utf-8"))
        from core import workspace_commands
        self.assertNotIn("voice_clone", workspace_commands.KINDS)


if __name__ == "__main__":
    unittest.main()


class Recordings(unittest.TestCase):
    def test_microphone_recordings_are_deleted(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root / "outputs"
            out.mkdir()
            (out / "a1b2c3d4-mikrofon-1765612345678.webm").write_bytes(b"me")
            (out / "mikrofon-17656.m4a").write_bytes(b"me")
            (out / "a1b2c3d4-sunum.webm").write_bytes(b"keep")
            gone = voice_cleanup.purge_user_voice([root])
            self.assertEqual(len(gone), 2)
            self.assertTrue((out / "a1b2c3d4-sunum.webm").exists())

    def test_voice_conversation_drops_the_recording_after_transcribing(self):
        from unittest import mock
        from integrations.workspace.engine import jobs
        with tempfile.TemporaryDirectory() as d:
            store = mock.Mock()
            store.root = Path(d).resolve()        # Store resolves its root (8.3 names on Windows)
            (Path(d) / "outputs").mkdir()
            rec = Path(d) / "outputs" / "a1b2c3d4-mikrofon-1.webm"
            rec.write_bytes(b"me")
            runtime = mock.Mock()
            runtime.store = store
            real = jobs.execute_job

            def fake(rt, job):
                if job["kind"] == "transcribe":
                    raise ValueError("whisper yok")
                return real(rt, job)
            with mock.patch.object(jobs, "execute_job", side_effect=fake):
                with self.assertRaises(ValueError):
                    jobs._execute_job(runtime, {"id": "j", "kind": "voice_conversation",
                                                "payload": {"file": rec.name}})
            self.assertFalse(rec.exists())


class PhoneVoices(unittest.TestCase):
    def test_phone_never_uses_a_personal_voice(self):
        root = Path(voice_cleanup.ROOT)
        for rel in ("dashboard/static/app.html", "integrations/workspace/dist/local.js"):
            self.assertIn("personal", (root / rel).read_text(encoding="utf-8"))
