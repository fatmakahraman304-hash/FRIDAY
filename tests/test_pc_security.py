"""The computer's safety is reported as it is, and a password stays between the clipboard and the user."""
import os
import unittest
from unittest.mock import patch

from core import hud_cards, open_data, pc_security as ps
from core.trials import _kit

SECRET = "Kediler-1453"


class Passwords(unittest.TestCase):
    def test_the_password_is_in_no_answer_and_no_log(self):
        for text, asked in ((SECRET, OSError("ağ yok")), (SECRET, ["ABC:1"]), ("x" * 200, []), ("a\nb", []), ("", [])):
            screen = _kit.Screen()
            with patch.object(ps, "clipboard_read", lambda t=text: t), patch.object(ps, "_range", side_effect=asked), patch("builtins.print") as out:
                said = _kit.use("pc_security", {"action": "password_check"}, player=screen)
            self.assertNotIn(SECRET, said + str(out.mock_calls) + str(screen.logs) + str(screen.shown))
            self.assertNotIn("error:", said)

    def test_new_ones(self):
        seen = {ps.new_password(n) for n in (12, 20, 64) for _ in range(200)}
        self.assertEqual(len(seen), 600)
        self.assertFalse(any(c in w for w in seen for c in "0OIl1 "))
        for bad in (3, 1000, -1):
            with patch.object(ps, "clipboard_write_secret", side_effect=AssertionError):
                self.assertIn("arasında", _kit.use("pc_security", {"action": "password_new", "length": bad}))

    def test_what_was_copied_since_is_left(self):
        board = ["başka şey"]
        with patch.object(ps, "clipboard_read", lambda: board[0]), patch.object(ps, "clipboard_write_secret", lambda t: board.__setitem__(0, t)):
            ps.forget_later(SECRET, .01).join()
            self.assertEqual(board, ["başka şey"])
            board[0] = SECRET
            ps.forget_later(SECRET, .01).join()
        self.assertEqual(board, [" "])


class State(unittest.TestCase):
    def test_another_guard_counts_when_it_is_on(self):
        def j(state):
            return ps.judge({"defender": {"on": False}, "guard": {"name": "X Antivirus", "state": state}, "firewall": {"name": "Public", "on": True}, "uac": 1})[0]
        self.assertEqual((j(0x41000), len(j(0x40000))), ([], 1))

    def test_the_card_for_air_is_not_a_failure(self):
        text = open_data.air_text({"current": {"european_aqi": 10}}, "Lefkoşa")
        self.assertEqual(hud_cards.card_for("weather_report", {"city": "Lefkoşa", "air": True}, "end", text)["state"], "ok")

    @unittest.skipUnless(os.name == "nt", "gerçek Windows")
    def test_real_windows(self):
        state = ps.windows_state(90)
        self.assertTrue(ps._rows(state.get("firewall")))
        said = _kit.use("pc_security", {"action": "status"})
        self.assertNotIn("okunamadı; Windows Güvenliği'ni açıp", said)
        ps.clipboard_write_secret(SECRET)
        self.assertEqual(ps.clipboard_read(), SECRET)


if __name__ == "__main__":
    unittest.main()
