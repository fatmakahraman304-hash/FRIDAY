"""Volunteered sentences never cut into a reply: queued, sent together at a calm moment."""
import asyncio
import threading
import time
import types
import unittest
from collections import deque
from unittest import mock


def _main():
    from tests._main_import import load_main
    return load_main()


class WatchersOutliveTheLine(unittest.TestCase):
    """25.12.2026: the audit found three loops "stopped"; they had ended with a dropped connection."""

    def live(self, main, **loops):
        live = types.SimpleNamespace(passes={}, starts={})
        names = ("_watch_away", "_drain_say", "_watch_vigil", "_watch_sentinel")
        for name in names:
            async def loop(name=name):
                live.starts[name] = live.starts.get(name, 0) + 1
                while True:
                    live.passes[name] = live.passes.get(name, 0) + 1
                    await asyncio.sleep(0.01)
            loop.__name__ = name
            setattr(live, name, loops.get(name, loop))
        for name in ("_start_watchers", "_kept_going", "_guarded", "_keep_task"):
            setattr(live, name, types.MethodType(getattr(main.FridayLive, name), live))
        return live

    def test_they_go_on_while_the_line_is_down_and_are_not_doubled(self):
        main = _main()
        live = self.live(main)

        async def session(drops):
            async with asyncio.TaskGroup():
                live._start_watchers()
                await asyncio.sleep(0.03)
                if drops:
                    raise ConnectionError("1011 keepalive ping timeout")

        async def go():
            try:
                await session(True)
            except* ConnectionError:
                pass
            before = dict(live.passes)
            await asyncio.sleep(0.05)                                 # nobody is connected
            self.assertTrue(all(live.passes[n] > before[n] for n in before), (before, live.passes))
            await session(False)
        asyncio.run(go())
        self.assertEqual(set(live.starts.values()), {1})

    def test_one_that_breaks_is_started_again(self):
        main = _main()
        tries, slept = [], []

        async def broken():
            tries.append(1)
            raise RuntimeError("USB")
        broken.__name__ = "_watch_sentinel"
        live = self.live(main, _watch_sentinel=broken)
        real = asyncio.sleep

        async def go():
            async def quick(seconds):
                if seconds >= 30:
                    slept.append(seconds)
                await real(0.001)
            with mock.patch.object(main.asyncio, "sleep", quick), mock.patch("builtins.print"):
                task = asyncio.create_task(live._kept_going(live._watch_sentinel))
                await real(0.05)
                task.cancel()
        asyncio.run(go())
        self.assertGreater(len(tries), 2)
        self.assertEqual(slept[:3], [60.0, 120.0, 240.0])


class SayQueueTest(unittest.TestCase):
    def make(self, main, speaking=False, last_user=-100.0):
        sent = []

        class Session:
            async def send_client_content(self, turns, turn_complete):
                sent.append(turns["parts"][0]["text"])

        fake = types.SimpleNamespace(
            _say_queue=deque(), _last_said_at=float("-inf"), _is_speaking=speaking,
            _speaking_lock=threading.Lock(), audio_in_queue=None, session=Session(),
            _last_user_speech=time.monotonic() + last_user, _outbox=[],
            _SAY_GAP=0.3, _SAY_CALM=main.FridayLive._SAY_CALM, _SAY_MAX_WAIT=60.0, _turn_open=0.0, _TURN_LIMIT=60.0, _leaving=False)
        fake._calm_for_say = lambda now: main.FridayLive._calm_for_say(fake, now)
        return fake, sent

    def run_drain(self, main, fake, seconds):
        async def go():
            task = asyncio.create_task(main.FridayLive._drain_say(fake))
            await asyncio.sleep(seconds)
            task.cancel()
        asyncio.run(go())

    def test_waits_while_speaking(self):
        main = _main()
        fake, sent = self.make(main, speaking=True)
        fake._say_queue.append((time.monotonic(), "a"))
        self.run_drain(main, fake, 1.0)
        self.assertEqual(sent, [])

    def test_a_later_one_keeps_its_distance(self):
        main = _main()
        fake, sent = self.make(main)
        fake._say_queue.append((time.monotonic(), "a"))

        async def session(turns, turn_complete):
            sent.append(turns["parts"][0]["text"])
            if len(sent) == 1:
                fake._say_queue.append((time.monotonic(), "b"))
        fake.session.send_client_content = session
        self.run_drain(main, fake, 0.6)
        self.assertEqual(sent, ["a"])                       # the gap holds the second one back
        self.run_drain(main, fake, 0.9)
        self.assertEqual(sent, ["a", "b"])

    def test_said_anyway_after_max_wait(self):
        main = _main()
        fake, sent = self.make(main, speaking=True)
        fake._say_queue.append((time.monotonic() - 61, "late"))
        self.run_drain(main, fake, 0.8)
        self.assertEqual(sent, ["late"])

    def test_waits_for_user_to_finish(self):
        main = _main()
        fake, sent = self.make(main, last_user=0.0)         # user spoke just now
        fake._say_queue.append((time.monotonic(), "a"))
        self.run_drain(main, fake, 0.8)
        self.assertEqual(sent, [])

    def test_headlines_wait_their_turn_and_are_not_lost(self):
        """A headline is found once: said at a calm moment, kept while the connection is down or the user is away."""
        main = _main()
        fake, _sent = self.make(main)
        held = []
        fake._loop = object()
        fake._hold_for_later = lambda text: False
        fake.plugin_say = lambda text: main.FridayLive.plugin_say(fake, text)
        with mock.patch.object(main, "load_memory", return_value={}):
            main.FridayLive._tell_news(fake, ["[MONITOR_ALERT] ahşap\nbir", "[MONITOR_ALERT] ahşap\niki"])
            self.assertEqual(len(fake._say_queue), 2)
            fake.session = None
            main.FridayLive._tell_news(fake, ["[MONITOR_ALERT] ahşap\nüç"])
            self.assertIn("üç", fake._outbox[0])
            fake._hold_for_later = lambda text: held.append(text) or True
            main.FridayLive._tell_news(fake, ["[MONITOR_ALERT] ahşap\ndört"])
        self.assertIn("dört", held[0])
        self.assertIn("[MONITOR_ALERT]", [tag for tag, _k, _kk in main.FridayLive._AWAY_KINDS])


if __name__ == "__main__":
    unittest.main()
