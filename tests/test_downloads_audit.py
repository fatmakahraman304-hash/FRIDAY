"""İNDİRİLMESİ GEREKENLER: what is missing is found by looking, shown with its exact cmd line or link,
gathered into one .cmd the user may run — and nothing is installed by the audit itself."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import downloads, system_audit as sa       # noqa: E402


class Requirements(unittest.TestCase):
    def test_missing_wrong_version_and_other_os(self):
        with tempfile.TemporaryDirectory() as d:
            req = Path(d) / "requirements.txt"
            req.write_text("# yorum\nfriday-yok-boyle-paket>=1\npackaging<1   # çok eski sürüm istenir\n"
                           'baska-isletim-paketi; sys_platform == "nobody"\n\n-r diger.txt\n', encoding="utf-8")
            bad = {r.name: why for r, why in downloads.requirements(req)}
        self.assertEqual(bad["friday-yok-boyle-paket"], "eksik")
        self.assertTrue(bad["packaging"].startswith("sürüm "))
        self.assertNotIn("baska-isletim-paketi", bad)

    def test_the_row_gives_one_pip_line_with_this_python(self):
        fake = [(mock.Mock(specifier="", **{"name": "yt-dlp"}), "eksik")]
        fake[0][0].name = "yt-dlp"
        with mock.patch.object(downloads, "requirements", return_value=fake):
            status, detail, fix = downloads.check_packages()
        self.assertEqual(status, downloads.WARN)                 # an extra, not FRIDAY's core
        self.assertIn(downloads.CMD, fix)
        self.assertIn("-m pip install -U yt-dlp", fix)
        self.assertIn(sys.executable, fix)


class Rows(unittest.TestCase):
    def test_group_is_first_and_every_row_answers(self):
        items = sa.plan(components=False, devices=False, jobs=False)
        self.assertEqual(items[0][0], sa.G_GET)
        self.assertEqual(sa.GROUPS[0], sa.G_GET)
        titles = [t for g, t, _f in items if g == sa.G_GET]
        for need in ("Python paketleri (requirements.txt)", "Google Chrome", "Git", "Blender",
                     "Telefondaki FRIDAY uygulaması (APK) sürümü", "Mimarlık programları"):
            self.assertIn(need, titles)
        with mock.patch("core.sync_hub.devices", return_value=[]), \
             mock.patch("core.adb_control.devices", return_value={}):
            for title, fn in downloads.items():
                status, detail, fix = fn()
                self.assertIn(status, ("ok", "warn", "fail", "skip"), title)
                self.assertTrue(detail, title)

    def test_old_phone_app_shows_the_download_link(self):
        phone = {"id": "p", "name": "Telefonum", "kind": "phone", "caps": ["android_app", "apk_39"]}
        with mock.patch("core.sync_hub.devices", return_value=[phone]), \
             mock.patch.object(downloads, "_published_apk", return_value=41):
            status, detail, fix = downloads.check_phone_app()
        self.assertEqual(status, downloads.WARN)
        self.assertIn("39", detail)
        self.assertIn(downloads.APK_URL, fix)
        with mock.patch("core.sync_hub.devices", return_value=[dict(phone, caps=["android_app", "apk_41"])]), \
             mock.patch.object(downloads, "_published_apk", return_value=41):
            self.assertEqual(downloads.check_phone_app()[0], downloads.OK)

    def test_paid_programs_are_links_never_commands(self):
        found = {"_system": {"windows": True}, "autocad": {"title": "AutoCAD", "installed": False},
                 "photoshop": {"title": "Adobe Photoshop", "installed": False}, "blender": {"title": "Blender", "installed": True}}
        with mock.patch("core.arch_env.scan", return_value=found):
            status, detail, fix = downloads.design_programs()
        self.assertEqual(status, downloads.SKIP)                 # optional: no points lost
        self.assertNotIn(downloads.CMD, fix)
        self.assertIn("autodesk.com", fix)


class Script(unittest.TestCase):
    ROWS = [{"group": sa.G_GET, "title": "Chrome", "status": "fail", "detail": "yok",
             "fix": "cmd› winget install -e --id Google.Chrome\nya da: https://www.google.com/chrome/"},
            {"group": sa.G_GET, "title": "Piper", "status": "skip", "detail": "isteğe bağlı", "fix": "cmd› pip install piper-tts"},
            {"group": sa.G_GET, "title": "Git", "status": "ok", "detail": "var", "fix": ""}]

    def test_commands_skip_optional_and_present(self):
        self.assertEqual(downloads.commands(self.ROWS), ["winget install -e --id Google.Chrome"])
        self.assertIn("pip install piper-tts", downloads.commands(self.ROWS, include_optional=True))
        self.assertEqual(downloads.links(self.ROWS), ["https://www.google.com/chrome/"])

    def test_cmd_file_is_written_never_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(downloads, "script_path", return_value=Path(d) / "x.cmd"), \
             mock.patch("subprocess.run") as run, mock.patch("subprocess.Popen") as popen:
            path = downloads.write_script(self.ROWS)
            raw = path.read_bytes()
            body = raw.decode("utf-8")
        run.assert_not_called(); popen.assert_not_called()
        self.assertIn("winget install -e --id Google.Chrome", body)
        self.assertNotIn("piper-tts", body)
        self.assertTrue(body.startswith("@echo off"))
        self.assertIn(b"\r\n", raw)                              # Windows line ends: cmd reads it right

    def test_report_shows_the_commands_on_top(self):
        rows = self.ROWS + [{"group": sa.G_CODE, "title": "x", "status": "ok", "detail": "y", "fix": ""}]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(downloads, "script_path", return_value=Path(d) / "x.cmd"):
            text = sa.report(rows)
        self.assertIn("İNDİRİLECEKLER — komut satırına (cmd) yapıştır", text)
        self.assertLess(text.index("winget install"), text.index("## " + sa.G_CODE))


class NewJobs(unittest.TestCase):
    def test_new_rows_are_in_the_audit(self):
        from core import function_tests as ft
        rows = {t: a for t, a, _ in ft.tests()}
        for title, area in (("Proje klasörü, sürümler, vaziyet / mobilya / tavan / elektrik paftaları", "Mimari ve AutoCAD"),
                            ("Ödev metninden proje", "Mimari ve AutoCAD"), ("Elle çizilmiş krokiden proje", "Mimari ve AutoCAD"),
                            ("Blender'da mobilyalı bina ve arsa", "Blender"), ("Telefonu arama (FRIDAY arıyor)", "Tek beyin ve cihazlar"),
                            ("İş bitince telefonu arama", "Tek beyin ve cihazlar")):
            self.assertEqual(rows.get(title), area, title)

    def test_project_row_really_draws(self):
        from core import function_tests_real as r
        status, detail, _ = r.t_arch_project()
        self.assertEqual(status, "ok", detail)

    def test_brief_row_with_a_model_answer(self):
        from core import function_tests_real as r
        from plugins import architect
        import copy
        plan = dict(copy.deepcopy(architect.SAMPLE), site=r.ARCH_SITE)
        with mock.patch.object(r, "_offline", return_value=False), mock.patch.object(r, "_arch_model_ready", return_value=True), \
             mock.patch("core.gemini.as_json", return_value={"plan": plan, "read": "2 katlı konut"}):
            status, detail, _ = r.t_arch_from_brief()
        self.assertEqual(status, "ok", detail)

    def test_ring_row_skips_without_the_phone_app(self):
        from core import function_tests_real as r
        with mock.patch("core.sync_hub.app_phone", return_value=None), mock.patch("core.sync_hub.ring_phone") as ring:
            self.assertEqual(r.t_phone_ring()[0], "skip")
        ring.assert_not_called()


if __name__ == "__main__":
    unittest.main()
