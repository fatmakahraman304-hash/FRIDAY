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
        r = hc.card_for("reminder", {"date": "2026-12-14", "time": "09:00", "message": "ilaç"}, "end", "ok", "r")
        self.assertEqual((r["value"], r["detail"]), ("09:00", "2026-12-14 09:00 · ilaç"))
        self.assertIsNone(hc.card_for("reminder", {"time": "09:00"}, "start"))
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
