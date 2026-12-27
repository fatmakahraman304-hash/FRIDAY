"""The system audit asks nobody and leaves nothing open (core/audit_mode.py)."""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import audit_mode, confirm


def _on_audit_thread(fn):
    box = {}
    t = threading.Thread(target=lambda: box.setdefault("r", fn()), name="friday-audit_0")
    t.start()
    t.join(10)
    return box.get("r")


class Answers(unittest.TestCase):
    def test_own_things_yes_everything_else_no(self):
        tmp = str(Path(tempfile.gettempdir()) / "friday-dosya-denemesi" / "deneme2.txt")
        self.assertTrue(audit_mode.decide("delete-file", "Geri dönüşüm kutusuna taşı", tmp)[0])
        self.assertFalse(audit_mode.decide("delete-file", "Geri dönüşüm kutusuna taşı", r"C:\Users\x\Belgeler\tez.docx")[0])
        self.assertFalse(audit_mode.decide("computer_settings", "Bilgisayar kapatılsın mı?", "shutdown")[0])
        self.assertFalse(audit_mode.decide("github_develop", "GitHub yayını", "main")[0])
        self.assertFalse(audit_mode.decide("install-package", "Paket kurulsun mu?", "pip ile kurulacak: hic-olmayan-paket-xyz")[0])
        self.assertTrue(audit_mode.decide("install-package", "Paket kurulsun mu?", "pip ile kurulacak: pip")[0])
        self.assertFalse(audit_mode.decide("screen_agent", "Onay", "kartımla 100 TL öde")[0])
        self.assertFalse(audit_mode.decide("screen_agent", "Onay", "dosyayı sil")[0])
        self.assertTrue(audit_mode.decide("screen_agent", "Onay", "deneme penceresine tıkla")[0])

    def test_message_only_to_own_chat(self):
        with mock.patch.object(audit_mode, "_self_contact", return_value="My Notes"):
            self.assertTrue(audit_mode.decide("send_message", "Mesaj", "Platform: WhatsApp\nAlıcı: My Notes\nMesaj: x")[0])
            self.assertFalse(audit_mode.decide("send_message", "Mesaj", "Platform: WhatsApp\nAlıcı: Annem\nMesaj: x")[0])
        with mock.patch.object(audit_mode, "_self_contact", return_value=""):
            self.assertFalse(audit_mode.decide("send_message", "Mesaj", "Platform: WhatsApp\nAlıcı: \nMesaj: x")[0])


class NoBanner(unittest.TestCase):
    def setUp(self):
        self.shown = []
        confirm.bind(lambda *a: self.shown.append(a), lambda: None)

    def tearDown(self):
        confirm.bind(None, None)
        confirm._pending = None

    def test_audit_questions_never_reach_the_hud(self):
        done = []
        tmp = str(Path(tempfile.gettempdir()) / "friday-x.txt")
        with audit_mode.running():
            yes = _on_audit_thread(lambda: confirm.request("delete-file", "Sil", tmp, lambda: done.append(1) or "ok"))
            no = _on_audit_thread(lambda: confirm.request("computer_settings", "Kapat", "shutdown",
                                                          lambda: done.append(2) or "ok"))
        self.assertTrue(yes.startswith(confirm.AUTO), yes)
        self.assertTrue(no.startswith(confirm.AUDIT), no)
        self.assertEqual(done, [1])                 # the shutdown never ran
        self.assertEqual(self.shown, [])            # and nothing was put on the HUD

    def test_the_owner_is_still_asked_during_the_audit(self):
        with audit_mode.running():
            box = {}                                           # the owner's voice command: another thread
            t = threading.Thread(target=lambda: box.setdefault("r", confirm.request(
                "computer_settings", "Kapat", "shutdown", lambda: "ok")), name="voice-tool")
            t.start()
            t.join(10)
            out = box["r"]
        self.assertIn("CONFIRMATION_PENDING", out)
        self.assertEqual(len(self.shown), 1)

    def test_coding_agent_job_of_the_audit_is_answered(self):
        project = Path(tempfile.gettempdir()) / "friday_denetim_123"
        ran = []
        with audit_mode.running():
            box = {}
            t = threading.Thread(target=lambda: box.setdefault("r", confirm.request(
                "dev-agent-run", "Çalıştır", f"Klasör: {project}\n", lambda: ran.append(1) or "ok")), name="dev-job")
            t.start()
            t.join(10)
        self.assertTrue(box["r"].startswith(confirm.AUTO))
        self.assertEqual(ran, [1])
        self.assertEqual(self.shown, [])


