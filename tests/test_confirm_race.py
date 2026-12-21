"""The owner's CONFIRM is never taken for a cancel, and a cancel never for a yes (2026-12-22 review, P0-5).

resolve() used to clear the pending question before the "yes" reached the waiting agent; an agent
that looked in between saw no question and no yes, and stopped as if cancelled. Here the worker that
carries the yes is delayed on purpose, 1,000 times.
"""
import random
import threading
import time
import unittest
from unittest import mock

from core import confirm


class Race(unittest.TestCase):
    def setUp(self):
        self.tokens = []
        confirm._pending = None
        confirm.bind(lambda title, detail, token: self.tokens.append(token), lambda: None)
        self.fa = mock.patch("core.full_authority.enabled", return_value=False)
        self.fa.start()
        self.real_thread = threading.Thread

    def tearDown(self):
        self.fa.stop()
        confirm._pending = None
        confirm.bind(None, None)

    def _slow_threads(self, rng):
        real = self.real_thread

        class Slow(real):                                 # the yes arrives late, as on a busy machine
            def run(self_inner):
                time.sleep(rng.random() * 0.004)
                super().run()
        return mock.patch.object(confirm.threading, "Thread", Slow)

    def _trial(self, waiter, answer, rng):
        result = []
        t = self.real_thread(target=lambda: result.append(waiter()))
        n = len(self.tokens)
        t.start()
        for _ in range(2000):
            if len(self.tokens) > n:
                break
            time.sleep(0.0005)
        time.sleep(rng.random() * 0.002)
        confirm.resolve(answer, self.tokens[-1])
        t.join(5)
        return result[0] if result else None

    def test_thousand_yes_and_no_with_delays(self):
        from core import screen_agent
        from plugins import web_agent
        rng = random.Random(22122026)
        wrong_no = wrong_yes = 0
        waiters = [lambda: screen_agent.hud_confirm("Ekran ajanı: Kaydet", "ayrıntı"),
                   lambda: web_agent.ask_user("Web ajanı onay istiyor", "ayrıntı"),
                   lambda: confirm.ask_and_wait("x", "Soru", "ayrıntı", timeout=5)]
        with self._slow_threads(rng):
            for i in range(1000):
                answer = i % 3 != 0                       # two yes for every no
                got = self._trial(waiters[i % 3], answer, rng)
                if answer and got is not True:
                    wrong_no += 1
                if not answer and got is not False:
                    wrong_yes += 1
        self.assertEqual(wrong_no, 0, "a yes was taken for a cancel")
        self.assertEqual(wrong_yes, 0, "a cancel was taken for a yes")

    def test_states(self):
        d = confirm.Decision("t", "k", "Soru", "")
        self.assertEqual(d.state, confirm.WAITING)
        d.settle(confirm.APPROVED)
        d.settle(confirm.REJECTED)                        # the first answer stands
        self.assertEqual(d.state, confirm.APPROVED)
        self.assertTrue(d.wait(0))

    def test_unanswered_question_expires(self):
        with mock.patch.object(confirm, "TIMEOUT_SECONDS", 0.2):
            t0 = time.monotonic()
            self.assertFalse(confirm.ask_and_wait("x", "Soru", "", timeout=0.2))
            self.assertLess(time.monotonic() - t0, 2)
            self.assertEqual(confirm.last_decision().state, confirm.EXPIRED)
        self.assertEqual(confirm.pending_title(), "")

    def test_a_second_question_while_one_waits_is_no(self):
        threading.Thread(target=lambda: confirm.ask_and_wait("x", "Birinci", "", timeout=1), daemon=True).start()
        time.sleep(0.1)
        self.assertFalse(confirm.ask_and_wait("x", "İkinci", "", timeout=1))
        confirm.resolve(False, self.tokens[-1])


if __name__ == "__main__":
    unittest.main()
