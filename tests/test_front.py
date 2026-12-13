"""What FRIDAY opens comes to the front and unfolds as a HUD page."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import front


class Choose(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(front.target_for("open_app", {"app_name": "Spotify"}, "Spotify açıldı."), "Spotify")
        self.assertEqual(front.target_for("browser_control", {"action": "search", "query": "x"}, "Arandı."), "chrome")
        self.assertEqual(front.target_for("youtube_video", {"query": "x"}, "Oynatılıyor."), "chrome")
        self.assertEqual(front.target_for("browser_control", {"action": "get_text"}, "metin"), "")
        self.assertEqual(front.target_for("open_app", {"app_name": "X"}, "X bulunamadı."), "")
        self.assertEqual(front.target_for("weather_report", {}, "14°"), "")
        self.assertEqual(front.target_for("open_app", {"app_name": "X"}, ""), "")


class Present(unittest.TestCase):
    def test_retries_until_the_app_is_up_then_cards_it(self):
        tries = iter([False, False, True])
        card = front.present("browser_control", {"action": "open", "url": "google.com"}, "Açıldı: google.com",
                             focus=lambda name: next(tries), title=lambda: "Google - Chrome", sleep=lambda s: None)
        self.assertEqual(card["head"], "SAYFA AÇILDI")
        self.assertEqual(card["app"], "Chrome")
        self.assertEqual(card["window"], "Google - Chrome")

    def test_never_raised_means_no_card(self):
        self.assertIsNone(front.present("open_app", {"app_name": "X"}, "açıldı", focus=lambda n: False,
                                        title=lambda: "", wait_s=0.0, sleep=lambda s: None))


class Card(unittest.TestCase):
    def test_overlay_draws_and_hides_itself(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.agent_overlay import AgentOverlay
        ov = AgentOverlay()
        ov.show_card({"head": "AÇILDI", "app": "Chrome", "window": "Google", "seconds": 0.2})
        self.assertTrue(ov.isVisible())
        self.assertFalse(ov.grab().isNull())
        time.sleep(0.25)
        ov.repaint()
        app.processEvents()
        self.assertIsNone(ov.card)
        self.assertFalse(ov.isVisible())
        ov.close()


if __name__ == "__main__":
    unittest.main()
