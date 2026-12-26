"""System audit: renamed repo web address, optional features are warnings."""
import json
import unittest
from unittest import mock

from core import system_audit as sa


class Web(unittest.TestCase):
    def test_renamed_repo_uses_the_published_address_first(self):
        tried = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"version": "abc123"}).encode()

        def opener(url, timeout=10):
            tried.append(url)
            if "/JARV-S/" not in url:
                raise OSError("Not Found")
            return Resp()
        with mock.patch.object(sa, "_git", side_effect=lambda *a: {
                ("config", "--get", "remote.origin.url"): "https://github.com/fatmakahraman304-hash/MARK-LVII.git",
                ("rev-parse", "HEAD"): "abc123def"}.get(a, "")), \
                mock.patch("urllib.request.urlopen", side_effect=opener):
            result = sa.wish_web()
        self.assertEqual(result["status"] if isinstance(result, dict) else result[0], sa.OK)
        self.assertTrue(all("/FRIDAY/" in u or "/JARV-S/" in u for u in tried), tried)      # the names the app knows, before the old remote's


class Optional(unittest.TestCase):
    def test_no_projector_is_a_warning(self):
        with mock.patch("core.adb_control.adb_path", return_value=""), \
                mock.patch("core.adb_control.devices", return_value={}):
            r = sa.wish_projector()
        self.assertEqual(r["status"] if isinstance(r, dict) else r[0], sa.WARN)

    def test_missing_hf_key_is_a_warning(self):
        with mock.patch("core.holo_model.check",
                        return_value=(sa.FAIL, "Hugging Face anahtarı FRIDAY'da kayıtlı değil")):
            r = sa.wish_realistic_3d()
        self.assertEqual(r["status"] if isinstance(r, dict) else r[0], sa.WARN)


if __name__ == "__main__":
    unittest.main()


class WebSiteVersion(unittest.TestCase):
    def test_site_unchanged_since_last_publish_is_current(self):
        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"version": "d28e6d83b902"}).encode()
        git = {("config", "--get", "remote.origin.url"): "https://github.com/o/JARV-S.git",
               ("rev-parse", "HEAD"): "d4331e67a154ffff"}

        def fake_git(*a):
            return git.get(a, "d28e6d83b902aaaa" if a[0] == "log" else "")
        with mock.patch.object(sa, "_git", side_effect=fake_git), \
                mock.patch("urllib.request.urlopen", return_value=Resp()):
            self.assertEqual(sa.wish_web()[0], sa.OK)


class ErrorLog(unittest.TestCase):
    def test_shutdown_message_is_not_an_error(self):
        from plugins import self_check
        line = "2026-12-13 10:40:00 [FRIDAY] ❌ Mic: wrapped C/C++ object of type MainWindow has been deleted"
        with mock.patch("core.logbook.recent_errors", return_value=[line]):
            self.assertEqual(self_check.check_errors()[0], self_check.OK)


class ProjectorOffAndNetworkBlips(__import__("unittest").TestCase):
    def test_projector_off_is_not_measured_rather_than_broken(self):
        from unittest import mock
        from core import system_audit as SA, adb_control
        with mock.patch.object(adb_control, "adb_path", return_value="adb"), \
             mock.patch.object(adb_control, "devices", return_value={"Projeksiyon": {"kind": "projector"}}), \
             mock.patch.object(adb_control, "shell", return_value=(False, "zaman aşımı")), \
             mock.patch.object(SA, "_receiver_age", return_value=14 * 3600):
            r = SA.wish_projector()
        text = str(r)
        self.assertIn("kapalı görünüyor", text)
        self.assertEqual(r[0], SA.SKIP)

    def test_dns_blips_are_not_friday_errors(self):
        from unittest import mock
        from core import logbook
        from plugins import self_check
        blip = "[Sync] presence: <urlopen error [WinError 10054] Varolan bir bağlantı uzaktaki bir ana bilgisayar tarafından zorla kapatıldı>"
        self.assertTrue(self_check.NET_BLIP.search(blip))
        self.assertFalse(self_check.NET_BLIP.search("[Sync] [WinError 10061] hedef makine reddetti"))        # a service of this computer may be down
        lines = ["2026-12-14 07:00:00 HATA socket.gaierror: [Errno 11001] getaddrinfo failed"] * 3 + ["2026-12-25 20:00:00 [Gemini] gemini-flash-lite-latest: ConnectError"]
        with mock.patch.object(logbook, "recent_errors", return_value=lines):
            status, text, _fix = self_check.check_errors()
        self.assertEqual(status, self_check.OK)
        self.assertIn("internet kesintisi", text)


class SessionRestartsAreRoutine(__import__("unittest").TestCase):
    def test_inactivity_close_is_not_an_error(self):
        from unittest import mock
        from core import logbook
        from plugins import self_check
        lines = ["2026-12-14 08:00:00     | google.genai.errors.APIError: 1008 None. Session closed due to client inactivity."]
        with mock.patch.object(logbook, "recent_errors", return_value=lines):
            status, text, _ = self_check.check_errors()
        self.assertEqual(status, self_check.OK)
        self.assertIn("kendiliğinden yenilendi", text)


class ToolEchoIsNotAnError(__import__("unittest").TestCase):
    def test_tool_result_echo_is_skipped(self):
        import tempfile, time as _t
        from pathlib import Path
        from unittest import mock
        from core import logbook
        now = _t.strftime("%Y-%m-%d %H:%M:%S")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "friday.log"
            p.write_text(f"{now} [FRIDAY] 📤 self_check (559 ms) → Günlükteki son hatalar (en yenisi en altta)\n"
                         f"{now} Traceback (most recent call last):\n", encoding="utf-8")
            with mock.patch.object(logbook, "path", return_value=p):
                errs = logbook.recent_errors()
        self.assertEqual(len(errs), 1)
        self.assertIn("Traceback", errs[0])