class Tidy(unittest.TestCase):
    def test_a_program_the_audit_started_is_closed(self):
        snap = audit_mode.snapshot()
        time.sleep(0.05)
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            with mock.patch.object(audit_mode, "KEEP", set()):
                row = audit_mode.tidy(snap, wait=1.0)
            p.wait(5)
            self.assertIsNotNone(p.poll(), "the audit's program is still running")
            self.assertEqual(row["status"], "ok", row)
            self.assertIn("kapatıldı", row["detail"])
        finally:
            if p.poll() is None:
                p.kill()

    def test_a_number_given_out_again_is_not_the_old_program(self):
        snap = audit_mode.snapshot()
        time.sleep(0.05)
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        snap["pids"][p.pid] = 1.0                                      # an earlier program had this number and is gone
        try:
            with mock.patch.object(audit_mode, "KEEP", set()):
                audit_mode.tidy(snap, wait=1.0)
            self.assertIsNotNone(p.wait(5))
        finally:
            if p.poll() is None:
                p.kill()

    def test_what_was_open_before_is_left_alone(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            time.sleep(0.05)
            snap = audit_mode.snapshot()
            with mock.patch.object(audit_mode, "KEEP", set()):
                audit_mode.tidy(snap, wait=0.5)
            self.assertIsNone(p.poll())
        finally:
            p.kill()

    def test_panels_closer_is_called(self):
        audit_mode.bind_ui(lambda: ["Video / resim", "İçerik paneli"])
        try:
            row = audit_mode.tidy(audit_mode.snapshot(), wait=0.2)
        finally:
            audit_mode.bind_ui(None)
        self.assertIn("İçerik paneli", row["detail"])


class Fixes(unittest.TestCase):
    def test_preview_pages_are_utf8(self):
        import urllib.request
        from core import web_studio
        d = Path(tempfile.mkdtemp()) / "a" / "b"
        d.mkdir(parents=True)
        (d / "index.html").write_text("<p>köprü</p>", "utf-8")
        with mock.patch.object(web_studio, "GAMES_ROOT", d.parent / "Oyunlar"):
            base = web_studio.url_for(d).split("/a/")[0]
            with urllib.request.urlopen(f"{base}/a/b/index.html", timeout=5) as r:
                self.assertIn("charset=utf-8", r.headers.get("Content-Type", ""))
                self.assertIn("köprü", r.read().decode("utf-8"))

    def test_ensure_without_bridge_is_quick(self):
        from core import chrome_bridge
        with mock.patch.object(chrome_bridge.Bridge, "_instance", None):
            t0 = time.monotonic()
            self.assertFalse(chrome_bridge.ensure(timeout=5))
            self.assertLess(time.monotonic() - t0, 1)

    def test_freellmapi_not_installed(self):
        from core import freellmapi
        with mock.patch.object(freellmapi, "running", return_value=False), \
             mock.patch.object(freellmapi, "_launcher", return_value=""), \
             mock.patch.object(freellmapi, "_started", [0.0]):
            self.assertEqual(freellmapi.start(), "bu bilgisayarda bulunamadı")

    def test_extension_judges_a_minimised_page(self):
        js = (Path(__file__).resolve().parents[1] / "browser_bridge" / "background.js").read_text("utf-8")
        self.assertIn("document.visibilityState === 'hidden'", js)


if __name__ == "__main__":
    unittest.main()
