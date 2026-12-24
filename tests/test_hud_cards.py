"""HUD cards: which actions show one, what it says, and how it behaves."""
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import hud_cards as hc


class Choosing(unittest.TestCase):
    def test_visible_work_gets_a_card_plumbing_does_not(self):
        self.assertEqual(hc.card_for("web_search", {"query": "deprem"}, "start", call_id="1"),
                         {"id": "1", "kind": "action", "title": "WEB ARAMASI", "icon": "⌕",
                          "detail": "deprem", "state": "running"})
        for tool in ("save_memory", "work_status", "assistant_help", "capabilities", "nonexistent"):
            self.assertIsNone(hc.card_for(tool, {}, "start"))
            self.assertIsNone(hc.card_for(tool, {}, "end", "ok"))

    def test_end_states(self):
        end = lambda r: hc.card_for("open_app", {"app_name": "Spotify"}, "end", r, "x")["state"]
        self.assertEqual(end("status=done app=Spotify"), "ok")
        self.assertEqual(end("status=failed action=open_app reason=yok"), "fail")
        self.assertEqual(end("Tool 'open_app' failed: boom"), "fail")
        self.assertEqual(end("STILL RUNNING in the background"), "waiting")
        self.assertEqual(end("status=ask question='hangisi?'"), "waiting")

    def test_levels_become_gauges(self):
        with patch.object(hc, "_level", return_value=40):
            card = hc.card_for("computer_settings", {"action": "volume_set", "value": 40}, "end", "ok", "v")
        self.assertEqual((card["kind"], card["title"], card["value"], card["detail"]), ("gauge", "SES", 40, "%40"))
        self.assertIsNone(hc.card_for("computer_settings", {"action": "volume_set"}, "start"))
        self.assertIsNone(hc.card_for("computer_settings", {"action": "toggle_wifi"}, "end", "ok"))
        with patch.object(hc, "_level", return_value=None):
            mute = hc.card_for("computer_settings", {"action": "mute"}, "end", "muted", "m")
        self.assertEqual((mute["value"], mute["detail"]), (0, "SESSİZ"))

    def test_level_falls_back_to_the_asked_number(self):
        with patch("actions.computer_settings.volume_get", return_value=None):
            self.assertEqual(hc._level("SES", {"action": "volume_set", "value": "70"}, "done"), 70)
            self.assertEqual(hc._level("SES", {"action": "volume_up", "value": 10}, "now 55%"), 55)
            self.assertIsNone(hc._level("SES", {"action": "volume_up", "value": 10}, "done"))

    def test_weather_reminder_battery_device(self):
        w = hc.card_for("weather_report", {"city": "Ankara"}, "end",
                        "Ankara: şu an 4°C, parçalı bulutlu, hissedilen 1°C.\nYarın: 2–8°C", "w")
        self.assertEqual((w["kind"], w["value"], w["detail"]), ("info", "4°", "Ankara · parçalı bulutlu"))
        bad = hc.card_for("weather_report", {"city": "Xyz"}, "end", "'Xyz' diye bir yer bulamadım.", "w")
        self.assertEqual((bad["kind"], bad["state"]), ("action", "fail"))
        r = hc.card_for("reminder", {"date": "2026-12-14", "time": "09:00", "message": "ilaç"}, "end", "Hatırlatma kuruldu: 14 Aralık Pazartesi 09:00 — ilaç.", "r")
        self.assertEqual((r["value"], r["detail"]), ("09:00", "2026-12-14 09:00 · ilaç"))
        self.assertIsNone(hc.card_for("reminder", {"time": "09:00"}, "start"))
        self.assertIsNone(hc.card_for("reminder", {"time": "09:00", "message": "ilaç"}, "end", "Ne zaman? Günü ve saati söyle."))    # nothing was set
        b = hc.card_for("laptop_battery", {}, "end", "Pil %82, şarj oluyor", "b")
        self.assertEqual((b["kind"], b["value"]), ("gauge", 82))
        self.assertEqual(hc.device_card("new", "Telefonum", "mikrofon")["value"], "BAĞLANDI")
        self.assertEqual(hc.device_card("offline", "TV")["state"], "fail")
        self.assertIsNone(hc.device_card("online", "TV"))


