"""Text made to keep a pattern busy: a page, a chat label or a tool's answer may not freeze FRIDAY. Each of these took
from half a second to more than six before 2026-12-23 (8,000 to 40,000 characters)."""
import time
import unittest

SEEDS = ("a", "a-", "a.", "1", "1 ", "\n", "a, ", "a@", "1,", "1.1", "-1")


class HostileText(unittest.TestCase):
    def quick(self, call, size=20_000, limit=1.5):
        for seed in SEEDS:
            text = (seed * (size // len(seed) + 1))[:size]
            with self.subTest(seed):
                start = time.perf_counter()
                call(text)
                self.assertLess(time.perf_counter() - start, limit)

    def test_a_watched_page(self):
        from core import page_watch
        self.quick(lambda t: page_watch.lines_of("fiyat " + t, "fiyat"))

    def test_the_text_around_a_button(self):
        from core import action_risk
        self.quick(lambda t: action_risk.classify("Devam", url="https://x.test", context=t))

    def test_a_list_in_a_tools_answer(self):
        from core import references
        self.quick(lambda t: references.note("web_search", {"query": "x"}, t))

    def test_the_weather_card(self):
        from core import hud_cards
        self.quick(lambda t: hud_cards._TEMP.search(t))

    def test_what_they_find_has_not_changed(self):
        from core import action_risk, hud_cards, references
        self.assertEqual(hud_cards._TEMP.search("Izmir: -12 °C, açık").group(1), "-12")
        self.assertEqual(hud_cards._TEMP.search("Izmir: 7°C").group(1), "7")
        self.assertEqual(references._ROW.findall("Bulunanlar:\n1. Kerem\n  2) Ali Can \n• villa.dwg\n\n3. \n"), ["Kerem", "Ali Can ", "villa.dwg"])
        for text in ("1.250,00 tl", "₺ 40", "99.90 usd", "ara toplam"):
            self.assertTrue(action_risk._AMOUNT.search(text), text)


if __name__ == "__main__":
    unittest.main()
