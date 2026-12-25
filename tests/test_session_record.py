"""The opening-to-closing record that the SİSTEM DENETİMİ shows."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import session_record as sr
from core import system_audit as sa


class Fresh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.saved = (sr.DIR, dict(sr._state))
        sr._state.update(path=None, phase="açılış", events=0, dropped=0, seq=0, started=0.0, ended=False,
                         last=("", 0.0))

    def tearDown(self):
        sr.DIR = self.saved[0]
        sr._state.clear()
        sr._state.update(self.saved[1])
        self.tmp.cleanup()


class Record(Fresh):
    def test_phases_from_opening_to_closing(self):
        sr.begin(self.dir)
        sr.from_log("[Plugins] loaded 61 plugins")
        sr.from_log("[FRIDAY] 🎤 Mic stream open")
        sr.event("computer", "Uygulama açıldı: Chrome", "ok")
        sr.from_log("[FRIDAY] ❌ Play: device lost")
        sr.end(0)
        rows = sr.read(sr.current_path())
        self.assertEqual(rows[0]["kind"], "start")
        self.assertEqual(rows[1]["phase"], "açılış")
        self.assertEqual(rows[1]["text"], "Plugins: loaded 61 plugins")
        self.assertIn("çalışma", [r["phase"] for r in rows])
        chrome = next(r for r in rows if "Chrome" in r["text"])
        self.assertEqual(chrome["phase"], "çalışma")
        self.assertEqual(next(r for r in rows if "Play" in r["text"])["status"], "fail")
        self.assertEqual(rows[-1]["kind"], "end")
        self.assertEqual(rows[-1]["phase"], "kapanış")
        self.assertTrue(sr.closed_properly(rows))
        sr.event("computer", "kapandıktan sonra", "ok")              # nothing after the end
        self.assertEqual(len(sr.read(sr.current_path())), len(rows))

    def test_tool_echoes_and_plain_output_are_skipped(self):
        sr.begin(self.dir)
        for line in ("[FRIDAY] 🔧 open_app {}", "[FRIDAY] 📤 open_app (5 ms) → ok", "  File \"x.py\", line 3",
                     "düz çıktı"):
            sr.from_log(line)
        self.assertEqual([r["kind"] for r in sr.read(sr.current_path())], ["start"])

    def test_crash_is_recorded_as_failure(self):
        sr.begin(self.dir)
        sr.from_log("ÇÖKME (yakalanmamış hata): ValueError: bozuk")
        self.assertEqual(sr.read(sr.current_path())[-1]["status"], "fail")

    def test_what_she_got_over_by_herself_is_not_red(self):
        sr.begin(self.dir)
        for line, colour in (("[WebSearch] ⚠️ DDG text() failed (bing): No results found.", "warn"),
                             ("[FRIDAY] ❌ Recv: sent 1011 (internal error) keepalive ping timeout; no close frame received", "warn"),
                             ("[FRIDAY] ❌ Recv: 1007 invalid argument", "fail"), ("[Mail] gönderim failed", "fail"),
                             ("ÇÖKME (yakalanmamış hata): keepalive ping timeout", "fail")):
            with self.subTest(line):
                sr.from_log(line)
                self.assertEqual(sr.read(sr.current_path())[-1]["status"], colour)

    def test_repeat_is_one_event_and_limit_holds(self):
        sr.begin(self.dir)
        sr.event("voice", "aynı", "ok")
        sr.event("voice", "aynı", "ok")
        with mock.patch.object(sr, "MAX_EVENTS", 3):
            for i in range(5):
                sr.event("voice", f"olay {i}", "ok")
            sr.end(75)
        rows = sr.read(sr.current_path())
        self.assertEqual(sum(r["text"] == "aynı" for r in rows), 1)
        self.assertIn("yeniden başlatılıyor", rows[-1]["text"])
        self.assertIn("sayıldı ama yazılmadı", rows[-1]["text"])

    def test_without_begin_nothing_is_written(self):
        sr.DIR = self.dir
        sr.event("voice", "test", "ok")
        self.assertEqual(list(self.dir.glob("*.jsonl")), [])

    def test_old_sessions_are_pruned(self):
        for i in range(sr.KEEP_SESSIONS + 3):
            (self.dir / f"2026010{i:02d}-000000-1.jsonl").write_text("", encoding="utf-8")
        sr.begin(self.dir)
        self.assertLessEqual(len(list(self.dir.glob("*.jsonl"))), sr.KEEP_SESSIONS + 1)


class AuditLife(Fresh):
    def write(self, name, rows):
        (self.dir / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def test_audit_shows_every_event_and_previous_crash(self):
        now = time.time()
        self.write("20261213-200000-1.jsonl", [{"n": 1, "t": now - 3600, "phase": "çalışma", "status": "ok",
                                               "text": "Blender işi", "kind": "event"}])
        sr.begin(self.dir)
        sr.event("computer", "Uygulama açıldı: Chrome", "ok")
        sr.event("files", "Yapılamadı: Dosya işi", "fail")
        items = sa.life_items()
        titles = [t for t, _f in items]
        self.assertEqual(titles[0], "Bu oturum özeti")
        self.assertIn("Önceki oturumun kapanışı", titles)
        results = {t: f() for t, f in items}
        self.assertEqual(results["Önceki oturumun kapanışı"][0], sa.WARN)
        self.assertEqual(results["Bu oturum özeti"][0], sa.FAIL)
        texts = [r[1] for r in results.values()]
        self.assertIn("Uygulama açıldı: Chrome", texts)
        self.assertIn("Yapılamadı: Dosya işi", texts)
        self.assertEqual(len(set(titles)), len(titles))

    def test_life_rows_do_not_change_the_score(self):
        rows = [{"group": sa.G_CODE, "title": "Bütün kod derleniyor", "status": sa.OK, "detail": "", "fix": ""},
                {"group": sa.G_LIFE, "title": "09:00 · x", "status": sa.FAIL, "detail": "", "fix": ""}]
        s = sa.summary(rows)
        self.assertEqual(s["score"], 100)
        self.assertEqual(s["fail"], 0)
        self.assertEqual(s["life"], {"total": 1, "fail": 1})
        self.assertIn("AÇILIŞTAN KAPANIŞA", sa.report(rows))

    def test_plan_includes_the_record(self):
        sr.begin(self.dir)
        with mock.patch.object(sa, "WISHES", ()), mock.patch.object(sa, "env_checks", return_value=[]), \
                mock.patch.object(sa, "device_items", return_value=[]):
            groups = {g for g, _t, _f in sa.plan(components=False)}
        self.assertIn(sa.G_LIFE, groups)


if __name__ == "__main__":
    unittest.main()