class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["friday-tests"])

    def setUp(self):
        from PyQt6.QtWidgets import QWidget
        from gui.hud_cards import HudCards
        self.host = QWidget()
        self.host.resize(1000, 600)
        self.host.show()
        self.cards = HudCards(self.host)
        self.addCleanup(self.host.deleteLater)

    def test_one_card_per_call_updates_in_place_and_expires(self):
        c = self.cards
        c.push(hc.card_for("web_search", {"query": "a"}, "start", call_id="1"))
        self.assertTrue(c.isVisible())
        c.push(hc.card_for("web_search", {"query": "a"}, "end", "ok", "1"))
        self.assertEqual(len(c.cards), 1)
        self.assertEqual(c.cards[0]["state"], "ok")
        self.assertFalse(c.grab().isNull())
        c.cards[0]["until"] = time.monotonic() - 1
        c._tick()
        self.assertTrue(c.cards[0].get("leaving"))
        c.cards[0]["leaving"] -= 5
        c._tick()
        self.assertEqual(c.cards, [])
        self.assertFalse(c.isVisible())

    def test_at_most_four_and_click_dismisses(self):
        c = self.cards
        for i in range(6):
            c.push({"id": str(i), "kind": "info", "title": "T", "value": str(i), "state": "ok"})
        live = [x for x in c.cards if not x.get("leaving")]
        self.assertEqual([x["id"] for x in live], ["2", "3", "4", "5"])
        for x in c.cards:
            x["born"] -= 5                                    # slide-in finished
        _card, rect = next((cd, r) for cd, r in c._layout() if not cd.get("leaving"))
        self.assertTrue(c.dismiss_at(rect.center()))
        self.assertFalse(c.dismiss_at(rect.center().__class__(5, 5)))
        c.push({"kind": "gauge", "title": "SES", "value": 30, "state": "ok"})
        c.push({"kind": "nonsense"} if False else None)       # ignored
        self.assertFalse(c.grab().isNull())


