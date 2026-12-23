"""Fake keys go in everywhere FRIDAY keeps text; none may be found in what it wrote (nihai 2.7)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import redact

GH, GEM = "ghp_" + "Ab3" * 12, "AIza" + "Sy9_" * 9
OWN = "0b" * 32                                    # no known shape: hidden because it is in the settings
CONFIG = {"gemini_api_key": GEM, "assistant_name": "FRIDAY", "plugins": {"everywhere": {
    "github_token": GH, "memory_secret": OWN, "gist_id": "0123456789abcdef0123"}}}
LINE = f'token {GH} — kur; anahtar={OWN} Authorization: Bearer {OWN[:40]} https://x/#s=eyJnIjoiQUl6YSJ9abcd ?key={GEM}'
SECRETS = (GH, GEM, OWN, OWN[:40], "eyJnIjoiQUl6YSJ9abcd")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        cfg = self.dir / "api_keys.json"
        cfg.write_text("{}")
        from memory import config_manager
        for p in (mock.patch.object(config_manager, "CONFIG_FILE", cfg),
                  mock.patch.object(config_manager, "read_config", return_value=CONFIG)):
            p.start()
            self.addCleanup(p.stop)
        redact._known.update(at=0.0, mark=None, rx=None)
        self.addCleanup(lambda: redact._known.update(at=0.0, mark=None, rx=None))

    def assertHidden(self, text, where=""):
        for s in SECRETS:
            self.assertNotIn(s, text, where)


class Clean(Base):
    def test_known_shapes_and_own_values(self):
        out = redact.clean(LINE)
        self.assertHidden(out)
        self.assertIn("kur", out)

    def test_ordinary_text_is_untouched(self):
        for t in ("Şifre: en az 8 harf olsun dedim", "Villa 12,5 x 9,0 m; anahtar teslim proje",
                  "commit fcebc0f7a1b2c3d4e5f60718293a4b5c6d7e8f90", "https://example.org/?q=ankara&page=2",
                  "token sayısı: 1200", "Gist kimliği 0123456789abcdef0123", "C:\\Users\\Murat\\Desktop\\plan.pdf"):
            with self.subTest(t):
                self.assertEqual(redact.clean(t), t)

    def test_never_fails(self):
        self.assertIsNone(redact.clean(None))
        with mock.patch("memory.config_manager.read_config", side_effect=RuntimeError):
            redact._known.update(at=0.0, mark=None, rx=None)
            self.assertNotIn(GH, redact.clean(LINE))


class Everywhere(Base):
    def test_no_recorder_keeps_a_key(self):
        from core import habits, journal, logbook, session_record, sync_hub, system_audit
        from memory import continuity
        args = {"action": "setup", "github_token": GH, "note": LINE}
        with mock.patch.object(logbook, "_file", open(self.dir / "friday.log", "w", encoding="utf-8")), \
                mock.patch.object(logbook, "_path", self.dir / "friday.log"):
            logbook.write(LINE)
            logbook.write("ÇÖKME (yakalanmamış hata):\nValueError: " + LINE)
            print(LINE, file=logbook._Tee(io.StringIO()))
            logbook._file.close()
        with mock.patch.object(journal, "DIR", self.dir / "journal"):
            journal.record("friday_everywhere", "ok", LINE)
        with mock.patch.object(habits, "LOG", self.dir / "habits.jsonl"):
            habits.record("friday_everywhere", args)
        with mock.patch.dict(session_record._state, {"path": self.dir / "session.jsonl", "ended": False, "last": ("", 0.0)}):
            session_record.event("note", LINE)
        import sqlite3
        db = self.dir / "c.db"

        @contextlib.contextmanager
        def connect():                                      # closed at the end, like the real one (Windows locks open files)
            c = sqlite3.connect(db)
            for t in ("events", "realtime_events"):
                c.execute(f"CREATE TABLE IF NOT EXISTS {t}(time TEXT, role TEXT, text TEXT)")
            with c:
                yield c
            c.close()
        with mock.patch.object(continuity, "connect", connect):
            continuity.record("Kullanıcı", LINE)
            continuity.record_realtime("Kullanıcı", LINE)
        turns = []
        with mock.patch.dict(sync_hub._state, {"thread": object(), "arch_queue": turns}), \
                mock.patch.object(sync_hub, "_enqueue_locked", side_effect=lambda _q, t: turns.append(t)):
            sync_hub.note_turn("user", LINE)
        (self.dir / "turns.json").write_text(json.dumps(turns), encoding="utf-8")
        rows = [{"group": system_audit.GROUPS[0], "title": "x", "status": system_audit.FAIL, "detail": LINE, "fix": LINE}]
        (self.dir / "report.txt").write_text(system_audit.report(rows), encoding="utf-8")
        seen = 0
        for p in self.dir.rglob("*"):
            if p.is_file() and p.name != "api_keys.json":
                raw = p.read_bytes().decode("utf-8", "replace")
                if redact.HIDDEN in raw or "\\u2039" in raw:
                    seen += 1
                self.assertHidden(raw, p.name)
        self.assertGreaterEqual(seen, 7, "some recorder wrote nothing: the test would prove nothing")

    def test_activity_log_on_screen(self):
        from gui.widgets import LogWidget
        got = []
        fake = mock.Mock()
        fake._sig.emit = got.append
        LogWidget.append_log(fake, LINE)
        self.assertHidden(got[0])


class Children(Base):
    def test_programs_that_run_model_code_get_no_keys(self):
        fake = {"GEMINI_API_KEY": GEM, "GITHUB_TOKEN": GH, "MY_SECRET": OWN, "OPENAI_ORG": "x"}
        with mock.patch.dict(os.environ, fake):
            r = subprocess.run([sys.executable, "-c", "import os,json;print(json.dumps(dict(os.environ)))"],
                               env=redact.clean_env(EXTRA="1"), capture_output=True, text=True, encoding="utf-8", errors="replace")
            env = json.loads(r.stdout)
            self.assertHidden(r.stdout)
            self.assertEqual(env["EXTRA"], "1")
            self.assertIn("PATH", env)
            from actions import dev_agent
            from plugins import blender_studio
            for made in (dev_agent._child_env(), blender_studio.blender_env()):
                self.assertFalse(set(fake) & set(made))

    def test_video_scene_code_runs_without_keys(self):
        src = (Path(__file__).parent.parent / "core/video_studio.py").read_text(encoding="utf-8")
        i = src.index("proc = subprocess.Popen(cmd")
        self.assertIn("env=clean_env()", src[i:i + 200])


class GitSettingsInTheEnvironment(unittest.TestCase):
    def test_git_still_runs(self):
        from core.redact import clean_env
        got = clean_env({"PATH": "x", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "a.b", "GIT_CONFIG_VALUE_0": "c", "GIT_TERMINAL_PROMPT": "0"})
        self.assertEqual(got, {"PATH": "x", "GIT_TERMINAL_PROMPT": "0"})


if __name__ == "__main__":
    unittest.main()
