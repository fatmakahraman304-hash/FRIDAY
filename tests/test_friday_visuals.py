"""The core is drawn, not downloaded, on every screen; core or hologram is remembered."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]


class AetherVisuals(unittest.TestCase):
    def test_the_web_core_is_drawn(self):
        web = (ROOT / "web/reactor.js").read_text(encoding="utf8")
        for part in ("prefers-reduced-motion", "api.paused", "api.level",
                     "g.stroke()", "FridayReactor", "FridayLook"):
            self.assertIn(part, web)
        self.assertNotIn("new Image(", web)

    def test_switchable_hud_persists_selected_view(self):
        from memory import config_manager as cm
        self.assertEqual(set(cm.HUD_STYLES), {"face", "core"})
        with patch.object(cm, "load_api_keys", return_value={"hud_style": "face"}):
            self.assertEqual(cm.get_hud_style(), "face")
        with patch.object(cm, "load_api_keys", return_value={}):
            self.assertEqual(cm.get_hud_style(), "core")
        with patch.object(cm, "_save_flag") as save:
            cm.save_hud_style("face")
            save.assert_called_once_with("hud_style", "face")

    def test_the_chosen_core_and_the_switches_are_kept(self):
        from memory import config_manager as cm
        with patch.object(cm, "load_api_keys", return_value={}):
            self.assertEqual((cm.get_core_style(), cm.get_opening_enabled(), cm.get_caption_enabled()), ("kor", True, True))
        with patch.object(cm, "load_api_keys", return_value={"core_style": "mor", "opening_enabled": False, "caption_enabled": False}):
            self.assertEqual((cm.get_core_style(), cm.get_opening_enabled(), cm.get_caption_enabled()), ("mor", False, False))
        with patch.object(cm, "load_api_keys", return_value={"core_style": "yok"}):
            self.assertEqual(cm.get_core_style(), "kor")
        with patch.object(cm, "_save_flag") as save:
            cm.save_core_style("buz")
            save.assert_called_once_with("core_style", "buz")


if __name__ == "__main__":
    unittest.main()
