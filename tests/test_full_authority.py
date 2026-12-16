"""Tam Yetki: questions are answered yes at once — except money, and never during the self-audit."""
import os
import threading
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import confirm, full_authority as fa

ROOT = Path(__file__).resolve().parents[1]


class On:
    def __enter__(self):
        self.p = mock.patch.object(fa, "enabled", return_value=True)
        self.p.start()
        return self

    def __exit__(self, *e):
        self.p.stop()


class ConfirmTests(unittest.TestCase):
    def setUp(self):
        self.shown = []
        confirm.bind(lambda t, d, tok: self.shown.append(t), lambda: None)
        confirm._pending = None
        self.addCleanup(lambda: confirm.bind(None, None))

    def test_off_asks_as_before(self):
        with mock.patch.object(fa, "enabled", return_value=False):
            out = confirm.request("file-delete", "Dosya silinsin mi?", "x.txt", lambda: "silindi")
        self.assertTrue(out.startswith(confirm.PENDING))
        self.assertEqual(self.shown, ["Dosya silinsin mi?"])
        confirm._pending = None

    def test_on_runs_at_once_and_says_so(self):
        ran = []
        with On():
            out = confirm.request("file-delete", "Dosya silinsin mi?", "x.txt", lambda: ran.append(1) or "silindi")
        self.assertEqual(ran, [1])
        self.assertTrue(out.startswith(confirm.AUTO))
        self.assertTrue(confirm.started(out))
        self.assertEqual(self.shown, [])

    def test_money_is_still_asked(self):
        for title, detail in (("Satın al", "sepeti öde"), ("Sipariş ver", ""), ("Gönder", "IBAN'a havale"),
                              ("Confirm", "Pay now"), ("Ödeme", "kartla")):
            ran = []
            with On():
                out = confirm.request("x", title, detail, lambda: ran.append(1) or "ok")
            self.assertTrue(out.startswith(confirm.PENDING), title)
            self.assertEqual(ran, [], title)
            confirm._pending = None

    def test_share_is_not_mistaken_for_pay(self):
        self.assertFalse(fa.money("Bunu paylaş"))
        self.assertTrue(fa.money("Pay with card"))

    def test_audit_is_never_auto_confirmed(self):
        with On(), fa.suspended():
            out = confirm.request("power", "Bilgisayar kapatılsın mı?", "", lambda: "kapandı")
        self.assertTrue(out.startswith(confirm.PENDING))
        confirm._pending = None

    def test_release_approval_and_switching_on_are_never_auto(self):
        with On():
            self.assertFalse(fa.allows("release-approval", "x"))
            self.assertFalse(fa.allows("full-authority", "x"))
            self.assertTrue(fa.allows("install", "paket kur"))


class AgentAndDevTests(unittest.TestCase):
    def test_screen_agent_risky_move_goes_through(self):
        from core import screen_agent as sa
        asked = []
        a = sa.ScreenAgent("dosyayı sil", confirm=lambda t, d: asked.append(t) or False, recipes_path=None,
                           look=lambda: None, settle=lambda *_: None, fluid=False)
        with On():
            self.assertTrue(a._approve("Sil", "dosyayı sil", {"risk_reason": "silme"}))
            self.assertFalse(a._approve("Satın al", "sepeti öde", {}))      # money still asks
        self.assertEqual(asked, ["Ekran ajanı: Satın al"])

    def test_dev_agent_runs_without_waiting(self):
        from actions import dev_agent
        with On(), mock.patch.object(dev_agent, "_APPROVED", {}):
            confirm.bind(lambda *a: None, lambda: None)
            try:
                self.assertTrue(dev_agent._approve(Path("/tmp/fa-proj"), ["requests"], "python main.py"))
            finally:
                confirm.bind(None, None)

    def test_hud_confirm(self):
        from core import screen_agent as sa
        confirm.bind(lambda *a: None, lambda: None)
        try:
            with On():
                self.assertTrue(sa.hud_confirm("Ayar değişsin mi?", ""))
        finally:
            confirm.bind(None, None)


class SwitchTests(unittest.TestCase):
    def test_voice_can_turn_off_but_not_on(self):
        from plugins import full_authority as plug
        with mock.patch.object(fa, "enabled", return_value=False), mock.patch.object(fa, "_write") as w:
            out = plug.run({"action": "on"})
        w.assert_not_called()
        self.assertIn("Ayarlar", out)
        with mock.patch.object(fa, "enabled", return_value=True), mock.patch.object(fa, "_write") as w:
            plug.run({"action": "off"})
        w.assert_called_once_with(False)

    def test_only_the_window_switches_it_on(self):
        """No tool, plugin or action may call set_from_switch: it is the window's alone."""
        hits = []
        for folder in ("actions", "plugins", "core", "agents", "dashboard", "providers"):
            for p in (ROOT / folder).rglob("*.py"):
                if p.name == "full_authority.py" and p.parent.name == "core":
                    continue
                if "set_from_switch" in p.read_text("utf-8", errors="replace"):
                    hits.append(str(p.relative_to(ROOT)))
        self.assertEqual(hits, [])
        self.assertIn("set_from_switch(True)", (ROOT / "gui/window.py").read_text("utf-8"))

    def test_setting_persists(self):
        import tempfile
        from memory import config_manager
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(config_manager, "CONFIG_DIR", Path(d)), \
                mock.patch.object(config_manager, "CONFIG_FILE", Path(d) / "api_keys.json"):
            fa._state["on"] = None
            fa.set_from_switch(True)
            fa._state["on"] = None
            self.assertTrue(fa.enabled())
            fa.turn_off()
            fa._state["on"] = None
            self.assertFalse(fa.enabled())
        fa._state["on"] = None

    def test_hud_shows_the_mark(self):
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtGui import QColor
        from gui.hud import HudCanvas
        from gui.theme import C
        app = QApplication.instance() or QApplication([])
        w = HudCanvas("")
        w.resize(900, 600)
        with On():
            img = w.grab().toImage()
        red = QColor(C.RED)
        found = any(abs(img.pixelColor(x, y).red() - red.red()) < 40 and img.pixelColor(x, y).green() < 140
                    and img.pixelColor(x, y).red() > 180
                    for x in range(900 - 150, 900 - 18, 2) for y in range(14, 40, 2))
        self.assertTrue(found)


if __name__ == "__main__":
    unittest.main()