class Wiring(unittest.TestCase):
    def test_every_tool_call_passes_through_the_card_hook(self):
        src = (Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8")
        self.assertIn('self._hud_card(fc.name, args, "start", "", card_id)', src)
        self.assertIn('self._hud_card(fc.name, args, "end", result, card_id)', src)
        self.assertIn("hud_cards.device_card(", src)
        ui = (Path(__file__).resolve().parent.parent / "ui.py").read_text(encoding="utf-8")
        self.assertIn("def show_hud(self, card: dict)", ui)


if __name__ == "__main__":
    unittest.main()


class SystemEvents(unittest.TestCase):
    def test_log_lines_that_become_cards(self):
        one = lambda line: hc.log_cards(line)[0]
        self.assertEqual(one("SYS: Bağlantı yeniden kuruluyor — mesajını aldım")["state"], "running")
        self.assertEqual(one("SYS: Reconnected — conversation restored.")["state"], "ok")
        self.assertEqual(one("SYS: Reconnected — conversation restored.")["id"], "conn")
        self.assertEqual(one("SYS: Mikrofon sustu (çıkarılmış ya da bağlantısı kopmuş olabilir)")["title"], "MİKROFON")
        self.assertEqual(one("SYS: Sessiz mod açık — 30 dk")["value"], "AÇIK")
        self.assertEqual(one("SYS: Yeni FRIDAY sürümü var (v2)")["title"], "GÜNCELLEME")
        bg = one("SYS: Background task started — Rakip analizi: rapor")
        self.assertEqual((bg["id"], bg["detail"], bg["state"]), ("task:Rakip analizi", "Rakip analizi", "running"))
        self.assertEqual(one("ERR: Background task failed — Rakip analizi: zaman aşımı")["state"], "fail")
        self.assertEqual(one("SYS: Sen yokken 2 mesaj geldi")["detail"], "2 mesaj geldi")
        for quiet in ("SYS: FRIDAY: merhaba", "Kullanıcı: selam", "", None, "SYS: Hafıza kaydı başarısız: x"):
            self.assertEqual(hc.log_cards(quiet), [])

    def test_resource_alerts_become_gauges(self):
        cards = hc.log_cards("SYS: [SYSTEM_ALERT] CPU usage has been critically high (93%) for several "
                             "seconds. Warn [SYSTEM_ALERT] CPU temperature is 91°C — above")
        self.assertEqual([(c["title"], c["value"], c["detail"]) for c in cards],
                         [("İŞLEMCİ UYARISI", 93, "%93"), ("SICAKLIK UYARISI", 91, "91°C")])

    def test_timer(self):
        t = hc.timer_card("focus", "ODAK MODU", 60, "tez")
        self.assertEqual((t["kind"], t["total"]), ("timer", 60.0))
        self.assertAlmostEqual(t["ends_at"] - time.time(), 60, delta=2)

    def test_write_log_feeds_the_hud(self):
        import ui
        sent = []
        fake_win = type("W", (), {})()
        fake_win._log_sig = type("S", (), {"emit": lambda self, t: None})()
        fake_win._hud_card_sig = type("S", (), {"emit": lambda self, c: sent.append(c)})()
        fu = ui.FridayUI.__new__(ui.FridayUI)
        fu._win = fake_win
        fu.write_log("SYS: Mikrofon yeniden bağlandı.")
        fu.write_log("SYS: sıradan bir satır")
        self.assertEqual([c["title"] for c in sent], ["MİKROFON"])

    def test_focus_mode_shows_a_countdown(self):
        from plugins import focus_mode
        shown = []
        player = type("P", (), {"show_hud": lambda self, c: shown.append(c), "write_log": lambda self, t: None})()
        store = {}
        with patch.object(focus_mode.kit, "load", lambda name: dict(store.get(name, {}))), \
             patch.object(focus_mode.kit, "save", lambda name, data: store.__setitem__(name, data)), \
             patch.object(focus_mode.kit, "say_at", return_value=None), \
             patch.object(focus_mode.kit, "log", return_value=None), \
             patch.object(focus_mode.kit, "cancel", return_value=None):
            out = focus_mode.run({"action": "start", "minutes": 25, "task": "tez"}, player=player)
            self.assertIn("başladı", out)
            focus_mode.run({"action": "stop"}, player=player)
        self.assertEqual((shown[0]["kind"], shown[0]["title"], shown[0]["detail"]), ("timer", "ODAK MODU", "tez"))
        self.assertAlmostEqual(shown[0]["total"], 25 * 60, delta=5)
        self.assertEqual(shown[1]["value"], "BİTTİ")


class TimerDrawing(Drawing):
    def test_countdown_card_paints_and_lives_until_the_end(self):
        c = self.cards
        c.push(hc.timer_card("t", "ODAK MODU", 90, "tez"))
        card = c.cards[0]
        self.assertGreater(card["until"] - time.monotonic(), 90)
        self.assertFalse(c.grab().isNull())
        card["born"] -= 5
        card["changed"] -= 5
        c._tick()
        self.assertEqual(c._timer.interval(), 1000)               # idle countdown: once a second


class PhoneHud(unittest.TestCase):
    def test_web_app_draws_cards_for_visible_tools(self):
        root = Path(__file__).resolve().parent.parent
        stark = (root / "web" / "stark.js").read_text(encoding="utf-8")
        app = (root / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("window.FRIDAY_HUD={card,drop}", stark)
        self.assertEqual(stark, (root / "dashboard" / "static" / "stark.js").read_text(encoding="utf-8"))
        self.assertIn("hudCard(fc.name, fc.args, 'start', null, fc.id);", app)
        self.assertIn("hudCard(fc.name, fc.args, 'end', result, fc.id);", app)
        for hidden in ("remember:", "forget:", "search_memory:"):
            self.assertNotIn(hidden, app[app.index("const HUD_TOOLS"):app.index("function hudCard")])
        css = (root / "web" / "friday-theme.css").read_text(encoding="utf-8")
        self.assertIn(".fhud-card", css)


class HologramPanels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["friday-tests"])

    def test_every_floating_panel_is_drawn_as_a_hologram(self):
        from gui import overlays
        from gui.providers_panel import ProvidersOverlay
        for cls in (overlays.SetupOverlay, overlays.CustomizeOverlay, overlays.PluginManagerOverlay,
                    overlays.AudioDeviceOverlay, overlays.MemoryOverlay, overlays.PluginSettingsOverlay,
                    overlays.RemoteKeyOverlay, ProvidersOverlay):
            self.assertIs(cls.__mro__[1], overlays.HudFramed, cls.__name__)
        banner = overlays.ConfirmBanner("Yeniden başlatılsın mı?", "Açık programlar kapanacak.")
        banner.resize(430, 200)
        self.assertFalse(banner.grab().isNull())
        self.assertTrue(banner._pulse_timer.isActive())
        banner.show()
        banner.hide()
        self.assertFalse(banner._pulse_timer.isActive())
        self.app.processEvents()                 # its focus events are over before Python lets go of it

    def test_first_run_panel_is_centred_when_the_window_opens(self):
        import tempfile
        from memory import config_manager
        with tempfile.TemporaryDirectory() as home, \
             patch.object(config_manager, "CONFIG_DIR", Path(home) / "config"), \
             patch.object(config_manager, "CONFIG_FILE", Path(home) / "config" / "api_keys.json"):
            from gui.window import MainWindow
            w = MainWindow("")
            self.addCleanup(w.deleteLater)
            w.resize(1400, 900)
            w.show()
            end = time.monotonic() + 1
            while time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            if w._overlay is None or w._overlay.isHidden():
                self.skipTest("setup already done in this environment")
            cw, ov = w.centralWidget(), w._overlay
            self.assertAlmostEqual(ov.geometry().center().x(), cw.width() // 2, delta=3)
            w.close()


class Coverage(unittest.TestCase):
    def test_every_tool_has_a_hud_decision(self):
        import glob
        import importlib
        root = Path(__file__).resolve().parent.parent
        names = []
        for f in sorted(glob.glob(str(root / "actions" / "*.py")) + glob.glob(str(root / "plugins" / "*.py"))):
            stem = Path(f).stem
            if stem.startswith("_"):
                continue
            try:
                mod = importlib.import_module(("actions." if "/actions/" in f.replace("\\", "/") else "plugins.") + stem)
            except Exception:
                continue
            decl = getattr(mod, "TOOL", None) or getattr(mod, "PLUGIN", None)
            if isinstance(decl, dict) and decl.get("name"):
                names.append(decl["name"])
        self.assertGreater(len(names), 60)
        undecided = [n for n in names if n not in hc.ACTIONS and n not in hc.SPECIAL and n not in hc.NO_CARD]
        self.assertEqual(undecided, [], "new tool(s) need a HUD decision in core/hud_cards.py")

    def test_new_cards(self):
        v = hc.card_for("voice_volume", {"action": "set", "level": 70}, "end", "FRIDAY'ın sesi %70.", "v")
        self.assertEqual((v["kind"], v["title"], v["value"]), ("gauge", "FRIDAY SESİ", 70))
        t = hc.card_for("todo_list", {"action": "add", "item": "süt al"}, "end", "Eklendi.", "t")
        self.assertEqual((t["value"], t["detail"]), ("EKLENDİ", "süt al"))
        self.assertIsNone(hc.card_for("todo_list", {"action": "list"}, "end", "1. süt"))
        q = hc.card_for("quiet_mode", {"action": "on", "minutes": 30}, "end", "ok", "q")
        self.assertEqual((q["id"], q["value"], q["detail"]), ("quiet", "AÇIK", "30 dk"))
        self.assertEqual(hc.card_for("protocol", {"name": "film modu"}, "start", call_id="p")["title"], "PROTOKOL")

    def test_phone_remote_receives_desktop_cards(self):
        root = Path(__file__).resolve().parent.parent
        app = (root / "dashboard" / "static" / "app.html").read_text(encoding="utf-8")
        self.assertIn("m.type === 'hud' && window.FRIDAY_HUD", app)
        main = (root / "main.py").read_text(encoding="utf-8")
        self.assertIn('msg = {"type": "hud", "card": dict(card)}', main)
        doc = (root / "docs" / "hud-analizi.md").read_text(encoding="utf-8")
        self.assertNotIn("KARARSIZ", doc)
