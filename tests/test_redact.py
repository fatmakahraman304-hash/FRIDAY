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

    def test_keys_of_other_services(self):
        """The shapes come from the public rule list of gitleaks (MIT); made up here piece by piece, so that this file holds none."""
        r, hexa = "aB3dE5gH7jK9mN1pQ2sT4vW6xY8zA0bC", "0f1e2d3c4b5a69788796a5b4c3d2e1f0"
        made = ["glpat-" + r[:20], "xox" + "p-" + "123456789012-" + r, "xapp" + "-1-" + r, "npm" + "_" + r + r[:4], "pypi" + "-" + r + r, "ntn" + "_" + r + r, "SG." + r[:22] + "." + r + r[:11],
                "ya29" + "." + r, "GOCSPX" + "-" + r[:28], "sk" + "_live_" + r, "pplx" + "-" + r + r, "r8" + "_" + r + r[:8], "dop" + "_v1_" + hexa * 2, "shpat" + "_" + hexa, "figd" + "_" + r + r,
                "lin" + "_api_" + r + r[:8], "ASIA" + "ABCDEFGH23456789", "hvs." + r * 3, "xkeysib" + "-" + hexa * 2, "dckr" + "_pat_" + r, "whsec" + "_" + r]
        for key in made:
            with self.subTest(key[:8]):
                self.assertNotIn(key[-12:], redact.clean(f"kurarken {key} yazdım"))

    def test_a_secret_under_its_name(self):
        for text, secret in (("OPENAI_API_KEY=abcd1234efgh", "abcd1234efgh"), ("export COHERE_API_KEY='q9w8e7r6t5'", "q9w8e7r6t5"), ('{"clientSecret": "zzz999yyy888"}', "zzz999yyy888"),
                             ("postgres://deniz:cok-gizli@ev.test/db", "cok-gizli"), ("wifi şifresi galata1905", "galata1905"), ("Wifi şifrem: galata1905", "galata1905"),
                             ("parolam 1234567", "1234567"), ("password is hunter22", "hunter22"), ("Authorization: Basic ZGVuaXo6Z2l6bGk=", "ZGVuaXo6Z2l6bGk")):
            with self.subTest(text):
                self.assertNotIn(secret, redact.clean(text))
        for text in ("şifre 8 karakter olmalı", "şifremi unuttum", "parolayı 3 kez yanlış girdim", "monkey = 'banana12'", "max_tokens=4096000", "Şifreleme: AES-256-GCM", "secretary: Ayşe Yılmaz",
                     "anahtar teslim 2027", "https://a.test:8080/x@y", "API key nedir?", "klavye: Logitech K380"):
            with self.subTest(text):
                self.assertEqual(redact.clean(text), text)

    def test_hostile_text_is_quick(self):
        import time
        for piece in ("a-", "eyJ", "_", "0:", "x://", "key", "-----BEGIN ", "şifre "):
            start = time.monotonic()
            redact.clean(piece * (120_000 // len(piece)))
            self.assertLess(time.monotonic() - start, 4, piece)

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
